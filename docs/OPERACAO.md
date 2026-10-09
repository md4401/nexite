# Operação da Nexite

Revisão local em 8 de outubro de 2026. A infraestrutura e os estados comerciais abaixo foram registrados nas validações anteriores; não foram reconsultados em produção nesta revisão. Execute os comandos a partir da raiz do projeto.

## Instalação online registrada

A produção usa Vercel e Postgres no Neon. O domínio `agendaiclinica.com` está registrado na Hostinger, com DNS apontado à Vercel; `www.agendaiclinica.com` está configurado para redirecionar ao domínio raiz. A hospedagem continua na Vercel, sem migração para a Hostinger. O endereço canônico é `https://agendaiclinica.com`; o acesso HTTPS foi validado em computador e celular. Veja `NUVEM.md` para o estado e `GUIA-ATIVACAO.md` para as pendências de venda. O painel online exige o usuário definido em `VITRINE_OPERATOR_USERNAME` e a senha privada configurada na hospedagem. A cópia local dessa configuração está em `.env.vercel`, ignorado pelo Git; não distribua esse arquivo.

A pesquisa online está habilitada com limite de cinco negócios a cada 24 horas. O workflow `.github/workflows/nexite-worker.yml` chama o worker a cada hora e também permite execução manual. O segredo `NEXITE_CRON_SECRET` do GitHub corresponde ao `CRON_SECRET` da Vercel; após uma rotação, atualize ambos. O `vercel.json` prevê quatro chamadas alternativas por dia: 00h10, 06h10, 12h00 e 18h10 UTC. O vencimento configurado controla quando um novo lote começa. Pesquisas longas salvam o progresso e continuam na próxima execução. As vendas reais permanecem desativadas.

Os comandos de backup abaixo atendem somente ao SQLite local. Não fazem backup do Neon. A migração preservou o SQLite original e uma cópia anterior à mudança; o banco online passa a receber os novos dados independentemente. A retenção de recuperação do Neon e um destino de backup externo ainda precisam ser definidos.

## Configuração local

O `.env` é opcional e fica ao lado de `server.py`. O carregador lê apenas linhas `CHAVE=VALOR`, comentários que começam com `#` e valores entre aspas correspondentes. Ele não executa comandos nem expande `$VAR`. Valores já definidos no ambiente do processo têm prioridade. Mantenha `.env` privado; o Git ignora esse arquivo.

No PowerShell:

```powershell
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
notepad .env
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe server.py
```

Para iniciar do zero, crie o ambiente antes da instalação:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Abra `http://127.0.0.1:8788`. O modo local dispensa senha somente quando `VITRINE_OPERATOR_PASSWORD` não está configurada e o servidor escuta em loopback. Se houver senha no ambiente ou `.env`, o painel local também a exige. Não encaminhe essa porta diretamente à internet.

## Segredos e requisitos para acesso remoto

Preencha somente credenciais de serviços que foram configurados pelo responsável. Para iniciar em uma interface não local, são obrigatórios:

- `VITRINE_OPERATOR_PASSWORD`, com pelo menos 16 caracteres;
- `VITRINE_SESSION_SECRET`, com pelo menos 32 caracteres;
- `VITRINE_PUBLIC_BASE`, a origem HTTPS pública; em produção está configurada como `https://agendaiclinica.com`.

O operador administra suas contas, credenciais, permissões, oferta e orçamento. Não compartilhe `.env`, tokens, senhas ou segredos em chamados e registros.

Uma instalação remota deve ficar atrás de um proxy reverso com TLS. Mantenha a porta do servidor acessível somente ao proxy e preserve o cabeçalho `Host` público encaminhado. Configure `VITRINE_PUBLIC_BASE` com a mesma origem HTTPS pública. Exemplo de inicialização do processo em uma máquina cuja rede e firewall já permitem acesso apenas pelo proxy:

```powershell
.\.venv\Scripts\python.exe server.py --host 0.0.0.0 --port 8788
```

O HTTPS termina no proxy; a aplicação não configura certificados, DNS, firewall nem autenticação do proxy. O operador da instalação é responsável por manter esses controles e o processo da aplicação ativos.

Quem abre o endereço principal sem estar logado vê a página pública, com o botão do formulário; o painel fica em `/painel`, que pede usuário e senha. O painel usa HTTP Basic com o usuário em `VITRINE_OPERATOR_USERNAME` (padrão `admin`) e a senha em `VITRINE_OPERATOR_PASSWORD`. Para dar acesso a mais pessoas sem dividir a mesma senha, preencha `VITRINE_OPERATORS` com pares `nome:senha` separados por vírgula (por exemplo `ana:senha-da-ana-123456, bia:senha-da-bia-123456`); cada senha precisa de pelo menos 16 caracteres e não pode conter vírgula, e um par com senha menor é ignorado. Cada confirmação fica registrada com o nome de quem entrou. Para tirar o acesso de alguém, apague o par e publique de novo. Vinte senhas erradas do mesmo endereço em um minuto bloqueiam esse endereço por um minuto em todo o serviço. Configure a autenticação adicional do proxy e controles de acesso da rede conforme a operação exigir.

## Formulário, WhatsApp e pagamento

O fluxo disponível começa em `/comece`. O responsável informa os dados e autoriza contato. A declaração não confirma a identidade: o portal privado só deve confirmar o telefone quando o cliente iniciar a conversa no WhatsApp com a mensagem que contém o token. O webhook `/webhooks/whatsapp` confere a assinatura e o número configurado antes de validar o cadastro e registrar a autorização.

Com a oferta aprovada, automação habilitada e condições de operação real configuradas, o cliente abre o portal, confere a demonstração e aprova aquela versão. A aprovação cria uma tarefa de checkout. O retorno do checkout não confirma pagamento; `/webhooks/mercadopago` verifica a assinatura e a aplicação consulta o pagamento ao provedor antes de registrar a confirmação. A tarefa de entrega só publica a versão aprovada após essa confirmação. Os callbacks de produção usam `https://agendaiclinica.com/webhooks/whatsapp` e `https://agendaiclinica.com/webhooks/mercadopago`; configure-os no serviço correspondente e proteja os respectivos segredos no ambiente do servidor.

Antes da criação de um pedido, o cliente pode corrigir endereço, serviços e horário no portal até duas vezes. Cada correção gera uma nova versão e invalida a aprovação anterior. Depois que existe um pedido, uma correção é registrada como exceção para análise humana e não altera automaticamente o pedido.

## Pesquisa programada e backup diário

No `.env`, `VITRINE_WHATSAPP_NUMBER` é o número público que recebe a mensagem iniciada pelo cliente, com país e DDD, somente dígitos. `WHATSAPP_PHONE_NUMBER_ID` é o identificador da Meta e não substitui esse número. O token `WHATSAPP_VERIFY_TOKEN` é um segredo escolhido para a verificação do webhook; ele não é o access token da API.

O passo a passo das decisões e contas do responsável está em `GUIA-ATIVACAO.md`. Preserve o `.env` existente para manter a chave do Maps já configurada.

Em instalações novas, a pesquisa programada começa desativada; configurações já salvas são preservadas. Em **Configurações**, habilite a automação global e depois a opção de pesquisar novos negócios automaticamente. O intervalo pode ser de 6 a 168 horas (24 horas por padrão), com limite de 1 a 20 negócios por pesquisa (5 por padrão). A cidade e o segmento usados são os configurados no painel. Uma pesquisa nova não começa enquanto outra estiver na fila ou em execução.

Com o servidor e a rotina de operações ativos, o sistema tenta criar uma cópia diária do SQLite em `data/backups/` (ao lado do banco configurado), sem substituir a cópia do mesmo dia. Essa cópia fica na mesma máquina; ela não substitui backups externos, controle de acesso ou teste de restauração, que continuam sob responsabilidade do operador.

Para operação real, além dos três requisitos remotos, o responsável precisa configurar as credenciais necessárias ao canal e ao provedor de pagamento, `VITRINE_MP_COLLECTOR_ID`, a oferta e `VITRINE_LIVE=1`. Deixe `VITRINE_LIVE=0` durante configuração e validação. Os segredos no `.env.example` estão vazios; não há versão de API presumida.

O sistema ainda não configura cobrança recorrente da mensalidade, templates de início de conversa, atendimento com LLM, revisões de conteúdo e escopo além das correções de dados descritas acima, domínio próprio, DNS ou publicação em hospedagem externa. A entrega atual disponibiliza o site pela rota `/site/<token>` deste servidor. Um proxy pode encaminhar essa rota, mas isso não equivale a provisionar hospedagem externa ou domínio do cliente. Essas etapas dependem de decisão, contas e trabalho do responsável antes de serem oferecidas como concluídas.

## Cópia e restauração do banco

O comando de cópia usa a API de backup do SQLite e valida a integridade do arquivo criado. O destino precisa ainda não existir. Guarde as cópias em local protegido e separado do computador quando a política de dados permitir.

```powershell
New-Item -ItemType Directory -Force backups | Out-Null
.\.venv\Scripts\python.exe operations.py backup --source data\vitrine.sqlite3 --target backups\vitrine-2026-10-06.sqlite3
```

Para restaurar, pare o servidor primeiro. O destino também precisa ainda não existir; a ferramenta nunca substitui um arquivo existente. Confira a cópia antes de retomar a operação.

```powershell
.\.venv\Scripts\python.exe operations.py restore --source backups\vitrine-2026-10-06.sqlite3 --target data\vitrine-restaurada.sqlite3
```

Depois de conferir a restauração, mova o banco escolhido para o caminho de operação com o servidor parado. A ferramenta não renomeia o banco ativo nem decide qual cópia deve ser usada.

## Cópia externa e restauração

- O workflow `backup.yml` exporta todas as tabelas em JSON todos os dias como artefato privado do repositório por 30 dias. O mesmo workflow confere se a produção responde e se o ciclo automático rodou nas últimas 13 horas; quando não, a execução falha e o GitHub avisa por e-mail. Ele lê o banco com a URL guardada no segredo `NEXITE_DATABASE_URL` do GitHub.
- **A URL do banco existe em dois lugares:** nas variáveis privadas da Vercel e nesse segredo do GitHub. Ao trocar a senha da role `nexite_app`, atualize os dois; se só a Vercel for atualizada, a cópia semanal falha.
- Para exercitar a restauração sem tocar na produção: baixe o artefato (`gh run download <execução> -D copia`) e rode `python tools/restore_check.py --backup copia/<pasta>`. A ferramenta reconstrói a cópia num banco temporário e lê os dados pelo próprio aplicativo. Exercitado em 8 de outubro de 2026 com a primeira cópia: 13 tabelas, 19 cadastros e 16 pesquisas legíveis.
- O artefato contém telefones de quem preencheu o formulário. Quem tem acesso ao repositório tem acesso à cópia.
