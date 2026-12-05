# Spec Delta

## Purpose

Permite que o navegador de quem visita o site de um restaurante converse com o assistente daquele restaurante, como convidado ou como cliente identificado pelo próprio restaurante, sem nunca escolher o restaurante ou o cliente pelo que vem na requisição.

## ADDED Requirements

### Requirement: Sessão de convidado
O sistema MUST abrir uma sessão em `POST /widget/sessions` quando receber só a `restaurant_key` de um restaurante. Nesse caso, ele cria um cliente convidado daquele restaurante, sem restrições, e responde `201` com o token da sessão, a validade dela, o nome do restaurante e os dados do cliente (`name`, `restrictions` e `is_guest`).

#### Scenario: Primeira visita
- **WHEN** a página da Cantina da Nonna, numa origem permitida, envia `POST /widget/sessions` com a chave pública do restaurante e sem `customer_token`
- **THEN** o sistema responde `201` com o token da sessão e um cliente com `is_guest` verdadeiro e `restrictions` vazia
- **AND** o cliente convidado pertence à Cantina da Nonna

#### Scenario: Chave inexistente
- **WHEN** a requisição traz uma `restaurant_key` que não pertence a nenhum restaurante
- **THEN** o sistema responde `401` e nenhum cliente é criado

### Requirement: Sessão de cliente identificado pelo restaurante
Quando `POST /widget/sessions` receber também um `customer_token`, o sistema MUST abrir a sessão para o cliente do token, criando-o no restaurante na primeira entrada e atualizando nome e restrições nas seguintes. O token é um JWT HS256 assinado com o segredo do widget do restaurante, com `sub` (o `external_id`), `name`, `restrictions` e `exp` obrigatórios. Um token recusado MUST NOT criar nem alterar cliente.

#### Scenario: Primeira entrada do cliente
- **WHEN** a página envia a chave da Cantina da Nonna e um `customer_token` válido, assinado com o segredo dela, com `sub` `cli-ana`, `name` "Ana" e `restrictions` `["sem lactose"]`
- **THEN** o sistema responde `201` com uma sessão da `cli-ana`, `is_guest` falso e `restrictions` igual a `["sem lactose"]`
- **AND** a Cantina da Nonna passa a ter a cliente `cli-ana`

#### Scenario: Restrições atualizadas pelo restaurante
- **WHEN** a `cli-ana` já existe com `["sem lactose"]` e entra com um token que traz `["sem lactose", "vegetariano"]`
- **THEN** a sessão e o cadastro da Ana passam a ter as duas restrições

#### Scenario: Assinatura inválida
- **WHEN** o `customer_token` foi alterado ou assinado com outro segredo
- **THEN** o sistema responde `401` e nenhuma sessão é aberta, nenhum cliente é criado e nenhum cliente é alterado

#### Scenario: Token de outro restaurante
- **WHEN** o `customer_token` foi assinado com o segredo de outro restaurante e enviado com a chave da Cantina da Nonna
- **THEN** o sistema responde `401`

#### Scenario: Token expirado ou sem validade
- **WHEN** o `customer_token` está expirado ou não tem `exp`
- **THEN** o sistema responde `401`

#### Scenario: Dados do cliente fora do formato
- **WHEN** o `customer_token` é bem assinado, mas traz 21 restrições, uma restrição vazia ou `name` vazio
- **THEN** o sistema responde `401` com a mesma mensagem da assinatura inválida, sem criar nem alterar cliente

#### Scenario: Identificador de um convidado
- **WHEN** o `sub` do `customer_token` é o `external_id` de um convidado da Cantina da Nonna
- **THEN** o sistema responde `401` e o convidado não muda

### Requirement: Validade da sessão
A sessão MUST valer por no máximo 7 dias. Quando ela nasce de um `customer_token`, MUST expirar no máximo junto com esse token. Uma sessão expirada ou adulterada MUST ser recusada com `401` em todas as rotas do widget.

#### Scenario: Sessão adulterada
- **WHEN** uma rota do widget recebe um token de sessão com a assinatura alterada
- **THEN** o sistema responde `401`

#### Scenario: Sessão de cliente identificado
- **WHEN** a sessão é aberta com um `customer_token` que expira em 1 hora
- **THEN** a validade devolvida para a sessão não passa dessa 1 hora

### Requirement: Restaurante e cliente vêm da sessão
As rotas do widget, exceto a abertura de sessão, MUST exigir a sessão no header `Authorization: Bearer`. O restaurante e o cliente MUST ser lidos da sessão assinada, e nenhum campo do corpo, da rota ou da consulta MUST escolher outro restaurante ou outro cliente.

#### Scenario: Requisição sem sessão
- **WHEN** `POST /widget/messages` é chamado sem o header `Authorization`
- **THEN** o sistema responde `401` e nenhum LLM é chamado

#### Scenario: Conversa de cliente de outro restaurante
- **WHEN** uma sessão da Cantina da Nonna pede o histórico de uma conversa de um cliente de outro restaurante
- **THEN** o sistema responde `404`

### Requirement: Origem permitida
Toda rota do widget MUST conferir o header `Origin` contra a lista de origens permitidas do restaurante, comparando esquema, host e porta exatamente. Origem ausente, fora da lista ou lista vazia MUST resultar em `403`, antes de qualquer cliente ser criado ou LLM ser chamado.

#### Scenario: Origem permitida
- **WHEN** a Cantina da Nonna permite `http://localhost:8030` e a requisição vem dessa origem
- **THEN** a requisição segue normalmente

#### Scenario: Site de terceiro
- **WHEN** uma página em `http://outro-site.com` usa a chave pública da Cantina da Nonna
- **THEN** o sistema responde `403` e nenhum cliente convidado é criado

#### Scenario: Requisição sem origem
- **WHEN** a requisição não traz o header `Origin`
- **THEN** o sistema responde `403`

#### Scenario: Restaurante sem origens cadastradas
- **WHEN** o restaurante não tem nenhuma origem permitida
- **THEN** toda requisição do widget desse restaurante recebe `403`

### Requirement: CORS liberado só nas rotas do widget
As rotas sob `/widget` MUST responder ao preflight e às requisições de outras origens com os headers que permitem a chamada pelo navegador, sem uso de cookies. As demais rotas MUST NOT devolver headers de permissão de CORS.

#### Scenario: Preflight do widget
- **WHEN** o navegador envia `OPTIONS /widget/messages` com `Origin: http://localhost:8030`
- **THEN** a resposta permite a origem, os métodos e o header `Authorization`

#### Scenario: Rota do restaurante chamada de outra origem
- **WHEN** o navegador envia `OPTIONS /restaurants` com qualquer `Origin`
- **THEN** a resposta não traz `Access-Control-Allow-Origin`

### Requirement: Consulta do cliente da sessão
O sistema MUST devolver em `GET /widget/me` o nome do restaurante e o `name`, as `restrictions` e o `is_guest` do cliente da sessão, lidos do banco no momento da consulta.

#### Scenario: Restrições do token mais recente
- **WHEN** a Ana entra de novo com um token que traz `["vegetariano"]` e o widget consulta `GET /widget/me`
- **THEN** a resposta traz `["vegetariano"]`

### Requirement: Restrições do convidado
O sistema MUST permitir que a sessão de um convidado substitua a lista inteira de restrições dele em `PUT /widget/me/restrictions`, com as mesmas regras de formato do cadastro de clientes: até 20 itens de até 100 caracteres, sem itens vazios, sem espaços nas pontas e sem repetidos.

#### Scenario: Convidado marca restrições
- **WHEN** o convidado envia `{"restrictions": ["sem glúten", "alergia a amendoim"]}`
- **THEN** o sistema responde `200` e as próximas respostas do assistente consideram as duas restrições

#### Scenario: Restrição inválida
- **WHEN** o convidado envia uma restrição vazia ou mais de 20 restrições
- **THEN** o sistema responde `422` e as restrições não mudam

### Requirement: Restrições do cliente cadastrado só para leitura
A sessão de um cliente identificado pelo restaurante MUST NOT alterar as restrições dele. `PUT /widget/me/restrictions` nessa sessão MUST responder `403` com uma mensagem em português dizendo que as restrições vêm do cadastro no restaurante.

#### Scenario: Cliente cadastrado tenta mudar as restrições
- **WHEN** a sessão da `cli-ana` envia `PUT /widget/me/restrictions` com `{"restrictions": []}`
- **THEN** o sistema responde `403` e a Ana continua com `["sem lactose"]`

### Requirement: Mensagem pelo widget
O sistema MUST receber mensagens em `POST /widget/messages` com `content` (de 1 a 2000 caracteres) e `conversation_id` opcional. A resposta MUST ser `201` com `id`, `conversation_id`, `user_message`, `ai_message` e `created_at`. Valem as regras do assistente: restrições lidas do banco, validação antes da entrega, resposta segura, histórico e `503` na falha do LLM.

#### Scenario: Primeira mensagem do convidado
- **WHEN** um convidado com a restrição "sem glúten" envia "tem massa?" sem `conversation_id`
- **THEN** o sistema cria uma conversa nova para ele e responde `201` com a resposta aprovada, que não recomenda massa de trigo

#### Scenario: Conversa de outro cliente
- **WHEN** a sessão envia o `conversation_id` de uma conversa de outro cliente, inclusive do convidado do mesmo navegador
- **THEN** o sistema responde `404`

#### Scenario: Provedor de LLM indisponível
- **WHEN** a Groq falha durante a resposta
- **THEN** o sistema responde `503` com mensagem em português e a conversa não ganha nenhuma troca

### Requirement: Histórico paginado pelo widget
O sistema MUST listar em `GET /widget/conversations/{conversation_id}/messages` as trocas de uma conversa do cliente da sessão. A lista sai em ordem cronológica, paginada por `page` (padrão 1) e `page_size` (padrão 20, máximo 100), com `items`, `total`, `page` e `page_size`.

#### Scenario: Página recarregada
- **WHEN** a conversa do cliente tem 3 trocas e o widget pede a primeira página
- **THEN** o sistema devolve as 3 trocas em ordem cronológica e `total` 3

#### Scenario: Convidado que depois se identifica
- **WHEN** o visitante conversou como convidado e depois abriu uma sessão como `cli-ana`
- **THEN** a conversa do convidado responde `404` na sessão da Ana

### Requirement: Erros do widget sem dados sensíveis
As respostas de erro das rotas do widget MUST trazer mensagens fixas em português. Elas MUST NOT conter tokens, segredos, restrições, o `external_id` recebido nem a indicação de que um cliente existe em outro restaurante. Tokens e segredos MUST NOT ser registrados em log.

#### Scenario: Token recusado por motivos diferentes
- **WHEN** um `customer_token` com assinatura inválida e outro, bem assinado, com restrições fora do formato são enviados
- **THEN** as duas respostas têm o mesmo status e a mesma mensagem
