<div align="center">

# BipaAR 2.0

### Gestão de equipamentos de TIC e apoio à emissão de Autorizações de Remessa

Sistema web local para controle de estoque, consulta e cadastro de equipamentos, organização da fila de ARs, histórico de saídas e integração com o e-Docs por meio de extensão para Microsoft Edge.

</div>

---

## 📌 Sobre o projeto

O **BipaAR 2.0** centraliza as principais rotinas de controle patrimonial e auxilia os usuários na preparação das Autorizações de Remessa (AR) no e-Docs.

A aplicação possui interface web responsiva, suporte a **PWA (atalho com ícone na tela inicial)**, autenticação por usuário, controle de acesso por perfil e banco de dados SQLite mantido no computador servidor.

> **Atenção:** o banco de dados `data/bipaar.db` deve permanecer somente no computador servidor. Os demais computadores e coletores acessam o sistema pela rede e não devem manter cópias independentes do banco.

## ✨ Funcionalidades

### 🔐 Autenticação e usuários

- Login e alteração de senha.
- Perfis de acesso **admin** e **operador**.
- Senhas armazenadas com hash.
- Proteção CSRF nos formulários.
- Criação, ativação, desativação, redefinição de senha e exclusão de usuários.
- Proteção contra a exclusão ou desativação da própria conta.
- Geração do arquivo `data/senha_inicial.txt` com a senha inicial do administrador na primeira execução.
- Liberação pública da rota `/static/` (CSS, `manifest.json` e ícones) antes da autenticação, permitindo que o navegador baixe os ícones do atalho sem redirecionar para o login.

### 📦 Cadastro de equipamentos

- Cadastro de número de série, patrimônio, equipamento/modelo, situação, localização atual, origem e observações.
- Número de série obrigatório e único.
- Número de patrimônio opcional e único.
- Autocomplete pesquisável para facilitar o preenchimento.
- Memorização de novas opções em `opcoes_cadastro`.

### 🔎 Consulta e manutenção

- Pesquisa por número de série, patrimônio, equipamento, localização ou origem.
- Destaque em amarelo e selo **REPETIDO** para números de série ou patrimônios duplicados.
- Edição dos dados de um equipamento.
- Exclusão com confirmação.
- Inclusão de equipamentos na fila diretamente pela consulta.

> A exclusão de um equipamento também remove seus vínculos com a fila e o histórico. Utilize essa operação com atenção, especialmente em registros reais.

### 📋 Fila de Autorização de Remessa (AR)

- Visualização de **Minha fila**, separada por usuário.
- Visualização da **Fila geral**, disponível somente para administradores.
- Pesquisa por série, patrimônio ou modelo.
- Remoção individual de itens sem excluir o equipamento do cadastro.
- Integração com a extensão do e-Docs para auxiliar no preenchimento da AR.

**A fila não é limpa automaticamente.** Os itens só são retirados quando o usuário informa a referência da AR e aciona **Limpar fila**. Essa ação gera o registro de saída correspondente (`tipo = 'SAIDA'`).

### 🧾 Histórico de ARs

- Listagem das saídas confirmadas (`tipo = 'SAIDA'`).
- Pesquisa por referência da AR, série, patrimônio, equipamento ou usuário.
- Exportação para CSV compatível com Excel.
- Arquivo CSV em UTF-8 com BOM e separador `;`.

### 📱 Interface responsiva, Leitor TC200 e Câmera

A interface adapta-se a computadores, celulares e coletores de dados (como o **TC200**), com tabelas que possuem rolagem horizontal em telas estreitas.

- **Leitor físico TC200 (modo teclado/HID):**
  - Foco automático no primeiro campo de leitura ao abrir a tela (`q`, `patrimonio` ou `numero_serie`).
  - Nos formulários de cadastro/edição, ao bipar um código e o leitor enviar `Enter`, o sistema **pula automaticamente para o próximo campo** em vez de enviar o formulário pela metade.
  - Na tela de **Consulta (`q`)**, o `Enter` dispara a busca normalmente.
- **Leitura por câmera / foto (`@zxing/browser`):**
  - Disponível como opção complementar para celulares nos campos de leitura (`📷 Ler`).
  - Modal ajustado à tela (`max-height: 52vh`) mantendo o botão **📸 Tirar foto do código** sempre visível.
  - Processamento em tons de cinza e alto contraste (`fator = 1.6`) com teste em 4 rotações (`0°`, `90°`, `270°`, `180°`) para auxiliar em etiquetas metálicas com reflexo.

### ⭐ PWA e Ícone na Tela Inicial

O sistema conta com `manifest.json` e ícones personalizados com fundo branco sólido e margem interna para não cortar as bordas em nenhum dispositivo:

- **Windows (PC):** atalho `BipaAR 2.0.lnk` na Área de Trabalho usando `app/static/icone.ico`.
- **Android / TC200 / iOS:** instalável como atalho **Adicionar à tela inicial** com os ícones `icone-192.png` e `icone-512.png`.

### 🧩 Extensão do e-Docs para Microsoft Edge

A extensão consulta a fila do usuário autenticado por meio da rota `/api/fila` e auxilia no preenchimento da AR.

---

## 🗂️ Estrutura do projeto

```text
BipaAr-2.0/
├── app/
│   ├── __init__.py
│   ├── __main__.py
│   ├── db.py              # SQLite, estrutura do banco e autenticação
│   ├── paginas.py         # Estrutura HTML, layout base, PWA e scanner TC200/câmera
│   ├── regras.py          # Textos e regras da fila
│   ├── servicos.py        # Regras de negócio e operações do sistema
│   ├── servidor.py        # Servidor HTTP/HTTPS, rotas e liberação pública de /static/
│   └── static/
│       ├── estilo.css     # Estilos responsivos
│       ├── manifest.json  # Configuração PWA (nome, cores e ícones)
│       ├── logo.png       # Imagem base do ícone (fundo branco)
│       ├── icone-192.png  # Ícone PWA (192x192)
│       ├── icone-512.png  # Ícone PWA (512x512)
│       └── icone.ico      # Ícone para atalho do Windows / favicon
├── data/
│   ├── bipaar.db          # Banco de dados central (somente no servidor)
│   └── senha_inicial.txt  # Senha inicial do administrador, quando gerada
├── extensao-edocs/
│   ├── manifest.json      # Configuração da extensão
│   ├── popup.html
│   └── popup.js           # Consulta a fila no servidor
├── tests/                 # Testes automatizados
├── cert.pem               # Certificado SSL/TLS (HTTPS para celular/TC200)
├── key.pem                # Chave privada SSL/TLS
├── iniciar_bipaar.bat     # Inicia o servidor
└── parar_bipaar.bat       # Encerra o servidor
```

## 🚀 Uso diário

### 1. Iniciar o servidor

No computador que hospeda o sistema, dê dois cliques no atalho **`BipaAR 2.0`** da Área de Trabalho ou execute:

```text
iniciar_bipaar.bat
```

Para encerrar ou reiniciar o servidor, utilize:

```text
parar_bipaar.bat
```

O servidor escuta em `0.0.0.0` (quando os arquivos `cert.pem` e `key.pem` existem na raiz, a porta `5000` sobe com **HTTPS**).

### 2. Acessar o sistema

| Onde acessar | Endereço |
|---|---|
| No próprio servidor (HTTP) | `http://127.0.0.1:5001/login` |
| Celular / TC200 na rede (HTTPS) | `https://IP_DO_SERVIDOR:5000/login` |
| Outro PC na rede | `http://IP_DO_SERVIDOR:5000` (ou `https://` se o certificado estiver ativo) |

> **Nota sobre HTTPS no celular/TC200:** na primeira vez que acessar usando o certificado autoassinado (`cert.pem`), o navegador exibirá um aviso de segurança. Toque em **Avançado → Ir para o site** para liberar o acesso e os recursos de câmera/PWA.

### 3. Instalar o ícone na tela inicial (PC, celular e TC200)

* **No Windows (PC):** rode no PowerShell dentro da pasta `BipaAr-2.0`:
  ```powershell
  $WshShell = New-Object -ComObject WScript.Shell
  $Desktop = [Environment]::GetFolderPath("Desktop")
  $Atalho = $WshShell.CreateShortcut("$Desktop\BipaAR 2.0.lnk")
  $Atalho.TargetPath = "C:\Automação AR\BipaAr-2.0\iniciar_bipaar.bat"
  $Atalho.WorkingDirectory = "C:\Automação AR\BipaAr-2.0"
  $Atalho.Description = "Abrir BipaAR 2.0"
  $Atalho.IconLocation = "C:\Automação AR\BipaAr-2.0\app\static\icone.ico"
  $Atalho.Save()
  ```
* **No Android / TC200 (Chrome ou Edge):**
  1. Abra `https://IP_DO_SERVIDOR:5000/login`.
  2. Toque no menu **⋮ (três pontos)** → **Adicionar à tela inicial** → **Adicionar**.
  *(Se já existia um atalho antigo com ícone genérico, apague-o antes de adicionar novamente.)*
* **No iPhone (Safari):**
  1. Abra `https://IP_DO_SERVIDOR:5000/login`.
  2. Toque em **Compartilhar** → **Adicionar à Tela de Início**.

### 4. Fluxo básico de trabalho

1. Acesse **Cadastro** para registrar um equipamento (você pode bipar diretamente com o TC200).
2. Entre em **Consulta** e localize o equipamento.
3. Confira possíveis duplicidades e, se necessário, edite os dados.
4. Clique em **+ Fila**.
5. Acesse **Fila da AR** e revise os equipamentos.
6. Utilize a extensão do e-Docs no Microsoft Edge para auxiliar no preenchimento da AR.
7. Depois de conferir a AR no e-Docs, informe sua **Referência da AR** no sistema.
8. Clique em **Limpar fila** para registrar a saída.
9. Consulte ou exporte os registros em **Histórico**.

---

## 💻 Configurar outro computador como cliente

> **Importante:** não copie a pasta inteira `BipaAr-2.0` para os computadores clientes. O arquivo `data/bipaar.db` deve permanecer exclusivamente no servidor central.

### 1. Acessar o sistema

No computador cliente, abra o navegador e acesse o endereço do servidor (`IP_DO_SERVIDOR:5000`).

### 2. Instalar a extensão no Microsoft Edge

1. Copie somente a pasta `extensao-edocs` para um local fixo no computador cliente. Exemplo:

   ```text
   C:\BipaAR-Extensao\extensao-edocs
   ```

2. Abra `popup.js` e substitua as ocorrências de `127.0.0.1:5000` ou `localhost:5000` pelo endereço do servidor.
3. Abra `manifest.json` e confira se `host_permissions` contém o endereço do servidor (`http://IP_DO_SERVIDOR:5000/*` ou `https://IP_DO_SERVIDOR:5000/*`).
4. No Microsoft Edge, acesse `edge://extensions`.
5. Ative o **Modo de desenvolvedor**.
6. Clique em **Carregar sem pacote** e selecione a pasta `extensao-edocs`.
7. No mesmo navegador Edge, entre no BipaAR 2.0 e faça login.
8. Abra o ícone da extensão para carregar a fila do usuário autenticado.

---

## 🧪 Testes automatizados

Para executar os testes disponíveis, abra o PowerShell na pasta do projeto e rode:

```powershell
cd "C:\Automação AR\BipaAr-2.0"
python -m unittest discover -s tests
```

---

## ⚠️ Cuidados operacionais

- Mantenha `data/bipaar.db` somente no computador servidor.
- Faça cópias de segurança do banco antes de mudanças ou migrações.
- Não exclua equipamentos reais sem conferir os vínculos com fila e histórico.
- Confira a AR no e-Docs antes de informar sua referência e limpar a fila.
- Ao trocar o IP do servidor, atualize os endereços usados pelos clientes, pelos atalhos nos coletores TC200 e pela extensão.
- A liberação de acesso pela rede e do Firewall deve respeitar as regras da equipe de TI.

---

## 🛠️ Tecnologias e componentes

| Componente | Utilização |
|---|---|
| Python | Aplicação e servidor |
| SQLite | Banco de dados local centralizado |
| `ThreadingHTTPServer` + `ssl` | Servidor HTTP / HTTPS |
| HTML e CSS | Interface web responsiva e PWA |
| JavaScript | Interações da interface, suporte TC200 e extensão |
| `@zxing/browser` | Leitura de código de barras via câmera/foto |
| Microsoft Edge | Navegador utilizado pela extensão |
| `unittest` | Testes automatizados |

---

<div align="center">

**BipaAR 2.0**  
Controle de equipamentos de TIC • Fila de AR • Histórico de saídas

</div>