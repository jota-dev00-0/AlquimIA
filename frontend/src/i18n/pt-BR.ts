export const ptBR = {
  actions: {
    start: "Início", end: "Fim", date: "Data", deadline: "Prazo", progress: "Progresso", priority: "Prioridade",
    connectHelp: "Conecte ou reconecte o Google antes de aprovar.",
    pending: "Pendente", processing: "Aprovando…", approved: "Aprovado", rejected: "Rejeitado", failed: "Falhou",
    approve: "Aprovar", reject: "Rejeitar", openItem: "Abrir item",
    failedHelp: "Não foi possível concluir. Confira as conexões e tente novamente.",
  },
  connections: {
    title: "Conexões", google: "Google Calendar", connected: "Conectado", disconnected: "Desconectado",
    expired: "Conexão expirada", unavailable: "Conexão indisponível", loading: "Carregando…",
    connect: "Conectar Google", reconnect: "Reconectar Google", test: "Testar aprovação", back: "Voltar ao chat",
    setupError: "Verifique as configurações do Google no backend.", testError: "Não foi possível criar a ação. Verifique se o teste está habilitado no backend.",
  },
  app: {
    title: "Agente Pessoal",
  },
  composer: {
    placeholder: "Escreva sua mensagem",
    send: "Enviar",
    provider: "Provedor",
    model: "Modelo",
  },
  conversations: {
    new: "Nova conversa",
    title: "Conversas",
    empty: "Nenhuma conversa ainda",
  },
  status: {
    thinking: "Pensando…",
    waking: "Acordando o servidor…",
  },
  sources: {
    title: "Fontes",
  },
  token: {
    label: "Token de acesso",
    submit: "Entrar",
  },
  error: {
    notion_not_configured: "Configure os bancos do Notion executando o setup no backend.",
    invalid_proposal: "Não foi possível preparar a proposta. Confira os dados e tente novamente.",
    retry: "Tentar de novo",
    tokenInvalid: "Token inválido. Informe o token de novo.",
    model_rate_limited:
      "O limite do modelo foi atingido. Tente de novo em instantes.",
    timeout: "A resposta demorou demais. Tente de novo.",
    internal: "Algo deu errado. Tente de novo.",
    network: "Sem conexão com o servidor.",
    model_not_found: "O modelo selecionado não está disponível. Escolha outro modelo.",
    provider_not_configured: "A chave deste provedor não está configurada.",
    model_unavailable: "Nenhum modelo disponível no momento. Tente de novo em instantes.",
    invalid_model: "Modelo inválido. Selecione um modelo disponível.",
  },
} as const;
