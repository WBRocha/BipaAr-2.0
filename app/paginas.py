from html import escape


def pagina(titulo, corpo, usuario=None, csrf=""):
    if usuario:
        navegacao = f"""
        <header class="topo">
          <div>
            <a class="marca" href="/painel">BipaAR 2.0</a>
            <span>{escape(usuario["nome"])} · {escape(usuario["perfil"])}</span>
          </div>
          <form method="post" action="/sair">
            <input type="hidden" name="csrf" value="{escape(csrf)}">
            <button type="submit" class="secundario">Sair</button>
          </form>
        </header>
        <nav>
          <a href="/painel">Painel</a>
          <a href="/consulta">Consulta</a>
          <a href="/cadastro">Cadastro</a>
          <a href="/fila">Fila</a>
          <a href="/historico">Histórico</a>
          <a href="/edocs">e-Docs</a>
          {('<a href="/usuarios">Usuários</a>' if usuario["perfil"] == "admin" else "")}
          <a href="/senha">Senha</a>
        </nav>
        """
    else:
        navegacao = ""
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
  <main>
    {corpo}
  </main>
</body>
</html>"""


def aviso(texto):
    return f'<p class="aviso">{escape(texto)}</p>' if texto else ""


def ok(texto):
    return f'<p class="ok">{escape(texto)}</p>' if texto else ""
