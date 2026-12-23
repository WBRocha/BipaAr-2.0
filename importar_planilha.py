from pathlib import Path
import openpyxl

from app.db import garantir_admin, iniciar_banco, transacao


def normalizar_serie(valor: str) -> str:
    return "".join(str(valor or "").upper().split())


RAIZ = Path(__file__).resolve().parent
PLANILHA = RAIZ / "Controle de Ativos TIC - APP (11).xlsx"
DB_PATH = RAIZ / "data" / "bipaar.db"


def _texto(valor) -> str:
    if valor is None:
        return ""
    return str(valor).strip()


def preparar_schema(conexao):
    """Garante colunas extras e tabela de opções sem apagar dados existentes."""
    colunas = {
        row["name"]
        for row in conexao.execute("PRAGMA table_info(equipamentos)").fetchall()
    }
    for nova in ("situacao", "localizacao_atual", "origem"):
        if nova not in colunas:
            conexao.execute(
                f"ALTER TABLE equipamentos ADD COLUMN {nova} TEXT NOT NULL DEFAULT ''"
            )

    conexao.execute(
        """
        CREATE TABLE IF NOT EXISTS opcoes_cadastro (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            categoria TEXT NOT NULL,
            valor TEXT NOT NULL,
            UNIQUE(categoria, valor)
        )
        """
    )


def salvar_opcao(conexao, categoria: str, valor: str):
    valor = _texto(valor)
    if not valor:
        return
    conexao.execute(
        "INSERT OR IGNORE INTO opcoes_cadastro (categoria, valor) VALUES (?, ?)",
        (categoria, valor),
    )


def importar():
    if not PLANILHA.exists():
        raise FileNotFoundError(f"Planilha não encontrada: {PLANILHA}")

    iniciar_banco(DB_PATH)
    garantir_admin(DB_PATH)

    wb = openpyxl.load_workbook(PLANILHA, read_only=True, data_only=True)

    with transacao(DB_PATH) as conexao:
        preparar_schema(conexao)
        admin = conexao.execute(
            "SELECT id FROM usuarios WHERE login = 'admin'"
        ).fetchone()
        admin_id = admin["id"] if admin else 1

        # 1. Catálogo de Equipamentos
        if "Equipamentos" in wb.sheetnames:
            ws = wb["Equipamentos"]
            for i, row in enumerate(ws.iter_rows(values_only=True)):
                if i == 0:
                    continue
                if row and row[0]:
                    salvar_opcao(conexao, "equipamento", row[0])

        # 2. Catálogo de Unidades (alimenta Localização Atual e Origem)
        if "Unidade" in wb.sheetnames:
            ws = wb["Unidade"]
            for i, row in enumerate(ws.iter_rows(values_only=True)):
                if i == 0:
                    continue
                if row and len(row) > 1 and row[1]:
                    salvar_opcao(conexao, "localizacao", row[1])
                    salvar_opcao(conexao, "origem", row[1])

        # 3. Cadastro (1.350 linhas)
        ws = wb["Cadastro"]
        importados = 0
        ignorados = 0
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i == 0:
                continue
            patrimonio = _texto(row[0] if len(row) > 0 else "")
            serie_bruta = _texto(row[1] if len(row) > 1 else "")
            equipamento = _texto(row[2] if len(row) > 2 else "")
            situacao = _texto(row[3] if len(row) > 3 else "") or "EM ESTOQUE"
            localizacao = _texto(row[4] if len(row) > 4 else "")
            origem = _texto(row[5] if len(row) > 5 else "")
            obs = _texto(row[6] if len(row) > 6 else "")
            data_val = _texto(row[7] if len(row) > 7 else "")

            if not (patrimonio or serie_bruta or equipamento):
                continue

            # Garante que toda opção existente na planilha apareça nos menus
            salvar_opcao(conexao, "equipamento", equipamento)
            salvar_opcao(conexao, "situacao", situacao)
            salvar_opcao(conexao, "localizacao", localizacao)
            salvar_opcao(conexao, "origem", origem)

            serie_norm = normalizar_serie(serie_bruta) if serie_bruta else ""
            chave_serie = serie_norm or f"PAT-{patrimonio}"

            existente = conexao.execute(
                "SELECT id FROM equipamentos WHERE numero_serie = ?",
                (chave_serie,),
            ).fetchone()
            if existente:
                ignorados += 1
                continue

            status_interno = "EM_ESTOQUE" if "ESTOQUE" in situacao.upper() else "SAIU"

            conexao.execute(
                """
                INSERT INTO equipamentos (
                    numero_serie, patrimonio, modelo, marca, observacoes,
                    status, data_entrada, criado_por,
                    situacao, localizacao_atual, origem
                ) VALUES (?, ?, ?, '', ?, ?, COALESCE(NULLIF(?, ''), datetime('now', 'localtime')), ?, ?, ?, ?)
                """,
                (
                    chave_serie,
                    patrimonio,
                    equipamento,
                    obs,
                    status_interno,
                    data_val,
                    admin_id,
                    situacao,
                    localizacao,
                    origem,
                ),
            )
            importados += 1

    wb.close()
    print(
        f"Importação concluída: {importados} importado(s), {ignorados} ignorado(s) (já existiam).")


if __name__ == "__main__":
    importar()
