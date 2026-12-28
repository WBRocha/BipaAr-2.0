<div align="center">

# BipaAR 2.0

### Gestão de equipamentos de TIC e apoio à emissão de Autorizações de Remessa

Sistema web local para controle de estoque, consulta e cadastro de equipamentos, organização da fila de ARs, histórico de saídas e integração com o e-Docs por meio de extensão para Microsoft Edge.

</div>

---

## 📌 Sobre o projeto

O **BipaAR 2.0** centraliza as principais rotinas de controle patrimonial e auxilia os usuários na preparação das Autorizações de Remessa (AR) no e-Docs.

A aplicação possui interface web responsiva, autenticação por usuário, controle de acesso por perfil e banco de dados SQLite mantido no computador servidor.

> **Atenção:** o banco de dados `data/bipaar.db` deve permanecer somente no computador servidor. Os demais computadores acessam o sistema pela rede e não devem manter cópias independentes do banco.

## ✨ Funcionalidades

### 🔐 Autenticação e usuários

- Login e alteração de senha.
- Perfis de acesso **admin** e **operador**.
- Senhas armazenadas com hash.
- Proteção CSRF nos formulários.
- Criação, ativação, desativação, redefinição de senha e exclusão de usuários.
- Proteção contra a exclusão ou desativação da própria conta.
- Geração do arquivo `data/senha_inicial.txt` com a senha inicial do administrador na primeira execução.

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

### 📱 Interface responsiva

A interface adapta-se a:

- Computadores.
- Celulares.
- Coletores de dados Zebra, como o TC200.

As tabelas possuem rolagem horizontal em telas estreitas.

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
│   ├── paginas.py         # Estrutura HTML e layout base
│   ├── regras.py          # Textos e regras da fila
│   ├── servicos.py        # Regras de negócio e operações do sistema
│   ├── servidor.py        # Servidor HTTP e rotas
│   └── static/
│       └── estilo.css     # Estilos responsivos
├── data/
│   ├── bipaar.db          # Banco de dados central (somente no servidor)
│   └── senha_inicial.txt  # Senha inicial do administrador, quando gerada
├── extensao-edocs/
│   ├── manifest.json      # Configuração da extensão
│   ├── popup.html
│   └── popup.js           # Consulta a fila no servidor
├── tests/                 # Testes automatizados
├── iniciar_bipaar.bat     # Inicia o servidor
└── parar_bipaar.bat       # Encerra o servidor
```

## 🚀 Uso diário

### 1. Iniciar o servidor

No computador que hospeda o sistema, execute:

```text
iniciar_bipaar.bat
```

Para encerrar ou reiniciar o servidor, utilize:

```text
parar_bipaar.bat
```

O servidor é iniciado na porta `5000`, escutando em `0.0.0.0`.

### 2. Acessar o sistema

Abra o navegador no computador servidor ou em outro dispositivo conectado à rede.

| Onde acessar | Endereço |
|---|---|
| No próprio servidor | `http://127.0.0.1:5000` |
| Em outro computador da rede | `http://IP_DO_SERVIDOR:5000` |

O endereço de servidor utilizado atualmente na documentação é:

```text
http://10.128.3.130:5000
```

Se o IP do servidor mudar, utilize o novo endereço nos acessos dos clientes e na configuração da extensão.

### 3. Fluxo básico de trabalho

1. Acesse **Cadastro** para registrar um equipamento.
2. Entre em **Consulta** e localize o equipamento.
3. Confira possíveis duplicidades e, se necessário, edite os dados.
4. Clique em **Adicionar à fila**.
5. Acesse **Fila** e revise os equipamentos.
6. Utilize a extensão do e-Docs no Microsoft Edge para auxiliar no preenchimento da AR.
7. Depois de conferir a AR no e-Docs, informe sua **Referência da AR** no sistema.
8. Clique em **Limpar fila** para registrar a saída.
9. Consulte ou exporte os registros em **Histórico**.

---

## 💻 Configurar outro computador como cliente

> **Importante:** não copie a pasta inteira `BipaAr-2.0` para os computadores clientes. O arquivo `data/bipaar.db` deve permanecer exclusivamente no servidor central.

### 1. Acessar o sistema

No computador cliente, abra o navegador e acesse:

```text
http://IP_DO_SERVIDOR:5000
```

Exemplo do endereço atualmente utilizado:

```text
http://10.128.3.130:5000
```

### 2. Instalar a extensão no Microsoft Edge

1. Copie somente a pasta `extensao-edocs` para um local fixo no computador do usuario 2. Exemplo:

   ```text
   C:\BipaAR-Extensao\extensao-edocs
   ```

2. Abra `popup.js` e substitua as ocorrências de `127.0.0.1:5000` ou `localhost:5000` pelo endereço do servidor. Exemplo:

   ```text
   10.128.3.130:5000
   ```

3. Abra `manifest.json` e confira se `host_permissions` contém o endereço do servidor:

   ```json
   "host_permissions": [
     "http://10.128.3.130:5000/*"
   ]
   ```

4. No Microsoft Edge, acesse:

   ```text
   edge://extensions
   ```

5. Ative o **Modo de desenvolvedor**.
6. Clique em **Carregar sem pacote**.
7. Selecione a pasta `extensao-edocs`.
8. No mesmo navegador Edge, entre no BipaAR 2.0 e faça login.
9. Abra o ícone da extensão para carregar a fila do usuário autenticado.

### 3. Testar a comunicação da extensão

Se a extensão apresentar erro de conexão, abra no mesmo Edge:

```text
http://10.128.3.130:5000/api/fila
```

A rota deverá retornar um JSON com as propriedades `usuario` e `itens`.

---

## 🔄 Transferir o servidor para outro computador

Se for necessário trocar o computador responsável por hospedar o BipaAR 2.0, siga os passos abaixo para preservar o banco de dados e o histórico.

### 1. Parar o servidor antigo

No computador atual, execute:

```text
parar_bipaar.bat
```

Isso evita que o banco esteja em uso durante a cópia.

### 2. Copiar o projeto e os dados

Na nova máquina:

- Clone o repositório ou copie a pasta do projeto.
- Copie obrigatoriamente o arquivo `data/bipaar.db` da máquina antiga para a pasta `data` da nova máquina.
- Copie também `data/senha_inicial.txt`, se ainda for necessário.

**Não inicie o novo servidor antes de colocar o banco de dados correto na pasta `data`.**

### 3. Preparar o ambiente Python

Caso o ambiente virtual não tenha sido copiado, abra o PowerShell na pasta do projeto e execute:

```powershell
cd "C:\Automação AR\BipaAr-2.0"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install openpyxl
```

### 4. Descobrir o IP da nova máquina

Execute:

```powershell
ipconfig
```

Anote o **Endereço IPv4** do adaptador de rede ativo (Ethernet ou Wi-Fi) que tenha **Gateway Padrão** preenchido. Ignore adaptadores virtuais e de loopback.

### 5. Liberar a porta 5000 no Firewall do Windows

No PowerShell executado como administrador:

```powershell
New-NetFirewallRule -DisplayName "BipaAR 2.0 (Porta 5000)" -Direction Inbound -Protocol TCP -LocalPort 5000 -Action Allow -Profile Any
```

Se não tiver permissão de administrador, solicite à equipe de TI a liberação de entrada na porta TCP `5000`.

### 6. Iniciar e validar o servidor

Execute:

```text
iniciar_bipaar.bat
```

Confirme que o servidor está escutando na rede:

```powershell
Get-NetTCPConnection -LocalPort 5000 -State Listen
```

O resultado esperado deve apresentar:

```text
LocalAddress : 0.0.0.0
```

Em outro computador da rede, teste a comunicação:

```powershell
Test-NetConnection -ComputerName NOVO_IP -Port 5000
```

O resultado esperado é:

```text
TcpTestSucceeded : True
```

### 7. Atualizar os computadores clientes

- Informe o novo endereço `http://NOVO_IP:5000` aos usuários.
- Nas máquinas que utilizam a extensão, atualize o IP em `popup.js` e `manifest.json`.
- Acesse `edge://extensions` no Edge e clique em **Recarregar** na extensão.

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
- Ao trocar o IP do servidor, atualize os endereços usados pelos clientes e pela extensão.
- A liberação de acesso pela rede e do Firewall deve respeitar as regras da equipe de TI.

---

## 🛠️ Tecnologias e componentes

| Componente | Utilização |
|---|---|
| Python | Aplicação e servidor |
| SQLite | Banco de dados local centralizado |
| `ThreadingHTTPServer` | Servidor HTTP |
| HTML e CSS | Interface web |
| JavaScript | Interações da interface e extensão |
| Microsoft Edge | Navegador utilizado pela extensão |
| Extensão Edge | Consulta da fila para auxiliar no fluxo do e-Docs |
| `unittest` | Testes automatizados |

---

<div align="center">

**BipaAR 2.0**  
Controle de equipamentos de TIC • Fila de AR • Histórico de saídas

</div>
