# Nexite — operação de venda de sites

Piloto para **barbearias de Osasco sem site próprio identificado**. Interface em HTML/CSS/JavaScript; backend Python com SQLite para operação local e PostgreSQL conectado ao Neon na versão online. As dependências Python estão em `requirements.txt`; a interface não exige framework. O modelo comercial responde por regras fixas; a extração de pesquisa por LLM é opcional.

## Iniciar

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe server.py
```

Abra http://127.0.0.1:8788 ou execute `Iniciar-Vitrine.cmd`. Os dados ficam em `data/vitrine.sqlite3`. A configuração privada opcional fica em `.env`, carregada sem executar comandos. Variáveis do processo têm prioridade. A chave do Maps cadastrada pelo painel passa a ser persistida nesse arquivo privado.

**Infraestrutura registrada:** Vercel, Neon e domínio `agendaiclinica.com`. A validação de 7 de outubro de 2026 registrou 16 leads e vendas desativadas; esses números e estados não foram consultados novamente nesta revisão local de 8 de outubro. A cópia SQLite local foi preservada. Veja [NUVEM.md](docs/NUVEM.md) para o estado da infraestrutura e [VALIDACAO.md](docs/VALIDACAO.md) para os limites dos testes. A fila pode gerar prévias e registrar pendências; mensagens e checkout dependem de aprovação da oferta e credenciais reais. `.env`, banco de clientes e backups não fazem parte do ZIP de distribuição.

## Organização da pasta

Execute os comandos deste README e dos guias a partir da raiz do projeto.

| Local | Conteúdo |
|---|---|
| Raiz | Backend Python, iniciador local, dependências e configurações de publicação. |
| `web/` | Interface: páginas, estilos, scripts e ícone. |
| `api/` | Entrada da aplicação na hospedagem. |
| `docs/` | Guias, estado da implementação, validação e plano atual de prévias visuais. |
| `migrations/` | Esquema SQL inicial do banco PostgreSQL. Não é executado automaticamente ao iniciar a aplicação. |
| `datasets/` | Extratos públicos de CNPJ e metadados de origem usados na pesquisa. |
| `tools/` | Gerador dos extratos de CNPJ. |
| `public/` | Única pasta de arquivos estáticos da hospedagem; contém `robots.txt`. |
| `tests/` | Testes de backend e auditorias de navegador. |
| `reports/` | Relatórios JSON das três auditorias de navegador. |
| `test-output/` | Capturas de tela e demais evidências locais de testes; ignoradas pelo Git. |
| `archives/` | Pacotes ZIP anteriores, preservados como arquivos históricos; ignorados pelo Git. |
| `data/` e `backups/` | Banco local e cópias privadas; ignorados pelo Git. |

As pastas ocultas de ferramentas, ambientes de dependências e arquivos privados de configuração permanecem em seus locais necessários. Os ZIPs históricos não são atualizados automaticamente com mudanças no projeto.

## Funcionalidades implementadas

- Busca pública com referências do Maps, Instagram, Facebook e web; páginas, contatos, serviços, horários, comparação de fontes, cancelamento e retomada. Conector direto do Maps mediante chave válida. Resultados incompletos não comprovam ausência de site.
- Pesquisa pode partir dos extratos de CNPJ e de perfis de agendamento, conferir domínios prováveis e registrar sinais do negócio/site. Provedores opcionais com chave complementam a pesquisa; não são necessários para a busca gratuita. Veja [Pesquisa](docs/PESQUISA.md).
- Filtro de negócios sem site próprio identificado, cadastro/importação CSV, deduplicação e proveniência. Pesquisa importada permanece como sugestão, sem inventar confirmação ou autorização.
- Qualificação de identidade, unidade, cobertura, dados essenciais e conflitos; diagnósticos separados para geração comercial.
- Três layouts responsivos (clássico, editorial e minimalista). Prévias privadas com validade e sem indexação. Atualmente usam cores fixas e não incluem fotos; paleta, logo e galeria personalizados estão apenas planejados. Conteúdo depende de fatos confirmados.
- Fila comercial persistente, pausa global e individual, tarefas bloqueadas, retomada e conciliação de execuções incertas. A rotina identifica oportunidades qualificadas e aprovações atuais.
- Pesquisa recorrente configurável: 1–20 candidatos por lote, intervalo de 6–168 horas, com padrões de 5 candidatos e 24 horas. Instalações novas começam com a rotina desligada. O workflow do GitHub prevê chamadas horárias; `vercel.json` prevê quatro chamadas diárias (00h10, 06h10, 12h00 e 18h10 UTC). Chamadas do worker não equivalem a novos lotes: o vencimento, a fila e os limites controlam a execução.
- Página `/comece` para pedidos voluntários; portal privado por token com expiração. O formulário registra declarações pendentes. A mensagem iniciada pelo cliente no WhatsApp valida o telefone antes de confirmar os dados declarados e a autorização.
- Aprovação vinculada à versão e aos valores apresentados. Correções de dados antes do pedido geram nova versão; pedidos existentes exigem conferência humana para alterações.
- Assistente comercial determinístico para preço, manutenção, aprovação, pagamento, entrega e encaminhamento humano. Não utiliza LLM. Revogação por mensagem interrompe o contato. Janela de 24 horas, limites diário/global e por cliente.
- Adaptadores oficiais de WhatsApp e Mercado Pago implementados, incluindo assinatura de webhooks, deduplicação, acompanhamento de entrega de mensagens e consulta autoritativa do pagamento. Credenciais presentes não significam integração validada em produção.
- Pedido com valores imutáveis; pagamento conferido por pedido, moeda, valor e recebedor. Redirecionamento ou comprovante não marcam um pedido como pago.
- Entrega de HTML final e ZIP pelo próprio servidor após pagamento confirmado e aprovação. Conteúdo final fica registrado no pedido; domínio e hospedagem externa não são provisionados automaticamente.
- Backup diário local, ferramenta de cópia/restauração sem sobrescrever destinos, autenticação do operador quando configurada, validação de origem e formulários públicos protegidos.
- Simulação completa isolada disponível em **Propostas → Automação → Simular fluxo**, sem clientes reais, cobrança ou envio. O relatório não representa uma venda real.

## Fluxo

1. **Buscar negócios** encontra candidatos e registra evidências. As sugestões ainda precisam de confirmação suficiente para gerar uma proposta confiável.
2. Em **Oportunidades**, confira pesquisa, fontes, layout e pendências. A seção **Site, fila e portal** reúne os controles comerciais.
3. O interessado solicita o site em `/comece` e confirma o telefone pelo WhatsApp oficial. A captação de interessados é separada da pesquisa de telefones públicos.
4. Com a rotina ativa e dados elegíveis, a fila gera a prévia. O cliente revisa e aprova a versão no portal.
5. Com operação real configurada, a fila prepara checkout, aguarda confirmação do provedor e entrega o site aprovado.
6. **Propostas** mostra automação, tarefas, pedidos, conversas e exceções. **Configurações** controla oferta, limites e pesquisa agendada.

Contatos encontrados na pesquisa não autorizam prospecção fria por WhatsApp. O fluxo atual recebe conversas iniciadas por clientes e responde dentro da janela permitida. Não inicia campanhas com templates.

## O que ainda exige ativação ou desenvolvimento

| Área | Pendência |
|---|---|
| Operação comercial | Aprovar preço, escopo, manutenção, revisões, suporte, termos e orçamento. Instalações novas usam exemplos de R$ 497 de implantação e R$ 79 mensais. Cadastros existentes preservam sua configuração; o registro antigo de R$ 39 mensais não é o padrão do código. As decisões preenchidas no guia de ativação precisam ser conciliadas e aprovadas antes da oferta real. |
| WhatsApp | Credenciais ausentes no registro de 7 de outubro, sem nova consulta nesta revisão. Configurar conta/número oficial, webhook e validar o canal real; templates aprovados para iniciar conversas e contato fora da janela ainda não estão disponíveis. |
| Pagamento | Credenciais Mercado Pago ausentes no registro de 7 de outubro, sem nova consulta nesta revisão. Configurar recebedor e webhook e validar pagamentos/estornos reais antes do piloto. |
| Infraestrutura | Produção Vercel + Neon registrada online na validação anterior. Domínios próprios por cliente, hospedagem externa, backup externo e contabilidade de cobrança por revisões adicionais ainda não estão implementados. |
| Recorrência | Pesquisa depende das opções de automação e pesquisa habilitadas no painel. Cobrança recorrente, inadimplência e renovação de mensalidade ainda não foram implementadas. |
| Captação | Divulgar formulário/WhatsApp por canais autorizados; contatos pesquisados não recebem mensagens automaticamente. |
| Escala | Provedor de busca mais robusto, orçamento por integração, retenção/exclusão de dados, observabilidade e recuperação operacional ampliada. |
| IA e criação avançada | LLM para extração de pesquisa é opcional e só foi testado com respostas simuladas. Atendimento livre por LLM, kit visual com fotos/cores, editor livre e registro automático de domínio ainda não foram implementados. |
| Validação real | Não houve envio de mensagens nem movimentação de dinheiro. Testes com provedores simulados não confirmam credenciais, aprovação de contas ou conversão comercial. Os lotes reais anteriores estão documentados com suas datas; esta revisão local não revalida a produção nem os resultados atuais. |

## Testar

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Os testes usam bancos temporários e provedores simulados. As auditorias `tests/audit.cjs`, `tests/discovery_audit.cjs` e `tests/commerce_audit.cjs` usam Playwright externo apenas no desenvolvimento; gravam seus relatórios JSON em `reports/` e capturas em `test-output/`. Nenhum teste precisa enviar mensagens, pagar ou publicar fora do computador.

## Arquivos principais

- `server.py`: HTTP, persistência, rotas privadas/públicas e integração dos fluxos.
- `discovery.py` / `research_schedule.py`: pesquisa e agendamento limitado.
- `registry.py` / `enrichers.py`: extratos de CNPJ e fontes opcionais de pesquisa.
- `tools/build_registry.py`: atualização dos extratos; `.github/workflows/registry.yml` agenda sua reconstrução mensal.
- `qualification.py` / `site_factory.py`: validação e três layouts.
- `commerce.py` / `sales_assistant.py` / `providers.py`: fila, portal, pedidos, respostas e adaptadores.
- `simulation.py`: fluxo isolado com provedores falsos.
- `operations.py` / `envconfig.py`: backup, restauração, configuração e requisitos de produção.
- `web/`: interface sem dependências de frontend.
- [Estado da implementação](docs/STATUS-IMPLEMENTACAO.md): funcionalidades entregues e pendências atuais.
- [Mapa de melhorias](docs/MAPA-MELHORIAS.md): tabelas de problemas, soluções e estado de implementação por área.
- [Pesquisa](docs/PESQUISA.md): funcionamento e limites. [Guia de ativação](docs/GUIA-ATIVACAO.md): tarefas do responsável.
- [Plano de prévias visuais](docs/PLANO-PREVIAS-VISUAIS.md): próximo trabalho para cores e fotos; ainda não implementado.
- [Operação](docs/OPERACAO.md): ativação e manutenção. [Validação](docs/VALIDACAO.md): evidências e limites dos testes.
- `migrations/schema.sql`: esquema PostgreSQL da aplicação.
