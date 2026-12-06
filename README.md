# AtendeAI

Assistente de atendimento para restaurantes. Ele recomenda pratos do cardápio
de cada restaurante e confere, antes de responder, se a recomendação respeita
as restrições alimentares cadastradas para o cliente.

## Rodando com Docker

O caminho mais curto: só o Docker precisa estar instalado. O Tesseract com
português, o PyTorch só CPU e o restante das dependências já vêm na imagem.

    cp .env.example .env      # preencha GROQ_API_KEY, ADMIN_API_KEY e WIDGET_SESSION_SECRET
    docker compose up -d --wait

`ADMIN_API_KEY` e `WIDGET_SESSION_SECRET` são segredos seus, com pelo menos 32
caracteres e diferentes entre si. Gere cada um com:

    python3 -c "import secrets; print(secrets.token_urlsafe(32))"

Sem eles (ou com menos de 32 caracteres), a API não sobe: o erro cita a
variável que falta, sem mostrar o valor.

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
- **Atualizando de uma versão anterior:** as tabelas nascem por `create_all`,
  que não altera tabela existente. Quando uma versão acrescenta colunas (como
  a 0.8.0, com as credenciais do widget), recrie o banco de desenvolvimento:
  sem Docker, apague `backend/data/db.sqlite3`; no Docker, rode
  `docker compose down` e `docker volume rm atendeai_data`. Esse comando
  preserva o cache do modelo, que o `docker compose down -v` apagaria junto.
- **Logs:** `docker compose logs -f backend`. O log do container é rotacionado
  (até 3 arquivos de 10 MB), porque traz o conteúdo das respostas do
  assistente; veja [Lendo a trilha de uma resposta](#lendo-a-trilha-de-uma-resposta).
- **Porta e endereço:** `BACKEND_PORT` (padrão `8000`) e `BACKEND_HOST` (padrão
  `127.0.0.1`), no `.env`. Por padrão a porta só aceita conexões da própria
  máquina. A chave de administração protege as rotas do restaurante, mas não há
  HTTPS nem limite de requisições: **não mude `BACKEND_HOST` para `0.0.0.0`**
  sem colocar algo na frente que cuide disso.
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

Preencha `GROQ_API_KEY` no `.env` com a sua chave da Groq, e `ADMIN_API_KEY` e
`WIDGET_SESSION_SECRET` com valores gerados como mostrado em
[Rodando com Docker](#rodando-com-docker). O `uv sync` instala
o PyTorch só CPU, a partir do índice oficial do PyTorch, para não baixar os
vários GB da versão com CUDA. Na primeira subida da API, o modelo de embedding
é baixado do Hugging Face (cerca de 470 MB).

## Variáveis de ambiente

| Variável | Padrão | Para que serve |
| --- | --- | --- |
| `GROQ_API_KEY` | — | Chave da API da Groq (obrigatória). `GROK_API_KEY` também é aceita. |
| `ADMIN_API_KEY` | — | Chave de administração (obrigatória, mínimo de 32 caracteres), exigida no header `X-API-Key` das rotas de `/restaurants`. |
| `WIDGET_SESSION_SECRET` | — | Segredo que assina as sessões do widget (obrigatório, mínimo de 32 caracteres). |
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
| `LOG_LEVEL` | `INFO` | Nível do log (`DEBUG`, `INFO`, `WARNING`, `ERROR` ou `CRITICAL`). A partir de `WARNING`, a trilha do assistente some, menos as falhas. |
| `BACKEND_HOST` | `127.0.0.1` | Só no Docker: endereço da máquina em que a porta é publicada. |
| `BACKEND_PORT` | `8000` | Só no Docker: porta da máquina em que a API responde. |
| `WIDGET_HOST` | `127.0.0.1` | Só no Docker: endereço da máquina em que o container do widget é publicado. |
| `WIDGET_PORT` | `8030` | Só no Docker: porta em que o script do widget e a página de demonstração respondem. |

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
consultar.

Todas as rotas de `/restaurants` exigem a chave de administração no header
`X-API-Key`; sem ela, ou com outra, a resposta é `401`. **Incompatível** com as
versões anteriores: quem chamava a API sem chave precisa passar a enviá-la. Nos
exemplos, a chave vem da variável de shell `ADMIN_API_KEY`, com o mesmo valor
do `.env`:

    export ADMIN_API_KEY=...   # o mesmo valor do .env

Cadastre o restaurante, informando as origens (esquema, host e porta) em que o
widget dele vai rodar:

    curl -X POST http://localhost:8000/restaurants \
      -H "X-API-Key: $ADMIN_API_KEY" \
      -H "Content-Type: application/json" \
      -d '{"name": "Cantina da Praça", "widget_allowed_origins": ["https://cantinadapraca.com.br"]}'

A resposta (`201`) traz o id e as credenciais do widget:

    {"id": 1, "name": "Cantina da Praça", "widget_key": "rk_pub_...",
     "widget_secret": "rk_sec_...", "widget_allowed_origins": ["https://cantinadapraca.com.br"]}

- `widget_key` é pública: vai na tag do widget, no site do restaurante.
- `widget_secret` fica com o backend do restaurante, que o usa para assinar o
  token do cliente logado. **Ele só aparece nesta resposta**: guarde-o e nunca
  o coloque no navegador.
- `widget_allowed_origins` lista as origens em que o widget pode rodar; vazia,
  nenhuma é aceita. Elas são guardadas como o navegador as manda: em
  minúsculas, sem a barra final e sem a porta padrão (`:443` no `https`, `:80`
  no `http`). Origem com caminho (`/cardapio`) ou com outro esquema é recusada
  com `422`.

Para trocar as origens depois (a lista inteira é substituída, e a resposta não
traz o segredo):

    curl -X PUT http://localhost:8000/restaurants/1/widget-origins \
      -H "X-API-Key: $ADMIN_API_KEY" \
      -H "Content-Type: application/json" \
      -d '{"widget_allowed_origins": ["https://cantinadapraca.com.br", "http://localhost:8030"]}'

Envie as fotos do cardápio (de 1 a 10, na ordem das páginas):

    curl -X POST http://localhost:8000/restaurants/1/menu \
      -H "X-API-Key: $ADMIN_API_KEY" \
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

    curl -H "X-API-Key: $ADMIN_API_KEY" "http://localhost:8000/restaurants/1/menu/dishes?page=1&page_size=20"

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

O cliente final conversa com o assistente só pelas rotas do widget
(`/widget/...`), que o navegador chama a partir do site do restaurante. Quem
fala é decidido por uma sessão assinada pelo AtendeAI: o restaurante e o
cliente vêm sempre dela, nunca do endereço nem do corpo da requisição.
**Incompatível** com as versões anteriores: as rotas de clientes e de conversa
em `/restaurants/{restaurant_id}/users/...` deixaram de existir.

**1. Abrir a sessão.** O widget manda a chave pública do restaurante. Toda
rota do widget confere o header `Origin`, que o navegador manda sozinho; com
`curl`, ele precisa ir explícito e estar entre as origens do restaurante:

    export WIDGET_KEY=rk_pub_...       # a widget_key do cadastro
    export ORIGIN=http://localhost:8030

    curl -X POST http://localhost:8000/widget/sessions \
      -H "Origin: $ORIGIN" \
      -H "Content-Type: application/json" \
      -d "{\"restaurant_key\": \"$WIDGET_KEY\"}"

Sem `customer_token`, a sessão é de um **convidado**: um visitante anônimo,
criado na hora, com o nome "Visitante" e sem restrições. Para um cliente
**logado no site do restaurante**, o backend do restaurante assina um token
com o `widget_secret` e o site o entrega ao widget, que o manda em
`customer_token`. O token é um JWT HS256 com o `external_id` em `sub`, o nome,
as restrições e a validade:

    import jwt, datetime
    token = jwt.encode(
        {"sub": "cliente-8841", "name": "Maria", "restrictions": ["glúten"],
         "exp": datetime.datetime.now(datetime.UTC) + datetime.timedelta(hours=1)},
        WIDGET_SECRET, algorithm="HS256",
    )

Na primeira entrada, o cliente é criado no AtendeAI; nas seguintes, o nome e
as restrições são atualizados a partir do token mais recente. Não há rota de
cadastro de cliente: o cadastro vem do restaurante, assinado.

A resposta (`201`) traz a sessão, o restaurante e o cliente:

    {"restaurant_name": "Cantina da Praça",
     "user": {"name": "Visitante", "restrictions": [], "is_guest": true},
     "session_token": "eyJ...", "expires_at": "2026-12-12T18:00:00Z"}

A sessão vale até 7 dias e nunca mais que o token do cliente logado.

**2. Conversar.** Com a sessão em `Authorization: Bearer`:

    export SESSION=eyJ...              # o session_token recebido

    curl -X POST http://localhost:8000/widget/messages \
      -H "Origin: $ORIGIN" \
      -H "Authorization: Bearer $SESSION" \
      -H "Content-Type: application/json" \
      -d '{"content": "O que vocês têm de petisco?"}'

A resposta (`201`) traz a pergunta, a resposta entregue e o `conversation_id`:

    {"id": 1, "conversation_id": 1, "user_message": "O que vocês têm de petisco?",
     "ai_message": "...", "created_at": "2026-12-04T12:00:00"}

A conversa nasce na primeira mensagem. Para continuar, envie o
`conversation_id` recebido, e o assistente lembra das 10 últimas trocas. Para
ver a conversa, paginada e em ordem cronológica:

    curl -H "Origin: $ORIGIN" -H "Authorization: Bearer $SESSION" \
      "http://localhost:8000/widget/conversations/1/messages?page=1&page_size=20"

**3. Cliente e restrições.** `GET /widget/me` devolve o restaurante e o cliente
da sessão, com as restrições atuais. O convidado troca a lista inteira das
dele com `PUT /widget/me/restrictions` (`{"restrictions": ["glúten"]}`); o
cliente logado recebe `403`, porque as dele vêm do cadastro no restaurante.

Regras da conversa:

- As restrições vêm sempre do cadastro: os botões do widget, para o
  convidado, ou o token do restaurante, para o cliente logado. O que o cliente
  escreve na mensagem nunca as altera.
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
| `401` | Chave do widget, token do cliente ou sessão inválidos ou expirados. A mensagem não diz qual parte falhou. |
| `403` | A página não está numa origem permitida do restaurante, ou o cliente logado tentou trocar as restrições. |
| `404` | A conversa não existe ou não é do cliente da sessão. |
| `422` | Mensagem vazia ou com mais de 2000 caracteres, ou restrições fora do formato. |
| `503` | A Groq está indisponível; nada foi gravado. |

## Widget e página de demonstração

A pasta `widget/` tem o chat que o restaurante coloca no próprio site
(`atendeai-widget.js`, um arquivo de JavaScript sem build) e uma página
estática de restaurante para testá-lo (`widget/demo/`). O compose sobe um
container que serve os dois em <http://localhost:8030>, no papel da CDN.

![Página de demonstração da Cantina da Nonna com o widget aberto: o visitante marcou "sem glúten", perguntou "tem massa?" e o assistente respondeu que não há massa sem glúten e sugeriu a Salada verde da horta](widget/demo.png)

**Instalação num site.** O restaurante cola uma tag com a chave pública do
widget dele (a `widget_key` do cadastro) e o endereço da API:

    <script src="https://cdn.exemplo.com/atendeai-widget.js"
            data-restaurant-key="rk_pub_..."
            data-api-url="https://api.exemplo.com" defer></script>

O site precisa estar entre as `widget_allowed_origins` do restaurante. Quando
o cliente entra no site, a página chama `AtendeAI.identify(token)` com o token
assinado pelo backend do restaurante (veja
[Conversando com o assistente](#conversando-com-o-assistente)); quando ele
sai, `AtendeAI.logout()`.

**Roteiro da demonstração, do zero:**

1. Preencha no `.env` a `GROQ_API_KEY`, a `ADMIN_API_KEY` e o
   `WIDGET_SESSION_SECRET` (veja [Rodando com Docker](#rodando-com-docker)).
2. Se houver um banco de uma versão anterior, recrie-o, preservando o cache do
   modelo:

       docker compose down
       docker volume rm atendeai_data

3. Suba a API e o widget:

       docker compose up -d --build --wait

4. Crie a Cantina da Nonna (cardápio fixo, sem OCR nem Groq) e gere a
   configuração da página, com os tokens dos clientes de teste:

       docker compose exec -T backend python -m scripts.seed_demo > widget/demo/demo-config.js

   O `-T` é obrigatório: sem ele, o andamento do seed se mistura ao arquivo.

5. Reconstrua o widget, para a imagem levar a configuração:

       docker compose up -d --build widget

6. Abra <http://localhost:8030/demo/>.

Na página, o chat abre como visitante, que marca as restrições nos botões. O
seletor "Entrar como…" do cabeçalho faz o papel do login do site: Ana ("sem
lactose"), Bruno ("alergia a amendoim") e Carla ("vegetariano") entram com as
restrições do token, só para leitura. Recarregar a página mantém a conversa.

Cuidados:

- **Abra pelo endereço `http://`, nunca como arquivo (`file://`)**: o
  navegador manda `Origin: null`, e a Cantina só aceita
  `http://localhost:8030`.
- **A tag da página aponta para a API em `http://localhost:8000`.** Se o
  `BACKEND_PORT` for outro, edite o `data-api-url` em `widget/demo/index.html`
  e reconstrua o widget.
- **O `demo-config.js` só vale para o banco que o gerou** e fica fora do git.
  Rode o seed de novo depois de recriar o banco ou quando os tokens vencerem,
  em 30 dias. Rodar mais de uma vez não duplica nada.
- **Sem Docker:** com a API rodando, gere a configuração com
  `cd backend && uv run python -m scripts.seed_demo > ../widget/demo/demo-config.js`
  e sirva a pasta com `python3 -m http.server 8030 --bind 127.0.0.1 -d widget`.

## Lendo a trilha de uma resposta

Cada mensagem processada pelo assistente deixa no log uma trilha: qual agente
trabalhou em cada tentativa, o que ele escreveu, o que o validador decidiu e
quantas vezes a resposta voltou para correção. Uma resposta reprovada uma vez
fica assim:

    22:15:28 11ac6da3 ==> run started 2026-12-05  restaurant 1, user 1, history 0, restrictions 1
    22:15:28 11ac6da3 --- attempt 1: assistant
    22:15:29 11ac6da3     search "sobremesa" -> 6 dishes (0.08s)
    22:15:29 11ac6da3       | #11 Pudim
    22:15:29 11ac6da3       | #12 Frutas da estação
    22:15:29 11ac6da3       | ...
    22:15:30 11ac6da3     draft (1.78s, 1 search, 2 model calls)
    22:15:30 11ac6da3       | Temos **Frutas da estação**, sem lactose.
    22:15:30 11ac6da3       | Se quiser algo mais doce, temos Pudim e Brigadeiro de colher...
    22:15:30 11ac6da3 --- attempt 1: validator
    22:15:31 11ac6da3     REJECTED (1.53s, 2 violations)
    22:15:31 11ac6da3       | violation: Recomendação de Pudim, que tradicionalmente contém lactose...
    22:15:31 11ac6da3       | feedback: Remova as recomendações de Pudim e Brigadeiro de colher...
    22:15:31 11ac6da3     <- back to assistant (return 1)
    22:15:31 11ac6da3 --- attempt 2: assistant
    ...
    22:15:32 11ac6da3 --- attempt 2: validator
    22:15:33 11ac6da3     APPROVED (0.61s, 0 violations)
    22:15:33 11ac6da3 <== run finished  APPROVED on attempt 2, 1 return, 4.96s (conversation 1, message 1)

Como ler:

- **Prefixo:** toda linha começa com a hora e o identificador da execução
  (`11ac6da3`). No container a hora é UTC; `docker compose logs -t` mostra a
  data e a hora completas.
- **`==>` e `<==`** abrem e fecham a execução. A abertura traz os ids internos
  do restaurante e do cliente; o fechamento traz o resultado (`APPROVED` ou
  `FALLBACK`, quando a resposta segura foi entregue), as tentativas, os
  retornos ao assistente, o tempo total e os ids da conversa e da mensagem
  gravadas.
- **`---`** mostra o agente que começou a trabalhar (`assistant`, `validator`
  ou `fallback`) e a tentativa.
- **Recuadas,** as linhas do que aconteceu na tentativa: cada busca no
  cardápio, o rascunho, o veredito do validador (`APPROVED`, `REJECTED` ou
  `INCONCLUSIVE`, quando a saída do modelo veio fora do formato), `<-` para a
  volta ao assistente e `->` para a ida à resposta segura.
- **`|`** marca o conteúdo: pratos encontrados, rascunho, violações e feedback,
  com as quebras de linha originais. Textos acima de 2000 caracteres são
  cortados com `...[truncated from N chars]`.
- **`!!!`** marca uma falha da Groq, com o agente, a tentativa, o tipo do erro e
  o status HTTP. Nesse caso não há linha de fechamento, e o cliente recebe `503`.

Para seguir uma resposta, ache o fechamento que traz o `message` da troca, pegue
o identificador do começo da linha e filtre por ele. Com várias conversas ao
mesmo tempo, as trilhas se intercalam, e o filtro separa uma só:

    docker compose logs --no-log-prefix backend | grep "<== run finished"
    docker compose logs --no-log-prefix backend | grep " 11ac6da3 "

O que entra e o que nunca entra:

- **Entra:** o texto de cada rascunho, as violações e o feedback do validador,
  as consultas da busca e os pratos encontrados. Os rascunhos podem citar as
  restrições do cliente, que são dado de saúde: os logs têm o mesmo cuidado do
  banco e não devem ser enviados a serviços externos.
- **Nunca entra:** o nome do cliente, o `external_id`, o texto da mensagem
  escrita por ele, a lista de restrições (só a quantidade), chaves e a mensagem
  de erro da Groq (só o tipo e o status). Cliente, conversa e mensagem aparecem
  só pelos ids internos.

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
