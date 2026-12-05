# Spec Delta

## Purpose

Protege as rotas de configuração usadas pelo operador do AtendeAI e pelo sistema do restaurante (cadastro do restaurante, origens do widget e cardápio) com uma chave de administração. Também impede a aplicação de subir sem os segredos de que essa proteção e o widget dependem.

## ADDED Requirements

### Requirement: Chave de administração nas rotas do restaurante
Toda rota sob `/restaurants` MUST exigir o header `X-API-Key` igual à chave de administração configurada. Sem o header ou com uma chave diferente, o sistema MUST responder `401` com mensagem fixa em português, antes de ler ou gravar dados, processar arquivos ou chamar um LLM.

#### Scenario: Cadastro sem a chave
- **WHEN** alguém envia `POST /restaurants` sem o header `X-API-Key`
- **THEN** o sistema responde `401` e nenhum restaurante é criado

#### Scenario: Listagem de pratos com a chave errada
- **WHEN** alguém envia `GET /restaurants/1/menu/dishes` com uma `X-API-Key` diferente da configurada
- **THEN** o sistema responde `401` e nenhum prato é devolvido

#### Scenario: Envio de cardápio sem a chave
- **WHEN** alguém envia imagens para `POST /restaurants/1/menu` sem o header `X-API-Key`
- **THEN** o sistema responde `401`, nenhum OCR ou LLM é chamado e o cardápio atual não muda

#### Scenario: Chave correta
- **WHEN** o operador envia `PUT /restaurants/1/widget-origins` com a chave configurada
- **THEN** a rota responde `200` e as origens são substituídas

### Requirement: Rotas fora da chave de administração
`GET /health` MUST responder sem a chave de administração. As rotas sob `/widget` MUST usar apenas a autenticação própria do widget, e a chave de administração MUST NOT substituir a sessão do widget.

#### Scenario: Verificação de saúde
- **WHEN** o healthcheck chama `GET /health` sem nenhum header
- **THEN** o sistema responde `200`

#### Scenario: Chave de administração numa rota do widget
- **WHEN** alguém envia `POST /widget/messages` com a `X-API-Key` correta e sem sessão do widget
- **THEN** o sistema responde `401`

### Requirement: Subida exige os segredos
A aplicação MUST se recusar a subir quando `ADMIN_API_KEY` ou `WIDGET_SESSION_SECRET` estiver ausente ou tiver menos de 32 caracteres. A mensagem de erro MUST citar o nome da variável, sem mostrar o valor.

#### Scenario: Chave de administração ausente
- **WHEN** a aplicação sobe sem `ADMIN_API_KEY` configurada
- **THEN** ela encerra com um erro que cita `ADMIN_API_KEY`

#### Scenario: Segredo curto demais
- **WHEN** `WIDGET_SESSION_SECRET` tem 10 caracteres
- **THEN** a aplicação encerra com um erro que cita `WIDGET_SESSION_SECRET`, sem mostrar o valor

### Requirement: Chave fora de respostas e logs
A chave de administração MUST NOT aparecer em nenhuma resposta, mensagem de erro ou log, nem quando a chave enviada estiver errada.

#### Scenario: Chave errada
- **WHEN** alguém envia uma `X-API-Key` errada
- **THEN** a resposta `401` não repete a chave enviada nem revela a chave configurada

### Requirement: Chave na documentação interativa
A documentação interativa da API MUST indicar quais rotas exigem a chave de administração e MUST permitir informá-la para testar essas rotas.

#### Scenario: Testar pela documentação
- **WHEN** alguém informa a chave na documentação interativa e executa `POST /restaurants`
- **THEN** a requisição é enviada com o header `X-API-Key` e o restaurante é criado
