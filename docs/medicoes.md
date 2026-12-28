# Medições da Sprint 2

Registro da sessão iniciada em 2026-12-22 (America/Sao_Paulo).

- Vercel `/api/health`: HTTP 200. Não foi medida a latência de cold start.
- Notion GET da página pai informada: HTTP 404, inclusive após corrigir o ID. Spike de escrita não executado.
- Supabase: migração/checkpointer aplicados; duas ações falsas criadas para validar checkpoint, aprovação concorrente, aprovação repetida, rejeição e listagem. Todas essas verificações passaram, sem Notion, Google ou LLM.
- Chave Fernet local: formato validado, valor não registrado.
- Google OAuth e Calendar reais: pendentes de consentimento e publicação/configuração.
- Refresh token: nenhuma medição real de duração ainda. Após conectar, registrar data/hora inicial e testar renovação nos dias seguintes, incluindo após sete dias; não registrar os valores dos tokens.
- Plano máximo (300 segundos): pendente após implementação do escritor Notion.

- Verificação automatizada local: 52 testes backend e 14 testes frontend passaram; build de produção do frontend passou. A suíte Python foi executada fora do sandbox porque o teste existente de ferramenta síncrona LangGraph travava dentro dele.

- Atualização: acesso Notion liberado (HTTP 200). Setup local criou/reutilizou os três bancos; duas páginas de teste com relação foram verificadas. Preparação publicada no commit `0936e7f`; validação na Vercel em andamento.

## Escritor de planos

- Escrita de objetivos, metas e tarefas integrada à aprovação.
- Progresso por item persistido; retomada consulta chaves estáveis no Notion.
- Testes automatizados cobrem falha parcial, relações e resposta perdida.
- Usuário confirmou validação local das integrações Notion e Calendar. Aceite em produção ainda não registrado.
