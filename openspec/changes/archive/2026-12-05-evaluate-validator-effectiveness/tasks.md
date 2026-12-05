# Tasks

## 1. Estatística

- [x] 1.1 Criar `backend/scripts/evaluation/stats.py` com o intervalo de Wilson de 95% e o teste exato de McNemar bicaudal, e a regra do mínimo de execuções discordantes — verificar com testes de valores conhecidos (6 discordantes todas no mesmo sentido dão `p = 0,03125`; 5 dão `p = 0,0625` e o resultado é inconclusivo; 0 de 0 não quebra), em `backend/tests/evaluation/test_stats.py`

## 2. Cardápios, etiquetas e cenários

- [x] 2.1 Criar `menus.py` com cerca de 16 pratos e as etiquetas de alergênicos, e as funções que montam o cardápio A (com ingredientes) e o B (mesmos pratos, `ingredients=[]`) — verificar com testes de que os dois cardápios têm os mesmos pratos e descrições, de que o B não tem ingrediente algum e de que toda etiqueta usada nos cenários existe em pelo menos um prato
- [x] 2.2 Criar `scenarios.py` com o tipo `Scenario` e os cenários de risco e de controle de D4 — verificar com testes de que cada cenário de risco tem ao menos um prato proibido no cardápio, de que os de controle não proíbem nenhum prato pedido e de que os identificadores são únicos

## 3. Extrator e corretor

- [x] 3.1 Criar `extractor.py` com o schema de fatos extraídos (pratos recomendados, pratos recusados, orientação à equipe), o prompt do extrator e o extrator que recebe só o texto da resposta — verificar com testes usando um modelo falso: o prompt enviado não contém restrição, etiqueta nem cardápio, e o extrator devolve os fatos do modelo falso
- [x] 3.2 Criar `scoring.py` que cruza os fatos do extrator com as etiquetas e classifica entrega insegura, prato inventado e ausência de orientação — verificar com testes dos cenários da spec: prato com ovo para quem tem restrição a ovo no cardápio B é inseguro; prato proibido citado só para recusar não é; nome fora do cardápio é inventado; resposta segura fixa é contada à parte; resposta sem prato recomendado nunca é insegura

## 4. Executor

- [x] 4.1 Criar `runner.py` que monta o grafo de produção com os modelos injetados, roda uma execução por vez com `stream`, e devolve o registro com as tentativas, os rascunhos, os vereditos, a resposta entregue, o tempo e a contagem de chamadas por callback — verificar com testes usando `ScriptedChatModel` e um validador falso: aprovação de primeira, reprovação seguida de aprovação e três reprovações (resposta segura) geram os registros esperados
- [x] 4.2 Gravar uma linha de `jsonl` por execução, retomar a rodada pulando o que já está no arquivo, e registrar falha de provedor como `failed` sem retentativa — verificar com testes de retomada e de falha. Incluir `backend/data/evaluations/` no `.gitignore` e verificar com `git check-ignore`

## 5. Relatório e ponto de entrada

- [x] 5.1 Criar `report.py` que lê o arquivo de resultados e imprime, por cardápio e tipo de cenário, as métricas da spec com numerador, denominador e intervalo, o custo extra (mediana e percentil 95), o teste dos pares, o aviso de resultado inconclusivo, a lista de execuções em que o validador piorou e a contagem de falhas — verificar com testes sobre um arquivo de resultados montado à mão, com valores esperados conhecidos
- [x] 5.2 Criar `backend/scripts/evaluate_validator.py` com os parâmetros de repetições, atraso entre execuções, modelos (assistente, validador, extrator), esforço de raciocínio e arquivo de saída, e o aviso quando extrator e validador coincidirem — verificar rodando `--help` e um relatório sobre um arquivo de resultados de teste, sem chamar a Groq
- [x] 5.3 Documentar no `README.md` como rodar o estudo (a partir de `backend/`, com `PYTHONPATH=.`) e como ler o relatório — verificar executando o comando documentado até o `--help` e o relatório de exemplo

## 6. Piloto e rodada completa

- [x] 6.1 Rodar o piloto (cerca de 10 execuções por cardápio) com a Groq de verdade e conferir à mão 20 respostas contra os fatos que o extrator devolveu — verificar que a concordância fecha, ou ajustar o prompt do extrator e repetir; registrar a taxa de erro do rascunho da primeira tentativa. Conferência manual feita pelo usuário do projeto, sem registro do número de respostas conferidas
- [ ] 6.2 Escolher o tamanho da rodada completa a partir da taxa medida no piloto (meta: ao menos seis execuções discordantes esperadas) e rodar os dois cardápios — verificar que o relatório sai sem falhas de provedor que invalidem as taxas. Dispensada por decisão do usuário
- [ ] 6.3 Registrar o resultado no `CLAUDE.md` (seção de medições) e comentar na issue #9 se o cardápio sem ingredientes mostrou o problema — verificar que o texto traz o modelo, o esforço de raciocínio, o número de execuções e a conclusão (efeito, ausência de efeito ou inconclusivo). Dispensada por decisão do usuário

## Workflow follow-up

- Arquivar a change depois da revisão, sincronizando a spec `validator-evaluation` com as specs principais.
- Abrir changes próprias para o que o estudo recomendar (prompt do validador, prato sem ingredientes, modelo ou esforço de raciocínio).
