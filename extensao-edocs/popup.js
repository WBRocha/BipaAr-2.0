let itensFila = [];

const statusEl = document.getElementById("status");
const btnPreencher = document.getElementById("preencher");

document.getElementById("carregar").addEventListener("click", async () => {
  const base = document.getElementById("servidor").value.replace(/\/$/, "");
  statusEl.textContent = "Consultando a fila...";
  btnPreencher.disabled = true;
  itensFila = [];

  try {
    const resp = await fetch(`${base}/api/fila?escopo=minha`, {
      credentials: "include"
    });
    if (!resp.ok) {
      statusEl.textContent = "Faça login no BipaAR neste navegador primeiro.";
      return;
    }
    const dados = await resp.json();
    itensFila = dados.itens || [];
    statusEl.textContent = `${itensFila.length} item(ns) prontos para ${dados.usuario}.`;
    btnPreencher.disabled = itensFila.length === 0;
  } catch (err) {
    statusEl.textContent = `Erro ao conectar: ${err.message}`;
  }
});

btnPreencher.addEventListener("click", async () => {
  if (!itensFila.length) return;

  statusEl.textContent = "Preenchendo a tabela no e-Docs...";
  const [aba] = await chrome.tabs.query({ active: true, currentWindow: true });

  // Como o TinyMCE fica em um iframe, executamos no contexto principal (MAIN)
  // para poder acessar o objeto global tinymce.activeEditor se disponível.
  const resultados = await chrome.scripting.executeScript({
    target: { tabId: aba.id, allFrames: true },
    world: "MAIN",
    args: [itensFila],
    func: (itens) => {
      const normalizar = (txt) => (txt || "").replace(/\s+/g, " ").trim().toUpperCase();

      const encontrarTabelaAR = (doc) => {
        if (!doc) return null;
        const tabelas = Array.from(doc.querySelectorAll("table"));
        return tabelas.find((t) => {
          const texto = normalizar(t.innerText);
          return texto.includes("AUTORIZAMOS O REMANEJAMENTO") && texto.includes("PATRIM");
        }) || null;
      };

      const obterEditorTinyMCE = () => {
        try {
          if (window.tinymce && window.tinymce.activeEditor) {
            return window.tinymce.activeEditor;
          }
          if (window.parent && window.parent.tinymce && window.parent.tinymce.activeEditor) {
            return window.parent.tinymce.activeEditor;
          }
        } catch (e) {
          // Cross-origin ou inacessível neste frame
        }
        return null;
      };

      const tabela = encontrarTabelaAR(document);
      if (!tabela) return { ok: false, motivo: "nao_encontrada" };

      const editor = obterEditorTinyMCE();
      const tbody = tabela.querySelector("tbody") || tabela;

      const mapearLinhas = () => {
        const todas = Array.from(tbody.querySelectorAll("tr"));
        const idxCabecalho = todas.findIndex((tr) => {
          const t = normalizar(tr.innerText);
          return t.includes("ITEM") && t.includes("DESCRI") && t.includes("PATRIM");
        });
        if (idxCabecalho === -1) return null;

        const idxLinhaTotal = todas.findIndex((tr, i) =>
          i > idxCabecalho && normalizar(tr.innerText).includes("QUANTIDADE TOTAL")
        );
        if (idxLinhaTotal === -1) return null;

        const linhasDados = [];
        for (let i = idxCabecalho + 1; i < idxLinhaTotal; i++) {
          const tr = todas[i];
          if (tr.querySelectorAll("td").length >= 4) {
            linhasDados.push(tr);
          }
        }
        return { todas, idxCabecalho, idxLinhaTotal, linhaTotal: todas[idxLinhaTotal], linhasDados };
      };

      let mapa = mapearLinhas();
      if (!mapa || mapa.linhasDados.length === 0) {
        return { ok: false, motivo: "estrutura_invalida" };
      }

      const limparCelulas = (tr) => {
        tr.querySelectorAll("td").forEach((td) => {
          const p = td.querySelector("p");
          if (p) {
            p.textContent = "";
          } else {
            td.textContent = "";
          }
        });
      };

      // Insere linhas extras se houver mais itens na fila do que linhas vazias
      let linhasCriadas = 0;
      let usouComandoTinyMCE = false;

      while (mapa.linhasDados.length < itens.length) {
        const ultimaLinha = mapa.linhasDados[mapa.linhasDados.length - 1];
        const qtdAntes = mapa.linhasDados.length;

        if (editor && typeof editor.execCommand === "function") {
          try {
            const primeiraCelula = ultimaLinha.querySelector("td");
            editor.selection.select(primeiraCelula, true);
            editor.selection.collapse(true);
            editor.execCommand("mceTableInsertRowAfter");
            mapa = mapearLinhas();
            if (mapa && mapa.linhasDados.length > qtdAntes) {
              limparCelulas(mapa.linhasDados[mapa.linhasDados.length - 1]);
              linhasCriadas++;
              usouComandoTinyMCE = true;
              continue;
            }
          } catch (e) {
            // Cai no fallback abaixo
          }
        }

        // Fallback: clona a última linha preservando bordas e estilos data-mce-style
        const novaLinha = ultimaLinha.cloneNode(true);
        limparCelulas(novaLinha);
        tbody.insertBefore(novaLinha, mapa.linhaTotal);
        mapa = mapearLinhas();
        linhasCriadas++;
      }

      const preencherCelula = (td, valor) => {
        const p = td.querySelector("p");
        if (p) {
          p.textContent = valor;
        } else {
          td.textContent = valor;
        }
      };

      // Preenche cada item com numeração 01, 02, 03...
      itens.forEach((item, idx) => {
        const celulas = Array.from(mapa.linhasDados[idx].querySelectorAll("td"));
        const numeroItem = String(idx + 1).padStart(2, "0");
        preencherCelula(celulas[0], numeroItem);
        preencherCelula(celulas[1], item.modelo || "");
        preencherCelula(celulas[2], item.patrimonio || "");
        preencherCelula(celulas[3], item.numero_serie || "");
      });

      // Atualiza o total de itens na última célula da linha QUANTIDADE TOTAL DE ITENS
      const celulasTotal = Array.from(mapa.linhaTotal.querySelectorAll("td"));
      const ultimaCelula = celulasTotal[celulasTotal.length - 1];
      if (ultimaCelula) {
        preencherCelula(ultimaCelula, String(itens.length).padStart(2, "0"));
      }

      // Notifica o TinyMCE e o formulário do e-Docs que houve alteração
      document.body.dispatchEvent(new Event("input", { bubbles: true }));
      document.body.dispatchEvent(new Event("change", { bubbles: true }));
      if (editor) {
        try {
          if (typeof editor.setDirty === "function") editor.setDirty(true);
          if (typeof editor.save === "function") editor.save();
          if (typeof editor.fire === "function") editor.fire("change");
        } catch (e) {}
      }

      return { ok: true, preenchidos: itens.length, linhasCriadas, usouComandoTinyMCE };
    }
  });

  const sucesso = resultados.find((r) => r.result && r.result.ok);
  if (sucesso) {
    const { preenchidos, linhasCriadas, usouComandoTinyMCE } = sucesso.result;
    const extra = linhasCriadas > 0
      ? ` (${linhasCriadas} linha(s) inserida(s)${usouComandoTinyMCE ? " via TinyMCE" : ""})`
      : "";
    statusEl.textContent = `${preenchidos} item(ns) preenchidos${extra}! Confira e clique em Salvar Rascunho.`;
  } else {
    statusEl.textContent = "Não encontrei a tabela da AR nesta aba. Certifique-se de que o documento está aberto.";
  }
});