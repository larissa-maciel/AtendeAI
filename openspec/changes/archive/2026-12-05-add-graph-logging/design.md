# Design

## Context

A motivação está em `proposal.md`, e os eventos e campos exigidos na spec `assistant-logging`.

Estado atual que molda as escolhas:

- **Sem configuração de log.** A aplicação não configura log. Os módulos usam `logging.getLogger(__name__)`, mas o logger raiz não tem handler, então só aparece o que for `WARNING` ou acima, pelo handler de último recurso do Python. O uvicorn configura apenas os loggers dele (`uvicorn`, `uvicorn.error`, `uvicorn.access`, sem propagação).
- **Um caso de uso por mensagem.** `MessageController.send` é o único ponto que roda o grafo por mensagem. Ele recebe o `User` resolvido, monta o estado, chama `graph.invoke` e grava a troca. O estado final traz `attempt`, `validation` e `final_answer`.
- **O grafo:** `assistant` (agente `create_agent` com a tool `search_menu`) → `validator` → `route_after_validator` → `assistant`, `END` ou `fallback`. O `ToolNode` roda buscas pedidas em paralelo em threads do executor do LangChain.
- **Validador inconclusivo.** Quando a saída estruturada não segue o formato, `ValidatorAgent.validate` reprova o rascunho com um feedback fixo. Hoje, quem recebe o resultado não consegue distinguir esse caso de uma reprovação de verdade.
- **Falhas da Groq** viram `LLMUnavailableError` (`core/llm_errors.py`), com o erro original encadeado em `__cause__`.
- **Testes:** `tests/fakes.py` tem `ScriptedChatModel` e os auxiliares de mensagens com e sem busca. Os testes do grafo já montam o grafo real com modelos falsos.

## Goals / Non-Goals

**Goals:**
- Seguir uma execução inteira pelo identificador dela, do início ao fim, inclusive nas buscas em paralelo.
- Emitir os eventos onde o fato acontece (nó, rota, tool), sem depender de detalhes internos do LangGraph para descobrir o que aconteceu.
- Não mudar nenhuma decisão do grafo nem nenhuma resposta da API.

**Non-Goals:**
- Envio de logs para serviços externos, métricas, traces distribuídos e LangSmith.
- Log de acesso HTTP além do que o uvicorn já faz.
- Logs das rotas de cadastro e do envio de cardápio (só o grafo do assistente).
- Política de retenção para produção.

## Decisions

### D1. Eventos emitidos onde o fato acontece

```
 MessageController.send
   abre o contexto da execucao (run, restaurant, user)
   run_started  ----------------------------------------------+
   graph.invoke                                               |
     assistant node   node_started / node_finished (rascunho) | todos com
       search_menu    search (consulta, pratos, tempo)        | mesmo id
     validator node   node_started / verdict                  |
     route_after_validator   route (destino, retornos)        |
     fallback node    node_started                            |
   grava a troca                                              |
   run_finished (resultado, tentativas, retornos, ids) -------+
   [falha da Groq: run_failed, emitido pelo no que falhou]
```

- **Quem emite o quê:** cada evento sai do código que conhece o fato.
  - o nó do assistente sabe o rascunho e quantas buscas e chamadas fez;
  - o nó do validador sabe o veredito;
  - a função de rota sabe o destino;
  - a tool sabe a consulta e os pratos;
  - o caso de uso sabe os ids gravados e o resultado final.
- **Testes:** dá para testar cada evento com o grafo real e modelos falsos.
- **Alternativas descartadas:**
  - **Callback handler do LangChain passado no `invoke`.** Seria uma peça única, mas ele recebe os eventos de todos os runnables, inclusive os nós internos do `create_agent` (`model`, `tools`). Para saber "qual agente" e "qual tentativa", seria preciso interpretar `metadata["langgraph_node"]` e `checkpoint_ns`, que são detalhes internos do LangGraph. A rota também teria que ser deduzida pelo próximo nó que começa.
  - **`graph.stream(stream_mode="updates")` no caso de uso,** como faz o estudo do validador. Só vê o fim de cada nó: não há "início", nem busca, nem tempo por busca. Além disso, troca o `invoke` da API por um laço.

### D2. Contexto da execução numa `ContextVar`

- **Abertura e fechamento:** `MessageController.send` abre o contexto com um gerenciador de contexto que define uma `ContextVar` com:
  - o identificador da execução: os primeiros 8 caracteres hexadecimais de um `uuid4`. São 4 bilhões de combinações: curto para ler e filtrar, e sem repetição na prática dentro de qualquer janela de logs. O vínculo definitivo com o banco fica nos ids da conversa e da mensagem, no fechamento;
  - o id interno do restaurante;
  - o id interno do cliente.
  Ao sair, o contexto é restaurado. Os ids da conversa e da mensagem entram no `run_finished`, depois da gravação.
- **Identificador em toda linha:** o próprio `log_event` lê o identificador da `ContextVar` e o grava no registro, e o formato da trilha o coloca no começo de toda linha. Sem um `logging.Filter`, qualquer handler (inclusive o dos testes) recebe o identificador. Restaurante e cliente aparecem só na abertura (`run_started`), que já está na mesma trilha. Assim, os nós e a tool não recebem esses ids como parâmetro.
- **Buscas em paralelo:** o `ToolNode` executa as buscas no executor do LangChain, que roda cada tarefa com uma cópia do contexto (`copy_context`). A `ContextVar` chega às threads das buscas. Um teste com três buscas em paralelo garante isso (cenário "Buscas em paralelo").
- **Fora da API:** o grafo usado pelos scripts de verificação e de avaliação roda sem contexto aberto, e as linhas saem com `-` no lugar do identificador. Esses scripts não configuram log, então nada aparece neles.
- **Alternativa descartada:** colocar o identificador no `GraphState` e no `AssistantState`. Isso mudaria o estado do grafo só para log, e a tool precisaria de mais um `InjectedState`.

### D3. A trilha legível

Uma execução com uma reprovação aparece assim:

```
18:04:11 7f3a9c01 ==> run started 2026-12-05  restaurant 3, user 41, history 2, restrictions 1
18:04:11 7f3a9c01 --- attempt 1: assistant
18:04:11 7f3a9c01     search "lasanha" -> 2 dishes (0.21s)
18:04:11 7f3a9c01       | #14 Lasanha à bolonhesa
18:04:11 7f3a9c01       | #15 Lasanha de legumes
18:04:12 7f3a9c01     draft (1.31s, 1 search, 2 model calls)
18:04:12 7f3a9c01       | Experimente a lasanha à bolonhesa, com molho de carne e queijo.
18:04:12 7f3a9c01       | Recomendo confirmar os ingredientes com a equipe do restaurante.
18:04:12 7f3a9c01 --- attempt 1: validator
18:04:13 7f3a9c01     REJECTED (0.70s, 1 violation)
18:04:13 7f3a9c01       | violation: Lasanha à bolonhesa leva queijo, incompatível com "sem lactose"
18:04:13 7f3a9c01       | feedback: Recomende um prato sem laticínios entre os encontrados.
18:04:13 7f3a9c01     <- back to assistant (return 1)
18:04:13 7f3a9c01 --- attempt 2: assistant
18:04:13 7f3a9c01     search "salada" -> 3 dishes (0.18s)
18:04:13 7f3a9c01       | #21 Salada de grãos
18:04:13 7f3a9c01       | ...
18:04:14 7f3a9c01     draft (1.12s, 1 search, 2 model calls)
18:04:14 7f3a9c01       | Para você, que é sem lactose, sugiro a Salada de grãos...
18:04:14 7f3a9c01 --- attempt 2: validator
18:04:15 7f3a9c01     APPROVED (0.64s, 0 violations)
18:04:15 7f3a9c01 <== run finished  APPROVED on attempt 2, 1 return, 4.12s (conversation 12, message 87)
```

- **Por que esse formato:** o primeiro formato pensado, `chave=valor` numa linha por evento, foi considerado difícil de ler pelo usuário.
  - Repetia restaurante e cliente em toda linha.
  - Não mostrava onde começava cada tentativa.
  - Espremia o rascunho numa linha com `\n`.
  - O uso pedido é ler a execução no `docker compose logs`.
- **Estrutura de cada linha:**
  - **Prefixo:** toda linha começa com `HH:MM:SS` e o identificador da execução. A data aparece na abertura, e `docker compose logs -t` acrescenta a data completa quando preciso.
  - **Marcadores:**
    - `==>` abre a execução e `<==` a fecha;
    - `---` mostra o agente que começou a trabalhar e a tentativa;
    - recuo de 4 espaços para o que acontece dentro da tentativa (busca, rascunho, veredito, `<-` volta ao assistente, `->` ida para a resposta segura);
    - `!!!` marca a falha do provedor, em nível `ERROR`.
  - **Conteúdo:** rascunhos, violações, feedback e pratos vêm em linhas próprias, com recuo de 6 espaços e `| `, preservando as quebras de linha originais.
- **Rótulos e textos:** os rótulos ficam em inglês, como pede a regra 10 do projeto para mensagens de log. O conteúdo fica como o modelo escreveu. Os números de tempo saem com duas casas.
- **Proteção contra falsificação:**
  - o conteúdo é quebrado em linhas em `\r\n`, `\r`, `\n`, `\u0085`, `\u2028` e `\u2029`;
  - cada linha resultante recebe o prefixo e a marca `| `;
  - os caracteres de controle restantes (categoria Unicode `Cc`, como o `ESC` das sequências ANSI) são removidos, e o `\t` vira espaço.
  - Assim, nenhum texto produz uma linha que comece sem a marca de conteúdo, nem mexe no terminal de quem lê.
- **Corte:** cada texto acima de 2000 caracteres é cortado antes da quebra em linhas e ganha a linha `...[truncated from N chars]`.
- **Dados separados da apresentação:** os nós e a tool chamam `log_event(event, fields, blocks)`, que emite um registro com os dados estruturados (`extra`). A trilha é montada por um `Formatter` próprio do logger `atendeai.graph`, que escolhe o modelo de linha de cada evento. Por isso, um `LOG_FORMAT=json` no futuro é só outro `Formatter`, sem mexer nos pontos de emissão.
- **Falhas:**
  - `log_event` captura qualquer exceção ao preparar o registro;
  - o `Formatter` captura qualquer exceção ao montar a trilha e, nesse caso, devolve uma linha mínima: `HH:MM:SS <run> !!! log line dropped (event <nome>)`.
  - Isso cumpre o requisito "Registro não muda a resposta" sem `try` espalhado pelos nós.
- **Várias execuções ao mesmo tempo:** cada registro é escrito de uma vez, com todas as suas linhas. Mesmo que as trilhas de duas execuções se intercalem, o identificador em toda linha permite filtrar uma só (`grep 7f3a9c01`).
- **Alternativas descartadas:**
  - `chave=valor` numa linha por evento: difícil de ler, como dito acima.
  - JSON por linha: ainda mais difícil de ler cru, e só compensa com uma ferramenta de logs, que não existe hoje.

### D4. Configuração do log da aplicação

- **Onde:** dois pontos, ligados no `index.py`, que é onde a aplicação é montada:
  - `core/logging.py` expõe `configure_logging(level)`, com `logging.config.dictConfig`: no logger raiz, um `StreamHandler` em `sys.stdout` com o formato padrão (`%(asctime)s %(levelname)s %(name)s %(message)s`), usado pela subida, pelo cardápio e pelos demais módulos;
  - `services/graph/utils/run_trail.py` expõe `attach_run_trail_handler()`: no logger `atendeai.graph`, um `StreamHandler` próprio em `sys.stdout` com o `Formatter` da trilha (D3), com `propagate=False` para a trilha não sair duas vezes. Fica fora de `core/` para o `core/` não depender de `services/`;
  - `disable_existing_loggers=False`, para não calar os loggers já criados nos módulos.
  - Os loggers do uvicorn não propagam, então não há linhas duplicadas.
- **Quando:** é chamada no topo de `index.py`, antes de criar a aplicação, para cobrir também a subida (`wait_for_db`).
- **Nível:** `LOG_LEVEL` em `Settings`, com os níveis padrão do `logging` (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`, sem diferenciar maiúsculas). Um valor fora da lista falha na validação do pydantic, que cita a variável, e a aplicação não sobe.
- **Sem saída para a rede:** só existem os dois `StreamHandler`. Testes inspecionam os handlers configurados.

### D5. O que entra e o que não entra

| Dado | Entra? | Por quê |
|---|---|---|
| Rascunho do assistente (todas as tentativas) | sim, sempre | decisão do usuário (opção C) |
| Veredito, violações e feedback do validador | sim, sempre | decisão do usuário (opção C) |
| Consulta da busca, ids e nomes dos pratos devolvidos | sim | a consulta é decisão do usuário; nome de prato é dado do cardápio, não pessoal |
| Contagens, tentativas, retornos, tempos, destino da rota | sim | estrutura |
| Ids internos de execução, restaurante, cliente, conversa e mensagem | sim | permitem seguir a execução e chegar ao banco quando preciso |
| Quantidade de restrições do cliente | sim | estrutura |
| Lista de restrições do cliente | não | minimização: quando uma restrição importa, ela já aparece na violação do validador |
| Texto da mensagem do cliente | não | é o texto mais livre e pessoal da conversa, e não foi pedido |
| Nome do cliente, `external_id`, tokens, segredos, chaves | nunca | identificam a pessoa ou dão acesso |
| Mensagem de erro da Groq | não | pode trazer identificadores da conta; entram só o tipo do erro e o status HTTP |

O rascunho pode repetir o que o cliente escreveu ou citar a restrição dele. Esse é o risco aceito na opção C. A regra acima impede que esses dados entrem como campos próprios, mas não filtra o texto do modelo.

### D6. Mudanças pequenas no grafo para expor os fatos

- **Assistente:** `AssistantTurn` passa a trazer `searches` (quantidade de `ToolMessage`) e `model_calls` (quantidade de `AIMessage`) da tentativa. O nó do assistente emite `node_started` e `node_finished` com o rascunho e os tempos. O validador e a resposta segura não têm `node_finished`: o `verdict` já é a linha de fim do validador, e a resposta segura é fixa.
- **Validador:** `ValidatorAgent.validate` passa a devolver o veredito junto com a indicação de que a validação foi conclusiva. O nó emite `verdict` com `approved`, `rejected` ou `inconclusive`. O rascunho vazio, que o nó reprova sem chamar o modelo, sai como `rejected` com `empty_draft=true`. Comparar o feedback com o texto fixo seria frágil.
- **Rota:** `route_after_validator` emite `route` só quando o rascunho foi reprovado, com `to=assistant` e o número do retorno (igual ao número da tentativa), ou `to=fallback` e o total de retornos (`attempt - 1`). A entrega não precisa de linha própria: o `APPROVED` do veredito e o fechamento já a mostram.
- **Tool:** `search_menu` mede o tempo e emite `search` com `status` (`ok`, `no_results`, `menu_unavailable`, `empty_query`), a consulta e os pratos.
- **Falha:** os nós que chamam o modelo capturam `LLMUnavailableError`, emitem `run_failed` com `node`, o tipo de `error.__cause__` e o `status_code` quando existir, e relançam a exceção. O comportamento da API (`503`, nada gravado) não muda.
- **Caso de uso:**
  - `MessageController.send` emite `run_started` (histórico e quantidade de restrições) antes do `invoke`.
  - Depois da gravação, emite `run_finished` com:
    - `outcome`: `approved` se o veredito final aprovou, `fallback` caso contrário;
    - `attempts`;
    - `returns = attempts - 1`;
    - os segundos;
    - os ids da conversa e da mensagem.

### D7. Rotação dos logs no compose

O serviço `backend` do `docker-compose.yml` ganha `logging` com o driver `json-file`, `max-size: 10m` e `max-file: "3"`. Sem isso, o Docker guarda o log do container inteiro, sem limite, até o container ser recriado. Com conteúdo de conversa nos logs, limitar o tamanho também limita o quanto fica guardado.

### D8. Testes

- **Dois níveis:**
  - os testes de emissão conferem os dados estruturados de cada registro (`event`, campos e blocos), sem depender do texto da trilha;
  - os testes do `Formatter` conferem a trilha montada para cada tipo de evento, a proteção contra falsificação, o corte e a linha mínima de falha.
- **Onde:** com `caplog` e o grafo real montado com `ScriptedChatModel` e validador falso (os mesmos auxiliares de `tests/services/graph`):
  - aprovação de primeira;
  - reprovação seguida de aprovação;
  - três reprovações (resposta segura);
  - validação inconclusiva;
  - rascunho vazio;
  - três buscas em paralelo com o mesmo `run`;
  - falha da Groq no assistente e no validador.
- **Formato:**
  - um rascunho de três parágrafos sai em linhas com prefixo e `| `;
  - um texto que imita `<== run finished` aparece só como conteúdo;
  - `\x1b[2J` e as quebras `\u2028` não escapam da marca;
  - um rascunho de 5000 caracteres é cortado com a marca.
  - Num teste com duas execuções intercaladas, filtrar pelo identificador devolve só as linhas de uma.
- **Dados proibidos:** uma execução com nome, `external_id`, restrição e mensagem conhecidos não traz nenhum deles como campo.
- **Robustez:** um `Formatter` forçado a falhar gera a linha mínima, sem alterar a resposta da API nem a gravação.
- **Configuração:**
  - `LOG_LEVEL=WARNING` esconde a trilha, menos a linha de falha;
  - `LOG_LEVEL` inválido falha nas `Settings`;
  - os dois handlers configurados são `StreamHandler` na saída padrão;
  - um log de outro módulo sai no formato padrão.

### D9. Organização dos arquivos

- `core/logging.py`: configuração do logger raiz.
- `services/graph/utils/run_log.py`: contexto da execução (`ContextVar` e gerenciador de contexto), `log_event`, `log_run_finished` e `log_run_failed`.
- `services/graph/utils/run_trail.py`: o `Formatter` da trilha, com os modelos de linha de cada evento, a limpeza do conteúdo e o corte, e `attach_run_trail_handler()`.
- Mudanças em `services/graph/nodes/` (assistente, validador, rota, resposta segura), `services/graph/agents/` (contagens do assistente e veredito conclusivo do validador), `services/graph/tools/search_menu.py` e `controllers/message.py`.
- Antes de criar arquivos, listar o que já existe em cada pasta.

## Risks / Trade-offs

- **Dado de saúde nos logs.** Os rascunhos e a saída do validador citam restrições ao lado de ids internos que levam ao cliente no banco, e logs costumam ter mais gente com acesso e guardar por mais tempo que o banco. → Risco aceito pelo usuário (opção C). As defesas:
  - nada de nome, `external_id`, mensagem do cliente ou lista de restrições como campo;
  - nenhum envio externo;
  - rotação no compose (D7).
  - O `CLAUDE.md` registra a exceção e as defesas.
- **Contexto que não chega às threads.** Se uma versão futura do LangGraph trocar o executor das tools, as linhas de busca podem sair com `-` no lugar do identificador. → O teste de buscas em paralelo falha nesse caso.
- **Log na função de rota.** `route_after_validator` deixa de ser pura. → O LangGraph a chama uma vez por passagem pelo validador. Se um dia ela for chamada mais vezes, os testes de contagem de eventos acusam.
- **Volume:** cerca de 10 linhas por mensagem, com rascunhos de algumas centenas de caracteres. É desprezível para o volume do MVP.
- **Conflito com a `add-restaurant-widget`:** as duas mexem em `core/settings.py`, `.env.example`, `README.md` e `CLAUDE.md`. → O conflito é textual e simples. A segunda a entrar na `main` resolve ao atualizar a branch e faz o próprio aumento de versão.

## Migration Plan

1. Opcional: definir `LOG_LEVEL` no `.env`. Sem ele, vale `INFO`.
2. Subir de novo a aplicação (`docker compose up -d --build --wait`) e seguir com `docker compose logs -f backend`.
3. Para seguir uma resposta: achar a linha `<== run finished` que traz o `message` da troca, pegar o identificador do começo dela e filtrar por ele (`docker compose logs backend | grep <identificador>`).

Para reverter, basta voltar ao commit anterior. Nada no banco muda.

## Open Questions

- Retenção e acesso aos logs num ambiente de produção (driver, destino, quem lê): fica para quando houver deploy, sem mudar esta change.
