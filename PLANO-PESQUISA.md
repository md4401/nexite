# Plano de melhoria da pesquisa — Nexite

Escopo: pesquisa e qualificação de barbearias de Osasco. Implementado em 7 de outubro de 2026; a validação e a publicação estão registradas em `VALIDACAO.md`. As vendas permanecem desativadas.

## Objetivo e referência

Entregar oportunidades corretas com menos consultas, evitando misturar unidades, excluir negócios por páginas de terceiros ou considerar uma busca indisponível como evidência de ausência de site.

Referência disponível: lote concluído `3bdaae61843ec331`, com 55 consultas, 7 páginas lidas, 5 candidatos, 2 novos cadastros e 1 atualização. Dois candidatos foram excluídos por site próprio encontrado ou possível. O lote não tem classificação humana suficiente para medir precisão. A falha 403 da Places API corresponde ao último teste registrado, não a uma nova verificação neste planejamento.

Reaproveitar `discovery.py`, `qualification.py`, `research_schedule.py`, a fila com lease e retomada, o armazenamento JSON existente e `web/research.js`. A primeira versão não exige novos serviços, framework, tabelas nem aumento do volume diário.

## 1. Criar a referência de qualidade

- Preparar uma amostra conferida de 30 negócios, incluindo candidatos incluídos e excluídos, homônimos, unidades distintas, site próprio, diretórios, plataformas de agendamento e fontes indisponíveis. Não inventar rótulos para negócios não conferidos.
- Usar casos fictícios determinísticos nos testes; manter a avaliação de negócios reais separada e protegida.
- Registrar consultas efetivamente feitas, reaproveitamentos, tentativas, duração por etapa, resultado e motivo de descarte.
- Separar candidato descoberto, negócio identificado, oportunidade sem site identificado e oportunidade pronta para prévia. Contar cadastros não mede qualidade comercial.

Entrega: relatório de referência e testes que reproduzem os erros conhecidos. Arquivos principais: `tests/test_discovery.py`, `tests/test_discovery_cloud.py` e `tests/test_qualification.py`.

Aceite: todos os casos conhecidos têm resultado esperado explícito; precisão real permanece sem percentual até existir conferência humana.

## 2. Corrigir identidade e classificação de site

### Identidade da unidade

- Usar Place ID compatível quando disponível. Na ausência dele, combinar nome com endereço e/ou telefone, incluindo contexto de cidade e unidade.
- Telefone isolado não identifica uma unidade: redes podem compartilhar atendimento. Nome e cidade isolados não autorizam fusão automática.
- Normalizar acentos, abreviações usuais de endereço e telefone brasileiro; registrar divergências relevantes, especialmente número do imóvel.
- Perfis oficiais e links entre fontes reforçam o vínculo. Similaridade do nome produz um candidato, não uma confirmação.
- Quando houver mais de uma correspondência plausível, manter pendência de identidade e não atualizar um cadastro arbitrário nem criar outra duplicata automaticamente.

### Presença de site

| Resultado | Regra | Ação |
|---|---|---|
| Site próprio confirmado | Página com vínculo suficiente à unidade, por identidade ou referência oficial; disponibilidade registrada separadamente | Excluir do piloto |
| Possível site | Domínio plausível, mas vínculo insuficiente | Fazer verificação direcionada; manter fora da importação elegível até resolver |
| Nenhum site identificado | Verificações mínimas concluídas, sem site vinculado e sem dúvida impeditiva de identidade | Importar como oportunidade com evidências e data |
| Inconclusivo | Consultas essenciais falharam, orçamento acabou ou identidade continua ambígua | Retomar somente o que falta |

Diretórios, redes sociais, hubs de links e plataformas de agendamento são tipos de fonte, não prova de site próprio. A lista de domínios conhecidos ajuda, mas não deve ser o único critério. Site oficial inacessível continua registrado como possível/confirmado conforme o vínculo; falha de acesso não vira ausência de site.

Entrega: regras pequenas nas funções existentes `matching_lead`, `result_matches`, `website_filter`, `import_candidate` e nos critérios de `qualification.evaluate`.

Aceite: unidades distintas permanecem separadas; fontes de terceiros não excluem negócios como site confirmado; nenhuma indisponibilidade produz ausência confirmada; fatos manuais, autorizações e aprovações permanecem preservados. A classificação de ausência continua sendo “nenhum site identificado”, sem promessa de certeza absoluta.

## 3. Pesquisar em etapas e parar quando houver resposta suficiente

Fluxo: descobrir → identificar unidade → verificar site → enriquecer candidatos elegíveis → priorizar.

- Adiar consultas de serviços, preços e horários até concluir a triagem de identidade/site.
- Ler primeiro a fonte com maior chance de resolver a dúvida. Seguir links oficiais encontrados antes de iniciar novas buscas genéricas.
- Encerrar o enriquecimento comercial quando existir site próprio confirmado; registrar a evidência e o motivo.
- Para um dado ausente ou conflitante, gerar uma consulta específica em vez de repetir o pacote inteiro.
- Começar com até 3 consultas web de triagem por candidato, além da descoberta. Identidade ambígua pode consumir consultas adicionais dentro do orçamento total. Esse número inicial será ajustado com a amostra, sem sacrificar a verificação mínima.
- Manter os limites globais de 60 consultas e 5 candidatos por lote durante o piloto. Falta de orçamento resulta em inconclusivo, nunca em aprovação automática.
- Persistir etapa, consultas concluídas, candidato ativo e páginas pendentes nos checkpoints existentes. Retomada não deve repetir enriquecimentos concluídos nem importações.
- Gravar checkpoints após cada unidade concluída, sob a proteção do lease existente. Não marcar uma consulta em andamento como concluída. Versão do fluxo e campos novos são opcionais para ler registros antigos; preservar resultados parciais e orçamento já consumido pelos jobs anteriores.
- Uma interrupção salva progresso; candidato descartado libera o restante do orçamento para os demais.

Aceite: fixture com site confirmado encerra antes do enriquecimento; pausa/retomada produz o mesmo resultado que a execução contínua, sem importações duplicadas; cancelamento e concorrência entre workers continuam protegidos.

## 4. Reaproveitar evidências recentes e tratar falhas

- Reutilizar dados recentes já registrados em `lead.discovery`, com fonte, data, versão das regras e validade. Não considerar a data de reaproveitamento como nova consulta à fonte.
- Proposta inicial para dados web cujo reaproveitamento seja permitido: validade de 7 dias, com nova verificação de site antes de preparar uma oferta quando a evidência estiver vencida. Ajustar a validade conforme campo/fonte; dado novo ou conflitante invalida o reaproveitamento relacionado.
- Dentro de cada lote, deduplicar consultas equivalentes e URLs, preservando parâmetros que identificam o negócio. Só remover parâmetros conhecidos de rastreamento.
- Não guardar ausência como resultado válido quando houve erro. Uma busca completa sem resultados é diferente de uma busca indisponível.
- Em 403 de configuração, registrar o bloqueio e evitar chamadas repetidas ao mesmo serviço no lote. Em falhas temporárias, aplicar espera progressiva e número limitado de tentativas, respeitando o prazo do worker.
- Manter controles de leitura pública, redirecionamento seguro, robots e cancelamento. Não aumentar paralelismo do buscador nesta primeira entrega.
- Reaproveitar o mecanismo persistente de limites existente para coordenar o provedor entre invocações GitHub/Vercel sobrepostas; deduplicação dentro de um job não substitui limite compartilhado.
- Para Google Places, aplicar as regras específicas de armazenamento e atribuição; não copiar todo o retorno para um cache genérico. O Place ID pode ser preservado conforme a política aplicável.

Aceite: segunda avaliação com evidência válida reduz chamadas; evidência vencida é consultada novamente; erro não fica armazenado como “sem site”; cache não mistura fontes, unidades, versões das regras ou cidades. Reaproveitamento exige identidade da unidade compatível e mantém URL/data originais.

## 5. Cobertura por bairro e apresentação simples

- Rotacionar uma lista de bairros validada de Osasco pelo agendador existente. Registrar a última pesquisa e os identificadores encontrados por área; evitar a repetição diária do mesmo conjunto.
- Bairro serve para organizar cobertura, não para substituir conferência da cidade/endereço. A busca geral continua como alternativa.
- Separar confiança de identidade, confiança da verificação de site e prioridade comercial. Apresentar categorias explicáveis, sem porcentagem de probabilidade não calibrada.
- Prioridade comercial considera dados essenciais disponíveis, contato público e possibilidade de criar uma proposta útil; não estima capacidade de pagamento.
- No painel, mostrar situação, motivo, fonte/data e próxima ação. Expor detalhes da pesquisa sob demanda, sem acrescentar outro painel complexo.
- Informar “fonte lida”, “referência indexada” e “indisponível” separadamente. Instagram/Facebook via busca pública não equivalem a acesso completo às plataformas.

Entrega: ajustes em `research_schedule.py`, `qualification.py` e `web/research.js`, usando estilos e componentes existentes.

Aceite: cobertura avança entre áreas; cartões explicam o resultado; filtros e detalhes funcionam em computador e celular; resultados anteriores continuam legíveis.

## 6. Validar e publicar gradualmente

1. Concluir cada etapa em mudanças pequenas e executar os testes correspondentes.
2. Garantir testes de homônimos, filiais, telefone compartilhado, endereço conflitante, diretório desconhecido, site fora do ar, consulta vazia versus falha, orçamento, cache vencido, retomada e concorrência.
3. Exercitar persistência e retomada em branch temporária Neon; não executar testes destrutivos na produção.
4. Manter campos novos como metadados JSON compatíveis. Se surgir necessidade comprovada de nova tabela, preparar migração própria e testá-la antes de produção.
5. Antes da troca de fluxo, concluir ou pausar explicitamente jobs antigos; versionar os novos resultados e não reinterpretar pesquisas antigas como verificadas pelas novas regras.
6. Criar backup e publicar na Vercel. Conferir autenticação, saúde, worker e interface em 1440×1000 e 390×844.
7. Rodar primeiro um lote real de 5 negócios e conferir todos os resultados, inclusive descartados, depois ampliar a amostra revisada até 30. Comparar com a referência antes de aumentar volume.
8. Reverter a versão publicada se houver fusão incorreta de unidade ou falso resultado causado por falha. Preservar evidências para corrigir a causa; rollback de código não deve apagar cadastros.

Não alterar preços, credenciais, consentimento ou ativação de vendas nesta implementação.

## Métricas de aceite do piloto

- Nenhuma fusão incorreta de unidades nos casos controlados e na amostra conferida.
- Nenhuma consulta com erro interpretada como ausência de site.
- Nenhum erro de classificação nos casos fictícios de regressão. No primeiro lote real, qualquer fusão errada ou falsa confirmação de site impede ampliar o volume e exige correção.
- Na amostra real ampliada, meta provisória de pelo menos 90% de acerto entre candidatos classificados como elegíveis, com resultados inconclusivos contados separadamente. Informar numerador, denominador e falsas exclusões; amostra pequena não comprova precisão em escala.
- Comparar consultas por oportunidade elegível e por oportunidade pronta para prévia, incluindo custo de tentativas e reutilizações.
- Medir falso positivo (elegível apesar de site próprio) e falsa exclusão (diretório confundido com site) na amostra revisada, incluindo descartados.
- Buscar redução inicial de pelo menos 30% das consultas no mesmo conjunto de casos, como meta experimental, mantendo a qualidade observada. Sem prometer esse resultado antes do teste.
- Resultados explicáveis, sem erros de navegador nem transbordamento no celular.

## Dependências e ordem de entrega

Implementar na ordem 1 → 2 → 3 → 4 → 5 → 6. A primeira publicação útil reúne identidade, classificação e triagem antecipada; reaproveitamento e cobertura entram depois de sua validação.

O núcleo pode ser desenvolvido com as ferramentas atuais. A integração direta do Maps depende da autorização da chave pelo responsável. Campos adicionais podem alterar a cobrança: avaliar o custo antes de ampliá-los. Não adicionar provedor pago nem elevar quotas nesta etapa.

Fontes técnicas: [Text Search e campos da Places API](https://developers.google.com/maps/documentation/places/web-service/text-search), [políticas de Places](https://developers.google.com/maps/documentation/places/web-service/policies). Não existe garantia de obter todas as informações ou de comprovar a inexistência absoluta de site.
