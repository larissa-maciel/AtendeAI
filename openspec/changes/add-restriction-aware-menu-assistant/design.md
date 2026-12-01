# Design

## Context

Motivação em `proposal.md`; comportamento esperado nas specs `restaurant-tenancy`, `menu-ingestion` e `menu-assistant`.

Estado atual que molda as escolhas:

- FastAPI + SQLAlchemy com SQLite em `backend/data/db.sqlite3`. As tabelas nascem por `Base.metadata.create_all` no `lifespan` de `backend/index.py`; não há Alembic, então nenhuma coluna existente é alterada automaticamente.
- Camadas `routes/ -> controllers/ -> repositories/` com métodos estáticos e sessão injetada por `Depends(get_db)`. A aplicação roda a partir de `backend/`, e os imports são relativos a essa pasta (`from data.database import ...`).
- `backend/services/graph/` e `backend/services/ingestion/` existem só como esqueleto vazio. `services/graph/utils/llm.py` importa `backend.core.settings`, que não resolve quando a API roda a partir de `backend/`.
- LLM via Groq (`openai/gpt-oss-20b`). A conta não oferece nenhum modelo de embedding; oferece também `openai/gpt-oss-120b`.
- Tesseract não está instalado na máquina de desenvolvimento.

## Goals / Non-Goals

**Goals:**
- Identidade e restrições do cliente resolvidas de forma determinística, pelo SQL, antes de qualquer chamada ao LLM.
- O validador decide com base em dados do SQL (pratos que a busca de fato retornou), nunca no texto que o assistente escreveu sobre eles.
- Isolamento entre restaurantes garantido pela estrutura (um índice por restaurante, restaurante injetado na tool), não por um filtro que alguém pode esquecer.
- Para quem envia o cardápio, o envio é tudo ou nada: ou o cardápio novo vale por inteiro, ou o antigo continua valendo.

**Non-Goals:**
- Autenticação e autorização (entram na change do widget).
- Alembic e migrations versionadas.
- Processamento assíncrono do cardápio (fila, worker, polling de status).
- Revisão humana dos pratos extraídos antes de publicar, e edição de um prato isolado.
- Filtro determinístico de alérgenos: as restrições são texto livre e o julgamento é do validador.
- Coordenação entre vários processos do servidor no envio de cardápio.
- Resposta em streaming.

## Decisions

### D1. Modelo de dados

```
Restaurant
  id, name
     |
     +--1:N--> User
     |           id, restaurant_id, external_id, name, restrictions (JSON list[str])
     |           UNIQUE (restaurant_id, external_id)
     |              |
     |              +--1:N--> Conversation
     |                          id, user_id, created_at
     |                             |
     |                             +--1:N--> Message
     |                                         id, conversation_id,
     |                                         user_message, ai_message, created_at
     |
     +--1:N--> Dish
                 id, restaurant_id, position, name, description,
                 ingredients (JSON list[str]), price (Numeric 10,2), category
```

- `restrictions` como coluna JSON, não tabela filha: a lista é sempre lida e gravada inteira, nunca consultada item a item. Tabela filha só traria joins sem ganho.
- `Message` mantém o formato atual de uma linha por troca (pergunta + resposta). `thread_id` sai, porque a conversa já é o fio; `create_at` passa a se chamar `created_at`, aproveitando que o banco será recriado.
- `Dish.position` guarda a ordem em que o prato apareceu no cardápio, para a listagem seguir a ordem das páginas.
- Como o banco de desenvolvimento será recriado, não há conversão de `preferences` para `restrictions`.

### D2. Identidade pela rota

Todas as rotas de cliente ficam sob `/restaurants/{restaurant_id}/users/{external_id}`. Uma dependência do FastAPI resolve o par para o `User` com uma única consulta e responde `404` se não existir — inclusive quando o usuário existe em outro restaurante. A conversa informada é validada contra esse usuário. Assim, quem chama o grafo já recebe restaurante, usuário e restrições resolvidos; o LLM nunca participa dessa decisão.

Alternativa considerada: manter `POST /messages` com `conversation_id` e derivar o usuário da conversa. Rejeitada porque o widget vai identificar o cliente pelo `external_id`, e a autenticação futura vai validar exatamente esse par.

### D3. Pipeline de ingestão do cardápio

```
POST /restaurants/{id}/menu  (1..10 imagens)
   |
   v
 validar quantidade, tipo e tamanho ---------> 422 / 415 / 413
   |
   v
 para cada imagem, na ordem enviada:
   Pillow: tons de cinza, autocontraste, ampliar se pequena
   Tesseract: lang=por  ->  texto da pagina
   |
   v
 texto vazio? -------------------------------> 422, cardapio antigo intacto
   |
   v
 LLM (temperature 0, saida estruturada)
   texto de todas as paginas -> MenuExtraction { dishes: [ExtractedDish] }
   |
   v
 nenhum prato? ------------------------------> 422, cardapio antigo intacto
   |
   v
 lock do restaurante (em memoria)
   SQL: DELETE dishes do restaurante; INSERT novos; flush (gera ids)
   FAISS: monta o indice novo em data/indexes/<id>.tmp/
   falhou? -> ROLLBACK, apaga .tmp ------------> 500, cardapio antigo intacto
   COMMIT
   troca de diretorio: <id> -> <id>.old ; <id>.tmp -> <id> ; apaga <id>.old
   |
   v
 201 com os pratos gravados
```

- **Estruturar antes de indexar.** Texto cru de OCR, picotado em pedaços, mistura pratos e preços. O validador precisa de "prato X tem os ingredientes Y", então cada prato vira um registro e um documento.
- **SQL antes do FAISS.** O SQL é a fonte da verdade: lista e pagina os pratos, entrega os dados completos ao validador e permite reconstruir todos os índices se o modelo de embedding mudar, sem refazer OCR.
- **O índice é montado antes do commit** para que uma falha de indexação desfaça também a troca no SQL. A troca de diretório acontece depois do commit e é feita por `rename`, que é atômico no mesmo sistema de arquivos.
- **OCR atrás de uma interface** (`MenuTextExtractor`), com a implementação Tesseract como única nesta change. Trocar por um modelo de visão no futuro não mexe no resto do pipeline.
- **Processamento síncrono**, dentro da requisição. Alternativa considerada: tarefa em segundo plano com consulta de status. Rejeitada para o MVP porque exige guardar estado do job e um contrato de polling; um cardápio leva dezenas de segundos, o que é aceitável numa tela de administração.
- **Alternativa considerada: modelo de visão no lugar do Tesseract.** Fora do escopo por decisão do produto; a interface acima deixa a porta aberta.

### D4. Um índice FAISS por restaurante

```
backend/data/indexes/
  1/   index.faiss
  2/   index.faiss
```

- O `faiss-cpu` é usado direto, sem o wrapper do LangChain. Cada prato vira um vetor gerado a partir do nome, categoria, descrição e ingredientes em texto corrido, gravado com o `dish_id` como identificador num `IndexIDMap2` sobre `IndexFlatIP`. Com vetores normalizados, o produto interno é a similaridade de cosseno.
- O índice só responde "quais `dish_id` estão mais perto desta consulta"; os dados do prato vêm sempre do SQL. Não existe docstore.
- Persistência com `faiss.write_index` e `faiss.read_index`, o formato binário do próprio FAISS, sem pickle.
- **Escrita:** sempre reconstrução completa a partir dos pratos do restaurante no SQL. Cardápios têm dezenas de pratos; reconstruir custa menos que manter atualização incremental correta.
- **Leitura:** cache em memória por `restaurant_id`, guardando junto o `mtime` de `index.faiss`. Se o arquivo mudou, o índice é recarregado. Isso cobre a troca feita pelo envio e funciona mesmo com mais de um processo servindo a API.
- **Concorrência na escrita:** um `threading.Lock` por restaurante serializa envios simultâneos no mesmo processo. Vários processos enviando o cardápio do mesmo restaurante ao mesmo tempo é um caso fora do escopo.
- **Alternativa considerada: o wrapper `FAISS` do `langchain-community`.** Rejeitada: o pacote está sendo descontinuado e não recebe mais manutenção, e o wrapper grava um docstore em pickle que exige `allow_dangerous_deserialization=True` na leitura. Com o SQL guardando os pratos, esse docstore seria redundante.
- **Alternativa considerada: um índice único filtrado por `restaurant_id`.** Rejeitada: todo envio reconstruiria o índice de todos os restaurantes, toda busca precisaria aplicar o filtro, e esquecer o filtro uma vez vaza o cardápio de outro restaurante.

### D5. Embeddings locais

- `HuggingFaceEmbeddings` (`langchain-huggingface`) com `intfloat/multilingual-e5-small`: 118M parâmetros, licença MIT, multilíngue, roda bem em CPU.
- O e5 foi treinado com prefixos: `encode_kwargs={"prompt": "passage: ", "normalize_embeddings": True}` para os pratos e `query_encode_kwargs={"prompt": "query: ", "normalize_embeddings": True}` para as buscas. O prefixo é aplicado na codificação e não faz parte do texto do prato.
- Instância única, carregada no `lifespan` da aplicação, para que a primeira requisição não pague o carregamento do modelo.
- PyTorch só CPU via índice dedicado no `pyproject.toml` (`[[tool.uv.index]]` apontando para `download.pytorch.org/whl/cpu`, com `explicit = true`, e `[tool.uv.sources]` fixando `torch` nele). O PyTorch padrão do PyPI no Linux traz CUDA e ocupa vários GB.
- Nome do modelo em `settings`. Trocar o modelo exige reconstruir todos os índices; para isso existe uma função de reindexação que percorre os restaurantes a partir do SQL.
- Alternativas consideradas: Groq (sem modelo de embedding na conta); xAI (outro provedor e outra chave); Ollama (mais um serviço para operar); `fastembed` (mais leve, mas com menos modelos multilíngues na versão Python).

### D6. Grafo LangGraph

```
 estado inicial, montado pelo controller a partir do SQL:
 restaurant_id, restrictions, historico (10 trocas), mensagem atual
               |
               v
      +------------------+    tool_calls     +--------------------+
 +--> |    assistant     | ----------------> |    search_menu     |
 |    | tools so enquanto| <---------------- |    (ToolNode)      |
 |    | search_count < 3 |    ToolMessage    +--------------------+
 |    +------------------+    + artifact
 |             | sem tool_calls
 |             v
 |    +------------------+
 |    |    validator     |
 |    +------------------+
 |       |            |
 | false |            | true
 | attempt < 3        v
 +-------+           END  (final_answer = rascunho aprovado)
         |
         +-- false e attempt = 3 --> fallback --> END  (final_answer = texto fixo)
```

Estado (`TypedDict`): `messages` (histórico + mensagens do turno, com reducer `add_messages`), `restaurant_id`, `restrictions`, `attempt`, `search_count`, `validation`, `final_answer`.

- **Limite de buscas:** o nó `assistant` só liga as tools ao modelo enquanto `search_count < 3`. Atingido o limite, o modelo é chamado sem tools e precisa responder.
- **Limite de tentativas:** `attempt` conta respostas validadas. Reprovada e `attempt < 3`, o grafo volta ao `assistant` com o feedback e zera `search_count`. Na terceira reprovação, vai para `fallback`.
- **Alternativa considerada: busca fixa antes do assistente.** Rejeitada porque usa a mensagem crua como consulta: perguntas de continuação ("e esse tem cebola?") viram consultas sem sentido, e um pedido que conflita com a restrição ("quero massa" sendo "sem glúten") recupera só pratos incompatíveis, deixando o ciclo de correção sem alternativa e empurrando quase tudo para o fallback.

### D7. Tool `search_menu`

- Assinatura vista pelo LLM: `search_menu(query: str)`. O `restaurant_id` é lido do estado do grafo pelo runtime da tool e **não** faz parte do schema; o modelo não tem como escolher outro restaurante.
- Busca os `k=6` vetores mais próximos, cujos identificadores já são `dish_id`, e carrega os pratos completos do SQL.
- `response_format="content_and_artifact"`: o `content` é o texto que o modelo lê (nome, descrição, ingredientes, preço); o `artifact` é a lista de pratos estruturada, que fica na `ToolMessage` e não vai para o modelo. O validador usa o artifact.
- Restaurante sem índice: `content` informa que o cardápio não está disponível e o `artifact` vem vazio.

### D8. Validador

- LLM com `temperature=0` e `with_structured_output(ValidationResult)`, onde `ValidationResult = {respect: bool, feedback: str | None, violations: list[str]}`.
- Entrada: o rascunho, as restrições e a união dos artifacts de todas as `ToolMessage` daquela mensagem (todas as tentativas).
- Checagens, nesta ordem: (1) todo prato citado está entre os pratos retornados; (2) nenhum prato citado conflita com uma restrição, considerando nome, descrição e ingredientes; (3) se há restrições e pratos recomendados, a resposta orienta confirmar ingredientes com a equipe.
- **Roda sempre**, mesmo para cliente sem restrições, porque a checagem (1) pega prato inventado. Isso substitui a ideia inicial de pular o validador quando não há restrições.
- Por que um LLM e não uma regra: as restrições são texto livre ("vegetariano" contra "bacon", "sem glúten" contra "farinha de trigo") e exigem julgamento semântico.
- **Alternativa considerada:** o assistente devolver uma saída estruturada com os `dish_id` recomendados. Rejeitada no MVP porque combinar tools com saída estruturada final complica o nó do assistente; o validador já faz a correspondência pelo nome contra os artifacts.

### D9. Correção e resposta segura

- O feedback entra no estado do grafo como uma mensagem de instrução para o assistente, só naquela execução. Nunca é gravado nem devolvido ao cliente.
- O texto da resposta segura é uma constante em português no módulo do grafo, não gerada por LLM.

### D10. Orquestração no controller

1. A dependência da rota resolve `User` (D2) e, se houver `conversation_id`, a `Conversation`.
2. O controller carrega as 10 trocas mais recentes da conversa e monta o estado inicial.
3. Invoca o grafo.
4. Grava, numa única transação, a conversa (se for nova) e a `Message` com a pergunta e a `final_answer`.
5. Erro ou timeout da Groq em qualquer ponto vira `503`. Como nada foi gravado antes do passo 4, uma falha não deixa conversa vazia nem troca pela metade.

### D11. Configuração

Novas chaves em `core/settings.py`: `assistant_model` e `validator_model` (padrão `openai/gpt-oss-20b`, separados para permitir o plano B de usar o `120b` só no assistente), `embedding_model`, `indexes_dir`, `tesseract_lang` (padrão `por`), `tesseract_psm`, `menu_max_files` (10), `menu_max_file_mb` (10), `llm_timeout_seconds`. O import em `services/graph/utils/llm.py` passa a ser `from core.settings import settings`.

### D12. Paginação

Um schema genérico `Page[T]` com `items`, `total`, `page` e `page_size`, e uma dependência que valida `page >= 1` e `1 <= page_size <= 100`. Usado pela listagem de pratos e de mensagens.

## Risks / Trade-offs

- [Tesseract erra em foto de cardápio: colunas, fontes decorativas, iluminação] → pré-processamento com Pillow, `psm` configurável, a resposta do envio devolve os pratos para o restaurante conferir, e a interface de OCR permite troca futura.
- [O `gpt-oss-20b` deixa de chamar a tool e inventa prato] → a checagem (1) do validador reprova e pede a busca; se nos testes isso for frequente, `assistant_model` passa para `openai/gpt-oss-120b` sem mudar código.
- [O cardápio não lista todos os ingredientes] → o validador só checa o que está escrito; a orientação obrigatória de confirmar com a equipe cobre a lacuna.
- [O validador, sendo LLM, erra para os dois lados] → `temperature=0`, prompt em forma de checklist, testes com cardápios de exemplo; erro persistente cai na resposta segura, nunca numa resposta reprovada.
- [Envio do cardápio leva dezenas de segundos] → aceitável para o MVP; o cliente da API precisa de timeout compatível. Processamento assíncrono fica para quando houver uso real.
- [Limite de requisições da Groq: cada mensagem faz ao menos 3 chamadas] → erro 429 vira `503` com mensagem clara; o volume do MVP não deve atingir o limite.
- [PyTorch e modelo pesam centenas de MB, e o modelo é baixado no primeiro uso] → índice CPU do PyTorch; o download acontece no `lifespan`, não no meio de uma requisição.
- [Sem autenticação, qualquer um com acesso à API troca cardápio e lê restrições] → aceitável só em ambiente local; a API não deve ser exposta publicamente antes da change do widget.
- [Restrições alimentares podem ser dado de saúde (dado pessoal sensível na LGPD) e vão no prompt para a Groq, fora do Brasil] → nesta change, enviar só as restrições, sem nome nem identificador do cliente; base legal, transferência internacional e minimização são revistas na change do widget, antes de qualquer cliente real.

## Migration Plan

Só existe ambiente de desenvolvimento:

1. Instalar `tesseract-ocr` e `tesseract-ocr-por` no sistema.
2. `uv sync` para instalar as dependências novas, com o PyTorch vindo do índice CPU.
3. Apagar `backend/data/db.sqlite3`; o `lifespan` recria as tabelas no formato novo.
4. Subir a aplicação; o primeiro start baixa o modelo de embedding.

Rollback: voltar o código pelo git e apagar de novo o banco e `backend/data/indexes/`. Os dados de desenvolvimento não são preservados.

## Open Questions

- Quando adotar Alembic. Vai ser necessário antes do primeiro ambiente com dados reais; até lá, recriar o banco basta.
- Se, com cardápios reais, a qualidade do Tesseract justificar trocar o OCR por um modelo de visão.
