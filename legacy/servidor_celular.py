import io
import json
import os
import subprocess
import sys
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import pandas as pd
from openpyxl import load_workbook

PLANILHA = "Controle de Ativos TIC - APP (11).xlsx"
ABA_CADASTRO = "Cadastro"
ABA_SAIDA = "Saída"
ARQUIVO_TEMP = "fila_ar_temp.json"

df = None
ultima_modificacao = 0
lock_planilha = threading.Lock()


def obter_planilha():
    global df, ultima_modificacao
    mtime = os.path.getmtime(PLANILHA)
    if df is None or mtime != ultima_modificacao:
        print(">>> Planilha atualizada detectada! Recarregando dados...")
        novo_df = pd.read_excel(PLANILHA, sheet_name=ABA_CADASTRO, dtype=str).fillna("")
        for col in ("Nº DE PATRIMÔNIO", "Nº DE SÉRIE"):
            if col in novo_df.columns:
                novo_df[col] = novo_df[col].str.strip()
        df = novo_df
        ultima_modificacao = mtime
    return df


def carregar_fila():
    if os.path.exists(ARQUIVO_TEMP):
        try:
            with open(ARQUIVO_TEMP, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return []


def salvar_fila(fila):
    with open(ARQUIVO_TEMP, "w", encoding="utf-8") as f:
        json.dump(fila, f, ensure_ascii=False, indent=2)


def garantir_coluna_data(ws):
    """Garante que exista uma coluna 'DATA' na aba e retorna os cabeçalhos atualizados."""
    cabecalhos = [str(c.value).strip() if c.value is not None else "" for c in ws[1]]
    if "DATA" not in [c.upper() for c in cabecalhos]:
        nova_col = len(cabecalhos) + 1
        ws.cell(row=1, column=nova_col, value="DATA")
        cabecalhos.append("DATA")
    return cabecalhos


def obter_ou_criar_aba_saida(wb):
    """Retorna a aba 'Saída' (ou cria com os cabeçalhos padrão se não existir)."""
    if ABA_SAIDA in wb.sheetnames:
        ws = wb[ABA_SAIDA]
        garantir_coluna_data(ws)
        return ws
    ws = wb.create_sheet(title=ABA_SAIDA)
    padrao = [
        "DATA",
        "EQUIPAMENTO",
        "Nº DE PATRIMÔNIO",
        "Nº DE SÉRIE",
        "SITUAÇÃO",
        "LOCALIZAÇÃO ATUAL",
        "ORIGEM",
    ]
    ws.append(padrao)
    return ws


def mover_para_saida_e_limpar(fila_enviada):
    """Move os itens enviados da aba Cadastro para a aba Saída com a data atual e limpa a fila."""
    global ultima_modificacao
    data_agora = datetime.now().strftime("%d/%m/%Y %H:%M")

    with lock_planilha:
        try:
            wb = load_workbook(PLANILHA)
            ws_cad = wb[ABA_CADASTRO]
            ws_sai = obter_ou_criar_aba_saida(wb)

            cab_cad = garantir_coluna_data(ws_cad)
            cab_sai = [str(c.value).strip() if c.value is not None else "" for c in ws_sai[1]]

            idx_pat = cab_cad.index("Nº DE PATRIMÔNIO") if "Nº DE PATRIMÔNIO" in cab_cad else -1
            idx_ser = cab_cad.index("Nº DE SÉRIE") if "Nº DE SÉRIE" in cab_cad else -1

            pats_enviar = {str(it.get("Nº DE PATRIMÔNIO", "")).strip() for it in fila_enviada if str(it.get("Nº DE PATRIMÔNIO", "")).strip()}
            sers_enviar = {str(it.get("Nº DE SÉRIE", "")).strip() for it in fila_enviada if str(it.get("Nº DE SÉRIE", "")).strip()}

            linhas_para_deletar = []
            for row_idx in range(2, ws_cad.max_row + 1):
                valores = [ws_cad.cell(row=row_idx, column=c_idx).value for c_idx in range(1, len(cab_cad) + 1)]
                pat_val = str(valores[idx_pat]).strip() if idx_pat >= 0 and valores[idx_pat] is not None else ""
                ser_val = str(valores[idx_ser]).strip() if idx_ser >= 0 and valores[idx_ser] is not None else ""

                if (pat_val and pat_val in pats_enviar) or (ser_val and ser_val in sers_enviar):
                    registro = {cab_cad[i]: ("" if valores[i] is None else str(valores[i]).strip()) for i in range(len(cab_cad))}
                    registro["DATA"] = data_agora
                    registro["SITUAÇÃO"] = "ENVIADO AR"

                    nova_linha_sai = []
                    for col in cab_sai:
                        if col.upper() == "DATA":
                            nova_linha_sai.append(data_agora)
                        else:
                            nova_linha_sai.append(registro.get(col, ""))
                    ws_sai.append(nova_linha_sai)

                    ultima_linha_sai = ws_sai.max_row
                    for c_idx, col in enumerate(cab_sai, start=1):
                        if col in ("Nº DE PATRIMÔNIO", "Nº DE SÉRIE"):
                            ws_sai.cell(row=ultima_linha_sai, column=c_idx).number_format = "@"

                    linhas_para_deletar.append(row_idx)

            for r_idx in reversed(linhas_para_deletar):
                ws_cad.delete_rows(r_idx, 1)

            wb.save(PLANILHA)
            ultima_modificacao = 0
            salvar_fila([])
            print(f">>> {len(linhas_para_deletar)} item(ns) movido(s) de '{ABA_CADASTRO}' para '{ABA_SAIDA}' e fila limpa.")
        except PermissionError:
            print(">>> AVISO: Planilha aberta no Excel! Não foi possível mover os itens para 'Saída'.")
        except Exception as e:
            print(f">>> Erro ao mover itens para 'Saída': {e}")


def reiniciar_processo():
    """Sobe uma nova instância do servidor_celular.py e encerra a atual."""
    pasta_script = os.path.dirname(os.path.abspath(__file__))
    caminho_script = os.path.abspath(__file__)
    subprocess.Popen(
        [sys.executable, caminho_script],
        cwd=pasta_script
    )
    os._exit(0)


ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <defs>
    <linearGradient id="bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#1e3a8a"/>
      <stop offset="100%" stop-color="#0f172a"/>
    </linearGradient>
    <linearGradient id="laser" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#22c55e" stop-opacity="0.2"/>
      <stop offset="50%" stop-color="#4ade80" stop-opacity="1"/>
      <stop offset="100%" stop-color="#22c55e" stop-opacity="0.2"/>
    </linearGradient>
  </defs>
  <rect width="512" height="512" rx="112" fill="url(#bg)"/>
  <g fill="#f8fafc">
    <rect x="108" y="136" width="22" height="240" rx="6"/>
    <rect x="148" y="136" width="12" height="240" rx="5"/>
    <rect x="178" y="136" width="32" height="240" rx="6"/>
    <rect x="228" y="136" width="14" height="240" rx="5"/>
    <rect x="260" y="136" width="28" height="240" rx="6"/>
    <rect x="306" y="136" width="14" height="240" rx="5"/>
    <rect x="338" y="136" width="26" height="240" rx="6"/>
    <rect x="382" y="136" width="22" height="240" rx="6"/>
  </g>
  <rect x="72" y="246" width="368" height="20" rx="10" fill="url(#laser)"/>
  <circle cx="390" cy="392" r="56" fill="#2563eb" stroke="#0f172a" stroke-width="10"/>
  <path d="M366 392 l16 16 l34 -34" fill="none" stroke="#ffffff" stroke-width="14" stroke-linecap="round" stroke-linejoin="round"/>
</svg>"""

MANIFEST_JSON = json.dumps({
    "name": "BipaAR — Controle de Ativos TIC",
    "short_name": "BipaAR",
    "description": "Coletor de patrimônio e envio automático para AR no e-Docs",
    "start_url": "/",
    "display": "standalone",
    "background_color": "#111827",
    "theme_color": "#1e3a8a",
    "orientation": "portrait",
    "icons": [
        {
            "src": "/icon.svg",
            "sizes": "any",
            "type": "image/svg+xml",
            "purpose": "any maskable"
        }
    ]
}, ensure_ascii=False, indent=2)

HTML = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
  <title>BipaAR</title>
  <meta name="theme-color" content="#1e3a8a">
  <meta name="mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-capable" content="yes">
  <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
  <meta name="apple-mobile-web-app-title" content="BipaAR">
  <link rel="manifest" href="/manifest.json">
  <link rel="icon" type="image/svg+xml" href="/icon.svg">
  <link rel="apple-touch-icon" href="/icon.svg">
  <style>
    body { font-family: system-ui, -apple-system, sans-serif; margin: 16px; background: #111827; color: #f9fafb; }
    .topo { display: flex; align-items: center; gap: 12px; margin-bottom: 14px; }
    .topo img { width: 40px; height: 40px; border-radius: 10px; }
    .topo h2 { margin: 0; font-size: 1.35rem; letter-spacing: 0.3px; }
    .topo span { display: block; font-size: 0.78rem; color: #9ca3af; }
    h3 { margin-top: 0; font-size: 1.05rem; }
    label { display: block; margin-top: 10px; font-size: 0.9rem; color: #d1d5db; }
    input { width: 100%; padding: 14px; font-size: 1.05rem; border-radius: 8px; border: 1px solid #374151; box-sizing: border-box; margin-top: 4px; background: #f9fafb; color: #111827; }
    button { width: 100%; padding: 14px; margin-top: 10px; font-size: 1rem; font-weight: bold; border: none; border-radius: 8px; cursor: pointer; }
    .btn-buscar { background: #2563eb; color: white; }
    .btn-add { background: #16a34a; color: white; }
    .btn-cad { background: #d97706; color: white; }
    .btn-rel { background: #7c3aed; color: white; }
    .btn-reset { background: #4b5563; color: white; }
    .card { background: #1f2937; padding: 14px; border-radius: 10px; margin-top: 14px; }
    .erro { color: #f87171; margin-top: 10px; font-weight: bold; }
    .ok { color: #4ade80; margin-top: 10px; font-weight: bold; }
    .item-fila { border-bottom: 1px solid #374151; padding: 6px 0; font-size: 0.9rem; }
    .datas-grid { display: flex; gap: 10px; }
    .datas-grid > div { flex: 1; }
  </style>
</head>
<body>
  <div class="topo">
    <img src="/icon.svg" alt="BipaAR">
    <div>
      <h2>BipaAR</h2>
      <span>Controle de Ativos TIC • e-Docs</span>
    </div>
  </div>

  <form onsubmit="buscar(event)">
    <input id="codigo" type="text" placeholder="Patrimônio ou Nº de Série" autofocus autocomplete="off">
    <button type="submit" class="btn-buscar">Buscar</button>
  </form>

  <div id="msg"></div>
  <div id="resultado"></div>

  <datalist id="lista-equipamentos"></datalist>
  <datalist id="lista-situacoes"></datalist>
  <datalist id="lista-locais"></datalist>
  <datalist id="lista-origens"></datalist>

  <div class="card">
    <strong>Na fila (<span id="qtd">0</span>):</strong>
    <div id="lista"></div>
    <button type="button" class="btn-buscar" onclick="enviarParaAR()">Enviar fila para AR (e-Docs)</button>
  </div>

  <div class="card">
    <h3>Relatório de Entradas e Saídas</h3>
    <div class="datas-grid">
      <div>
        <label>Data Inicial</label>
        <input id="rel-inicio" type="date">
      </div>
      <div>
        <label>Data Final</label>
        <input id="rel-fim" type="date">
      </div>
    </div>
    <button type="button" class="btn-rel" onclick="baixarRelatorio()">Baixar Relatório (.xlsx)</button>
  </div>

  <div class="card">
    <button type="button" class="btn-reset" onclick="reiniciarServidor()">Reiniciar servidor no PC</button>
  </div>

  <script>
    let itemAtual = null;
    let timerBusca = null;
    let ultimoCodigoBuscado = "";
    const inputCodigo = document.getElementById('codigo');

    function carregarOpcoes() {
      fetch('/opcoes')
        .then(function(r) { return r.json(); })
        .then(function(op) {
          document.getElementById('lista-equipamentos').innerHTML = (op['EQUIPAMENTO'] || []).map(function(v) { return '<option value="' + v.replace(/"/g, '&quot;') + '">'; }).join('');
          document.getElementById('lista-situacoes').innerHTML = (op['SITUAÇÃO'] || []).map(function(v) { return '<option value="' + v.replace(/"/g, '&quot;') + '">'; }).join('');
          document.getElementById('lista-locais').innerHTML = (op['LOCALIZAÇÃO ATUAL'] || []).map(function(v) { return '<option value="' + v.replace(/"/g, '&quot;') + '">'; }).join('');
          document.getElementById('lista-origens').innerHTML = (op['ORIGEM'] || []).map(function(v) { return '<option value="' + v.replace(/"/g, '&quot;') + '">'; }).join('');
        });
    }

    function atualizarFila() {
      fetch('/fila')
        .then(function(r) { return r.json(); })
        .then(function(fila) {
          document.getElementById('qtd').innerText = fila.length;
          document.getElementById('lista').innerHTML = fila
            .map(function(it, i) {
              return '<div class="item-fila">' + String(i + 1).padStart(2, '0') + ' | ' + it['EQUIPAMENTO'] + ' | Pat: ' + it['Nº DE PATRIMÔNIO'] + '</div>';
            })
            .join('');
        });
    }

    function buscar(e) {
      if (e) e.preventDefault();
      clearTimeout(timerBusca);
      const codigo = inputCodigo.value.trim();
      if (!codigo) return;
      buscarCodigo(codigo);
    }

    function abrirFormularioCadastro(codigo) {
      document.getElementById('resultado').innerHTML =
        '<div class="card">' +
          '<h3 style="margin-top:0">Cadastrar Novo Equipamento</h3>' +
          '<label>Equipamento</label>' +
          '<input id="cad-equip" list="lista-equipamentos" placeholder="Escolha ou digite">' +
          '<label>Nº de Patrimônio</label>' +
          '<input id="cad-pat" value="' + codigo + '">' +
          '<label>Nº de Série</label>' +
          '<input id="cad-serie" placeholder="Opcional ou bipe">' +
          '<label>Situação</label>' +
          '<input id="cad-sit" list="lista-situacoes" value="EM ESTOQUE">' +
          '<label>Localização Atual</label>' +
          '<input id="cad-local" list="lista-locais" value="GTI - Almoxarifado">' +
          '<label>Origem</label>' +
          '<input id="cad-origem" list="lista-origens" placeholder="Escolha ou digite">' +
          '<button type="button" class="btn-add" onclick="salvarCadastro()">Salvar na Planilha</button>' +
        '</div>';
    }

    function salvarCadastro() {
      const novo = {
        'EQUIPAMENTO': document.getElementById('cad-equip').value.trim(),
        'Nº DE PATRIMÔNIO': document.getElementById('cad-pat').value.trim(),
        'Nº DE SÉRIE': document.getElementById('cad-serie').value.trim(),
        'SITUAÇÃO': document.getElementById('cad-sit').value.trim(),
        'LOCALIZAÇÃO ATUAL': document.getElementById('cad-local').value.trim(),
        'ORIGEM': document.getElementById('cad-origem').value.trim()
      };
      if (!novo['EQUIPAMENTO']) {
        document.getElementById('msg').innerHTML = '<div class="erro">Informe o Equipamento antes de salvar.</div>';
        return;
      }
      fetch('/cadastrar', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(novo)
      })
        .then(function(r) { return r.json(); })
        .then(function(res) {
          if (res.ok) {
            document.getElementById('msg').innerHTML = '<div class="ok">' + res.msg + '</div>';
            document.getElementById('resultado').innerHTML = '';
            inputCodigo.value = '';
            ultimoCodigoBuscado = '';
            carregarOpcoes();
            inputCodigo.focus();
          } else {
            document.getElementById('msg').innerHTML = '<div class="erro">' + res.erro + '</div>';
          }
        });
    }

    function buscarCodigo(codigo) {
      ultimoCodigoBuscado = codigo;
      document.getElementById('msg').innerHTML = '';
      fetch('/buscar?codigo=' + encodeURIComponent(codigo))
        .then(function(r) { return r.json(); })
        .then(function(data) {
          if (!data.encontrado) {
            itemAtual = null;
            document.getElementById('msg').innerHTML = '<div class="erro">' + data.erro + '</div>';
            document.getElementById('resultado').innerHTML =
              '<button type="button" class="btn-cad" onclick="abrirFormularioCadastro(ultimoCodigoBuscado)">Cadastrar este equipamento</button>';
            inputCodigo.select();
            return;
          }
          itemAtual = data.item;
          document.getElementById('resultado').innerHTML =
            '<div class="card">' +
              '<div><b>Equipamento:</b> ' + itemAtual['EQUIPAMENTO'] + '</div>' +
              '<div><b>Patrimônio:</b> ' + itemAtual['Nº DE PATRIMÔNIO'] + '</div>' +
              '<div><b>Série:</b> ' + itemAtual['Nº DE SÉRIE'] + '</div>' +
              '<div><b>Situação:</b> ' + itemAtual['SITUAÇÃO'] + '</div>' +
              '<div><b>Local:</b> ' + itemAtual['LOCALIZAÇÃO ATUAL'] + '</div>' +
              '<button type="button" class="btn-add" onclick="adicionar()">Adicionar à fila</button>' +
            '</div>';
        });
    }

    function adicionar() {
      if (!itemAtual) return;
      fetch('/adicionar', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(itemAtual)
      })
        .then(function(r) { return r.json(); })
        .then(function(res) {
          if (res.ok) {
            document.getElementById('msg').innerHTML = '<div class="ok">Adicionado! (' + res.total + ' na fila)</div>';
            document.getElementById('resultado').innerHTML = '';
            inputCodigo.value = '';
            ultimoCodigoBuscado = '';
            inputCodigo.focus();
            atualizarFila();
          } else {
            document.getElementById('msg').innerHTML = '<div class="erro">' + res.erro + '</div>';
          }
        });
    }

    function enviarParaAR() {
      if (!confirm('Iniciar o preenchimento da AR no PC? Os itens serão movidos do Cadastro para a Saída.')) return;
      document.getElementById('msg').innerHTML = '<div class="ok">Enviando comando para o PC...</div>';
      fetch('/enviar_ar', { method: 'POST' })
        .then(function(r) { return r.json(); })
        .then(function(res) {
          if (res.ok) {
            document.getElementById('msg').innerHTML = '<div class="ok">' + res.msg + '</div>';
            setTimeout(atualizarFila, 6500);
          } else {
            document.getElementById('msg').innerHTML = '<div class="erro">' + res.erro + '</div>';
          }
        })
        .catch(function() {
          document.getElementById('msg').innerHTML = '<div class="erro">Sem conexão com o servidor no PC.</div>';
        });
    }

    function baixarRelatorio() {
      const inicio = document.getElementById('rel-inicio').value;
      const fim = document.getElementById('rel-fim').value;
      window.location.href = '/relatorio?inicio=' + encodeURIComponent(inicio) + '&fim=' + encodeURIComponent(fim);
    }

    function reiniciarServidor() {
      if (!confirm('Reiniciar o servidor Python no PC agora?')) return;
      document.getElementById('msg').innerHTML = '<div class="ok">Reiniciando servidor... a página vai recarregar em 3s.</div>';
      fetch('/reiniciar', { method: 'POST' })
        .then(function() {
          setTimeout(function() { location.reload(); }, 3000);
        })
        .catch(function() {
          setTimeout(function() { location.reload(); }, 3000);
        });
    }

    inputCodigo.addEventListener('keydown', function(e) {
      if (e.key === 'Enter' || e.keyCode === 13) {
        e.preventDefault();
        buscar();
      }
    });

    inputCodigo.addEventListener('input', function() {
      clearTimeout(timerBusca);
      const val = inputCodigo.value.trim();
      if (val.length >= 6 && val !== ultimoCodigoBuscado) {
        timerBusca = setTimeout(function() {
          buscarCodigo(val);
        }, 350);
      }
    });

    carregarOpcoes();
    atualizarFila();
  </script>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    def _enviar_json(self, dados, status=200):
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(corpo)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/":
            corpo = HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(corpo)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(corpo)
        elif parsed.path == "/manifest.json":
            corpo = MANIFEST_JSON.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/manifest+json; charset=utf-8")
            self.send_header("Content-Length", str(len(corpo)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(corpo)
        elif parsed.path == "/icon.svg":
            corpo = ICON_SVG.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "image/svg+xml; charset=utf-8")
            self.send_header("Content-Length", str(len(corpo)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(corpo)
        elif parsed.path == "/fila":
            self._enviar_json(carregar_fila())
        elif parsed.path == "/buscar":
            codigo = parse_qs(parsed.query).get("codigo", [""])[0].strip()
            tabela = obter_planilha()
            resultado = tabela[(tabela["Nº DE PATRIMÔNIO"] == codigo) | (
                tabela["Nº DE SÉRIE"] == codigo)]
            if resultado.empty:
                self._enviar_json(
                    {"encontrado": False, "erro": f"'{codigo}' não encontrado na planilha."})
            else:
                eq = resultado.iloc[0]
                self._enviar_json({
                    "encontrado": True,
                    "item": {
                        "EQUIPAMENTO": eq["EQUIPAMENTO"],
                        "Nº DE PATRIMÔNIO": eq["Nº DE PATRIMÔNIO"],
                        "Nº DE SÉRIE": eq["Nº DE SÉRIE"],
                        "SITUAÇÃO": eq["SITUAÇÃO"],
                        "LOCALIZAÇÃO ATUAL": eq["LOCALIZAÇÃO ATUAL"],
                    },
                })
        elif parsed.path == "/opcoes":
            tabela = obter_planilha()
            opcoes = {
                "EQUIPAMENTO": sorted(set(tabela["EQUIPAMENTO"].dropna()) - {""}),
                "SITUAÇÃO": sorted(set(tabela["SITUAÇÃO"].dropna()) - {""}),
                "LOCALIZAÇÃO ATUAL": sorted(set(tabela["LOCALIZAÇÃO ATUAL"].dropna()) - {""}),
                "ORIGEM": sorted(set(tabela["ORIGEM"].dropna()) - {""}) if "ORIGEM" in tabela.columns else [],
            }
            self._enviar_json(opcoes)
        elif parsed.path == "/relatorio":
            params = parse_qs(parsed.query)
            inicio_str = params.get("inicio", [""])[0].strip()
            fim_str = params.get("fim", [""])[0].strip()

            def filtrar_por_data(dataframe):
                if "DATA" not in dataframe.columns or (not inicio_str and not fim_str):
                    return dataframe
                datas = pd.to_datetime(dataframe["DATA"], dayfirst=True, errors="coerce")
                mask = pd.Series(True, index=dataframe.index)
                if inicio_str:
                    dt_ini = pd.to_datetime(inicio_str)
                    mask = mask & (datas >= dt_ini)
                if fim_str:
                    dt_fim = pd.to_datetime(fim_str) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)
                    mask = mask & (datas <= dt_fim)
                return dataframe[mask]

            with lock_planilha:
                df_cad = pd.read_excel(PLANILHA, sheet_name=ABA_CADASTRO, dtype=str).fillna("")
                xl = pd.ExcelFile(PLANILHA)
                if ABA_SAIDA in xl.sheet_names:
                    df_sai = pd.read_excel(PLANILHA, sheet_name=ABA_SAIDA, dtype=str).fillna("")
                else:
                    df_sai = pd.DataFrame()

            df_cad_filt = filtrar_por_data(df_cad)
            df_sai_filt = filtrar_por_data(df_sai) if not df_sai.empty else df_sai

            buffer = io.BytesIO()
            with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
                df_cad_filt.to_excel(writer, sheet_name="Entradas_Cadastro", index=False)
                df_sai_filt.to_excel(writer, sheet_name="Saidas_AR", index=False)
            conteudo = buffer.getvalue()

            nome_arq = f"Relatorio_AR_{inicio_str or 'inicio'}_a_{fim_str or 'hoje'}.xlsx"
            self.send_response(200)
            self.send_header("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            self.send_header("Content-Disposition", f'attachment; filename="{nome_arq}"')
            self.send_header("Content-Length", str(len(conteudo)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(conteudo)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if self.path == "/adicionar":
            tamanho = int(self.headers.get("Content-Length", 0))
            eq = json.loads(self.rfile.read(tamanho).decode("utf-8"))
            fila = carregar_fila()
            ja_existe = any(
                (it["Nº DE PATRIMÔNIO"] == eq["Nº DE PATRIMÔNIO"]
                 and eq["Nº DE PATRIMÔNIO"] != "")
                or (it["Nº DE SÉRIE"] == eq["Nº DE SÉRIE"] and eq["Nº DE SÉRIE"] != "")
                for it in fila
            )
            if ja_existe:
                self._enviar_json(
                    {"ok": False, "erro": "Esse equipamento já está na fila!"})
                return
            fila.append({
                "EQUIPAMENTO": eq["EQUIPAMENTO"],
                "Nº DE PATRIMÔNIO": eq["Nº DE PATRIMÔNIO"],
                "Nº DE SÉRIE": eq["Nº DE SÉRIE"],
            })
            salvar_fila(fila)
            self._enviar_json({"ok": True, "total": len(fila)})
        elif self.path == "/cadastrar":
            tamanho = int(self.headers.get("Content-Length", 0))
            novo = json.loads(self.rfile.read(tamanho).decode("utf-8"))
            novo["DATA"] = datetime.now().strftime("%d/%m/%Y %H:%M")

            with lock_planilha:
                try:
                    wb = load_workbook(PLANILHA)
                    ws = wb[ABA_CADASTRO]

                    cabecalhos = garantir_coluna_data(ws)
                    linha = []
                    for col in cabecalhos:
                        if col.upper() == "DATA":
                            linha.append(novo["DATA"])
                        else:
                            linha.append(str(novo.get(col, "")).strip())
                    ws.append(linha)

                    ultima_linha = ws.max_row
                    for idx, col in enumerate(cabecalhos, start=1):
                        if col in ("Nº DE PATRIMÔNIO", "Nº DE SÉRIE"):
                            ws.cell(row=ultima_linha, column=idx).number_format = "@"

                    wb.save(PLANILHA)
                    global ultima_modificacao
                    ultima_modificacao = 0

                    self._enviar_json({"ok": True, "msg": "Equipamento cadastrado com data na planilha!"})
                except PermissionError:
                    self._enviar_json({
                        "ok": False,
                        "erro": "A planilha está aberta no Excel! Feche o arquivo no PC e tente salvar de novo."
                    })
                except Exception as e:
                    self._enviar_json({"ok": False, "erro": f"Erro ao salvar: {e}"})
        elif self.path == "/enviar_ar":
            fila = carregar_fila()
            if not fila:
                self._enviar_json({"ok": False, "erro": "A fila está vazia! Bipe algum equipamento primeiro."})
                return
            try:
                pasta_script = os.path.dirname(os.path.abspath(__file__))
                caminho_script = os.path.join(pasta_script, "conferir_e_salvar.py")
                python_exe = sys.executable
                if python_exe.lower().endswith("pythonw.exe"):
                    python_exe = python_exe[:-5] + ".exe"

                def executar_envio(itens_envio):
                    proc = subprocess.Popen(
                        [python_exe, caminho_script],
                        cwd=pasta_script,
                        stdin=subprocess.PIPE,
                        text=True,
                        creationflags=subprocess.CREATE_NEW_CONSOLE
                    )
                    try:
                        proc.communicate(input="\nenviar\nS\n", timeout=120)
                    except Exception:
                        pass
                    mover_para_saida_e_limpar(itens_envio)

                threading.Thread(target=executar_envio, args=[list(fila)], daemon=True).start()
                self._enviar_json({
                    "ok": True,
                    "msg": f"Envio automático iniciado com {len(fila)} item(ns)!"
                })
            except Exception as e:
                self._enviar_json({"ok": False, "erro": f"Erro ao iniciar o script: {e}"})
        elif self.path == "/reiniciar":
            self._enviar_json({"ok": True, "msg": "Reiniciando servidor..."})
            threading.Timer(0.5, reiniciar_processo).start()
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        pass


if __name__ == "__main__":
    print("Servidor BipaAR rodando na porta 5000...")
    ThreadingHTTPServer(("0.0.0.0", 5000), Handler).serve_forever()