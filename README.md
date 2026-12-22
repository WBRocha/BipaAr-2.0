# BipaAR — Controle de Ativos TIC e integração com e-Docs

> Documentação do **projeto base** apresentado antes do desenvolvimento da nova arquitetura BipaAR 2.0.
>
> Este README descreve o funcionamento dos arquivos existentes. Ele não significa que o projeto já tenha autenticação, suporte multiusuário ou confirmação automática segura do envio da AR.

## 1. Visão geral

O BipaAR é uma aplicação local em Python para consultar e registrar equipamentos em uma planilha Excel e auxiliar no preenchimento de uma AR no sistema e-Docs.

O projeto base é composto por:

- **`servidor_celular.py`** — servidor HTTP local, interface web e operações na planilha.
- **`conferir_e_salvar.py`** — automação do navegador com Playwright para preencher a tabela da AR no e-Docs.
- **`abrir_edocs_ar.bat`** — abre o Microsoft Edge com a porta de depuração remota habilitada.
- **`iniciar_servidor.bat`** — inicia o servidor Python em segundo plano.
- **`Controle de Ativos TIC - APP (11).xlsx`** — planilha de dados utilizada pelo sistema.
- **`fila_ar_temp.json`** — arquivo criado durante a utilização para manter os equipamentos separados para uma AR.

A interface web pode ser aberta no próprio computador ou em outro dispositivo da mesma rede local, desde que o firewall e a rede permitam a conexão.

## 2. Como o sistema funciona

### 2.1 Consulta de equipamentos

1. O usuário informa ou lê o número de patrimônio ou o número de série.
2. O servidor consulta a aba `Cadastro` da planilha.
3. Se encontrar o equipamento, mostra os dados para conferência.
4. O usuário pode adicionar o equipamento à fila da AR.

A consulta considera os campos `Nº DE PATRIMÔNIO` e `Nº DE SÉRIE`.

### 2.2 Fila de equipamentos

Os equipamentos adicionados ficam registrados em `fila_ar_temp.json`.

A fila permite:
- manter os itens selecionados durante a sessão;
- recuperar os itens após reiniciar o script, se o arquivo JSON continuar disponível;
- impedir que o mesmo patrimônio ou número de série não vazio seja adicionado novamente à fila;
- consultar os itens que estão aguardando o preenchimento da AR.

O arquivo JSON é operacional e não deve ser versionado no Git.

### 2.3 Cadastro de equipamento

Quando um código não é encontrado, a interface oferece a opção de cadastrar um equipamento.

O cadastro utiliza os campos:
- `EQUIPAMENTO`;
- `Nº DE PATRIMÔNIO`;
- `Nº DE SÉRIE`;
- `SITUAÇÃO`;
- `LOCALIZAÇÃO ATUAL`;
- `ORIGEM`;
- `DATA` (preenchida pelo sistema).

O servidor grava o novo registro na aba `Cadastro`. Os campos de patrimônio e série são formatados como texto na nova linha para ajudar a preservar zeros à esquerda.

### 2.4 Preenchimento da AR no e-Docs

O fluxo de automação é dividido entre o servidor e `conferir_e_salvar.py`:

1. O Edge é iniciado com depuração remota na porta `9222`.
2. O usuário acessa o e-Docs e autentica-se manualmente.
3. O script Playwright conecta-se à instância do Edge por CDP.
4. O script procura uma página cuja URL contenha `e-docs` e procura o editor TinyMCE em um iframe.
5. A tabela da AR é localizada pelo cabeçalho que contém `ITEM` e `PATRIM` ou `SÉRIE`.
6. Os equipamentos da fila são inseridos nas linhas disponíveis.
7. O usuário deve conferir a tela do navegador e concluir manualmente o salvamento/envio no e-Docs.

**Atenção:** no código base, o endpoint `/enviar_ar` do servidor inicia o script com entradas automáticas e, depois, chama a rotina que move os itens para a aba `Saída`. Essa rotina não valida de forma confiável se o e-Docs realmente concluiu o envio. Portanto, não considere a movimentação automática como prova de que a AR foi enviada com sucesso. Esse fluxo precisa ser corrigido antes de uso operacional crítico ou multiusuário.

### 2.5 Relatório

A interface disponibiliza um relatório Excel com filtros opcionais de data inicial e final. O arquivo gerado reúne os dados consultados nas abas de cadastro e saída em duas planilhas do relatório.

### 2.6 Abas utilizadas

No fluxo principal do projeto base:
- `Cadastro` — consulta, inclusão e origem dos equipamentos selecionados.
- `Saída` — destino dos equipamentos processados na rotina de AR.

A planilha também pode conter outras abas, mas elas não devem ser alteradas apenas por instalar ou executar o projeto. A aba `Saida` (sem acento) é diferente de `Saída` (com acento).

## 3. Requisitos para instalação

Para executar o projeto base em um computador Windows, são necessários:

- Windows 10 ou Windows 11;
- Python 3 instalado;
- Microsoft Edge instalado;
- conexão à rede e acesso ao e-Docs;
- planilha Excel utilizada pelo sistema;
- terminal PowerShell ou Prompt de Comando;
- permissões para executar Python e gravar na pasta do projeto.

O projeto utiliza as bibliotecas Python:
- `pandas` — leitura e manipulação dos dados da planilha;
- `openpyxl` — leitura e gravação de arquivos Excel;
- `playwright` — automação e conexão ao navegador.

O script conecta-se ao Edge já aberto por CDP; não utiliza o navegador Playwright independente para esse fluxo.

## 4. Instalação passo a passo

### 4.1 Obter os arquivos

Clone o repositório ou copie os arquivos do projeto para uma pasta local. Exemplo:

```powershell
cd "C:\Automação AR"
git clone https://github.com/WBRocha/BipaAR.git
cd .\BipaAR
```

Se o projeto já estiver em uma pasta, entre nela:

```powershell
cd "C:\Automação AR\BipaAR"
```

Confirme que os arquivos principais estão presentes:

```powershell
Get-ChildItem
```

Você deverá localizar, no mínimo, `servidor_celular.py`, `conferir_e_salvar.py`, `abrir_edocs_ar.bat` e `iniciar_servidor.bat`.

### 4.2 Instalar o Python

Instale uma versão compatível do Python 3 para Windows, caso ainda não esteja instalada.

Durante a instalação, habilite a opção **Add Python to PATH**.

Feche e abra novamente o PowerShell e confira:

```powershell
python --version
python -m pip --version
```

Se o comando `python` não for reconhecido, verifique a instalação e o PATH do Windows antes de continuar.

### 4.3 Criar um ambiente virtual

Dentro da pasta do projeto, execute:

```powershell
python -m venv .venv
```

Ative o ambiente:

```powershell
.\.venv\Scripts\Activate.ps1
```

Se o PowerShell bloquear a ativação por política de execução, uma alternativa temporária para a janela atual é:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Quando ativado, o terminal normalmente mostra `(.venv)` no início da linha.

### 4.4 Instalar as dependências

Com o ambiente virtual ativado:

```powershell
python -m pip install --upgrade pip
python -m pip install pandas openpyxl playwright
```

Confira a instalação:

```powershell
python -c "import pandas, openpyxl, playwright; print('Dependências instaladas')"
```

O script utiliza o Microsoft Edge instalado no Windows e se conecta a ele pela porta CDP. Por isso, o passo de instalação de navegadores do Playwright não é necessário para o fluxo atual, desde que o Edge esteja instalado e possa ser iniciado pelo arquivo `.bat`.

### 4.5 Disponibilizar a planilha

O nome esperado pelo código é:

```text
Controle de Ativos TIC - APP (11).xlsx
```

**Importante sobre o caminho:** os scripts usam esse nome como caminho relativo. O arquivo precisa estar no diretório de trabalho em que os scripts são executados. Como `iniciar_servidor.bat` muda para a pasta onde ele próprio está, a configuração mais simples para o projeto base é deixar uma cópia da planilha na mesma pasta dos scripts.

Não coloque a planilha real no Git. O `.gitignore` do projeto deve ignorar arquivos `.xlsx`. Faça cópia de segurança antes de qualquer teste que possa gravar na planilha.

Confirme que o arquivo está no local esperado:

```powershell
Test-Path ".\Controle de Ativos TIC - APP (11).xlsx"
```

O resultado deve ser `True`.

Se a planilha estiver em outro local, não basta apenas mantê-la na pasta pai: será necessário ajustar a configuração `PLANILHA` nos scripts para apontar ao caminho correto. Faça esse ajuste conscientemente e de forma consistente nos dois arquivos.

### 4.6 Conferir o caminho do Microsoft Edge

O arquivo `abrir_edocs_ar.bat` fornecido utiliza este caminho:

```text
C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe
```

Confira se ele existe:

```powershell
Test-Path "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
```

Se o resultado for `False`, localize o `msedge.exe` instalado no computador e atualize o caminho no arquivo `abrir_edocs_ar.bat`.

## 5. Como iniciar o sistema

### 5.1 Abrir o e-Docs

Na pasta do projeto, execute:

```powershell
.\abrir_edocs_ar.bat
```

O arquivo inicia o Edge com:
- depuração remota na porta `9222`;
- perfil de navegador separado em `%TEMP%\edge_ar`;
- endereço inicial `https://e-docs.es.gov.br`.

No navegador aberto, faça login no e-Docs manualmente e navegue até a AR que será preenchida.

**Não feche essa janela do Edge enquanto estiver utilizando a automação.** O script Playwright precisa se conectar à instância que foi iniciada com a porta de depuração.

### 5.2 Iniciar o servidor

Abra outro terminal na pasta do projeto e ative o ambiente virtual, se ainda não estiver ativo:

```powershell
.\.venv\Scripts\Activate.ps1
```

Inicie o servidor:

```powershell
python .\servidor_celular.py
```

A mensagem esperada é semelhante a:

```text
Servidor BipaAR rodando na porta 5000...
```

Também é possível usar:

```powershell
.\iniciar_servidor.bat
```

O arquivo `.bat` inicia `pythonw servidor_celular.py` em segundo plano. **Observação:** o `.bat` base executa comandos `taskkill` que encerram todos os processos `python.exe` e `pythonw.exe` do computador. Isso pode fechar outros programas Python. Prefira iniciar pelo comando `python .\servidor_celular.py` até que o `.bat` seja ajustado para encerrar somente o processo do BipaAR.

### 5.3 Abrir a interface

No computador que está executando o servidor, abra:

```text
http://localhost:5000
```

Para acessar de outro dispositivo da mesma rede local:

1. Descubra o IPv4 do computador servidor:

   ```powershell
   ipconfig
   ```

2. Identifique o endereço IPv4 da placa conectada à rede.
3. No outro dispositivo, abra `http://IP-DO-SERVIDOR:5000`, substituindo pelo IPv4 real.
4. Se não conectar, verifique se os dispositivos estão na mesma rede e se o Firewall do Windows permite a conexão na porta TCP `5000`.

Não exponha essa porta diretamente à internet.

## 6. Utilização da interface

### Consultar um equipamento

1. Digite ou leia o patrimônio ou número de série no campo de busca.
2. Clique em **Buscar**.
3. Confira equipamento, patrimônio, série, situação e localização.
4. Se estiver correto, clique em **Adicionar à fila**.

### Cadastrar um equipamento

1. Faça uma busca pelo código.
2. Se não houver resultado, clique em **Cadastrar este equipamento**.
3. Preencha os campos solicitados.
4. Clique em **Salvar na Planilha**.
5. Confira a mensagem de retorno.

O cadastro grava diretamente na planilha. Evite manter o arquivo aberto no Excel durante gravações; se estiver bloqueado, feche-o e tente novamente.

### Enviar a fila para a AR

1. Confira se o Edge aberto pelo `abrir_edocs_ar.bat` está autenticado no e-Docs e na tela correta da AR.
2. Confira os itens que estão na fila.
3. Use **Enviar fila para AR (e-Docs)**.
4. Confira visualmente a tabela preenchida no navegador.
5. Salve/envie a AR manualmente no e-Docs.
6. Antes de considerar o processo concluído, confira a AR no próprio e-Docs e a situação dos registros na planilha.

Devido à limitação do fluxo automático descrita anteriormente, não confie exclusivamente na mensagem do servidor ou na movimentação para a aba `Saída` como confirmação do envio.

### Gerar relatório

1. Informe a data inicial, a data final ou ambas.
2. Clique em **Baixar Relatório (.xlsx)**.
3. Salve o arquivo gerado no computador.

## 7. Arquivos e dados gerados

| Arquivo | Finalidade | Deve entrar no Git? |
|---|---|---|
| `servidor_celular.py` | Servidor e interface web | Sim |
| `conferir_e_salvar.py` | Automação Playwright/e-Docs | Sim |
| `abrir_edocs_ar.bat` | Inicialização do Edge | Sim |
| `iniciar_servidor.bat` | Inicialização do servidor | Sim, após revisar o comportamento |
| `Controle de Ativos TIC - APP (11).xlsx` | Dados patrimoniais | **Não** |
| `fila_ar_temp.json` | Fila operacional temporária | **Não** |
| `.venv/` | Ambiente Python local | **Não** |
| `__pycache__/` | Arquivos temporários do Python | **Não** |
| Logs e arquivos de sessão | Dados operacionais | **Não** |

## 8. Portas e comunicação

| Porta | Uso |
|---|---|
| TCP `5000` | Interface web e API HTTP do servidor BipaAR |
| TCP `9222` | Depuração remota do Edge usada pelo Playwright/CDP |

A porta `5000` é vinculada a `0.0.0.0` no servidor base, permitindo conexões pela rede. A porta `9222` deve ser usada apenas localmente pelo script de automação no computador em que o Edge foi iniciado.

## 9. Solução de problemas

### `python` não é reconhecido

- Confira se o Python está instalado.
- Habilite o Python no PATH.
- Feche e abra novamente o PowerShell.
- Teste `py --version` se o inicializador Python estiver disponível.

### `No module named pandas`, `openpyxl` ou `playwright`

Ative o ambiente virtual e instale novamente:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install pandas openpyxl playwright
```

### Erro informando que a planilha não foi encontrada

Confira o diretório atual e o nome do arquivo:

```powershell
Get-Location
Get-ChildItem ".\Controle de Ativos TIC - APP (11).xlsx"
```

O nome precisa coincidir exatamente com o configurado nos scripts. O caminho relativo é resolvido a partir do diretório de trabalho do processo.

### Erro de permissão ou planilha aberta no Excel

- Feche a planilha no Excel em todos os computadores que possam estar com o arquivo aberto.
- Confira se o usuário possui permissão de gravação na pasta.
- Tente novamente e verifique se o arquivo não está marcado como somente leitura.

### Playwright não conecta ao Edge

- Feche a instância de Edge usada para o e-Docs.
- Execute novamente `abrir_edocs_ar.bat`.
- Confirme que o navegador abriu com a porta `9222`.
- Não utilize uma janela comum do Edge sem a opção `--remote-debugging-port=9222`.
- Confirme que o endereço `http://localhost:9222` responde no próprio computador.
- Deixe o Edge aberto e tente novamente.

### TinyMCE ou tabela da AR não encontrados

- Confirme que o navegador está na página correta do e-Docs.
- Abra a AR e aguarde o editor carregar.
- Confirme se a tabela possui um cabeçalho com `ITEM` e `PATRIM` ou `SÉRIE`.
- Não tente enviar enquanto a página estiver carregando ou se a sessão tiver expirado.

### Outro dispositivo não acessa `http://IP:5000`

- Confirme que ambos estão na mesma rede local.
- Confira o IPv4 do computador servidor com `ipconfig`.
- Verifique o Firewall do Windows para a porta TCP `5000`.
- Confirme que o servidor continua em execução.

## 10. Limitações e cuidados do projeto base

O projeto base foi desenvolvido para um cenário simples e local. Antes de ampliar seu uso, é necessário tratar os seguintes pontos:

- **Sem autenticação e perfis de usuário:** qualquer pessoa que alcance o servidor pode acessar as rotas disponíveis.
- **Sem autorização por operação:** não há controle de permissões administrativas.
- **Fila compartilhada em JSON:** não foi projetada para vários usuários e computadores trabalhando simultaneamente.
- **Concorrência limitada:** há proteção para algumas operações na planilha, mas não há gerenciamento completo de concorrência da fila.
- **Confirmação de envio insuficiente:** o fluxo `/enviar_ar` pode mover registros para `Saída` sem comprovar que a AR foi efetivamente salva/enviada.
- **Automação dependente da tela:** mudanças no e-Docs, no TinyMCE ou na estrutura da tabela podem exigir ajustes no Playwright.
- **Segurança da interface:** o código base utiliza conteúdo dinâmico na interface e precisa de tratamento mais seguro para evitar injeção de HTML.
- **Inicialização do servidor:** o `.bat` original encerra processos Python de forma ampla e deve ser corrigido.
- **Planilha como arquivo compartilhado:** não é apropriado permitir gravações simultâneas de vários computadores diretamente no mesmo arquivo Excel.

Por esses motivos, o projeto base não deve ser exposto à internet nem considerado pronto para operação multiusuário sem as correções e a arquitetura apropriadas.

## 11. Direção do BipaAR 2.0

A evolução planejada é manter o projeto base preservado e desenvolver a nova versão em repositório independente.

A arquitetura planejada considera:

- um computador central executando a API e os dados compartilhados;
- banco SQLite local no computador central, acessado por meio da API;
- um agente local em cada computador que precisar executar a automação do e-Docs;
- sessão e autenticação do e-Docs mantidas no navegador de cada usuário;
- autenticação e permissões próprias do BipaAR;
- fila central de tarefas, histórico e identificação de usuário/computador;
- confirmação confiável do resultado no e-Docs antes de atualizar a situação do equipamento.

No início, o escopo de dados continuará restrito às abas `Cadastro` e `Saída`. As demais abas da planilha serão preservadas e só serão consideradas quando uma funcionalidade exigir seu uso.

A planilha original deve permanecer preservada durante o desenvolvimento. Testes de gravação devem ser realizados em cópias.

## 12. Repositórios

- Projeto base: https://github.com/WBRocha/BipaAR
- Novo projeto: https://github.com/WBRocha/BipaAr-2.0

Este documento descreve o funcionamento do projeto base e registra a direção de evolução. Sempre confira o código efetivamente presente na versão instalada antes de executar procedimentos de manutenção.
