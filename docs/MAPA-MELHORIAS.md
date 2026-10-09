# Nexite — problemas, soluções e implementação

Atualizado em **8 de outubro de 2026**, a partir do código local e dos registros do projeto. Objetivo: acompanhar o que falta para pesquisar negócios, criar sites, vender e entregar com o mínimo de intervenção.

**Incremento local:** referências visuais estruturadas sem download, kit autorizado com paleta confirmada nos três layouts, imagens protegidas na prévia e congeladas no pedido/ZIP. A nuvem ainda depende de Blob privado configurado; upload pelo cliente, recorte manual e piloto visual continuam pendentes. A metabusca ganhou espera compartilhada progressiva e o painel mostra pendências operacionais.

**Como ler os estados:** **Sim** significa solução presente no código local; **Parcial** significa que parte existe, mas falta desenvolvimento, configuração ou validação; **Não** significa solução ainda não implementada. Uma solução implementada não está necessariamente publicada ou homologada nas contas reais. As pendências aparecem na própria célula.

O incremento do kit visual registrou 209 testes de backend e 67 verificações de navegador, conforme `VALIDACAO.md`. O registro de 191 testes no commit `a61ee96` é histórico. Esses resultados não comprovam vendas reais nem validam automaticamente alterações locais posteriores. As tabelas numeradas abaixo foram escritas sem consulta às contas externas; a seção "Atualização após publicação e uso real" registra a conferência histórica em produção. A revisão do código ao final deste arquivo registra lacunas locais encontradas depois e prevalece nos pontos correspondentes. Os registros históricos da Meta podem estar desatualizados.

## 1. Mecanismo de pesquisa

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| A busca gratuita pode sofrer bloqueios, limites ou indisponibilidade; várias fontes compartilham o mesmo provedor. | Repetir consultas de forma limitada, explicar falhas, preservar resultados e usar busca alternativa quando configurada. | **Parcial.** Retentativas, avisos e alternativa Brave existem; a alternativa depende de chave e validação real. |
| Dependência excessiva da busca por palavras para descobrir negócios. | Partir também de cadastro oficial e perfis de agendamento antes de procurar nomes na web. | **Sim, com cobertura limitada.** Há extratos de barbearias/pet shops de Osasco e listagem Booksy para barbearias de Osasco. |
| O cadastro oficial não cobre todos os comércios nem comprova que continuam funcionando. | Complementar o extrato com fontes públicas recentes, atualizar a base e manter os dados como sugestões. | **Parcial.** Complementação e workflow mensal existem; cobertura e funcionamento atual exigem conferência. |
| O último registro de consulta direta ao Maps apresentou HTTP 403. | Corrigir a autorização/configuração da conta Google e testar uma consulta real. | **Parcial.** Conector implementado; o acesso real não foi revalidado nesta revisão. |
| Instagram e Facebook podem mostrar apenas trechos indexados ou exigir login. | Ler páginas públicas quando disponíveis, registrar a limitação e usar API oficial quando houver acesso autorizado. | **Parcial.** Busca/leitura pública e adaptador de perfil comercial do Instagram existem; leitura integral e acesso real não estão garantidos. |
| Homônimos e unidades diferentes podem ser confundidos. | Comparar nome, cidade, endereço, CNPJ e Place ID; impedir fusão diante de identificadores conflitantes. | **Sim.** Identidade conservadora e proteção contra fusão de unidades estão implementadas. |
| Uma pesquisa incompleta pode ser interpretada como prova de ausência de site. | Usar quatro estados: site identificado, possível site, nenhum site identificado e inconclusivo; importar somente resultados elegíveis. | **Sim.** Filtro implementado; “nenhum site identificado” continua sendo uma conclusão limitada à pesquisa. |
| Um site pode usar domínio diferente do nome do comércio ou estar temporariamente inacessível. | Considerar identidade encontrada na página e preservar possíveis sites diante de timeout/DNS; conferir domínios prováveis. | **Parcial.** Existem proteções, mas a sondagem direta pode falhar e ainda resultar em nenhum site identificado; ver R03 na revisão do código. |
| Consultas repetidas aumentam tempo e consumo. | Triar antes de enriquecer, reutilizar cache, alternar bairros, limitar consultas e retomar trabalhos pendentes. | **Sim.** Mecanismos presentes; os ganhos em uma amostra real comparável ainda precisam ser medidos. |
| Padrões fixos não conseguem extrair todos os dados de textos variados. | Usar extração opcional por modelo somente quando faltarem dados essenciais, preservando origem e conferência. | **Parcial.** Adaptador implementado e testado com respostas simuladas; depende de chave, acesso e avaliação real. |
| Ainda não há medida confiável da precisão da pesquisa. | Conferir uma amostra rotulada de negócios e medir erros de identidade e de ausência de site. | **Parcial.** Há funil e retorno do operador por fonte; a amostra ampliada e a precisão real não foram validadas. |

## 2. Qualificação e qualidade das informações

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| Sugestões automáticas podem estar erradas. | Separar sugestões de fatos confirmados e bloquear geração comercial sem informações essenciais confiáveis. | **Sim.** Diagnósticos, pendências e confirmação estão implementados. |
| Endereços, telefones e horários podem divergir entre fontes. | Normalizar valores, mostrar conflitos e permitir conferir informações corroboradas em conjunto. | **Sim.** Comparação e confirmação pelo operador existem; concordância não prova que as fontes são independentes. |
| Informações estruturadas podem sair pouco legíveis ou misturar dados de negócios vizinhos. | Priorizar dados estruturados vinculados ao negócio, limpar endereços e formatar horários/serviços. | **Sim, no código local.** Há tratamento e testes específicos; isso não elimina todos os erros possíveis. |
| A situação do site pode mudar depois da pesquisa. | Dar validade à evidência e exigir nova conferência quando vencer. | **Sim.** Evidência recente de pesquisa v2 pode atender à checagem de presença digital; resultados vencidos ou possíveis sites não liberam a prévia. |
| O ranking pode ser confundido com previsão de compra. | Usar sinais observáveis para priorizar revisão e medir vendas antes de criar previsão comercial. | **Parcial.** Sinais e prioridade existem; previsão de conversão/capacidade de pagamento não existe. |

## 3. Identidade visual: cores, logo e fotos

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| A pesquisa encontra referências de imagens, mas não entrega um kit pronto para o criador. | Estruturar referências com origem, tipo, vínculo com a unidade, dimensões e situação de uso. | **Parcial.** Pesquisa guarda URLs/origem sem download; upload acrescenta dimensões e evidências. Referências não entram automaticamente no kit ativo. |
| As cores principais do comércio não são coletadas/aplicadas. | Extrair sugestões de logo/arte oficial, registrar a origem e transformar a seleção em cores do site com contraste legível. | **Parcial.** Upload sugere paleta legível e o site aplica cores confirmadas; identificação automática de cores oficiais não existe. |
| Não há seleção de logo, capa e galeria. | Permitir selecionar um logo e até seis fotos adequadas, com enquadramento, ordem e texto alternativo. | **Parcial.** Painel seleciona logo, capa e até seis fotos com texto alternativo; capa exige 800 × 450 px. Fotos seguem a ordem de cadastro; reordenação e recorte manuais ainda faltam. |
| Imagens podem pertencer a outro negócio ou não ter uso autorizado. | Conferir identidade, origem e autorização separadamente antes de ativar cada arquivo no site. | **Sim no código local.** Seleção exige evidência de identidade e autorização por imagem; a conferência humana da veracidade continua necessária. |
| Não há envio de fotos próprias pelo operador/cliente. | Criar upload autenticado no painel e no portal, com limites e registro de autorização. | **Parcial.** Upload administrativo autenticado existe; envio pelo cliente no portal ainda falta. |
| Fotos grandes, corrompidas ou duplicadas podem prejudicar desempenho e segurança. | Validar formato/dimensões/tamanho, corrigir orientação, remover metadados, gerar versões menores e deduplicar por hash. | **Sim no código local.** JPEG/PNG/WebP estáticos, 3 MB por upload, 20 milhões de pixels, WebP até 1920 px e hash; a seleção otimizada soma no máximo 3,5 MB. |
| Referências externas podem expirar ou mudar após a aprovação. | Guardar arquivos permitidos em armazenamento controlado e vincular versões imutáveis à prévia e ao pedido. | **Parcial.** Arquivos privados locais, token de prévia e manifesto congelado no pedido/ZIP existem; Blob privado na nuvem ainda depende de configuração e validação. |
| A falta de fotos pode produzir espaços vazios ou imagens genéricas enganosas. | Preservar composição sem imagens e inserir apenas material adequado e confirmado. | **Sim no código local.** Os três layouts renderizam sem fotos e só usam seleção autorizada. |

## 4. Criação de prévias e sites

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| Geração livre pode inventar informações ou tornar o resultado imprevisível. | Gerar HTML determinístico a partir de fatos confirmados, com validação e proteção do conteúdo inserido. | **Sim.** A geração atual segue essa regra. |
| Pouca diferenciação visual entre negócios. | Manter três layouts como base e adaptar cores, fotos, logo e composição ao material real da unidade. | **Parcial.** Os três layouts aceitam kit visual confirmado; recorte e composição livres ainda faltam. |
| Os textos de apresentação e seções são pouco personalizados. | Compor apresentação específica com fatos confirmados e permitir revisão, sem inventar história, equipe ou diferenciais. | **Parcial.** Nome, endereço e serviços vêm dos fatos; a apresentação continua baseada em textos fixos. |
| O site apresenta informações, mas oferece poucos caminhos diretos para conversão. | Adicionar botões de contato, WhatsApp, agendamento e rotas somente com destinos confirmados. | **Parcial.** O renderer local passou a aceitar agendamento, WhatsApp, e-mail, redes e mapa; a integração e as composições novas precisam de validação própria. |
| O criador continua voltado ao piloto de barbearias. | Adaptar qualificação, conteúdo e layouts para cada novo segmento antes de ampliar a venda. | **Parcial.** Há novas famílias visuais locais por segmento, mas `qualification.evaluate` ainda bloqueia segmentos fora de barbearias e cidades fora de Osasco. |
| Alterações podem deixar uma aprovação antiga valendo para um site novo. | Controlar versão do conteúdo e exigir nova prévia/aprovação quando houver mudança efetiva. | **Sim no código local.** Mudança de paleta ou seleção ativa incrementa a versão e exige nova aprovação. |
| Não há editor livre de páginas e seções. | Permitir inicialmente ajustes simples de layout, conteúdo e seleção visual; ampliar edição apenas se a oferta exigir. | **Parcial.** Troca de layout, dados, paleta e imagens existe; editor livre e recorte manual não. |
| Testes dos layouts atuais não garantem qualidade de sites futuros com fotos. | Validar cada composição nova em computador/celular, com carregamento de imagens, enquadramento, links, foco e contraste. | **Parcial.** A auditoria do kit visual passou com fixtures sintéticas nos três layouts; piloto real e composições adicionadas posteriormente ainda precisam de validação. |

## 5. Captação e entrada de clientes

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| Encontrar telefone público não significa conseguir iniciar uma venda automaticamente. | Criar um caminho de entrada pelo formulário e por conversas iniciadas pelo interessado; registrar autorização. | **Sim para o fluxo de entrada.** Formulário, portal e registro de consentimento existem; geração de interessados ainda depende de captação. |
| Não há uma fonte comprovada e recorrente de interessados. | Definir e testar um canal de divulgação, com oferta clara e medição de visitas, cadastros e vendas. | **Não como operação validada.** Ter o formulário disponível não comprova aquisição de clientes. |
| Declarações no formulário não comprovam identidade e telefone. | Validar pelo WhatsApp recebido ou permitir confirmação assistida com evidência registrada pelo operador. | **Sim, no código local.** A alternativa manual existe e exige intervenção humana. |
| Preços e condições aparecem em registros distintos. | Conciliar proposta, valores do painel, manutenção, revisões, suporte e termos antes de aprovar a oferta. | **Parcial.** Configuração e aprovação existem; decisão comercial final depende do responsável. |
| O objetivo original de abordar automaticamente os negócios encontrados ainda não está conectado. | Definir a estratégia de captação e, se adotado, implementar início de conversa por templates com os requisitos do canal. | **Não para prospecção automática de saída.** O fluxo atual atende conversas iniciadas pelo cliente. |

## 6. WhatsApp e atendimento comercial

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| O conector existir não comprova funcionamento da conta real. | Conectar conta/número, configurar webhook e validar recebimento, resposta e status de entrega de ponta a ponta. | **Parcial.** Adaptador e verificações existem; homologação comercial real não está comprovada. |
| Há registro histórico de restrição da conta WhatsApp da Nexite, código 131031. | Resolver a verificação/restrição com dados reais e suporte da Meta e repetir o teste do canal. | **Não comprovada.** A memória de atendimento de 7 de outubro registra a restrição ainda ativa; o estado não foi consultado novamente. Token permanente não comprova liberação da conta. |
| O atendimento entende apenas assuntos e frases previstos. | Manter respostas fixas para o fluxo básico e encaminhar dúvidas desconhecidas ao humano; avaliar atendimento livre apenas se necessário. | **Sim para regras e encaminhamento. Não para atendimento livre por IA.** |
| Não há início de conversa por templates nem acompanhamento irrestrito fora da janela. | Implementar templates aprovados, regras de elegibilidade e acompanhamento com limites e cancelamento. | **Não.** O atendimento atual depende da janela iniciada pelo cliente. |
| Repetições e revogação podem causar mensagens indevidas. | Deduplicar eventos, aplicar limites, interromper contato revogado e revisar execuções de resultado incerto. | **Parcial.** Proteções existem, mas foram reproduzidas falhas com várias mensagens pendentes e telefone associado a dois negócios; ver V01 e V05. |
| Um encaminhamento pode ficar parado sem atendimento. | Definir responsável, prazo e rotina de acompanhamento das exceções. | **Parcial.** Conversas e exceções ficam no painel; atendimento efetivo depende da operação. |

## 7. Pagamentos e receita

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| Checkout e confirmação de pagamento não foram comprovados na conta real. | Configurar Mercado Pago e executar o roteiro oficial e um pagamento controlado de ponta a ponta. | **Parcial.** Adaptador implementado; homologação real pendente nos registros. |
| Um comprovante ou redirecionamento pode ser tratado indevidamente como pagamento. | Consultar o provedor e conferir pedido, valor, moeda e recebedor antes da entrega. | **Sim.** Validação autoritativa e pedido com valores imutáveis existem. |
| Valores inválidos podem impedir a cobrança. | Validar precisão de centavos, limites e valores finitos antes de salvar a configuração. | **Sim.** Implantação deve ser positiva; mensalidade zero é permitida. |
| Mensalidade informada não gera cobrança recorrente automática. | Implementar assinatura, renovação, tratamento de falhas e inadimplência, se a oferta incluir recorrência. | **Não.** O fluxo atual vende a implantação; informar mensalidade não ativa uma assinatura. |
| Cancelamentos, reembolsos e revisões extras exigem tratamento operacional. | Definir condições, registrar decisões e integrar estornos/cobranças adicionais quando fizerem parte da oferta. | **Parcial.** Há encaminhamento humano; operação financeira completa desses casos não está automatizada. |
| Receita bruta não mostra lucro. | Medir custos de pesquisa, criação, hospedagem, taxas, suporte e aquisição por venda concluída. | **Não de forma completa.** Rentabilidade real ainda precisa ser apurada. |

## 8. Entrega, domínio e pós-venda

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| A entrega pode divergir da versão aprovada. | Congelar o conteúdo aprovado no pedido e liberar somente após pagamento confirmado. | **Sim no código local.** Pedido congela HTML e manifesto dos arquivos ativos; publicação confere disponibilidade das imagens. |
| É necessário entregar um arquivo utilizável fora do sistema. | Exportar HTML e ZIP da versão correta, incluindo todos os arquivos utilizados. | **Sim no código local.** ZIP inclui HTML, WebP selecionados e manifesto; entrega real com imagens ainda não foi homologada. |
| Cada cliente pode precisar de domínio próprio e hospedagem. | Provisionar publicação, vincular domínio/DNS e acompanhar HTTPS e disponibilidade por cliente. | **Não para provisionamento automático.** A entrega atual usa o próprio servidor e arquivos exportados. |
| Manutenção após a venda ainda depende de pessoas. | Definir suporte, revisões, renovação e responsabilidade pela publicação; automatizar somente o escopo contratado. | **Parcial.** Correções e revisão existem no fluxo; pós-venda completo e renovação não estão automatizados. |

## 9. Automação, infraestrutura e segurança

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| Processos podem parar e perder o progresso. | Persistir fila, checkpoints, cancelamento, retomada e conciliação de ações incertas. | **Sim.** Mecanismos presentes no fluxo. |
| Agendamento configurado pode não executar na hospedagem. | Usar chamadas agendadas, controlar concorrência e conferir execuções reais e atrasos. | **Parcial.** Workflow horário e quatro chamadas diárias estão configurados; regularidade atual não foi revalidada. |
| Código/documentos poderiam ser servidos como arquivos públicos. | Restringir a saída estática a `public/` e servir o painel pelas rotas da aplicação. | **Sim, na configuração local.** A publicação desta revisão ainda precisa ser conferida na hospedagem. |
| Credenciais e dados podem ficar expostos ou ser acessados indevidamente. | Manter segredos privados, exigir autenticação remota e proteger origem, formulários, tokens e leitura de URLs. | **Sim para as proteções existentes.** Isso não substitui revisão de segurança contínua. |
| Uma falha pode causar perda de dados sem recuperação comprovada. | Manter backups, cópia externa e testes periódicos de restauração. | **Parcial.** Ferramentas e backup local existem; estratégia externa e exercício recorrente precisam ser concluídos. |
| Histórico e dados podem crescer sem uma política clara. | Definir retenção, exclusão, recuperação e limites de armazenamento. | **Parcial.** Há limite para pesquisas concluídas guardadas; política completa de dados ainda falta. |
| A operação pode falhar sem aviso rápido. | Monitorar erros, filas bloqueadas, atrasos, disponibilidade e consumo, com alertas acionáveis. | **Parcial.** Painel resume tarefas, pesquisas atrasadas e entregas pendentes; alertas externos e consumo completo ainda faltam. |

## 10. Validação do objetivo de vender automaticamente

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| Uma simulação aprovada pode ser confundida com venda real. | Separar testes sintéticos de homologação de contas e de resultados comerciais reais. | **Sim para a separação.** Há simulação isolada e registros de validação; venda real automatizada não está comprovada. |
| Pesquisa, criação e atendimento podem funcionar isoladamente sem concluir uma venda. | Executar piloto acompanhado: entrada, validação, prévia, aprovação, cobrança, confirmação e entrega. | **Parcial.** A cadeia básica está conectada em código; piloto real completo permanece pendente. |
| Não há base para afirmar conversão, margem ou qualidade em escala. | Medir precisão dos leads, tempo/custo por prévia, aprovação, pagamento, entrega e solicitações de suporte. | **Parcial.** Há eventos e funil da pesquisa; medição comercial completa ainda falta. |
| Um percentual único pode esconder os bloqueios mais importantes. | Acompanhar conclusão por área e só declarar operação completa após um ciclo real estável e conferido. | **Não há percentual validado.** Esta tabela acompanha entregas e pendências sem estimar progresso artificialmente. |

## Ordem sugerida para resolver as pendências

1. **Destravar e comprovar a venda real:** decidir oferta e captação, resolver o canal WhatsApp, homologar pagamentos e confirmar o agendamento na hospedagem. Executar o primeiro ciclo acompanhado com HTML/ZIP e layouts atuais, se esse escopo for aceito na oferta; se fotos forem essenciais à oferta, concluir o kit mínimo antes da venda.
2. **Melhorar o produto vendido:** validar o kit visual com material real, configurar armazenamento privado na nuvem, concluir upload pelo cliente e melhorar os caminhos de contato conforme o retorno do piloto.
3. **Comprovar repetição e autonomia:** repetir o ciclo com limites definidos, conferir a entrega e registrar custos, falhas, conversão e intervenções humanas.
4. **Ampliar somente após evidência:** automatizar domínio/hospedagem, recorrência e novos segmentos conforme a oferta e os resultados.

## Arquivos usados como referência

- [README](../README.md): escopo e funcionamento geral.
- [Pesquisa](PESQUISA.md): fontes, filtros, limites e resultados históricos.
- [Estado da implementação](STATUS-IMPLEMENTACAO.md): entregas e pendências.
- [Plano de prévias visuais](PLANO-PREVIAS-VISUAIS.md): incremento local e etapas restantes de cores, imagens, armazenamento e exportação.
- [Validação](VALIDACAO.md): evidências e limites dos testes registrados.
- Código local: `discovery.py`, `research_quality.py`, `qualification.py`, `site_factory.py`, `commerce.py`, `sales_assistant.py`, `server.py`, `research_schedule.py` e configurações de publicação.

Atualize este arquivo quando uma solução for implementada ou homologada. Registrar a evidência evita marcar como concluído algo que apenas foi planejado ou configurado.

## Levantamento ampliado — soluções propostas para os 83 pontos

Esta seção substitui a lista isolada de problemas por tabelas com os mesmos 83 pontos, suas soluções propostas e o estado atual. As dez tabelas originais acima foram preservadas. **Planejamento não equivale a implementação:** nenhuma funcionalidade foi criada ou ativada nesta atualização.

Critério de eficiência: reaproveitar o código atual, reduzir trabalho e custo por venda, resolver bloqueios reais antes de ampliar volume e validar resultados observáveis. Os estados abaixo se referem à solução da linha, incluindo o que ainda falta.

### 1. Pesquisa de negócios

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| Dependência de provedores gratuitos sujeitos a bloqueios. | Reaproveitar cache, intervalo compartilhado e retentativas; acrescentar pausa crescente por falha e usar a alternativa paga apenas com teto de gasto. Medir custo por oportunidade aproveitável antes de aumentar volume. | **Parcial.** Cache, limites, retentativas e adaptador alternativo existem; pausa adaptativa e orçamento financeiro integrado faltam. |
| Várias fontes compartilham a mesma busca, reduzindo a independência dos resultados. | Registrar a origem real da evidência e agrupar conteúdo repetido. Priorizar cadastro, perfil próprio lido e confirmação do responsável; não contar buscas em plataformas diferentes como provas independentes por padrão. | **Parcial.** Fontes e comparação existem; independência e agrupamento de conteúdo copiado não estão implementados. |
| Cobertura limitada de cidades e segmentos. | Concluir primeiro o piloto de barbearias de Osasco; depois adicionar uma cidade ou segmento por vez, reaproveitando filtros, extratos e fila. Só ampliar após conferir uma amostra da nova cobertura. | **Parcial.** Cidade/segmento são configuráveis e há dois extratos; expansão comercial completa ainda falta. |
| Cadastros oficiais podem estar desatualizados ou omitir pequenos negócios. | Guardar a data da base e da evidência de cada campo; usar o cadastro como ponto de partida e exigir sinal recente ou confirmação do responsável antes de apresentar dados como atuais. | **Parcial.** Origem, datas e sugestões existem; atualização por campo e verificação de atividade ainda não são completas. |
| Risco de confundir homônimos, filiais e estabelecimentos que mudaram de endereço. | Manter os bloqueios existentes para CNPJ, Place ID e endereço conflitantes; reunir as divergências em uma única pendência de unidade, sem fusão automática quando faltar vínculo suficiente. | **Parcial.** Comparação e bloqueios existem; revisão unificada das divergências pode ser simplificada no painel. |
| Sites com nomes diferentes, subdomínios ou páginas pouco indexadas podem passar despercebidos. | Reutilizar as duas verificações de site, os links de perfis e a leitura de páginas; preservar vínculo possível mesmo com domínio diferente. Conferir manualmente os casos ambíguos da amostra, sem adicionar buscas infinitas. | **Sim para os mecanismos básicos.** A cobertura real ainda precisa de avaliação. |
| Perfis privados ou páginas que exigem login limitam a pesquisa. | Preservar referências acessíveis e marcar o que não foi lido; solicitar confirmação ou material ao interessado pelo portal quando necessário. Não tornar login/scraping de perfis privados uma dependência do produto. | **Parcial.** Avisos e referências existem; coleta complementar de material pelo portal falta. |
| Falta de uma medida comprovada da precisão dos resultados. | Rotular inicialmente 30 negócios com identidade, unidade e situação do site, incluindo excluídos e inconclusivos. Separar acerto, falsa inclusão e falsa exclusão; repetir a avaliação após mudanças relevantes. | **Não.** A amostra ampliada conferida e suas métricas ainda não foram concluídas. |
| Possibilidade de gastar muitas consultas em negócios com pouca chance de compra. | Fazer triagem barata de identidade e site antes do enriquecimento; aplicar os limites existentes por negócio e adiar kit visual pesado até haver oportunidade qualificada ou interesse registrado. Medir consultas desperdiçadas. | **Parcial.** Triagem e limites existem; custo por etapa e priorização por interesse ainda faltam. |

### 2. Qualificação e informações

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| Informações iguais em vários diretórios podem ter sido copiadas da mesma fonte. | Comparar trechos e origem dos dados para reconhecer cópias; tratar concordância como auxílio à revisão e dar mais peso à fonte própria ou à confirmação do responsável, sem confirmação automática por número de domínios. | **Parcial.** Concordância e confirmação assistida existem; detecção de cópias ainda falta. |
| Dados publicados podem estar antigos mesmo quando a página foi acessada recentemente. | Separar data de acesso de data da informação. Revalidar contato, horário e serviços antes da proposta; manter validade específica para a checagem de site e não atualizar a antiguidade do dado só porque foi relido. | **Parcial.** Datas e validade da checagem de site existem; política de atualização por campo falta. |
| Confirmações manuais podem ser feitas sem conferência suficiente. | Mostrar valor e fonte juntos na confirmação, destacar divergências e registrar quem confirmou e quando. Reservar confirmação em conjunto aos valores equivalentes, sem esconder conflitos. | **Parcial.** Fontes, confirmação agrupada e eventos existem; revisão da experiência e registro explícito do responsável precisam ser conferidos/ampliados. |
| Ausência de site não comprova interesse em contratar um. | Separar qualificação técnica de interesse comercial. Registrar interessado, sem interesse, já atendido e momento futuro; gerar proposta completa após sinal real de interesse, sem inferi-lo da ausência de site. | **Não.** Gestão explícita de interesse comercial ainda precisa ser conectada ao fluxo. |
| Popularidade e avaliações não comprovam capacidade de pagamento. | Manter sinais públicos como ordenação de revisão; registrar respostas e vendas para avaliar quais sinais ajudam de verdade. Não criar previsão de renda ou modelo de compra sem dados rotulados suficientes. | **Parcial.** Sinais existem; avaliação comercial por resultado ainda falta. |
| O negócio pode já estar contratando outro fornecedor. | Incluir uma pergunta curta sobre site em criação ou fornecedor já contratado na entrada do cliente. Guardar a declaração e interromper a proposta de primeiro site se ela deixar de fazer sentido. | **Não.** Declaração sobre fornecedor em contratação não faz parte do fluxo documentado. |
| Dificuldade para identificar quem realmente decide a compra. | Pedir ao interessado nome e papel no negócio e confirmação de que pode aprovar a contratação; vincular essa pessoa à aprovação. Conferência humana apenas quando houver dúvida, sem pesquisar dados pessoais desnecessários. | **Parcial.** Pessoa e aprovação são registradas; papel e poder de aprovação ainda não são verificados de forma completa. |

### 3. Cores, logo e fotos

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| O kit visual ainda não está implementado. | Adicionar um único kit visual ao JSON do cadastro, com referências estruturadas, origem, situação de uso e seleção. Reutilizar a pesquisa e a fila existentes, sem criar outro banco ou uma segunda fila. | **Sim no código local.** Contrato, seleção, pesquisa e renderer compartilham o cadastro; nuvem ainda exige Blob configurado. |
| As cores predominantes de uma foto podem não representar a marca. | Extrair poucas cores de uma miniatura do logo ou arte oficial; apresentar a sugestão e aplicar tokens validados com contraste legível. Manter a paleta padrão quando a identidade não estiver confirmada. | **Parcial.** Paleta sugerida e contraste existem; só cores confirmadas entram no site. Reconhecimento de cor oficial não existe. |
| Fotos podem pertencer a outra unidade ou a outro estabelecimento. | Permitir escolher um logo, uma capa e até seis fotos numa área simples, com ordenar, remover e ajustar enquadramento. Selecionar automaticamente só candidatos adequados, mantendo aprovação da seleção. | **Parcial.** Seleção na ordem de cadastro e evidências obrigatórias existem; reordenação, recorte manual e seleção automática ainda faltam. |
| Logos podem estar pequenos, distorcidos ou com fundo inadequado. | Vincular cada imagem ao cadastro da unidade e à página de origem; bloquear seleção entre negócios e pedir confirmação quando houver dúvida de filial, fachada ou equipe. | **Parcial.** IDs/rotas vinculam o arquivo ao cadastro e exigem evidência; avaliação visual de qualidade do logo ainda é humana. |
| Imagens públicas podem não ter autorização de uso. | Priorizar arquivos fornecidos pelo responsável e materiais com uso autorizado registrado. Guardar a evidência de uso separada da identidade; referência pública sozinha não libera inclusão na entrega. | **Sim no código local.** Seleção ativa exige autorização e evidência separada da identidade; referências pesquisadas ficam pendentes. |
| Fotos podem ter baixa resolução, filtros excessivos ou marcas d’água. | Validar dimensões, formato real e qualidade mínima antes da seleção; corrigir orientação, gerar versões menores e impedir uso de foto pequena como capa. Arquivo inadequado vira pendência, não imagem ampliada artificialmente. | **Parcial.** Formato, dimensões e capa mínima de 800 × 450 px são validados; filtros e marcas d’água exigem revisão humana. |
| Falta de material visual suficiente para uma apresentação profissional. | Usar os layouts atuais sem fotos quando não houver material suficiente; pedir somente os arquivos essenciais ao interessado. Não gerar imagens que finjam mostrar a equipe, fachada ou serviços reais. | **Parcial.** Fallback sem fotos e upload administrativo existem; solicitação/upload pelo cliente no portal ainda falta. |
| URLs externas podem expirar ou ter seu conteúdo substituído. | Processar apenas arquivos cujo tratamento seja permitido; guardar versões imutáveis por hash e congelar a seleção aprovada no pedido. Referências externas sem garantia de uso permanecem fora do ZIP final. | **Parcial.** Hash e manifesto congelado entram no pedido/ZIP; armazenamento Blob na nuvem ainda não foi configurado/validado. |

### 4. Criação de prévias e sites

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| Apenas três layouts disponíveis. | Aproveitar os três layouts e variar componentes, tipografia e composição conforme os dados e fotos disponíveis. Criar um novo layout somente quando os atuais não atenderem um caso real do piloto. | **Parcial.** Os três layouts já recebem o kit; composição mais flexível depende do piloto. |
| Cores fixas e ausência de fotos personalizadas. | Integrar o mesmo kit visual aos três layouts, com tokens de cor, logo, capa e galeria opcionais. Processar os arquivos antes da renderização para manter a abertura da prévia rápida. | **Sim no código local.** Paleta confirmada, logo, capa e galeria opcionais estão integrados; material real ainda precisa de auditoria visual. |
| Textos de apresentação pouco específicos. | Montar apresentação curta com serviços, localização e diferenciais confirmados. Usar composição de texto por regras primeiro; extração por modelo pode ajudar a pesquisa, sem inventar conteúdo comercial. | **Parcial.** Fatos confirmados alimentam o site; apresentação específica ainda é limitada. |
| Risco de os sites parecerem muito semelhantes entre si. | Variar apenas elementos que correspondam ao negócio: ordem dos serviços, destaque principal, fotos e chamada de ação. Evitar variação aleatória que aumenta manutenção sem melhorar a proposta. | **Parcial.** Kit e layout variam; ordem de serviços e organização personalizada ainda faltam. |
| Poucos caminhos diretos para contato e agendamento. | Adicionar uma chamada principal de contato/agendamento e rotas, apenas com destinos confirmados; reutilizar o telefone existente. Não transformar qualquer telefone automaticamente em WhatsApp válido. | **Parcial.** Chamada para ligar usa telefone confirmado; agenda externa, WhatsApp e rotas ainda faltam. |
| Fluxo de criação ainda concentrado em barbearias. | Manter barbearias como primeiro produto completo; depois extrair os textos e seções específicos para configuração de um segundo segmento. Reutilizar o renderer, sem duplicar a aplicação. | **Não para expansão completa.** a pesquisa já cobre outro segmento, mas qualificação e criação permanecem no piloto. |
| Falta de edição visual simples de seções, imagens e enquadramento. | Criar controles simples para texto confirmado, ordem das seções, cores e seleção de imagens. Reutilizar o formulário atual e o versionamento; adiar editor de arrastar e soltar. | **Parcial.** Paleta e seleção de imagens existem; reordenação manual de fotos/seções e recorte ainda faltam. |
| Qualidade técnica não garante que o proprietário goste do resultado. | Coletar preferência de estilo com poucas escolhas e usar o portal para aprovação da prévia. Registrar o motivo da rejeição e ajustar a composição, sem tentar prever gosto apenas pelo segmento. | **Parcial.** Portal e aprovação existem; preferências e motivos de rejeição estruturados ainda faltam. |
| Alterações solicitadas podem exigir mais trabalho do que o preço comporta. | Definir quantidade e tipo de revisões incluídas na oferta; agrupar solicitações e manter histórico por versão. Alterações fora do escopo exigem decisão explícita antes de novo trabalho. | **Parcial.** Correções/versionamento existem; escopo comercial e controle de revisões extras ainda faltam. |

### 5. Captação e entrada de clientes

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| Não existe um canal comprovado de aquisição recorrente. | Testar um único canal de divulgação autorizado por vez, levando ao formulário ou à conversa iniciada pelo interessado. Registrar origem, custo e vendas; só aumentar investimento depois de comprovar retorno. | **Não como aquisição validada.** formulário existe; canal e resultado comercial ainda precisam de piloto. |
| Encontrar um telefone não garante acesso ao proprietário. | Identificar o responsável no próprio atendimento e permitir que o contato encaminhe o convite ao decisor. Não enviar propostas automaticamente para qualquer número encontrado na pesquisa. | **Parcial.** Entrada e pessoa de contato existem; identificação comercial do decisor ainda falta. |
| A proposta pode chegar em um momento sem interesse ou orçamento. | Perguntar interesse e prazo, permitir recusa e registrar quando faz sentido retomar. Não programar insistência por ausência de resposta nem reenviar indefinidamente. | **Parcial.** Revogação existe; interesse e prazo de retomada ainda não têm fluxo completo. |
| Uma abordagem automática pode parecer genérica ou suspeita. | Usar identidade clara da Nexite e uma proposta curta com fatos conferidos, preço/escopo e prévia identificada. Personalizar poucas informações relevantes, sem linguagem que finja relacionamento anterior. | **Parcial.** Proposta e demonstração existem; abordagem de aquisição ainda precisa ser validada. |
| O cliente pode não compreender o benefício de ter um site. | Apresentar o uso concreto do site: encontrar serviços, endereço e contato. Demonstrar esse caminho na prévia; não prometer posição no Google ou aumento de vendas sem evidência. | **Parcial.** Serviços/endereço existem; ações de conversão e mensagem comercial ainda precisam melhorar. |
| A Nexite ainda pode ter pouca prova social para transmitir confiança. | Começar com exemplos claramente fictícios e, após entregas reais autorizadas, registrar portfólio e depoimentos autênticos. Não inventar clientes, avaliações ou resultados. | **Parcial.** Exemplos fictícios identificados existem; prova social real ainda precisa ser construída. |
| Cadastros recebidos podem ser incompletos, falsos ou duplicados. | Reutilizar validação de campos e controles de requisição; conferir duplicidade por contato e negócio antes de abrir novo atendimento. Suspeitas ficam para revisão, sem apagar ou fundir cadastros automaticamente. | **Parcial.** Validação e deduplicação de pesquisa existem; revisão específica da entrada comercial precisa ser completada. |
| O objetivo original de abordar automaticamente os negócios encontrados ainda não está conectado. | Conectar descoberta a uma proposta elegível e à aquisição de interessados com permissão registrada. Adicionar saída por template aprovado somente após validar o canal e os requisitos de contato; a lista pesquisada não é lista de envio liberada. | **Não para saída automática.** entrada já existe; aquisição e templates ainda faltam. |

### 6. WhatsApp e atendimento

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| Funcionamento comercial do canal real ainda não comprovado. | Homologar o adaptador existente com um participante controlado: receber mensagem, responder, acompanhar entrega e revogar contato. Só habilitar operação real após registrar todos os resultados. | **Parcial.** Adaptador e testes simulados existem; homologação real não está comprovada. |
| Dependência de permissões, disponibilidade e situação da conta externa. | Conferir conta e credenciais sem expor segredos; interromper envios em restrição de conta e mostrar a pendência ao operador. Preservar pedidos no portal e retomar somente após confirmar o canal. | **Parcial.** Estados/pendências existem; diagnóstico operacional e recuperação real ainda precisam ser validados. |
| Atendimento limitado a intenções e respostas previstas. | Ampliar primeiro as intenções realmente observadas e usar o estado do pedido como contexto. Considerar modelo apenas para interpretar casos frequentes que as regras não cobrem, mantendo preço, cobrança e aprovação sob regras fixas. | **Parcial.** Regras e contexto existem; avaliação de cobertura e interpretação ampliada ainda faltam. |
| Mensagens ambíguas podem receber respostas inadequadas. | Quando houver dúvida, fazer uma pergunta curta de esclarecimento; após repetição sem resolução, encaminhar ao humano. Não executar mudança comercial com base em interpretação incerta. | **Parcial.** Encaminhamento existe; esclarecimento com controle de tentativas ainda falta. |
| Dificuldade para negociar objeções específicas. | Criar respostas curtas para objeções reais do piloto usando apenas escopo, preço e fatos aprovados. Desconto e exceção ficam para decisão humana até existir política comercial explícita. | **Parcial.** Respostas básicas existem; repertório de objeções e política de negociação ainda faltam. |
| Ausência de início de conversa por templates no fluxo atual. | Implementar poucos templates para casos necessários, verificar aprovação e permissão antes do envio e medir bloqueios/custo. Adiar campanhas amplas até comprovar a venda pelo fluxo de entrada. | **Não.** Envio por templates ainda não implementado. Ver referência WhatsApp abaixo. |
| Limitação para acompanhar clientes fora da janela de atendimento. | Reutilizar o horário da última mensagem do cliente e bloquear texto livre fora da janela. Para acompanhamento posterior, usar template aprovado e permissão aplicável; caso contrário, deixar a tarefa pendente. | **Parcial.** Proteção de janela existe; acompanhamento por template ainda falta. Ver referência WhatsApp abaixo. |
| Encaminhamentos humanos podem ficar sem resposta. | Definir um responsável e prazo para as exceções; mostrar pendências por idade e avisar somente quando exigirem ação. Implementar o aviso com o canal operacional escolhido, sem criar outro sistema de atendimento. | **Parcial.** Exceções ficam no painel; responsável, prazo e alertas completos ainda faltam. |
| Risco de perda de contexto entre conversa, proposta e alterações solicitadas. | Vincular conversa, versão da oferta, prévia e pedido pelo cadastro existente; mostrar resumo atual antes de responder e invalidar aprovações quando o conteúdo mudar. Não manter cópias divergentes de preço no chat. | **Parcial.** Vínculo e versões existem; resumo operacional e conferência no canal real ainda precisam ser aprimorados/validados. |

### 7. Pagamentos e receita

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| Pagamento real de ponta a ponta ainda não homologado nos registros. | Testar o checkout já implementado nas contas de teste, cobrindo aprovação, pendência e recusa; depois executar pagamento real controlado autorizado e conferir webhook, conciliação e entrega. | **Parcial.** Adaptador e simulação existem; validação na conta real ainda falta. Ver referências Mercado Pago abaixo. |
| Cobrança recorrente não implementada. | Concluir a venda única primeiro; só incluir mensalidade na oferta automatizada quando assinatura e cancelamento estiverem conectados. Reaproveitar pedidos e identificadores do provedor na implementação futura. | **Não para recorrência.** assinatura ainda não implementada. |
| Inadimplência e renovação não automatizadas. | Se houver assinatura contratada, registrar próxima cobrança, falha, aviso e cancelamento por eventos do provedor. Definir previamente o tratamento de inadimplência, sem suspender sites automaticamente por uma notificação isolada. | **Não.** Ciclo de renovação/inadimplência ainda não implementado. |
| Reembolsos e contestações dependem de tratamento operacional. | Manter uma exceção humana para decidir cada caso e, após decisão, executar a operação no provedor com registro do resultado. Automatizar conciliação e evitar estorno repetido antes de automatizar a decisão. | **Parcial.** Encaminhamento existe; execução integrada de estornos e contestações ainda falta. |
| Revisões adicionais podem consumir a margem. | Limitar revisões conforme a oferta aprovada e medir tempo gasto por pedido; solicitar aprovação de serviço adicional antes de executá-lo. Evitar precificação automática sem histórico de esforço. | **Parcial.** Versões existem; limite comercial e medição de esforço ainda faltam. |
| Custos reais por cliente ainda não estão consolidados. | Registrar uso por etapa e custos reais de APIs, taxas, hospedagem e minutos de trabalho. Consolidar por pedido a receita líquida e o custo de aquisição, começando com um relatório simples dos eventos existentes. | **Não de forma completa.** custos e esforço ainda não estão consolidados por venda. |
| O cliente pode aprovar a prévia e abandonar o pagamento. | Mostrar resumo consistente, checkout claro e situação atual no portal. Registrar abandono; acompanhamento exige elegibilidade do canal e não deve criar cobranças duplicadas. | **Parcial.** Portal, pedido e checkout existem; abandono e recuperação ainda não têm fluxo completo. |
| Valores e condições precisam estar consistentes em todos os pontos da venda. | Usar o snapshot do pedido/oferta como única origem para preço e condições em portal, mensagem e cobrança. Reutilizar a validação de centavos e rejeitar pagamento incompatível com o pedido. | **Parcial.** Pedido e pagamento preservam valores, mas o portal também mostra o preço atual da configuração; ver V06. |

### 8. Entrega, domínio e pós-venda

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| Domínio e hospedagem por cliente não são provisionados automaticamente. | Validar primeiro a entrega pelo servidor atual e o ZIP. Depois conectar uma única hospedagem para publicação por cliente, com reexecução segura e acompanhamento da situação, sem construir múltiplos provedores de uma vez. | **Parcial.** Entrega atual existe; provisionamento externo automático ainda falta. |
| Dependência do cliente para acesso ao domínio e alterações de DNS. | Manter o domínio sob titularidade do cliente e fornecer instruções específicas dos registros necessários, com verificação automática da configuração. Integrar alteração automática somente quando houver acesso autorizado. | **Não para domínio por cliente.** fluxo e verificador ainda faltam. |
| ZIP atual ainda não contempla o futuro conjunto de imagens. | Gerar HTML e pasta assets a partir do mesmo manifesto congelado da versão aprovada; testar abertura do pacote sem depender de URLs temporárias. Não montar um segundo site diferente só para exportação. | **Parcial.** HTML, WebP e manifesto estão no ZIP no código local; abertura com material real e nuvem ainda exigem validação. |
| Responsabilidade por manutenção e atualizações pode ficar pouco clara. | Apresentar antes do pagamento o que inclui manutenção, prazo de atendimento e responsabilidade por domínio/hospedagem. Registrar a versão dessas condições no pedido. | **Parcial.** Pedido/termos básicos existem; definição completa e consistente da oferta ainda depende do responsável. |
| Solicitações posteriores podem ultrapassar o escopo contratado. | Separar correção de erro de pedido novo; conferir escopo e registrar aprovação de custo/prazo antes da execução adicional. Manter o site entregue preservado durante uma nova revisão. | **Parcial.** Alterações pós-pedido já exigem revisão; gestão completa de serviços extras ainda falta. |
| Falta de acompanhamento completo da disponibilidade dos sites entregues. | Monitorar periodicamente URLs publicadas, HTTPS e última verificação; alertar apenas falhas persistentes. Reutilizar uma rotina operacional, sem criar monitoramento próprio sofisticado antes de haver sites externos. | **Não.** Monitoramento periódico e alertas persistentes dos sites de clientes ainda faltam. |
| Renovação de domínio e hospedagem pode ser esquecida. | Registrar titular, vencimento e responsável pela renovação; emitir lembrete antecipado e conferir pagamento/renovação na origem. Renovação automática só com contratação e integração explícitas. | **Não.** Gestão de renovação por cliente ainda falta. |
| Encerramento do contrato e transferência do site ainda exigem definição operacional. | Definir no pedido o material transferível e disponibilizar pacote completo e instruções de migração; registrar entrega e preservar dados pelo período definido. Não apagar a publicação antes de confirmar o encerramento. | **Parcial.** Exportação HTML/ZIP existe; transferência e encerramento completos ainda não. |

### 9. Automação, infraestrutura e segurança

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| Agendamento configurado não garante execução regular. | Registrar última execução bem-sucedida e próximo trabalho devido; alertar atraso em relação ao horário esperado. Reaproveitar o controle de concorrência para que uma chamada alternativa não duplique o trabalho. | **Parcial.** Agendamento/concorrência existem; alerta de execução atrasada e regularidade real ainda precisam ser concluídos. |
| Dependência de limites e disponibilidade dos serviços externos. | Manter timeouts e limites por serviço, pausar integrações que falham repetidamente e preservar os resultados já válidos. Só aumentar quotas ou contratar alternativa após medir o gargalo real. | **Parcial.** Metabusca usa espera compartilhada de 5/10/20/30 segundos e preserva resultados; custo por serviço e resposta a todas as falhas externas ainda faltam. |
| Tarefas bloqueadas podem ficar acumuladas. | Classificar cada bloqueio como dado, configuração, serviço ou decisão humana; mostrar próxima ação e idade. Retentar somente falhas transitórias, com teto; não reenfileirar indefinidamente pendências humanas. | **Parcial.** Painel resume causa, idade e próxima ação das pendências; tratamento uniforme e alertas externos ainda faltam. |
| Falta de alertas externos completos para falhas importantes. | Escolher poucos alertas acionáveis: canal bloqueado, pagamento sem conciliação, entrega falha e worker atrasado. Agrupar repetidos e registrar recuperação, com envio ao responsável pelo canal escolhido. | **Não de forma completa.** eventos e painel existem; alertas externos consolidados ainda faltam. |
| Recuperação de incidentes ainda depende de intervenção. | Documentar a recuperação com as ferramentas existentes de backup, restauração e retomada; testar em ambiente isolado. Automatizar somente os passos repetitivos que não sobrescrevem dados válidos. | **Parcial.** Ferramentas existem; exercício completo e recorrente ainda falta. |
| Backup externo e restauração periódica não estão consolidados. | Definir cópia externa privada, retenção e teste de restauração separado do banco ativo. Conferir quais mecanismos já estão disponíveis na hospedagem antes de contratar outro serviço. | **Parcial.** Backup local existe; cópia externa e testes periódicos precisam ser concluídos. |
| Política de retenção e exclusão de dados incompleta. | Separar prazos para cache, pesquisas, cadastros e pedidos; aplicar exclusão por categoria com registro e proteção de entregas ativas. Definir os prazos conforme operação e obrigações aplicáveis antes de automatizar a limpeza. | **Parcial.** Limite de pesquisas existe; política completa e execução por categoria ainda faltam. |
| Diferenças entre código local e versão publicada podem causar comportamento inesperado. | Publicar uma versão identificada, executar os testes relevantes e conferir rotas e um fluxo curto após o deploy. Registrar versão do código/configuração e procedimento de retorno à versão anterior. | **Parcial.** Testes e publicação existem; identificação e checklist automatizado pós-publicação ainda precisam ser consolidados. |
| Aumento de volume pode elevar custos e tempo de processamento. | Medir duração, consultas, uso de banco e custo por negócio; limitar trabalhos simultâneos e volume diário. Ampliar capacidade apenas ao atingir um gargalo medido, reutilizando a fila atual. | **Parcial.** Limites e fila existem; custo completo e medição de capacidade ainda faltam. |

### 10. Validação e gestão do sistema

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| Testes simulados não comprovam uma venda real. | Manter duas evidências separadas: regressões simuladas e homologação/piloto real. Exigir eventos e resultados conferidos para declarar cada integração ou venda funcionando. | **Parcial.** Registros e simulação existem; piloto comercial completo ainda falta. |
| Não há ciclo comercial completo e estável demonstrado. | Executar um pedido acompanhado com oferta definida, cliente autorizado, aprovação, pagamento e entrega; depois repetir sem correções manuais no caminho comum. Registrar toda intervenção e falha. | **Não comprovado.** cadeia em código existe, mas ciclo comercial real estável ainda não foi demonstrado. |
| Precisão da pesquisa ainda não foi medida em amostra suficiente. | Usar a amostra inicial de 30 negócios para diagnosticar erros e ampliá-la antes de concluir desempenho. Manter parte da amostra separada para conferir mudanças, sem ajustar as regras aos mesmos exemplos e anunciar precisão definitiva. | **Não.** Amostra ampliada e avaliação independente ainda pendentes. |
| Conversão entre oportunidade, interesse, aprovação e pagamento ainda é desconhecida. | Registrar origem e passagem por interessado, prévia, aprovação, checkout, pagamento e entrega, com denominadores claros. Separar conversão por canal e período, sem misturar dados sintéticos e reais. | **Parcial.** Eventos/pedidos e funil de pesquisa existem; funil comercial consolidado ainda falta. |
| Tempo de intervenção humana por venda não está medido. | Registrar motivo e duração aproximada de cada intervenção no pedido; acompanhar minutos por venda. Automatizar primeiro as intervenções repetitivas que mais consomem tempo, preservando decisões comerciais delicadas. | **Não.** Esforço humano por venda ainda não é medido de forma consolidada. |
| Margem e custo de suporte ainda não foram comprovados. | Apurar margem por pedido e por período com taxas, aquisição, APIs, infraestrutura e trabalho humano; incluir solicitações posteriores. Usar vendas reais antes de ampliar orçamento ou prometer rentabilidade. | **Não.** Margem e suporte real ainda não foram comprovados. |
| Falta de critérios objetivos para considerar cada área concluída. | Definir para cada frente um resultado observável: pesquisa conferida, site aprovado, canal homologado, pagamento conciliado e entrega íntegra. Separar pronto no código, configurado e validado em produção. | **Parcial.** Há critérios nos planos e testes; aceite consolidado por frente ainda precisa ser aplicado. |
| Um percentual geral pode esconder bloqueios que impedem todas as vendas. | Acompanhar os bloqueios do ciclo real e o estado de cada área em vez de somar tarefas de pesos iguais. Manter qualquer percentual como estimativa de escopo, separado de prontidão comercial comprovada. | **Parcial.** Mapa por área existe; conclusão comercial ainda depende do piloto. |

## Execução mais eficiente: cinco frentes compartilhadas

Os 83 pontos não precisam virar 83 projetos. Uma mudança bem colocada pode resolver vários deles. A ordem abaixo prioriza comprovar a venda e evita reconstruir o sistema.

1. **Venda e homologação.** Fechar oferta e um canal de captação; validar conta WhatsApp, checkout, recebimento e entrega usando os adaptadores e portal existentes. O primeiro ciclo acompanhado usa os layouts e HTML/ZIP atuais, desde que esse escopo esteja aceito na oferta; se fotos forem essenciais à contratação, concluir antes o kit mínimo da frente 3. Decisões comerciais e liberação de contas dependem do responsável. Aceite: um pedido real autorizado percorre o ciclo completo com resultado conferido; depois, repetição sem intervenção no caminho comum.

2. **Pesquisa confiável com custo limitado.** Reutilizar triagem, cache, extratos e filtros; conferir a amostra inicial, corrigir os erros predominantes e registrar consultas/custo. Aceite: medir falsas inclusões, falsas exclusões e inconclusivos com denominadores claros. Não ampliar cidades nem pagar por mais volume antes de conhecer esses resultados.

3. **Um kit visual e um renderer.** Começar com upload validado, seleção manual de logo/capa, paleta confirmada e integração ao versionamento; incluir desde o início isolamento por negócio e arquivos aprovados imutáveis. Depois reaproveitar esse mesmo caminho para coleta pública estruturada, sugestão de paleta e galeria, sem outra fila ou outro renderer. Aceite: funcionar sem imagem, com logo/capa e com galeria, em computador/celular, sem misturar unidades ou mudar o material aprovado. A coleta pública ajuda; não elimina a necessidade de o cliente fornecer material quando não houver fonte utilizável.

4. **Uma entrega que reproduz a aprovação.** Congelar HTML e arquivos no pedido, usar o mesmo manifesto na publicação e ZIP e conferir o pacote fora da aplicação. Aceite: arquivos íntegros e conteúdo igual ao aprovado. Depois de provar essa entrega, integrar uma única opção de hospedagem/domínio por cliente conforme a oferta.

5. **Operação e resultado.** Reaproveitar eventos, tarefas e pedidos para um resumo de bloqueios, atrasos, funil, custos e intervenção humana; concluir backup externo e recuperação. Aceite: falhas importantes aparecem para um responsável, restauração é exercitada e custo/margem por venda são apurados. Alertas básicos e recuperação acompanham o piloto; análises avançadas podem esperar.

**Pode esperar até haver demanda comprovada:** editor de arrastar e soltar, muitos layouts, atendimento livre por IA, vários provedores de publicação, expansão simultânea de segmentos e previsão de compra. Assinatura, templates de saída ou domínio automático deixam de ser adiáveis se forem parte explícita da oferta aprovada.

## Atualização após publicação e uso real — 8 de outubro de 2026 (tarde)

As linhas abaixo foram conferidas em produção ou em lote real e corrigem os estados das tabelas anteriores. Onde houver diferença, vale esta seção.

| Ponto das tabelas acima | Estado conferido |
|---|---|
| Testes registrados | **191 testes de backend** passam localmente e no GitHub (`tests.yml`) no commit `a61ee96`. |
| Saída estática limitada a `public/` | **Sim, conferido na hospedagem.** Código, guias, extratos e ferramentas respondem 401; só `robots.txt` é estático. |
| Cópia externa do banco | **Sim para a cópia; Não para a restauração.** `backup.yml` exporta todas as tabelas em JSON toda semana como artefato privado por 30 dias; a primeira execução gravou 19 cadastros e 16 pesquisas. Nenhuma restauração foi exercitada. |
| Fontes de partida da pesquisa | **Sim, três fontes para barbearias de Osasco:** cadastro oficial (34 com nome fantasia), perfis de agendamento (39) e guia local (63). Pet shops têm só o cadastro (101). |
| Cadastro oficial não comprova funcionamento | **Sim para a regra.** Registro sem nenhuma referência pública atual não é importado; fica inconclusivo. Em produção, um de cinco ficou retido por isso. |
| Site com domínio diferente do nome | **Sim para `.br` de negócios com CNPJ.** O registro.br informa quantos domínios a empresa possui, pelo CNPJ do estabelecimento e da matriz. Não cobre `.com` nem negócios sem CNPJ na pesquisa. |
| Dados estruturados pouco legíveis | **Sim, publicado.** Cardápio e nota do perfil de agendamento, horários em português e endereço em uma forma só. Em lote real local, três de quatro perfis vieram com 7 a 10 serviços. |
| Confirmação assistida do formulário | **Sim, publicado e testado no navegador.** |
| Medida de precisão da pesquisa | **Parcial.** Há conferência de presença digital em um clique que alimenta o funil; nenhum cadastro de produção foi conferido e a amostra rotulada de 30 negócios não foi feita. |
| Agendamento na hospedagem | **Parcial, conferido.** O agendamento horário do GitHub disparou uma única vez em cerca de 9 horas, com 40 minutos de atraso; as quatro chamadas diárias da Vercel são a garantia. Com o painel aberto, a busca iniciada pelo operador avança sozinha. |
| Pesquisa agendada em produção | **Sim.** Dois lotes do cadastro rodaram em produção: 10 pesquisados, 5 importados, 3 excluídos por site próprio (um por domínio registrado no mesmo CNPJ), 1 possível site e 1 retido por falta de sinal de atividade. Cadastros: de 16 para 21. |

## Pontos adicionais encontrados no uso real

Problemas que não estavam nas tabelas anteriores. Cada um foi observado em produção, em lote real ou no uso do painel em 8 de outubro de 2026.

### Pesquisa

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| Negócio que só tem redes sociais é importado sem serviços nem horário: os dois importados no último lote de produção vieram assim, e sem serviço confirmado não há prévia. | Mostrar no cartão o que falta para a prévia; pedir serviços e horário ao responsável pelo portal; ligar a API do Instagram quando houver acesso. | **Não.** O cartão não diz o que falta e o portal não coleta dados de quem não veio pelo formulário. |
| O mesmo nome fantasia com CNPJs diferentes entra duas vezes no lote ("Barbearia Morales" apareceu duas vezes) e consome duas vagas. | Agrupar as sementes do cadastro por nome e endereço antes de pesquisar; tratar matriz e filial no mesmo endereço como um negócio. | **Não.** |
| O nome exibido vem do endereço da página ou do cadastro em maiúsculas ("Brunos Unidade Osasco") e o operador não consegue corrigir. | Adotar o nome do perfil quando for o mesmo com grafia melhor e permitir renomear o cadastro, invalidando prévia e aprovação. | **Não.** |
| As listagens de partida têm endereço e padrão de link fixos no código; se o site mudar o formato, a fonte passa a devolver zero sem aviso. | Registrar quantas entradas cada listagem devolveu e avisar quando cair a zero em duas execuções seguidas. | **Parcial.** Há aviso quando a listagem está indisponível, não quando vem vazia. |
| As fontes de partida são finitas: cerca de 130 barbearias em Osasco. Esgotadas, a pesquisa volta à busca por palavras, que rendia zero ou um em cinco. | Repesquisar inconclusivos e possíveis sites após a validade; acrescentar cidades vizinhas uma a uma; medir quantas sementes restam e mostrar no painel. | **Não.** A retomada de inconclusivos é manual e não há contador de sementes restantes. |
| O mesmo lote se comporta de forma diferente na hospedagem e no computador: em produção nenhuma página foi lida onde localmente foram três. | Medir sempre em produção; guardar por lote consultas, páginas lidas e leituras recusadas e mostrá-las no funil. | **Parcial.** Os números existem por lote; o funil não os mostra. |
| Guias e plataformas recusam leitura automática (AppBarber respondeu 429, TodosNegócios 403). | Respeitar a recusa e não depender dessas páginas; usar o trecho indexado só como sugestão e completar pelo responsável. | **Sim para o respeito à recusa.** Não há fonte substituta para esses negócios. |
| O extrato do cadastro depende de um compartilhamento público da Receita com identificador fixo no código e leva cerca de uma hora; o servidor trava com mais de duas conexões. | Manter duas conexões com retomada; avisar quando o workflow falhar ou quando o extrato tiver mais de dois meses. | **Parcial.** Retomada implementada e validada; não há aviso de extrato vencido. |
| O extrato só inclui quem tem nome fantasia: 14 de 212 registros do ramo numa amostra de um décimo da base. | Aceitar o limite e usar as outras fontes; avaliar razão social apenas para empresas (não MEI), onde o nome costuma identificar o negócio. | **Não.** |
| Telefone do cadastro oficial pode ser do contador ou estar antigo. | Mantê-lo como sugestão, nunca como WhatsApp; preferir o telefone do perfil próprio quando houver. | **Parcial.** Entra como sugestão; não há preferência por origem. |
| A consulta de domínios por CNPJ informa a quantidade, não quais são. | Quando houver um ou mais, marcar possível site e pedir conferência; mostrar ao operador o atalho para a consulta pública. | **Parcial.** O veredito existe; o atalho não. |

### Painel e operação

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| Duas sessões de trabalho automatizado editaram a mesma pasta ao mesmo tempo; uma desfez de propósito uma regra da outra e as alterações foram publicadas juntas. | Uma pasta ou ramo por sessão; publicar por ramos separados com revisão antes de juntar. | **Não.** É regra de processo, sem trava técnica. |
| A publicação automática só acontece quando o autor do commit é o dono do projeto; o primeiro extrato feito por robô ficou bloqueado. | Assinar commits automáticos com a identidade do dono, deixando "(automated)" na mensagem. | **Sim.** |
| Cada abertura do painel ainda transfere cerca de 1 MB do banco, e cada pesquisa guarda dentro de si o cache de consultas (43 KB de 117 KB). | Guardar situação e resumo de cada pesquisa em colunas próprias e carregar os resultados só ao abrir. | **Parcial.** O consumo caiu de 5 MB para 1 MB por abertura; a separação em colunas não foi feita. |
| A resposta do painel cresce com o número de cadastros e passa do limite da hospedagem por volta de 650. | Enviar a lista resumida e carregar o detalhe ao abrir o cadastro. | **Parcial.** A cópia integral da pesquisa saiu da lista; o carregamento sob demanda não existe. |
| Um único usuário e senha para o painel, sem identificar quem confirmou cada dado. | Usuários nomeados e registro de autor nas confirmações; segundo fator se houver mais de um operador. | **Não.** |
| O bloqueio por senhas erradas vale por instância do servidor, não para o serviço todo. | Contar as tentativas na tabela de limites já usada pelo formulário. | **Parcial.** |
| A URL do banco agora existe em dois lugares (hospedagem e GitHub); trocar a senha exige atualizar os dois. | Registrar os dois locais no guia de operação e trocar em conjunto. | **Não documentado.** |
| A cópia semanal contém telefones de quem preencheu o formulário e fica 30 dias como artefato do repositório. | Definir quem acessa o repositório e o prazo de retenção; exercitar a restauração num banco separado. | **Parcial.** A cópia existe; acesso, prazo e restauração não foram definidos. |
| O endereço público `agendaiclinica.com` veio de outro projeto e aparece para o cliente no formulário e nas prévias. | Decisão do responsável em 8 de outubro de 2026: `agendaiclinica.com` é o domínio da operação. Nada a trocar em endereço público, worker ou alias. | **Sim, decidido.** O nome não remete a sites para barbearias; isso fica como escolha comercial, não como pendência técnica. |
| O modelo padrão da leitura por modelo foi fixado em uma versão anterior à atual. | Conferir o modelo disponível na conta antes de ativar a chave; a variável `NEXITE_LLM_MODEL` escolhe outro. | **Parcial.** Configurável; não validado. |

### Cliente e site

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| Não há aviso fora do painel quando alguém preenche o formulário; o pedido só aparece como etiqueta na lista. | Enviar um aviso ao responsável pelo canal operacional escolhido a cada pedido novo. | **Parcial.** Etiqueta e prioridade na lista existem; aviso externo não. |
| O portal mostra o telefone do cliente sem formatação (`5511988887777`). | Formatar como `(11) 98888-7777`. | **Não.** |
| O cardápio do perfil traz até 12 serviços, cada um confirmado um a um. | Confirmar em conjunto os serviços vindos do perfil mantido pelo próprio negócio. | **Não.** A confirmação em lote só vale para valores em que duas fontes concordam. |
| Os preços dos serviços são encontrados e não aparecem no site. | Decidir se o site mostra preços; se sim, tratá-los como dado a confirmar, com data. | **Não.** Decisão comercial pendente. |
| Um teste do projeto proíbe qualquer link externo no site gerado, o que impede botão de agendamento e mapa. | Rever a regra: permitir destinos confirmados (perfil de agendamento, rota) mantendo a proibição de recursos externos carregados pela página. | **Não.** Decisão de produto pendente. |
| O formulário público e as prévias só atendem barbearias, enquanto a pesquisa já importa pet shops. | Deixar claro no painel que pet shops são só pesquisa, ou concluir qualificação e textos do segundo segmento. | **Não.** Um pet shop importado hoje não chega à prévia. |

### Prioridade entre os pontos adicionais

Nenhum dos 27 pontos acima foi corrigido; estão apenas registrados. Ordem sugerida, do que mais trava o caminho até uma prévia vendável:

1. **Negócio só com redes sociais entra sem serviços nem horário.** O cartão deve dizer o que falta e o portal deve pedir os dados ao responsável.
2. **As fontes de partida acabam** (cerca de 130 barbearias em Osasco). Repesquisar inconclusivos após a validade, acrescentar cidades vizinhas uma a uma e mostrar quantas sementes restam.
3. **Listagens com endereço e padrão fixos no código.** Avisar quando uma fonte devolver zero em duas execuções seguidas.
4. **Mesmo nome com CNPJs diferentes ocupa duas vagas do lote.** Agrupar por nome e endereço antes de pesquisar.
5. **Nome exibido ruim e sem como renomear.**
6. **Duas sessões editando a mesma pasta.** Uma pasta ou ramo por sessão.
7. **Resposta do painel passa do limite da hospedagem por volta de 650 cadastros.** Lista resumida e detalhe sob demanda.
8. **Senha única, sem registro de quem confirmou cada dado.**
9. **URL do banco em dois lugares** (Vercel e GitHub): trocar a senha exige atualizar os dois.
10. **Cópia semanal com telefones de clientes e nunca restaurada em teste.**
11. ~~Domínio emprestado visível ao cliente.~~ Decidido: `agendaiclinica.com` é o domínio da operação.
12. **Sem aviso fora do painel para pedido do formulário.**
13. **Serviços do cardápio confirmados um a um.**
14. **Regra que proíbe links externos no site** impede botão de agendamento e mapa: decisão do responsável.
15. **Pet shops importados não chegam à prévia.**

O agendamento horário do GitHub disparou uma única vez em cerca de nove horas e meia (conferido às 10:59 UTC de 8 de outubro); as quatro chamadas diárias da Vercel seguem sendo a garantia.

### Estado dos pontos adicionais após as duas primeiras levas

Publicado em 8 de outubro de 2026 (commits `de1f015` e seguinte). Estes estados substituem os das três tabelas acima para as linhas citadas.

| Ponto | Estado |
|---|---|
| Nome exibido ruim e sem como renomear | **Sim.** Botão "Corrigir nome"; a confirmação do nome volta a ficar pendente. |
| Mesmo nome fantasia com CNPJs diferentes | **Sim para o mesmo endereço.** Registros repetidos na mesma porta viram uma semente; a porta já pesquisada não volta sob o outro CNPJ. Endereços diferentes continuam como unidades separadas. |
| Serviços do cardápio confirmados um a um | **Sim.** "Conferi o perfil" confirma de uma vez os serviços do perfil mantido pelo negócio. |
| Listagem que passa a vir vazia | **Sim.** A pesquisa registra um aviso quando a primeira página de uma listagem não traz nenhuma entrada. |
| Fontes de partida finitas | **Parcial.** O funil mostra quantos negócios do cadastro restam, e a pesquisa agendada repesquisa primeiro os inconclusivos cuja evidência venceu. Cidades vizinhas e contador das listagens não existem. |
| Extrato do cadastro vencido | **Sim.** O funil mostra o mês da base e avisa quando passa de dois meses. |
| Negócio só com redes sociais sem serviços | **Parcial.** O cartão diz o que falta para a prévia; o portal ainda não pede os dados ao responsável. |
| Pet shops importados não chegam à prévia | **Parcial.** O cartão avisa que o segmento é só pesquisa. |
| Telefone sem formatação no portal | **Sim.** |
| Cópia semanal nunca restaurada | **Sim para o exercício.** `tools/restore_check.py` reconstruiu a primeira cópia real num banco temporário. Prazo de retenção e acesso continuam sem definição. |
| URL do banco em dois lugares | **Sim, documentado** em `OPERACAO.md`. |
| Resposta do painel passa do limite por volta de 650 cadastros | **Sim.** A lista vai resumida e o cadastro aberto é lido por inteiro em `/api/leads/<id>`. Numa cópia do banco local, 14 cadastros caíram de 92 KB para 22 KB; o limite passa para cerca de 2.000 cadastros. Paginar a lista continua sem fazer. |
| Um único usuário e senha | **Sim para usuários nomeados.** `VITRINE_OPERATORS` aceita pares `nome:senha`; cada confirmação já guarda o nome de quem entrou. Nenhuma pessoa adicional foi configurada na hospedagem, e segundo fator não existe. |
| Bloqueio de senhas erradas por instância | **Sim.** As tentativas erradas são contadas no banco; a senha certa também é recusada enquanto o endereço estiver bloqueado, em qualquer instância. Testado com banco local, não na hospedagem. |

## Pontos encontrados na produção em 8 de outubro de 2026 (noite)

Medidos no banco, nos registros de erro e nas execuções automáticas. Naquele momento havia 24 cadastros reais: 2 com algum dado confirmado, 25 de 27 (com os exemplos) sem conferência de site, 1 prévia, nenhuma proposta, nenhum pedido pelo formulário e nenhuma autorização de contato. **O gargalo deixou de ser a pesquisa e passou a ser a conferência e o contato.**

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| A pesquisa produz mais do que é conferido; cada lote aumenta a fila parada. | Pausar a pesquisa agendada enquanto mais de 10 cadastros pesquisados aguardam a conferência de presença digital; dar ao operador uma fila que abre um cadastro por vez. | **Sim.** A pesquisa agendada espera, o funil mostra o motivo e a tela de oportunidades tem "Conferir fila" e "Próximo da fila". Conferido no navegador em banco local, não na hospedagem. |
| Não há caminho até o dono do negócio: formulário sem visitas, pesquisados sem autorização de contato e 15 de 27 sem telefone. | Lista de ligação com os que têm telefone, ordenada por sinais, com roteiro e registro do resultado, levando o interessado ao formulário. | **Não.** Depende de o responsável escolher o canal de captação. |
| 7 de 27 cadastros eram pet shops, que não chegam à prévia. | Não cadastrar automaticamente segmentos sem prévia; os resultados ficam na pesquisa e o operador importa se quiser. | **Sim.** Os 7 já cadastrados continuam lá; não contam para a fila de conferência. |
| As fontes de partida de Osasco são finitas (cerca de 130 barbearias); esgotadas, o lote agendado caía na busca por palavras, que quase não rende. | Quando cadastro oficial e listagens não trazem nada novo, o lote agendado termina sem buscar, o funil avisa e a pesquisa volta a tentar em 7 dias. | **Sim.** A próxima cidade é decisão do responsável. No ritmo padrão (5 por dia) as fontes duram cerca de um mês, não uma semana como estimado antes. |
| Cada ação no painel recarregava tudo: 12 pesquisas inteiras e todos os cadastros, cerca de 1,3 MB lidos do banco por clique. | A resposta de cada confirmação já traz o cadastro salvo; o painel troca só esse cadastro e recarrega o restante na próxima troca de página. | **Sim.** Confirmações, conferência de site, correção de nome e edição trocam só o cadastro; as pesquisas guardadas só são lidas na tela de busca. |
| Uma pesquisa guardada chegou a 311 KB. | — | **Não, de propósito.** Medido em produção: 69% do tamanho são os resultados, 16% os candidatos e só 12% o cache de consultas. Apagar o cache não resolveria; a redução real é guardar o resumo de cada pesquisa em separado. |
| Uma falha podia custar até 7 dias de dados: o banco guarda 6 horas de histórico e a cópia externa era semanal. | Cópia diária. | **Sim.** |
| Ninguém era avisado se a produção parasse: a hospedagem guarda 1 hora de registros. | O workflow diário falha quando a produção não responde ou o ciclo automático não roda há mais de 13 horas; o GitHub avisa por e-mail em falha. | **Sim.** Depende de as notificações de Actions estarem ligadas na conta do GitHub. |
| O painel não tinha teste automático; as auditorias de navegador existiam, mas não rodavam no GitHub. | Rodar as auditorias no workflow de testes. | **Sim.** As três auditorias rodam a cada publicação; quatro pontos dos próprios testes estavam defasados e foram corrigidos. |
| As duas sessões de trabalho se afastaram: a pasta local ficou atrás do publicado, com dezenas de arquivos alterados e não publicados. | Guardar o trabalho local num ramo, juntar com o publicado e rodar os testes. | **Não.** Aguarda autorização do responsável, porque o trabalho é da outra sessão. |
| Login simples: senhas em texto na hospedagem, retirada de acesso exige nova publicação, bloqueio por endereço. | Manter até cerca de três pessoas; acima disso, colocar o painel atrás de um serviço de acesso pronto. | **Não é preciso agora.** |
| A regra de títulos de rua tratava "Rua Padre João, 50" e "Rua João, 50" como o mesmo endereço. | Igualar só as grafias do mesmo título (Prof/Profª/Professor); título ausente não é presumido. | **Sim.** Substitui a ideia inicial de comparar CEP, que criaria divergências falsas entre fontes com CEP genérico. |
| Reenviar o formulário entregava um novo link a quem soubesse nome e telefone do negócio. | No reenvio, responder que o pedido já foi recebido, marcar o cadastro como "Pediu novo link" e deixar o operador gerar o link. | **Sim.** |

## Páginas e mecânicas acrescentadas em 8 de outubro de 2026 (noite)

Construídas para o que os números mostravam: nada chegava ao dono do negócio e a conferência era feita no celular. Todas têm teste automático; nenhuma foi usada com um cliente real ainda.

| O que | Como funciona | Estado |
|---|---|---|
| "Quero este site" na demonstração | Link na faixa da prévia leva a um formulário curto; o negócio pesquisado vira pedido, com link privado, e o telefone declarado fica como sugestão até ser validado. | **Sim.** |
| Contador de aberturas da demonstração | Cada visita de quem não é operador nem robô de prévia de link vira um registro, no máximo um a cada 10 minutos por negócio; o painel mostra quantas e quando, e esses negócios sobem na ordem. | **Sim.** Conta visitas, não pessoas. |
| Folheto com QR | Página para imprimir por negócio com QR para a demonstração. | **Sim.** Usa a biblioteca `segno`. |
| Cartão de compartilhamento | Título e descrição para o cartão que aparece ao colar o link. | **Parcial.** Sem imagem e sem os dados estruturados para o Google: a regra do projeto de não pôr endereços externos no site gerado foi mantida. |
| Ligações | Página com as barbearias que têm telefone, botão de ligar, resultado, anotação e data de retorno; retornos de hoje aparecem na visão geral. | **Sim.** Abordar quem não pediu contato é escolha do responsável. |
| Motivo do descarte e arquivamento em conjunto | Ao arquivar, escolhe-se o motivo; a lista permite marcar várias e arquivar de uma vez. | **Sim.** |
| Conferência como página | Um cadastro por vez, com as fontes e os dois botões de decisão. | **Sim.** |
| Bairro e rota | Filtro por bairro na lista e link de rota no Google Maps com até 9 endereços. | **Sim**, para cadastros cujo CEP já deu o bairro. Não há mapa desenhado no painel. |
| Funil comercial | Pesquisados → conferidos → contatados → abriram a demonstração → pediram o site → aprovaram → pagaram, e arquivados por motivo. | **Sim.** |
| Página inicial pública | Quem não está logado vê a página pública no endereço principal; o painel responde em `/painel`. | **Sim.** Sem preço e fora dos buscadores, por enquanto. |
| Validade da oferta | A proposta guarda a data até quando vale (7 dias), mostrada no painel e no link do cliente. | **Sim.** Cupom de desconto não foi feito: mexe no valor cobrado e o pagamento ainda não foi homologado. |
| Indicação | O cliente validado recebe um link para indicar outra barbearia; o pedido que chega por ele traz o nome de quem indicou. | **Sim** para o rastreio. Desconto por indicação é decisão comercial. |
| "Aberto agora" no site | — | **Não.** O horário é texto livre e o site gerado não leva scripts. |
| Edição pelo cliente e pós-venda | — | **Já existia.** O link privado mostra a situação do pedido, o site, o ZIP e o formulário de correção. |

## Referências externas conferidas nesta atualização

- **WhatsApp:** a [política oficial de mensagens](https://whatsappbusiness.com/policy/) exige permissão para contato, templates aprovados para início de conversa e para mensagens fora da janela de atendimento de 24 horas; também exige um caminho claro de escalonamento. Essa consulta verifica a regra do serviço, não a liberação da conta Nexite.

- **Mercado Pago:** [compras de teste](https://www.mercadopago.com.br/developers/pt/docs/checkout-pro-preferences/integration-test/test-purchases) e [configuração de notificações](https://www.mercadopago.com.br/developers/pt/docs/checkout-pro-preferences/payment-notifications) orientam a validação do checkout e dos eventos. O planejamento mantém a conferência autoritativa implementada no projeto; não propõe trocar de integração apenas por existir outra API.

Estas propostas não alteram credenciais, infraestrutura, banco, limites de gasto ou contas externas. Os estados de produção continuam sujeitos a conferência atual antes da ativação.

## Revisão do código em três passagens — 8 de outubro de 2026

Leitura dos fluxos principais, seguida de revisão de falhas/repetições e cruzamento entre módulos, testes e documentação. Escopo: pesquisa e qualificação; formulário, portal e conversa; cobrança, fila e entrega; imagens, banco, painel e workflows. É uma auditoria local, sem consulta às contas externas. A pasta recebeu alterações de templates durante a revisão: a existência desses novos recursos foi conferida, mas os resultados históricos de navegador não os homologam.

**19 achados: 14 reproduzidos localmente e 5 confirmados por inspeção do fluxo.** As reproduções usaram banco e diretórios temporários, respostas simuladas e nenhum envio, cobrança ou acesso ao banco remoto. Os cinco achados de inspeção demonstram caminhos existentes; seus custos e impacto sob carga ainda não foram medidos. **P1** indica prioridade alta; **P2**, melhoria seguinte. Nenhuma correção de código foi feita nesta revisão.

### Pesquisa e identidade

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| **R01 · P1 — Citar o nome do alvo pode fazer a página de outro negócio passar na validação.** Uma página com título de outro comércio, telefone próprio e a frase “Você talvez procure: [alvo]” ofereceu telefone, endereço e imagem alheios sem aviso. Origem: `discovery.extract_public_page`. Os dados permanecem sugestões, mas contaminam a pesquisa. | Exigir vínculo do negócio principal pelo título, cabeçalho ou bloco estruturado correspondente. Separar recomendações e contatos de terceiros antes da extração; não aumentar apenas a lista de frases removidas. | **Não. Reproduzido localmente.** |
| **R02 · P1 — Falha na descoberta inicial termina como pesquisa vazia e não permite retomada.** Com todas as consultas iniciais indisponíveis, `DiscoveryService.run` grava `empty`; `resume` exige resultados inconclusivos que não existem nesse caso. | Distinguir zero resultados de consultas sem sucesso. Salvar as consultas iniciais pendentes e retomar somente as que falharam, respeitando o orçamento e a espera já existentes. | **Não. Reproduzido localmente.** Avisos existem, mas não resolvem o estado nem a retomada. |
| **R03 · P1 — Sondagem de domínio indisponível não torna a conclusão inconclusiva.** `probe_domains` registrou `.com` com timeout; `research_quality.site_assessment` ainda retornou `no_site_found` quando as consultas de busca estavam completas. Isso enfraquece o filtro central do produto. | Preservar os domínios prováveis sem leitura como evidência pendente; exigir nova conferência antes de liberar a ausência de site quando esse indício não foi resolvido. Usar os estados atuais, sem criar outro classificador. | **Não. Reproduzido localmente**, com leitura e registro de domínio simulados. |
| **R04 · P2 — Guia desconhecido com subdomínio do negócio pode parecer site próprio.** `source_kind('https://farolteste.guiaregional.example/', 'Farolteste')` retorna `web`, pois a semelhança do domínio é avaliada antes do padrão de guia. | Aplicar os sinais de guia antes da semelhança com a marca e exigir evidência da página para tratar subdomínio como fonte própria. Manter conflito como possível vínculo, sem exclusão definitiva. | **Não. Reproduzido localmente.** O caso confirma a classificação errada; o efeito final depende das demais evidências. |

### Entrada, WhatsApp e venda

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| **V01 · P1 — “PARAR” é ignorado quando o telefone validou dois negócios.** `CommerceService.inbound` exige exatamente um cadastro associado antes de interpretar o cancelamento. Na reprodução, os dois consentimentos continuaram ativos. | Processar revogação pelo remetente validado antes de escolher o negócio da conversa; revogar os vínculos aplicáveis e cancelar as tarefas pendentes. Para outras intenções ambíguas, pedir que a pessoa escolha a unidade. | **Não. Reproduzido localmente.** Prioridade mais alta deste grupo. |
| **V02 · P1 — Confirmar o mesmo telefone novamente invalida uma prévia já aprovada.** Uma segunda mensagem `NEXITE [token]`, com outro ID, aumenta `content_version` mesmo quando os fatos já estavam confirmados. A prévia passa a ficar desatualizada. Origem: `CommerceService.inbound`. | Tornar a transição de validação idempotente pelo estado: atualizar a versão apenas se houver mudança real nos fatos. Manter a deduplicação por mensagem e as regras de revogação de consentimento. | **Não. Reproduzido localmente:** versão 2 aprovada passou a 3 sem alteração de conteúdo. |
| **V03 · P1 — Comércio já pesquisado não consegue entrar pelo formulário com o mesmo nome e cidade.** `intake` sempre chama `server.new_lead`, que rejeita a duplicidade. A oportunidade pesquisada não se conecta à entrada do interessado. | Registrar a solicitação e vinculá-la ao cadastro após validar responsável e unidade, preservando fatos e pesquisa. Nome igual sozinho não deve fundir cadastros nem dar acesso ao portal existente. | **Não. Reproduzido localmente.** |
| **V04 · P1 — Perguntar “Como aprovar?” encaminha um caso normal ao humano.** `sales_reply` não fornece `portal_url`, exigido pela resposta de aprovação em `sales_assistant.answer`; o worker então pausa a automação individual. | Fornecer acesso privado válido pela rotina de portal, com renovação segura quando necessária, e responder à intenção sem suspender a venda. O token original está armazenado como hash: não tentar reconstruí-lo nem passar a salvá-lo em texto aberto. | **Não. Reproduzido localmente:** resposta de intenção `approval` retorna `handoff=True`. |
| **V05 · P1 — Várias respostas pendentes respondem à última mensagem repetidamente.** A tarefa identifica uma mensagem, mas `run_once` busca sempre o último texto recebido do cadastro. Perguntas de preço e mensalidade produziram duas respostas iguais sobre mensalidade. | Associar cada tarefa à mensagem de origem, ou agrupar deliberadamente mensagens ainda não respondidas e marcar quais foram atendidas. Tarefas de prévia pronta, checkout e entrega precisam manter sua finalidade própria. | **Não. Reproduzido localmente**, com envio substituído por função simulada. |
| **V06 · P2 — Portal mistura preço atual com o preço contratado.** `portal_page` lê a configuração atual no bloco da oferta e o snapshot no bloco do pedido. Após mudar a oferta, o mesmo portal exibiu implantação de R$ 999 e implantação contratada de R$ 497; a mensalidade também mudou na apresentação. | Quando há pedido, usar exclusivamente seu snapshot nos blocos comerciais. Antes do pedido, usar a oferta aprovada correspondente. Aplicar a mesma origem às respostas comerciais. | **Não. Reproduzido localmente.** O teste confirma divergência de exibição; não identificou cobrança com valor errado. |

### Publicação, imagens e desempenho

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| **E01 · P1 — Arquivar o cadastro também retira o site publicado do ar.** A ação de arquivo em `server.Handler.mutate` não distingue pedidos publicados; `published_order` recusa o cadastro arquivado. | Separar arquivamento operacional de despublicação. Preservar a entrega contratada ao arquivar, ou exigir ação explícita com consequência visível para retirar o site. Definir a política antes de mudar o comportamento. | **Não. Efeito reproduzido localmente:** HTML disponível antes, indisponível depois. A política comercial pretendida precisa ser definida. |
| **E02 · P1 — Leitura remota de imagens acontece dentro do bloqueio global do banco.** `PostgresConnection._begin` adquire o lock; rotas de mídia e tarefas de publicação chamam `asset_storage.read/files` antes de encerrar a transação. Leituras seriais podem manter outros pedidos esperando. | Ler uma cópia mínima dos metadados, encerrar a transação e buscar os arquivos fora do lock. Antes de persistir publicação, reabrir e conferir versão, aprovação e pedido; conservar o manifesto imutável. | **Não. Confirmado por inspeção.** Timeout de leitura: 15 s por arquivo; espera do lock: 25 s. Latência real não medida. |
| **E03 · P2 — Cada acesso a HTML/imagem publicada percorre todos os pedidos publicados.** `published_order` decodifica os JSONs até encontrar `site_token`, incluindo HTMLs completos. Cada imagem repete esse caminho. | Guardar o identificador público em coluna própria com índice único e buscar diretamente o pedido. Fazer uma migração pequena e manter a conferência de estado e manifesto. | **Não. Confirmado por inspeção.** O custo cresce com pedidos e solicitações de mídia; não houve benchmark de produção. |
| **E04 · P2 — Imagens imutáveis são relidas e transferidas repetidamente.** `Handler.reply` aplica `no-store`; o Blob usa `use_cache=False`. Prévia/exportação ainda fazem leituras de validação e novas leituras para montar o ZIP. | Reutilizar os bytes validados na mesma operação. Definir cache apenas para mídia publicada imutável, separado do painel e do portal; considerar revogação e privacidade antes de adotar cache longo. | **Não. Confirmado por inspeção.** Não foi medido custo de transferência real. |
| **E05 · P2 — Remover candidatos não libera arquivos sem referência.** `visual-remove` retira metadados e preserva o arquivo por segurança; não existe coleta posterior. Repetir upload/remoção pode acumular arquivos além dos 12 candidatos atuais. | Coletar arquivos sem referência após prazo de segurança, conferindo kits, prévias e manifestos de pedidos. Nunca excluir por ausência apenas no kit atual; preservar arquivos contratados e registrar falhas de limpeza. | **Não. Confirmado por inspeção.** Retenção para pedidos é correta; falta distinguir arquivo necessário de órfão. |

### Painel, rotina e prevenção de regressões

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| **O01 · P1 — O resumo pode esconder incidentes antigos ainda abertos.** A saúde é calculada com as últimas 60 tarefas, 40 compras e 12 pesquisas. Uma tarefa bloqueada desapareceu do resumo após 60 tarefas mais recentes concluídas. Origem: `CommerceService.state`, `/api/state` e `DiscoveryService.jobs`. | Consultar pendências por estado diretamente no banco, independente do limite do histórico. Mostrar totais completos e uma lista limitada, com navegação para as demais pendências. | **Não. Reproduzido localmente para tarefas.** Os limites de pedidos e pesquisas foram confirmados por inspeção. |
| **O02 · P2 — A varredura automática não passa dos primeiros mil cadastros.** `CommerceService.scan` usa `SELECT ... LIMIT 1000`, sem cursor. Um cadastro elegível na posição 1001 permaneceu sem tarefa após duas varreduras. | Avançar em lotes com cursor persistido, ou selecionar diretamente os cadastros que precisam de ação. Não resolver retirando o limite e carregando todo o banco indefinidamente. | **Não. Reproduzido localmente.** |
| **O03 · P2 — Atualização parcial do cadastro oficial sobrescreve a base completa.** `tools/build_registry.py --files 0-0` grava os nomes definitivos de CSV/JSON; o manifesto não informa cobertura parcial. | Impedir substituição da base oficial por execução parcial, usando uma saída separada ou exigindo confirmação explícita no utilitário. Registrar arquivos cobertos e só promover a atualização completa após validar sua integridade. | **Não. Reproduzido em diretório temporário**, sem download. A execução agendada padrão usa 0–9. |
| **O04 · P2 — A integração contínua não executa as auditorias de navegador.** `.github/workflows/tests.yml` só executa `unittest`; os cenários de upload, mídia, portal e layouts podem regredir sem bloquear a integração. | Incluir as auditorias existentes em uma etapa de navegador isolada, com servidor temporário e serviços externos desativados. Reaproveitar os scripts e guardar relatórios apenas quando úteis; não duplicar a suíte. | **Não. Confirmado por inspeção do workflow.** As auditorias existem e já foram executadas localmente. |

### Ordem sugerida e evidências

1. **V01, V02 e V05:** revogação, repetição de validação e associação correta das respostas.
2. **V03 e V04:** conectar oportunidade pesquisada à entrada do cliente e manter a aprovação automática funcionando.
3. **R01, R03 e R02:** impedir mistura de identidade, preservar incerteza sobre sites e retomar descoberta indisponível.
4. **E01, E02 e O01:** preservar sites entregues, retirar I/O remoto do lock e mostrar todas as pendências.
5. **V06 e O04:** apresentação fiel da oferta e proteção contra regressões; depois tratar os demais P2 conforme volume e piloto.

Evidências locais, fora do versionamento por estarem em `test-output/`: `code-review-commerce.json` (6 cenários), `code-review-research.json` (4 de pesquisa e 1 de publicação) e `code-review-operation.json` (3 de operação). Todos os 14 cenários registraram `reproduced: true`. Eles documentam falhas encontradas, não correções nem testes de regressão aprovados.

**Descartado como defeito:** os nomes `NEXITE_CRON_SECRET` no GitHub e `CRON_SECRET` na Vercel são um contrato documentado em `OPERACAO.md`; nomes diferentes não provam falha. **Hipótese não contada:** imagens abaixo de 3,5 MB não garantem, sozinhas, o teto do ZIP completo com HTML muito grande; falta reproduzir um caso representativo antes de elevar sua prioridade.

## Revisão específica dos templates — 8 de outubro de 2026

O código atual tem **12 combinações visuais**: três estilos (`classic`, `editorial`, `minimal`) em quatro famílias. Elas compartilham a estrutura HTML e variam tipografia, cores, composição, listas e fotos. A qualificação comercial continua limitada ao piloto de barbearias de Osasco; renderizar uma família de clínica, pet shop ou restaurante isoladamente não significa que o fluxo comercial desse segmento esteja concluído.

| Família | Clássico | Editorial | Minimalista |
|---|---|---|---|
| Barbearia | Azul escuro, título serifado, foto vertical e serviços em colunas. | Fundo escuro, título grande em maiúsculas, foto panorâmica e serviços em linhas organizadas. | Coluna estreita, lista simples e contato em cartão. |
| Pet shop | Verde suave, cantos arredondados e serviços em cartões. | Amarelo, tipografia pesada, contornos e cartões. | Fundo claro, destaque framboesa, foto antes do texto e listas leves. |
| Clínica | Azul, títulos serifados, blocos de atendimento e endereço em grade. | Verde, tipografia leve e texto sobre parte da área da foto. | Informações compactas, quadros e lista em duas colunas. |
| Restaurante | Verde escuro, serifas, composição centralizada como capa de cardápio. | Foto vertical, títulos laterais e lista em colunas. | Coluna estreita, fonte monoespaçada e linhas pontilhadas como comanda. |

**Diagnóstico anterior às melhorias abaixo:** 14 testes de geração/kit visual passaram. No navegador Chromium, foram feitas 96 renderizações: 12 combinações × quatro cenários × desktop 1440×1000 e celular 390×844. Os 72 casos de conteúdo comum, conteúdo mínimo e paleta personalizada não tiveram rolagem horizontal; os 24 casos de estresse tiveram. Nenhuma imagem quebrada ou erro de página foi registrado. A amostra de pares de cor medidos não apresentou contraste insuficiente, mas isso não constitui auditoria completa de acessibilidade. Fotos foram sintéticas: qualidade estética com material real continua pendente.

Depois, 36 casos de celular separaram nome longo, serviço sem espaços e serviço longo com palavras normais. **Nome ou serviço com sequência longa sem espaços causou rolagem lateral nos 12 modelos; a frase normal testada não causou.** A revisão de 12 menus em 768×1024 confirmou título encoberto em uma combinação, clínica minimalista. A galeria foi conferida após rolagem e decodificação em três modelos; espaços vazios em capturas completas anteriores ao carregamento visual não foram classificados como defeito do site.

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| **T01 · P1 — Nome ou serviço sem espaços pode alargar todo o site.** Apesar de `h1` ter `overflow-wrap:break-word`, o tamanho mínimo de itens de grid/flex e a ausência de quebra equivalente nos serviços preservam larguras excessivas. Um nome de 101 caracteres ou serviço de 137 caracteres reproduziu o problema em todos os modelos. Origem: `site_templates.BASE_CSS`, estilos de `.hero-in`, `.hero-copy` e `.service`. | Corrigir o tamanho mínimo dos itens e permitir quebra de palavras longas nos títulos e serviços, preservando a leitura e o preço. Validar os casos com e sem foto; não ocultar o erro com `overflow-x:hidden` nem truncar silenciosamente dados confirmados. | **Sim, localmente.** Itens de grid/flex permitem redução e títulos/serviços quebram sequências longas, sem ocultar transbordamento. |
| **T02 · P2 — Menu cobre o título de Atendimento no modelo de clínica minimalista em tablet.** O deslocamento fixo de 88 px não acompanha o cabeçalho quando ele ocupa duas linhas. Em 768 px, o título ficou entre 87,6 e 105,8 px, sob um cabeçalho que terminava em 124,8 px. | Fazer o deslocamento de âncora acompanhar a altura efetiva do cabeçalho, ou evitar cabeçalho fixo quando houver quebra de linha. Conferir o título, não apenas o início da seção: nos outros 11 modelos testados o título permaneceu visível. | **Sim, localmente.** Cabeçalho deixou de ser fixo; âncoras têm margem de rolagem de 24 px. |
| **T03 · P1 — Telefone inválido confirmado vira botão de ligação.** O fato `phone: 123` passa pela qualificação e `render_site` gera `href="tel:123"`. Remover caracteres não numéricos não valida o número. | Validar o telefone no caminho compartilhado de inclusão/confirmação, com os formatos aceitos para o público atendido. Recusar o fato inválido com indicação clara e impedir que dados legados inválidos produzam uma chamada quebrada. | **Sim, localmente.** `fact_link` valida telefone brasileiro com DDD; inclusão/confirmação e geração usam a mesma validação. |
| **T04 · P2 — A validação de e-mail aceita parte local malformada.** `fact_link` aceita `.abc@example.com`, `abc.@example.com` e `a..b@example.com`, publicando os respectivos links `mailto:`. | Rejeitar ponto inicial/final e pontos consecutivos na forma simples já suportada. Reutilizar essa validação nas entradas de fatos e no renderer; acrescentar esses casos ao teste de links existente. | **Sim, localmente.** Validação compartilhada rejeita as três formas e tem regressões. Isso verifica formato; não comprova existência da caixa postal. |
| **T05 · P2 — Abertura do CNPJ é apresentada como início da atividade.** `extra_facts` guarda a ressalva de que são datas diferentes em `confidence`, mas a sugestão confirmada de `since` vira “Barbearia · desde 2014” no template. O aviso não aparece junto ao fato no painel. | Mostrar a ressalva na conferência e distinguir abertura do CNPJ de início da operação. Usar “desde” somente quando esse significado tiver sido confirmado; se a informação for apenas cadastral, rotulá-la corretamente ou omiti-la da apresentação. | **Parcial, localmente.** O template rotula a origem cadastral como “CNPJ aberto em”; teste cobre o caminho desde a sugestão da pesquisa. Exibir a ressalva junto ao fato no painel ainda está pendente. |

**Melhorias de produto já relacionadas nas tabelas anteriores:** permitir ponto focal/recorte e ordem das fotos; sugerir um estilo a partir do material confirmado, mostrando as alternativas ao operador; adaptar módulos por segmento quando a expansão comercial for autorizada; avaliar tamanhos responsivos de imagem antes de aumentar o número de fotos. São melhorias para o piloto, não justificativa para criar mais templates agora. A maior prioridade é tornar os 12 existentes resistentes aos dados reais e manter as chamadas de contato corretas.

Evidências desta revisão: `test-output/template-review/audit.json`, `followup.json`, `anchor-check.json`, `content.json`, páginas sintéticas, capturas e scripts locais de reprodução. Esses arquivos ficam fora do versionamento. **O diagnóstico acima precedeu a implementação local descrita a seguir; nenhum site entregue ou serviço de produção foi alterado.**

### Implementação de UI/UX dos templates — 8 de outubro de 2026

Foram refinados os 12 modelos existentes: apresentação mais curta, serviços antes do texto institucional, remoção de apresentação duplicada, chamadas de contato com rótulos claros, botões maiores, foco por teclado e link para pular ao conteúdo. Galerias usam células regulares; o fallback sem capa usa uma única coluna, sem marca decorativa. O editorial de barbearia passou a listar serviços em linhas/colunas legíveis; o clássico de pet shop usa cartões.

T01–T04 têm correções locais; T05 tem a distinção no site, mas ainda falta mostrar a ressalva no painel. Os demais problemas da revisão de código continuam com os estados registrados acima. Não foram criadas novas famílias de template nem alterada a qualificação comercial dos segmentos.

Validação: 232 testes de backend e 15 verificações da auditoria visual integrada passaram. Evidências em `test-output/template-unit.txt` e `reports/visual-audit.json`. Não houve deploy nem alteração de sites entregues.

A auditoria `tests/template_audit.cjs` passou **96 cenários**: 12 modelos com e sem kit × quatro tamanhos, incluindo nomes de 101 e serviços de 137 caracteres sem espaços em ambos os conjuntos. Sem rolagem lateral, imagens quebradas, erros de página/console ou requisições externas; foco, âncoras, contatos e ordem das seções conferidos. Relatório em `reports/template-audit.json`; 24 capturas em `test-output/template-*.png`. Isso valida os cenários sintéticos locais, sem substituir fotos reais ou auditoria completa de acessibilidade.
