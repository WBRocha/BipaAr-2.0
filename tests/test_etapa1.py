import tempfile
import threading
import unittest
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode

from app.db import gerar_hash, transacao
from app.regras import REGRA_FILA
from app.servidor import preparar, servir


class Etapa1(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.estado = preparar(Path(self.pasta.name))
        self.servidor = servir(self.estado, host="127.0.0.1", porta=0)
        self.thread = threading.Thread(
            target=self.servidor.serve_forever, daemon=True)
        self.thread.start()
        porta = self.servidor.server_address[1]
        self.cookies = CookieJar()
        self.cliente = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cookies))
        self.base = f"http://127.0.0.1:{porta}"

    def tearDown(self):
        self.servidor.shutdown()
        self.servidor.server_close()
        self.pasta.cleanup()

    def abrir(self, caminho, dados=None):
        url = self.base + caminho
        if dados is None:
            pedido = urllib.request.Request(url)
        else:
            pedido = urllib.request.Request(
                url, data=urlencode(dados).encode("utf-8"))
        try:
            with self.cliente.open(pedido) as resposta:
                return resposta.status, resposta.read().decode("utf-8"), resposta.geturl()
        except HTTPError as erro:
            try:
                return erro.code, erro.read().decode("utf-8"), erro.geturl()
            finally:
                erro.close()

    def csrf(self, html):
        marcador = 'name="csrf" value="'
        inicio = html.index(marcador) + len(marcador)
        return html[inicio:html.index('"', inicio)]

    def entrar(self, login="admin", senha=None):
        _, html, _ = self.abrir("/login")
        return self.abrir(
            "/login",
            {"csrf": self.csrf(html), "login": login,
             "senha": senha or self.estado.senha_inicial},
        )

    def test_tela_inicial_pede_login(self):
        status, html, url = self.abrir("/")
        self.assertEqual(status, 200)
        self.assertTrue(url.endswith("/login"))
        self.assertIn("BipaAR 2.0", html)

    def test_senha_errada_nao_entra(self):
        _, html, _ = self.abrir("/login")
        status, pagina, _ = self.abrir(
            "/login",
            {"csrf": self.csrf(html), "login": "admin", "senha": "errada"},
        )
        self.assertEqual(status, 401)
        self.assertIn("Login ou senha incorretos.", pagina)

    def test_login_abre_o_painel(self):
        status, html, url = self.entrar()
        self.assertEqual(status, 200)
        self.assertTrue(url.endswith("/painel"))
        self.assertIn("Painel", html)
        self.assertIn(REGRA_FILA, html)

    def test_fila_explica_que_so_o_botao_limpa(self):
        self.entrar()
        status, html, _ = self.abrir("/fila")
        self.assertEqual(status, 200)
        self.assertIn(REGRA_FILA, html)
        self.assertIn("Limpar fila", html)
        self.assertIn("disabled", html)

    def test_nao_existe_limpeza_automatica(self):
        self.entrar()
        _, html, _ = self.abrir("/fila")
        status, _, _ = self.abrir("/fila/limpar", {"csrf": self.csrf(html)})
        self.assertEqual(status, 400)

    def test_usuario_comum_nao_ve_usuarios(self):
        with transacao(self.estado.db_path) as conexao:
            conexao.execute(
                "INSERT INTO usuarios (nome, login, senha_hash, perfil) VALUES (?, ?, ?, 'operador')",
                ("Operador", "operador", gerar_hash("senha-operador")),
            )
        self.entrar()
        _, html, _ = self.abrir("/painel")
        self.abrir("/sair", {"csrf": self.csrf(html)})
        status, _, url = self.entrar("operador", "senha-operador")
        self.assertTrue(url.endswith("/painel"))
        status, pagina, _ = self.abrir("/usuarios")
        self.assertEqual(status, 403)
        self.assertNotIn("<td>admin</td>", pagina)


if __name__ == "__main__":
    unittest.main()
