# Plano de implementação — prévias e sites com identidade visual

Data: 7 de outubro de 2026. Atualização local: 8 de outubro de 2026. Status: implementação parcial; este plano preserva as decisões originais e as etapas pendentes. Não houve nova validação em produção.

O incremento local já estrutura referências sem baixar imagens; oferece upload administrativo de até 12 candidatos por kit (JPEG/PNG/WebP estáticos, 3 MB e 20 milhões de pixels por arquivo enviado), WebP com lado de até 1920 px, hash e remoção de metadados. A seleção ativa soma até 3,5 MB após otimização, margem para o ZIP diante do [limite de resposta de 4,5 MB das Vercel Functions](https://vercel.com/docs/functions/limitations#request-body-size). A seleção exige evidência de identidade/autorização e texto alternativo; usa até seis fotos com capa mínima de 800 × 450 px e logo opcional. Paleta sugerida exige confirmação. Os três layouts mantêm fallback, a prévia protege as imagens por token/validade/versão, e o pedido congela HTML e manifesto para site e ZIP. Mudar o visual ativo exige nova aprovação.

Arquivos ficam privados junto ao banco local ou no Vercel Blob privado quando `BLOB_READ_WRITE_TOKEN` estiver configurado; na nuvem sem token o upload fica indisponível. A loja Blob ainda não foi provisionada/validada. A auditoria visual local passou nos três layouts com imagens sintéticas, em computador/celular. Upload pelo cliente no portal, recorte/reordenação manuais, seleção automática, SEO avançado, backup de imagens e piloto com material real permanecem pendentes.

## Resultado esperado

Pesquisa escrita + kit visual da unidade → composição do site → conferência → aprovação da versão → entrega com os mesmos arquivos.

O kit deve reunir cores, logo e até seis fotos utilizáveis, com origem, vínculo com a unidade e situação de uso. A ausência de fotos adequadas mantém uma prévia bem composta com o fallback atual, sem preencher espaços com imagens de outro negócio.

## Base existente e decisões

- Reaproveitar `discovery.py`, a fila com retomada, `site_factory.py`, o cadastro JSON, o painel e o portal do cliente. Sem troca de framework, banco ou reconstrução do fluxo comercial.
- `extract_public_page` já encontra `og:image` e `img src`, mas grava URL e descrição juntas em `details.value`. Separar os campos e preservar a leitura dos registros antigos.
- O renderer tem três layouts e exige fatos confirmados. Acrescentar identidade visual mantendo esses critérios e a marcação de demonstração.
- O JSON em `leads.data` permite campos opcionais, sem nova tabela nesta etapa. Registros antigos seguem funcionando.
- Neon guarda metadados; arquivos ficam em armazenamento de objetos. Proposta: Vercel Blob privado, compatível com o backend Python. A criação e a conexão do armazenamento ficam para a implementação, após conferir acesso, limites e condições da conta; este plano não ativa serviços nem custos.
- Acrescentar Pillow para validar, orientar, reduzir e analisar imagens. Usar o SDK oficial do armazenamento somente onde necessário; sem serviço de IA obrigatório para a primeira versão.

## 1. Contrato do kit visual e persistência

Adicionar `visual` opcional ao cadastro, com:

- `palette`: cores observadas, fonte, método, situação/confiança e tokens efetivamente escolhidos para fundo, texto, destaque e painel. Aceitar somente HEX validado, nunca CSS arbitrário.
- `assets`: ID, tipo pretendido, página de origem, URL de referência, data da coleta, evidência de identidade, situação de uso, evidência da autorização/licença quando aplicável, dimensões, formato, hash e chave do arquivo quando houver processamento permitido.
- `selection`: IDs do logo, capa e galeria; texto alternativo e ponto de enquadramento de cada imagem selecionada.
- `status` e pendências específicas, permitindo distinguir pesquisa incompleta de falha técnica ou falta de autorização.

Manter identidade, autorização e qualidade como verificações independentes. Uma fonte pública ou seleção no painel não confirma automaticamente nenhuma delas. Não guardar bytes, Base64, credenciais ou URLs assinadas temporárias no cadastro.

Aceite: cadastros antigos continuam renderizando; dados inválidos são rejeitados; novos candidatos não apagam escolhas já confirmadas.

## 2. Coleta visual integrada à pesquisa

- Executar depois da identificação da unidade e triagem de site; não enriquecer visualmente todo resultado descoberto.
- Reaproveitar páginas e perfis já encontrados antes de iniciar consultas adicionais. Extrair imagens de apresentação, `img`/`srcset` e logo/imagens em dados estruturados quando houver vínculo suficiente.
- Limite inicial: até 12 referências únicas por negócio; aproveitar as páginas do orçamento atual. Não ampliar silenciosamente o volume diário.
- Registrar metadados primeiro. Buscar/processar arquivos somente quando a fonte permitir esse tratamento; não usar download como mecanismo para contornar restrições de plataforma.
- Instagram/Facebook acessíveis ajudam como referências. Login exigido, bloqueio ou fonte indisponível gera pendência; não prometer captura integral nem contornar acesso.
- Fotos do Maps seguem fluxo próprio, respeitando condições de armazenamento e atribuição. Não copiar indiscriminadamente para o armazenamento/ZIP. O erro 403 é o último resultado registrado anteriormente, não uma nova verificação deste plano.
- Salvar progresso por candidato e retomar apenas falhas. Problemas visuais não apagam fatos nem tornam um comércio sem site confirmado por dedução.

Aceite: homônimos/unidades distintas não compartilham imagens; retomada não duplica referências; falhas aparecem separadas dos resultados válidos.

## 3. Processamento, seleção e armazenamento

Concentrar processamento em um pequeno módulo `brand_assets.py`, chamado pela pesquisa e pelo upload. Sem nova fila ou arquitetura genérica de provedores; respeitar os checkpoints e limites do trabalho existente.

- Primeira versão: JPEG, PNG e WebP estáticos; rejeitar SVG e arquivos animados. Upload inicial até 3 MB por arquivo e limite explícito de 20 milhões de pixels, verificado antes da decodificação completa.
- Conferir formato real, dimensões, decodificação, tempo e bytes. Para URLs, validar DNS/IP e cada redirecionamento com as proteções existentes; só HTTPS público, sem redes internas. Não confiar só na extensão ou no cabeçalho recebido.
- Corrigir orientação e reencodar sem metadados de localização; produzir variantes limitadas para capa e galeria. Definir largura/altura no HTML e carregar imagens abaixo da capa sob demanda.
- Deduplicar por hash; reaproveitar processamento por hash e versão da transformação. Deduplicação visual aproximada/IA fica para quando duplicatas reais justificarem isso.
- Priorizar logo/arte oficial para a paleta; fachada como referência secundária. Extrair poucas cores de uma miniatura, descartar transparência e propor combinações legíveis. Dominância de cor em cabelo/pele/filtro não confirma a marca.
- Classificação automática usa contexto, legenda, resolução e proporção. Assunto, identidade duvidosa ou autorização indefinida ficam pendentes; não prometer reconhecer semanticamente toda foto sem um modelo visual.
- Ativar no máximo um logo e seis fotos autorizadas e adequadas. Foto pequena pode servir em galeria, sem ser ampliada como capa. O cliente pode substituir por material próprio.
- Guardar arquivos com nomes imutáveis baseados em hash, em armazenamento privado. Rota de leitura resolve IDs controlados pela aplicação, nunca uma chave arbitrária enviada pelo navegador.
- Limpeza considera referências de prévias e pedidos: nenhum arquivo vinculado a uma entrega pode ser removido por expiração de rascunho. Inicialmente, limpar somente uploads órfãos comprovados, sem exclusão agressiva automática.

Aceite: imagem corrompida, enorme, URL interna e formato disfarçado falham de maneira controlada; reprocessar o mesmo arquivo não cria cópias; uma foto rejeitada não entra no site.

## 4. Composição nos três layouts

Modificar `site_factory.render_site` para consumir a seleção visual normalizada e um contexto simples de caminhos dos assets. O renderer não baixa, analisa ou transforma imagens durante a abertura da página.

- Aplicar tokens de cor aos elementos existentes, substituindo cores fixas que prejudiquem a identidade. Validar contraste de texto, botões e foco, ajustando cores de apoio sem apresentar ajustes como cores oficiais.
- Inserir logo quando disponível, capa com enquadramento definido e galeria opcional; preservar composição sem imagens. Evitar cartões ou seções vazias.
- Adaptar os três layouts ao material disponível. Sugerir layout a partir da quantidade/formato das fotos e preferência registrada; permitir troca simples.
- Acrescentar chamada de contato/agendamento apenas com destino confirmado. Não inventar preços, avaliações, equipe, histórico ou serviços para completar o layout.
- Manter fatos verificados, escaping, foco acessível, movimento reduzido, demonstração privada e bloqueio de versão final não aprovada.

Aceite: cada layout funciona sem kit, com logo, com uma foto e com galeria; celular tem enquadramento e texto legíveis, sem rolagem horizontal.

## 5. Painel e portal do cliente

- Uma área recolhível “Identidade visual” no detalhe do comércio: amostras de cores, miniaturas, origem e pendências. Ações: selecionar capa, ordenar/remover fotos, corrigir cores/enquadramento e enviar arquivo.
- Permitir aprovação da paleta proposta sem rotulá-la como identidade oficial observada. Mostrar a origem da sugestão.
- Upload administrativo autenticado; upload do cliente só pelo portal válido e após a validação já exigida no fluxo. Reutilizar proteção de requisições, controle de versão e limites; não criar endpoint anônimo irrestrito.
- No portal, permitir fornecer/substituir arquivos e registrar a declaração de autorização de uso. Preservar a revisão exigida quando já existir pedido.
- Upload de candidato e alterações de evidência não selecionada não invalidam a prévia. Cor, foto ativa, enquadramento, ordem ou texto alternativo que mudem o site incrementam `content_version`, limpam aprovação/proposta e exigem nova prévia.
- Requisições concorrentes/desatualizadas não sobrescrevem escolhas atuais; conferir versão/revisão dentro da operação de gravação.

Aceite: aprovar uma versão antiga falha; seleção visual efetivamente alterada invalida a aprovação; adicionar referência não usada preserva a versão aprovada.

## 6. Mesmos arquivos na prévia, publicação e ZIP

- Prévia: URLs da aplicação incluem o token opaco da prévia; cada leitura de imagem valida token, validade, versão e pertencimento ao kit. O token não é herdado automaticamente da URL do HTML.
- Site publicado: leitura vinculada ao `site_token` e ao manifesto congelado do pedido, sem exigir sessão do painel. Não usar URLs assinadas que expiram dentro do HTML salvo.
- Antes da publicação, conferir disponibilidade dos arquivos e congelar no pedido o manifesto de IDs/hashes/caminhos da versão aprovada, junto ao HTML já salvo atualmente.
- ZIP: incluir `index.html`, pasta `assets/` e manifesto/LEIA-ME com versões e procedência aplicável. Renderizar com caminhos relativos para funcionar sem a aplicação ou o armazenamento remoto.
- Exportação de demonstração continua marcada como demonstração; entrega final mantém os critérios atuais de aprovação e pagamento. Ambas usam o mesmo conteúdo e seleção de assets da respectiva versão.
- Se faltar arquivo essencial, não publicar/entregar silenciosamente um resultado diferente do aprovado. Registrar falha recuperável e retomar sem duplicar pedido.

Aceite: trocar o perfil original não muda a imagem entregue; uma nova edição do cadastro não altera o site antigo; ZIP aberto localmente exibe todas as imagens; acesso a assets de outra prévia falha.

## Ordem de entrega e validação

1. Contrato visual + persistência + validações + coleta estruturada, mantendo compatibilidade.
2. Processamento e armazenamento + upload administrativo + seleção de paleta/fotos.
3. Integração dos layouts + painel simples + versionamento visual.
4. Portal + rotas de assets + publicação congelada + ZIP completo.
5. Auditoria visual e piloto com cinco barbearias corretamente identificadas, somente se houver material suficiente; falta de acesso/material não vira sucesso presumido.

Reaproveitar os testes existentes com dados fictícios e provedores simulados. Cobrir limites de imagem/URL, vínculo com a unidade, autorização, fallback, versão/aprovação, concorrência, acesso por token e exportação. Atualizar o teste que atualmente exige ausência de `<img>` para preservar esse comportamento apenas quando não houver assets selecionados.

Validar navegador em 1440×1000 e 390×844: carregamento real das imagens, enquadramento, overflow, teclado, erros de página, links e ZIP. Na nuvem, validar persistência após reinício/deploy e isolamento entre negócios, usando ambiente de teste antes da produção.

Medir tempo por prévia, consultas/downloads, bytes por kit, reaproveitamento, fotos descartadas, pendências e correções necessárias. Não declarar percentual de qualidade ou ganho de vendas antes do piloto conferido.

## Dependências externas e fontes

O desenvolvimento local e os testes simulados podem avançar sem novas credenciais. A persistência online depende do armazenamento conectado e autorizado; coleta específica depende da disponibilidade e das condições de cada fonte. Quando não existir material utilizável, o responsável fornece arquivos ou a prévia usa o fallback identificado, sem bloquear toda a pesquisa.

- [Vercel Blob: SDK, incluindo Python](https://vercel.com/docs/vercel-blob/using-blob-sdk)
- [Vercel Blob: armazenamento privado e entrega autenticada](https://vercel.com/docs/vercel-blob/private-storage)
- [Pillow: tratamento e limites de imagens](https://pillow.readthedocs.io/en/stable/reference/Image.html)
- [Google Places: políticas de conteúdo e atribuição](https://developers.google.com/maps/documentation/places/web-service/policies)

O planejamento original não alterou serviços externos. O incremento descrito no topo foi implementado apenas no código local; nenhuma infraestrutura de produção foi alterada ou validada nesta atualização.
