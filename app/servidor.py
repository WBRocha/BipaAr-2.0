import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from app.db import conferir_senha, garantir_admin, gerar_hash, iniciar_banco, transacao
from app.paginas import aviso, ok, pagina
from app.regras import REGRA_FILA

RAIZ = Path(__file__).resolve().parent.parent
CSS = (Path(__file__).resolve().parent / "static" / "estilo.css").read_text(encoding="utf-8")


class Estado:
    def __init__(self, pasta_dados: Path):
        self.pasta = Path(pasta_dados)
        self.db_path = self.pasta / "bipaar.db"
        self.sessoes = {}
        self.senha_inicial = None
        iniciar_banco(self.db_path)
        senha = garantir_admin(self.db_path)
        if senha:
            self.senha_inicial = senha
            (self.pasta / "senha_inicial.txt").write_text(
                "Login: admin\nSenha: " + senha + "\n",
                encoding="utf-8",
            )

    def usuario(self, token):
        sessao = self.sessoes.get(token)
        if not sessao or not sessao.get("usuario_id"):
            return None
        with transacao(self.db_path) as conexao:
            usuario = conexao.execute(
                "SELECT id, nome, login, perfil, ativo FROM usuarios WHERE id = ?",
                (sessao["usuario_id"],),
            ).fetchone()
        if usuario is None or not usuario["ativo"]:
            self.sessoes.pop(token, None)
            return None
        return usuario


def preparar(pasta_dados: Path | None = None) -> Estado:
    return Estado(Path(pasta_dados) if pasta_dados else RAIZ / "data")


def criar_handler(estado: Estado):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self._responder()

        def do_POST(self):
            self._responder()

        def log_message(self, formato, *args):
            return

        def _responder(self):
            caminho = urlparse(self.path).path
            if caminho == "/static/estilo.css" and self.command == "GET":
                self._enviar(200, CSS, "text/css; charset=utf-8")
                return

            token = self._cookies().get("bipaar", "")
            usuario = estado.usuario(token)
            csrf = estado.sessoes.get(token, {}).get("csrf", "")
            formulario = self._formulario() if self.command == "POST" else {}

            if self.command == "POST" and caminho != "/login":
                if not usuario or not secrets.compare_digest(formulario.get("csrf", ""), csrf):
                    self._html(400, pagina("Pedido recusado", "<h1>Pedido recusado</h1><p>Atualize a página e tente de novo.</p>", usuario, csrf))
                    return

            if caminho in ("/", "/login") and self.command == "GET":
                if usuario and caminho == "/":
                    self._redirecionar("/painel")
                    return
                if caminho == "/":
                    self._redirecionar("/login")
                    return
                self._login()
                return

            if caminho == "/login" and self.command == "POST":
                self._entrar(formulario)
                return

            if caminho == "/sair" and self.command == "POST":
                estado.sessoes.pop(token, None)
                self._redirecionar("/login", apagar_cookie=True)
                return

            if not usuario:
                self._redirecionar("/login")
                return

            if caminho == "/painel":
                corpo = f"""
                <h1>Painel</h1>
                <p>O servidor desta versão já exige login. Consulta, cadastro e a planilha entram nas próximas etapas. A planilha original não é lida nem alterada aqui.</p>
                <div class="grade">
                  <a class="cartao" href="/fila"><h2>Fila da AR</h2><p>{REGRA_FILA}</p></a>
                  <a class="cartao" href="/edocs"><h2>e-Docs</h2><p>O preenchimento da AR vai rodar no navegador deste computador, depois da sua conferência.</p></a>
                  <a class="cartao" href="/consulta"><h2>Consulta</h2><p>A busca de equipamentos começa depois da importação de teste.</p></a>
                </div>
                """
                self._html(200, pagina("Painel", corpo, usuario, csrf))
                return

            if caminho in ("/consulta", "/cadastro", "/historico"):
                etapa = {"/consulta": "3", "/cadastro": "3", "/historico": "6"}[caminho]
                titulo = {"/consulta": "Consulta", "/cadastro": "Cadastro", "/historico": "Histórico"}[caminho]
                corpo = f"<h1>{titulo}</h1><p>Esta tela entra na etapa {etapa}. Nenhum equipamento é consultado ou gravado por aqui ainda.</p>"
                self._html(200, pagina(titulo, corpo, usuario, csrf))
                return

            if caminho == "/fila":
                corpo = f"""
                <h1>Fila da AR</h1>
                {aviso(REGRA_FILA)}
                <p>Nesta etapa a fila ainda não guarda equipamentos. O botão abaixo é o único comando que, nas próximas etapas, poderá esvaziá-la. Não existe limpeza automática.</p>
                <button type="button" disabled>Limpar fila</button>
                <p class="nota">O botão fica inativo até a fila existir e você confirmar que a AR deu certo.</p>
                """
                self._html(200, pagina("Fila", corpo, usuario, csrf))
                return

            if caminho == "/edocs":
                corpo = f"""
                <h1>e-Docs</h1>
                <ol>
                  <li>O agente deste computador preenche a tabela da AR no Edge.</li>
                  <li>Você confere o documento na tela do e-Docs.</li>
                  <li>Se deu certo, você confirma. Se deu erro, nada é movido e a fila continua.</li>
                </ol>
                <p>{REGRA_FILA}</p>
                """
                self._html(200, pagina("e-Docs", corpo, usuario, csrf))
                return

            if caminho == "/usuarios":
                if usuario["perfil"] != "admin":
                    self._html(403, pagina("Sem permissão", "<h1>Sem permissão</h1><p>Sua conta não pode abrir esta tela.</p>", usuario, csrf))
                    return
                with transacao(estado.db_path) as conexao:
                    lista = conexao.execute(
                        "SELECT nome, login, perfil, ativo FROM usuarios ORDER BY nome"
                    ).fetchall()
                linhas = "".join(
                    "<tr><td>{nome}</td><td>{login}</td><td>{perfil}</td><td>{ativo}</td></tr>".format(
                        nome=_esc(item["nome"]),
                        login=_esc(item["login"]),
                        perfil=_esc(item["perfil"]),
                        ativo="sim" if item["ativo"] else "não",
                    )
                    for item in lista
                )
                corpo = f"""
                <h1>Usuários</h1>
                <p>O primeiro acesso é o administrador criado neste computador. Incluir outras pessoas fica para a etapa de permissões.</p>
                <table>
                  <thead><tr><th>Nome</th><th>Login</th><th>Perfil</th><th>Ativo</th></tr></thead>
                  <tbody>{linhas}</tbody>
                </table>
                """
                self._html(200, pagina("Usuários", corpo, usuario, csrf))
                return

            if caminho == "/senha" and self.command == "GET":
                self._html(200, pagina("Trocar senha", self._form_senha(), usuario, csrf))
                return

            if caminho == "/senha" and self.command == "POST":
                self._trocar_senha(usuario, csrf, formulario)
                return

            self._html(404, pagina("Não encontrado", "<h1>Não encontrado</h1><p>Esta página não existe.</p>", usuario, csrf))

        def _login(self, erro=""):
            csrf = secrets.token_urlsafe(32)
            token = secrets.token_urlsafe(32)
            estado.sessoes[token] = {"usuario_id": None, "csrf": csrf}
            corpo = f"""
            <section class="cartao estreito">
              <h1>BipaAR 2.0</h1>
              <p>Entre com o usuário deste computador central.</p>
              {aviso(erro)}
              <form method="post">
                <input type="hidden" name="csrf" value="{csrf}">
                <label for="login">Login</label>
                <input id="login" name="login" autocomplete="username" required>
                <label for="senha">Senha</label>
                <input id="senha" name="senha" type="password" autocomplete="current-password" required>
                <button type="submit">Entrar</button>
              </form>
            </section>
            """
            self._html(200 if not erro else 401, pagina("Entrar", corpo), cookie=token)
            return

        def _entrar(self, formulario):
            token = self._cookies().get("bipaar", "")
            sessao = estado.sessoes.get(token)
            if not sessao or not secrets.compare_digest(formulario.get("csrf", ""), sessao.get("csrf", "")):
                self._html(400, pagina("Pedido recusado", "<h1>Pedido recusado</h1><p>Abra a tela de entrada de novo.</p>"))
                return
            with transacao(estado.db_path) as conexao:
                usuario = conexao.execute(
                    "SELECT * FROM usuarios WHERE login = ?",
                    (formulario.get("login", "").strip(),),
                ).fetchone()
            if (
                usuario is None
                or not usuario["ativo"]
                or not conferir_senha(formulario.get("senha", ""), usuario["senha_hash"])
            ):
                self._login("Login ou senha incorretos.")
                return
            sessao["usuario_id"] = usuario["id"]
            sessao["csrf"] = secrets.token_urlsafe(32)
            self._redirecionar("/painel")

        def _form_senha(self, erro="", mensagem=""):
            return f"""
            <section class="cartao estreito">
              <h1>Trocar senha</h1>
              {aviso(erro)}
              {ok(mensagem)}
              <form method="post">
                <input type="hidden" name="csrf" value="{self._csrf_atual()}">
                <label for="atual">Senha atual</label>
                <input id="atual" name="atual" type="password" autocomplete="current-password" required>
                <label for="nova">Nova senha</label>
                <input id="nova" name="nova" type="password" autocomplete="new-password" minlength="8" required>
                <label for="repetir">Repetir a nova senha</label>
                <input id="repetir" name="repetir" type="password" autocomplete="new-password" minlength="8" required>
                <button type="submit">Salvar senha</button>
              </form>
            </section>
            """

        def _trocar_senha(self, usuario, csrf, formulario):
            nova = formulario.get("nova", "")
            if len(nova) < 8:
                self._html(400, pagina("Trocar senha", self._form_senha("A nova senha precisa ter pelo menos 8 caracteres."), usuario, csrf))
                return
            if nova != formulario.get("repetir", ""):
                self._html(400, pagina("Trocar senha", self._form_senha("A confirmação não confere com a nova senha."), usuario, csrf))
                return
            with transacao(estado.db_path) as conexao:
                atual = conexao.execute(
                    "SELECT senha_hash FROM usuarios WHERE id = ?",
                    (usuario["id"],),
                ).fetchone()
                if not conferir_senha(formulario.get("atual", ""), atual["senha_hash"]):
                    self._html(401, pagina("Trocar senha", self._form_senha("A senha atual está incorreta."), usuario, csrf))
                    return
                conexao.execute(
                    "UPDATE usuarios SET senha_hash = ? WHERE id = ?",
                    (gerar_hash(nova), usuario["id"]),
                )
            self._html(200, pagina("Trocar senha", self._form_senha(mensagem="Senha alterada."), usuario, csrf))

        def _csrf_atual(self):
            token = self._cookies().get("bipaar", "")
            return estado.sessoes.get(token, {}).get("csrf", "")

        def _cookies(self):
            resultado = {}
            for parte in self.headers.get("Cookie", "").split(";"):
                if "=" in parte:
                    chave, valor = parte.strip().split("=", 1)
                    resultado[chave] = valor
            return resultado

        def _formulario(self):
            tamanho = int(self.headers.get("Content-Length", "0") or "0")
            if tamanho > 20_000:
                return {}
            bruto = self.rfile.read(tamanho).decode("utf-8", errors="replace")
            return {chave: valores[-1] for chave, valores in parse_qs(bruto).items()}

        def _redirecionar(self, destino, apagar_cookie=False):
            self.send_response(302)
            self.send_header("Location", destino)
            if apagar_cookie:
                self.send_header("Set-Cookie", "bipaar=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0")
            self.end_headers()

        def _html(self, status, corpo, cookie=None):
            self._enviar(status, corpo, "text/html; charset=utf-8", cookie)

        def _enviar(self, status, corpo, tipo, cookie=None):
            conteudo = corpo.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(conteudo)))
            self.send_header("X-Content-Type-Options", "nosniff")
            if cookie:
                self.send_header("Set-Cookie", f"bipaar={cookie}; HttpOnly; SameSite=Lax; Path=/")
            self.end_headers()
            self.wfile.write(conteudo)

    return Handler


def _esc(texto):
    from html import escape
    return escape(texto)


def servir(estado: Estado, host="0.0.0.0", porta=5000) -> ThreadingHTTPServer:
    servidor = ThreadingHTTPServer((host, porta), criar_handler(estado))
    return servidor
