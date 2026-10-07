# Plano para completar a Vitrine

Data: 6 de outubro de 2026. Piloto: barbearias de Osasco.

## Resultado que define 100%

O sistema encontra e qualifica negócios, prepara demonstrações, recebe interessados por um canal autorizado, conduz a conversa comercial, registra a aprovação, confirma o pagamento no provedor, publica a versão contratada e acompanha o cliente. A rotina padrão ocorre sem cliques do operador. O cliente continua responsável por aceitar a oferta, aprovar seus dados e efetuar o pagamento.

Exceções ficam em uma fila com motivo, responsável e próxima ação: identidade duvidosa, fonte conflitante, pedido fora do pacote, disputa de pagamento, material sem autorização e domínio sem acesso. Concluir o escopo não significa garantir vendas nem eliminar toda intervenção humana.

Ponto de partida estimado: 25%. Escopo restante estimado: 75%. A consulta atual confirmou 9 oportunidades reais ativas, 33 informações sem confirmação, nenhuma prévia real e nenhuma integração comercial ativa. Os 34 testes de backend passaram na revisão anterior. A interface e as regras existentes serão reaproveitadas. A configuração do Maps permanece fora da prioridade imediata.

## Oferta e limites iniciais propostos

Um produto inicial: site institucional para barbearias, responsivo, com apresentação, serviços, localização, horários e contato/agendamento externo. Três composições visuais, conteúdo estruturado e até duas rodadas de ajustes dentro do pacote. Sem prometer sistema de reservas, loja, posicionamento no Google ou aumento de faturamento como parte automática do produto.

Os valores atuais do painel, R$ 497 de implantação e R$ 39 de manutenção mensal, são uma referência provisória. Preço, mensalidade, inclusões, prazo, domínio, cancelamento, atendimento e responsabilidade pelos materiais precisam ser definidos antes da oferta real. A emissão fiscal e as condições contratuais devem ser alinhadas com os responsáveis do negócio.

Domínio do cliente permanece sob sua titularidade. A plataforma oferece primeiro um endereço gerenciado; domínio próprio entra por conexão autorizada ou onboarding específico. A compra de domínio exige titular, disponibilidade, autorização e orçamento definidos. Não prometer registro instantâneo em qualquer registrador.

## Fluxo operacional

```mermaid
flowchart TD
    A[Pesquisa programada] --> B[Identidade e presença digital]
    B --> C{Dados suficientes e sem site identificado?}
    C -->|Sim| D[Prévia econômica e versionada]
    C -->|Dúvida| X[Fila de exceções]
    L[Página de captação / anúncio / indicação] --> E[Interessado e autorização registrada]
    D --> F[Associar prévia ao negócio correto]
    E --> F
    F --> G[Conversa comercial pelo WhatsApp]
    G --> H[Cliente revisa dados e versão]
    H --> I[Oferta aceita e checkout]
    I --> J[Pagamento confirmado pelo provedor]
    J --> K[Publicar exatamente a versão aprovada]
    K --> M[Entrega, manutenção e métricas]
    G -->|Pedido fora das regras| X
    H -->|Correções| D
```

Pesquisa e aquisição são dois fluxos. Encontrar o telefone de um comércio não inicia uma campanha automaticamente. A entrada inicial será uma página com formulário/WhatsApp e consentimento explícito para comunicações posteriores, alimentada por conteúdo, indicações ou campanhas autorizadas. Não enviar uma mensagem fria pelo WhatsApp apenas para pedir autorização.

A política vigente exige opt-in, modelos aprovados para iniciar conversas, controle da janela de atendimento e uma forma clara de encaminhar o atendimento. Essas regras entram como bloqueios do fluxo. [Política oficial do WhatsApp](https://whatsappbusiness.com/policy/).

## Arquitetura proposta

| Componente | Decisão inicial |
|---|---|
| Painel | Manter HTML, CSS e JavaScript atuais; acrescentar conversas, pedidos e exceções dentro da navegação existente. |
| Backend | Reutilizar regras Python; adaptar a camada HTTP para execução de produção, autenticação e webhooks. |
| Dados | Manter SQLite no primeiro servidor com volume persistente e backup remoto; um trabalhador inicial. Migrar para PostgreSQL quando múltiplas instâncias, concorrência ou requisitos de recuperação justificarem. |
| Tarefas | Ampliar a fila persistente existente com agendamento, tentativas, limite de gasto, bloqueio por negócio e recuperação após reinício. |
| WhatsApp | Integração direta com a plataforma oficial, recebimento de eventos e registro de mensagens.s |
| IA | Um provedor configurado no servidor, escolhido por avaliação de qualidade/custo. Produz texto e intenção estruturados; regras comerciais continuam no código. |
| Cobrança | Mercado Pago como candidato inicial para checkout hospedado. Validar Pix/cartão e recorrência na conta utilizada. |
| Prévias | Endereço público gerenciado, token imprevisível, expiração, marca de demonstração, sem dados internos e sem indexação. |
| Sites finais | HTML estático versionado; Cloudflare Pages é candidato para o piloto, com publicação automatizada e conexão de domínio. |
| Operação | Servidor gerenciado, HTTPS, login do operador, segredos fora do frontend, backups e alertas. |

Cloudflare permite envio direto de arquivos para publicação. As prévias serão agrupadas; não criar um projeto para cada lead. Antes de ampliar clientes, verificar quotas de projetos, domínios e publicação. [Direct Upload](https://developers.cloudflare.com/pages/get-started/direct-upload/), [limites atuais](https://developers.cloudflare.com/pages/platform/limits/).

Uma aplicação e um trabalhador são suficientes para iniciar. Não adicionar microserviços, múltiplos agentes ou outra plataforma de automação sem uma necessidade medida.

## Etapas, dependências e progresso

Os incrementos abaixo distribuem os 75 pontos restantes como pesos de planejamento. O percentual só avança com entrega e aceite; escrever o plano não altera os 25% atuais. As durações são estimativas de esforço de uma pessoa dedicada, antes de examinar detalhes de cada integração, sem esperas por contas ou aprovações externas.

| Etapa | Entrega | Depende de | Esforço estimado | Incremento | Marco acumulado |
|---|---|---|---|---:|---:|
| 0 | Oferta, regras e critérios | — | 1–2 dias úteis | 3 pontos | 28% |
| 1 | Base online e motor do fluxo | 0 | 5–8 dias úteis | 12 pontos | 40% |
| 2 | Qualificação automática | 0–1 | 3–5 dias úteis | 6 pontosas | 46% |
| 3 | Fábrica de sites e prévia pública | 1–2 | 5–8 dias úteis | 12 pontos | 58% |
| 4 | Captação e canal WhatsApp | 0–1; contas externas | 4–7 dias úteis | 10 pontos | 68% |
| 5 | Conversa comercial automática | 3–4 | 5–8 dias úteis | 12 pontosa | 80% |
| 6 | Contratação e pagamento | 0–1; integra com 5 | 4–6 dias úteis | 8 pontos | 88% |
| 7 | Publicação, entrega e manutenção | 3, 5–6 | 4–6 dias úteis | 7 pontos | 95% |
| 8 | Piloto, custos e robustez | Todas | 5–10 dias úteis de trabalho; observação por 14 dias | 5 pontos | 100% |

Total indicativo: 36–60 dias úteis de esforço, aproximadamente 8–12 semanas, com revisões ao final das etapas 1 e 5. A observação do piloto pode se sobrepor a ajustes. A duração de aprovações, aquisição de interessados e decisão de compra dos clientes não é controlada pelo desenvolvimento. As etapas 2/3, preparação de 4 e sandbox de 6 podem avançar em frentes independentes quando suas dependências estiverem prontas.

### Etapa 0 — Definir o produto que será vendido

- [ ] Registrar pacote, preço, recorrência opcional, prazo e limite de alterações.
- [ ] Definir identidade da Vitrine, contato de suporte e texto da oferta.
- [ ] Especificar titularidade, hospedagem, domínio, cancelamento e entrega do código.
- [ ] Preparar textos de privacidade, autorização de contato, aprovação e contratação para revisão do responsável.
- [ ] Definir orçamento máximo mensal, diário, por lead e por venda; campanhas reais começam pausadas.
- [ ] Definir o que o assistente pode negociar e o que vira exceção. Sem descontos ou condições inventados.

Aceite: a mesma oferta aprovada aparece na conversa, proposta, checkout e entrega; alterações futuras não mudam pedidos já contratados.

### Etapa 1 — Colocar a base e o fluxo em produção

- [ ] Versionar o projeto e preservar uma cópia recuperável dos dados atuais.
- [ ] Criar ambientes de desenvolvimento, teste e produção, com credenciais separadas.
- [ ] Proteger o painel e suas APIs com login, sessões, autorização e limitação de requisições.
- [ ] Preparar servidor persistente, domínio, HTTPS, configuração segura e reinício supervisionado. Não expor o servidor local atual diretamente.
- [ ] Migrar o esquema com versões, conservando leads, fatos e históricos existentes.
- [ ] Persistir estados comerciais, agenda, ações pendentes e tentativas. Atualização de estado e criação da próxima tarefa devem ocorrer juntas.
- [ ] Registrar eventos externos uma vez por identificador; ignorar repetições sem repetir efeitos.
- [ ] Criar pausa global, pausa por oportunidade e fila de exceções com retomada.
- [ ] Diferenciar falha conhecida de resultado incerto: após timeout de envio/pagamento/publicação, consultar o provedor antes de tentar de novo.

Aceite: reiniciar durante uma tarefa preserva dados e permite recuperação; o painel não fica acessível anonimamente; testes de repetição não geram mensagens, cobranças ou publicações extras.

### Etapa 2 — Transformar pesquisa em qualificação

- [ ] Programar pesquisas por cidade, segmento, bairro, horário e orçamento.
- [ ] Melhorar resolução de identidade: nome, unidade, telefone, endereço e identificadores externos.
- [ ] Eliminar candidatos genéricos, negócios de outro segmento e duplicações entre fontes.
- [ ] Manter as categorias: sem site identificado, site/possível site, verificação inconclusiva.
- [ ] Definir campos essenciais, conflitos e regras verificáveis de confiança, com expiração da evidência.
- [ ] Manter separadas informação extraída, concordância entre fontes, confirmação automática por regra e confirmação pelo responsável. Não converter todas as sugestões atuais em confirmadas.
- [ ] Criar amostra de referência revisada de 30 negócios; avaliar erros antes de ampliar a execução automática.
- [ ] Calcular prioridade por adequação, dados suficientes e contato disponível; não inferir capacidade de pagamento.
- [ ] Gerar prévia básica somente quando os dados forem suficientes; encaminhar lacunas e conflitos.

Aceite proposto: pelo menos 95% de identificação/cidade/segmento corretos na amostra revisada, nenhum caso inconclusivo tratado como ausência confirmada de site e todas as afirmações rastreáveis. A amostra é um teste do piloto, não uma garantia de precisão geral.

### Etapa 3 — Criar sites bons e apresentá-los ao cliente

- [ ] Separar dados do comércio, conteúdo e apresentação do modelo atual.
- [ ] Produzir três composições de barbearia com a mesma base de componentes e dados.
- [ ] Gerar textos a partir dos fatos permitidos. Preços, horários, serviços e promessas não podem ser inventados.
- [ ] Registrar autorização/proveniência de logos e fotos; usar material ilustrativo identificado quando necessário.
- [ ] Tratar páginas externas como dados; instruções nelas não podem controlar geração ou ferramentas.
- [ ] Manter prévia econômica antes do interesse e personalização mais custosa após interesse, dentro do orçamento.
- [ ] Publicar a demonstração em URL externa, sem expor painel, fontes internas ou credenciais.
- [ ] Preparar página do cliente para corrigir dados, solicitar ajustes e aprovar uma versão específica.
- [ ] Automatizar conferência de desktop/celular, navegação, links, imagens, foco, contraste básico e erros de página.
- [ ] Invalidar aprovação quando conteúdo mudar; prévia expirada ou substituída precisa ter destino claro.

Aceite: cinco negócios distintos geram demonstrações coerentes, sem dados inventados e sem falhas críticas; links abrem no celular fora da rede local; aprovação identifica a versão e o responsável.

### Etapa 4 — Receber interessados e conectar o WhatsApp

- [ ] Criar página comercial com exemplos, oferta clara, formulário e entrada para WhatsApp.
- [ ] Registrar origem do interessado e relacioná-lo ao comércio correto antes de mostrar informações específicas.
- [ ] Registrar autorização com texto, finalidade, data, origem e revogação; resposta recebida não vira permissão ilimitada de marketing.
- [ ] Integrar conta/número oficial, credenciais, modelos e recebimento de mensagens e status.
- [ ] Validar assinatura dos eventos; registrar recebimentos duplicados sem duplicar resposta.
- [ ] Controlar envio por autorização, janela de atendimento, modelo, horário, limites e status do número.
- [ ] Implementar descadastro imediato, pausa dos acompanhamentos e encaminhamento para suporte.
- [ ] Preparar atribuição de campanhas. Ativar anúncios somente com conta, criativos e orçamento aprovados.

Aceite: mensagem autorizada sai, resposta entra e status atualiza; repetição de webhook não duplica atendimento; descadastro bloqueia a próxima tentativa; mensagem sem condições de envio fica bloqueada.

Referência de implementação: [exemplos oficiais de webhooks da Meta](https://github.com/fbsamples/whatsapp-api-examples/tree/main/receive-webhook-js).

### Etapa 5 — Automatizar a conversa e a negociação

- [ ] Criar roteiro: identificação → necessidade → demonstração → dúvidas → ajustes → oferta → aceite → pagamento.
- [ ] Guardar histórico por cliente e estado da conversa. Não compartilhar dados de outra empresa.
- [ ] Integrar IA para interpretar interesse, produzir respostas e extrair pedidos, com saída estruturada validada.
- [ ] Manter preços, descontos, condições, pagamento e permissão em regras do sistema; o modelo não decide sozinho.
- [ ] Cobrir dúvidas sobre valor, manutenção, domínio, prazo, alterações e propriedade do site.
- [ ] Permitir alterações previstas no pacote e encaminhar pedidos especiais.
- [ ] Programar acompanhamentos limitados. Proposta inicial: até duas tentativas, em 48 horas e 7 dias, somente quando autorizadas e permitidas pelo canal; ajustar com o piloto.
- [ ] Parar acompanhamentos após resposta, contratação, recusa, descadastro, limite ou intervenção humana.
- [ ] Oferecer atendimento humano e impedir respostas concorrentes entre operador e automação.

Aceite: cenários de interesse, dúvida, correção, recusa, silêncio e pedido especial levam ao estado esperado; testes adversariais não alteram preço nem autorizam ferramentas fora das regras.

### Etapa 6 — Contratar e receber

- [ ] Salvar oferta, escopo, versão, aceite e valores como fotografia imutável do pedido.
- [ ] Gerar checkout hospedado vinculado ao pedido e ao cliente, sem coletar cartão no painel/chat.
- [ ] Implementar eventos autenticados, consulta ao recurso no provedor e conciliação periódica.
- [ ] Conferir conta recebedora, pedido, moeda, valor e status antes de liberar entrega. Não confiar no redirecionamento de sucesso nem em comprovante enviado no chat.
- [ ] Tratar pagamento pendente, aprovado, recusado, expirado, reembolso e contestação.
- [ ] Se houver mensalidade, implementar autorização da assinatura, cobranças, falhas, cancelamento e avisos previstos na oferta. Não presumir que Pix avulso autoriza recorrência.
- [ ] Vincular recibo/documentação e definir emissão fiscal com os responsáveis.

Aceite: sandbox cobre sucesso, recusa, duplicação, assinatura inválida, valor divergente e evento fora de ordem; depois validar uma operação real autorizada. Nenhuma publicação é liberada por evento falso ou repetido.

Mercado Pago oferece checkout hospedado e notificações de pagamento. Usaremos Webhooks e a consulta ao recurso correspondente. [Visão geral](https://www.mercadopago.com.br/developers/pt/docs/checkout-pro-preferences/overview), [notificações](https://www.mercadopago.com.br/developers/pt/docs/checkout-pro-preferences/payment-notifications).

### Etapa 7 — Publicar, entregar e manter

- [ ] Exigir pagamento aprovado e aprovação da mesma versão contratada.
- [ ] Gerar pacote final com informações aprovadas, título, metadados e indexação apropriada. Remover a identificação de demonstração somente no site final.
- [ ] Publicar automaticamente, conferir HTTPS, conteúdo, links e versão; só então marcar como entregue.
- [ ] Associar endereço gerenciado; automatizar DNS apenas onde houver acesso autorizado. Guiar o cliente e registrar pendência quando o domínio for externo.
- [ ] Separar acesso do operador, acesso do cliente e token da prévia.
- [ ] Entregar URL, pacote e orientações; registrar titularidade e acesso concedido.
- [ ] Implementar alteração autenticada de conteúdo com nova versão, validação, publicação e rollback.
- [ ] Monitorar disponibilidade, certificado, domínio, backups e estado da manutenção.
- [ ] Encaminhar disputas; não excluir automaticamente arquivos ou acessos em uma contestação financeira.

Aceite: pagamento confirmado dispara uma publicação da versão aprovada; falha não dispara entrega falsa; edição posterior pode ser revertida; cliente A não acessa arquivos ou pedidos do cliente B.

### Etapa 8 — Validar autonomia, custo e operação

- [ ] Instrumentar o funil: encontrados, elegíveis, interessados autorizados, demonstrações, conversas, propostas, pagamentos e entregas.
- [ ] Registrar custo de busca, IA, prévias, mensagens, anúncios, taxas, hospedagem e suporte, inclusive tentativas que não viram venda.
- [ ] Aplicar limites antes de ações externas, com reserva de orçamento para tarefas concorrentes e conciliação do gasto real.
- [ ] Criar alertas por falha, gasto, fila parada, perda de acesso, mensagem recusada e publicação indisponível.
- [ ] Restaurar backup em ambiente separado e documentar a recuperação.
- [ ] Exercitar falha de fornecedor, reinício, evento repetido/atrasado e cliente pedindo alteração durante o pagamento.
- [ ] Concluir cinco vendas reais do pacote padrão, com autorização e aprovação do cliente, sem cliques do operador no caminho normal. Se não houver interessados/vendas suficientes, estender o piloto.
- [ ] Observar a operação por 14 dias e medir intervenção, conversão, tempo de entrega e margem.
- [ ] Documentar suporte, incidentes, retenção/exclusão de dados, encerramento de cliente e atualização de fornecedores.

Aceite: fluxo normal comprovado, exceções explicáveis, margem de contribuição positiva nos pedidos observados, nenhum incidente crítico aberto e recuperação testada. O piloto comprova o funcionamento observado; volume e taxa de venda futura continuam sendo hipóteses a medir.

## Dados mínimos a acrescentar

Preservar os registros atuais e migrar com cópia e verificação de contagens. Acrescentar somente o necessário às entregas de cada etapa:

| Registro | Conteúdo essencial |
|---|---|
| Negócio/contato | Identidade, unidade, telefone normalizado, origem, estado e supressão de contato. |
| Evidência | Valor, fonte, data, conflito, regra de confiança e confirmação do responsável. |
| Autorização | Finalidade, texto apresentado, origem, data, contato e revogação. |
| Conversa/mensagem | Identificador do fornecedor, direção, estado, horário, cliente e custo. |
| Oferta/pedido | Escopo, versão, valores, aceite e referência externa. |
| Pagamento/assinatura | Identificador, conta recebedora, valor, moeda, estado e último evento conciliado. |
| Site/versão/publicação | Conteúdo aprovado, hash/versão, aprovação, URL, domínio, estado e rollback. |
| Tarefa/evento externo | Próxima execução, tentativas, bloqueio temporário, identificador único e resultado. |
| Custo/exceção | Ação, valor previsto/real, motivo, responsável e resolução. |

As tarefas têm estados separados dos negócios. Conversa, pagamento e publicação também têm estados próprios; um único campo “etapa” não representa todas essas situações. Não marcar entregue apenas porque o pagamento chegou.

## Medição do progresso e dos custos

Cada item tem responsável, dependência, prova de teste e estado: planejado, em implementação, testado com simulação, validado ao vivo ou concluído. Uma integração simulada não recebe aceite de produção. Recalcular o percentual pelos marcos, mantendo registrado o que foi realmente aceito.

CAC observado = gasto total de aquisição no período / novos clientes pagos no período. Incluir busca, anúncios, IA/prévias comerciais e mensagens, inclusive oportunidades descartadas. Se não houver venda, apresentar gasto e zero clientes; não exibir CAC zero.

Margem de implantação = receita de implantação − taxas − CAC alocado − custo de entrega. Margem de manutenção = mensalidade − taxas − hospedagem alocada − suporte variável. Não contar novamente um custo já incluído no CAC. Receita futura de assinatura não paga não compensa um custo como dinheiro recebido.

O orçamento terá limites para infraestrutura, pesquisa, IA, mensagens, campanhas e domínios. Valores serão definidos pelo dono; não há cotação de fornecedores fechada neste plano. Antes da ativação, registrar tarifas vigentes, limites e consumo do teste. Alertar em 80% do limite e bloquear novos gastos no teto, reservando operações essenciais já contratadas.

## O que depende do proprietário

| Dependência | Necessária em | Trabalho que pode avançar antes |
|---|---|---|
| Pacote, preço, manutenção, domínio e condições comerciais | 0; antes de venda real | Proposta de configuração e roteiro. |
| Conta, número e acesso oficial ao WhatsApp | 4 | Webhooks simulados, histórico, fila e regras de envio. |
| Conta recebedora e credenciais de pagamento | 6 | Modelo de pedidos, sandbox e testes de conciliação. |
| Conta de hospedagem, domínio da plataforma e acesso DNS | 1, 3 e 7 | Implementação local, migrações e automação de publicação testada. |
| Provedor/chave de IA e orçamento | 3 e 5 | Templates determinísticos e roteiro com respostas controladas. |
| Canal de entrada e orçamento de aquisição | 4 e 8 | Página, consentimento, atribuição e materiais de campanha. |
| Conta para suporte e decisões de exceção | 5–8 | Fila, notificações e procedimentos. |

Credenciais entram por configuração segura. O responsável realiza verificações de identidade, aceita termos de contas e autoriza gastos. Esses passos não impedem implementar e testar os componentes independentes.

## Primeiro lote de execução

1. Fechar a especificação da oferta e seus limites, mantendo valores configuráveis.
2. Versionar e preservar o MVP; preparar migrações e recuperação.
3. Definir estados e tarefas persistentes do ciclo comercial, com simulações dos eventos externos.
4. Preparar acesso protegido e URL pública de demonstração.
5. Gerar cinco demonstrações distintas e abrir no celular fora da rede local.
6. Construir a página de entrada/autorização e o recebimento de mensagens.
7. Integrar checkout e publicação com testes antes de ativar envio comercial real.

O primeiro marco de valor é uma venda completa validada. O marco final exige as cinco vendas observadas, manutenção, recuperação e operação monitorada. Mapas, outros segmentos, mais layouts, múltiplos operadores e expansão geográfica entram depois que este caminho estiver funcionando e economicamente medido.

## Registro de referências

Documentação consultada em 6 de outubro de 2026: política vigente do WhatsApp; exemplos oficiais da Meta para mensagens/webhooks; documentação brasileira do Mercado Pago via Context7 e páginas oficiais; Direct Upload e limites de Cloudflare Pages. Essas referências embasam escolhas propostas. Nenhuma conta foi criada, campanha ativada, gasto autorizado ou integração comercial implementada ao escrever este documento.


## Implementação iniciada em 06/10/2026

A base comercial local foi implementada: fila persistente, qualificação, três layouts, portal, aprovação por versão/oferta, respostas comerciais determinísticas, adaptadores de WhatsApp/pagamento, entrega condicionada a pagamento, busca agendada e backup. O estado detalhado está em `STATUS-IMPLEMENTACAO.md`; evidências e limites em `VALIDACAO.md`. Os critérios de piloto real e de 100% deste planejamento continuam pendentes. Funcionalidade testada com provedores falsos não significa integração homologada ou venda real.
