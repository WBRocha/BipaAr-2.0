import tempfile
import unittest
from pathlib import Path

from app.db import garantir_admin, iniciar_banco, transacao
from app.servicos import (
    adicionar_na_fila,
    cadastrar_equipamento,
    limpar_fila_confirmada,
    listar_fila,
)


class Etapa3Fila(unittest.TestCase):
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

    def test_remover_item_da_fila_sem_apagar_equipamento(self):
        equip = cadastrar_equipamento(
            self.db_path, "SN-301", "Notebook", self.admin_id
        )
        adicionar_na_fila(self.db_path, equip["id"], self.admin_id)
        self.assertEqual(len(listar_fila(self.db_path)), 1)

        with transacao(self.db_path) as conexao:
            conexao.execute(
                "DELETE FROM fila_ar WHERE equipamento_id = ?",
                (equip["id"],),
            )
            continua = conexao.execute(
                "SELECT id FROM equipamentos WHERE id = ?",
                (equip["id"],),
            ).fetchone()

        self.assertEqual(listar_fila(self.db_path), [])
        self.assertIsNotNone(continua)

    def test_limpar_fila_exige_confirmacao_e_registra_ar(self):
        equip1 = cadastrar_equipamento(
            self.db_path, "SN-302", "Monitor", self.admin_id
        )
        equip2 = cadastrar_equipamento(
            self.db_path, "SN-303", "Desktop", self.admin_id
        )
        adicionar_na_fila(self.db_path, equip1["id"], self.admin_id)
        adicionar_na_fila(self.db_path, equip2["id"], self.admin_id)

        removidos = limpar_fila_confirmada(
            self.db_path, self.admin_id, "AR-2026-99")
        self.assertEqual(removidos, 2)
        self.assertEqual(listar_fila(self.db_path), [])

        with transacao(self.db_path) as conexao:
            saidas = conexao.execute(
                "SELECT equipamento_id, referencia_ar, data_entrada_ref FROM movimentacoes WHERE tipo = 'SAIDA'"
            ).fetchall()

        self.assertEqual(len(saidas), 2)
        self.assertEqual({s["referencia_ar"] for s in saidas}, {"AR-2026-99"})


if __name__ == "__main__":
    unittest.main()
