import tempfile
import unittest
from pathlib import Path

from app.db import conferir_senha, garantir_admin, iniciar_banco, transacao
from app.servicos import (
    alternar_status_usuario,
    criar_usuario,
    redefinir_senha_usuario,
)


class Etapa4Usuarios(unittest.TestCase):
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

    def test_criar_usuario_operador_e_bloquear_duplicado(self):
        novo = criar_usuario(self.db_path, "João Silva",
                             "joao", "SenhaForte123", "operador")
        self.assertEqual(novo["perfil"], "operador")
        with self.assertRaises(ValueError):
            criar_usuario(self.db_path, "Outro João", "joao",
                          "SenhaForte123", "operador")

    def test_admin_nao_pode_se_desativar(self):
        with self.assertRaises(ValueError):
            alternar_status_usuario(self.db_path, self.admin_id, self.admin_id)

    def test_desativar_e_reativar_usuario(self):
        op = criar_usuario(self.db_path, "Maria", "maria",
                           "SenhaForte123", "operador")
        self.assertEqual(alternar_status_usuario(
            self.db_path, op["id"], self.admin_id), 0)
        self.assertEqual(alternar_status_usuario(
            self.db_path, op["id"], self.admin_id), 1)

    def test_redefinir_senha_usuario(self):
        op = criar_usuario(self.db_path, "Carlos", "carlos",
                           "SenhaAntiga1", "operador")
        redefinir_senha_usuario(self.db_path, op["id"], "SenhaNova456")
        with transacao(self.db_path) as conexao:
            senha_hash = conexao.execute(
                "SELECT senha_hash FROM usuarios WHERE id = ?", (op["id"],)
            ).fetchone()["senha_hash"]
        self.assertTrue(conferir_senha("SenhaNova456", senha_hash))


if __name__ == "__main__":
    unittest.main()
