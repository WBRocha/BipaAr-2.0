"""Camada de serviços: lógica de equipamentos, movimentações e fila da AR."""

import sqlite3
from pathlib import Path

from app.db import transacao
from app.regras import normalizar_serie


def cadastrar_equipamento(
    db_path: Path,
    numero_serie: str,
    modelo: str,
    usuario_id: int,
    patrimonio: str = "",
    marca: str = "",
    observacoes: str = "",
) -> dict:
    """Cadastra um equipamento e registra a movimentação de ENTRADA."""
    serie = normalizar_serie(numero_serie)
    modelo_limpo = (modelo or "").strip()
    if not serie:
        raise ValueError("Número de série é obrigatório.")
    if not modelo_limpo:
        raise ValueError("Modelo é obrigatório.")

    with transacao(db_path) as conexao:
        try:
            cursor = conexao.execute(
                """
                INSERT INTO equipamentos
                    (numero_serie, patrimonio, modelo, marca, observacoes, criado_por)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    serie,
                    (patrimonio or "").strip(),
                    modelo_limpo,
                    (marca or "").strip(),
                    (observacoes or "").strip(),
                    usuario_id,
                ),
            )
        except sqlite3.IntegrityError:
            raise ValueError(f"Número de série '{serie}' já está cadastrado.")

        equip_id = cursor.lastrowid
        equip = conexao.execute(
            "SELECT * FROM equipamentos WHERE id = ?",
            (equip_id,),
        ).fetchone()

        conexao.execute(
            """
            INSERT INTO movimentacoes
                (equipamento_id, tipo, data_entrada_ref, observacao, usuario_id)
            VALUES (?, 'ENTRADA', ?, ?, ?)
            """,
            (equip_id, equip["data_entrada"], "Cadastro inicial", usuario_id),
        )
        return dict(equip)


def buscar_equipamentos(db_path: Path, termo: str = "", limite: int = 50) -> list[dict]:
    """Busca equipamentos por número de série, patrimônio ou modelo."""
    filtro = (termo or "").strip()
    with transacao(db_path) as conexao:
        if not filtro:
            linhas = conexao.execute(
                """
                SELECT * FROM equipamentos
                ORDER BY atualizado_em DESC, id DESC
                LIMIT ?
                """,
                (limite,),
            ).fetchall()
        else:
            padrao = f"%{filtro.upper()}%"
            linhas = conexao.execute(
                """
                SELECT * FROM equipamentos
                WHERE UPPER(numero_serie) LIKE ?
                   OR UPPER(patrimonio) LIKE ?
                   OR UPPER(modelo) LIKE ?
                ORDER BY atualizado_em DESC, id DESC
                LIMIT ?
                """,
                (padrao, padrao, padrao, limite),
            ).fetchall()
        return [dict(linha) for linha in linhas]


def adicionar_na_fila(db_path: Path, equipamento_id: int, usuario_id: int) -> None:
    """Coloca um equipamento em estoque na fila da AR."""
    with transacao(db_path) as conexao:
        equip = conexao.execute(
            "SELECT id, status, data_entrada FROM equipamentos WHERE id = ?",
            (equipamento_id,),
        ).fetchone()
        if not equip:
            raise ValueError("Equipamento não encontrado.")
        if equip["status"] != "EM_ESTOQUE":
            raise ValueError(
                "Apenas equipamentos em estoque podem entrar na fila.")

        conexao.execute(
            "INSERT INTO fila_ar (equipamento_id, adicionado_por) VALUES (?, ?)",
            (equipamento_id, usuario_id),
        )
        conexao.execute(
            """
            UPDATE equipamentos
            SET status = 'NA_FILA', atualizado_em = datetime('now', 'localtime')
            WHERE id = ?
            """,
            (equipamento_id,),
        )
        conexao.execute(
            """
            INSERT INTO movimentacoes
                (equipamento_id, tipo, data_entrada_ref, observacao, usuario_id)
            VALUES (?, 'FILA', ?, 'Adicionado à fila da AR', ?)
            """,
            (equipamento_id, equip["data_entrada"], usuario_id),
        )


def listar_fila(db_path: Path) -> list[dict]:
    """Lista os equipamentos atualmente aguardando conferência na fila da AR."""
    with transacao(db_path) as conexao:
        linhas = conexao.execute(
            """
            SELECT e.id, e.numero_serie, e.patrimonio, e.modelo, e.marca,
                   e.data_entrada, f.adicionado_em
            FROM fila_ar f
            JOIN equipamentos e ON e.id = f.equipamento_id
            ORDER BY f.adicionado_em ASC, f.id ASC
            """
        ).fetchall()
        return [dict(linha) for linha in linhas]


def limpar_fila_confirmada(
    db_path: Path,
    usuario_id: int,
    referencia_ar: str = "",
) -> int:
    """Move os itens da fila para SAIU preservando a data_entrada original."""
    with transacao(db_path) as conexao:
        itens = conexao.execute(
            """
            SELECT e.id, e.data_entrada
            FROM fila_ar f
            JOIN equipamentos e ON e.id = f.equipamento_id
            """
        ).fetchall()
        if not itens:
            return 0

        ref = (referencia_ar or "").strip()
        for item in itens:
            conexao.execute(
                """
                UPDATE equipamentos
                SET status = 'SAIU', atualizado_em = datetime('now', 'localtime')
                WHERE id = ?
                """,
                (item["id"],),
            )
            conexao.execute(
                """
                INSERT INTO movimentacoes
                    (equipamento_id, tipo, data_entrada_ref, referencia_ar, observacao, usuario_id)
                VALUES (?, 'SAIDA', ?, ?, 'Saída confirmada ao limpar fila', ?)
                """,
                (item["id"], item["data_entrada"], ref, usuario_id),
            )

        conexao.execute("DELETE FROM fila_ar")
        return len(itens)


def criar_usuario(db_path, nome, login, senha, perfil="operador"):
    from app.db import gerar_hash, transacao

    nome = (nome or "").strip()
    login = (login or "").strip().lower()
    perfil = (perfil or "operador").strip().lower()

    if not nome or not login:
        raise ValueError("Nome e login são obrigatórios.")
    if len(senha or "") < 8:
        raise ValueError(
            "A senha inicial precisa ter pelo menos 8 caracteres.")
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
    from app.db import transacao

    if usuario_id == admin_logado_id:
        raise ValueError(
            "Você não pode desativar a própria conta enquanto está logado.")

    with transacao(db_path) as conexao:
        alvo = conexao.execute(
            "SELECT id, ativo FROM usuarios WHERE id = ?", (usuario_id,)
        ).fetchone()
        if alvo is None:
            raise ValueError("Usuário não encontrado.")
        novo_status = 0 if alvo["ativo"] else 1
        conexao.execute(
            "UPDATE usuarios SET ativo = ? WHERE id = ?", (
                novo_status, usuario_id)
        )
        return novo_status


def redefinir_senha_usuario(db_path, usuario_id, nova_senha):
    from app.db import gerar_hash, transacao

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
