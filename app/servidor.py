import json
import mimetypes
import os
import secrets
import ssl
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

from app.db import conferir_senha, garantir_admin, gerar_hash, iniciar_banco, transacao
from app.paginas import aviso, ok, pagina
from app.regras import REGRA_FILA
from app.servicos import (
    adicionar_na_fila,
    alternar_status_usuario,
    atualizar_campos_extra_equipamento,
    buscar_equipamento_por_id,
    buscar_equipamentos,
    cadastrar_equipamento,
    criar_usuario,
    editar_equipamento,
    excluir_equipamento,
    excluir_usuario,
    exportar_historico_csv,
    limpar_fila_confirmada,
    listar_fila,
    listar_historico,
    listar_opcoes_cadastro,
    obter_duplicados,
    redefinir_senha_usuario,
    remover_da_fila,
    salvar_opcao_cadastro,
)

RAIZ = Path(__file__).resolve().parent.parent
PASTA_STATIC = Path(__file__).resolve().parent / "static"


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

        def _servir_static(self, nome_arq: str) -> bool:
            nome_limpo = os.path.basename(nome_arq)
            caminho_arq = PASTA_STATIC / nome_limpo
            if not caminho_arq.is_file():
                return False
            ext = caminho_arq.suffix.lower()
            tipos = {
                ".css": "text/css; charset=utf-8",
                ".js": "application/javascript; charset=utf-8",
                ".json": "application/manifest+json; charset=utf-8",
                ".png": "image/png",
                ".ico": "image/x-icon",
                ".svg": "image/svg+xml",
            }
            content_type = (
                tipos.get(ext)
                or mimetypes.guess_type(str(caminho_arq))[0]
                or "application/octet-stream"
            )
            dados = caminho_arq.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(dados)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "public, max-age=86400")
            self.end_headers()
            self.wfile.write(dados)
            return True

        def _responder(self):
            analisado = urlparse(self.path)
            caminho = analisado.path
            parametros = parse_qs(analisado.query)

            # Arquivos públicos (CSS, manifest.json, ícones) ANTES da verificação de login
            if caminho == "/favicon.ico" and self.command == "GET":
                if self._servir_static("icone.ico"):
                    return
                self.send_response(204)
                self.end_headers()
                return

            if caminho.startswith("/static/") and self.command == "GET":
                if self._servir_static(caminho[len("/static/"):]):
                    return
                self.send_response(404)
                self.end_headers()
                return

            token = self._cookies().get("bipaar", "")
            usuario = estado.usuario(token)
            csrf = estado.sessoes.get(token, {}).get("csrf", "")
            formulario = self._formulario() if self.command == "POST" else {}

            if self.command == "POST" and caminho != "/login":
                if not usuario or not secrets.compare_digest(
                    formulario.get("csrf", ""), csrf
                ):
                    self._html(
                        400,
                        pagina(
                            "Pedido recusado",
                            '<div class="card"><h2>Pedido recusado</h2><p>Atualize a página e tente de novo.</p></div>',
                            usuario,
                            csrf,
                        ),
                    )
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
                fila_qtd = len(listar_fila(estado.db_path))
                total_equip = len(buscar_equipamentos(estado.db_path, ""))
                total_areas = 8 if usuario["perfil"] == "admin" else 6
                corpo = f"""
                <section class="hero">
                  <div class="eyebrow">VISÃO GERAL</div>
                  <h2>Painel</h2>
                  <p>O servidor desta versão já exige login e grava equipamentos no banco local. A planilha original não é lida nem alterada aqui.</p>
                </section>

                <section class="grid-cards">
                  <a class="action-card" href="/cadastro">
                    <div>
                      <span class="action-icon" aria-hidden="true">💻</span>
                      <h3>Cadastro</h3>
                      <p>Registre novos equipamentos com número de série, patrimônio e modelo.</p>
                    </div>
                    <span class="action-arrow" aria-hidden="true">→</span>
                  </a>

                  <a class="action-card" href="/consulta">
                    <div>
                      <span class="action-icon" aria-hidden="true">🔍</span>
                      <h3>Consulta</h3>
                      <p>Busque, edite equipamentos e envie para a fila da AR.</p>
                    </div>
                    <span class="action-arrow" aria-hidden="true">→</span>
                  </a>

                  <a class="action-card" href="/fila">
                    <div>
                      <span class="action-icon" aria-hidden="true">☑</span>
                      <h3>Fila da AR ({fila_qtd})</h3>
                      <p>{_esc(REGRA_FILA)}</p>
                    </div>
                    <span class="action-arrow" aria-hidden="true">→</span>
                  </a>

                  <a class="action-card" href="/edocs">
                    <div>
                      <span class="action-icon" aria-hidden="true">📄</span>
                      <h3>e-Docs</h3>
                      <p>O preenchimento da AR vai rodar no navegador deste computador, depois da sua conferência.</p>
                    </div>
                    <span class="action-arrow" aria-hidden="true">→</span>
                  </a>
                </section>

                <section class="grid-stats">
                  <div class="stat-card">
                    <div class="stat-value">{total_equip}</div>
                    <div class="stat-label">Equipamentos cadastrados nesta aplicação</div>
                  </div>
                  <div class="stat-card">
                    <div class="stat-value">{fila_qtd}</div>
                    <div class="stat-label">Itens na fila da AR</div>
                  </div>
                  <div class="stat-card">
                    <div class="stat-value">{total_areas}</div>
                    <div class="stat-label">Áreas de navegação</div>
                  </div>
                </section>
                """
                self._html(200, pagina("Painel", corpo, usuario, csrf))
                return

            if caminho == "/cadastro" and self.command == "GET":
                self._html(
                    200,
                    pagina("Cadastro", self._form_cadastro(
                        csrf), usuario, csrf),
                )
                return

            if caminho == "/cadastro" and self.command == "POST":
                self._cadastrar(usuario, csrf, formulario)
                return

            if caminho == "/consulta" and self.command == "GET":
                termo = parametros.get("q", [""])[-1]
                self._html(
                    200,
                    pagina("Consulta", self._tela_consulta(
                        csrf, termo), usuario, csrf),
                )
                return

            if caminho == "/equipamentos/editar" and self.command == "GET":
                bruto_id = parametros.get("id", [""])[-1].strip()
                if not bruto_id.isdigit():
                    self._redirecionar("/consulta")
                    return
                equip = buscar_equipamento_por_id(
                    estado.db_path, int(bruto_id))
                if not equip:
                    self._html(
                        404,
                        pagina(
                            "Não encontrado",
                            '<div class="card"><h2>Equipamento não encontrado</h2></div>',
                            usuario,
                            csrf,
                        ),
                    )
                    return
                self._html(
                    200,
                    pagina(
                        "Editar Equipamento",
                        self._form_editar_equipamento(csrf, equip),
                        usuario,
                        csrf,
                    ),
                )
                return

            if caminho == "/equipamentos/editar" and self.command == "POST":
                self._editar_equipamento(usuario, csrf, formulario)
                return

            if caminho == "/equipamentos/excluir" and self.command == "POST":
                self._excluir_equipamento(usuario, csrf, formulario)
                return

            if caminho == "/fila" and self.command == "GET":
                escopo = parametros.get("escopo", ["minha"])[-1]
                termo = parametros.get("q", [""])[-1]
                self._html(
                    200,
                    pagina(
                        "Fila da AR",
                        self._tela_fila(
                            csrf, usuario, escopo=escopo, termo=termo),
                        usuario,
                        csrf,
                    ),
                )
                return

            if caminho == "/api/fila" and self.command == "GET":
                escopo_pedido = parametros.get("escopo", ["minha"])[-1]
                escopo = (
                    "geral"
                    if escopo_pedido == "geral" and usuario["perfil"] == "admin"
                    else "minha"
                )
                alvo = None if escopo == "geral" else usuario["id"]
                itens = listar_fila(estado.db_path, alvo)
                dados = [
                    {
                        "id": item["id"],
                        "numero_serie": item["numero_serie"],
                        "patrimonio": item["patrimonio"],
                        "modelo": item["modelo"],
                        "situacao": item["situacao"] if "situacao" in item.keys() else "",
                        "localizacao_atual": item["localizacao_atual"] if "localizacao_atual" in item.keys() else "",
                        "origem": item["origem"] if "origem" in item.keys() else "",
                        "data_entrada": item["data_entrada"],
                    }
                    for item in itens
                ]
                self._enviar(
                    200,
                    json.dumps(
                        {"usuario": usuario["login"],
                            "escopo": escopo, "itens": dados},
                        ensure_ascii=False,
                    ),
                    "application/json; charset=utf-8",
                )
                return

            if caminho == "/fila/adicionar" and self.command == "POST":
                self._fila_adicionar(usuario, csrf, formulario)
                return

            if caminho == "/fila/remover" and self.command == "POST":
                self._fila_remover(usuario, csrf, formulario)
                return

            if caminho == "/fila/limpar" and self.command == "POST":
                self._fila_limpar(usuario, csrf, formulario)
                return

            if caminho == "/historico" and self.command == "GET":
                termo = parametros.get("q", [""])[-1]
                self._html(
                    200,
                    pagina("Histórico", self._tela_historico(
                        termo), usuario, csrf),
                )
                return

            if caminho == "/historico/exportar" and self.command == "GET":
                termo = parametros.get("q", [""])[-1]
                conteudo_csv = exportar_historico_csv(
                    estado.db_path, termo).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header(
                    "Content-Disposition",
                    'attachment; filename="historico_ars.csv"',
                )
                self.send_header("Content-Length", str(len(conteudo_csv)))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(conteudo_csv)
                return

            if caminho == "/edocs":
                corpo = f"""
                <div class="page-head">
                  <div class="page-icon" aria-hidden="true">📄</div>
                  <div>
                    <h2>e-Docs</h2>
                    <p>Orientações para conferir a fila e preparar a AR.</p>
                  </div>
                </div>

                <div class="card" style="display:flex;align-items:center;gap:16px;padding:18px 22px;">
                  <span class="page-icon" style="border-radius:999px;font-weight:700;">1</span>
                  <div>
                    <strong>Abra o e-Docs</strong>
                    <div style="color:var(--text-muted);font-size:0.9rem;">O agente deste computador preenche a tabela da AR no Edge.</div>
                  </div>
                </div>

                <div class="card" style="display:flex;align-items:center;gap:16px;padding:18px 22px;">
                  <span class="page-icon" style="border-radius:999px;font-weight:700;">2</span>
                  <div>
                    <strong>Confira o documento</strong>
                    <div style="color:var(--text-muted);font-size:0.9rem;">Você confere o documento na tela do e-Docs.</div>
                  </div>
                </div>

                <div class="card" style="display:flex;align-items:center;gap:16px;padding:18px 22px;">
                  <span class="page-icon" style="border-radius:999px;font-weight:700;">3</span>
                  <div>
                    <strong>Confirme antes de limpar</strong>
                    <div style="color:var(--text-muted);font-size:0.9rem;">Se deu certo, você confirma. Se deu erro, nada é movido e a fila continua.</div>
                  </div>
                </div>

                <div class="alerta">
                  {_esc(REGRA_FILA)}
                </div>
                """
                self._html(200, pagina("e-Docs", corpo, usuario, csrf))
                return

            if caminho.startswith("/usuarios"):
                if usuario["perfil"] != "admin":
                    self._html(
                        403,
                        pagina(
                            "Sem permissão",
                            '<div class="card"><h2>Sem permissão</h2><p>Sua conta não pode abrir esta tela.</p></div>',
                            usuario,
                            csrf,
                        ),
                    )
                    return

                if caminho == "/usuarios" and self.command == "GET":
                    msg = parametros.get("msg", [""])[-1]
                    self._html(
                        200,
                        pagina(
                            "Usuários",
                            self._tela_usuarios(usuario, csrf, mensagem=msg),
                            usuario,
                            csrf,
                        ),
                    )
                    return
                if caminho == "/usuarios/criar" and self.command == "POST":
                    self._usuario_criar(usuario, csrf, formulario)
                    return
                if caminho == "/usuarios/status" and self.command == "POST":
                    self._usuario_status(usuario, csrf, formulario)
                    return
                if caminho == "/usuarios/senha" and self.command == "POST":
                    self._usuario_senha(usuario, csrf, formulario)
                    return
                if caminho == "/usuarios/excluir" and self.command == "POST":
                    self._usuario_excluir(usuario, csrf, formulario)
                    return

            if caminho == "/senha":
                if usuario["perfil"] != "admin":
                    self._html(
                        403,
                        pagina(
                            "Sem permissão",
                            '<div class="card"><h2>Sem permissão</h2><p>A troca de senha é realizada exclusivamente pelo administrador.</p></div>',
                            usuario,
                            csrf,
                        ),
                    )
                    return
                if self.command == "GET":
                    self._html(
                        200,
                        pagina("Trocar senha", self._form_senha(), usuario, csrf),
                    )
                    return
                if self.command == "POST":
                    self._trocar_senha(usuario, csrf, formulario)
                    return

            self._html(
                404,
                pagina(
                    "Não encontrado",
                    '<div class="card"><h2>Não encontrado</h2><p>Esta página não existe.</p></div>',
                    usuario,
                    csrf,
                ),
            )

        def _tela_usuarios(self, usuario_logado, csrf, erro="", mensagem=""):
            with transacao(estado.db_path) as conexao:
                lista = conexao.execute(
                    "SELECT id, nome, login, perfil, ativo FROM usuarios ORDER BY nome"
                ).fetchall()
            linhas = ""
            for item in lista:
                status_txt = "sim" if item["ativo"] else "não"
                botao_status = "Desativar" if item["ativo"] else "Reativar"
                if item["id"] == usuario_logado["id"]:
                    acao_status = '<span class="nota">Você</span>'
                    acao_excluir = '<span class="nota">-</span>'
                else:
                    acao_status = (
                        f'<form method="post" action="/usuarios/status" style="margin:0;">'
                        f'<input type="hidden" name="csrf" value="{csrf}">'
                        f'<input type="hidden" name="usuario_id" value="{item["id"]}">'
                        f'<button type="submit" class="btn-secundario btn-sm">{botao_status}</button>'
                        f'</form>'
                    )
                    acao_excluir = (
                        f'<form method="post" action="/usuarios/excluir" style="margin:0;" '
                        f'onsubmit="return confirm(\'Tem certeza que deseja excluir este usuário?\');">'
                        f'<input type="hidden" name="csrf" value="{csrf}">'
                        f'<input type="hidden" name="usuario_id" value="{item["id"]}">'
                        f'<button type="submit" class="btn-perigo btn-sm">Excluir</button>'
                        f'</form>'
                    )
                acao_senha = (
                    f'<form method="post" action="/usuarios/senha" style="display:flex;gap:8px;align-items:center;margin:0;">'
                    f'<input type="hidden" name="csrf" value="{csrf}">'
                    f'<input type="hidden" name="usuario_id" value="{item["id"]}">'
                    f'<input type="password" name="nova_senha" placeholder="Nova senha (8+)" minlength="8" required style="margin:0;min-width:130px;">'
                    f'<button type="submit" class="btn-sm">Redefinir</button>'
                    f'</form>'
                )
                linhas += (
                    "<tr>"
                    f"<td>{_esc(item['nome'])}</td>"
                    f"<td>{_esc(item['login'])}</td>"
                    f"<td>{_esc(item['perfil'])}</td>"
                    f"<td>{status_txt}</td>"
                    f"<td>{acao_status}</td>"
                    f"<td>{acao_senha}</td>"
                    f"<td>{acao_excluir}</td>"
                    "</tr>"
                )

            return f"""
            <div class="page-head">
              <div class="page-icon" aria-hidden="true">👥</div>
              <div>
                <h2>Usuários</h2>
                <p>Crie, ative, redefina senhas ou remova acessos ao sistema.</p>
              </div>
            </div>
            {aviso(erro)}
            {ok(mensagem)}
            <section class="card card-form">
              <h3 style="margin-top:0;">Novo usuário</h3>
              <form method="post" action="/usuarios/criar">
                <input type="hidden" name="csrf" value="{csrf}">
                <div class="form-grid">
                  <div>
                    <label for="nome">Nome *</label>
                    <input id="nome" name="nome" required>
                  </div>
                  <div>
                    <label for="login_novo">Login *</label>
                    <input id="login_novo" name="login" required>
                  </div>
                  <div>
                    <label for="senha_novo">Senha inicial (mínimo 8) *</label>
                    <input id="senha_novo" name="senha" type="password" minlength="8" required>
                  </div>
                  <div>
                    <label for="perfil">Perfil *</label>
                    <select id="perfil" name="perfil">
                      <option value="operador">operador</option>
                      <option value="admin">admin</option>
                    </select>
                  </div>
                </div>
                <div class="form-actions">
                  <button type="submit">Criar usuário</button>
                </div>
              </form>
            </section>
            <div class="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Nome</th>
                    <th>Login</th>
                    <th>Perfil</th>
                    <th>Ativo</th>
                    <th>Status</th>
                    <th>Redefinir senha</th>
                    <th>Excluir</th>
                  </tr>
                </thead>
                <tbody>{linhas}</tbody>
              </table>
            </div>
            """

        def _usuario_criar(self, usuario, csrf, formulario):
            try:
                novo = criar_usuario(
                    estado.db_path,
                    formulario.get("nome", ""),
                    formulario.get("login", ""),
                    formulario.get("senha", ""),
                    formulario.get("perfil", "operador"),
                )
            except ValueError as erro:
                self._html(
                    400,
                    pagina(
                        "Usuários",
                        self._tela_usuarios(usuario, csrf, erro=str(erro)),
                        usuario,
                        csrf,
                    ),
                )
                return
            self._html(
                201,
                pagina(
                    "Usuários",
                    self._tela_usuarios(
                        usuario, csrf, mensagem=f"Usuário '{novo['login']}' criado."
                    ),
                    usuario,
                    csrf,
                ),
            )

        def _usuario_status(self, usuario, csrf, formulario):
            bruto_id = formulario.get("usuario_id", "").strip()
            if not bruto_id.isdigit():
                self._html(
                    400,
                    pagina(
                        "Usuários",
                        self._tela_usuarios(
                            usuario, csrf, erro="Usuário inválido."),
                        usuario,
                        csrf,
                    ),
                )
                return
            try:
                novo_status = alternar_status_usuario(
                    estado.db_path, int(bruto_id), usuario["id"]
                )
            except ValueError as erro:
                self._html(
                    400,
                    pagina(
                        "Usuários",
                        self._tela_usuarios(usuario, csrf, erro=str(erro)),
                        usuario,
                        csrf,
                    ),
                )
                return
            msg = "Usuário reativado." if novo_status else "Usuário desativado."
            self._redirecionar(f"/usuarios?msg={quote(msg)}")

        def _usuario_senha(self, usuario, csrf, formulario):
            bruto_id = formulario.get("usuario_id", "").strip()
            if not bruto_id.isdigit():
                self._html(
                    400,
                    pagina(
                        "Usuários",
                        self._tela_usuarios(
                            usuario, csrf, erro="Usuário inválido."),
                        usuario,
                        csrf,
                    ),
                )
                return
            try:
                redefinir_senha_usuario(
                    estado.db_path, int(bruto_id), formulario.get(
                        "nova_senha", "")
                )
            except ValueError as erro:
                self._html(
                    400,
                    pagina(
                        "Usuários",
                        self._tela_usuarios(usuario, csrf, erro=str(erro)),
                        usuario,
                        csrf,
                    ),
                )
                return
            self._html(
                200,
                pagina(
                    "Usuários",
                    self._tela_usuarios(
                        usuario, csrf, mensagem="Senha redefinida."),
                    usuario,
                    csrf,
                ),
            )

        def _usuario_excluir(self, usuario, csrf, formulario):
            bruto_id = formulario.get("usuario_id", "").strip()
            if not bruto_id.isdigit():
                self._html(
                    400,
                    pagina(
                        "Usuários",
                        self._tela_usuarios(
                            usuario, csrf, erro="Usuário inválido."),
                        usuario,
                        csrf,
                    ),
                )
                return
            try:
                login_removido = excluir_usuario(
                    estado.db_path, int(bruto_id), usuario["id"]
                )
            except ValueError as erro:
                self._html(
                    400,
                    pagina(
                        "Usuários",
                        self._tela_usuarios(usuario, csrf, erro=str(erro)),
                        usuario,
                        csrf,
                    ),
                )
                return
            self._html(
                200,
                pagina(
                    "Usuários",
                    self._tela_usuarios(
                        usuario,
                        csrf,
                        mensagem=f"Usuário '{login_removido}' excluído com sucesso.",
                    ),
                    usuario,
                    csrf,
                ),
            )

        def _select_opcoes(self, nome, opcoes, selecionado="", obrigatorio=False):
            req = " required" if obrigatorio else ""
            itens = ['<option value="">-- Selecione --</option>']
            for opcao in opcoes:
                sel = " selected" if opcao == selecionado else ""
                itens.append(
                    f'<option value="{_esc(opcao)}"{sel}>{_esc(opcao)}</option>'
                )
            return f'<select id="{nome}" name="{nome}"{req}>{"".join(itens)}</select>'

        def _input_com_pesquisa(
            self, nome, opcoes, selecionado="", obrigatorio=False, placeholder=""
        ):
            req = " required" if obrigatorio else ""
            list_id = f"lista_{nome}"
            itens = "".join(
                f'<option value="{_esc(opcao)}"></option>' for opcao in opcoes
            )
            return (
                f'<input id="{nome}" name="{nome}" list="{list_id}" '
                f'value="{_esc(selecionado)}" placeholder="{_esc(placeholder)}" '
                f'autocomplete="off"{req}>'
                f'<datalist id="{list_id}">{itens}</datalist>'
            )

        def _form_cadastro(self, csrf, erro="", mensagem="", valores=None):
            valores = valores or {}
            equipamentos = listar_opcoes_cadastro(
                estado.db_path, "equipamento")
            situacoes = listar_opcoes_cadastro(estado.db_path, "situacao") or [
                "EM ESTOQUE",
                "EM USO",
            ]
            localizacoes = listar_opcoes_cadastro(
                estado.db_path, "localizacao")
            origens = listar_opcoes_cadastro(estado.db_path, "origem")

            campo_equipamento = self._input_com_pesquisa(
                "modelo",
                equipamentos,
                valores.get("modelo", ""),
                obrigatorio=True,
                placeholder="Digite para pesquisar ou criar novo...",
            )
            campo_situacao = self._select_opcoes(
                "situacao",
                situacoes,
                valores.get("situacao", "EM ESTOQUE"),
                obrigatorio=True,
            )
            campo_localizacao = self._input_com_pesquisa(
                "localizacao_atual",
                localizacoes,
                valores.get("localizacao_atual", "GTI - Almoxarifado"),
                placeholder="Digite para pesquisar ou criar nova...",
            )
            campo_origem = self._input_com_pesquisa(
                "origem",
                origens,
                valores.get("origem", "GTI - Almoxarifado"),
                placeholder="Digite para pesquisar ou criar nova...",
            )

            return f"""
            <div class="page-head">
              <div class="page-icon" aria-hidden="true">💻</div>
              <div>
                <h2>Cadastro de Equipamento</h2>
                <p>Preencha os dados do equipamento antes de cadastrar.</p>
              </div>
            </div>
            {aviso(erro)}
            {ok(mensagem)}
            <section class="card card-form">
              <form method="post" action="/cadastro">
                <input type="hidden" name="csrf" value="{csrf}">
                <div class="form-grid">
                  <div>
                    <label for="patrimonio">Nº de Patrimônio (opcional)</label>
                    <input id="patrimonio" name="patrimonio" value="{_esc(valores.get('patrimonio', ''))}">
                  </div>
                  <div>
                    <label for="numero_serie">Nº de Série *</label>
                    <input id="numero_serie" name="numero_serie" value="{_esc(valores.get('numero_serie', ''))}" required autofocus>
                  </div>
                  <div class="full">
                    <label for="modelo">Equipamento (pesquise ou digite um novo) *</label>
                    {campo_equipamento}
                  </div>
                  <div>
                    <label for="situacao">Situação *</label>
                    {campo_situacao}
                  </div>
                  <div>
                    <label for="localizacao_atual">Localização Atual</label>
                    {campo_localizacao}
                  </div>
                  <div>
                    <label for="origem">Origem</label>
                    {campo_origem}
                  </div>
                  <div class="full">
                    <label for="observacoes">Observações (opcional)</label>
                    <textarea id="observacoes" name="observacoes" rows="3">{_esc(valores.get('observacoes', ''))}</textarea>
                  </div>
                </div>
                <div class="form-actions">
                  <button type="submit">Cadastrar</button>
                </div>
              </form>
            </section>
            """

        def _form_editar_equipamento(self, csrf, equip, erro="", mensagem=""):
            chaves = equip.keys() if hasattr(equip, "keys") else equip

            def _val(campo, padrao=""):
                if isinstance(equip, dict):
                    return equip.get(campo, padrao) or ""
                return equip[campo] if campo in chaves and equip[campo] is not None else padrao

            equipamentos = listar_opcoes_cadastro(
                estado.db_path, "equipamento")
            situacoes = listar_opcoes_cadastro(estado.db_path, "situacao") or [
                "EM ESTOQUE",
                "EM USO",
            ]
            localizacoes = listar_opcoes_cadastro(
                estado.db_path, "localizacao")
            origens = listar_opcoes_cadastro(estado.db_path, "origem")

            campo_equipamento = self._input_com_pesquisa(
                "modelo",
                equipamentos,
                _val("modelo"),
                obrigatorio=True,
                placeholder="Digite para pesquisar ou criar novo...",
            )
            campo_situacao = self._select_opcoes(
                "situacao",
                situacoes,
                _val("situacao", "EM ESTOQUE"),
                obrigatorio=True,
            )
            campo_localizacao = self._input_com_pesquisa(
                "localizacao_atual",
                localizacoes,
                _val("localizacao_atual"),
                placeholder="Digite para pesquisar ou criar nova...",
            )
            campo_origem = self._input_com_pesquisa(
                "origem",
                origens,
                _val("origem"),
                placeholder="Digite para pesquisar ou criar nova...",
            )

            return f"""
            <div class="page-head">
              <div class="page-icon" aria-hidden="true">✏</div>
              <div>
                <h2>Editar Equipamento</h2>
                <p>Atualize as informações e clique em salvar.</p>
              </div>
            </div>
            {aviso(erro)}
            {ok(mensagem)}
            <section class="card card-form">
              <form method="post" action="/equipamentos/editar">
                <input type="hidden" name="csrf" value="{csrf}">
                <input type="hidden" name="equipamento_id" value="{_esc(_val('id'))}">
                <div class="form-grid">
                  <div>
                    <label for="patrimonio">Nº de Patrimônio (opcional)</label>
                    <input id="patrimonio" name="patrimonio" value="{_esc(_val('patrimonio'))}">
                  </div>
                  <div>
                    <label for="numero_serie">Nº de Série *</label>
                    <input id="numero_serie" name="numero_serie" value="{_esc(_val('numero_serie'))}" required>
                  </div>
                  <div class="full">
                    <label for="modelo">Equipamento *</label>
                    {campo_equipamento}
                  </div>
                  <div>
                    <label for="situacao">Situação *</label>
                    {campo_situacao}
                  </div>
                  <div>
                    <label for="localizacao_atual">Localização Atual</label>
                    {campo_localizacao}
                  </div>
                  <div>
                    <label for="origem">Origem</label>
                    {campo_origem}
                  </div>
                  <div class="full">
                    <label for="observacoes">Observações (opcional)</label>
                    <textarea id="observacoes" name="observacoes" rows="3">{_esc(_val('observacoes'))}</textarea>
                  </div>
                </div>
                <div class="form-actions">
                  <a class="btn btn-secundario" href="/consulta">Voltar para Consulta</a>
                  <button type="submit">Salvar alterações</button>
                </div>
              </form>
            </section>
            """

        def _cadastrar(self, usuario, csrf, formulario):
            modelo = formulario.get("modelo", "").strip()
            situacao = formulario.get("situacao", "EM ESTOQUE").strip()
            localizacao_atual = formulario.get("localizacao_atual", "").strip()
            origem = formulario.get("origem", "").strip()

            try:
                equip = cadastrar_equipamento(
                    estado.db_path,
                    formulario.get("numero_serie", ""),
                    modelo,
                    usuario["id"],
                    patrimonio=formulario.get("patrimonio", ""),
                    marca=formulario.get("marca", ""),
                    observacoes=formulario.get("observacoes", ""),
                )
                atualizar_campos_extra_equipamento(
                    estado.db_path,
                    equip["id"],
                    situacao=situacao,
                    localizacao_atual=localizacao_atual,
                    origem=origem,
                )
                salvar_opcao_cadastro(estado.db_path, "equipamento", modelo)
                salvar_opcao_cadastro(estado.db_path, "situacao", situacao)
                salvar_opcao_cadastro(
                    estado.db_path, "localizacao", localizacao_atual)
                salvar_opcao_cadastro(estado.db_path, "origem", origem)
            except ValueError as erro:
                self._html(
                    400,
                    pagina(
                        "Cadastro",
                        self._form_cadastro(csrf, erro=str(
                            erro), valores=formulario),
                        usuario,
                        csrf,
                    ),
                )
                return

            msg = f"Equipamento {equip['numero_serie']} cadastrado com sucesso."
            self._html(
                201,
                pagina("Cadastro", self._form_cadastro(
                    csrf, mensagem=msg), usuario, csrf),
            )

        def _editar_equipamento(self, usuario, csrf, formulario):
            bruto_id = formulario.get("equipamento_id", "").strip()
            if not bruto_id.isdigit():
                self._redirecionar("/consulta")
                return
            equip_id = int(bruto_id)
            modelo = formulario.get("modelo", "").strip()
            situacao = formulario.get("situacao", "EM ESTOQUE").strip()
            localizacao_atual = formulario.get("localizacao_atual", "").strip()
            origem = formulario.get("origem", "").strip()

            try:
                editar_equipamento(
                    estado.db_path,
                    equip_id,
                    formulario.get("numero_serie", ""),
                    modelo,
                    patrimonio=formulario.get("patrimonio", ""),
                    marca=formulario.get("marca", ""),
                    observacoes=formulario.get("observacoes", ""),
                    situacao=situacao,
                    localizacao_atual=localizacao_atual,
                    origem=origem,
                )
                salvar_opcao_cadastro(estado.db_path, "equipamento", modelo)
                salvar_opcao_cadastro(estado.db_path, "situacao", situacao)
                salvar_opcao_cadastro(
                    estado.db_path, "localizacao", localizacao_atual)
                salvar_opcao_cadastro(estado.db_path, "origem", origem)
            except ValueError as erro:
                dados_form = dict(formulario)
                dados_form["id"] = equip_id
                self._html(
                    400,
                    pagina(
                        "Editar Equipamento",
                        self._form_editar_equipamento(
                            csrf, dados_form, erro=str(erro)),
                        usuario,
                        csrf,
                    ),
                )
                return

            self._html(
                200,
                pagina(
                    "Consulta",
                    self._tela_consulta(
                        csrf, mensagem="Equipamento atualizado com sucesso."
                    ),
                    usuario,
                    csrf,
                ),
            )

        def _excluir_equipamento(self, usuario, csrf, formulario):
            termo = formulario.get("q", "")
            bruto_id = formulario.get("equipamento_id", "").strip()
            if not bruto_id.isdigit():
                self._html(
                    400,
                    pagina(
                        "Consulta",
                        self._tela_consulta(
                            csrf, termo, erro="Equipamento inválido."),
                        usuario,
                        csrf,
                    ),
                )
                return
            excluido = excluir_equipamento(estado.db_path, int(bruto_id))
            if not excluido:
                self._html(
                    404,
                    pagina(
                        "Consulta",
                        self._tela_consulta(
                            csrf, termo, erro="Equipamento não encontrado."),
                        usuario,
                        csrf,
                    ),
                )
                return
            self._html(
                200,
                pagina(
                    "Consulta",
                    self._tela_consulta(
                        csrf, termo, mensagem="Equipamento excluído com sucesso."
                    ),
                    usuario,
                    csrf,
                ),
            )

        def _tela_consulta(self, csrf, termo="", erro="", mensagem=""):
            itens = buscar_equipamentos(estado.db_path, termo)
            na_fila = {item["id"] for item in listar_fila(estado.db_path)}
            series_dup, patr_dup = obter_duplicados(estado.db_path)

            if itens:
                linhas = ""
                for item in itens:
                    chaves = item.keys()
                    situacao = item["situacao"] if "situacao" in chaves else ""
                    localizacao = item["localizacao_atual"] if "localizacao_atual" in chaves else ""
                    origem = item["origem"] if "origem" in chaves else ""

                    dup_s = item["numero_serie"] in series_dup
                    dup_p = bool(item["patrimonio"]
                                 ) and item["patrimonio"] in patr_dup
                    classe_linha = ' class="repetido"' if (
                        dup_s or dup_p) else ""
                    badge_s = ' <strong style="color:#b45309;">(REPETIDO)</strong>' if dup_s else ""
                    badge_p = ' <strong style="color:#b45309;">(REPETIDO)</strong>' if dup_p else ""

                    acao_editar = (
                        f'<a class="btn btn-secundario btn-sm" '
                        f'href="/equipamentos/editar?id={item["id"]}">Editar</a>'
                    )

                    if item["id"] in na_fila:
                        acao_fila = '<span style="color:var(--text-muted);font-weight:600;font-size:0.78rem;">Na fila</span>'
                    else:
                        acao_fila = (
                            f'<form method="post" action="/fila/adicionar" style="margin:0;">'
                            f'<input type="hidden" name="csrf" value="{csrf}">'
                            f'<input type="hidden" name="equipamento_id" value="{item["id"]}">'
                            f'<input type="hidden" name="q" value="{_esc(termo)}">'
                            f'<button type="submit" class="btn-sm">+ Fila</button>'
                            f'</form>'
                        )

                    acao_excluir = (
                        f'<form method="post" action="/equipamentos/excluir" style="margin:0;" '
                        f'onsubmit="return confirm(\'Tem certeza que deseja excluir este equipamento?\');">'
                        f'<input type="hidden" name="csrf" value="{csrf}">'
                        f'<input type="hidden" name="equipamento_id" value="{item["id"]}">'
                        f'<input type="hidden" name="q" value="{_esc(termo)}">'
                        f'<button type="submit" class="btn-perigo btn-sm">Excluir</button>'
                        f'</form>'
                    )

                    acoes = f'<div class="acoes-tabela">{acao_editar}{acao_fila}{acao_excluir}</div>'

                    linhas += (
                        f"<tr{classe_linha}>"
                        f'<td data-label="Nº de Série"><strong>{_esc(item["numero_serie"])}</strong>{badge_s}</td>'
                        f'<td data-label="Patrimônio">{_esc(item["patrimonio"])}{badge_p}</td>'
                        f'<td data-label="Equipamento">{_esc(item["modelo"])}</td>'
                        f'<td data-label="Situação">{_esc(situacao)}</td>'
                        f'<td data-label="Localização">{_esc(localizacao)}</td>'
                        f'<td data-label="Origem">{_esc(origem)}</td>'
                        f'<td data-label="Status">{_esc(item["status"])}</td>'
                        f'<td data-label="Entrada">{_esc(item["data_entrada"])}</td>'
                        f'<td class="col-acoes" data-label="Ações">{acoes}</td>'
                        "</tr>"
                    )
                tabela = f"""
                <p style="color:var(--text-muted);font-size:0.88rem;margin:0 0 10px;">{len(itens)} equipamento(s) encontrado(s)</p>
                <div class="table-wrap">
                  <table class="tabela-adaptavel">
                    <thead>
                      <tr>
                        <th>Nº de Série</th>
                        <th>Patrimônio</th>
                        <th>Equipamento</th>
                        <th>Situação</th>
                        <th>Localização</th>
                        <th>Origem</th>
                        <th>Status</th>
                        <th>Entrada</th>
                        <th>Ações</th>
                      </tr>
                    </thead>
                    <tbody>{linhas}</tbody>
                  </table>
                </div>
                """
            else:
                tabela = '<div class="card"><p style="margin:0;">Nenhum equipamento encontrado.</p></div>'

            alerta_dup = ""
            if series_dup or patr_dup:
                alerta_dup = aviso(
                    "Atenção: há itens com número de série ou patrimônio repetido destacados em amarelo na tabela."
                )

            return f"""
            <div class="page-head">
              <div class="page-icon" aria-hidden="true">🔍</div>
              <div>
                <h2>Consulta de Equipamentos</h2>
                <p>Encontre registros por série, patrimônio, equipamento, localização ou origem.</p>
              </div>
            </div>
            {alerta_dup}
            {aviso(erro)}
            {ok(mensagem)}
            <div class="card">
              <form method="get" action="/consulta" style="margin:0;">
                <label for="q">Buscar por série, patrimônio, equipamento, localização ou origem</label>
                <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;">
                  <input id="q" name="q" value="{_esc(termo)}" placeholder="Ex.: SN-100" style="flex:1;margin:0;">
                  <button type="submit">🔍 Buscar</button>
                </div>
              </form>
            </div>
            {tabela}
            """

        def _tela_fila(self, csrf, usuario, erro="", mensagem="", escopo="minha", termo=""):
            is_admin = usuario["perfil"] == "admin"
            escopo = "geral" if (escopo == "geral" and is_admin) else "minha"
            alvo = None if escopo == "geral" else usuario["id"]
            itens = listar_fila(estado.db_path, alvo, termo=termo)
            if is_admin:
                alternar = (
                    '<p style="margin:0 0 14px;">'
                    '<a class="btn btn-secundario" href="/fila?escopo=minha">Ver só minha fila</a> '
                    '<a class="btn btn-secundario" href="/fila?escopo=geral">Ver fila geral</a>'
                    '</p>'
                )
            else:
                alternar = ""
            titulo = (
                "Fila geral da AR"
                if escopo == "geral"
                else f"Minha fila da AR ({len(itens)})"
            )
            busca_html = f"""
            <div class="card">
              <form method="get" action="/fila" style="margin:0;">
                <input type="hidden" name="escopo" value="{_esc(escopo)}">
                <label for="q_fila">Pesquisar na fila (série, patrimônio ou modelo)</label>
                <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;">
                  <input id="q_fila" name="q" value="{_esc(termo)}" placeholder="Ex.: SN-100" style="flex:1;margin:0;">
                  <button type="submit">🔍 Pesquisar</button>
                </div>
              </form>
            </div>
            """

            if itens:
                linhas = "".join(
                    "<tr>"
                    f'<td data-label="Nº de Série"><strong>{_esc(item["numero_serie"])}</strong></td>'
                    f'<td data-label="Patrimônio">{_esc(item["patrimonio"])}</td>'
                    f'<td data-label="Modelo">{_esc(item["modelo"])}</td>'
                    f'<td data-label="Entrada">{_esc(item["data_entrada"])}</td>'
                    f'<td class="col-acoes" data-label="Ação">'
                    f'<form method="post" action="/fila/remover" style="margin:0;">'
                    f'<input type="hidden" name="csrf" value="{csrf}">'
                    f'<input type="hidden" name="equipamento_id" value="{item["id"]}">'
                    f'<input type="hidden" name="escopo" value="{_esc(escopo)}">'
                    f'<button type="submit" class="btn-perigo btn-sm">Remover</button>'
                    f'</form>'
                    f"</td>"
                    "</tr>"
                    for item in itens
                )
                tabela = f"""
                <div class="table-wrap" style="margin-bottom:20px;">
                  <table class="tabela-adaptavel">
                    <thead>
                      <tr>
                        <th>Nº de Série</th>
                        <th>Patrimônio</th>
                        <th>Modelo</th>
                        <th>Data de Entrada</th>
                        <th>Ação</th>
                      </tr>
                    </thead>
                    <tbody>{linhas}</tbody>
                  </table>
                </div>
                <div class="card">
                  <form method="post" action="/fila/limpar" style="margin:0;">
                    <input type="hidden" name="csrf" value="{csrf}">
                    <input type="hidden" name="escopo" value="{_esc(escopo)}">
                    <label for="referencia_ar">Referência da AR concluída (e-Docs)</label>
                    <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;">
                      <input id="referencia_ar" name="referencia_ar" placeholder="Ex.: AR-2026-01" required style="flex:1;margin:0;max-width:340px;">
                      <button type="submit">Limpar fila</button>
                    </div>
                  </form>
                </div>
                """
            else:
                msg_vazia = (
                    "Nenhum item na fila corresponde à pesquisa."
                    if termo
                    else 'A fila está vazia. Adicione equipamentos pela tela de <a href="/consulta" style="color:var(--primary);font-weight:600;">Consulta</a>.'
                )
                tabela = f"""
                <div class="card" style="text-align:center;padding:36px 20px;">
                  <div style="font-size:28px;margin-bottom:8px;">📥</div>
                  <p style="margin:0 0 12px;"><strong>{msg_vazia}</strong></p>
                  <button type="button" disabled style="opacity:0.5;cursor:not-allowed;">Limpar fila</button>
                  <p style="color:var(--text-muted);font-size:0.84rem;margin:10px 0 0;">O botão fica inativo enquanto a fila estiver vazia ou até você confirmar que a AR deu certo.</p>
                </div>
                """

            return f"""
            <div class="page-head">
              <div class="page-icon" aria-hidden="true">☑</div>
              <div>
                <h2>{titulo}</h2>
                <p>Organize os itens para conferência antes de preencher a AR.</p>
              </div>
            </div>
            {alternar}
            {aviso(REGRA_FILA)}
            {aviso(erro)}
            {ok(mensagem)}
            {busca_html}
            <p style="color:var(--text-muted);font-size:0.88rem;margin:0 0 12px;">Não existe limpeza automática. Os itens abaixo permanecem na fila até você confirmar a AR e clicar em <strong>Limpar fila</strong>.</p>
            {tabela}
            """

        def _tela_historico(self, termo=""):
            itens = listar_historico(estado.db_path, termo)
            link_exportar = f"/historico/exportar?q={quote(termo)}" if termo else "/historico/exportar"
            if itens:
                linhas = ""
                for item in itens:
                    chaves = item.keys()
                    data_saida = item["criado_em"] if "criado_em" in chaves else ""
                    responsavel = (
                        item["usuario_login"]
                        if "usuario_login" in chaves and item["usuario_login"]
                        else "-"
                    )
                    linhas += (
                        "<tr>"
                        f'<td data-label="Referência da AR">{_esc(item["referencia_ar"])}</td>'
                        f'<td data-label="Nº de Série"><strong>{_esc(item["numero_serie"])}</strong></td>'
                        f'<td data-label="Patrimônio">{_esc(item["patrimonio"])}</td>'
                        f'<td data-label="Equipamento">{_esc(item["modelo"])}</td>'
                        f'<td data-label="Usuário">{_esc(responsavel)}</td>'
                        f'<td data-label="Data de Entrada">{_esc(item["data_entrada_ref"])}</td>'
                        f'<td data-label="Data da Saída">{_esc(data_saida)}</td>'
                        "</tr>"
                    )
                tabela = f"""
                <p style="color:var(--text-muted);font-size:0.88rem;margin:0 0 10px;">{len(itens)} registro(s) encontrado(s)</p>
                <div class="table-wrap">
                  <table class="tabela-adaptavel">
                    <thead>
                      <tr>
                        <th>Referência da AR</th>
                        <th>Nº de Série</th>
                        <th>Patrimônio</th>
                        <th>Equipamento</th>
                        <th>Usuário</th>
                        <th>Data de Entrada</th>
                        <th>Data da Saída</th>
                      </tr>
                    </thead>
                    <tbody>{linhas}</tbody>
                  </table>
                </div>
                """
            else:
                tabela = '<div class="card"><p style="margin:0;">Nenhuma saída de AR registrada ainda.</p></div>'

            return f"""
            <div class="page-head">
              <div class="page-icon" aria-hidden="true">🕒</div>
              <div>
                <h2>Histórico de ARs</h2>
                <p>Consulte referências emitidas, equipamentos associados e exporte em CSV.</p>
              </div>
            </div>
            <div class="card">
              <form method="get" action="/historico" style="margin:0;">
                <label for="q">Buscar por AR, série, patrimônio, equipamento ou usuário</label>
                <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;">
                  <input id="q" name="q" value="{_esc(termo)}" placeholder="Ex.: AR-2026-01" style="flex:1;margin:0;">
                  <button type="submit">🔍 Buscar</button>
                  <a class="btn btn-secundario" href="{link_exportar}">Baixar planilha (CSV)</a>
                </div>
              </form>
            </div>
            {tabela}
            """

        def _fila_adicionar(self, usuario, csrf, formulario):
            termo = formulario.get("q", "")
            bruto_id = formulario.get("equipamento_id", "").strip()
            if not bruto_id.isdigit():
                self._html(
                    400,
                    pagina(
                        "Consulta",
                        self._tela_consulta(
                            csrf, termo, erro="Equipamento inválido."),
                        usuario,
                        csrf,
                    ),
                )
                return
            try:
                adicionar_na_fila(estado.db_path, int(bruto_id), usuario["id"])
            except ValueError as erro:
                self._html(
                    400,
                    pagina(
                        "Consulta",
                        self._tela_consulta(csrf, termo, erro=str(erro)),
                        usuario,
                        csrf,
                    ),
                )
                return
            self._html(
                200,
                pagina(
                    "Consulta",
                    self._tela_consulta(
                        csrf, termo, mensagem="Equipamento adicionado à fila."
                    ),
                    usuario,
                    csrf,
                ),
            )

        def _fila_remover(self, usuario, csrf, formulario):
            is_admin = usuario["perfil"] == "admin"
            escopo = formulario.get("escopo", "minha")
            escopo = "geral" if (escopo == "geral" and is_admin) else "minha"
            bruto_id = formulario.get("equipamento_id", "").strip()
            if not bruto_id.isdigit():
                self._html(
                    400,
                    pagina(
                        "Fila da AR",
                        self._tela_fila(
                            csrf, usuario, erro="Equipamento inválido.", escopo=escopo
                        ),
                        usuario,
                        csrf,
                    ),
                )
                return
            try:
                remover_da_fila(
                    estado.db_path, int(bruto_id), usuario["id"], is_admin=is_admin
                )
            except PermissionError as erro:
                self._html(
                    403,
                    pagina(
                        "Fila da AR",
                        self._tela_fila(
                            csrf, usuario, erro=str(erro), escopo=escopo),
                        usuario,
                        csrf,
                    ),
                )
                return
            self._html(
                200,
                pagina(
                    "Fila da AR",
                    self._tela_fila(
                        csrf,
                        usuario,
                        mensagem="Equipamento removido da fila.",
                        escopo=escopo,
                    ),
                    usuario,
                    csrf,
                ),
            )

        def _fila_limpar(self, usuario, csrf, formulario):
            is_admin = usuario["perfil"] == "admin"
            escopo = formulario.get("escopo", "minha")
            escopo = "geral" if (escopo == "geral" and is_admin) else "minha"
            referencia = formulario.get("referencia_ar", "").strip()
            if not referencia:
                self._html(
                    400,
                    pagina(
                        "Fila da AR",
                        self._tela_fila(
                            csrf,
                            usuario,
                            erro="Informe a referência da AR antes de limpar a fila.",
                            escopo=escopo,
                        ),
                        usuario,
                        csrf,
                    ),
                )
                return
            apenas_usuario = escopo != "geral"
            removidos = limpar_fila_confirmada(
                estado.db_path, usuario["id"], referencia, apenas_usuario=apenas_usuario
            )
            msg = f"Fila limpa manualmente. {removidos} equipamento(s) registrado(s) com saída na AR {referencia}."
            self._html(
                200,
                pagina(
                    "Fila da AR",
                    self._tela_fila(
                        csrf, usuario, mensagem=msg, escopo=escopo),
                    usuario,
                    csrf,
                ),
            )

        def _login(self, erro=""):
            token = self._cookies().get("bipaar", "")
            sessao = estado.sessoes.get(token)
            if not token or not sessao:
                token = secrets.token_urlsafe(32)
                csrf = secrets.token_urlsafe(32)
                estado.sessoes[token] = {"usuario_id": None, "csrf": csrf}
            else:
                csrf = sessao.get("csrf") or secrets.token_urlsafe(32)
                sessao["csrf"] = csrf

            corpo = f"""
            <div class="login-page">
              <div class="login-topo">
                <div class="login-brand">
                  <span class="login-brand-icon" aria-hidden="true">📘</span>
                  <div>
                    <small>Gerência de Tecnologia da Informação</small>
                    <strong>GTI</strong>
                  </div>
                </div>
              </div>
              <div class="login-wrapper">
                <div class="login-card">
                  <h1>BipaAR 2.0</h1>
                  <p class="login-sub">Entre com o usuário deste computador central.</p>
                  {aviso(erro)}
                  <form method="post" action="/login">
                    <input type="hidden" name="csrf" value="{csrf}">
                    <label for="login">Login</label>
                    <input id="login" name="login" type="text" autocomplete="username" required autofocus>
                    <label for="senha">Senha</label>
                    <input id="senha" name="senha" type="password" autocomplete="current-password" required>
                    <button type="submit">Entrar</button>
                  </form>
                </div>
              </div>
            </div>
            """
            self._html(
                200 if not erro else 401, pagina("Entrar", corpo), cookie=token
            )
            return

        def _entrar(self, formulario):
            token = self._cookies().get("bipaar", "")
            sessao = estado.sessoes.get(token)
            csrf_enviado = formulario.get("csrf", "")
            csrf_salvo = sessao.get("csrf", "") if sessao else ""
            if not sessao or not secrets.compare_digest(csrf_enviado, csrf_salvo):
                self._html(
                    400,
                    pagina(
                        "Pedido recusado",
                        '<div class="login-wrapper"><div class="login-card"><h1>Pedido recusado</h1><p>Abra a tela de entrada de novo.</p><p><a href="/login">Voltar para o login</a></p></div></div>',
                    ),
                )
                return
            with transacao(estado.db_path) as conexao:
                usuario = conexao.execute(
                    "SELECT * FROM usuarios WHERE login = ?",
                    (formulario.get("login", "").strip(),),
                ).fetchone()
            if (
                usuario is None
                or not usuario["ativo"]
                or not conferir_senha(
                    formulario.get("senha", ""), usuario["senha_hash"]
                )
            ):
                self._login("Login ou senha incorretos.")
                return
            sessao["usuario_id"] = usuario["id"]
            sessao["csrf"] = secrets.token_urlsafe(32)
            self._redirecionar("/painel")

        def _form_senha(self, erro="", mensagem=""):
            return f"""
            <div class="page-head">
              <div class="page-icon" aria-hidden="true">🔑</div>
              <div>
                <h2>Trocar senha</h2>
                <p>Alteração de senha exclusiva do perfil administrador.</p>
              </div>
            </div>
            <div class="alerta">
              Apenas usuários com perfil <strong>admin</strong> têm acesso a esta tela.
            </div>
            {aviso(erro)}
            {ok(mensagem)}
            <section class="card card-form">
              <form method="post" action="/senha">
                <input type="hidden" name="csrf" value="{self._csrf_atual()}">
                <div class="form-grid">
                  <div class="full">
                    <label for="atual">Senha atual *</label>
                    <input id="atual" name="atual" type="password" autocomplete="current-password" required>
                  </div>
                  <div>
                    <label for="nova">Nova senha (mínimo 8) *</label>
                    <input id="nova" name="nova" type="password" autocomplete="new-password" minlength="8" required>
                  </div>
                  <div>
                    <label for="repetir">Repetir a nova senha *</label>
                    <input id="repetir" name="repetir" type="password" autocomplete="new-password" minlength="8" required>
                  </div>
                </div>
                <div class="form-actions">
                  <a class="btn btn-secundario" href="/painel">Cancelar</a>
                  <button type="submit">Salvar senha</button>
                </div>
              </form>
            </section>
            """

        def _trocar_senha(self, usuario, csrf, formulario):
            nova = formulario.get("nova", "")
            if len(nova) < 8:
                self._html(
                    400,
                    pagina(
                        "Trocar senha",
                        self._form_senha(
                            "A nova senha precisa ter pelo menos 8 caracteres."
                        ),
                        usuario,
                        csrf,
                    ),
                )
                return
            if nova != formulario.get("repetir", ""):
                self._html(
                    400,
                    pagina(
                        "Trocar senha",
                        self._form_senha(
                            "A confirmação não confere com a nova senha."
                        ),
                        usuario,
                        csrf,
                    ),
                )
                return
            with transacao(estado.db_path) as conexao:
                atual = conexao.execute(
                    "SELECT senha_hash FROM usuarios WHERE id = ?",
                    (usuario["id"],),
                ).fetchone()
                if not conferir_senha(
                    formulario.get("atual", ""), atual["senha_hash"]
                ):
                    self._html(
                        401,
                        pagina(
                            "Trocar senha",
                            self._form_senha("A senha atual está incorreta."),
                            usuario,
                            csrf,
                        ),
                    )
                    return
                conexao.execute(
                    "UPDATE usuarios SET senha_hash = ? WHERE id = ?",
                    (gerar_hash(nova), usuario["id"]),
                )
            self._html(
                200,
                pagina(
                    "Trocar senha",
                    self._form_senha(mensagem="Senha alterada."),
                    usuario,
                    csrf,
                ),
            )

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
                self.send_header(
                    "Set-Cookie",
                    "bipaar=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0",
                )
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
                self.send_header(
                    "Set-Cookie",
                    f"bipaar={cookie}; HttpOnly; SameSite=Lax; Path=/",
                )
            self.end_headers()
            self.wfile.write(conteudo)

    return Handler


def _esc(texto):
    return escape(str(texto or ""))


def servir(estado: Estado, host="0.0.0.0", porta=5000) -> ThreadingHTTPServer:
    servidor = ThreadingHTTPServer((host, porta), criar_handler(estado))
    cert = RAIZ / "cert.pem"
    key = RAIZ / "key.pem"
    if cert.exists() and key.exists():
        contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        contexto.load_cert_chain(certfile=str(cert), keyfile=str(key))
        servidor.socket = contexto.wrap_socket(
            servidor.socket, server_side=True)
    return servidor
