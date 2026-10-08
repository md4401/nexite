# Pesquisa v2 — Nexite

Implementada em 7 de outubro de 2026. A mudança usa o banco e o worker existentes, sem novo serviço ou dependência.

- Identidade considera nome, cidade, endereço completo e Place ID compatível. Filiais com endereços distintos não são fundidas; dados ambíguos bloqueiam importação.
- Quatro resultados: site confirmado, possível site, nenhum site identificado e inconclusivo. Diretórios, redes sociais, agendamento e hubs são separados de sites próprios.
- Verificação de identidade/site antecede consultas comerciais. Site confirmado encerra leitura e enriquecimento. Dados ausentes recebem consultas específicas.
- Resultados recentes podem ser reutilizados por 7 dias sem renovar sua data original. Consultas iguais são deduplicadas no lote. Erros não são armazenados como ausência de resultados.
- Limite persistente coordena consultas entre workers. Bloqueio de acesso suspende tentativas daquela fonte no lote. Checkpoints preservam consultas e páginas pendentes.
- Osasco alterna cinco bairros pelo histórico completo. Formulário começa com 5 candidatos, 6 páginas por negócio, 1 página de busca e 60 consultas por lote.
- Painel apresenta filtros, motivo, próxima ação, confiança qualitativa, fonte/data/acesso e métricas sob demanda. Pesquisas antigas mantêm suas regras.
- Fatos manuais, autorizações, aprovações, preços e credenciais permanecem preservados. As vendas continuam desativadas.

## Verificação

- 142 testes locais passaram, incluindo nove testes do fluxo completo e casos de identidade, cache, falhas, retomada seletiva, evidências vencidas e intervalo compartilhado entre workers.
- Dez testes passaram em uma branch temporária do Neon, usando a role da aplicação e conexão pooled. Incluem gravação, importação, cache, retomada e reserva persistente de consultas; provedores externos foram simulados.
- Interface sintética verificada em 1440×1000 e 390×844, com quatro filtros e detalhes acessíveis, sem erros ou transbordamento.
- Comparação sintética: 36 consultas no fluxo anterior contra 10 no novo, em quatro cenários fixos. Não representa economia ou precisão comprovadas em produção.
- Backup privado da produção criado antes da publicação; nenhuma pesquisa antiga estava ativa.

O lote real de cinco candidatos terminou com 23 consultas e 11 páginas lidas. Todos ficaram inconclusivos por falta de identidade suficiente; nenhum cadastro foi alterado. O Maps retornou HTTP 403. Resultados completos em `VALIDACAO.md`. A amostra ampliada de 30 negócios e a precisão real permanecem sem validação; não há percentual comprovado. O acesso direto à Places API depende da autorização da chave no Google Cloud; pesquisas públicas continuam disponíveis.
