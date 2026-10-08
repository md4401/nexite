# Validação da implementação

## UI/UX dos sites gerados — 8 de outubro de 2026

- **232 testes de backend passaram**, com bancos temporários e integrações simuladas. Saída: `test-output/template-unit.txt`. Incluem links de contato, telefone com DDD, e-mail malformado, distinção da abertura do CNPJ, ordem das seções e apresentação sem texto duplicado.
- **96 cenários de navegador passaram:** 12 modelos × com/sem kit visual × quatro tamanhos (1440×1000, 768×1024, 390×844 e 320×800). Nomes de 101 e serviços de 137 caracteres sem espaços não provocaram rolagem lateral. Foram conferidos imagens decodificadas, navegação por teclado, títulos após âncoras, contatos e ordem das seções; sem erros de página/console ou requisições externas. Relatório: [template-audit.json](../reports/template-audit.json); 24 capturas em `test-output/template-*.png`. Imagens sintéticas e Edge local: não substitui um piloto com material real nem uma auditoria completa de acessibilidade.
- **15 verificações da auditoria visual integrada passaram**, incluindo upload, seleção de kit, invalidação de aprovação, imagens na prévia e no ZIP. Relatório: [visual-audit.json](../reports/visual-audit.json).
- Modelos mantêm suas 12 identidades; foram ajustados hierarquia, cartões/listas de serviços, navegação, foco por teclado, área dos botões, quebra de textos longos e contato fixo no celular. Sem capa confirmada, a apresentação usa uma coluna sem imagem decorativa substituta. Galerias têm proporções uniformes.
- Incremento local, sem publicação, cobrança, mensagens ou alteração no banco de produção. Demonstrações usam conteúdo e imagens sintéticos. A conferência com fotos de comércios reais continua pendente.

## Kit visual e resiliência — 8 de outubro de 2026

- **209 testes de backend passaram** em banco temporário, com provedores simulados: `test-output/unit-implementation.txt`. Cobrem processamento/limites de imagens, evidências de identidade e autorização, seleção por cadastro, invalidação de aprovação, arquivos ausentes/adulterados, manifesto imutável do pedido, imagens e hashes no ZIP, autenticação HTTP e isolamento de segredos do armazenamento. Os testes de saúde operacional foram reexecutados após acrescentar o vínculo com o cadastro.
- **67 verificações de navegador passaram:** 31 do painel, 14 da pesquisa, 7 do comércio e 15 do kit visual. Relatórios em `reports/`, incluindo [visual-audit.json](../reports/visual-audit.json). Os três layouts foram verificados em 1440×1000 e 390×844, com logo grande, capa, galeria e telefone confirmados de fixtures sintéticas. Imagens carregaram, o ZIP incluiu WebP e os cenários não registraram transbordamento ou erros de página/console. Capturas em `test-output/visual-*.png`.
- Corrigida uma expectativa antiga da auditoria comercial para acompanhar a confirmação assistida já existente quando o WhatsApp não está configurado. Os subprocessos das auditorias isolam as variáveis de serviços externos. Sintaxe Python/JavaScript, `git diff --check` e dependências Python sem conflitos.
- Este incremento é **local**, sem deploy, envio, cobrança, alteração de credenciais ou banco remoto. Blob foi testado com substituto, sem provisionar serviço. Não comprova funcionamento de APIs/contas, cron remoto, direitos de uso de fotos reais ou conversão comercial. Upload do cliente pelo portal, recorte/reordenação manuais, seleção automática de fotos, backup de imagens e piloto real seguem pendentes.

## Revisão anterior dos arquivos — 8 de outubro de 2026

- **178 testes de backend passaram.** Incluem regressões para preços com precisão de centavos, identificação de unidades diferentes, falhas de provedores opcionais, saída estática restrita a `public/` e preservação de possíveis sites diante de timeout/DNS ou domínio com outro nome. Saída: `test-output/project-review-backend.txt`.
- **52 verificações de navegador passaram:** 31 do painel, 14 da pesquisa e 7 do fluxo comercial, sem erros de página ou console. Relatórios: [painel](../reports/audit-report.json), [pesquisa](../reports/discovery-audit.json) e [comércio](../reports/commerce-audit.json). Resoluções: **1440×1000 e 390×844**, sem transbordamento horizontal nos cenários verificados.
- Sintaxe dos arquivos Python e JavaScript conferida; JSON, TOML e SVG analisados; dependências Python sem conflitos; dependências do lockfile e links locais da documentação conferidos. Os 135 registros dos extratos foram comparados com seus metadados. Workflows e esquema SQL revisados estaticamente; o esquema não foi aplicado novamente a um banco remoto.
- README e guias atualizados para distinguir a configuração atual do código dos registros históricos de produção. Corrigidas informações sobre fontes, limites, cron, preços, chave do Maps e recursos planejados. O workflow do cadastro passa a considerar mudanças de metadados, e a configuração Vercel declara explicitamente `public/` como saída estática.
- Auditorias executadas localmente com banco temporário, fontes de pesquisa e provedores comerciais simulados. Esta revisão **não valida disponibilidade real das APIs, credenciais, mensagens, pagamentos, cron remoto ou publicação atual**. Não houve deploy, envio de mensagens, cobrança ou alteração de dados de produção. O kit visual de cores/fotos continua pendente de implementação.

## Registro histórico — 6 de outubro de 2026

Verificação executada em 6 de outubro de 2026, em ambiente local.

- **98 testes de backend passaram.** Pesquisa, qualificação, templates, fila, consentimento, portal, correções, snapshots de oferta, pagamento, reconciliação, status de mensagens, HTTP, configuração e backup/restauração. Inclui assinaturas Mercado Pago com timestamp em segundos e milissegundos. Saída em `test-output/backend-tests.txt`.
- **52 verificações de navegador passaram**, sem erros registrados: 31 da interface existente, 14 da pesquisa com fixtures e 7 do fluxo comercial. Relatórios: [interface](../reports/audit-report.json), [pesquisa](../reports/discovery-audit.json) e [comércio](../reports/commerce-audit.json).
- Responsividade validada em **1440×1000 e 390×844**, incluindo páginas e controles comerciais sem transbordamento horizontal.
- Formulário público testado em navegador com origem real da aplicação, validação nativa, token CSRF e redirecionamento ao portal. Nenhuma exceção de origem foi habilitada para o teste.
- Simulação de oito etapas concluída com SQLite temporário e provedores falsos. Não há envio, checkout ou pagamento real na simulação. Também executada pelo painel local, preservando as oportunidades existentes.
- Backup do banco real do piloto criado antes da migração e restaurado em um arquivo separado; `integrity_check` aprovado e **13 registros preservados**. O banco ativo não foi substituído. Evidência: `test-output/backup-validation.json`.
- Servidor atualizado disponível em `http://127.0.0.1:8788`; automação e operação ao vivo desativadas. A chave do Maps já configurada foi preservada em `.env`, sem aparecer em relatórios ou pacote.

## Limites da evidência local — 6 de outubro de 2026

As chamadas Meta e Mercado Pago são simuladas nos testes. Eles verificam regras, assinaturas e formato de requisições, mas não homologam credenciais, contas, permissões, templates ou transações reais. A pesquisa de navegador usa fontes fictícias para permitir reprodução sem consultas externas.

Nenhuma venda real foi realizada. Não foi configurado servidor permanente, TLS/proxy, domínio de cliente, assinatura mensal, emissão fiscal ou hospedagem externa. A entrega final atualmente é HTML/ZIP disponibilizado por este servidor após confirmação de pagamento.

A evolução funcional e as dependências estão em `STATUS-IMPLEMENTACAO.md` e `OPERACAO.md`. O resultado não comprova 100% de automação comercial em produção.

## Preparação para nuvem — registro histórico de 7 de outubro de 2026

- 118 testes automatizados passaram; relatório local em `test-output/cloud-backend-tests.txt`. Incluem compatibilidade SQL e proteção do ponto de entrada serverless.
- Reexecutadas 21 verificações de navegador: 14 da pesquisa e 7 do fluxo comercial, todas aprovadas, sem erros, em computador e celular.
- Primeiro build na Vercel aprovado (READY); leitura de logs e URL protegida recusada pelo conector com HTTP 403. Postgres real e conexão com Supabase ainda não validados. Os testes de compatibilidade usam mocks; não substituem integração com o banco remoto.
- Projeto Vercel criado e variáveis privadas de segurança instaladas. A tentativa com escopo explícito retornou HTTP 403; a configuração pelo acesso padrão ao mesmo projeto foi concluída. Banco remoto ainda pendente.

## Produção Vercel e Neon — 7 de outubro de 2026

- Produção online em [nexite-mdinizmarques1-6271s-projects.vercel.app](https://nexite-mdinizmarques1-6271s-projects.vercel.app), conectada ao Neon `sparkling-lake-22429744`, branch `production`, pela URL pooled de `nexite_app`. A role não é proprietária e não tem privilégios elevados; RLS com `FORCE` está ativo nas 14 tabelas.
- Migração trouxe 14 leads e preservou o SQLite local. A pesquisa real concluída adicionou 2 leads e atualizou 1, totalizando 16 no Neon; não houve pedido nem mensagem. O branch Neon temporário de validação foi removido; branches `production` e `vercel-dev` foram preservados.
- **118 testes de backend locais passaram.** Outros **30 testes de comércio passaram contra um branch Neon temporário usando a conexão pooled**. Os provedores de mensagens e pagamento foram simulados; os testes não validam envio, cobrança ou contas reais.
- A saúde `/api/health` respondeu 200 e identificou `postgres`; `/comece` respondeu 200; `/api/state` respondeu 401 sem autenticação e 200 com autenticação (16 leads). O endpoint do worker respondeu 401 sem segredo e 200 com autorização.
- Navegador em desktop e celular respondeu 200, sem erros e sem overflow horizontal.
- O workflow `nexite-worker.yml` tem execução horária; a primeira execução manual e a retomada final terminaram com sucesso. O Cron Vercel segue como fallback diário.
- A pesquisa diária está habilitada. A execução `3bdaae61843ec331` terminou com 55 consultas, 7 páginas e 5 candidatos: 3 elegíveis para revisão e 2 excluídos por site próprio possível ou encontrado. O limite da execução salvou progresso parcial para a próxima; não é uma varredura exaustiva. Evidência em `test-output/production-research-validation.json`.
- Google Maps respondeu HTTP 403 `PERMISSION_DENIED`; DDGS retornou 2 resultados. A pesquisa concluída usa os resultados disponíveis, que precisam de revisão antes de qualquer proposta.
- `live=false` e `offer_approved=false`; as credenciais WhatsApp e Mercado Pago estão ausentes. Nenhuma mensagem real foi enviada e nenhum dinheiro foi movimentado. Os valores atuais do painel (R$ 497 de implantação e R$ 39 mensais) foram preservados, mas seguem sem aprovação do proprietário; os preços históricos do guia de ativação exigem confirmação.
- O erro 403 anterior do conector ao ler logs/URL protegida da Vercel é histórico; as verificações HTTP e de navegador posteriores passaram.

## Conferência final do painel online

- Corrigidos os avisos de ambiente local em Configurações; o backend informa o banco realmente conectado e a disponibilidade da hospedagem. Sete testes HTTP/serverless passaram após essa alteração, e a sintaxe JavaScript foi validada.
- A publicação automática por Git do commit `175d9b6` ficou READY. O painel de Configurações foi conferido na produção em 1440×1000 e 390×844: banco Postgres, hospedagem ativa, pesquisa ativa, 16 leads, vendas reais desativadas e oferta sem aprovação; nenhum erro, aviso local obsoleto ou transbordamento horizontal. Relatório: `test-output/production-settings-validation.json`.
- Arquivos privados temporários com URLs de migração/validação foram removidos. `.env.vercel`, banco local e backups continuam privados e fora do Git.

## Domínio agendaiclinica.com

- Domínio raiz e `www` vinculados e verificados na Vercel; `www` redireciona ao domínio raiz. O DNS existente na Hostinger foi preservado.
- HTTPS real: saúde e formulário 200; painel/API privada e cron sem autorização 401; acesso autenticado 200 com 16 leads e origem pública `https://agendaiclinica.com`.
- Configurações conferidas em 1440×1000 e 390×844, sem erros ou overflow. Provedores comerciais continuam desativados. Relatórios: `test-output/domain-http-validation.json` e `test-output/domain-settings-validation.json`.
- Worker atualizado para o novo domínio; execução manual `37714688307` concluída com sucesso. Aplicação continua na Vercel e banco no Neon.

## Publicação e uso real — 8 de outubro de 2026 (tarde)

- Commit `a61ee96` publicado (deployment `dpl_GmdMKYg1E4kDFEvAUJ9mQEafkGge`, READY). **191 testes** passam localmente e no workflow `tests.yml`.
- Hospedagem: `/api/health` 200 com Postgres, `/comece` 200, `HEAD /comece` 200; `/server.py`, `/discovery.py`, `/docs/MAPA-MELHORIAS.md`, `/datasets/osasco-barbearias.csv`, `/tools/backup.py` e `/web/styles.css` respondem 401; token com caractere não ASCII em `/preview/` responde 404.
- Pesquisa agendada em produção, a partir do cadastro oficial: lote `f27d88324df8401a` (5 pesquisados, 19 consultas, 3 importados, 1 excluído por domínio no mesmo CNPJ, 1 possível site, nenhuma página lida) e lote `64a20c62b542e0d1`, já com a leitura das fontes tardias (5 pesquisados, 15 consultas, 2 páginas lidas, 2 importados, 2 excluídos por site próprio, 1 retido por falta de sinal de atividade). Cadastros no banco: de 16 para 21.
- Lote real local a partir dos perfis de agendamento: 4 pesquisados, 3 importados com 7 a 10 serviços cada, 1 possível site.
- Painel local no navegador: busca pela interface, confirmação de dados, geração de demonstração em computador e celular, formulário público, validação manual do pedido e conferência de presença digital em um clique, sem erros de console.
- Cópia do banco: `backup.yml` executado uma vez com sucesso (artefato de 165 KB; 19 cadastros, 16 pesquisas). Restauração não exercitada.
- Extrato do cadastro: 34 barbearias e 101 pet shops de Osasco na base de setembro de 2026, em 62 minutos, após duas tentativas falhas (limite de tempo; quatro conexões simultâneas).
- Não conferido: painel autenticado em produção, WhatsApp, Mercado Pago, busca paga, leitura por modelo e API do Instagram. A chave do Maps voltou a responder HTTP 403.

## Pesquisa v2 — publicação e piloto

- Publicada a implementação `6049ef0` na Vercel, deployment `dpl_8yUUASiQfUeCgEQSDBmkSn8oosUR`, READY, com alias `agendaiclinica.com`. O painel autenticado confirmou os novos limites 5/6/1/60 e o banco Postgres em computador e celular.
- **142 testes locais passaram.** No Neon isolado, passaram dez testes do fluxo/persistência e uma regressão adicional de intervalo compartilhado: **11 verificações remotas**. Provedores externos foram simulados. A branch `research-v2-validation` foi removida; `production` e `vercel-dev` permaneceram. Arquivos temporários com conexões foram removidos.
- Navegador com dados sintéticos validou os quatro filtros, precedência do estado inconclusivo, retomada seletiva, detalhes de fonte/acesso/data e duração. Navegador real em 1440×1000 e 390×844 respondeu 200, sem erros ou transbordamento; saúde 200, API privada e cron sem autorização 401. Vendas e oferta continuaram desativadas.
- Worker GitHub na versão `6049ef0`, execução `37719610693`, terminou com sucesso durante o piloto, respeitando o lease da pesquisa em andamento.
- Piloto real `973300fcc085022b`: **5 candidatos, 23 consultas, 11 páginas lidas, 0 importações e 0 atualizações**. Todos ficaram inconclusivos por identidade insuficiente. Nenhum resultado foi promovido automaticamente a oportunidade sem site. Os 16 cadastros existentes foram preservados. A Places API retornou novamente **HTTP 403**.
- Conferência assistida das referências públicas do lote encontrou evidência de diretórios/plataformas e dúvidas de unidade; isso não fornece rótulo definitivo sobre existência de site para esses cinco negócios. Não há denominador de oportunidades elegíveis para calcular precisão. A amostra conferida de 30 negócios e as metas de precisão/economia em produção continuam pendentes de validação; volume diário não foi ampliado.
- A comparação sintética de quatro cenários contou 36 consultas no fluxo anterior contra 10 no novo. Os conjuntos reais do lote anterior e deste piloto são diferentes, portanto 55 contra 23 não constitui comparação controlada de economia.

Evidências privadas em `test-output/research-v2-tests.txt`, `research-neon-v2-integration.json`, `research-v2-browser-audit.json`, `research-production-browser.json` e `research-v2-production-pilot.json`. Backup anterior em `backups/before-research-v2.json`. O funcionamento da pesquisa está em `PESQUISA.md`; o estado geral e as pendências estão em `STATUS-IMPLEMENTACAO.md`.
