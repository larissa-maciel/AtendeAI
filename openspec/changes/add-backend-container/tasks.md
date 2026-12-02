# Tasks

## 1. Endpoint de saúde

- [x] 1.1 Criar `GET /health` respondendo `200` com `{"status": "ok"}`, com schema de resposta e rota própria — verificar com testes: o status e o corpo, e que o endpoint aparece em `/openapi.json`
- [x] 1.2 Garantir que a API só aceita conexões depois do `lifespan` terminar — verificar com teste que usa o `TestClient` como gerenciador de contexto, com banco e embeddings falsos, e confirma que `/health` responde `200` somente dentro do contexto

## 2. Imagem do backend

- [x] 2.1 Criar o `.dockerignore` na raiz conforme D7 — verificar com `docker build` e `docker run --rm <imagem> ls -a /app` que `.env`, `.venv` do host, banco e índices não estão na imagem, e que `backend/data/database.py` está
- [x] 2.2 Criar `backend/Dockerfile` em duas etapas (D1), com o Tesseract e o idioma português, o usuário `app` (uid 10001) e os diretórios `/data` e `/cache` do dono dele — verificar que `docker build -f backend/Dockerfile .` conclui, que `docker run --rm <imagem> tesseract --list-langs` lista `por` e que `docker run --rm <imagem> id -u` não devolve `0`
- [x] 2.3 Conferir o tamanho e as camadas da imagem — verificar com `docker image ls` e `docker history` que a camada das dependências é reaproveitada ao reconstruir depois de editar só um arquivo de `backend/`, e registrar o tamanho final no `design.md`

## 3. Compose e documentação

- [x] 3.1 Criar o `docker-compose.yml` (D8) com `env_file`, `DATABASE_URL`, `INDEXES_DIR` e `HF_HOME` apontando para os volumes, a porta em `127.0.0.1` por padrão e a verificação de saúde com `start_period` de 180 s; acrescentar `BACKEND_HOST` e `BACKEND_PORT` ao `.env.example` — verificar com `docker compose config` sem erros e `docker compose up -d --wait` deixando o serviço `healthy`
- [x] 3.2 Verificar a persistência dos dados — enviar um cardápio, rodar `docker compose down`, subir de novo e conferir que a listagem e a busca continuam; rodar `docker compose down -v` e conferir que a subida seguinte começa vazia
- [x] 3.3 Verificar o cache do modelo — comparar o tempo da primeira subida (volume novo) com o da segunda (`down` e `up`) e conferir no log que a segunda não baixa o modelo
- [x] 3.4 Verificar a porta e a configuração — conferir com `docker compose port` e `ss -ltn` que a porta fica só em `127.0.0.1`; mudar `BACKEND_PORT` no `.env` e confirmar a nova porta; iniciar sem a chave da Groq e confirmar que o container encerra com mensagem que cita a variável
- [x] 3.5 Documentar no `README.md` o caminho com Docker (comandos, volumes, `down` contra `down -v`, primeira subida lenta, aviso sobre `BACKEND_HOST`) e atualizar o `CLAUDE.md` (comandos, estrutura e as armadilhas medidas) — verificar seguindo o README à risca num diretório novo

## 4. Integração

- [x] 4.1 Simular quem clona o repositório: clonar num diretório limpo, copiar `.env.example` para `.env`, preencher a chave, subir com `docker compose up -d --wait` e rodar o fluxo completo (criar restaurante, enviar fotos de cardápio, listar os pratos) com a Groq e o Tesseract reais do container — verificar que o resultado é igual ao da execução local
- [x] 4.2 Rodar a suíte inteira no ambiente local — verificar que `uv run pytest` passa sem falhas

## Workflow follow-up

- Arquivar a change depois que a implementação for revisada e mergeada.
