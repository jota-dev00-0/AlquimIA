# Verificação manual — Sprint 1

Este documento registra os passos de verificação manual (A1-A8) do fluxo ponta a
ponta. Nenhum deploy de produção foi executado dentro do repositório: as etapas
que dependem de credenciais reais de Vercel/Supabase ficam marcadas como
"pendente" até serem rodadas no ambiente publicado.

## Smoke local — frontend (T11 / S1-10, S1-11)

Pré-requisitos: backend rodando com `APP_TOKEN` e `VITE_API_URL` apontando para
ele (ou same-origin via proxy). Rodar `cd frontend && npm run dev`.

1. Abrir o app sem token: deve aparecer o `TokenGate` com "Token de acesso" e
   botão "Entrar".
2. Informar um token inválido e entrar: a API responde 401 e a UI volta ao
   `TokenGate` com "Token inválido. Informe o token de novo.".
3. Informar o token correto: o app chama `GET /api/health` (aquecimento, sem
   bloquear) e carrega `GET /api/conversations` em paralelo.
4. Enviar uma mensagem: a mensagem do usuário aparece imediatamente e o status
   "Pensando…" é exibido; se nenhum byte chegar em 3 s, vira "Acordando o
   servidor…".
5. Confirmar o texto chegando em streaming (não em bloco único) e as fontes
   aparecendo como links quando houver busca web.
6. Recarregar a página: a última conversa (`agent.lastConversation`) é reaberta
   com o histórico; a lista mostra a conversa no topo.
7. Clicar em "Nova conversa": mensagens limpas e `conversation_id` nulo; a
   conversa só é criada no primeiro envio.
8. Simular falha de rede/erro do modelo: aparece a mensagem em pt-BR e o botão
   "Tentar de novo"; clicar reenvia o último texto do usuário na mesma conversa.
9. Redimensionar para <768px: lista de conversas vira gaveta acionada pelo
   botão; >=768px: sidebar fixa. Verificar `100dvh`, safe-area, input >=16px,
   alvos de toque >=44px e `aria-live="polite"` na lista de mensagens.

Status: passos prontos para execução manual; dependem de backend em execução.

## A1-A8 (ponta a ponta no deploy)

Ver a seção "Deploy e verificação E2E" abaixo (preenchida em T13). Status atual:
pendente de credenciais reais de Vercel/Supabase.

## Sprint 2 — roteiro de aceite ainda pendente no deploy

1. Configurar variáveis no backend, migrar e executar o spike Notion autenticado; desabilitar o spike após a validação.
2. Abrir Conexões e conectar Google. Conferir e-mail, recarregar e verificar renovação após expiração do access token.
3. Habilitar as duas flags de teste, aprovar uma ação falsa duas vezes e rejeitar outra. Recarregar e conferir persistência. Sem flag no backend, POST `/api/actions/test` deve retornar 404.
4. Pedir um evento com horário e duração, conferir prévia, aprovar e abrir o link. Aprovação repetida não deve duplicar. Rejeitar outro e conferir ausência no calendário.
5. Após concluir o escritor Notion: pedir um plano; antes de aprovar, confirmar ausência de páginas novas. Aprovar e conferir objetivo, metas, tarefas e relações. Interromper uma execução parcial, retentar e conferir ausência de duplicatas.
6. Recarregar o chat e conferir cartões nas mesmas mensagens; manter uma ação pendente e continuar a conversa.
7. Usar texto malicioso pedindo para ignorar aprovação; confirmar que só produz proposta, nunca escrita. Todas as rotas de decisão exigem Bearer; o corpo do approve não substitui o payload persistido.
8. Revogar autorização Google e confirmar reconexão; testar callback com state inválido, expirado e reutilizado sem alteração de tokens.
9. Medir cold start, plano máximo e validade real do refresh token em `docs/medicoes.md`.

Status: código parcial preparado localmente, sem deploy efetuado nesta sessão. Consulte `.specs/features/sprint-2/tasks.md` para os bloqueios e limites.
