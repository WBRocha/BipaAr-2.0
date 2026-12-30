from html import escape


def _item_nav(href: str, rotulo: str, ativo: bool) -> str:
    classe = ' class="ativo"' if ativo else ""
    return f'<a href="{href}"{classe}>{rotulo}</a>'


_SCANNER_HTML = """
<style>
  #video-scanner {
    width: 100%;
    max-height: 52vh;
    object-fit: cover;
    border-radius: 8px;
    background: #000;
    display: block;
  }
</style>

<div id="modal-scanner" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,0.88);z-index:9999;padding:10px;box-sizing:border-box;overflow-y:auto;">
  <div style="max-width:480px;max-height:92vh;margin:8px auto;background:#fff;border-radius:10px;padding:12px;color:#111;display:flex;flex-direction:column;gap:8px;box-sizing:border-box;">
    <div style="display:flex;justify-content:space-between;align-items:center;flex-shrink:0;">
      <strong>Ler código de barras</strong>
      <button type="button" onclick="fecharScanner()" style="padding:6px 12px;cursor:pointer;">Fechar</button>
    </div>

    <video id="video-scanner" playsinline muted></video>

    <div style="flex-shrink:0;">
      <p id="status-scanner" style="margin:0 0 8px;font-size:0.85rem;color:#444;text-align:center;">Iniciando câmera...</p>
      <div style="display:flex;gap:8px;justify-content:center;">
        <button type="button" id="btn-foto-codigo" style="width:100%;padding:12px;font-size:1rem;cursor:pointer;background:#0b5ed7;color:#fff;border:none;border-radius:8px;font-weight:bold;">
          📸 Tirar foto do código
        </button>
        <input type="file" id="input-foto-codigo" accept="image/*" capture="environment" style="display:none;">
      </div>
    </div>
  </div>
</div>

<script src="https://unpkg.com/@zxing/browser@latest/umd/zxing-browser.min.js"></script>
<script>
  let _zxingReader = null;
  let _zxingControls = null;
  let _inputAlvo = null;

  function _preencherECancelar(texto) {
    if (_inputAlvo) {
      _inputAlvo.value = texto.trim();
      _inputAlvo.dispatchEvent(new Event("input", { bubbles: true }));
      _inputAlvo.dispatchEvent(new Event("change", { bubbles: true }));
    }
    fecharScanner();
  }

  function _pararCamera() {
    if (_zxingControls) {
      try { _zxingControls.stop(); } catch (e) {}
      _zxingControls = null;
    }
    const video = document.getElementById("video-scanner");
    if (video && video.srcObject) {
      video.srcObject.getTracks().forEach(t => t.stop());
      video.srcObject = null;
    }
  }

  function _imagemParaCanvas(arquivo, maxLado = 2000, angulo = 0) {
    return new Promise((resolve, reject) => {
      const url = URL.createObjectURL(arquivo);
      const img = new Image();
      img.onload = () => {
        URL.revokeObjectURL(url);
        let w = img.width;
        let h = img.height;
        if (w > maxLado || h > maxLado) {
          if (w > h) {
            h = Math.round((h * maxLado) / w);
            w = maxLado;
          } else {
            w = Math.round((w * maxLado) / h);
            h = maxLado;
          }
        }
        const canvas = document.createElement("canvas");
        const rad = (angulo * Math.PI) / 180;
        if (angulo === 90 || angulo === 270) {
          canvas.width = h;
          canvas.height = w;
        } else {
          canvas.width = w;
          canvas.height = h;
        }
        const ctx = canvas.getContext("2d");
        ctx.translate(canvas.width / 2, canvas.height / 2);
        ctx.rotate(rad);
        ctx.drawImage(img, -w / 2, -h / 2, w, h);

        const imgData = ctx.getImageData(0, 0, canvas.width, canvas.height);
        const d = imgData.data;
        const fator = 1.6;
        for (let i = 0; i < d.length; i += 4) {
          let cinza = 0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2];
          cinza = fator * (cinza - 128) + 128;
          cinza = cinza < 0 ? 0 : cinza > 255 ? 255 : cinza;
          d[i] = d[i + 1] = d[i + 2] = cinza;
        }
        ctx.putImageData(imgData, 0, 0);
        resolve(canvas);
      };
      img.onerror = (err) => {
        URL.revokeObjectURL(url);
        reject(err);
      };
      img.src = url;
    });
  }

  async function abrirScanner(input) {
    const status = document.getElementById("status-scanner");
    if (typeof ZXingBrowser === "undefined") {
      alert("A biblioteca ZXing não carregou. Verifique se o aparelho tem internet.");
      return;
    }

    _inputAlvo = input;
    document.getElementById("modal-scanner").style.display = "block";
    status.textContent = "Iniciando câmera...";

    _zxingReader = new ZXingBrowser.BrowserMultiFormatReader();
    const video = document.getElementById("video-scanner");

    try {
      _zxingControls = await _zxingReader.decodeFromConstraints(
        {
          video: {
            facingMode: { ideal: "environment" },
            width: { ideal: 1280 },
            height: { ideal: 720 }
          }
        },
        video,
        (result, err) => {
          if (result && result.getText) {
            _preencherECancelar(result.getText());
          }
        }
      );
      status.textContent = "Aproxime bem perto na horizontal ou tire uma foto.";
    } catch (err) {
      status.textContent = "Câmera ao vivo indisponível. Use o botão abaixo.";
    }
  }

  function fecharScanner() {
    document.getElementById("modal-scanner").style.display = "none";
    _pararCamera();
  }

  document.addEventListener("DOMContentLoaded", () => {
    const btnFoto = document.getElementById("btn-foto-codigo");
    const inputFoto = document.getElementById("input-foto-codigo");

    btnFoto.addEventListener("click", () => {
      inputFoto.value = "";
      inputFoto.click();
    });

    inputFoto.addEventListener("change", async (e) => {
      const arquivo = e.target.files && e.target.files[0];
      if (!arquivo) return;
      const status = document.getElementById("status-scanner");
      status.textContent = "Analisando foto com alto contraste...";
      _pararCamera();

      try {
        const reader = new ZXingBrowser.BrowserMultiFormatReader();
        for (const angulo of [0, 90, 270, 180]) {
          const canvas = await _imagemParaCanvas(arquivo, 2000, angulo);
          try {
            const res = await reader.decodeFromCanvas(canvas);
            if (res && res.getText) {
              _preencherECancelar(res.getText());
              return;
            }
          } catch (_) {}
        }
        status.textContent = "Não encontrei o código na foto. Aproxime mais e evite reflexo.";
      } catch (err) {
        status.textContent = "Erro ao ler a foto: " + err;
      }
    });

    const seletores = 'input[name="numero_serie"], input[name="patrimonio"], input[name="q"]';
    const campos = Array.from(document.querySelectorAll(seletores)).filter(
      (i) => i.type !== "hidden"
    );

    campos.forEach((input, idx) => {
      if (input.dataset.scannerAtivo) return;
      input.dataset.scannerAtivo = "1";

      // Suporte ao leitor TC200 (USB/HID): ao bipar patrimônio, pula para o próximo campo sem enviar antes da hora
      input.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && input.name !== "q") {
          const proximo = campos[idx + 1];
          if (proximo) {
            e.preventDefault();
            input.value = input.value.trim();
            proximo.focus();
            proximo.select();
          }
        }
      });

      const wrapper = document.createElement("div");
      wrapper.style.display = "flex";
      wrapper.style.gap = "8px";
      wrapper.style.alignItems = "center";
      wrapper.style.width = "100%";

      input.parentNode.insertBefore(wrapper, input);
      wrapper.appendChild(input);
      input.style.flex = "1";

      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = "📷 Ler";
      btn.title = "Ler código de barras ou QR com a câmera";
      btn.style.whiteSpace = "nowrap";
      btn.style.padding = "8px 12px";
      btn.style.cursor = "pointer";
      btn.addEventListener("click", () => abrirScanner(input));
      wrapper.appendChild(btn);
    });

    // Foco automático no primeiro campo de leitura ao abrir a tela (pronto para bipar no TC200)
    if (campos.length > 0) {
      campos[0].focus();
    }
  });
</script>
"""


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
        scanner = _SCANNER_HTML
    else:
        navegacao = ""
        classe_main = "full-page"
        rodape = ""
        scanner = ""

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(titulo)}</title>
  <link rel="stylesheet" href="/static/estilo.css">
  <link rel="manifest" href="/static/manifest.json">
  <meta name="theme-color" content="#0b5ed7">
  <link rel="apple-touch-icon" href="/static/icone-192.png">
</head>
<body>
  {navegacao}
  <main class="{classe_main}">
    {corpo}
  </main>
  {rodape}
  {scanner}
</body>
</html>"""


def aviso(texto):
    return f'<p class="aviso">{escape(texto)}</p>' if texto else ""


def ok(texto):
    return f'<p class="ok alert-ok">{escape(texto)}</p>' if texto else ""
