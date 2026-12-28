import json
import secrets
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
CSS = (Path(__file__).resolve().parent / "static" / "estilo.css").read_text(
    encoding="utf-8"
)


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
            analisado = urlparse(self.path)
            caminho = analisado.path
            parametros = parse_qs(analisado.query)

            if caminho == "/favicon.ico" and self.command == "GET":
                self.send_response(204)
                self.end_headers()
                return

            if caminho == "/static/estilo.css" and self.command == "GET":
                self._enviar(200, CSS, "text/css; charset=utf-8")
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
                            "<h1>Pedido recusado</h1><p>Atualize a página e tente de novo.</p>",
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
                corpo = f"""
                <h1>Painel</h1>
                <p>O servidor desta versão já exige login e grava equipamentos no banco local. A planilha original não é lida nem alterada aqui.</p>
                <div class="grade">
                  <a class="cartao" href="/cadastro"><h2>Cadastro</h2><p>Registre novos equipamentos com número de série, patrimônio e modelo.</p></a>
                  <a class="cartao" href="/consulta"><h2>Consulta</h2><p>Busque, edite equipamentos e envie para a fila da AR.</p></a>
                  <a class="cartao" href="/fila"><h2>Fila da AR ({fila_qtd})</h2><p>{REGRA_FILA}</p></a>
                  <a class="cartao" href="/edocs"><h2>e-Docs</h2><p>O preenchimento da AR vai rodar no navegador deste computador, depois da sua conferência.</p></a>
                </div>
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
                            "<h1>Equipamento não encontrado</h1>",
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
                conteudo_csv = exportar_historico_csv(estado.db_path, termo).encode(
                    "utf-8"
                )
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

            if caminho.startswith("/usuarios"):
                if usuario["perfil"] != "admin":
                    self._html(
                        403,
                        pagina(
                            "Sem permissão",
                            "<h1>Sem permissão</h1><p>Sua conta não pode abrir esta tela.</p>",
                            usuario,
                            csrf,
                        ),
                    )
                    return

                if caminho == "/usuarios" and self.command == "GET":
                    self._html(
                        200,
                        pagina(
                            "Usuários",
                            self._tela_usuarios(usuario, csrf),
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

            if caminho == "/senha" and self.command == "GET":
                self._html(
                    200,
                    pagina("Trocar senha", self._form_senha(), usuario, csrf),
                )
                return

            if caminho == "/senha" and self.command == "POST":
                self._trocar_senha(usuario, csrf, formulario)
                return

            self._html(
                404,
                pagina(
                    "Não encontrado",
                    "<h1>Não encontrado</h1><p>Esta página não existe.</p>",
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
                        f'<form method="post" action="/usuarios/status">'
                        f'<input type="hidden" name="csrf" value="{csrf}">'
                        f'<input type="hidden" name="usuario_id" value="{item["id"]}">'
                        f'<button type="submit">{botao_status}</button>'
                        f'</form>'
                    )
                    acao_excluir = (
                        f'<form method="post" action="/usuarios/excluir" '
                        f'onsubmit="return confirm(\'Tem certeza que deseja excluir este usuário?\');">'
                        f'<input type="hidden" name="csrf" value="{csrf}">'
                        f'<input type="hidden" name="usuario_id" value="{item["id"]}">'
                        f'<button type="submit" style="background:#b91c1c;color:#fff;">Excluir</button>'
                        f'</form>'
                    )
                acao_senha = (
                    f'<form method="post" action="/usuarios/senha">'
                    f'<input type="hidden" name="csrf" value="{csrf}">'
                    f'<input type="hidden" name="usuario_id" value="{item["id"]}">'
                    f'<input type="password" name="nova_senha" placeholder="Nova senha (8+)" minlength="8" required>'
                    f'<button type="submit">Redefinir</button>'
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
            <h1>Usuários</h1>
            {aviso(erro)}
            {ok(mensagem)}
            <section class="cartao estreito">
              <h2>Novo usuário</h2>
              <form method="post" action="/usuarios/criar">
                <input type="hidden" name="csrf" value="{csrf}">
                <label for="nome">Nome</label>
                <input id="nome" name="nome" required>
                <label for="login_novo">Login</label>
                <input id="login_novo" name="login" required>
                <label for="senha_novo">Senha inicial (mínimo 8 caracteres)</label>
                <input id="senha_novo" name="senha" type="password" minlength="8" required>
                <label for="perfil">Perfil</label>
                <select id="perfil" name="perfil">
                  <option value="operador">operador</option>
                  <option value="admin">admin</option>
                </select>
                <button type="submit">Criar usuário</button>
              </form>
            </section>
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
            self._html(
                200,
                pagina(
                    "Usuários",
                    self._tela_usuarios(usuario, csrf, mensagem=msg),
                    usuario,
                    csrf,
                ),
            )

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
                        usuario, csrf, mensagem="Senha redefinida."
                    ),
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
            <section class="cartao estreito">
              <h1>Cadastro de Equipamento</h1>
              {aviso(erro)}
              {ok(mensagem)}
              <form method="post" action="/cadastro">
                <input type="hidden" name="csrf" value="{csrf}">
                <label for="patrimonio">Nº de Patrimônio (opcional)</label>
                <input id="patrimonio" name="patrimonio" value="{_esc(valores.get('patrimonio', ''))}">
                <label for="numero_serie">Nº de Série</label>
                <input id="numero_serie" name="numero_serie" value="{_esc(valores.get('numero_serie', ''))}" required autofocus>
                <label for="modelo">Equipamento (pesquise ou digite um novo)</label>
                {campo_equipamento}
                <label for="situacao">Situação</label>
                {campo_situacao}
                <label for="localizacao_atual">Localização Atual</label>
                {campo_localizacao}
                <label for="origem">Origem</label>
                {campo_origem}
                <label for="observacoes">Observações (opcional)</label>
                <input id="observacoes" name="observacoes" value="{_esc(valores.get('observacoes', ''))}">
                <button type="submit">Cadastrar</button>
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
            <section class="cartao estreito">
              <h1>Editar Equipamento</h1>
              {aviso(erro)}
              {ok(mensagem)}
              <form method="post" action="/equipamentos/editar">
                <input type="hidden" name="csrf" value="{csrf}">
                <input type="hidden" name="equipamento_id" value="{_esc(_val('id'))}">
                <label for="patrimonio">Nº de Patrimônio (opcional)</label>
                <input id="patrimonio" name="patrimonio" value="{_esc(_val('patrimonio'))}">
                <label for="numero_serie">Nº de Série</label>
                <input id="numero_serie" name="numero_serie" value="{_esc(_val('numero_serie'))}" required>
                <label for="modelo">Equipamento</label>
                {campo_equipamento}
                <label for="situacao">Situação</label>
                {campo_situacao}
                <label for="localizacao_atual">Localização Atual</label>
                {campo_localizacao}
                <label for="origem">Origem</label>
                {campo_origem}
                <label for="observacoes">Observações (opcional)</label>
                <input id="observacoes" name="observacoes" value="{_esc(_val('observacoes'))}">
                <button type="submit">Salvar alterações</button>
                <p><a href="/consulta">Voltar para Consulta</a></p>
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
                    estado.db_path, "localizacao", localizacao_atual
                )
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
                pagina(
                    "Cadastro", self._form_cadastro(
                        csrf, mensagem=msg), usuario, csrf
                ),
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
                    estado.db_path, "localizacao", localizacao_atual
                )
                salvar_opcao_cadastro(estado.db_path, "origem", origem)
            except ValueError as erro:
                dados_form = dict(formulario)
                dados_form["id"] = equip_id
                self._html(
                    400,
                    pagina(
                        "Editar Equipamento",
                        self._form_editar_equipamento(
                            csrf, dados_form, erro=str(erro)
                        ),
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
                        csrf,
                        mensagem="Equipamento atualizado com sucesso.",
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
                    estilo_linha = ' style="background-color:#fef3c7;"' if (
                        dup_s or dup_p) else ""
                    badge_s = ' <strong style="color:#b45309;">(REPETIDO)</strong>' if dup_s else ""
                    badge_p = ' <strong style="color:#b45309;">(REPETIDO)</strong>' if dup_p else ""

                    if item["id"] in na_fila:
                        acao_fila = "<span>Na fila</span>"
                    else:
                        acao_fila = (
                            f'<form method="post" action="/fila/adicionar">'
                            f'<input type="hidden" name="csrf" value="{csrf}">'
                            f'<input type="hidden" name="equipamento_id" value="{item["id"]}">'
                            f'<input type="hidden" name="q" value="{_esc(termo)}">'
                            f'<button type="submit">Adicionar à fila</button>'
                            f'</form>'
                        )
                    acao_editar = f'<a href="/equipamentos/editar?id={item["id"]}">Editar</a>'
                    linhas += (
                        f"<tr{estilo_linha}>"
                        f"<td>{_esc(item['numero_serie'])}{badge_s}</td>"
                        f"<td>{_esc(item['patrimonio'])}{badge_p}</td>"
                        f"<td>{_esc(item['modelo'])}</td>"
                        f"<td>{_esc(situacao)}</td>"
                        f"<td>{_esc(localizacao)}</td>"
                        f"<td>{_esc(origem)}</td>"
                        f"<td>{_esc(item['status'])}</td>"
                        f"<td>{_esc(item['data_entrada'])}</td>"
                        f"<td>{acao_editar}</td>"
                        f"<td>{acao_fila}</td>"
                        "</tr>"
                    )
                tabela = f"""
                <div class="tabela-responsiva">
                <table>
                  <thead>
                    <tr>
                      <th>Nº de Série</th>
                      <th>Patrimônio</th>
                      <th>Equipamento</th>
                      <th>Situação</th>
                      <th>Localização Atual</th>
                      <th>Origem</th>
                      <th>Status</th>
                      <th>Data de Entrada</th>
                      <th>Editar</th>
                      <th>Fila</th>
                    </tr>
                  </thead>
                  <tbody>{linhas}</tbody>
                </table>
                </div>
                """
            else:
                tabela = "<p>Nenhum equipamento encontrado.</p>"

            alerta_dup = ""
            if series_dup or patr_dup:
                alerta_dup = aviso(
                    "Atenção: há itens com número de série ou patrimônio repetido destacados em amarelo na tabela."
                )

            return f"""
            <h1>Consulta de Equipamentos</h1>
            {alerta_dup}
            {aviso(erro)}
            {ok(mensagem)}
            <form method="get" action="/consulta" class="estreito">
              <label for="q">Buscar por série, patrimônio, equipamento, localização ou origem</label>
              <input id="q" name="q" value="{_esc(termo)}" placeholder="Ex.: SN-100">
              <button type="submit">Buscar</button>
            </form>
            {tabela}
            """

        def _tela_fila(self, csrf, usuario, erro="", mensagem="", escopo="minha", termo=""):
            is_admin = usuario["perfil"] == "admin"
            escopo = "geral" if (escopo == "geral" and is_admin) else "minha"
            alvo = None if escopo == "geral" else usuario["id"]
            itens = listar_fila(estado.db_path, alvo, termo=termo)
            if is_admin:
                alternar = (
                    '<p><a href="/fila?escopo=minha">Ver só minha fila</a> | '
                    '<a href="/fila?escopo=geral">Ver fila geral</a></p>'
                )
            else:
                alternar = ""
            titulo = (
                "Fila geral da AR"
                if escopo == "geral"
                else f"Minha fila da AR ({_esc(usuario['login'])})"
            )
            busca_html = f"""
            <form method="get" action="/fila" class="estreito">
              <input type="hidden" name="escopo" value="{_esc(escopo)}">
              <label for="q_fila">Pesquisar na fila (série, patrimônio ou modelo)</label>
              <input id="q_fila" name="q" value="{_esc(termo)}" placeholder="Ex.: SN-100">
              <button type="submit">Pesquisar</button>
            </form>
            """

            if itens:
                linhas = "".join(
                    "<tr>"
                    f"<td>{_esc(item['numero_serie'])}</td>"
                    f"<td>{_esc(item['patrimonio'])}</td>"
                    f"<td>{_esc(item['modelo'])}</td>"
                    f"<td>{_esc(item['data_entrada'])}</td>"
                    f"<td>"
                    f'<form method="post" action="/fila/remover">'
                    f'<input type="hidden" name="csrf" value="{csrf}">'
                    f'<input type="hidden" name="equipamento_id" value="{item["id"]}">'
                    f'<input type="hidden" name="escopo" value="{_esc(escopo)}">'
                    f'<button type="submit">Remover</button>'
                    f'</form>'
                    f"</td>"
                    "</tr>"
                    for item in itens
                )
                tabela = f"""
                <table>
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
                <form method="post" action="/fila/limpar" class="estreito">
                  <input type="hidden" name="csrf" value="{csrf}">
                  <input type="hidden" name="escopo" value="{_esc(escopo)}">
                  <label for="referencia_ar">Referência da AR concluída (e-Docs)</label>
                  <input id="referencia_ar" name="referencia_ar" placeholder="Ex.: AR-2026-01" required>
                  <button type="submit">Limpar fila</button>
                </form>
                """
            else:
                msg_vazia = (
                    "Nenhum item na fila corresponde à pesquisa."
                    if termo
                    else 'A fila está vazia. Adicione equipamentos pela tela de <a href="/consulta">Consulta</a>.'
                )
                tabela = f"""
                <p>{msg_vazia}</p>
                <button type="button" disabled>Limpar fila</button>
                <p class="nota">O botão fica inativo enquanto a fila estiver vazia ou até você confirmar que a AR deu certo.</p>
                """

            return f"""
            <h1>{titulo}</h1>
            {alternar}
            {aviso(REGRA_FILA)}
            {aviso(erro)}
            {ok(mensagem)}
            {busca_html}
            <p>Não existe limpeza automática. Os itens abaixo permanecem na fila até você confirmar a AR e clicar em <strong>Limpar fila</strong>.</p>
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
                        f"<td>{_esc(item['referencia_ar'])}</td>"
                        f"<td>{_esc(item['numero_serie'])}</td>"
                        f"<td>{_esc(item['patrimonio'])}</td>"
                        f"<td>{_esc(item['modelo'])}</td>"
                        f"<td>{_esc(responsavel)}</td>"
                        f"<td>{_esc(item['data_entrada_ref'])}</td>"
                        f"<td>{_esc(data_saida)}</td>"
                        "</tr>"
                    )
                tabela = f"""
                <div class="tabela-responsiva">
                <table>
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
                tabela = "<p>Nenhuma saída de AR registrada ainda.</p>"

            return f"""
            <h1>Histórico de ARs</h1>
            <form method="get" action="/historico" class="estreito">
              <label for="q">Buscar por AR, série, patrimônio, equipamento ou usuário</label>
              <input id="q" name="q" value="{_esc(termo)}" placeholder="Ex.: AR-2026-01">
              <button type="submit">Buscar</button>
              <p><a href="{link_exportar}"><button type="button">Baixar planilha (CSV)</button></a></p>
            </form>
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
            <section class="cartao estreito">
              <h1>BipaAR 2.0</h1>
              <p>Entre com o usuário deste computador central.</p>
              {aviso(erro)}
              <form method="post" action="/login">
                <input type="hidden" name="csrf" value="{csrf}">
                <label for="login">Login</label>
                <input id="login" name="login" autocomplete="username" required>
                <label for="senha">Senha</label>
                <input id="senha" name="senha" type="password" autocomplete="current-password" required>
                <button type="submit">Entrar</button>
              </form>
            </section>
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
                        '<h1>Pedido recusado</h1><p>Abra a tela de entrada de novo.</p><p><a href="/login">Voltar para o login</a></p>',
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
    return servidor
