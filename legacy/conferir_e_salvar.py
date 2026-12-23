import json
import os
import pandas as pd
from playwright.sync_api import sync_playwright

# --- Configurações ---
PLANILHA = "Controle de Ativos TIC - APP (11).xlsx"
ABA = "Cadastro"
ARQUIVO_TEMP = "fila_ar_temp.json"


def carregar_fila():
    if os.path.exists(ARQUIVO_TEMP):
        try:
            with open(ARQUIVO_TEMP, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"[!] Erro ao ler fila temporária: {e}")
    return []


def salvar_fila(fila):
    with open(ARQUIVO_TEMP, "w", encoding="utf-8") as f:
        json.dump(fila, f, ensure_ascii=False, indent=2)


def limpar_fila():
    if os.path.exists(ARQUIVO_TEMP):
        os.remove(ARQUIVO_TEMP)


def verificar_se_esta_logado(page):
    url_atual = page.url.lower()
    if "login" in url_atual or "acessocidadao" in url_atual:
        return False
    return True


def preencher_tabela_tinymce(page, itens):
    """
    Diagnostica os iframes da página, encontra a tabela dentro do TinyMCE
    e preenche a partir da primeira linha vazia, mantendo a numeração sequencial.
    """
    qtd_iframes = page.locator("iframe").count()
    print(f"[DEBUG] URL atual: {page.url}")
    print(f"[DEBUG] Total de iframes encontrados na página: {qtd_iframes}")

    frame_alvo = None
    for i in range(qtd_iframes):
        f = page.frame_locator("iframe").nth(i)
        try:
            if f.locator("body#tinymce").count() > 0:
                print(f"[DEBUG] TinyMCE encontrado no iframe #{i}")
                frame_alvo = f
                break
        except Exception:
            continue

    if frame_alvo is None:
        raise RuntimeError(
            "Nenhum iframe com body#tinymce foi encontrado. "
            "Verifique se o script conectou na aba certa do e-Docs."
        )

    body = frame_alvo.locator("body#tinymce")
    body.wait_for(state="visible", timeout=5000)

    resultado = body.evaluate(
        """(bodyEl, itens) => {
            const tabelas = bodyEl.querySelectorAll('table');
            const linhas = Array.from(bodyEl.querySelectorAll('table tr'));
            let indiceCabecalho = -1;

            for (let i = 0; i < linhas.length; i++) {
                const texto = linhas[i].innerText.toUpperCase();
                if (texto.includes('ITEM') && (texto.includes('PATRIM') || texto.includes('SÉRIE') || texto.includes('SERIE'))) {
                    indiceCabecalho = i;
                    break;
                }
            }

            if (indiceCabecalho === -1) {
                return { ok: false, motivo: 'Cabeçalho ITEM/PATRIMÔNIO não encontrado', tabelas: tabelas.length, linhas: linhas.length };
            }

            // Encontra a primeira linha vazia abaixo do cabeçalho (para não sobrescrever itens já preenchidos)
            const limparTexto = (el) => (el ? (el.innerText || el.textContent || '').replace(/\\u00a0/g, ' ').trim() : '');
            let proximaLinha = indiceCabecalho + 1;
            let numeroInicial = 1;

            for (let i = indiceCabecalho + 1; i < linhas.length; i++) {
                const tds = linhas[i].querySelectorAll('td');
                if (tds.length < 4) break;

                const txtEquip = limparTexto(tds[1]);
                const txtPat = limparTexto(tds[2]);
                const txtSerie = limparTexto(tds[3]);

                if (txtEquip !== '' || txtPat !== '' || txtSerie !== '') {
                    proximaLinha = i + 1;
                    numeroInicial++;
                } else {
                    proximaLinha = i;
                    break;
                }
            }

            let preenchidos = 0;
            for (let k = 0; k < itens.length; k++) {
                const tr = linhas[proximaLinha + k];
                if (!tr) break;

                const tds = tr.querySelectorAll('td');
                if (tds.length >= 4) {
                    const num = String(numeroInicial + k).padStart(2, '0');
                    tds[0].innerHTML = `<p style="text-align: center;">${num}</p>`;
                    tds[1].innerHTML = `<p>${itens[k]['EQUIPAMENTO']}</p>`;
                    tds[2].innerHTML = `<p style="text-align: center;">${itens[k]['Nº DE PATRIMÔNIO']}</p>`;
                    tds[3].innerHTML = `<p style="text-align: center;">${itens[k]['Nº DE SÉRIE']}</p>`;
                    preenchidos++;
                }
            }

            bodyEl.dispatchEvent(new Event('input', { bubbles: true }));
            bodyEl.dispatchEvent(new Event('change', { bubbles: true }));
            bodyEl.dispatchEvent(new KeyboardEvent('keyup', { bubbles: true }));

            return {
                ok: true,
                preenchidos,
                indiceCabecalho,
                proximaLinha,
                numeroInicial,
                tabelas: tabelas.length,
                linhas: linhas.length
            };
        }""",
        itens,
    )

    print(f"[DEBUG] Resultado no TinyMCE: {resultado}")
    if not resultado.get("ok"):
        raise RuntimeError(f"Falha ao preencher: {resultado.get('motivo')}")


# --- Carrega a planilha ---
df = pd.read_excel(PLANILHA, sheet_name=ABA, dtype=str).fillna("")
df["Nº DE PATRIMÔNIO"] = df["Nº DE PATRIMÔNIO"].str.strip()
df["Nº DE SÉRIE"] = df["Nº DE SÉRIE"].str.strip()

fila_equipamentos = carregar_fila()

if fila_equipamentos:
    print(
        f"\n[RECUPERADO] Existem {len(fila_equipamentos)} equipamento(s) salvo(s) da última sessão!")

with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp("http://localhost:9222")
    context = browser.contexts[0]

    page = None
    for aba in context.pages:
        if "e-docs" in aba.url.lower():
            page = aba
            break
    if page is None:
        page = context.pages[0]

    print(f">>> Conectado na aba: {page.url}")
    input("\nConfira se está na tela da AR e pressione ENTER aqui...")

    while True:
        print("\n" + "=" * 60)
        print(f"Itens na fila para a AR: {len(fila_equipamentos)}")
        codigo = input(
            "Bipe/digite o PATRIMÔNIO ou Nº DE SÉRIE | 'ver' | 'enviar' | 'sair': "
        ).strip()

        if not codigo:
            continue

        if codigo.lower() == "sair":
            print("Saindo... Sua fila continua salva em", ARQUIVO_TEMP)
            break

        if codigo.lower() == "ver":
            if not fila_equipamentos:
                print("A fila está vazia.")
            else:
                for i, item in enumerate(fila_equipamentos, 1):
                    print(
                        f"{i:02d} | {item['EQUIPAMENTO']} | "
                        f"Pat: {item['Nº DE PATRIMÔNIO']} | "
                        f"Série: {item['Nº DE SÉRIE']}"
                    )
            continue

        if codigo.lower() == "enviar":
            if not fila_equipamentos:
                print("[!] Não há equipamentos na fila para enviar.")
                continue

            if not verificar_se_esta_logado(page):
                print("\n[ALERTA] A sessão do e-Docs parece ter expirado!")
                input(
                    "Faça login novamente no navegador, abra a AR e pressione ENTER...")
                if not verificar_se_esta_logado(page):
                    print(
                        "[!] Ainda parece deslogado. Seus dados continuam salvos em segurança.")
                    continue

            try:
                preencher_tabela_tinymce(page, fila_equipamentos)
                print(
                    f"\n>>> {len(fila_equipamentos)} item(ns) preenchido(s) diretamente na tabela da AR!")

                confirmar_limpeza = input(
                    "\nConfira na tela do navegador. Já salvou/enviou a AR? Limpar a fila temporária? (S/N): "
                ).strip().lower()

                if confirmar_limpeza == "s":
                    fila_equipamentos = []
                    limpar_fila()
                    print("Fila limpa e pronta para a próxima AR.")
                else:
                    print("Fila mantida no arquivo JSON por segurança.")

            except Exception as e:
                print(f"[!] Erro ao preencher o e-Docs: {e}")
                print("Seus dados continuam salvos no arquivo temporário.")
            continue

        # Busca na planilha por Patrimônio OU Nº de Série
        resultado = df[
            (df["Nº DE PATRIMÔNIO"] == codigo) | (df["Nº DE SÉRIE"] == codigo)
        ]

        if resultado.empty:
            print(
                f"[!] '{codigo}' não encontrado em Nº DE PATRIMÔNIO nem em Nº DE SÉRIE.")
            continue

        eq = resultado.iloc[0]

        ja_existe = any(
            (item["Nº DE PATRIMÔNIO"] == eq["Nº DE PATRIMÔNIO"]
             and eq["Nº DE PATRIMÔNIO"] != "")
            or (item["Nº DE SÉRIE"] == eq["Nº DE SÉRIE"] and eq["Nº DE SÉRIE"] != "")
            for item in fila_equipamentos
        )
        if ja_existe:
            print(
                f"[!] Atenção: esse equipamento ({eq['Nº DE PATRIMÔNIO']} / {eq['Nº DE SÉRIE']}) já está na fila!")
            continue

        print("\n--- DADOS ENCONTRADOS PARA CONFERÊNCIA ---")
        print(f"Descrição (Equipamento): {eq['EQUIPAMENTO']}")
        print(f"Nº Patrimônio:           {eq['Nº DE PATRIMÔNIO']}")
        print(f"Nº Série:                {eq['Nº DE SÉRIE']}")
        print(f"Situação:                {eq['SITUAÇÃO']}")
        print(f"Localização Atual:       {eq['LOCALIZAÇÃO ATUAL']}")
        print("-" * 42)

        confirmar = input("Adicionar à fila da AR? (S/N): ").strip().lower()
        if confirmar == "s":
            registro = {
                "EQUIPAMENTO": eq["EQUIPAMENTO"],
                "Nº DE PATRIMÔNIO": eq["Nº DE PATRIMÔNIO"],
                "Nº DE SÉRIE": eq["Nº DE SÉRIE"],
            }
            fila_equipamentos.append(registro)
            salvar_fila(fila_equipamentos)
            print(
                f">>> Item {len(fila_equipamentos):02d} salvo em {ARQUIVO_TEMP}!")