# AtendeAI

Assistente de atendimento para restaurantes. Ele recomenda pratos do cardápio
de cada restaurante e confere, antes de responder, se a recomendação respeita
as restrições alimentares cadastradas para o cliente.

## Rodando com Docker

O caminho mais curto: só o Docker precisa estar instalado. O Tesseract com
português, o PyTorch só CPU e o restante das dependências já vêm na imagem.

    cp .env.example .env      # preencha GROQ_API_KEY
    docker compose up -d --wait

A API responde em <http://localhost:8000/docs> e `GET /health` devolve
`{"status": "ok"}` quando ela está pronta.

- **A primeira subida é lenta** (cerca de um minuto, mais em conexões lentas):
  além de construir a imagem, ela baixa o modelo de embedding (cerca de 470 MB).
  As seguintes levam em torno de 15 segundos.
- **Os dados ficam em dois volumes nomeados.** `atendeai_data` guarda o banco e
  os índices; `atendeai_hf_cache` guarda o modelo de embedding.
- **`docker compose down` preserva tudo.** Restaurantes, cardápios e o modelo
  continuam lá na próxima subida. **`docker compose down -v` apaga os volumes**:
  os dados somem e o modelo é baixado de novo.
- **Reconstruir após mudar o código:** `docker compose up -d --build --wait`.
- **Logs:** `docker compose logs -f backend`.
- **Porta e endereço:** `BACKEND_PORT` (padrão `8000`) e `BACKEND_HOST` (padrão
  `127.0.0.1`), no `.env`. Por padrão a porta só aceita conexões da própria
  máquina, porque a API ainda não tem autenticação: **não mude `BACKEND_HOST`
  para `0.0.0.0`** sem colocar algo na frente que controle o acesso.
- **Um único processo servidor.** O SQLite e o índice em disco não foram feitos
  para várias réplicas; escalar exige antes trocar o banco.

## Requisitos (sem Docker)

- Python 3.12
- [uv](https://docs.astral.sh/uv/)
- Tesseract OCR com o idioma português, para ler as fotos do cardápio:

      sudo apt install tesseract-ocr tesseract-ocr-por

  Confira com `tesseract --list-langs`: a lista precisa conter `por`.

## Instalação

    cp .env.example .env
    uv sync

Preencha `GROQ_API_KEY` no `.env` com a sua chave da Groq. O `uv sync` instala
o PyTorch só CPU, a partir do índice oficial do PyTorch, para não baixar os
vários GB da versão com CUDA. Na primeira subida da API, o modelo de embedding
é baixado do Hugging Face (cerca de 470 MB).

## Variáveis de ambiente

| Variável | Padrão | Para que serve |
| --- | --- | --- |
| `GROQ_API_KEY` | — | Chave da API da Groq (obrigatória). `GROK_API_KEY` também é aceita. |
| `GROQ_MODEL` | `openai/gpt-oss-20b` | Modelo usado por todos os papéis que não têm modelo próprio. |
| `ASSISTANT_MODEL` | `GROQ_MODEL` | Modelo do assistente que conversa com o cliente. |
| `VALIDATOR_MODEL` | `GROQ_MODEL` | Modelo do validador das restrições. |
| `MENU_STRUCTURER_MODEL` | `GROQ_MODEL` | Modelo que transforma o texto do cardápio em pratos. |
| `LLM_TIMEOUT_SECONDS` | `60` | Tempo máximo de cada chamada à Groq. |
| `EMBEDDING_MODEL` | `intfloat/multilingual-e5-small` | Modelo de embedding do Hugging Face. |
| `INDEXES_DIR` | `backend/data/indexes` | Onde ficam os índices FAISS de cada restaurante. No Docker, o compose fixa `/data/indexes`. |
| `TESSERACT_LANG` | `por` | Idioma do OCR. |
| `TESSERACT_PSM` | `3` | Modo de segmentação de página do Tesseract. |
| `MENU_MAX_FILES` | `10` | Máximo de imagens por envio de cardápio. |
| `MENU_MAX_FILE_MB` | `10` | Tamanho máximo de cada imagem, em MB. |
| `BACKEND_HOST` | `127.0.0.1` | Só no Docker: endereço da máquina em que a porta é publicada. |
| `BACKEND_PORT` | `8000` | Só no Docker: porta da máquina em que a API responde. |

## Rodando a API

A aplicação roda a partir de `backend/`, porque os imports são relativos a essa
pasta:

    cd backend && uv run uvicorn index:app --reload

A documentação interativa fica em <http://localhost:8000/docs>.

## Testes

Na raiz do projeto:

    uv run pytest

Os testes não chamam a Groq, não baixam o modelo de embedding e não tocam o
banco local: LLM, embeddings e OCR são substituídos por versões falsas, e cada
teste usa um banco SQLite próprio em memória.

## Enviando o cardápio de um restaurante

O restaurante envia as fotos do cardápio e o sistema lê o texto (OCR), separa os
pratos com um modelo de linguagem e deixa o cardápio pronto para o assistente
consultar. Não há autenticação ainda: **não exponha a API publicamente**.

Cadastre o restaurante e envie as fotos (de 1 a 10, na ordem das páginas):

    curl -X POST http://localhost:8000/restaurants \
      -H "Content-Type: application/json" \
      -d '{"name": "Cantina da Praça"}'

    curl -X POST http://localhost:8000/restaurants/1/menu \
      -F "images=@cardapio-pagina-1.jpg" \
      -F "images=@cardapio-pagina-2.jpg"

A resposta (`201`) traz os pratos lidos, na ordem do cardápio, para o
restaurante conferir:

    [
      {"id": 1, "position": 0, "name": "Risoto de cogumelos",
       "description": null, "ingredients": ["arroz arbóreo", "shiitake", "parmesão"],
       "price": 52.0, "category": "PRINCIPAIS"}
    ]

Para ver o cardápio atual, paginado (`page` a partir de 1, `page_size` até 100):

    curl "http://localhost:8000/restaurants/1/menu/dishes?page=1&page_size=20"

Regras do envio:

- Formatos aceitos: JPEG, PNG e WEBP, até 10 MB cada. O tipo é conferido pelo
  conteúdo do arquivo, não pelo nome nem pelo `Content-Type`.
- Cada envio **substitui** o cardápio anterior por inteiro. Reenviar as mesmas
  fotos dá sempre o mesmo resultado, sem pratos duplicados.
- O envio é tudo ou nada: se qualquer etapa falhar, o cardápio anterior continua
  valendo, tanto na listagem quanto na busca do assistente.
- O processamento é síncrono e leva alguns segundos por página (OCR e chamada à
  Groq). Use um timeout generoso no cliente.
- Só entra no cardápio o que está escrito nas fotos: ingredientes não citados
  ficam vazios e nunca são deduzidos.
- Fotos de frente, bem iluminadas e com o texto legível dão leituras melhores.

Respostas de erro:

| Status | Quando |
| --- | --- |
| `404` | O restaurante não existe. |
| `413` | Alguma imagem passa do tamanho máximo, ou o envio inteiro é grande demais. |
| `415` | Algum arquivo não é JPEG, PNG ou WEBP. |
| `422` | Nenhuma imagem enviada, mais de 10, texto ilegível ou nenhum prato identificado. |
| `500` | Falha ao salvar o cardápio; o anterior foi mantido. |
| `503` | A Groq está indisponível; o cardápio anterior foi mantido. |

## Conversando com o assistente

O cliente final conversa com um assistente que recomenda pratos do cardápio
respeitando as restrições alimentares dele. O cliente é identificado pelo par
restaurante + `external_id`: o `external_id` é o código dele no sistema do
restaurante (o mesmo cliente pode ter o mesmo código em outro restaurante, sem
conflito). O sistema não devolve nem pede o id interno do banco.

Cadastre o cliente com as restrições e converse (o restaurante precisa ter
enviado o cardápio):

    curl -X POST http://localhost:8000/restaurants/1/users \
      -H "Content-Type: application/json" \
      -d '{"external_id": "cliente-8841", "name": "Maria", "restrictions": ["glúten"]}'

    curl -X POST http://localhost:8000/restaurants/1/users/cliente-8841/messages \
      -H "Content-Type: application/json" \
      -d '{"content": "O que vocês têm de petisco?"}'

A resposta (`201`) traz a pergunta, a resposta entregue e o `conversation_id`:

    {"id": 1, "conversation_id": 1, "user_message": "O que vocês têm de petisco?",
     "ai_message": "...", "created_at": "2026-12-04T12:00:00"}

A conversa nasce na primeira mensagem. Para continuar, envie o
`conversation_id` recebido, e o assistente lembra das 10 últimas trocas:

    curl -X POST http://localhost:8000/restaurants/1/users/cliente-8841/messages \
      -H "Content-Type: application/json" \
      -d '{"content": "e de sobremesa?", "conversation_id": 1}'

Para ver a conversa, paginada e em ordem cronológica:

    curl "http://localhost:8000/restaurants/1/users/cliente-8841/conversations/1/messages?page=1&page_size=20"

Regras da conversa:

- As restrições vêm sempre do cadastro do cliente. O que ele escreve na
  mensagem nunca as altera; para mudá-las, use
  `PUT /restaurants/{restaurant_id}/users/{external_id}/restrictions`.
- Toda resposta passa por um validador que confere os pratos contra as
  restrições. Se a resposta for reprovada, o assistente tenta de novo, até 3
  vezes; na terceira reprovação o cliente recebe uma resposta segura fixa,
  dizendo que não foi possível recomendar algo seguro. Uma resposta reprovada
  nunca chega ao cliente nem é gravada.
- Só a resposta entregue é gravada. A mensagem tem de 1 a 2000 caracteres.
- O processamento é síncrono e leva alguns segundos (busca no cardápio e
  chamadas à Groq). Use um timeout generoso no cliente.

Respostas de erro:

| Status | Quando |
| --- | --- |
| `404` | O restaurante ou o cliente não existe, ou a conversa não é desse cliente. |
| `422` | Mensagem vazia ou com mais de 2000 caracteres. |
| `503` | A Groq está indisponível; nada foi gravado. |

## Medindo o efeito do validador

Um estudo manual mede se o validador faz o assistente entregar respostas mais seguras
e quanto ele custa. Ele roda o grafo de produção com a Groq de verdade, sobre cenários
de risco e de controle, em dois cardápios de teste (com e sem ingredientes). O rascunho
da primeira tentativa vale como o resultado sem validador, e a resposta entregue como o
resultado com validador. Um modelo extrator lê as respostas e preenche uma ficha de
pratos, e um corretor em código cruza a ficha com etiquetas de alergênicos escondidas do
sistema, de modo que o gabarito não depende do validador.

    cd backend
    PYTHONPATH=. uv run python scripts/evaluate_validator.py --repeat 1

Cada execução chama a Groq. O modelo do extrator vem de `EXTRACTOR_MODEL` no `.env`
(sem ele, de `GROQ_MODEL`). Como funciona cada parte, as regras de classificação, as
métricas, a estatística, os parâmetros, o formato dos resultados e as limitações estão
em [`backend/scripts/evaluation/README.md`](backend/scripts/evaluation/README.md).
