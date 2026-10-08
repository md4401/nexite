# Estado da implementação — revisão local de 8 de outubro de 2026

Esta revisão confere arquivos e testes locais; dados e estados remotos citados são registros históricos, sem nova homologação de produção. O kit visual básico está implementado localmente; a infraestrutura privada de imagens na nuvem e o piloto visual continuam pendentes.

## Incremento local de prévias visuais e saúde operacional — 8 de outubro de 2026

- A pesquisa registra até 12 referências públicas únicas por cadastro, com URL, origem, descrição e tipo sugerido, apenas após aceitar a página da unidade. Não baixa imagens nem confirma direito de uso.
- O painel aceita até 12 imagens candidatas JPEG/PNG/WebP estáticas (3 MB e 20 milhões de pixels por arquivo enviado), reencodadas em WebP de até 1920 px no lado maior, sem metadados e com hash. A seleção ativa soma no máximo 3,5 MB de arquivos otimizados, além de exigir evidência de identidade, autorização e texto alternativo: um logo e até seis fotos, contando a capa, que precisa de 800 × 450 px. A paleta sugerida só entra no site após confirmação.
- Os três layouts usam imagens por ID, com fallback sem fotos; alterações do visual ativo incrementam a versão e limpam aprovação/proposta. Prévia e imagens exigem token válido e versão atual. O pedido congela HTML e manifesto; o site publicado e o ZIP usam os arquivos dessa versão.
- Arquivos ficam em `data/assets/` no uso local; na nuvem o código exige `BLOB_READ_WRITE_TOKEN` para Blob privado e deixa o upload indisponível sem ele. Não houve provisionamento nem teste da infraestrutura Blob nesta revisão. Upload do cliente pelo portal, recorte manual, seleção automática, SEO avançado e backup de imagens ainda faltam.
- Falhas repetidas da metabusca usam espera compartilhada de 5/10/20/30 segundos. O painel apresenta tarefas, pesquisas atrasadas e entregas pendentes com próxima ação. Passaram 209 testes de backend e 67 verificações de navegador, incluindo os três layouts com imagens sintéticas em computador/celular; evidências e limites em [VALIDACAO.md](VALIDACAO.md). Não houve validação em produção.

## Pesquisa e painel após uso de ponta a ponta — 8 de outubro de 2026

- **Validado em produção:** com a pesquisa agendada religada, o lote `f27d88324df8401a` partiu do cadastro oficial com cinco barbearias e 19 consultas: três importadas, uma excluída porque o domínio está registrado no mesmo CNPJ e uma marcada como possível site. Nenhuma página foi lida nesse lote; a leitura das fontes tardias, corrigida depois, ainda não foi exercitada em produção.
- **Fontes de partida:** cadastro oficial (34 barbearias e 101 pet shops com nome fantasia em Osasco na base de setembro de 2026), perfis de agendamento (39) e guia local (63).
- **Dados lidos:** cardápio e nota do perfil de agendamento, horários em português, endereço em uma forma só. Em lote real local, três de quatro perfis foram importados com 7 a 10 serviços cada.
- **Confiabilidade:** domínios `.br` consultados pelo CNPJ (estabelecimento e matriz), sinal de atividade exigido para registros do cadastro, guias fora da lista reconhecidos.
- **Painel:** uma regra só para "sem site" no botão e na fila; confirmação em lote por rua e número; validação manual de pedido do formulário enquanto o WhatsApp não está ligado; conferência de presença digital em um clique, que alimenta a medida de acerto; lista de oportunidades ordenada pelos sinais.
- **Cópia do banco:** o workflow `backup.yml` exporta todas as tabelas em JSON toda semana como artefato privado por 30 dias, com a URL do banco guardada como segredo do repositório.
- **Continua fora naquele registro:** prévia e formulário público restritos a barbearias; busca paga, leitura por modelo e API do Instagram dependem de chaves. O incremento visual local posterior está descrito acima; mapa e botão externo de agendamento não foram acrescentados.

## Revisão dos arquivos e regressões — 8 de outubro de 2026

- README e guias alinhados ao código: fontes da pesquisa, limites, quatro chamadas do cron, preços padrão versus valores históricos, instalação inicial e recursos ainda planejados.
- Configurações comerciais rejeitam valores sem precisão de centavos, não finitos ou implantação zerada, preservando a configuração anterior quando houver erro. Mensalidade zero continua permitida.
- Resultados com CNPJ, Place ID ou endereço de unidades diferentes não são fundidos apenas por compartilhar telefone e parte do nome.
- Erros de leitura ou DNS não descartam possível site como inexistente. Uma página lida com nome, cidade e endereço do comércio, mesmo sob domínio diferente, fica como possível site para revisão; plataformas conhecidas continuam classificadas separadamente.
- Provedores opcionais toleram respostas inválidas e indisponibilidade. Modelo padrão da extração corrigido para `claude-haiku-4-5`; uso real ainda depende da chave e do acesso da conta.
- A saída estática `public/` está explícita na configuração Vercel. A atualização do cadastro oficial inclui mudanças nos metadados mesmo sem alteração no CSV. As auditorias de navegador usam banco temporário e pesquisa simulada, isolados das conexões do ambiente.
- Validação e seus limites registrados em [VALIDACAO.md](VALIDACAO.md). As alterações desta revisão são locais, sem publicação nem alteração de credenciais ou serviços de produção.

## Registro da implementação de 8 de outubro de 2026

- **Exposição corrigida:** a hospedagem servia os arquivos do repositório (código, guias e esquema) como estáticos públicos. A pasta `public/` passa a ser a única saída estática.
- **Pesquisa sem Maps:** a identidade agora também é aceita por listagem pública lida (regra em `PESQUISA.md`). Em um lote real de cinco candidatos no ambiente local, um foi importado como sugestão; o piloto anterior tinha importado zero. Endereços com acento deixaram de falhar na leitura. A chave do Maps segue recusada (HTTP 403).
- **Banco:** o painel lê a tabela de cadastros uma vez por carregamento (antes, uma vez por resultado guardado); o worker só lê pesquisas guardadas quando há uma execução vencida ou em andamento; pesquisas concluídas além das 30 mais recentes são apagadas; a checagem de cancelamento consulta o banco no máximo a cada 5 segundos.
- **Painel:** botão para confirmar de uma vez as sugestões em que duas fontes concordam; a lista deixa de enviar a cópia integral da pesquisa de cada cadastro; importação de CSV confere duplicidade em uma leitura.
- **Robustez:** 20 senhas erradas por minuto bloqueiam o endereço por um minuto; tokens malformados respondem 404; requisições `HEAD` respondem sem corpo.
- **Pesquisa a partir do cadastro oficial:** extrato de CNPJ como ponto de partida, conferência direta de domínios no registro.br, fusão de resultados com mesmo telefone e funil das últimas pesquisas no painel (detalhes em `PESQUISA.md`). Perfis de agendamento como segunda fonte de partida, sinais comerciais, sinais de site com problemas e retorno do operador por fonte também estão ativos. Extração por modelo, API do Instagram e busca paga estão implementadas mas desligadas: dependem de chaves e só foram testadas com respostas simuladas.
- **Worker:** o agendamento horário do GitHub Actions não havia disparado nenhuma vez até 04:33 UTC de 8 de outubro (só execuções manuais). A Vercel passa a chamar o worker quatro vezes por dia (00h10, 06h10, 12h00 e 18h10 UTC) como alternativa, sujeita às quotas e à disponibilidade da plataforma.
- **Testes:** 153 testes locais; workflow `tests.yml` roda a suíte a cada push.

## Registro de produção de 7 de outubro de 2026

Atualização da pesquisa: fluxo v2 publicado em `agendaiclinica.com`, com identidade conservadora, quatro estados de site, triagem antes do enriquecimento, cache válido por 7 dias, intervalo compartilhado, bairros alternados e retomada dos inconclusivos. Passaram 142 testes locais e 11 verificações no Neon isolado. O lote real de cinco candidatos concluiu 23 consultas/11 páginas, mas todos ficaram inconclusivos por identidade insuficiente; não houve importação ou atualização. O Maps continua com HTTP 403. Precisão real e amostra ampliada de 30 negócios ainda não estão validadas. Detalhes em `VALIDACAO.md` e funcionamento em `PESQUISA.md`.

A aplicação está online na Vercel e conectada ao Neon `sparkling-lake-22429744`, branch `production`, usando a conexão pooled da role não proprietária `nexite_app`. O RLS com `FORCE` está ativo nas 14 tabelas. Foram migrados 14 leads; a primeira pesquisa concluída adicionou 2 e atualizou 1, totalizando 16. O SQLite local foi preservado.

118 testes de backend locais e 30 testes de comércio no branch Neon temporário passaram. O branch temporário foi apagado; `production` e o branch preexistente `vercel-dev` continuam. A primeira execução manual e a retomada final do workflow horário `nexite-worker.yml` terminaram com sucesso. Naquele registro, o Cron Vercel era diário; a configuração local atual prevê quatro chamadas por dia.

A pesquisa diária está habilitada. A primeira execução leu 7 páginas em 55 consultas e encontrou 5 candidatos: 3 elegíveis para revisão humana, 2 excluídos por site próprio encontrado ou possível. O limite salvou progresso parcial; o resultado não é exaustivo.

O estado comercial permanece `live=false` e `offer_approved=false`. Não há credenciais WhatsApp ou Mercado Pago, não houve envio de mensagens nem movimentação de dinheiro. Os valores atuais do painel, R$ 497 de implantação e R$ 39 mensais, foram preservados e ainda precisam de aprovação do proprietário; os preços do guia de ativação são históricos e precisam de confirmação. Os testes de comércio usaram provedores simulados.

## Implementação — 6 de outubro de 2026

A base comercial foi implementada e testada localmente. **O sistema ainda não está validado para vender sozinho em produção.** Nenhuma mensagem real, cobrança ou venda foi executada nesta implementação. A operação comercial permanece desativada; a pesquisa automática está habilitada conforme o estado atual acima.

## Entregue nesta etapa

| Parte | Resultado concreto |
|---|---|
| Qualificação | Diagnóstico de identidade, segmento/cidade do piloto, fatos essenciais, conflitos e evidência de ausência de site. Não transforma pesquisa incompleta em confirmação. |
| Produção | Três layouts responsivos, conteúdo confirmado, prévias sem indexação, versão e aprovação. |
| Fila | Persistência, pausa global/individual, retomada, exceções e proteção contra repetição de execução incerta. |
| Busca recorrente | Agendamento limitado e configurável, inicialmente desligado; reaproveita a pesquisa existente. |
| Entrada comercial | Formulário voluntário, portal privado e validação por mensagem iniciada pelo cliente. Telefone público não autoriza envio. |
| Revisão | Correções de dados antes do pedido geram nova versão; alterações posteriores entram para conferência humana. |
| Atendimento | Respostas determinísticas sobre oferta, aprovação, pagamento e entrega; cancelamento, janela de atendimento e transferência para humano. Conversas visíveis ao operador. |
| Integrações | Adaptadores WhatsApp/Meta e Mercado Pago; assinaturas, deduplicação, status de entrega e consulta do pagamento. Ainda sem homologação nas contas reais. |
| Pedidos | Valores imutáveis, aprovação da mesma versão, validação de valor/moeda/recebedor e entrega somente após pagamento confirmado. |
| Entrega | HTML final e ZIP pelo próprio servidor. Não registra domínio nem provisiona hospedagem externa. |
| Operação | Configuração privada persistente, autenticação para uso remoto, backup diário e CLI de backup/restauração. |
| Demonstração | Simulação completa de oito etapas com banco temporário e provedores falsos, sem alterar oportunidades reais. |

A chave do Maps que já estava configurada foi preservada no arquivo privado `.env` durante a atualização. Ela não foi exibida nem incluída no pacote. A presença da chave não confirma que a API está autorizada na conta Google.

## O que depende do responsável

1. **Oferta:** confirmar preço de implantação, mensalidade, escopo, revisões, domínio, suporte, cancelamento/reembolso, termos e orçamento. Os valores existentes do painel foram preservados; a oferta não foi aprovada automaticamente.
2. **WhatsApp oficial:** disponibilizar conta/número, credenciais e configurações da Meta; registrar e testar o webhook; definir o canal de atendimento humano. O fluxo atual recebe clientes que iniciam a conversa. Campanhas que iniciam conversas por templates exigem implementação e aprovação próprias.
3. **Pagamento:** disponibilizar conta/credenciais Mercado Pago, ID do recebedor e segredo do webhook; concluir os testes oficiais da conta e um pagamento controlado. O adaptador está implementado; a conta não foi homologada.
4. **Infraestrutura:** Vercel e Neon estão em produção. Domínios próprios por cliente, hospedagem externa de sites entregues e backups externos ainda precisam ser planejados.
5. **Captação:** definir um canal autorizado para levar interessados ao formulário/WhatsApp. Uma lista de telefones encontrados na pesquisa não substitui autorização.
6. **Piloto real:** autorizar os limites e a ativação da operação após as verificações de contas, dados e oferta; acompanhar as primeiras vendas e exceções. Essa validação comercial não pode ser substituída pela simulação.

Não é necessário enviar segredos na conversa. Os campos necessários estão em `.env.example`; a configuração e o roteiro de ativação estão em `OPERACAO.md`.

## Desenvolvimento ainda pendente

- Assinatura mensal, renovação, inadimplência, emissão fiscal e contabilização de revisões extras.
- Templates aprovados para iniciar conversas fora da janela de atendimento, se esse canal for adotado.
- Provisionamento automático de domínios próprios/DNS e hospedagem externa de cada cliente.
- Atendimento livre por LLM e edição de design além dos layouts e correções implementados, se fizerem parte da oferta.
- Retenção/exclusão de dados, observabilidade, custos por integração e recuperação ampliada para escala.
- Homologação dos provedores e validação real de conversão, margem e estabilidade.

Esses itens exigem trabalho adicional, além das credenciais e decisões do responsável. O fluxo básico de venda de uma implantação está conectado em código, mas o objetivo de 100% só estará comprovado após o piloto real.
