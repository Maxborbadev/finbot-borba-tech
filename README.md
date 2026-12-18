# FinBot · Borba Tech

Assistente financeiro com bot de WhatsApp, API Flask e painel web responsivo. O banco de dados é SQLite. O projeto também inclui integração PIX com Mercado Pago e tarefas agendadas.

## Testar o painel no Windows

O modo de demonstração cria um banco separado com dados fictícios. Não exige WhatsApp, Mercado Pago ou configuração de e-mail.

Instale Python 3.11 ou superior e abra o PowerShell na pasta do projeto. Na primeira vez, execute

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Para abrir o painel, execute

```powershell
.\.venv\Scripts\python.exe scripts\dev_painel.py
```

Acesse [http://127.0.0.1:5001](http://127.0.0.1:5001) e entre com uma das contas iniciais

| Área | Email | Senha |
| --- | --- | --- |
| Administração | `admin@finbot.com` | `FinBotLocal2026!` |
| Usuário | `demo@finbot.local` | `FinBotDemo2026!` |

Use `Ctrl+C` para encerrar. Os dados da demonstração ficam em `.local/finbot-demo.db` e persistem entre execuções. Para recomeçar, encerre o servidor e remova esse banco local. As senhas acima são apenas para demonstração local.

## Executar a integração completa

Para usar a API, o agendador e o WhatsApp, instale também Node.js e npm. Na raiz do projeto

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
npm ci --prefix whatsapp_bot
```

Edite `.env` e substitua os valores de `SECRET_KEY`, `ADMIN_PASSWORD` e `FINBOT_BOT_TOKEN` por valores fortes. Configure as demais integrações conforme necessário. Se `.env` já existir, preserve-o e revise suas configurações.

```powershell
.\start_finbot.ps1
```

O painel usa a porta 5001 e a API Python usa a porta 5000. Na primeira conexão, escaneie o QR Code do WhatsApp. `Ctrl+C` encerra os processos iniciados pelo script.

Para iniciar a API e o agendador sem conectar o WhatsApp, use `.\run_backend.ps1`. O agendador pode executar avisos ao iniciar. Esses scripts usam a configuração de `.env` e o banco padrão do backend, salvo quando `FINBOT_DB_PATH` está definido. Para testar somente a interface com dados isolados, use `scripts\dev_painel.py`.

## Configuração

| Variável | Uso |
| --- | --- |
| `ENV` | Ambiente, como `development` ou `production` |
| `SECRET_KEY` | Assinatura das sessões do painel |
| `ADMIN_PASSWORD` | Senha do administrador inicial, criada apenas se ainda não existir administrador |
| `BASE_URL` | URL do painel para links de recuperação |
| `FINBOT_DB_PATH` | Caminho opcional do arquivo SQLite |
| `FINBOT_BACKEND_URL` | URL da API Python usada pelo bot |
| `BOT_URL` | URL da API interna do bot |
| `FINBOT_BOT_TOKEN` | Token compartilhado pelas APIs internas |
| `EMAIL_USER`, `EMAIL_PASSWORD` | Credenciais para recuperação de senha por e-mail |
| `MP_ACCESS_TOKEN`, `MP_WEBHOOK_URL` | Configuração do Mercado Pago e do webhook |

Em produção, configure HTTPS, credenciais próprias e backups do SQLite. Restrinja as APIs internas à rede local. A integração com WhatsApp usa Baileys e pode sofrer interrupções.

## Testes automatizados

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --check backend/admin_painel/static/app.js
node --check whatsapp_bot/baileys_bot.js
```

Os testes de regressão usam um SQLite temporário e simulam a consulta de pagamentos. Os comandos `node --check` requerem Node.js.

## Estrutura

- `backend/app.py` recebe mensagens do bot pela API.
- `backend/admin_painel/` contém o painel Flask, templates e arquivos CSS e JavaScript compartilhados.
- `backend/services/` reúne regras financeiras e integrações.
- `backend/models/` e `backend/db/` acessam e inicializam o SQLite.
- `backend/scheduler.py` executa tarefas agendadas.
- `whatsapp_bot/` contém o bot via Baileys.
- `scripts/dev_painel.py` inicia a demonstração local isolada.
- `tests/` contém os testes.

## Comandos do bot

`/menu`, `/saldo`, `/plano`, `/upgrade`, `/novocartao`, `/cartoes`, `/fatura`, `/contafixa`, `/fixas`, `/cofrinho VALOR`, `/dia`, `/semanal` e `/mensal`.

Exemplos de lançamentos

- `gastei 35 mercado`
- `recebi 500 freelance`
- `cartao 120 mercado`
