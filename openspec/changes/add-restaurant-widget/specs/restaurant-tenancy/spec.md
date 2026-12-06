# Spec Delta

## MODIFIED Requirements

### Requirement: Cadastro de restaurante
O sistema MUST permitir cadastrar um restaurante informando um nome não vazio e, opcionalmente, as origens em que o widget pode rodar. A resposta devolve o id gerado, a chave pública do widget e o segredo do widget, ambos gerados pelo sistema e diferentes para cada restaurante. O segredo do widget MUST aparecer somente nesta resposta.

#### Scenario: Restaurante criado
- **WHEN** o cliente envia `POST /restaurants` com `{"name": "Cantina da Praça"}`
- **THEN** o sistema responde `201` com o `id` gerado, o `name` informado, a `widget_key`, o `widget_secret` e `widget_allowed_origins` vazia

#### Scenario: Restaurante criado com origens do widget
- **WHEN** o cliente envia `POST /restaurants` com `{"name": "Cantina da Praça", "widget_allowed_origins": ["https://cantinadapraca.com.br"]}`
- **THEN** o sistema responde `201` e o restaurante passa a aceitar o widget só nessa origem

#### Scenario: Nome vazio
- **WHEN** o cliente envia `POST /restaurants` com `name` vazio ou só com espaços
- **THEN** o sistema responde `422` e nenhum restaurante é criado

#### Scenario: Origem inválida no cadastro
- **WHEN** o cliente envia uma origem com caminho, como `https://cantina.com.br/menu`, ou com esquema diferente de `http` e `https`
- **THEN** o sistema responde `422` e nenhum restaurante é criado

#### Scenario: Credenciais diferentes por restaurante
- **WHEN** dois restaurantes são cadastrados
- **THEN** cada um recebe uma `widget_key` e um `widget_secret` próprios, diferentes dos do outro

### Requirement: external_id único por restaurante
O sistema MUST manter um único cliente por `external_id` dentro de um restaurante e MUST tratar o mesmo `external_id` em restaurantes diferentes como clientes distintos.

#### Scenario: Duplicado no mesmo restaurante
- **WHEN** a `cli-ana` entra duas vezes pelo widget da Cantina da Nonna, com tokens que trazem restrições diferentes
- **THEN** continua existindo uma única cliente `cli-ana` na Cantina da Nonna, com as restrições do token mais recente

#### Scenario: Mesmo id em restaurantes diferentes
- **WHEN** um cliente `cli-42` entra pelo widget do restaurante 1 e outro cliente `cli-42` entra pelo widget do restaurante 2
- **THEN** os dois clientes coexistem sem compartilhar dados

### Requirement: Formato das restrições
Cada restrição MUST ser um texto livre não vazio de até 100 caracteres, e um cliente MUST ter no máximo 20 restrições. Espaços nas pontas são removidos e itens repetidos, sem diferenciar maiúsculas de minúsculas, são guardados uma única vez. As regras valem para as restrições que chegam no token do restaurante e para as marcadas pelo convidado.

#### Scenario: Item vazio
- **WHEN** o convidado envia `restrictions` contendo `""` ou `"   "`
- **THEN** o sistema responde `422` e as restrições não mudam

#### Scenario: Limite de itens
- **WHEN** o token do restaurante traz 21 restrições
- **THEN** o sistema recusa a entrada com `401` e o cliente não é criado nem alterado

#### Scenario: Itens repetidos
- **WHEN** as restrições chegam como `["Sem lactose", "sem lactose "]`
- **THEN** o cliente fica com uma única restrição `"Sem lactose"`

### Requirement: Isolamento entre restaurantes
Nenhuma rota MUST expor ou alterar usuário, conversa ou prato pertencente a outro restaurante. Um recurso de outro restaurante é tratado como inexistente.

#### Scenario: Usuário de outro restaurante
- **WHEN** a `cli-7` existe apenas no restaurante 2 e entra pelo widget do restaurante 1, com um token assinado pelo restaurante 1
- **THEN** uma cliente `cli-7` nova nasce no restaurante 1, sem as restrições nem as conversas da `cli-7` do restaurante 2

#### Scenario: Pratos de outro restaurante
- **WHEN** o restaurante 2 tem cardápio, o restaurante 1 não tem, e o operador lista `GET /restaurants/1/menu/dishes`
- **THEN** a lista vem vazia, sem nenhum prato do restaurante 2

## ADDED Requirements

### Requirement: Origens permitidas do widget
O sistema MUST permitir substituir a lista inteira de origens do widget em `PUT /restaurants/{restaurant_id}/widget-origins`, inclusive por uma lista vazia. Cada origem tem esquema `http` ou `https`, host e porta opcional, sem caminho; no máximo 20 itens, normalizados em minúsculas, sem barra final e sem repetidos. A resposta MUST NOT trazer o segredo do widget.

#### Scenario: Origens substituídas
- **WHEN** o restaurante 1 aceita `http://localhost:8030` e o cliente envia `{"widget_allowed_origins": ["https://Cantina.com.br/"]}`
- **THEN** o sistema responde `200`, o restaurante passa a aceitar só `https://cantina.com.br` e a resposta não traz `widget_secret`

#### Scenario: Origem com caminho
- **WHEN** o cliente envia `["https://cantina.com.br/cardapio"]`
- **THEN** o sistema responde `422` e as origens não mudam

#### Scenario: Restaurante inexistente
- **WHEN** o cliente envia `PUT /restaurants/999/widget-origins`
- **THEN** o sistema responde `404`

## REMOVED Requirements

### Requirement: Cadastro de usuário do restaurante
**Reason**: os clientes passam a nascer pelo widget: como convidados, ou a partir do token assinado pelo restaurante, que traz nome e restrições. O restaurante não precisa mais sincronizar o cadastro com a API.
**Migration**: o backend do restaurante assina um `customer_token` com `sub`, `name`, `restrictions` e `exp` e o entrega à página, que chama `AtendeAI.identify`. O cliente é criado na primeira entrada (spec `widget-api`).

### Requirement: Consulta de usuário
**Reason**: sem rotas de clientes em `/restaurants`. O restaurante já tem os dados do cliente no próprio sistema.
**Migration**: o próprio cliente consulta nome e restrições em `GET /widget/me`.

### Requirement: Atualização das restrições
**Reason**: as restrições do cliente identificado chegam a cada entrada no token do restaurante, e as do convidado são marcadas no widget.
**Migration**: o restaurante envia as restrições novas no próximo `customer_token`. O convidado usa `PUT /widget/me/restrictions`.
