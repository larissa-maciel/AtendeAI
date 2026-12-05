# Tasks

Antes de criar arquivos em qualquer pasta, listar o que já existe nela e usar a estrutura que o usuário criou (D9 do design é indicativo).

## 1. Branch

- [x] 1.1 Criar a branch `feat/graph-logging` a partir da `main` atualizada, levando só os arquivos desta change. Verificar com `git status`: só `openspec/changes/add-graph-logging/` aparece como novo.

## 2. Configuração de log

- [x] 2.1 Adicionar `log_level` em `core/settings.py` (níveis padrão do `logging`, sem diferenciar maiúsculas, padrão `INFO`) e `LOG_LEVEL` no `.env.example`. Verificar em `tests/core/`: o padrão é `INFO`, `warning` é aceito, e `VERBOSO` gera erro que cita `LOG_LEVEL`.
- [x] 2.2 Criar `core/logging.py` com `configure_logging(level)`:
  - no logger raiz, um `StreamHandler` em `sys.stdout` com o formato padrão;
  - `disable_existing_loggers=False`.
  O handler próprio do logger `atendeai.graph` fica no módulo da trilha (3.2) e é ligado também no `index.py`, para o `core/` não depender de `services/`. Chamar a função no topo de `index.py`. Verificar com testes:
  - o handler do logger raiz é um `StreamHandler` na saída padrão;
  - com `WARNING`, um `INFO` de `atendeai.graph` não é emitido;
  - um log de outro módulo sai no formato padrão.
  Verificar também, subindo a API local, que `Database tables created or verified.` passa a aparecer.

## 3. Contexto da execução e trilha

- [x] 3.1 Criar `services/graph/utils/run_log.py` com:
  - a `ContextVar` da execução (identificador de 8 caracteres hexadecimais, restaurante e cliente);
  - o gerenciador de contexto que a abre e restaura;
  - `log_event(event, fields, blocks)`, que lê o identificador do contexto (fora de uma execução, `-`), emite o registro com os dados estruturados e nunca levanta exceção. Assim, qualquer handler recebe o identificador sem precisar de um filtro.
  Verificar com testes:
  - dentro do contexto, os registros trazem o identificador; ao sair, volta a `-`;
  - dois contextos aninhados ou em threads diferentes não se misturam;
  - `log_event` com um valor problemático não levanta exceção.
- [x] 3.2 Criar `services/graph/utils/run_trail.py` com o `Formatter` da trilha:
  - o prefixo `HH:MM:SS <identificador>` em toda linha;
  - o modelo de linha de cada evento, com os marcadores `==>`, `<==`, `---`, `<-`, `->` e `!!!` e o recuo de 4 espaços;
  - os blocos de conteúdo com recuo de 6 espaços e `| `;
  - a quebra em `\r\n`, `\r`, `\n`, `\u0085`, `\u2028` e `\u2029`, a remoção dos caracteres de controle e o `\t` virando espaço;
  - o corte em 2000 caracteres com `...[truncated from N chars]`;
  - a linha mínima `!!! log line dropped (event <nome>)` quando a montagem falha.
  Ligá-lo ao handler de `atendeai.graph`. Verificar com testes do `Formatter`:
  - a trilha de exemplo do design D3 sai igual a partir dos registros correspondentes;
  - um rascunho de três parágrafos sai em linhas com prefixo e `| `;
  - um texto que imita `<== run finished` aparece só depois de `| `;
  - `\x1b[2J` não aparece na saída, e `\u2028` não cria linha sem a marca;
  - um texto de 5000 caracteres é cortado com a marca e o tamanho original;
  - um registro malformado gera a linha mínima sem levantar exceção;
  - com duas execuções intercaladas, filtrar pelo identificador devolve só as linhas de uma.

## 4. Eventos do grafo

Os testes deste grupo conferem os dados estruturados dos registros (`event`, campos e blocos). A trilha montada é testada no grupo 3.

- [x] 4.1 No caso de uso, abrir o contexto em `MessageController.send` e emitir `run_started` (trocas do histórico e quantidade de restrições). Depois da gravação, emitir `run_finished` (`outcome`, `attempts`, `returns`, segundos, ids da conversa e da mensagem). Verificar com testes de API usando grafo falso: os dois eventos saem com o mesmo `run`; o `run_finished` traz os ids gravados; uma mensagem com falha da Groq não gera `run_finished`.
- [x] 4.2 Incluir `searches` e `model_calls` em `AssistantTurn`, e emitir `node_started` e `node_finished` no nó do assistente, com a tentativa, o rascunho, as contagens e o tempo. Verificar com o grafo real e `ScriptedChatModel`: uma busca seguida de resposta gera os dois eventos com `attempt=1`, `searches=1` e o rascunho; os testes atuais do assistente continuam passando.
- [x] 4.3 Fazer `ValidatorAgent.validate` devolver também se a validação foi conclusiva. Emitir no nó do validador `node_started` e `verdict` (`approved`, `rejected` ou `inconclusive`, violações, feedback, tempo), com `empty_draft=true` no rascunho vazio. O validador não tem `node_finished`: o `verdict` já traz o tempo e é a linha de fim dele na trilha. Verificar com testes: reprovação com uma violação; aprovação; saída fora do formato gera `inconclusive`; rascunho vazio gera `rejected` com `empty_draft=true`; os testes atuais do validador continuam passando.
- [x] 4.4 Emitir `route` em `route_after_validator`, só quando o rascunho foi reprovado, e `node_started` no nó da resposta segura. Verificar com o grafo real:
  - aprovação de primeira não gera `route`;
  - reprovação seguida de aprovação gera um `route` com `to=assistant` e retorno 1;
  - três reprovações geram `route` com `to=assistant` (retornos 1 e 2), depois `to=fallback` com 2 retornos, o início do `fallback` e `run_finished` com `outcome=fallback`, 3 tentativas e 2 retornos.
- [x] 4.5 Emitir `search` em `search_menu` com `status` (`ok`, `no_results`, `menu_unavailable`, `empty_query`), consulta, quantidade, ids e nomes dos pratos e tempo. Verificar com testes da tool para os quatro status. Verificar também com o grafo real, com três buscas pedidas de uma vez: os três eventos trazem o `run` da execução.
- [x] 4.6 Capturar `LLMUnavailableError` nos nós do assistente e do validador, emitindo `run_failed` em nível `ERROR` com o nó, a tentativa, o tipo de `error.__cause__` e o `status_code` quando houver, e relançar. Verificar com testes: falha no validador gera `run_failed` do validador sem o texto do erro original; a API continua respondendo `503` sem gravar.

## 5. Proteções

- [x] 5.1 Teste de dados proibidos com uma execução de ponta a ponta pela API: cliente com nome "Ana", `external_id` `cli-ana`, restrição "sem lactose" e a mensagem "o que tem de sobremesa?", com o grafo real e modelos falsos que não repetem esses textos. Verificar que nenhuma linha da trilha montada contém "Ana", "cli-ana", "sem lactose" ou o texto da mensagem, e que a abertura traz o id interno da cliente.
- [x] 5.2 Teste de robustez: com o `Formatter` da trilha forçado a falhar, uma mensagem pela API recebe o mesmo status e a mesma resposta, e a troca é gravada. Verificar com o teste.
- [x] 5.3 Adicionar ao serviço `backend` do `docker-compose.yml` o `logging` com `json-file`, `max-size: 10m` e `max-file: "3"`, sem comentários. Verificar com `docker compose config`, que mostra a configuração, e com `docker inspect` no container recriado, que mostra o `LogConfig`.

## 6. Documentação e verificação

- [x] 6.1 Documentar no `README.md`:
  - como ler a trilha (marcadores, recuo e blocos de conteúdo), com um exemplo;
  - como seguir uma resposta pelo identificador da execução;
  - o que entra e o que nunca entra nos logs;
  - o `LOG_LEVEL` e a rotação no compose.
  Verificar seguindo o roteiro documentado com uma mensagem real: com `docker compose logs backend | grep <identificador>`, a trilha inteira aparece em ordem.
- [x] 6.2 Propor ao usuário a mudança do `CLAUDE.md`: na seção de segurança, a exceção para os logs do grafo (rascunhos, saída do validador e consultas) e as proteções de D5 e D7. Aplicar só depois da aprovação explícita e verificar que o texto aprovado é o que foi gravado.
- [x] 6.3 Rodar a suíte completa (`cd backend && uv run pytest`) e `npx --offline @fission-ai/openspec validate add-graph-logging --strict`. Verificar que os dois passam.

## Workflow follow-up

- Atualizar a branch com a `main` e criar o commit `chore: bump version to X.Y.Z` com a próxima versão MINOR no `pyproject.toml` e no `uv.lock` (`uv lock`), conferindo que `uv lock --check` passa e que é o último commit da branch. Fica aqui, e não entre as tarefas, porque é um passo do fluxo de release: o `tasks.md` já entra pronto no commit da change, antes do aumento de versão.
- Abrir o PR "feat: add structured logs for assistant graph runs". Push, PR, merge, tag e release só com a confirmação do usuário em cada passo.
- Notas da release em `## Adicionado`: os logs do grafo e o `LOG_LEVEL`.
- Arquivar a change depois do merge, sincronizando `assistant-logging` com as specs principais.
