# Proposal

## Why

Rodar o backend exige hoje instalar à mão o Tesseract com português (`sudo apt install`), o PyTorch só CPU e baixar um modelo de embedding de centenas de MB — um ambiente difícil de reproduzir, que só funciona em Debian/Ubuntu e que ficará mais pesado com o assistente. Um container resolve isso para qualquer pessoa que clonar o repositório, e fazê-lo agora, antes de o grupo do assistente acrescentar dependências, valida o ambiente que o restante do trabalho vai usar.

## What Changes

- `Dockerfile` do backend em duas etapas: instala as dependências com o `uv` e entrega uma imagem final enxuta, com o Tesseract e o idioma português já instalados, rodando sem privilégio de administrador.
- `docker-compose.yml` que sobe a API com um comando, com a configuração vinda do `.env` e dois volumes nomeados: um para o banco e os índices, outro para o cache do modelo de embedding.
- `GET /health`: responde `200` só depois de a API estar pronta (banco criado e modelo carregado), usado pela verificação de saúde do container.
- A porta é publicada só em `127.0.0.1` por padrão, porque a API ainda não tem autenticação.
- `.dockerignore` que mantém o `.env`, o banco local, os índices e o ambiente virtual fora da imagem.
- README e `CLAUDE.md` passam a descrever o caminho com Docker, além do caminho local com `apt`.

## Capabilities

### New Capabilities
- `backend-container`: execução do backend em container — subida com um comando, dependências do sistema embutidas, dados e cache do modelo persistentes, segredos fora da imagem, porta restrita ao localhost e verificação de saúde.

### Modified Capabilities
<!-- Nenhuma: o comportamento da API não muda, além do novo endpoint de saúde descrito na capacidade acima. -->

## Impact

- **Arquivos novos**: `backend/Dockerfile`, `docker-compose.yml`, `.dockerignore`; rota `GET /health` e seus testes.
- **Configuração**: `.env.example` ganha `BACKEND_HOST` e `BACKEND_PORT`; dentro do container, `DATABASE_URL`, `INDEXES_DIR` e `HF_HOME` apontam para os volumes.
- **Disco**: a imagem inclui o PyTorch (cerca de 800 MB só ele) e o cache do modelo passa a viver num volume.
- **Fora do escopo**: container do widget (entra quando ele existir), compose de produção, PostgreSQL, publicação da imagem em registro, HTTPS e proxy reverso.
