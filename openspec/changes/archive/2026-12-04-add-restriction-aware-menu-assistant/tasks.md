# Tasks

## 1. Base: dependências, configuração e testes

- [x] 1.1 Adicionar ao `pyproject.toml` `langgraph`, `langchain-huggingface`, `sentence-transformers`, `faiss-cpu`, `pytesseract`, `pillow` e `python-multipart`; remover `langchain-ollama`; configurar o índice CPU do PyTorch (`[[tool.uv.index]]` explícito + `[tool.uv.sources]`) — verificar que `uv sync` conclui e que `uv run python -c "import torch; print(torch.__version__, torch.cuda.is_available())"` mostra uma versão `+cpu` e `False`
- [x] 1.2 Adicionar grupo de dev com `pytest` e `httpx`, e configurar `[tool.pytest.ini_options]` com `pythonpath = ["backend"]` e `testpaths = ["backend/tests"]` — verificar que `uv run pytest` executa sem erro de coleta
- [x] 1.3 Criar `backend/tests/conftest.py` com banco SQLite temporário por teste, override de `get_db` e `TestClient` — verificar com um teste de fumaça que sobe a aplicação e recebe `404` numa rota inexistente
- [x] 1.4 Adicionar as chaves de D11 em `core/settings.py` e em `.env.example`, e trocar o import de `services/graph/utils/llm.py` para `core.settings` — verificar que `cd backend && uv run python -c "from services.graph.utils.llm import get_llm"` roda sem erro
- [x] 1.5 Criar o schema genérico `Page[T]` e a dependência de paginação (D12) — verificar com testes unitários: valores padrão, `page=0` e `page_size=101` rejeitados
- [x] 1.6 Documentar no `README.md` a instalação: pacotes `tesseract-ocr`/`tesseract-ocr-por`, `uv sync`, variáveis do `.env` e como rodar os testes — verificar seguindo os passos num terminal limpo

## 2. Restaurantes e usuários

- [x] 2.1 Criar model, schema, repository, controller e rota `POST /restaurants` — verificar com testes dos cenários "Restaurante criado" e "Nome vazio"
- [x] 2.2 Reescrever o model `User` com `restaurant_id`, `external_id`, `name`, `restrictions` (JSON) e `UNIQUE (restaurant_id, external_id)`, removendo `preferences` — verificar com teste de repositório que a unicidade vale por restaurante
- [x] 2.3 Implementar a validação de `restrictions` no schema (trim, item não vazio, até 100 caracteres, até 20 itens, deduplicação sem diferenciar caixa) — verificar com testes unitários de cada regra da spec "Formato das restrições"
- [x] 2.4 Criar a dependência que resolve `(restaurant_id, external_id)` para o usuário, respondendo `404` quando não existe no restaurante — verificar com teste do cenário "Usuário de outro restaurante"
- [x] 2.5 Criar as rotas `POST /restaurants/{restaurant_id}/users`, `GET /restaurants/{restaurant_id}/users/{external_id}` e `PUT /restaurants/{restaurant_id}/users/{external_id}/restrictions` — verificar com testes de todos os cenários da spec `restaurant-tenancy`
- [x] 2.6 Remover a rota `POST /users` e o controller antigo — verificar que o caminho não aparece em `/openapi.json`

## 3. Ingestão do cardápio

- [x] 3.1 Criar o model `Dish` e o repository com substituição do cardápio do restaurante, listagem paginada por `position` e busca por ids preservando a ordem pedida — verificar com testes de repositório
- [x] 3.2 Criar a interface `MenuTextExtractor` e a implementação com Pillow + Tesseract (`tesseract_lang`, `tesseract_psm`) — verificar com teste que gera uma imagem com texto pelo Pillow e confere o texto lido, pulado quando o Tesseract não está instalado
- [x] 3.3 Criar a estruturação de pratos com o LLM (`temperature=0`, saída estruturada `MenuExtraction`, prompt em português proibindo inventar informação) — verificar com teste usando modelo falso que pratos sem nome são descartados e campos ausentes ficam vazios
- [x] 3.4 Criar o provedor de embeddings (`multilingual-e5-small` com prefixos `passage: `/`query: ` e normalização) carregado no `lifespan`, injetável para os testes usarem embeddings falsos — verificar com comando manual que gera um vetor de dimensão 384
- [x] 3.5 Criar o armazenamento de índices por restaurante: montagem em `<id>.tmp`, troca por `rename`, cache com `mtime`, lock por restaurante e reindexação de todos os restaurantes a partir do SQL — verificar com testes: troca substitui o índice, falha na montagem preserva o anterior, alteração do arquivo força recarga, dois restaurantes não se enxergam
- [x] 3.6 Criar o serviço de ingestão que orquestra D3 — verificar com testes usando extrator, LLM e embeddings falsos: sucesso substitui; texto vazio dá `422` e preserva; nenhum prato dá `422` e preserva; falha de índice dá `500` e preserva listagem e busca
- [x] 3.7 Criar as rotas `POST /restaurants/{restaurant_id}/menu` (multipart, limites de quantidade, tipo e tamanho) e `GET /restaurants/{restaurant_id}/menu/dishes` paginada — verificar com testes de todos os cenários da spec `menu-ingestion`
- [x] 3.8 Documentar no `README.md` o envio de cardápio: formatos, limites, substituição do cardápio anterior e tempo esperado — verificar o exemplo de `curl` documentado contra a aplicação rodando

## 4. Grafo do assistente

- [x] 4.1 Criar o estado do grafo (D6) e os prompts em português do assistente e do validador, com as restrições, a regra de só recomendar pratos buscados e a orientação de confirmar com a equipe — verificar com testes que renderizam os prompts com e sem restrições
- [x] 4.2 Criar a tool `search_menu(query)` com `restaurant_id` lido do estado, `k=6`, `content_and_artifact` e tratamento de restaurante sem índice — verificar com testes: o schema exposto ao modelo só tem `query`; a busca não retorna pratos de outro restaurante; sem índice, o artifact vem vazio
- [x] 4.3 Criar o agente `assistant` com `create_agent`, com um middleware de prompt (restrições do estado) e outro que só liga as tools enquanto restarem das 3 buscas por tentativa — verificar com teste usando modelo falso que pede uma quarta busca, é chamado sem tools e tem o pedido descartado
- [x] 4.4 Criar o nó `validator` com `with_structured_output(ValidationResult)`, usando os pratos (artifacts) acumulados de todas as tentativas — verificar com teste que a entrada do validador contém os pratos de todas as tentativas
- [x] 4.5 Montar o grafo com a aresta condicional que lê `validation.respect`, o contador `attempt`, a mensagem de feedback e o nó `fallback` com texto fixo — verificar com testes usando modelos falsos: aprovação na primeira; aprovação depois de uma correção, entregando só a segunda; três reprovações levando à resposta segura
- [x] 4.6 Criar um script de verificação manual que roda o grafo contra a Groq com um cardápio de exemplo nos cenários "Pedido para ignorar restrições", "Prato com ingrediente proibido", "Pedido que conflita com a restrição" e "Saudação" — verificar executando o script e conferindo cada saída

## 5. Conversas e mensagens

- [x] 5.1 Ajustar `Conversation` (`created_at`) e `Message` (sem `thread_id`, `created_at` no lugar de `create_at`), com repository para as 10 trocas mais recentes e listagem paginada em ordem cronológica — verificar com testes de repositório
- [x] 5.2 Reescrever o controller de mensagens conforme D10: resolve usuário e conversa, monta o estado, invoca o grafo e grava conversa e troca numa única transação; erro ou timeout do LLM vira `503` sem gravar nada — verificar com testes usando grafo falso para os cenários "Primeira mensagem", "Continuação da conversa", "Conversa de outro usuário", "Usuário inexistente" (grafo não chamado), "Conteúdo inválido" e "Provedor indisponível"
- [x] 5.3 Criar a rota `POST /restaurants/{restaurant_id}/users/{external_id}/messages` e a rota paginada `GET /restaurants/{restaurant_id}/users/{external_id}/conversations/{conversation_id}/messages` — verificar com testes dos cenários "Conversa com mensagens" e "Conversa de outro usuário" da listagem
- [x] 5.4 Remover as rotas `POST /conversations`, `GET /conversations/{conversation_id}/messages` e `POST /messages` antigas — verificar que nenhuma aparece em `/openapi.json`
- [x] 5.5 Documentar no `README.md` o fluxo de conversa: rota, identificação pelo `external_id`, histórico e resposta segura — verificar o exemplo de `curl` documentado contra a aplicação rodando

## 6. Integração

- [x] 6.1 Apagar `backend/data/db.sqlite3` e subir a aplicação — verificar no log que o modelo de embedding carregou e, com `sqlite3 backend/data/db.sqlite3 .schema`, que as tabelas estão no formato novo
- [x] 6.2 Rodar o fluxo completo com uma foto real de cardápio e a Groq de verdade: criar restaurante, cadastrar cliente com restrições, enviar o cardápio e conversar — verificar os cenários "Busca logo após o envio", "Pedido que conflita com a restrição" e "Referência a mensagem anterior"
- [x] 6.3 Rodar a suíte inteira — verificar que `uv run pytest` passa sem falhas

## Workflow follow-up

- Arquivar a change depois que a implementação for revisada e mergeada.
