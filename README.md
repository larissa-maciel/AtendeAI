# AtendeAI

Assistente de atendimento para restaurantes. Ele recomenda pratos do cardápio
de cada restaurante e confere, antes de responder, se a recomendação respeita
as restrições alimentares cadastradas para o cliente.

## Requisitos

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
| `INDEXES_DIR` | `backend/data/indexes` | Onde ficam os índices FAISS de cada restaurante. |
| `TESSERACT_LANG` | `por` | Idioma do OCR. |
| `TESSERACT_PSM` | `3` | Modo de segmentação de página do Tesseract. |
| `MENU_MAX_FILES` | `10` | Máximo de imagens por envio de cardápio. |
| `MENU_MAX_FILE_MB` | `10` | Tamanho máximo de cada imagem, em MB. |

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
