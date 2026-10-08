# Nexite — problemas, soluções e implementação

Atualizado em **8 de outubro de 2026**, a partir do código local e dos registros do projeto. Objetivo: acompanhar o que falta para pesquisar negócios, criar sites, vender e entregar com o mínimo de intervenção.

**Como ler os estados:** **Sim** significa solução presente no código local; **Parcial** significa que parte existe, mas falta desenvolvimento, configuração ou validação; **Não** significa solução ainda não implementada. Uma solução implementada não está necessariamente publicada ou homologada nas contas reais. As pendências aparecem na própria célula.

A última revisão documentada registrou 178 testes de backend e 52 verificações de navegador. Isso não comprova vendas reais nem cobre automaticamente alterações locais posteriores. Não houve nova consulta às contas externas para elaborar este documento. Os registros históricos de produção e da Meta podem estar desatualizados.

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
| Um site pode usar domínio diferente do nome do comércio ou estar temporariamente inacessível. | Considerar identidade encontrada na página e preservar possíveis sites diante de timeout/DNS; conferir domínios prováveis. | **Sim.** Esses indícios impedem inclusão indevida como comércio sem site; propriedade duvidosa exige revisão. |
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
| A pesquisa encontra referências de imagens, mas não entrega um kit pronto para o criador. | Estruturar referências com origem, tipo, vínculo com a unidade, dimensões e situação de uso. | **Parcial.** URLs e descrições são encontradas; o contrato completo do kit visual ainda não existe. |
| As cores principais do comércio não são coletadas/aplicadas. | Extrair sugestões de logo/arte oficial, registrar a origem e transformar a seleção em cores do site com contraste legível. | **Não.** Planejado no plano de prévias visuais. |
| Não há seleção de logo, capa e galeria. | Permitir selecionar um logo e até seis fotos adequadas, com enquadramento, ordem e texto alternativo. | **Não.** Planejado. |
| Imagens podem pertencer a outro negócio ou não ter uso autorizado. | Conferir identidade, origem e autorização separadamente antes de ativar cada arquivo no site. | **Não para o kit visual.** A qualificação textual existe; a revisão específica de imagens precisa ser implementada. |
| Não há envio de fotos próprias pelo operador/cliente. | Criar upload autenticado no painel e no portal, com limites e registro de autorização. | **Não.** Planejado. |
| Fotos grandes, corrompidas ou duplicadas podem prejudicar desempenho e segurança. | Validar formato/dimensões/tamanho, corrigir orientação, remover metadados, gerar versões menores e deduplicar por hash. | **Não.** Processamento de imagens ainda não implementado. |
| Referências externas podem expirar ou mudar após a aprovação. | Guardar arquivos permitidos em armazenamento controlado e vincular versões imutáveis à prévia e ao pedido. | **Não.** Armazenamento de arquivos visuais e manifesto ainda não implementados. |
| A falta de fotos pode produzir espaços vazios ou imagens genéricas enganosas. | Preservar composição sem imagens e inserir apenas material adequado e confirmado. | **Parcial.** Os layouts atuais funcionam sem fotos; integração condicional do kit ainda falta. |

## 4. Criação de prévias e sites

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| Geração livre pode inventar informações ou tornar o resultado imprevisível. | Gerar HTML determinístico a partir de fatos confirmados, com validação e proteção do conteúdo inserido. | **Sim.** A geração atual segue essa regra. |
| Pouca diferenciação visual entre negócios. | Manter três layouts como base e adaptar cores, fotos, logo e composição ao material real da unidade. | **Parcial.** Os três layouts existem; identidade visual personalizada ainda falta. |
| Os textos de apresentação e seções são pouco personalizados. | Compor apresentação específica com fatos confirmados e permitir revisão, sem inventar história, equipe ou diferenciais. | **Parcial.** Nome, endereço e serviços vêm dos fatos; a apresentação continua baseada em textos fixos. |
| O site apresenta informações, mas oferece poucos caminhos diretos para conversão. | Adicionar botões de contato, WhatsApp, agendamento e rotas somente com destinos confirmados. | **Parcial.** Há navegação interna e telefone quando disponível; conjunto completo de ações comerciais não está implementado. |
| O criador continua voltado ao piloto de barbearias. | Adaptar qualificação, conteúdo e layouts para cada novo segmento antes de ampliar a venda. | **Não para expansão completa.** Pesquisar pet shops não torna o fluxo de criação/venda compatível com esse segmento. |
| Alterações podem deixar uma aprovação antiga valendo para um site novo. | Controlar versão do conteúdo e exigir nova prévia/aprovação quando houver mudança efetiva. | **Sim para conteúdo atual.** Controle existe; alterações visuais precisam integrar a mesma regra quando o kit for criado. |
| Não há editor livre de páginas e seções. | Permitir inicialmente ajustes simples de layout, conteúdo e seleção visual; ampliar edição apenas se a oferta exigir. | **Parcial.** Troca de layout e correções de dados existem; editor livre e controles visuais ainda não. |
| Testes dos layouts atuais não garantem qualidade de sites futuros com fotos. | Validar cada composição nova em computador/celular, com carregamento de imagens, enquadramento, links, foco e contraste. | **Parcial.** Auditorias atuais existem; testes do kit visual e piloto com material real ainda faltam. |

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
| Repetições e revogação podem causar mensagens indevidas. | Deduplicar eventos, aplicar limites, interromper contato revogado e revisar execuções de resultado incerto. | **Sim.** Proteções presentes; comportamento no canal real ainda exige homologação. |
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
| A entrega pode divergir da versão aprovada. | Congelar o conteúdo aprovado no pedido e liberar somente após pagamento confirmado. | **Sim para o HTML atual.** O congelamento de imagens ainda depende do kit visual. |
| É necessário entregar um arquivo utilizável fora do sistema. | Exportar HTML e ZIP da versão correta, incluindo todos os arquivos utilizados. | **Parcial.** HTML e ZIP atuais existem; empacotamento de fotos, logo e manifesto ainda falta. |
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
| A operação pode falhar sem aviso rápido. | Monitorar erros, filas bloqueadas, atrasos, disponibilidade e consumo, com alertas acionáveis. | **Parcial.** Eventos, tarefas e exceções existem no painel; monitoramento e alertas externos completos não. |

## 10. Validação do objetivo de vender automaticamente

| Problemas/pontos fracos | Soluções | A solução já foi implementada? |
|---|---|---|
| Uma simulação aprovada pode ser confundida com venda real. | Separar testes sintéticos de homologação de contas e de resultados comerciais reais. | **Sim para a separação.** Há simulação isolada e registros de validação; venda real automatizada não está comprovada. |
| Pesquisa, criação e atendimento podem funcionar isoladamente sem concluir uma venda. | Executar piloto acompanhado: entrada, validação, prévia, aprovação, cobrança, confirmação e entrega. | **Parcial.** A cadeia básica está conectada em código; piloto real completo permanece pendente. |
| Não há base para afirmar conversão, margem ou qualidade em escala. | Medir precisão dos leads, tempo/custo por prévia, aprovação, pagamento, entrega e solicitações de suporte. | **Parcial.** Há eventos e funil da pesquisa; medição comercial completa ainda falta. |
| Um percentual único pode esconder os bloqueios mais importantes. | Acompanhar conclusão por área e só declarar operação completa após um ciclo real estável e conferido. | **Não há percentual validado.** Esta tabela acompanha entregas e pendências sem estimar progresso artificialmente. |

## Ordem sugerida para resolver as pendências

1. **Destravar a venda real:** decidir oferta e captação, resolver o canal WhatsApp, homologar pagamentos e confirmar o agendamento na hospedagem.
2. **Melhorar o produto vendido:** implementar o kit visual, aplicar cores/fotos nos layouts, melhorar os caminhos de contato e garantir a exportação dos arquivos aprovados.
3. **Validar um ciclo completo:** acompanhar um piloto real com limites definidos, conferir a entrega e registrar custos, falhas e conversão.
4. **Ampliar somente após evidência:** automatizar domínio/hospedagem, recorrência e novos segmentos conforme a oferta e os resultados.

## Arquivos usados como referência

- [README](../README.md): escopo e funcionamento geral.
- [Pesquisa](PESQUISA.md): fontes, filtros, limites e resultados históricos.
- [Estado da implementação](STATUS-IMPLEMENTACAO.md): entregas e pendências.
- [Plano de prévias visuais](PLANO-PREVIAS-VISUAIS.md): cores, imagens, armazenamento e exportação planejados.
- [Validação](VALIDACAO.md): evidências e limites dos testes registrados.
- Código local: `discovery.py`, `research_quality.py`, `qualification.py`, `site_factory.py`, `commerce.py`, `sales_assistant.py`, `server.py`, `research_schedule.py` e configurações de publicação.

Atualize este arquivo quando uma solução for implementada ou homologada. Registrar a evidência evita marcar como concluído algo que apenas foi planejado ou configurado.
