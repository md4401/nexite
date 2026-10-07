# Guia de ativação — tarefas do responsável

Conferido em 6 de outubro de 2026. O sistema está em validação local. Criar contas e preencher credenciais não conclui o desenvolvimento nem comprova vendas automáticas em produção.

## 1. Aprovar o produto, o suporte e o orçamento

Preencha as decisões abaixo; depois eu configuro a oferta, os textos e os limites no sistema. Os preços atuais do painel são provisórios.

```text
   Nome da operação: Nexite
   Titular responsável e contato: Miguel Diniz n° de whatsapp: 11912460802
   Preço de criação do site: R$ 349,99 e 4,99 por alteraçao extra.
   Mensalidade, se houver: 60 por mes ou 3 por dia
   O que está incluído na criação: hospedagem, dominio, criaçao do site e até 3 alteraçoes gratis. 
   Número de revisões incluídas:
   Domínio: incluído, pago à parte ou não oferecido no piloto: icluido,só se a pessoa pagar. e é passado para a pessoa após a configuraçao.
   Hospedagem: onde o site ficará e por quanto tempo:host a definir e ficara pelo tempo que a pessoa pagar
   Telefone/e-mail e horário de suporte humano: telefone, já mencionado a cima. email: mdinizmarques1@gmail.com
   Regras de cancelamento e reembolso: cancelamento a qualquer momento porem reembolso somente em até 15 dias
   Orçamento mensal máximo de hospedagem, APIs e anúncios:
   Responsável pela emissão fiscal, quando aplicável:
```

Para o piloto, sugiro uma oferta de criação de site institucional com conteúdo confirmado, versão aprovada e entrega pelo servidor. A mensalidade automática, o registro de domínio e a hospedagem externa de cada cliente ainda precisam de implementação antes de serem vendidos como automáticos. A redação dos termos e da privacidade depende dessas decisões e da identidade da operação; eu preparo as páginas para sua revisão.

## 2. Disponibilizar hospedagem permanente

Uma opção compatível para o piloto é a [Railway](https://railway.com/). Crie sua conta, confira plano e cobrança por uso, defina o orçamento e habilite o faturamento escolhido. Não é necessário comprar domínio para o primeiro teste: podemos começar pelo endereço público da hospedagem.

Eu preparo e publico a aplicação, configuro HTTPS, senha do painel, armazenamento persistente, uma instância sempre ativa e cópia externa do banco. Na arquitetura atual, o banco e os arquivos gerados precisam sobreviver às atualizações. O volume persistente atende essa necessidade; backup externo continua necessário. Você escolhe uma conta/destino separado para essas cópias e autoriza seu custo/acesso.

Se quiser domínio próprio da operação, escolha o nome, consulte a disponibilidade e registre na sua titularidade pelo [Registro.br](https://registro.br/). Eu configuro o DNS depois. Isso é separado do domínio de cada barbearia.
Fontes: [volumes da Railway](https://docs.railway.com/volumes), [cobrança da Railway](https://docs.railway.com/pricing/plans), [registro de domínio](https://registro.br/ajuda/registro-de-novos-dominios/).

## 3. Preparar o WhatsApp oficial

1. Entre com sua conta administrativa no [Meta for Developers](https://developers.facebook.com/).
2. Crie/configure um aplicativo para usar WhatsApp Business Platform/Cloud API e vincule o portfólio empresarial correto. Os nomes das telas podem variar conforme a conta.
3. Use primeiro o número de teste oferecido pela Meta. Cadastre seu telefone como destinatário de teste e conclua a confirmação solicitada.
4. Para produção, escolha preferencialmente um número dedicado, sob seu controle, capaz de receber a verificação. Se já estiver no WhatsApp Business, confira a opção de coexistência/migração disponível na sua conta antes de alterar o cadastro atual.
5. Conclua as verificações empresariais, aprovação de nome e faturamento que o painel exigir para sua operação.
6. Obtenha o Phone Number ID, o segredo do aplicativo e a versão de API usada. O token temporário serve para testes iniciais; para operação contínua, configure o token de servidor com os ativos e permissões necessários.
7. Com a hospedagem pronta, registre o callback `https://SEU-ENDERECO/webhooks/whatsapp`, usando o mesmo verify token definido no servidor, e assine os eventos de mensagens. Eu confiro também a vinculação do aplicativo à conta WhatsApp.
8. Do telefone de teste, inicie uma conversa e confira comigo recebimento, resposta, cancelamento e transferência para humano.

Mapeamento de configuração privada:

| Campo | Valor |
|---|---|
| `META_APP_SECRET` | Segredo do aplicativo Meta |
| `WHATSAPP_PHONE_NUMBER_ID` | ID da Meta, diferente do telefone público |
| `WHATSAPP_ACCESS_TOKEN` | Token autorizado para o canal |
| `WHATSAPP_API_VERSION` | Versão da API adotada, conferida no painel/documentação |
| `WHATSAPP_VERIFY_TOKEN` | Segredo que geramos e repetimos na configuração do webhook |
| `VITRINE_WHATSAPP_NUMBER` | Telefone público com país e DDD, somente dígitos |

Eu posso preparar a configuração e verificar os callbacks. Login, confirmação por SMS/ligação, dados empresariais, aceite de termos e cobrança pertencem a você. Não envie segredos no chat.

Fontes: [exemplos oficiais da Meta](https://github.com/fbsamples/whatsapp-api-examples), [documentação oficial no Postman](https://www.postman.com/meta/whatsapp-business-platform/overview).

## 4. Preparar o Mercado Pago

1. Entre na conta que efetivamente receberá as vendas e conclua as verificações solicitadas pelo provedor.
2. Abra [Suas integrações](https://www.mercadopago.com.br/developers/panel/app) e crie uma aplicação para pagamentos online com Checkout Pro, compatível com a integração via Preferences API existente no sistema.
3. Prepare as credenciais e contas do ambiente de teste seguindo o roteiro oficial da sua integração. As credenciais de produção ficam separadas.
4. Depois de termos o endereço público, abra a aplicação, entre em Webhooks e configure `https://SEU-ENDERECO/webhooks/mercadopago` no ambiente correspondente.
5. Selecione o evento de pagamentos, salve e obtenha o segredo de assinatura.
6. Guarde o access token em `MERCADOPAGO_ACCESS_TOKEN` e o segredo em `MERCADOPAGO_WEBHOOK_SECRET`. Eu obtenho/confiro o identificador da conta recebedora e configuro `VITRINE_MP_COLLECTOR_ID`.
7. Faça comigo a compra de teste orientada pelo provedor, incluindo casos aprovado e recusado. Eu valido valor, moeda, recebedor, pedido, notificações repetidas e entrega. Simular um webhook sozinho não comprova uma compra completa.
8. Só depois dessa validação usamos as credenciais de produção em um piloto autorizado.

Fonte: [notificações do Checkout Pro](https://www.mercadopago.com.br/developers/pt/docs/checkout-pro-preferences/payment-notifications).

## 5. Conferir a autorização da chave do Maps

A chave já está preservada no `.env`; não precisa enviá-la novamente. Eu verifico a integração. Se a conta negar a consulta, você entra no [Google Cloud Console](https://console.cloud.google.com/), seleciona o projeto da chave, habilita **Places API (New)**, vincula faturamento válido e confere restrições compatíveis com chamadas do servidor. Não é suficiente habilitar somente o mapa JavaScript do navegador.

Defina quotas e alertas de gastos. Um alerta de orçamento não deve ser tratado como bloqueio automático de cobrança. Eu configuro também os limites de pesquisa da aplicação e testo a consulta autorizada.

Fontes: [configuração Places API](https://developers.google.com/maps/documentation/places/web-service/get-api-key), [segurança das chaves](https://developers.google.com/maps/api-security-best-practices).

## 6. Escolher como os interessados entram

O fluxo já implementado é: interessado entra em `/comece`, informa os dados, autoriza o contato e inicia a conversa pelo botão do WhatsApp. Escolha como divulgar essa entrada: anúncio, perfil próprio, parceiros ou convite pessoal autorizado. Defina a verba caso escolha anúncios; eu preparo a página e o percurso de conversão.

A lista pesquisada é usada para encontrar oportunidades, identificar ausência de site e personalizar a proposta. Um telefone público encontrado no Maps não representa autorização para receber mensagens. A política do WhatsApp exige opt-in; para iniciar conversas ou escrever fora da janela de 24 horas, exige templates aprovados. Essa modalidade de campanha ainda precisa ser implementada no nosso sistema, além da aprovação da Meta.

Fonte: [política oficial do WhatsApp Business](https://whatsappbusiness.com/policy/).

## 7. Autorizar e acompanhar o piloto

1. Confirme a oferta e os limites de gastos depois dos testes.
2. Comece com poucos interessados que autorizaram o contato, mantendo o piloto em barbearias de Osasco. Sugestão inicial: pesquisar cinco negócios por dia.
3. Comprove o percurso inteiro: cadastro, validação do telefone, conteúdo, prévia, aprovação, pagamento confirmado e site entregue.
4. Confira no seu celular a qualidade do site e a clareza da oferta. Acompanhe pedidos de suporte, desistências e reembolsos que exijam sua decisão.
5. Compare receita, taxas, hospedagem, aquisição e tempo de suporte. Eu acompanho erros, filas e recuperação e ajusto o sistema.
6. Só aumente volume depois de estabilidade e resultado comercial observados. O plano prevê cinco vendas reais e 14 dias de observação como evidência inicial; isso é meta de validação, não promessa de conversão.

Durante a preparação, mantenha `VITRINE_LIVE=0` e a automação pausada. A ativação depende da validação técnica, contas, oferta e autorização do piloto. Os testes com provedores devem ser organizados em ambiente controlado; não basta trocar a variável para experimentar.

## O que continua comigo

Publicação da aplicação, configuração técnica das integrações, testes, configuração de segurança, DNS, backup/restauração, páginas de oferta/privacidade aprovadas e evolução do código. Também permanecem pendentes assinatura recorrente, provisionamento automático de domínio/hospedagem do cliente, campanhas por templates e operação em escala, conforme o escopo escolhido.

Use o `.env` existente ou as variáveis privadas da hospedagem. Não substitua o arquivo atual por `.env.example`: isso apagaria configurações existentes. Senhas, tokens, segredos, documentos e dados bancários não devem ser enviados nesta conversa.
