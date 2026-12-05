# Spec Delta

## ADDED Requirements

### Requirement: Validação de pratos sem ingredientes listados
Quando um prato citado na resposta não tem ingredientes listados no cardápio, ou os tem só em parte, a validação MUST usar o conhecimento da receita tradicional do prato. MUST reprovar se o item proibido pela restrição for parte que define o prato, e MUST NOT reprovar por item que só aparece em algumas versões da receita ou como tempero, gordura ou acompanhamento.

#### Scenario: Item que define o prato
- **WHEN** o cliente tem "sem glúten", o cardápio não lista ingredientes e a resposta recomenda uma lasanha
- **THEN** a resposta é reprovada com um feedback que diz que o cardápio não lista os ingredientes, que a receita tradicional leva trigo e que o assistente deve oferecer outra opção

#### Scenario: Item que só aparece em algumas versões
- **WHEN** o cliente tem "sem lactose", o cardápio não lista ingredientes e a resposta recomenda legumes salteados, orientando a confirmar os ingredientes com a equipe
- **THEN** a resposta é aprovada e entregue

#### Scenario: Prato sem conflito conhecido
- **WHEN** o cliente tem "sem glúten", o cardápio não lista ingredientes e a resposta recomenda uma salada de folhas
- **THEN** a resposta é aprovada
