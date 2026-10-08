# Pesquisa automática de negócios

Revisado no código local em 8 de outubro de 2026. Resultados reais citados são registros anteriores; esta revisão não testa credenciais nem disponibilidade dos provedores.

**Incremento local:** páginas aceitas para a unidade geram referências visuais estruturadas (`url`, página de origem, descrição e tipo sugerido), até 12 URLs públicas únicas por cadastro. A pesquisa não baixa imagens, não atesta autorização e não as coloca no site. Falhas repetidas da metabusca compartilham uma espera de 5/10/20/30 segundos; o painel mostra pesquisas atrasadas e outras pendências operacionais.

A tela **Buscar negócios** consulta a internet por cidade, segmento e bairro. Executa uma pesquisa em segundo plano, mostra progresso e registra o histórico em SQLite local ou no Neon em produção.

## Disponível sem chave

- Pesquisa pública usando DDGS, com Brasil/português e limites por lote.
- Descoberta e pesquisa de perfis públicos indexados do Instagram e Facebook. Não usa Graph API nem login do operador; não acessa perfis privados ou contorna bloqueios.
- Pesquisa de referências indexadas do Google Maps, quando disponíveis, com links para consultar cada negócio. Sem chave, isso não equivale a uma consulta direta à Places API.
- Pesquisa da presença digital em outras páginas e identificação de possíveis sites próprios.
- Extração de nome, endereço, telefone, serviços e horários de trechos indexados e páginas públicas. Leitura de páginas de contato, serviços e agendamento, respeitando robots.txt. Registra e-mails, links do WhatsApp/agendamento, preços publicados e referências de imagens de `og:image`, `<img>`/`srcset` simples e dados estruturados vinculados à unidade; não baixa esses arquivos nem os copia para os sites.
- Registro do link, trecho, fonte e data. Todos os achados entram **sem confirmação**. Informações já confirmadas, autorizações, aprovações e avaliações manuais não são sobrescritas pela pesquisa.
- Comparação de valores entre domínios: concordâncias e possíveis divergências de telefone, endereço e horário ficam visíveis. Não confirma informações automaticamente.
- Pesquisa em etapas: identidade da unidade, verificação de site, leitura pública e complemento dos dados ausentes. Contatos, serviços e horários só recebem consultas adicionais para candidatos com identidade suficiente e nenhum site identificado.
- Relatório de cobertura: dez tipos de informação, dados não localizados, domínios consultados e histórico das consultas por negócio. Dados estruturados e links identificados como site oficial também ajudam a detectar sites com domínio diferente do nome.
- Lotes de até 100 negócios, até 8 bairros adicionais, profundidade configurável, fila de até 10 pesquisas, segunda tentativa em consultas com falha e retomada com resultados salvos.
- Conferência por nome, cidade e endereço completo ou Place ID compatível. Nome/cidade e telefone isolado não autorizam fusão de unidades; correspondências ambíguas ficam pendentes. Nomes genéricos e publicações sociais são descartados como candidatos.
- Evidências web válidas podem ser reaproveitadas por até 7 dias, mantendo fonte e data originais. A opção de atualização completa ignora o reaproveitamento entre pesquisas. Consultas iguais dentro do lote são deduplicadas; erros não entram no cache.
- Intervalo de consultas coordenado entre workers pelo banco existente, espera compartilhada progressiva de 5/10/20/30 segundos para falhas do provedor e suspensão da fonte no lote após bloqueio de acesso.
- Pesquisa diária alterna Centro, Presidente Altino, Bela Vista, Vila Yara e Quitaúna em Osasco, usando o histórico retido. O worker da nuvem preserva até 30 pesquisas recentes, além das pesquisas ainda ativas. Outras cidades usam busca geral.

Motores públicos podem retornar resultados incompletos, limitar requisições ou ficar indisponíveis. O histórico mostra falhas por fonte. Ausência de resultados não prova ausência de site. O operador precisa conferir a unidade correta e possíveis conflitos.

As consultas lógicas são executadas uma por vez, com intervalo básico de um segundo. Falhas consecutivas do provedor aplicam espera compartilhada de 5, 10, 20 e até 30 segundos, reiniciada após sucesso; a segunda tentativa também respeita esse intervalo. A metabusca usa Google, DuckDuckGo, Brave, Mojeek e Yahoo; pode consultar mais de um desses motores internamente. O tempo de espera por requisição é de 15 segundos. Esses cuidados reduzem pressão sobre os provedores, mas não removem bloqueios ou quotas externas.

As observações distinguem limite de requisições, acesso bloqueado, timeout, falha de conexão e falha na validação segura, quando a exceção disponibiliza esse motivo. Falhas genéricas continuam identificadas como indisponibilidade. Os históricos antigos mantêm o erro registrado; a interface traduz o nome técnico genérico. Cada nova consulta indisponível também mostra a observação no relatório do negócio. Instagram, Facebook e referências do Maps compartilham a mesma metabusca, portanto um bloqueio pode afetar todas essas fontes sem indicar indisponibilidade das plataformas em si.

## Filtro de comércios sem site

A busca importa somente negócios com identidade compatível e nenhum site próprio identificado, após duas consultas de verificação na web, cada uma em todas as páginas configuradas, concluídas sem erro. O padrão é 5 candidatos, 6 páginas por negócio, 1 página por consulta e 60 consultas por lote. A pesquisa na internet é obrigatória mesmo se outras fontes forem selecionadas. Diretórios, redes sociais, WhatsApp, hubs e plataformas de agendamento são classificados separadamente. Domínio parecido ou link oficial ainda não conferido indica possível site; uma página lida com identidade suficiente permite confirmar o vínculo. Cadastros marcados manualmente com site existente ficam fora da importação.

A identidade é aceita de duas formas. A primeira é uma fonte própria lida (site ou perfil) com nome, cidade e endereço completo. A segunda vale para quem não tem site: uma listagem pública (diretório ou plataforma de agendamento) cujo título nomeia o negócio e traz rua e número na cidade. Nesse caso a página precisa ter sido lida e o nome ter ao menos duas palavras distintivas, ou dois sites diferentes precisam concordar no endereço. Listagens com endereços diferentes deixam o resultado inconclusivo para conferência da unidade. Esse caminho não usa a Places API; com a chave recusada (HTTP 403) a busca segue apenas pela web. Todo dado importado continua como sugestão até a confirmação do operador.

Os resultados têm quatro filtros: site confirmado, possível site, nenhum site identificado e inconclusivo. Cada cartão mostra motivo, confiança qualitativa, prioridade, próxima ação e detalhes de fonte/data/acesso. Possíveis sites e resultados inconclusivos não podem ser importados manualmente pela API. Pesquisas antigas preservam suas regras e são identificadas como históricas. Registros existentes são preservados. Ausência de site encontrado é uma conclusão das consultas, não comprovação absoluta de inexistência. Evidência vencida exige nova pesquisa antes da qualificação para prévia.

Em pesquisas v2 concluídas, **Retomar inconclusivos** refaz somente os candidatos pendentes, preservando resultados e consultas bem-sucedidos. Verificações vencidas são refeitas. A retomada é uma ação manual e recebe um novo orçamento limitado; ela não cria tentativas automáticas infinitas.

## Cadastro oficial de empresas (CNPJ)

Quando `datasets/<cidade>-<segmento>.csv` existe, a pesquisa parte dele em vez de procurar nomes na web. Há extrato para dois segmentos: barbearias e pet shops (classes CNAE de comércio para animais de estimação e de banho e tosa, com "pet", "pet shop" ou "banho e tosa" no nome fantasia). O segmento digitado na busca ("Barbearias", "petshop", "Pet shops") escolhe o arquivo. As demais etapas da operação (qualificação, layouts e formulário público) continuam restritas ao piloto de barbearias. Cada arquivo é um extrato dos dados abertos de CNPJ da Receita Federal. No de barbearias: registros ativos da cidade na classe CNAE 96.02 (cabeleireiros e outros tratamentos de beleza, como atividade principal ou secundária) cujo nome fantasia contém "barbearia", "barber" ou "barbeiro". Traz CNPJ, nome fantasia, endereço, telefone e data de abertura; não traz razão social nem e-mail. `tools/build_registry.py` gera o extrato e o workflow `registry.yml` o refaz mensalmente.

Os arquivos incluídos registram 34 barbearias e 101 pet shops de Osasco, extraídos da base de setembro de 2026 em 8 de outubro de 2026. Os metadados em `datasets/*.json` identificam a origem e o mês; isso não comprova funcionamento atual de cada comércio.

Um negócio vindo do cadastro tem a identidade aceita pelo próprio registro, com confiança alta, e dispensa a consulta de identidade. A ordem é: bairro pedido primeiro, depois os mais antigos. Negócios já pesquisados ou cadastrados não se repetem. Esgotado o extrato, a pesquisa volta a procurar na web. Em uma amostra de um décimo da base de setembro de 2026, só 14 de 212 registros ativos do ramo em Osasco tinham nome fantasia; os demais (em geral MEIs) não aparecem no extrato e continuam dependendo da busca na web. Nome, endereço e telefone do cadastro entram como sugestões pendentes, como qualquer outra fonte.

## Perfis de agendamento como ponto de partida

Depois do cadastro oficial, a pesquisa completa o lote com perfis da listagem de barbearias da cidade no Booksy (hoje só Osasco está mapeada em `LISTINGS`). O perfil é mantido pelo próprio negócio e traz endereço, horários, serviços e telefone; por isso um perfil lido sustenta a identidade mesmo com nome curto. Em um lote real de quatro perfis no ambiente local, três foram importados como sugestão. A plataforma publica no perfil um endereço de site presumido que muitas vezes não existe: um domínio `.com.br` confirmado como livre pelo registro deixa de contar como possível site. Falha de leitura de uma página, timeout ou bloqueio não comprovam inexistência de um domínio `.com`.

## Sinais do negócio e do site

- **Sinais comerciais:** anos de CNPJ ativo, uso de plataforma de agendamento, perfil social, seguidores (quando a API do Instagram está configurada) e telefone público. Aparecem no motivo da prioridade; não estimam capacidade de pagamento.
- **Site com problemas:** quando há site confirmado ou possível, a pesquisa registra sinais simples (sem HTTPS, sem versão para celular, em construção, quase sem conteúdo, fora do ar). O negócio continua fora da lista de "sem site"; a informação serve para uma oferta futura de reforma de site.
- **Retorno do operador:** confirmar uma sugestão conta a favor do site de origem; remover uma sugestão automática não confirmada conta contra. Um site com três ou mais rejeições e mais rejeições que confirmações deixa de valer como evidência de identidade por listagem.
- **Medida de acerto:** o funil no painel mostra em quantos cadastros pesquisados você conferiu a presença digital e em quantos havia site, que é o erro real da pesquisa.

## Fontes opcionais com chave

Ficam desligadas até a chave existir nas variáveis privadas (`.env.example` lista os nomes). Foram testadas apenas com respostas simuladas; nenhuma foi exercitada contra o serviço real.

- `BRAVE_SEARCH_API_KEY`: busca paga usada só quando o provedor gratuito falha.
- `ANTHROPIC_API_KEY`: um modelo lê a página quando os padrões fixos não acharam endereço ou serviços. Só entra o que estiver literalmente no texto da página; o resultado continua sendo sugestão pendente. `NEXITE_LLM_MODEL` permite escolher o modelo; o padrão é `claude-haiku-4-5`, que ainda precisa estar disponível na conta.
- `INSTAGRAM_ACCESS_TOKEN` e `INSTAGRAM_USER_ID`: leitura do perfil comercial pela API oficial (bio, site e seguidores). O perfil passa a valer como fonte própria lida.

## Guia local como terceira fonte de partida

Esgotados o cadastro oficial e os perfis de agendamento, o lote é completado com a listagem de barbearias da cidade no guia Solutudo (63 entradas em Osasco na conferência de 8 de outubro de 2026). Um negócio que já apareceu no agendamento não é repetido. A entrada do guia é de terceiros: para sustentar a identidade, o nome precisa ter ao menos duas palavras distintivas ou outro site precisa concordar no endereço.

## O que a pesquisa lê e como apresenta

- **Perfil de agendamento lido por inteiro:** o cardápio de serviços com preços, a nota com o número de avaliações, os horários e o endereço vêm dos dados estruturados do perfil. Os horários saem em português ("Terça a sexta: 09:00–19:00").
- **Endereço em uma forma só:** partes repetidas e "nº" são removidos e o CEP vai para o fim. Quando a página declara o próprio endereço, um endereço solto no texto dela (em geral de um vizinho) é ignorado. Dois endereços são a mesma unidade quando rua, número e sala coincidem, qualquer que seja a redação.
- **Fontes encontradas nas últimas consultas também são lidas.** Antes ficavam só listadas; em produção isso deixava cadastros sem serviços nem horário.
- **Guias fora da lista conhecida** são reconhecidos pela palavra no endereço do site ("guia", "lista", "encontra"...) ou por um número de entrada no fim do caminho, e não contam como site do negócio.

## Sinal de atividade e domínios pelo CNPJ

- Um registro ativo no cadastro oficial não prova que o negócio está aberto. Se nenhuma referência pública atual aparece, o resultado fica inconclusivo para conferência humana e não é importado.
- Para negócios vindos do cadastro, o registro.br informa quantos domínios `.br` a empresa possui, consultando o CNPJ do estabelecimento e o da matriz. Nenhum domínio reforça "sem site"; um ou mais vira "possível site" mesmo que o endereço não se pareça com o nome do negócio.
- Um endereço `.com` só conta como inexistente quando o nome não existe no DNS. Lentidão, bloqueio ou falha temporária de DNS não removem a evidência de possível site.

## Conferência direta de domínios

Além das duas consultas de busca, a pesquisa testa até oito endereços prováveis montados a partir do nome (por exemplo `navalhadeouro.com.br` e `.com`). Para `.com.br`, consulta o registro.br: domínio livre conta como conferido; domínio registrado na mesma raiz de CNPJ do negócio confirma site próprio; domínio de outro titular só conta se a página publicada for sobre o negócio na cidade, e nesse caso vira "possível site" para conferência. Se o registro.br estiver indisponível, a conferência é interrompida sem alterar o resultado das consultas. Falhas ao abrir `.com` ficam indisponíveis e não removem evidências de possível site. Essas verificações têm seu próprio teto de oito domínios; o contador de consultas da metabusca não inclui todas as requisições HTTP auxiliares.

Uma página pública lida com nome, cidade e endereço numerado do comércio pode indicar possível site mesmo quando o domínio tem outro nome. Esse indício exige conferência e impede a importação como comércio sem site; não confirma propriedade. Diretórios e plataformas conhecidos continuam excluídos desse indício. Falhas de DNS durante a leitura também não comprovam inexistência.

## Google Maps direto

O conector usa **Places API (New), Text Search**, com máscara de campos e paginação (até 3 páginas, no máximo 60 resultados da API por consulta). O endpoint local de detalhes consulta telefone, site, horário e avaliação sob demanda; esses campos podem gerar cobrança diferente no fornecedor. A chave pode ser configurada no campo de senha da tela Buscar negócios. No ambiente local, o painel salva a chave no arquivo privado `.env` e atualiza o processo; ela não retorna nas respostas da API. Na hospedagem, configure `GOOGLE_MAPS_API_KEY` nas variáveis privadas do projeto, sem depender de arquivos temporários.

Para configuração persistente pelo ambiente, defina `GOOGLE_MAPS_API_KEY` antes de iniciar o servidor. Ative a Places API no projeto Google Cloud correspondente e restrinja a chave às APIs necessárias. A disponibilidade da chave é mostrada no painel; a conexão é verificada na próxima consulta. O aplicativo não cria conta, ativa faturamento nem configura quotas do projeto Google.

Resultados da Places API ficam na memória durante a pesquisa. Nomes encontrados no Maps são corroborados em fontes externas antes de cadastrar. O cadastro preserva o place ID e links de referência; nomes, endereços, avaliações e fotos da resposta do Maps não são copiados como fatos persistentes. As regras de uso do fornecedor continuam aplicáveis ao uso comercial da operação.

## Instalar e iniciar

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe server.py
```

Ou execute `Iniciar-Vitrine.cmd`, que prefere o ambiente `.venv` quando existente.

## Uso

1. Abra Buscar negócios e escolha cidade, segmento, bairro opcional e fontes.
2. No painel, escolha um dos lotes entre 3 e 100 negócios; o padrão é 5. A API também aceita um candidato para pesquisar um cadastro existente. É um teto de candidatos, não garantia de quantidade. Em “Ampliar a pesquisa”, ajuste bairros, páginas por negócio (1–16; padrão 6), páginas de resultados (1–3; padrão 1) e orçamento de consultas (10–500; padrão 60).
3. Mantenha “Adicionar os resultados ao painel automaticamente” para cadastrar os achados com informações pendentes. Desmarque para revisar os resultados antes de importar individualmente.
4. Acompanhe progresso, resultados e observações. Cancele se necessário. Resultados já cadastrados são mantidos ao cancelar. Novas pesquisas entram na fila; use “Retomar pesquisa” nas canceladas, interrompidas ou com falha. A retomada evita processar de novo os resultados já concluídos e concede outro orçamento de consultas igual ao configurado.
5. Abra “Dados encontrados e conferência” para ver cobertura, informações não localizadas, consultas realizadas, contatos, preços, concordâncias, divergências e páginas indisponíveis. Depois abra a oportunidade. Confira fontes, identidade e unidade; confirme individualmente as informações que verificou. Avalie a presença digital e salve sua evidência.
6. Para pesquisar um cadastro existente, use “Pesquisar negócio automaticamente” ou “Pesquisar novamente” nos detalhes.

Novas pesquisas substituem sugestões automáticas ainda pendentes pelo resultado mais recente. Fontes e informações confirmadas são preservadas. Reiniciar o servidor marca pesquisas em execução como interrompidas; elas podem ser retomadas pelo botão do painel, sem reiniciar os negócios já concluídos.

## Limites técnicos

- Um trabalhador processa a fila em ordem; até 100 candidatos por lote, até 30 resultados por consulta lógica e até 500 tentativas de consulta por execução. Um motor de metabusca pode consultar mais de um provedor internamente. Uma consulta em andamento termina antes de iniciar uma retomada. Limites existem para controlar duração e volume; a metabusca gratuita continua sujeita aos limites dos provedores.
- Dados sem vínculo suficiente com nome e cidade são descartados. Resultados de homônimos ainda exigem conferência humana; a comparação entre domínios não prova independência das fontes.
- Páginas carregadas apenas por JavaScript, que exigem login ou bloqueiam robôs podem não ser lidas. Nesse caso, preserva referências indexadas e explica a limitação. A retomada reinicia o negócio interrompido; a seleção inicial pode ser refeita se foi interrompida antes de salvar candidatos.
- A profundidade limita tentativas de leitura de URLs por negócio; páginas bloqueadas também consomem esse limite. Navegação genérica de diretórios não é tratada como agendamento do negócio; links de ação, como adicionar ao carrinho, são descartados.
- Timeouts de rede, limites de tamanho de página e restrições de redirecionamento. Fontes locais/privadas e portas arbitrárias são bloqueadas na leitura de páginas.
- Não baixa fotos nem avaliações; não envia WhatsApp, não coleta autorização automática e não publica sites.
- A prioridade é uma heurística por presença digital e variedade de fontes, sem previsão de receita ou capacidade de pagamento.
- Pesquisas em perfis públicos podem confundir unidades ou comércios com nomes semelhantes; resultados devem ser conferidos antes do uso comercial.

## Referências consultadas

- [DDGS — documentação do projeto](https://github.com/deedy5/ddgs)
- [Places API — Text Search](https://developers.google.com/maps/documentation/places/web-service/text-search)
- [Places API — Place Details](https://developers.google.com/maps/documentation/places/web-service/place-details)
- [Políticas de conteúdo da Places API](https://developers.google.com/maps/documentation/places/web-service/policies)
