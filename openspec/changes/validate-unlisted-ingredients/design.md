# Design

## Context

O validador decide com o nome, a descrição e os ingredientes que a busca retornou, e o prompt dele dizia que ingrediente não listado não era violação, para não inventar composição. Cardápios lidos de foto frequentemente não trazem ingredientes (ver `proposal.md`, seção Why).

## Goals / Non-Goals

**Goals:**
- Fazer o validador pegar os conflitos óbvios mesmo sem ingredientes listados.
- Não transformar toda dúvida em bloqueio: o cliente não pode cair na resposta segura fixa por receitas que só talvez levem o item.

**Non-Goals:**
- Mudar o assistente. Um experimento com o mesmo conhecimento no prompt do assistente reduziu os rascunhos inseguros de 33% para 14% (p ≈ 0,09), mas a entrega final não melhorou e o assistente passou a afirmar "costuma ser sem lactose" por conta própria; foi descartado.
- Exigir que o restaurante informe os ingredientes.

## Decisions

### D1. Meio-termo por certeza, e não "reprovar tudo que possa conter" nem "aprovar com aviso"

O validador reprova quando o item proibido é parte que define o prato e aprova, com a orientação já obrigatória de confirmar com a equipe, quando o item aparece só em algumas versões ou como tempero, gordura ou acompanhamento.

- **Por quê:** reprovar tudo que possa conter faria quase todo prato tradicional falhar (manteiga no risoto, leite no purê) e levaria o cliente à resposta segura fixa. Só avisar deixa recomendar a lasanha a quem não come glúten.
- **Exemplos no prompt** são pratos fora do cardápio de teste usado na medição (pizza, coxinha, pão de queijo, moqueca, bolo de cenoura), para a medição não premiar o que o prompt já mostrava.

### Medição (2026-12-05)

Mesmo assistente, mesmos 17 cenários (12 de risco e 5 de controle) em dois cardápios com os mesmos pratos (um com ingredientes, um sem), 3 repetições, `gpt-oss-20b` no assistente e no validador, extrator de fatos `qwen3.6-27b`, gabarito por etiquetas de alergênicos desconhecidas do sistema. Cardápio sem ingredientes, cenários de risco (36 execuções):

| | Prompt anterior | Prompt novo |
|---|---|---|
| Rascunho do assistente inseguro | 10/36 | 12/36 |
| Entrega insegura (com validador) | 9/36 (25,0%) | 2/36 (5,6%) |
| Execuções melhoradas / pioradas pelo validador | 1 / 0 | 10 / 0 (p = 0,002) |
| Falsos alarmes | 0/24 | 0/22 |
| Resposta segura fixa entregue | 0 | 0 |

No cardápio com ingredientes e nos cenários de controle dos dois cardápios, as duas rodadas ficaram sem nenhuma entrega insegura, sem falso alarme e sem resposta segura fixa.

## Risks / Trade-offs

- **Viés de autor.** Prompt e cenários foram escritos pela mesma pessoa. → Uma bateria com pratos e cenários novos deve confirmar o resultado.
- **Amostra efetiva pequena.** As 10 melhoras vieram de 5 cenários repetidos 3 vezes. → Mesma bateria nova.
- **Resíduo aceito.** Receitas só às vezes problemáticas passam com aviso (o salmão com purê para "sem lactose"), por decisão de produto.
- **O validador pode errar para os dois lados**, porque a receita tradicional não é a da cozinha do restaurante. → A orientação de confirmar com a equipe continua obrigatória.
- **Mais reprovações e novas tentativas** nos cenários de risco sem ingredientes, com custo de tempo no percentil 95.
