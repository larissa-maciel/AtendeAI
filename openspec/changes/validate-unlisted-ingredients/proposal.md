# Proposal

## Why

Quando o cardápio extraído da foto não lista os ingredientes (todos os pratos com `ingredients: []`), o validador aprova pratos que qualquer pessoa sabe que conflitam com a restrição do cliente. O prompt atual manda não reprovar "um ingrediente que o cardápio não lista", e na prática isso deixou passar espaguete para quem não consome glúten e feijoada para quem não come porco. Medido com 36 execuções de risco, o validador corrigiu só 1 em cada 10 respostas inseguras nesse cardápio.

## What Changes

- O validador passa a usar o conhecimento da receita tradicional do prato quando os ingredientes não estão listados (ou estão só em parte), com um critério de certeza: reprova quando o item proibido é parte que define o prato (trigo na massa, peixe na moqueca) e aprova, com a orientação de confirmar com a equipe, quando o item só aparece em algumas versões da receita ou como tempero, gordura ou acompanhamento.
- O feedback de uma reprovação por esse critério diz que o cardápio não lista os ingredientes, que a receita tradicional leva o item proibido e que o assistente deve oferecer outra opção.
- Nada muda na API, no grafo nem no prompt do assistente.

## Capabilities

### New Capabilities
<!-- Nenhuma. -->

### Modified Capabilities
- `menu-assistant`: a validação antes da entrega ganha um requisito para pratos sem ingredientes listados.

## Impact

- **Código**: o prompt do validador em `backend/services/graph/prompts/validator.py` e o teste dele. Nenhuma rota, controller, repository ou model é alterado.
- **Custo de LLM**: sem chamadas novas por mensagem. Nos cenários de risco do cardápio sem ingredientes, mais respostas são reprovadas e refeitas, o que sobe o tempo no percentil 95 (de 1,5 s para 3,6 s por execução); a mediana não muda.
- **Comportamento**: um prato como lasanha ou feijoada deixa de ser recomendado a quem tem a restrição correspondente quando o cardápio não lista ingredientes.
