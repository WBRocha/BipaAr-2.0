from html import escape


def _item_nav(href: str, rotulo: str, ativo: bool) -> str:
    classe = ' class="ativo"' if ativo else ""
    return f'<a href="{href}"{classe}>{rotulo}</a>'


def pagina(titulo, corpo, usuario=None, csrf=""):
    if usuario:
        t = (titulo or "").lower()
        eh_admin = usuario["perfil"] == "admin"

        itens = [
            _item_nav("/painel", "Painel", "painel" in t),
            _item_nav("/consulta", "Consulta", "consulta" in t),
            _item_nav("/cadastro", "Cadastro",
                      "cadastro" in t or "editar" in t),
            _item_nav("/fila", "Fila da AR", "fila" in t),
            _item_nav("/historico", "Histórico", "hist" in t),
            _item_nav("/edocs", "e-Docs", "e-docs" in t or "edocs" in t),
        ]
        if eh_admin:
            itens.append(_item_nav("/usuarios", "Usuários",
                         "usuário" in t or "usuario" in t))
            itens.append(_item_nav("/senha", "Senha", "senha" in t))

        navegacao = f"""
        <header class="topo">
          <div class="topo-inner">
            <div class="brand-row">
              <div class="brand">
                <span class="brand-icon" aria-hidden="true">📘</span>
                <div>
                  <a href="/painel" style="color:inherit;text-decoration:none;">
                    <h1>BipaAR 2.0</h1>
                  </a>
                  <p>Gestão de Equipamentos · {escape(usuario["nome"])} ({escape(usuario["perfil"])})</p>
                </div>
              </div>
              <form method="post" action="/sair" style="margin:0;">
                <input type="hidden" name="csrf" value="{escape(csrf)}">
                <button type="submit" class="btn-secundario">Sair</button>
              </form>
            </div>
            <nav class="nav-tabs">
              {"".join(itens)}
            </nav>
          </div>
        </header>
        """
        classe_main = "container"
        rodape = """
        <footer>
          BipaAR 2.0 · Gestão de Equipamentos e Controle de AR
        </footer>
        """
    else:
        navegacao = ""
        classe_main = "full-page"
        rodape = ""

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(titulo)}</title>
  <link rel="stylesheet" href="/static/estilo.css">
</head>
<body>
  {navegacao}
  <main class="{classe_main}">
    {corpo}
  </main>
  {rodape}
</body>
</html>"""


def aviso(texto):
    return f'<p class="aviso">{escape(texto)}</p>' if texto else ""


def ok(texto):
    return f'<p class="ok alert-ok">{escape(texto)}</p>' if texto else ""
