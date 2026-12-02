# Design

## Context

Motivação em `proposal.md`; comportamento esperado na spec `backend-container`.

Estado atual que molda as escolhas:

- O backend roda a partir de `backend/` (`uvicorn index:app`), e o `pyproject.toml` e o `uv.lock` ficam na raiz do repositório. O `torch` vem de um índice CPU configurado no `pyproject.toml`.
- A configuração já é toda por variáveis de ambiente: `DATABASE_URL` (o padrão é um SQLite em `backend/data/`), `INDEXES_DIR`, a chave da Groq e os modelos. `core/settings.py` procura um `.env` na raiz, mas não exige que ele exista.
- **`backend/data/` guarda código** (`database.py`) ao lado dos dados (`db.sqlite3`). Montar um volume nessa pasta esconderia o código.
- O modelo de embedding é carregado no `lifespan`, antes de a API aceitar conexões, e baixado do Hugging Face na primeira vez. No cache da máquina de desenvolvimento ele ocupa centenas de MB (929 MB medidos em `~/.cache/huggingface`).
- O PyTorch ocupa cerca de 777 MB no ambiente virtual (1,4 GB no total).
- A API não tem autenticação; o README já avisa para não expô-la publicamente.
- O Docker 29 e o Compose v5 estão instalados na máquina de desenvolvimento, então as tarefas podem ser verificadas de verdade.

## Goals / Non-Goals

**Goals:**
- Quem clonar o repositório sobe o backend só com o Docker instalado.
- O ambiente do container é o mesmo que o restante do trabalho (grupo do assistente) vai usar.
- Nenhum segredo nem dado local entra na imagem.

**Non-Goals:**
- Container do widget (entra com ele), compose de produção, publicação da imagem em registro, HTTPS e proxy reverso.
- PostgreSQL e várias réplicas da API.
- Aceleração por GPU.
- Rodar os testes dentro do container: a imagem final não leva as dependências de desenvolvimento.

## Decisions

### D1. Dockerfile em duas etapas, em `backend/Dockerfile` com contexto na raiz

```
Etapa "builder"  (python:3.12-slim + uv)
   COPY pyproject.toml uv.lock
   uv sync --frozen --no-dev --no-install-project      -> /app/.venv
        |
        v
Etapa final      (python:3.12-slim)
   apt: tesseract-ocr tesseract-ocr-por
   COPY --from=builder /app/.venv
   COPY backend/            (codigo)
   USER app  ->  uvicorn index:app --host 0.0.0.0 --port 8000
```

- O contexto de build é a raiz porque o `pyproject.toml` e o `uv.lock` estão lá. O arquivo fica em `backend/Dockerfile` para que o widget, quando existir, tenha o próprio `Dockerfile` ao lado do seu código.
- Duas etapas mantêm o `uv` e as ferramentas de build fora da imagem final.
- Copiar `pyproject.toml` e `uv.lock` antes do código mantém a camada de dependências em cache: só reinstala quando elas mudam.
- `--frozen` garante as versões do `uv.lock`; `--no-dev` deixa `pytest` e `httpx` de fora.
- O `uv` é copiado de uma imagem com versão fixa, a mesma do projeto, para que o build não mude sozinho.
- O `apt` usa `--no-install-recommends` e apaga as listas de pacotes na mesma camada.
- **Alternativa considerada: uma etapa só.** Mais simples, mas carrega o `uv` e o cache de build na imagem final.
- **Alternativa considerada: embutir o modelo de embedding na imagem** (baixá-lo durante o build). A primeira subida seria mais rápida e funcionaria offline, mas a imagem cresceria centenas de MB e trocar o modelo exigiria reconstruí-la. Rejeitada em favor do volume (D3).

### D2. Dados em `/data`, não em `backend/data`

`DATABASE_URL=sqlite:////data/db.sqlite3` e `INDEXES_DIR=/data/indexes`, definidos no compose, com o volume nomeado montado em `/data`. Nenhum código muda, porque as duas configurações já existem. Montar o volume em `backend/data` esconderia o `database.py`.

### D3. Cache do modelo num volume

`HF_HOME=/cache/huggingface`, com um volume nomeado em `/cache`. O modelo é baixado na primeira subida, dentro do `lifespan`, e reaproveitado nas seguintes, inclusive quando a imagem é reconstruída.

### D4. Endpoint de saúde e verificação do compose

- `GET /health` devolve `{"status": "ok"}`. Como o `lifespan` só libera a API depois de preparar o banco e carregar o modelo, qualquer resposta prova que ela está pronta; o endpoint não precisa checar mais nada.
- A verificação do compose chama o endpoint com Python (`urllib`), porque a imagem `slim` não traz `curl`.
- `start_period` longo (180 s): a primeira subida baixa e carrega o modelo, e falhas durante esse período não contam contra o container.
- **Alternativa considerada: usar `/docs`** como sonda. Funciona, mas é uma página pesada e não expressa a intenção; um endpoint próprio é pequeno e estável.

### D5. Usuário sem privilégio e permissão dos volumes

A imagem cria o usuário `app` (uid 10001) e os diretórios `/data` e `/cache` já pertencendo a ele. Um volume nomeado novo copia o dono e as permissões do diretório da imagem na primeira vez em que é usado, então o processo consegue gravar sem ajuste manual.

### D6. Um único processo servidor

`uvicorn` com um worker. Cada worker carregaria o modelo de embedding (centenas de MB de memória), e o SQLite com um arquivo de índice em disco não foi pensado para vários escritores. Escalar passa por PostgreSQL e por repensar o índice, o que está fora do escopo.

### D7. `.dockerignore`

Deixa de fora `.env` e `.env.*`, `.git`, `.venv`, `__pycache__`, `openspec/`, `backend/tests/`, `backend/data/*.sqlite3` e `backend/data/indexes/`. O `backend/data/database.py` continua dentro, por ser código. Isso evita que a chave da Groq e os dados pessoais dos clientes entrem na imagem, e mantém o contexto de build pequeno.

### D8. Compose

- Um `docker-compose.yml` na raiz, que constrói a imagem localmente.
- `env_file: .env` para a chave e os modelos; `environment:` define só o que é específico do container (`DATABASE_URL`, `INDEXES_DIR`, `HF_HOME`) e sobrepõe o `.env`.
- `ports: "${BACKEND_HOST:-127.0.0.1}:${BACKEND_PORT:-8000}:8000"`. O padrão em `127.0.0.1` é deliberado: sem autenticação, publicar na rede toda expõe os dados dos clientes a qualquer máquina da mesma rede. Só vale mudar o `BACKEND_HOST` por decisão explícita.
- `restart: unless-stopped`.
- Dois volumes nomeados: `atendeai_data` e `atendeai_hf_cache`.
- Sem a chave da Groq, `core/settings.py` já falha na importação com um erro que cita a variável; o container encerra com essa mensagem em vez de subir quebrado.

## Risks / Trade-offs

- [Imagem grande: medida em 2,42 GB de disco (536 MB comprimidos), dos quais 1,65 GB são o ambiente virtual com o PyTorch e 106 MB o Tesseract] → aceito; as camadas de dependências ficam em cache e só mudam quando o `uv.lock` muda.
- [A primeira subida baixa centenas de MB e exige internet] → o volume de cache evita repetir; o `start_period` longo evita que o container seja considerado doente; o README avisa. Funcionar offline exigiria embutir o modelo (rejeitado em D1).
- [`docker compose down -v` apaga os dados e o cache] → documentado no README; `down` sem `-v` preserva tudo.
- [SQLite e o índice em disco limitam a uma réplica] → aceito no MVP; documentado como o ponto a revisar antes de escalar.
- [Quem muda o `BACKEND_HOST` para `0.0.0.0` expõe uma API sem autenticação] → o padrão é seguro e o README explica o risco; a autenticação vem com a change do widget.
- [Volume com dono errado em quem já criou um volume antes de a imagem existir] → só afeta quem recria à mão; `docker compose down -v` e subir de novo resolve.

## Migration Plan

Não há dados em produção para migrar. Quem já roda localmente continua podendo rodar sem Docker; o container usa os próprios volumes e não toca o `backend/data/` da máquina. Reverter é remover os três arquivos novos e o endpoint de saúde.

## Open Questions

- Quando adotar PostgreSQL e publicar a imagem num registro: vão ser necessários antes do primeiro ambiente com usuários reais, e podem ser decididos na change do widget.
