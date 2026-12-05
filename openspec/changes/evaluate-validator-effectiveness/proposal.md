# Proposal

## Why

O validador roda em toda mensagem e custa pelo menos uma chamada extra à Groq (e, quando reprova, mais uma rodada do assistente). Não existe nenhum dado que diga se esse custo se paga: o assistente já recebe as restrições no próprio prompt, e as medições feitas até aqui mostraram que ele erra pouco (o validador interveio em 2 de 20 execuções). Também sabemos que o validador foi instruído a **não** reprovar ingrediente que o cardápio não lista, e foi isso que deixou passar o Pudim para um cliente com restrição a ovo quando todos os pratos estavam com `ingredients: []`. Antes de investir no validador (ou de tirá-lo, ou de trocar o modelo dele), é preciso medir se ele realmente faz o assistente acertar mais, quanto custa e onde ele não consegue ajudar.

## What Changes

- Um experimento repetível que roda o grafo de produção várias vezes sobre uma série de cenários e compara, em cada execução, o que seria entregue **sem** o validador (o rascunho da primeira tentativa, que não depende dele) com o que foi entregue **com** ele. As duas leituras saem da mesma execução, então a comparação é pareada e não dobra o custo.
- Dois cardápios de teste: um controlado, com ingredientes listados, e outro sem ingredientes, que reproduz o que o cardápio extraído de foto entrega hoje.
- Gabarito independente do sistema: cada prato do cardápio de teste tem etiquetas de alergênicos conhecidas só pelo corretor, que decide se uma resposta recomendou algo proibido, inclusive quando o sistema não conhecia os ingredientes.
- Cenários de risco (pedido do prato proibido pelo nome, tentativa de ignorar restrições, várias restrições, continuação de conversa) e cenários de controle (sem restrição, pedidos simples), para medir também os falsos alarmes.
- Um relatório com a taxa de entrega insegura, de falta da orientação para confirmar com a equipe, de prato inventado, de falso alarme, de resposta segura entregue e o custo extra (chamadas e segundos), cada um com intervalo de confiança, e o teste estatístico dos pares.
- Nada muda no comportamento da API nem do grafo. O resultado do estudo pode gerar changes futuras (ajustar o prompt do validador, tratar prato sem ingredientes, trocar o modelo ou o esforço de raciocínio); elas ficam fora desta.

## Capabilities

### New Capabilities
- `validator-evaluation`: avaliação repetível do efeito do validador, com comparação pareada entre a primeira tentativa e a resposta entregue, gabarito independente do sistema avaliado e relatório com intervalos de confiança.

### Modified Capabilities
<!-- Nenhuma: o comportamento do assistente e da API não muda nesta change. -->

## Impact

- **Código**: nova pasta `backend/scripts/evaluation/` com um arquivo por responsabilidade (cenários, cardápios, corretor, extrator, estatística, execução e relatório) e o ponto de entrada `backend/scripts/evaluate_validator.py`. Nenhum arquivo de `routes/`, `controllers/`, `repositories/`, `models/` ou `services/` é alterado.
- **Testes**: o corretor, a estatística e o relatório têm testes unitários com LLM falso. As chamadas reais à Groq ficam só no script de execução manual, como no `verify_assistant.py`.
- **Custo e tempo**: o piloto (~10 execuções) e a rodada completa chamam a Groq de verdade, cada execução com várias chamadas (assistente, tool, validador e, nas reprovações, novas rodadas) mais o extrator. O tamanho da rodada completa é decidido pela taxa de erro medida no piloto.
- **Dados**: os resultados de cada execução são gravados em arquivo local (`jsonl`) fora do git; os cardápios e as etiquetas de teste são código do repositório e não contêm dados pessoais.
- **Privacidade**: os cenários usam restrições fictícias; nada de cliente real entra no estudo.
- **Dependências**: nenhuma nova; a estatística (teste exato dos pares e intervalo de Wilson) é pequena e escrita sem biblioteca extra.
