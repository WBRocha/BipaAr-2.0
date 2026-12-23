# Etapas do BipaAR 2.0

## Etapa 1 — aplicativo, login e telas

O servidor novo fica em `app/` e sobe com `iniciar.ps1`. Ele usa só a biblioteca padrão do Python, porque o computador não conseguiu baixar pacotes externos. Os scripts antigos (`servidor_celular.py`, `conferir_e_salvar.py` e os `.bat`) continuam no repositório como referência e não foram alterados.

O que esta etapa faz:

- abre em `http://localhost:5000` e exige login;
- cria o banco `data/bipaar.db` só com a tabela de usuários;
- cria o usuário `admin` na primeira execução e grava a senha em `data/senha_inicial.txt`;
- mostra as telas Painel, Consulta, Cadastro, Fila, Histórico, e-Docs, Usuários e Senha.

Consulta, cadastro, fila operacional, histórico e o agente do e-Docs ainda não gravam equipamentos. A planilha original não é lida.

## Regra da fila

A fila só é limpa quando a pessoa conferir que a AR deu certo e clicar em **Limpar fila**.

Erro, falha ou interrupção do preenchimento não limpam a fila e não movem equipamento para Saída. Não haverá limpeza automática. O botão da tela Fila permanece inativo até a fila existir.
