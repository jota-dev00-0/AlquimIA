# Configuração da Sprint 2

Status: implementação parcial em andamento. Fluxo de aprovação, propostas, OAuth Google, criação Calendar e UI implementados. O spike do Notion na Vercel exigido na spec ainda não foi executado; o escritor de planos Notion permanece bloqueado até essa validação.

## Notion

1. Crie o workspace dedicado e uma página pai chamada AlquimIA.
2. Em https://www.notion.so/profile/integrations crie uma integração interna associada a esse workspace. Copie o token para `NOTION_TOKEN` no ambiente do backend.
3. Na página pai, abra o menu de conexões e conceda acesso à integração. Permita leitura para localizar itens idempotentes e inserção para criar bancos e páginas; limite o acesso à página pai.
4. Copie o ID da página da URL (32 caracteres hexadecimais, com ou sem hífens) para `NOTION_PARENT_PAGE_ID`.

Referência: https://www.notion.com/help/create-integrations-with-the-notion-api

## Google

1. Abra https://console.cloud.google.com/ e crie ou selecione um projeto.
2. Habilite Google Calendar API na biblioteca de APIs.
3. Configure Google Auth Platform: Branding, Audience e Data Access. Em modo de teste, adicione seu e-mail como usuário de teste.
4. Cadastre os escopos `openid`, `email` e `https://www.googleapis.com/auth/calendar.events`.
5. Crie um cliente OAuth do tipo aplicação Web. Copie Client ID e Client secret para `GOOGLE_CLIENT_ID` e `GOOGLE_CLIENT_SECRET` no backend.
6. Cadastre exatamente `https://SEU-BACKEND.vercel.app/api/oauth/google/callback` como URI de redirecionamento autorizado e use o mesmo valor em `GOOGLE_REDIRECT_URI`.

Não é necessário obter access token ou refresh token manualmente: o fluxo Conectar Google deverá obtê-los após a implementação. Não use uma API key como substituto das credenciais OAuth.

Referências: https://developers.google.com/workspace/calendar/api/quickstart/python e https://developers.google.com/identity/protocols/oauth2/web-server

## Chave local e ambientes

`TOKEN_ENCRYPTION_KEY` deve ser uma chave Fernet aleatória, gerada localmente. Com o pacote cryptography instalado, execute:

```sh
python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
```

Guarde a chave no ambiente do backend e em seu gerenciador de segredos. Não publique o resultado. A perda da chave exigirá reconectar a conta Google.

Na Vercel, configure as variáveis em Settings → Environment Variables do projeto do backend. Preserve as variáveis da Sprint 1. Nenhum segredo deve receber prefixo `VITE_` ou ir para o Git/chat.

Para habilitar futuramente a ação de teste, use `ENABLE_TEST_ACTION=true` no backend e `VITE_ENABLE_TEST_ACTION=true` no frontend. São flags, não tokens. No frontend, mantenha `VITE_API_URL` apontando para o backend.

## Pendências de execução

- Validar na Vercel uma criação de página com relação no Notion antes de implementar o nó de escrita, conforme a spec.
- Implementar o escritor de planos Notion após o spike; validar integrações reais e retomada após cold start.
- Medir a duração real do refresh token; nenhuma duração foi medida ainda.
- Executar os testes e o roteiro de aceite da sprint com as integrações configuradas.

## Execução local e publicação

Os comandos Python leem variáveis do processo. Carregue o `.env` local antes de executá-los (não use `set -x`, que imprime segredos):

```sh
cd backend
set -a
source .env
set +a
.venv/bin/python -m src.migrate
.venv/bin/python -m src.notion_setup
```

A migração cria tabelas de ações e OAuth e habilita RLS sem políticas públicas. O backend deve usar a conexão Postgres administrativa existente; o frontend nunca acessa essas tabelas pelo cliente Supabase.

O setup é uma operação administrativa explícita: cria Objetivos, Metas e Tarefas sob a página pai e reutiliza bancos encontrados pelo nome. Se um banco existente tiver schema incompatível, o setup falha sem alterá-lo. A API é fixada em `2025-09-03`, usando data sources.

Para o spike exigido na Vercel:

1. Publique o backend e configure as variáveis locais no ambiente correspondente da Vercel. O `.env` ignorado pelo Git não é enviado por um push.
2. A rota administrativa exige o `APP_TOKEN`, não é oferecida ao modelo e usa somente os nomes fixos de validação. Não exige uma flag adicional.
3. Envie um POST autenticado com o `APP_TOKEN` para `/api/integrations/notion/spike`. Essa operação administrativa cria/reutiliza os três bancos e duas páginas de teste: “Validação Sprint 2 — Objetivo” e “Validação Sprint 2 — Meta”. A segunda terá relação com a primeira. Não cria eventos.
4. Confirme que a resposta informa `environment=vercel` e que a relação foi validada. O resultado também fica em `app_settings`, chave `notion_spike`.
5. Repetições reutilizam os bancos e as páginas fixas; a operação não recebe conteúdo arbitrário do cliente.

Domínio informado: https://alquimia-backend.vercel.app/ . Nesta sessão o health retornou 200; o código local ainda não foi publicado por este agente.

A tela Conexões está no botão do cabeçalho. Para testar sem integrações, habilite ambas as flags de teste e reconstrua o frontend. A flag foi habilitada somente no processo de verificação; seu `.env` não foi alterado para ligá-la.
