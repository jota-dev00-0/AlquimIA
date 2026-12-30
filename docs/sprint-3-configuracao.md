# Sprint 3 — configuração

## Banco e interface

Execute `python -m src.migrate` em `backend` com as variáveis do banco carregadas.
A migração adiciona check-ins, inscrições push e registros de envio.

No PWA, abra Rotina. Salve as notas e solicite uma prévia de ajuste.
O ajuste adia tarefas excedentes de hoje para amanhã, priorizando tarefas de maior prioridade.
A aprovação é necessária para alterar datas no Notion.

## Push

Configure `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` e `VAPID_SUBJECT` no backend.
Use HTTPS e abra a versão de produção do PWA para ativar notificações.
O navegador precisa oferecer suporte a Web Push.

## Discord

Configure `DISCORD_PUBLIC_KEY`, `DISCORD_APPLICATION_ID`, `DISCORD_USER_ID` e
`DISCORD_WEBHOOK_URL` no backend. No portal Discord, configure a URL de interações
como `https://SEU_BACKEND/api/discord/interactions`.
Para registrar comandos, carregue `DISCORD_BOT_TOKEN` e `DISCORD_APPLICATION_ID`
no ambiente e execute `python scripts/register_discord_commands.py` em backend.
O registro substitui os comandos globais dessa aplicação.

## Agendamento

Configure `ROUTINE_CRON_SECRET` no backend e como secret do GitHub Actions.
Configure o secret `ROUTINE_ENDPOINT` com a URL base do backend.
O workflow envia o resumo às 10:17 UTC (7:17 em São Paulo).
O GitHub pode atrasar a execução. A resposta registra o atraso estimado.
O workflow Diagnóstico do agendamento registra o evento e o horário UTC sem chamar o backend.
Confira se há uma execução com evento `schedule` na aba Actions para validar o agendador.
Use workflow_dispatch para testar o envio do dia.

## Limites de validação

O envio real exige credenciais e inscrições válidas. Teste os canais no ambiente publicado.
Interações Discord usam tarefas em segundo plano após a resposta inicial.
Em hospedagens serverless, confirme que a execução continua após a resposta.
