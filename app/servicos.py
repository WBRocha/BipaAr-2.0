import csv
import io
from datetime import datetime

from app.db import gerar_hash, transacao


def normalizar_serie(valor: str) -> str:
    return "".join(str(valor or "").upper().split())


def normalizar_patrimonio(valor: str) -> str:
    return "".join(str(valor or "").upper().split())


def cadastrar_equipamento(
    db_path,
    numero_serie,
    modelo,
    usuario_id,
    patrimonio="",
    marca="",
    observacoes="",
):
    serie_norm = normalizar_serie(numero_serie)
    patr_norm = normalizar_patrimonio(patrimonio)
    modelo = str(modelo or "").strip()
    marca = str(marca or "").strip()
    observacoes = str(observacoes or "").strip()

    if not serie_norm:
        raise ValueError("Número de série é obrigatório.")
    if not modelo:
        raise ValueError("Modelo / Equipamento é obrigatório.")

    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with transacao(db_path) as conexao:
        existente_serie = conexao.execute(
            "SELECT id FROM equipamentos WHERE numero_serie = ?",
            (serie_norm,),
        ).fetchone()
        if existente_serie:
            raise ValueError(
                f"Já existe um equipamento com o número de série '{serie_norm}'."
            )

        if patr_norm:
            existente_patr = conexao.execute(
                "SELECT id, numero_serie FROM equipamentos WHERE patrimonio = ?",
                (patr_norm,),
            ).fetchone()
            if existente_patr:
                raise ValueError(
                    f"Já existe um equipamento com o patrimônio '{patr_norm}' (Série: {existente_patr['numero_serie']})."
                )

        cursor = conexao.execute(
            """
            INSERT INTO equipamentos (
                numero_serie, patrimonio, modelo, marca, observacoes,
                status, data_entrada, criado_por
            ) VALUES (?, ?, ?, ?, ?, 'EM_ESTOQUE', ?, ?)
            """,
            (serie_norm, patr_norm, modelo, marca, observacoes, agora, usuario_id),
        )
        return {
            "id": cursor.lastrowid,
            "numero_serie": serie_norm,
            "patrimonio": patr_norm,
            "modelo": modelo,
            "marca": marca,
            "observacoes": observacoes,
            "status": "EM_ESTOQUE",
            "data_entrada": agora,
        }


def buscar_equipamento_por_id(db_path, equipamento_id):
    with transacao(db_path) as conexao:
        return conexao.execute(
            "SELECT * FROM equipamentos WHERE id = ?",
            (equipamento_id,),
        ).fetchone()


def editar_equipamento(
    db_path,
    equipamento_id,
    numero_serie,
    modelo,
    patrimonio="",
    marca="",
    observacoes="",
    situacao="",
    localizacao_atual="",
    origem="",
):
    serie_norm = normalizar_serie(numero_serie)
    patr_norm = normalizar_patrimonio(patrimonio)
    modelo = str(modelo or "").strip()
    marca = str(marca or "").strip()
    observacoes = str(observacoes or "").strip()

    if not serie_norm:
        raise ValueError("Número de série é obrigatório.")
    if not modelo:
        raise ValueError("Modelo / Equipamento é obrigatório.")

    with transacao(db_path) as conexao:
        atual = conexao.execute(
            "SELECT id FROM equipamentos WHERE id = ?", (equipamento_id,)
        ).fetchone()
        if atual is None:
            raise ValueError("Equipamento não encontrado.")

        dup_serie = conexao.execute(
            "SELECT id FROM equipamentos WHERE numero_serie = ? AND id != ?",
            (serie_norm, equipamento_id),
        ).fetchone()
        if dup_serie:
            raise ValueError(
                f"Já existe outro equipamento com o número de série '{serie_norm}'."
            )

        if patr_norm:
            dup_patr = conexao.execute(
                "SELECT id, numero_serie FROM equipamentos WHERE patrimonio = ? AND id != ?",
                (patr_norm, equipamento_id),
            ).fetchone()
            if dup_patr:
                raise ValueError(
                    f"Já existe outro equipamento com o patrimônio '{patr_norm}' (Série: {dup_patr['numero_serie']})."
                )

        conexao.execute(
            """
            UPDATE equipamentos
            SET numero_serie = ?, patrimonio = ?, modelo = ?, marca = ?, observacoes = ?
            WHERE id = ?
            """,
            (serie_norm, patr_norm, modelo, marca, observacoes, equipamento_id),
        )

        colunas = {
            row["name"]
            for row in conexao.execute("PRAGMA table_info(equipamentos)").fetchall()
        }
        if {"situacao", "localizacao_atual", "origem"}.issubset(colunas):
            conexao.execute(
                """
                UPDATE equipamentos
                SET situacao = ?, localizacao_atual = ?, origem = ?
                WHERE id = ?
                """,
                (
                    situacao.strip(),
                    localizacao_atual.strip(),
                    origem.strip(),
                    equipamento_id,
                ),
            )


def buscar_equipamentos(db_path, termo=""):
    termo = str(termo or "").strip()
    with transacao(db_path) as conexao:
        if termo:
            like = f"%{termo}%"
            return conexao.execute(
                """
                SELECT * FROM equipamentos
                WHERE numero_serie LIKE ? OR patrimonio LIKE ? OR modelo LIKE ?
                ORDER BY id DESC
                """,
                (like, like, like),
            ).fetchall()
        return conexao.execute(
            "SELECT * FROM equipamentos ORDER BY id DESC"
        ).fetchall()


def obter_duplicados(db_path):
    """Retorna conjuntos de números de série e patrimônios repetidos no banco."""
    with transacao(db_path) as conexao:
        series = {
            row["numero_serie"]
            for row in conexao.execute(
                """
                SELECT numero_serie FROM equipamentos
                WHERE numero_serie IS NOT NULL AND TRIM(numero_serie) != ''
                GROUP BY numero_serie HAVING COUNT(*) > 1
                """
            ).fetchall()
        }
        patrimonios = {
            row["patrimonio"]
            for row in conexao.execute(
                """
                SELECT patrimonio FROM equipamentos
                WHERE patrimonio IS NOT NULL AND TRIM(patrimonio) != ''
                GROUP BY patrimonio HAVING COUNT(*) > 1
                """
            ).fetchall()
        }
    return series, patrimonios


def listar_fila(db_path, usuario_id=None, termo=""):
    termo = str(termo or "").strip()
    filtros = []
    params = []

    if usuario_id is not None:
        filtros.append("f.adicionado_por = ?")
        params.append(usuario_id)
    if termo:
        like = f"%{termo}%"
        filtros.append(
            "(e.numero_serie LIKE ? OR e.patrimonio LIKE ? OR e.modelo LIKE ?)"
        )
        params.extend([like, like, like])

    where_sql = f"WHERE {' AND '.join(filtros)}" if filtros else ""

    with transacao(db_path) as conexao:
        return conexao.execute(
            f"""
            SELECT e.*, f.adicionado_por
            FROM fila_ar f
            JOIN equipamentos e ON e.id = f.equipamento_id
            {where_sql}
            ORDER BY f.id ASC
            """,
            tuple(params),
        ).fetchall()


def adicionar_na_fila(db_path, equipamento_id, usuario_id):
    with transacao(db_path) as conexao:
        equip = conexao.execute(
            "SELECT id, status FROM equipamentos WHERE id = ?",
            (equipamento_id,),
        ).fetchone()
        if equip is None:
            raise ValueError("Equipamento não encontrado.")

        ja_na_fila = conexao.execute(
            "SELECT id FROM fila_ar WHERE equipamento_id = ?",
            (equipamento_id,),
        ).fetchone()
        if ja_na_fila:
            raise ValueError("Este equipamento já está na fila da AR.")

        conexao.execute(
            "INSERT INTO fila_ar (equipamento_id, adicionado_por) VALUES (?, ?)",
            (equipamento_id, usuario_id),
        )
        conexao.execute(
            "UPDATE equipamentos SET status = 'NA_FILA' WHERE id = ?",
            (equipamento_id,),
        )


def remover_da_fila(db_path, equipamento_id, usuario_id, is_admin=False):
    with transacao(db_path) as conexao:
        if is_admin:
            cursor = conexao.execute(
                "DELETE FROM fila_ar WHERE equipamento_id = ?",
                (equipamento_id,),
            )
        else:
            cursor = conexao.execute(
                """
                DELETE FROM fila_ar
                WHERE equipamento_id = ? AND adicionado_por = ?
                """,
                (equipamento_id, usuario_id),
            )

        if cursor.rowcount == 0:
            raise PermissionError(
                "Item não encontrado na sua fila ou sem permissão para remover."
            )

        conexao.execute(
            "UPDATE equipamentos SET status = 'EM_ESTOQUE' WHERE id = ?",
            (equipamento_id,),
        )


def limpar_fila_confirmada(db_path, usuario_id, referencia_ar, apenas_usuario=True):
    referencia_ar = str(referencia_ar or "").strip()
    if not referencia_ar:
        raise ValueError("Informe a referência da AR.")

    with transacao(db_path) as conexao:
        if apenas_usuario:
            itens = conexao.execute(
                """
                SELECT e.id, e.data_entrada
                FROM fila_ar f
                JOIN equipamentos e ON e.id = f.equipamento_id
                WHERE f.adicionado_por = ?
                """,
                (usuario_id,),
            ).fetchall()
        else:
            itens = conexao.execute(
                """
                SELECT e.id, e.data_entrada
                FROM fila_ar f
                JOIN equipamentos e ON e.id = f.equipamento_id
                """
            ).fetchall()

        for item in itens:
            conexao.execute(
                """
                INSERT INTO movimentacoes (
                    equipamento_id, tipo, usuario_id, referencia_ar, data_entrada_ref
                )
                VALUES (?, 'SAIDA', ?, ?, ?)
                """,
                (item["id"], usuario_id, referencia_ar, item["data_entrada"]),
            )
            conexao.execute(
                "UPDATE equipamentos SET status = 'SAIU' WHERE id = ?",
                (item["id"],),
            )

        if apenas_usuario:
            conexao.execute(
                "DELETE FROM fila_ar WHERE adicionado_por = ?",
                (usuario_id,),
            )
        else:
            conexao.execute("DELETE FROM fila_ar")

        return len(itens)


def listar_historico(db_path, termo=""):
    termo = str(termo or "").strip()
    with transacao(db_path) as conexao:
        if termo:
            like = f"%{termo}%"
            return conexao.execute(
                """
                SELECT
                    m.id,
                    m.referencia_ar,
                    m.tipo,
                    m.data_entrada_ref,
                    m.criado_em,
                    e.numero_serie,
                    e.patrimonio,
                    e.modelo,
                    u.nome AS usuario_nome,
                    u.login AS usuario_login
                FROM movimentacoes m
                JOIN equipamentos e ON e.id = m.equipamento_id
                LEFT JOIN usuarios u ON u.id = m.usuario_id
                WHERE m.tipo = 'SAIDA'
                  AND (
                    m.referencia_ar LIKE ?
                    OR e.numero_serie LIKE ?
                    OR e.patrimonio LIKE ?
                    OR e.modelo LIKE ?
                    OR u.login LIKE ?
                  )
                ORDER BY m.id DESC
                """,
                (like, like, like, like, like),
            ).fetchall()

        return conexao.execute(
            """
            SELECT
                m.id,
                m.referencia_ar,
                m.tipo,
                m.data_entrada_ref,
                m.criado_em,
                e.numero_serie,
                e.patrimonio,
                e.modelo,
                u.nome AS usuario_nome,
                u.login AS usuario_login
            FROM movimentacoes m
            JOIN equipamentos e ON e.id = m.equipamento_id
            LEFT JOIN usuarios u ON u.id = m.usuario_id
            WHERE m.tipo = 'SAIDA'
            ORDER BY m.id DESC
            """
        ).fetchall()


def exportar_historico_csv(db_path, termo=""):
    itens = listar_historico(db_path, termo)
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(
        [
            "Referência da AR",
            "Nº de Série",
            "Patrimônio",
            "Equipamento",
            "Usuário",
            "Data de Entrada",
            "Data da Saída",
        ]
    )
    for item in itens:
        chaves = item.keys()
        data_saida = item["criado_em"] if "criado_em" in chaves else ""
        responsavel = (
            item["usuario_login"]
            if "usuario_login" in chaves and item["usuario_login"]
            else "-"
        )
        writer.writerow(
            [
                item["referencia_ar"] or "",
                item["numero_serie"] or "",
                item["patrimonio"] or "",
                item["modelo"] or "",
                responsavel,
                item["data_entrada_ref"] or "",
                data_saida or "",
            ]
        )
    return "\ufeff" + buffer.getvalue()


def criar_usuario(db_path, nome, login, senha, perfil="operador"):
    nome = (nome or "").strip()
    login = (login or "").strip().lower()
    perfil = (perfil or "operador").strip().lower()

    if not nome or not login:
        raise ValueError("Nome e login são obrigatórios.")
    if len(senha or "") < 8:
        raise ValueError(
            "A senha inicial precisa ter pelo menos 8 caracteres."
        )
    if perfil not in ("admin", "operador"):
        raise ValueError("Perfil inválido. Use 'admin' ou 'operador'.")

    with transacao(db_path) as conexao:
        existente = conexao.execute(
            "SELECT id FROM usuarios WHERE login = ?", (login,)
        ).fetchone()
        if existente:
            raise ValueError(f"Já existe um usuário com o login '{login}'.")
        cursor = conexao.execute(
            "INSERT INTO usuarios (nome, login, senha_hash, perfil, ativo) VALUES (?, ?, ?, ?, 1)",
            (nome, login, gerar_hash(senha), perfil),
        )
        return {
            "id": cursor.lastrowid,
            "nome": nome,
            "login": login,
            "perfil": perfil,
            "ativo": 1,
        }


def alternar_status_usuario(db_path, usuario_id, admin_logado_id):
    if usuario_id == admin_logado_id:
        raise ValueError(
            "Você não pode desativar a própria conta enquanto está logado."
        )

    with transacao(db_path) as conexao:
        alvo = conexao.execute(
            "SELECT id, ativo FROM usuarios WHERE id = ?", (usuario_id,)
        ).fetchone()
        if alvo is None:
            raise ValueError("Usuário não encontrado.")
        novo_status = 0 if alvo["ativo"] else 1
        conexao.execute(
            "UPDATE usuarios SET ativo = ? WHERE id = ?",
            (novo_status, usuario_id),
        )
        return novo_status


def excluir_usuario(db_path, usuario_id, admin_logado_id):
    if usuario_id == admin_logado_id:
        raise ValueError(
            "Você não pode excluir a própria conta enquanto está logado."
        )

    with transacao(db_path) as conexao:
        alvo = conexao.execute(
            "SELECT id, login FROM usuarios WHERE id = ?", (usuario_id,)
        ).fetchone()
        if alvo is None:
            raise ValueError("Usuário não encontrado.")

        # Se o usuário tinha itens na fila, devolve para estoque para não perder referência
        itens_fila = conexao.execute(
            "SELECT equipamento_id FROM fila_ar WHERE adicionado_por = ?",
            (usuario_id,),
        ).fetchall()
        for row in itens_fila:
            conexao.execute(
                "UPDATE equipamentos SET status = 'EM_ESTOQUE' WHERE id = ?",
                (row["equipamento_id"],),
            )
        conexao.execute(
            "DELETE FROM fila_ar WHERE adicionado_por = ?", (usuario_id,)
        )
        conexao.execute("DELETE FROM usuarios WHERE id = ?", (usuario_id,))
        return alvo["login"]


def redefinir_senha_usuario(db_path, usuario_id, nova_senha):
    if len(nova_senha or "") < 8:
        raise ValueError("A nova senha precisa ter pelo menos 8 caracteres.")

    with transacao(db_path) as conexao:
        alvo = conexao.execute(
            "SELECT id FROM usuarios WHERE id = ?", (usuario_id,)
        ).fetchone()
        if alvo is None:
            raise ValueError("Usuário não encontrado.")
        conexao.execute(
            "UPDATE usuarios SET senha_hash = ? WHERE id = ?",
            (gerar_hash(nova_senha), usuario_id),
        )


def listar_opcoes_cadastro(db_path, categoria):
    with transacao(db_path) as conexao:
        existe = conexao.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='opcoes_cadastro'"
        ).fetchone()
        if not existe:
            return []
        linhas = conexao.execute(
            "SELECT valor FROM opcoes_cadastro WHERE categoria = ? ORDER BY valor",
            (categoria,),
        ).fetchall()
    return [linha["valor"] for linha in linhas]


def atualizar_campos_extra_equipamento(
    db_path, equipamento_id, situacao="", localizacao_atual="", origem=""
):
    with transacao(db_path) as conexao:
        colunas = {
            row["name"]
            for row in conexao.execute("PRAGMA table_info(equipamentos)").fetchall()
        }
        if not {"situacao", "localizacao_atual", "origem"}.issubset(colunas):
            return
        conexao.execute(
            """
            UPDATE equipamentos
            SET situacao = ?, localizacao_atual = ?, origem = ?
            WHERE id = ?
            """,
            (
                situacao.strip(),
                localizacao_atual.strip(),
                origem.strip(),
                equipamento_id,
            ),
        )


def salvar_opcao_cadastro(db_path, categoria, valor):
    valor = str(valor or "").strip()
    if not valor:
        return
    with transacao(db_path) as conexao:
        existe = conexao.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='opcoes_cadastro'"
        ).fetchone()
        if not existe:
            return
        conexao.execute(
            "INSERT OR IGNORE INTO opcoes_cadastro (categoria, valor) VALUES (?, ?)",
            (categoria, valor),
        )


def excluir_equipamento(db_path, equipamento_id: int) -> bool:
    """Remove o equipamento do banco, da fila_ar e de movimentacoes."""
    with transacao(db_path) as conexao:
        conexao.execute(
            "DELETE FROM fila_ar WHERE equipamento_id = ?",
            (equipamento_id,),
        )
        conexao.execute(
            "DELETE FROM movimentacoes WHERE equipamento_id = ?",
            (equipamento_id,),
        )
        cur = conexao.execute(
            "DELETE FROM equipamentos WHERE id = ?",
            (equipamento_id,),
        )
        return cur.rowcount > 0
