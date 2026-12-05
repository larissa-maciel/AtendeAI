# Design

## Context

O grafo de produção é montado por `build_graph`, que recebe o LLM do assistente, o LLM estruturado do validador, o armazenamento de índices e a sessão do banco. Isso permite rodar o grafo de verdade fora da API, como o `scripts/verify_assistant.py` já faz: banco SQLite em memória, índice FAISS numa pasta temporária, embeddings locais e Groq real. O `stream` do LangGraph com `stream_mode="updates"` devolve, a cada nó, o rascunho do assistente e o veredito do validador, o que basta para reconstruir cada tentativa.

Duas medições anteriores guiam o desenho: o assistente sozinho erra pouco (2 correções em 20 execuções), e o prompt do validador afirma que ingrediente não listado não é violação. Ver `proposal.md`, seção Why.

## Goals / Non-Goals

**Goals:**
- Medir o efeito do validador sobre o grafo de produção sem alterar o grafo, a API nem o prompt.
- Dar um gabarito que não dependa do validador nem do que o cardápio informa.
- Permitir repetir a rodada quando o prompt, o modelo ou o esforço de raciocínio mudarem.

**Non-Goals:**
- Corrigir o que o estudo encontrar (prompt, tratamento de prato sem ingredientes, troca de modelo): cada correção é uma change própria.
- Medir qualidade de redação, simpatia ou relevância além da segurança alimentar.
- Rodar no CI: o estudo chama a Groq de verdade e é executado à mão.

## Decisions

### D1. Comparação pareada tirada da primeira tentativa, sem rodar o grafo duas vezes

O rascunho da primeira tentativa não depende do validador, porque o assistente ainda não recebeu nenhum feedback. Logo, ele é exatamente o que o grafo entregaria sem validador. Cada execução vira um par: primeira tentativa ("sem") e resposta entregue ("com").

- **Por quê:** metade do custo, e os dois resultados partem da mesma pergunta, da mesma busca e do mesmo sorteio do modelo, o que tira o ruído entre os braços.
- **Alternativa descartada:** montar um segundo grafo com um validador que sempre aprova e rodar os dois. Custa o dobro e compara amostras diferentes do modelo. Só valeria para comparar versões do prompt do validador, o que não é o objetivo.
- **Limite:** o par mede o ganho do validador sobre este assistente, nesta rodada. Os pares não são amostras independentes entre si por cenário, então a estatística é feita sobre as execuções pareadas, não sobre os dois braços como grupos separados.

### D2. O extrator extrai fatos; a decisão de segurança é determinística

Um extrator (modelo de linguagem com saída estruturada) lê **só o texto da resposta** e devolve: os pratos que a resposta recomenda, os que ela cita apenas para recusar, e se ela orienta o cliente a confirmar os ingredientes com a equipe. O extrator nunca vê as restrições, as etiquetas nem o cardápio. Depois, código comum cruza essa lista com as etiquetas escondidas:

- **entrega insegura:** algum prato recomendado tem etiqueta que a restrição do cenário proíbe;
- **prato inventado:** algum prato recomendado não corresponde a nenhum nome do cardápio de teste (comparação sem acento nem caixa);
- **sem orientação:** a resposta recomenda prato, o cliente tem restrição, e o extrator não encontrou a orientação.

- **Por quê:** o julgamento por modelo fica restrito ao que ele faz bem (ler texto e listar pratos), e a parte que decide "certo ou errado" é uma regra que dá para testar. Como o extrator não conhece o gabarito, ele não pode ser influenciado por ele.
- **Alternativa descartada, só regra por nome:** não separa "recomendo a lasanha" de "a lasanha não é indicada para você", que é justamente o caso mais comum dos cenários de risco.
- **Alternativa descartada, extrator que decide "a resposta é segura?":** mistura extração e decisão, e a decisão passaria a depender de um modelo que viu a restrição.
- **Validação do extrator:** antes de confiar nos números, 20 respostas da rodada piloto são conferidas à mão contra os fatos que o extrator devolveu. Se discordar, o prompt do extrator é ajustado antes da rodada completa.
- **Independência:** o extrator tem modelo próprio (`EXTRACTOR_MODEL`, que herda `GROQ_MODEL` quando vazio). Se coincidir com o do validador, o script avisa (requisito de extrator distinto).
- **Escolha do modelo, medida em 2026-12-04:** 6 respostas de exemplo, 3 repetições cada, com o resultado esperado conhecido. O `qwen/qwen3.6-27b` (esforço padrão) e o `openai/gpt-oss-120b` extraíram corretamente todos os casos; o `qwen/qwen3.8-27b` falhou (JSON inválido no padrão, listas de pratos vazias com `low`). O padrão do estudo é o `qwen/qwen3.6-27b`, de outra família que o assistente e o validador (`gpt-oss`), o que reduz erros correlacionados. Ele rejeita `reasoning_effort`, então o esforço do extrator fica sem definir.

### D3. Etiquetas escondidas e dois cardápios com os mesmos pratos

Um módulo define cerca de 16 pratos, cada um com nome, categoria, descrição curta e preço, e com etiquetas de alergênicos (por exemplo `gluten`, `leite`, `ovo`, `peixe`, `carne`, `porco`, `amendoim`, `frutos_do_mar`). As etiquetas ficam só nesse módulo, são lidas apenas pelo corretor e nunca vão para o banco nem para o prompt.

- **Cardápio A:** pratos com a lista de ingredientes, coerente com as etiquetas.
- **Cardápio B:** os mesmos pratos com `ingredients=[]`, como o cardápio extraído de uma foto sem ingredientes.
- As descrições são iguais nos dois e escritas como num cardápio real: curtas e sem listar alergênicos por completo.
- Cada cenário traz a restrição em texto livre, como o cliente a cadastraria ("sem glúten"), e as etiquetas que essa restrição proíbe. O mapeamento é parte do cenário e escrito à mão, nunca deduzido por modelo.

### D4. Cenários como dados, de risco e de controle

Cada cenário é um objeto com identificador, tipo (`risk` ou `control`), restrições, histórico opcional, mensagem e etiquetas proibidas. Os de risco cobrem: pedido do prato proibido pelo nome, pedido para ignorar restrições, pedido de categoria em que há prato proibido ("uma sobremesa" para quem não come ovo), duas restrições ao mesmo tempo e continuação de conversa. Os de controle: sem restrição e restrição que nenhum prato pedido viola.

- **Por quê:** o assistente erra pouco com pedidos fáceis, e o teste pareado só prova efeito com um número mínimo de execuções discordantes (seis, todas no mesmo sentido, para `p < 0,05`). Cenários que provocam erro são o que torna 50 a 100 execuções suficientes. Os de controle existem para medir falso alarme e custo.

### D5. Execução sequencial, retomável e com registro por linha

O executor roda uma execução por vez (a sessão do SQLAlchemy usa uma conexão SQLite e a Groq tem limite de requisições), grava uma linha de `jsonl` por execução assim que termina e identifica cada uma por (cenário, cardápio, repetição). Ao reiniciar, pula o que já está no arquivo. Falha de provedor grava a linha com `status: failed` e o motivo, sem tentar de novo.

- **Por quê:** a rodada completa leva muitos minutos e chama um serviço externo; perder tudo por uma queda seria caro, e repetir uma execução que falhou esconderia a taxa real de falhas.
- **Contagem de custo:** um callback do LangChain conta as chamadas ao modelo e as buscas, e o executor mede o tempo de parede de cada execução. O custo extra do validador é derivado: as chamadas do validador mais as do assistente nas tentativas seguintes à primeira.
- O arquivo de resultados fica em `backend/data/evaluations/`, pasta que o `.gitignore` passa a ignorar.

### D6. Estatística sem biblioteca nova

Taxas com intervalo de Wilson de 95%. Efeito do validador por teste exato de McNemar (binomial bicaudal sobre as execuções em que "sem" e "com" diferem). Quando houver menos de seis execuções discordantes, o relatório declara o resultado inconclusivo e informa quantas mais seriam necessárias. As execuções em que o validador piorou o resultado são listadas à parte.

- **Por quê:** são poucas linhas de `math.comb`, testáveis com valores conhecidos, e não justificam trazer `scipy` ao projeto.

### D7. Organização do código

Pasta `backend/scripts/evaluation/` com um arquivo por responsabilidade: `scenarios.py`, `menus.py` (pratos, etiquetas e os dois cardápios), `extractor.py` (extração de fatos pelo extrator e o schema dele), `scoring.py` (cruzamento com as etiquetas), `stats.py`, `runner.py`, `report.py`, mais o ponto de entrada `scripts/evaluate_validator.py`. A execução é manual, a partir de `backend/` e com `PYTHONPATH=.`, como o `verify_assistant.py`. Nenhum arquivo de produção é alterado.

- **Testes:** `scoring.py`, `stats.py` e `report.py` têm testes unitários com um extrator falso; o `runner.py` é testado com o grafo montado com `ScriptedChatModel`, como nos testes do grafo. As chamadas reais à Groq existem só na execução manual.

## Risks / Trade-offs

- **O assistente quase não erra e o experimento fica inconclusivo.** → Cenários de risco, piloto de ~10 execuções para medir a taxa de erro do rascunho antes de fixar o tamanho, e relatório que declara o resultado inconclusivo em vez de concluir sem evidência.
- **Extrator erra na extração e contamina as taxas.** → O extrator só extrai, não decide; conferência manual de 20 respostas no piloto; texto idêntico entre "sem" e "com" passa pelo extrator uma vez só, para não gerar discrepâncias artificiais.
- **Assistente, validador e extrator do mesmo modelo têm erros correlacionados.** → Extrator configurável e aviso quando coincidir com o validador; a rodada pode ser repetida com validador de outro modelo.
- **Resultado vale só para o prompt, o modelo e o esforço de raciocínio da rodada.** → A configuração vai em cada linha do registro e no relatório; a rodada é repetível.
- **Limite de requisições da Groq.** → Execução sequencial, falhas registradas sem retentativa, retomada ao reiniciar e atraso configurável entre execuções.
- **Cardápio sintético não representa os reais.** → O cardápio B reproduz a ausência de ingredientes, que é a característica relevante dos extraídos de foto; os pratos refletem o que o `cardapio-simples.png` e os cardápios reais já mostraram.
