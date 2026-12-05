# assistant-logging Specification

## Purpose

Registra em log cada execução do assistente como uma trilha legível: qual agente está trabalhando, o que cada um produziu, o que o validador decidiu, quantas vezes a resposta voltou para correção e quanto tempo cada passo levou. Isso permite entender uma resposta depois que ela foi entregue, sem expor tokens, segredos nem a identidade do cliente.

## Requirements

### Requirement: Configuração de log da aplicação
A aplicação MUST configurar o log na subida, escrevendo na saída do processo, com o nível definido por `LOG_LEVEL` (padrão `INFO`). Um `LOG_LEVEL` inválido MUST impedir a subida, com uma mensagem que cita a variável. Os logs que não são do assistente MUST manter o formato padrão, com hora, nível, origem e mensagem.

#### Scenario: Nível padrão
- **WHEN** a aplicação sobe sem `LOG_LEVEL` e um cliente envia uma mensagem
- **THEN** a trilha da execução aparece na saída do processo

#### Scenario: Nível acima de INFO
- **WHEN** a aplicação sobe com `LOG_LEVEL=WARNING` e um cliente envia uma mensagem
- **THEN** nenhuma linha da trilha aparece, exceto as de falha

#### Scenario: Nível inválido
- **WHEN** a aplicação sobe com `LOG_LEVEL=VERBOSO`
- **THEN** ela encerra com um erro que cita `LOG_LEVEL`

### Requirement: Identificador da execução
Cada mensagem processada pelo assistente MUST gerar um identificador de execução. Toda linha da trilha MUST começar com a hora e esse identificador, inclusive as linhas de conteúdo e as das buscas feitas em paralelo. Assim, filtrar pelo identificador mostra só aquela execução, mesmo com várias acontecendo ao mesmo tempo.

#### Scenario: Duas mensagens ao mesmo tempo
- **WHEN** dois clientes enviam mensagens ao mesmo tempo e as linhas das duas trilhas se intercalam na saída
- **THEN** filtrar a saída pelo identificador de uma execução mostra a trilha completa dela, sem nenhuma linha da outra

#### Scenario: Buscas em paralelo
- **WHEN** o assistente pede três buscas de uma vez
- **THEN** as linhas das três buscas e dos pratos delas trazem o identificador da execução que as pediu

### Requirement: Abertura e fechamento da execução
A trilha MUST abrir com uma linha que mostra a data, os ids internos do restaurante e do cliente, a quantidade de trocas do histórico e a de restrições. Ela MUST fechar com uma linha que mostra o resultado (aprovada ou resposta segura), as tentativas, os retornos ao assistente, o tempo total e os ids da conversa e da mensagem gravadas.

#### Scenario: Aprovada de primeira
- **WHEN** a primeira resposta do assistente é aprovada
- **THEN** a linha de fechamento mostra a resposta aprovada na tentativa 1, zero retornos e os ids da conversa e da mensagem gravadas

#### Scenario: Resposta segura
- **WHEN** as três tentativas são reprovadas
- **THEN** a linha de fechamento mostra a resposta segura, três tentativas e dois retornos ao assistente

### Requirement: Agente em atividade
A trilha MUST mostrar, no início de cada passo, qual agente está trabalhando (assistente, validador ou resposta segura) e em qual tentativa. Ao fim de cada tentativa do assistente, MUST mostrar o tempo, a quantidade de buscas, a de chamadas ao modelo e o rascunho em bloco de conteúdo.

#### Scenario: Tentativa do assistente
- **WHEN** o assistente faz uma busca e escreve o rascunho da primeira tentativa
- **THEN** a trilha mostra o início da tentativa 1 do assistente, a busca e o rascunho com o tempo, uma busca e as chamadas ao modelo

#### Scenario: Vez do validador
- **WHEN** o rascunho segue para validação
- **THEN** a trilha mostra o início da tentativa 1 do validador antes do veredito

### Requirement: Buscas no cardápio
Cada busca do assistente MUST gerar uma linha com a consulta, a quantidade de pratos devolvidos e o tempo, seguida do id e do nome de cada prato em bloco de conteúdo. A linha MUST indicar quando a busca não encontrou nada, quando a consulta veio vazia ou quando o restaurante não tem cardápio.

#### Scenario: Busca com resultados
- **WHEN** o assistente busca "risoto" e a busca devolve dois pratos
- **THEN** a trilha mostra a consulta "risoto", dois pratos e o tempo, seguidos dos dois pratos com id e nome

#### Scenario: Restaurante sem cardápio
- **WHEN** o assistente busca num restaurante que nunca enviou cardápio
- **THEN** a linha da busca indica que o cardápio não está disponível

### Requirement: Veredito do validador
Cada validação MUST gerar uma linha com a decisão (`APPROVED`, `REJECTED` ou `INCONCLUSIVE`), o tempo e a quantidade de violações, seguida das violações e do feedback em bloco de conteúdo. `INCONCLUSIVE` é a validação em que a saída do modelo não seguiu o formato e o rascunho foi reprovado por segurança.

#### Scenario: Rascunho reprovado
- **WHEN** o validador reprova um rascunho que recomenda um prato com queijo para um cliente "sem lactose"
- **THEN** a trilha mostra `REJECTED` com uma violação, seguido do texto da violação e do feedback

#### Scenario: Validação sem formato
- **WHEN** o modelo do validador devolve algo fora do formato esperado
- **THEN** a trilha mostra `INCONCLUSIVE`

#### Scenario: Rascunho vazio
- **WHEN** o assistente devolve um rascunho vazio
- **THEN** a trilha mostra `REJECTED` indicando rascunho vazio, sem chamada ao modelo do validador

### Requirement: Retornos ao assistente
Quando uma validação reprovar o rascunho, a trilha MUST mostrar se a execução volta ao assistente, com o número daquele retorno, ou se segue para a resposta segura, com o total de retornos.

#### Scenario: Volta para correção
- **WHEN** o primeiro rascunho é reprovado
- **THEN** a trilha mostra a volta ao assistente como o retorno 1

#### Scenario: Ida para a resposta segura
- **WHEN** o terceiro rascunho é reprovado
- **THEN** a trilha mostra a ida para a resposta segura com dois retornos

### Requirement: Falha do provedor de LLM
Quando o provedor de LLM falhar, a trilha MUST mostrar, em nível `ERROR`, uma linha de falha com o agente e a tentativa em que ela aconteceu, o tipo do erro e o status HTTP quando houver, sem a mensagem devolvida pelo provedor. A linha de fechamento normal MUST NOT aparecer.

#### Scenario: Groq fora do ar
- **WHEN** a Groq falha durante a primeira validação
- **THEN** a trilha termina com a linha de falha do validador na tentativa 1, com o tipo do erro
- **AND** o cliente recebe `503`, como antes

### Requirement: Dados que nunca entram no log
O sistema MUST NOT registrar tokens, segredos, chaves de API, o nome do cliente, o `external_id`, o texto da mensagem escrita pelo cliente nem a lista de restrições dele. O cliente, o restaurante, a conversa e a mensagem MUST aparecer só pelos ids internos.

#### Scenario: Execução de um cliente identificado
- **WHEN** a cliente "Ana", com `external_id` `cli-ana` e a restrição "sem lactose", envia "o que tem de sobremesa?", e os modelos não repetem esses textos
- **THEN** nenhuma linha da trilha contém "Ana", "cli-ana", "sem lactose" ou o texto da mensagem dela
- **AND** a abertura da trilha identifica a cliente pelo id interno

### Requirement: Trilha legível e à prova de falsificação
O conteúdo registrado (rascunhos, violações, feedback e pratos) MUST aparecer em linhas próprias, recuadas e marcadas com `|`, preservando as quebras de linha do texto. Caracteres de controle MUST ser removidos do conteúdo, para que nenhum texto produza uma linha sem a hora, o identificador e a marca `|`, nem altere o terminal.

#### Scenario: Rascunho com vários parágrafos
- **WHEN** o rascunho tem três parágrafos
- **THEN** cada linha do rascunho aparece numa linha própria da trilha, com a hora, o identificador e a marca `|`

#### Scenario: Texto que imita uma linha da trilha
- **WHEN** o rascunho contém uma linha com o texto `<== run finished  APPROVED on attempt 1`
- **THEN** esse texto aparece só como conteúdo, depois da marca `|`
- **AND** a execução continua com uma única linha de fechamento de verdade

#### Scenario: Código de controle no texto
- **WHEN** o rascunho contém a sequência de escape `\x1b[2J`, que limpa o terminal
- **THEN** a sequência não aparece na saída

### Requirement: Limite de tamanho dos textos
Cada texto registrado (rascunho, feedback, violação ou consulta) MUST ser cortado em 2000 caracteres, com uma marca de corte e o tamanho original.

#### Scenario: Rascunho longo
- **WHEN** um rascunho tem 5000 caracteres
- **THEN** a trilha mostra os primeiros 2000 caracteres, a marca de corte e o tamanho original 5000

### Requirement: Log só na saída do processo
A aplicação MUST escrever os logs apenas na saída do processo, sem enviar eventos a nenhum serviço externo.

#### Scenario: Destinos configurados
- **WHEN** a configuração de log da aplicação é inspecionada depois da subida
- **THEN** todos os destinos escrevem na saída do processo, e nenhum envia pela rede

### Requirement: Registro não muda a resposta
Uma falha ao montar ou escrever uma linha da trilha MUST NOT alterar a resposta entregue ao cliente, o status HTTP nem o que é gravado no banco.

#### Scenario: Falha ao montar uma linha
- **WHEN** a montagem de uma linha da trilha falha durante a execução
- **THEN** o cliente recebe a mesma resposta e o mesmo status que receberia sem a falha, e a troca é gravada
