import tempfile
import unittest
from pathlib import Path

from app.db import conectar, garantir_admin, iniciar_banco, transacao
from app.regras import normalizar_serie
from app.servicos import (
    adicionar_na_fila,
    buscar_equipamentos,
    cadastrar_equipamento,
    limpar_fila_confirmada,
    listar_fila,
)


class Etapa2Banco(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.db_path = Path(self.pasta.name) / "bipaar.db"
        iniciar_banco(self.db_path)

    def tearDown(self):
        self.pasta.cleanup()

    def test_modo_wal_ativo(self):
        conexao = conectar(self.db_path)
        try:
            modo = conexao.execute("PRAGMA journal_mode").fetchone()[0]
            self.assertEqual(modo.lower(), "wal")
        finally:
            conexao.close()

    def test_normalizar_serie(self):
        self.assertEqual(normalizar_serie("  abc  123-x  "), "ABC 123-X")

    def test_cadastro_e_fila_preservam_data_entrada(self):
        with transacao(self.db_path) as conexao:
            conexao.execute(
                "INSERT INTO equipamentos (numero_serie, modelo, data_entrada) VALUES (?, ?, ?)",
                ("SN001", "Notebook", "2026-12-20 09:00:00"),
            )
            equip = conexao.execute(
                "SELECT id, data_entrada FROM equipamentos WHERE numero_serie = ?",
                ("SN001",),
            ).fetchone()
            conexao.execute(
                "INSERT INTO fila_ar (equipamento_id) VALUES (?)",
                (equip["id"],),
            )
            conexao.execute(
                "INSERT INTO movimentacoes (equipamento_id, tipo, data_entrada_ref) VALUES (?, ?, ?)",
                (equip["id"], "ENTRADA", equip["data_entrada"]),
            )
            mov = conexao.execute(
                "SELECT tipo, data_entrada_ref FROM movimentacoes WHERE equipamento_id = ?",
                (equip["id"],),
            ).fetchone()

        self.assertEqual(mov["tipo"], "ENTRADA")
        self.assertEqual(mov["data_entrada_ref"], "2026-12-20 09:00:00")


class Etapa2Servicos(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.db_path = Path(self.pasta.name) / "bipaar.db"
        iniciar_banco(self.db_path)
        garantir_admin(self.db_path)
        with transacao(self.db_path) as conexao:
            self.admin_id = conexao.execute(
                "SELECT id FROM usuarios WHERE login = 'admin'"
            ).fetchone()["id"]

    def tearDown(self):
        self.pasta.cleanup()

    def test_fluxo_cadastro_busca_fila_e_saida(self):
        equip = cadastrar_equipamento(
            self.db_path, "  sn-100  ", "Chromebook", self.admin_id, patrimonio="PT-9"
        )
        self.assertEqual(equip["numero_serie"], "SN-100")

        achados = buscar_equipamentos(self.db_path, "sn-100")
        self.assertEqual(len(achados), 1)

        adicionar_na_fila(self.db_path, equip["id"], self.admin_id)
        self.assertEqual(len(listar_fila(self.db_path)), 1)

        removidos = limpar_fila_confirmada(
            self.db_path, self.admin_id, "AR-2026-01")
        self.assertEqual(removidos, 1)
        self.assertEqual(listar_fila(self.db_path), [])

        with transacao(self.db_path) as conexao:
            saida = conexao.execute(
                "SELECT tipo, data_entrada_ref, referencia_ar FROM movimentacoes WHERE tipo = 'SAIDA'"
            ).fetchone()
        self.assertEqual(saida["data_entrada_ref"], equip["data_entrada"])
        self.assertEqual(saida["referencia_ar"], "AR-2026-01")


if __name__ == "__main__":
    unittest.main()
