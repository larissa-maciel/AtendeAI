# restaurant-tenancy Specification

## Purpose

Separa os dados por restaurante e permite que cada restaurante cadastre os próprios clientes, identificados pelo id que já usam no sistema deles, junto com as restrições alimentares de cada um.

## Requirements

### Requirement: Cadastro de restaurante
O sistema MUST permitir cadastrar um restaurante informando um nome não vazio, devolvendo o id gerado.

#### Scenario: Restaurante criado
- **WHEN** o cliente envia `POST /restaurants` com `{"name": "Cantina da Praça"}`
- **THEN** o sistema responde `201` com o `id` gerado e o `name` informado

#### Scenario: Nome vazio
- **WHEN** o cliente envia `POST /restaurants` com `name` vazio ou só com espaços
- **THEN** o sistema responde `422` e nenhum restaurante é criado

### Requirement: Cadastro de usuário do restaurante
O sistema MUST permitir cadastrar um usuário dentro de um restaurante existente, informando `external_id`, `name` e `restrictions`. O `external_id` é o identificador do usuário no sistema do restaurante.

#### Scenario: Usuário criado com restrições
- **WHEN** o cliente envia `POST /restaurants/1/users` com `{"external_id": "cli-42", "name": "Ana", "restrictions": ["alergia a amendoim", "sem lactose"]}`
- **THEN** o sistema responde `201` com o usuário criado, incluindo as duas restrições

#### Scenario: Usuário sem restrições
- **WHEN** o cliente cadastra um usuário sem enviar `restrictions`
- **THEN** o usuário é criado com `restrictions` igual a lista vazia

#### Scenario: Restaurante inexistente
- **WHEN** o cliente envia `POST /restaurants/999/users` e o restaurante 999 não existe
- **THEN** o sistema responde `404`

### Requirement: external_id único por restaurante
O sistema MUST rejeitar um segundo usuário com o mesmo `external_id` no mesmo restaurante, e MUST aceitar o mesmo `external_id` em restaurantes diferentes.

#### Scenario: Duplicado no mesmo restaurante
- **WHEN** já existe o usuário `cli-42` no restaurante 1 e o cliente cadastra outro `cli-42` no restaurante 1
- **THEN** o sistema responde `409` e o usuário existente não é alterado

#### Scenario: Mesmo id em restaurantes diferentes
- **WHEN** já existe o usuário `cli-42` no restaurante 1 e o cliente cadastra `cli-42` no restaurante 2
- **THEN** o sistema responde `201` e os dois usuários coexistem sem compartilhar dados

### Requirement: Formato das restrições
Cada restrição MUST ser um texto livre não vazio de até 100 caracteres, e um usuário MUST ter no máximo 20 restrições. Espaços nas pontas são removidos e itens repetidos, sem diferenciar maiúsculas de minúsculas, são guardados uma única vez.

#### Scenario: Item vazio
- **WHEN** o cliente envia `restrictions` contendo `""` ou `"   "`
- **THEN** o sistema responde `422`

#### Scenario: Limite de itens
- **WHEN** o cliente envia 21 restrições
- **THEN** o sistema responde `422`

#### Scenario: Itens repetidos
- **WHEN** o cliente envia `["Sem lactose", "sem lactose "]`
- **THEN** o usuário fica com uma única restrição `"Sem lactose"`

### Requirement: Consulta de usuário
O sistema MUST permitir consultar um usuário pelo par restaurante + `external_id`, devolvendo nome e restrições atuais.

#### Scenario: Usuário encontrado
- **WHEN** o cliente envia `GET /restaurants/1/users/cli-42` e o usuário existe no restaurante 1
- **THEN** o sistema responde `200` com `external_id`, `name` e `restrictions`

#### Scenario: Usuário inexistente
- **WHEN** o cliente envia `GET /restaurants/1/users/nao-existe`
- **THEN** o sistema responde `404`

### Requirement: Atualização das restrições
O sistema MUST permitir substituir a lista inteira de restrições de um usuário, inclusive por uma lista vazia, aplicando as mesmas regras de formato do cadastro.

#### Scenario: Restrições substituídas
- **WHEN** o usuário `cli-42` tem `["sem lactose"]` e o cliente envia `PUT /restaurants/1/users/cli-42/restrictions` com `{"restrictions": ["vegetariano"]}`
- **THEN** o sistema responde `200` e o usuário passa a ter apenas `["vegetariano"]`

#### Scenario: Restrições removidas
- **WHEN** o cliente envia `PUT /restaurants/1/users/cli-42/restrictions` com `{"restrictions": []}`
- **THEN** o usuário passa a não ter nenhuma restrição

### Requirement: Isolamento entre restaurantes
Nenhuma rota aninhada em `/restaurants/{restaurant_id}` MUST expor ou alterar usuário, conversa ou prato pertencente a outro restaurante. Um recurso de outro restaurante é tratado como inexistente.

#### Scenario: Usuário de outro restaurante
- **WHEN** o usuário `cli-7` existe apenas no restaurante 2 e o cliente envia `GET /restaurants/1/users/cli-7`
- **THEN** o sistema responde `404`, sem indicar que o usuário existe em outro restaurante
