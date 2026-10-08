# Infraestrutura e registros de validação

Revisão dos arquivos locais em 8 de outubro de 2026. Os estados de contas, DNS, credenciais, contagem de leads e execuções descritos abaixo são registros de validações anteriores; não são uma consulta atual.

## Configuração local atual

- `vercel.json` limita arquivos estáticos a `public/`; o backend e a interface são atendidos por `api/index.py`.
- O Cron Vercel está definido para 00h10, 06h10, 12h00 e 18h10 UTC. O workflow do GitHub define chamadas horárias; ambas dependem da disponibilidade e das quotas da plataforma.
- O intervalo de pesquisa e a ativação ficam na configuração persistente; uma chamada do worker não cria necessariamente uma pesquisa.
- `migrations/schema.sql` guarda o esquema PostgreSQL inicial e não roda automaticamente ao iniciar.

## Registros anteriores de produção

- Código privado: [GitHub `md4401/nexite`](https://github.com/md4401/nexite).
- Domínio `agendaiclinica.com` registrado na Hostinger; DNS do domínio raiz aponta para a Vercel (`216.198.79.1`), e os aliases raiz/`www` estão verificados na Vercel. `www` redireciona para o domínio raiz. A aplicação continua hospedada na Vercel e o banco no Neon; a Hostinger fornece registro/DNS, sem migração de hospedagem.
- Endereço canônico configurado na aplicação: [https://agendaiclinica.com](https://agendaiclinica.com). `VITRINE_PUBLIC_BASE` na Vercel usa essa origem. O deploy `d449065` está READY. Naquela validação, não havia alteração DNS pendente na Hostinger.
- Validação do domínio: HTTPS `/api/health` e `/comece` responderam 200; `/api/state` respondeu 401 sem autenticação e 200 com autenticação (16 leads); worker sem autorização respondeu 401. `www/comece` redirecionou para `https://agendaiclinica.com/comece`, que respondeu 200. Desktop (1440 px) e mobile (390 px) sem erros ou overflow; banco PostgreSQL e hospedagem foram confirmados. Relatórios: `test-output/domain-http-validation.json`, `test-output/domain-settings-validation.json`.
- O primeiro build Vercel foi marcado READY; antes da troca do domínio, saúde HTTP, rotas protegidas e navegador foram verificados conforme [VALIDACAO.md](VALIDACAO.md). Deploy automático por Git confirmado: o commit `175d9b6` gerou uma publicação de produção READY com origem Git.
- Senha do operador, chave de sessão, segredo do agendador e chave Maps foram instalados como variáveis privadas na Vercel. A senha local está em `.env.vercel`, ignorado pelo Git.
- Banco de produção no Neon, projeto `sparkling-lake-22429744`, branch `production`. A aplicação usa a conexão PostgreSQL pooled da role `nexite_app`; migrações usam conexão direta. Foram migrados 14 leads; a pesquisa concluída adicionou 2 e atualizou 1, totalizando 16. A cópia SQLite local permanece inalterada.
- `nexite_app` é role não proprietária, sem privilégios elevados; RLS com `FORCE` está ativo nas 14 tabelas. A migração e as consultas foram exercitadas em produção e em branch Neon temporário. O branch temporário foi removido após os testes.
- O workflow do GitHub Actions `nexite-worker.yml` executa a cada hora; a primeira execução manual teve sucesso e a retomada final também concluiu com sucesso. O worker foi atualizado para o novo domínio e a execução manual `37714688307` concluiu com sucesso. Naquele momento, o Cron da Vercel era diário; os horários atuais estão descritos acima. A pesquisa real está habilitada uma vez por dia.
- A execução `3bdaae61843ec331` concluiu com 55 consultas, 7 páginas lidas e 5 candidatos: 3 elegíveis para revisão humana e 2 excluídos por site próprio possível ou identificado. O limite da execução foi atingido e o progresso parcial foi salvo; a pesquisa não é exaustiva. Relatório: `test-output/production-research-validation.json`.
- O estado comercial segue protegido: `live=false` e `offer_approved=false`. Não há credenciais de WhatsApp ou Mercado Pago configuradas, e não houve envio de mensagens nem movimentação de dinheiro.
- Os valores atuais do painel, R$ 497 de implantação e R$ 39 mensais, foram preservados, mas não aprovados como oferta. Preços históricos no guia de ativação precisam de confirmação do proprietário antes de qualquer venda.
- A chave Maps retorna HTTP 403 `PERMISSION_DENIED`; a busca web DDGS retornou 2 resultados na validação. Isso limita a pesquisa real atual.
- O conector anteriormente recebeu HTTP 403 ao tentar ler os logs e a URL protegida da Vercel. As verificações posteriores de endpoints e navegador passaram; o erro anterior não foi evidência de falha da aplicação.
- Condições atuais do Neon estão em [preços](https://neon.com/pricing). A configuração de banco usa pooled para tráfego da aplicação e conexão direta para migrações, conforme a [documentação Neon](https://neon.com/docs/connect/connection-pooling).

## Ferramentas Neon — registro de instalação

- CLI Neon 8.0.12 instalado globalmente e autenticado. Para as skills foi usado o Node 24.19.0 já disponível no Codex, pois o Node padrão 22.16.0 era incompatível. O Node do sistema não foi substituído.
- Oito skills oficiais instaladas em `.agents/skills`, com versões registradas em `skills-lock.json`.
- MCP Neon configurado para Codex em `.codex/config.toml`, com OAuth e restrito ao projeto informado. Não foi gravada chave de API nessa configuração; a primeira conexão MCP pode pedir autorização. Outros servidores existentes foram preservados.
- `.neon` registra o vínculo e está ignorado pelo Git. `neon.ts` contém exatamente `defineConfig({})`; `package.json` e `package-lock.json` registram `@neon/config` e `@neon/env`.
- `neon config plan` e `neon deploy --no-env-pull` concluídos: nenhuma alteração remota necessária, serviço Postgres. Não foram criados Auth, Functions, buckets ou AI Gateway.
- Pull de variáveis foi omitido para preservar o `.env` local; credenciais de produção permanecem nas variáveis privadas da Vercel.
- `.vercelignore` exclui `.neon`, `.codex/`, `.agents/` e `skills-lock.json` dos artefatos de hospedagem.
