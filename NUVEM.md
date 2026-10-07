# Estado da nuvem

- Código privado: [GitHub `md4401/nexite`](https://github.com/md4401/nexite).
- Projeto Vercel `nexite` criado; primeiro build aprovado em 7/10/2026. Endereço: https://nexite-mdinizmarques1-6271s-projects.vercel.app. A aplicação permanece bloqueada até conectar o banco. Publicações via Git foram solicitadas pelo conector; a ligação para deploy automático a cada push ainda não foi verificada.
- Nenhum projeto Supabase está disponível no conector. A conexão e o provisionamento do banco ainda estão pendentes. Senha do operador, chave de sessão, segredo do agendador e chave Maps foram instalados como variáveis privadas na Vercel. A senha local está em `.env.vercel`, ignorado pelo Git.
- Após criar o projeto Supabase, aplique [`supabase/schema.sql`](supabase/schema.sql) como administrador. Depois configure a role dedicada `nexite_app` com login e senha, sem privilégios de proprietário ou `BYPASSRLS`, e conceda apenas os acessos definidos pelo schema. Mantenha o schema `nexite` fora dos schemas expostos pela API REST.
- Configure `NEXITE_DATABASE_URL` apenas nas variáveis server-side do Vercel, usando a conexão PostgreSQL/Supavisor apropriada. Não coloque credenciais no repositório, no navegador ou em arquivos distribuídos. Sem essa variável, o desenvolvimento local continua usando SQLite.
- O plano Hobby do Vercel limita Cron Jobs a uma execução por dia e a hora configurada não é exata ([limites oficiais](https://vercel.com/docs/cron-jobs/usage-and-pricing)).
- A migração e as consultas foram preparadas, mas ainda não foram testadas contra um PostgreSQL real. Não há vendas ao vivo: WhatsApp, Mercado Pago, webhook público e aprovação comercial continuam desativados até configuração e validação próprias.

O conector recusou acesso aos logs e à URL protegida com HTTP 403. A Vercel marcou o primeiro build como READY, mas o funcionamento HTTP ainda precisa de verificação após liberar acesso à conta/projeto e configurar o banco.
