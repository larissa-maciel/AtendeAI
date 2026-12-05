# Spec Delta

## REMOVED Requirements

### Requirement: Envio de mensagem pelo external_id
**Reason**: a conversa passa a acontecer só pelo widget, onde o restaurante e o cliente vêm da sessão assinada e não do endereço da requisição. Uma rota que recebe o cliente no endereço deixaria o navegador escolher de quem são as restrições e as conversas.
**Migration**: `POST /widget/messages` (spec `widget-api`), com a sessão aberta em `POST /widget/sessions`. As regras do assistente (restrições do banco, validação, correção, resposta segura, histórico e `503`) continuam as mesmas.

### Requirement: Listagem paginada das mensagens
**Reason**: o histórico passa a ser lido só pelo cliente da sessão, pelo widget.
**Migration**: `GET /widget/conversations/{conversation_id}/messages` (spec `widget-api`), com a mesma paginação (`page`, `page_size`, `items` e `total`).
