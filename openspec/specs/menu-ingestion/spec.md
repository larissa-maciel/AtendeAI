# menu-ingestion Specification

## Purpose

Transforma fotos do cardápio de um restaurante em pratos estruturados — nome, descrição, ingredientes, preço e categoria — que podem ser listados e pesquisados pelo assistente daquele restaurante.

## Requirements

### Requirement: Envio do cardápio por imagens
O sistema MUST aceitar, em uma única requisição `multipart/form-data` para `POST /restaurants/{restaurant_id}/menu`, de 1 a 10 imagens JPEG, PNG ou WEBP de até 10 MB cada, e responder `201` com a lista de pratos extraídos.

#### Scenario: Cardápio de várias páginas
- **WHEN** o restaurante 1 envia 3 fotos, uma por página do cardápio
- **THEN** o sistema responde `201` com os pratos das 3 páginas, na ordem em que as páginas foram enviadas

#### Scenario: Restaurante inexistente
- **WHEN** o cliente envia imagens para `POST /restaurants/999/menu` e o restaurante 999 não existe
- **THEN** o sistema responde `404`

### Requirement: Validação dos arquivos enviados
O sistema MUST rejeitar o envio antes de qualquer processamento quando a quantidade, o tipo ou o tamanho dos arquivos estiver fora dos limites, sem alterar o cardápio atual.

#### Scenario: Nenhum arquivo
- **WHEN** o cliente envia a requisição sem nenhuma imagem
- **THEN** o sistema responde `422`

#### Scenario: Arquivos demais
- **WHEN** o cliente envia 11 imagens
- **THEN** o sistema responde `422`

#### Scenario: Tipo não suportado
- **WHEN** o cliente envia um arquivo PDF
- **THEN** o sistema responde `415`

#### Scenario: Arquivo grande demais
- **WHEN** o cliente envia uma imagem de 12 MB
- **THEN** o sistema responde `413`

### Requirement: Estrutura do prato extraído
Cada prato extraído MUST ter `name` não vazio; `description`, `ingredients` (lista de textos), `price` (decimal) e `category` são opcionais. Informação ausente na imagem MUST ficar vazia, nunca inventada.

#### Scenario: Prato com ingredientes listados
- **WHEN** a foto contém "Risoto de cogumelos — arroz arbóreo, shiitake, parmesão — R$ 52,00"
- **THEN** o prato extraído tem `name` "Risoto de cogumelos", `ingredients` com os três itens e `price` 52.00

#### Scenario: Prato sem ingredientes
- **WHEN** a foto contém apenas "Pudim — R$ 15,00"
- **THEN** o prato extraído tem `name` "Pudim", `price` 15.00 e `ingredients` vazio

### Requirement: Substituição do cardápio
Um envio processado com sucesso MUST substituir por completo o cardápio anterior do restaurante. Reenviar as mesmas imagens MUST resultar no mesmo conjunto de pratos, sem duplicação.

#### Scenario: Cardápio trocado
- **WHEN** o restaurante 1 tinha 30 pratos e envia um novo cardápio com 25 pratos
- **THEN** a listagem passa a mostrar apenas os 25 pratos novos e o assistente não encontra mais os pratos antigos

#### Scenario: Reenvio
- **WHEN** o restaurante envia as mesmas imagens duas vezes seguidas
- **THEN** o cardápio fica com um único exemplar de cada prato

### Requirement: Falha preserva o cardápio anterior
Se o envio falhar em qualquer etapa, o cardápio anterior MUST continuar intacto, tanto na listagem quanto na busca do assistente. As falhas de leitura MUST responder `422` com mensagem em português.

#### Scenario: Imagem ilegível
- **WHEN** nenhuma das imagens contém texto legível
- **THEN** o sistema responde `422` informando que não conseguiu ler o cardápio, e o cardápio anterior continua valendo

#### Scenario: Nenhum prato identificado
- **WHEN** as imagens têm texto, mas nenhum prato é identificado nele
- **THEN** o sistema responde `422` e o cardápio anterior continua valendo

#### Scenario: Falha interna depois da extração
- **WHEN** os pratos são extraídos, mas a preparação da busca falha
- **THEN** o sistema responde `500` e tanto a listagem quanto a busca continuam com o cardápio anterior

### Requirement: Cardápio pesquisável após o envio
Os pratos de um envio bem-sucedido MUST estar disponíveis para a busca do assistente do mesmo restaurante a partir da mensagem seguinte, sem reiniciar o serviço.

#### Scenario: Busca logo após o envio
- **WHEN** o restaurante envia um cardápio com "Risoto de cogumelos" e, em seguida, um cliente pergunta por risoto
- **THEN** o assistente encontra o "Risoto de cogumelos"

### Requirement: Listagem paginada dos pratos
O sistema MUST listar os pratos do cardápio atual de um restaurante em `GET /restaurants/{restaurant_id}/menu/dishes`, paginados por `page` (padrão 1) e `page_size` (padrão 20, máximo 100), devolvendo `items`, `total`, `page` e `page_size`.

#### Scenario: Primeira página
- **WHEN** o restaurante tem 45 pratos e o cliente pede `page=1&page_size=20`
- **THEN** o sistema devolve 20 pratos e `total` 45

#### Scenario: Restaurante sem cardápio
- **WHEN** o restaurante nunca enviou um cardápio
- **THEN** o sistema responde `200` com `items` vazio e `total` 0

#### Scenario: page_size acima do máximo
- **WHEN** o cliente pede `page_size=500`
- **THEN** o sistema responde `422`
