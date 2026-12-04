# backend-container Specification

## Purpose

Permite rodar o backend do AtendeAI em container a partir de um clone do repositório, sem instalar nada além do Docker, com os dados e o modelo de embedding preservados entre recriações e sem expor segredos nem a API sem autenticação.

## Requirements

### Requirement: Subida com um comando
O repositório MUST subir a API com `docker compose up`, a partir de um clone com o `.env` preenchido, sem exigir Python, `uv`, Tesseract ou qualquer outra dependência instalada no computador além do Docker.

#### Scenario: Primeira subida
- **WHEN** alguém clona o repositório, copia `.env.example` para `.env`, preenche a chave da Groq e executa `docker compose up`
- **THEN** a imagem é construída, o container inicia e a documentação interativa da API responde em `http://localhost:8000/docs`

#### Scenario: Computador sem Tesseract
- **WHEN** o computador não tem o Tesseract instalado e o container está de pé
- **THEN** o envio de um cardápio por foto funciona normalmente

### Requirement: Leitura de cardápio em português dentro do container
A imagem MUST incluir o Tesseract com o idioma português, de modo que o envio de cardápio funcione sem nenhuma instalação no computador que a executa.

#### Scenario: Idiomas disponíveis
- **WHEN** o Tesseract é consultado dentro do container
- **THEN** a lista de idiomas inclui `por`

### Requirement: Dados persistem entre recriações
Restaurantes, clientes, conversas, cardápios e índices de busca MUST sobreviver à recriação do container, e MUST ser apagados somente quando os volumes forem removidos de forma explícita.

#### Scenario: Container recriado
- **WHEN** um restaurante envia o cardápio, o container é removido com `docker compose down` e depois recriado com `docker compose up`
- **THEN** o restaurante, o cardápio e a busca por pratos continuam disponíveis

#### Scenario: Volumes removidos
- **WHEN** o ambiente é desligado com `docker compose down -v`
- **THEN** os dados são apagados e a próxima subida começa vazia

### Requirement: Modelo de embedding baixado uma única vez
O cache do modelo de embedding MUST ficar num volume, de modo que recriar o container não baixe o modelo novamente.

#### Scenario: Segunda subida
- **WHEN** o container é recriado depois de já ter baixado o modelo
- **THEN** ele inicia sem baixar o modelo de novo e a API fica pronta bem mais rápido que na primeira subida

### Requirement: Segredos fora da imagem
A imagem MUST NOT conter o arquivo `.env`, a chave da Groq nem dados locais (banco, índices, ambiente virtual). Os valores sensíveis MUST chegar ao container apenas como variáveis de ambiente, em tempo de execução.

#### Scenario: Conteúdo da imagem
- **WHEN** o sistema de arquivos da imagem construída é inspecionado
- **THEN** não existe `.env`, banco SQLite nem índice FAISS dentro dela

#### Scenario: Chave ausente
- **WHEN** o container é iniciado sem a chave da Groq
- **THEN** ele encerra com uma mensagem de erro que cita a variável ausente, em vez de subir quebrado

### Requirement: Configuração por variáveis de ambiente
A porta publicada, o endereço de publicação, a chave e os modelos MUST ser configuráveis pelo `.env`, sem reconstruir a imagem.

#### Scenario: Outra porta
- **WHEN** `BACKEND_PORT=9000` é definido no `.env` e o ambiente é recriado
- **THEN** a API responde em `http://localhost:9000`

### Requirement: Porta restrita ao localhost por padrão
Enquanto a API não tiver autenticação, o compose MUST publicar a porta somente em `127.0.0.1`, e MUST só publicá-la em outros endereços se o `BACKEND_HOST` for alterado de forma explícita.

#### Scenario: Acesso pela rede
- **WHEN** o ambiente sobe com a configuração padrão e outro computador da mesma rede tenta acessar a porta da API
- **THEN** a conexão é recusada

### Requirement: Verificação de saúde
A API MUST expor `GET /health`, que responde `200` com `{"status": "ok"}` somente depois de o banco estar preparado e o modelo de embedding carregado, e o compose MUST usá-lo para marcar o container como saudável.

#### Scenario: API pronta
- **WHEN** a subida termina
- **THEN** `GET /health` responde `200` com `{"status": "ok"}` e o container é marcado como saudável

#### Scenario: Subida em andamento
- **WHEN** o modelo ainda está sendo baixado ou carregado
- **THEN** a API ainda não aceita conexões e o container não é marcado como saudável

#### Scenario: Primeira subida lenta
- **WHEN** a primeira subida leva vários minutos para baixar o modelo
- **THEN** o container não é marcado como não saudável nem reiniciado durante o download

### Requirement: Processo sem privilégio de administrador
A API MUST rodar dentro do container com um usuário sem privilégios, e esse usuário MUST conseguir gravar nos volumes de dados e de cache.

#### Scenario: Usuário do processo
- **WHEN** o usuário do processo da API é consultado dentro do container
- **THEN** ele não é `root`

#### Scenario: Gravação nos volumes
- **WHEN** um restaurante envia um cardápio com o container rodando
- **THEN** o banco e o índice são gravados no volume de dados sem erro de permissão
