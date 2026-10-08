# Estado da nuvem

- Código privado: [GitHub `md4401/nexite`](https://github.com/md4401/nexite).
- Projeto Vercel `nexite` criado; primeiro build aprovado em 7/10/2026. Endereço: https://nexite-mdinizmarques1-6271s-projects.vercel.app. A aplicação permanece bloqueada até conectar o banco. Publicações via Git foram solicitadas pelo conector; a ligação para deploy automático a cada push ainda não foi verificada.
- Senha do operador, chave de sessão, segredo do agendador e chave Maps foram instalados como variáveis privadas na Vercel. A senha local está em `.env.vercel`, ignorado pelo Git.
- Projeto Neon existente `nexite` (`sparkling-lake-22429744`) vinculado localmente à branch `production`. A cota gratuita do Supabase foi esgotada; condições do Neon em [preços](https://neon.com/pricing). O vínculo não confirma o plano contratado nem a integração da aplicação com o banco.
- Próximos passos para conectar a aplicação: executar [`supabase/schema.sql`](supabase/schema.sql) no SQL Editor, ou por conexão direta sem pool, como proprietário; depois habilitar login e definir senha para `nexite_app` por SQL (`ALTER ROLE nexite_app WITH LOGIN PASSWORD ...`), mantendo a role sem privilégios de proprietário, criação de roles/bancos ou `BYPASSRLS`. O schema cria a role sem login e concede os acessos da aplicação. Não use a criação de role pelo console do Neon, pois ela adiciona `neon_superuser`. Gere a senha fora deste chat e do repositório.
- Em **Connect**, selecione `nexite_app` e copie a URL pooled para a aplicação. Configure-a como `NEXITE_DATABASE_URL` somente nas variáveis server-side da Vercel; a URL direta fica reservada à migração de proprietário. Nunca salve credenciais no repositório, navegador ou arquivos distribuídos. Sem essa variável, o desenvolvimento local continua usando SQLite.
- A migração e as consultas ainda não foram testadas contra um PostgreSQL real ou Neon. Depois de provisionar, verificar conexão, migração e fluxo da aplicação antes de liberar vendas.
- O plano Hobby do Vercel limita Cron Jobs a uma execução por dia e a hora configurada não é exata ([limites oficiais](https://vercel.com/docs/cron-jobs/usage-and-pricing)).
- Não há vendas ao vivo: WhatsApp, Mercado Pago, webhook público e aprovação comercial continuam desativados até configuração e validação próprias.

O conector recusou acesso aos logs e à URL protegida com HTTP 403. A Vercel marcou o primeiro build como READY; esse estado histórico não confirma funcionamento HTTP. A verificação ainda depende de acesso aos logs/URL protegida, provisionamento do Neon e validação da aplicação.

## Ferramentas Neon nesta pasta

- CLI Neon 8.0.12 instalado globalmente e autenticado. Para as skills foi usado o Node 24.19.0 já disponível no Codex, pois o Node padrão 22.16.0 era incompatível. O Node do sistema não foi substituído.
- Oito skills oficiais instaladas em `.agents/skills`, com versões registradas em `skills-lock.json`.
- MCP Neon configurado para Codex em `.codex/config.toml`, com OAuth e restrito ao projeto informado. Não foi gravada chave de API nessa configuração; a primeira conexão MCP pode pedir autorização. Outros servidores existentes foram preservados.
- `.neon` registra o vínculo e está ignorado pelo Git. `neon.ts` contém exatamente `defineConfig({})`; `package.json` e `package-lock.json` registram `@neon/config` e `@neon/env`.
- `neon config plan` e `neon deploy --no-env-pull` concluídos: nenhuma alteração remota necessária, serviço Postgres. Não foram criados Auth, Functions, buckets ou AI Gateway.
- Pull de variáveis foi omitido para preservar o `.env` existente. Esse arquivo foi conferido por hash antes/depois e permaneceu intacto. O banco ainda não foi aplicado nem conectado ao backend/Vercel.
- `.vercelignore` exclui `.neon`, `.codex/`, `.agents/` e `skills-lock.json` dos artefatos de hospedagem.
