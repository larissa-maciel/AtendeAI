# Proposal

## Why

Hoje o AtendeAI só grava mensagens com uma resposta simulada: não existe agente, não existe cardápio e as `preferences` do usuário são um texto livre que ninguém lê. O objetivo do MVP é um assistente que recomenda pratos do cardápio real de um restaurante e **garante** que a recomendação respeita as restrições alimentares do cliente — uma alergia ignorada é um risco à saúde, não só uma resposta ruim. Como o produto vai virar um widget que vários restaurantes embutem nos próprios sites, o modelo de dados já precisa nascer separado por restaurante.

## What Changes

- **Restaurante como tenant**: nova entidade `Restaurant`. Usuários, conversas, pratos e índice vetorial passam a pertencer a um restaurante.
- **BREAKING** `User.preferences` (texto livre) vira `User.restrictions` (`list[str]`), e o usuário ganha `external_id` — o id dele no sistema do restaurante, único dentro do restaurante.
- **BREAKING** As rotas planas `POST /users`, `POST /conversations` e `POST /messages` são substituídas por rotas aninhadas em `/restaurants/{restaurant_id}/...`. O cliente identifica o usuário pelo `external_id`; as restrições são carregadas do banco de forma determinística, sem passar pelo LLM.
- **BREAKING** `Message.thread_id` é removido: a conversa já é o fio do histórico.
- Upload de cardápio por foto: o restaurante envia 1..N imagens numa requisição, que **substitui** o cardápio anterior. As imagens passam por OCR (Tesseract), o texto é estruturado em pratos por um LLM, os pratos são gravados no SQL (fonte da verdade) e um índice FAISS exclusivo do restaurante é reconstruído.
- Embeddings locais com `intfloat/multilingual-e5-small` via `langchain-huggingface`, com PyTorch só CPU. A Groq não oferece modelo de embedding na conta usada.
- Grafo LangGraph com **agentic RAG**: o assistente decide quando e o que buscar pela tool `search_menu`, que só enxerga o índice do restaurante da conversa.
- Validador com saída estruturada (`respect`, `feedback`, `violations`): confere se os pratos citados vieram da busca e se respeitam as restrições. Reprovado, a resposta volta ao assistente com o feedback; estourado o limite de tentativas, o usuário recebe uma resposta segura, nunca uma resposta reprovada.
- Listagens (pratos, mensagens) passam a ser paginadas.
- Sem autenticação nesta change: ela entra junto com o widget, numa change própria.

## Capabilities

### New Capabilities
- `restaurant-tenancy`: cadastro de restaurantes e de seus usuários, identificados por `external_id`, com a lista de restrições alimentares de cada um.
- `menu-ingestion`: envio do cardápio por foto, OCR, extração estruturada dos pratos, persistência e manutenção do índice vetorial por restaurante.
- `menu-assistant`: conversa com o cliente — carga determinística das restrições, recomendação com agentic RAG, validação das restrições, ciclo de correção, resposta segura e histórico.

### Modified Capabilities
<!-- Nenhuma: ainda não existem specs no projeto. -->

## Impact

- **Código**: `backend/models/`, `schemas/`, `repositories/`, `controllers/` e `routes/` de usuário, conversa e mensagem são reescritos; novos módulos para restaurante e prato; `backend/services/graph/` e `backend/services/ingestion/` deixam de ser esqueletos vazios. `services/graph/utils/llm.py` corrige o import `backend.core.settings`, que não resolve quando a API roda a partir de `backend/`.
- **API**: todas as rotas atuais mudam de caminho e de contrato.
- **Banco**: sem Alembic, o `create_all` não altera tabelas existentes; o `backend/data/db.sqlite3` de desenvolvimento precisa ser recriado.
- **Dependências Python**: `langgraph` (explícita), `langchain-huggingface`, `sentence-transformers`, `torch` (índice CPU), `faiss-cpu`, `langchain-community`, `pytesseract`, `pillow`, `python-multipart`. `langchain-ollama` deixa de ser necessária.
- **Sistema**: pacotes `tesseract-ocr` e `tesseract-ocr-por` precisam estar instalados no host ou na imagem.
- **Disco**: índices em `backend/data/indexes/<restaurant_id>/`; modelo de embedding (~470 MB) baixado do Hugging Face no primeiro uso.
- **Custo de LLM**: cada mensagem passa a fazer pelo menos 3 chamadas à Groq (assistente com tool, assistente com resposta, validador), e cada upload faz 1 chamada de estruturação.
