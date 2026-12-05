# Proposal

## Why

Hoje uma resposta do assistente é uma caixa-preta: o grafo não registra nada, e a aplicação nem configura log, então até os `logger.info` existentes somem. Quando uma resposta sai estranha, demora ou cai na resposta segura, não há como saber o que aconteceu:
- qual agente estava trabalhando;
- o que o assistente escreveu em cada tentativa;
- o que o validador decidiu e por quê;
- quantas vezes a resposta voltou para correção;
- quanto tempo cada passo levou.

O estudo do validador só reconstrói isso num script à parte. Na API, que é onde as conversas reais acontecem, nada fica registrado.

## What Changes

- **Configuração de log:** a aplicação passa a configurar o log na subida, com o nível definido por `LOG_LEVEL` (padrão `INFO`), escrevendo na saída padrão do processo, que no Docker aparece em `docker compose logs`.
- **Uma trilha legível por execução do grafo**, com o identificador da execução no começo de toda linha, marcadores de abertura, fechamento e tentativa, e o conteúdo em blocos recuados. Ela mostra:
  - início e fim da execução;
  - início e fim de cada nó (assistente, validador, resposta segura), com a tentativa e o tempo;
  - cada busca no cardápio, com a consulta, os pratos devolvidos e o tempo;
  - o veredito do validador (aprovou, reprovou ou não conseguiu validar), com o feedback e as violações;
  - a decisão de rota depois do validador (voltar ao assistente, entregar ou ir para a resposta segura) e quantas vezes a resposta já voltou;
  - o resultado final (aprovada ou resposta segura), o número de tentativas, de retornos e o tempo total;
  - a falha do provedor de LLM, com o tipo do erro.
- **Conteúdo nos logs,** sempre registrado: o texto de cada rascunho do assistente, o feedback e as violações do validador, e as consultas da busca. É uma decisão explícita do usuário. Ela muda a regra atual do projeto, que proíbe restrição alimentar em log, porque esses textos podem citar as restrições do cliente.
- **Proteções que continuam valendo mesmo com o conteúdo:**
  - nunca registrar tokens, segredos, nome do cliente nem `external_id`; só ids internos (execução, restaurante, cliente, conversa, mensagem);
  - a mensagem escrita pelo cliente e a lista de restrições não entram, só a quantidade de restrições;
  - o conteúdo vem em linhas marcadas com `|`, sem caracteres de controle, para que nenhum texto forje uma linha da trilha nem mexa no terminal;
  - textos longos são cortados num limite fixo;
  - os logs só vão para a saída do processo: a aplicação não envia log para nenhum serviço externo.

## Capabilities

### New Capabilities
- `assistant-logging`: registro de cada execução do assistente (eventos, campos, conteúdo registrado, proteções e formato) e a configuração de log da aplicação.

### Modified Capabilities
<!-- Nenhuma: o comportamento do assistente e da API não muda; só passa a ser registrado. -->

## Impact

- **Código:**
  - configuração de log em `core/`, ligada na subida da aplicação;
  - eventos emitidos pelos nós do grafo, pela decisão de rota, pela tool de busca e pelo caso de uso de mensagem, que abre e fecha o contexto da execução;
  - nenhuma mudança no que o grafo decide nem no que a API responde.
- **Configuração:** `LOG_LEVEL` no `core/settings.py` e no `.env.example`. O serviço `backend` do `docker-compose.yml` ganha rotação do log do container (tamanho e quantidade de arquivos limitados), para o conteúdo das conversas não se acumular sem limite.
- **Documentação:**
  - `README.md` explica como ler os logs e o que eles contêm;
  - `CLAUDE.md` precisa mudar a regra "não registrar em log" das restrições, com autorização explícita do usuário. A exceção e as proteções ficam escritas lá.
- **Privacidade (LGPD):**
  - Os rascunhos e a saída do validador podem citar restrições alimentares (dado de saúde) junto de ids internos de cliente e conversa. Quem tiver acesso aos logs e ao banco consegue ligar uma coisa à outra.
  - O risco é aceito pelo usuário e reduzido pelas proteções acima. A retenção fica a cargo de quem opera o ambiente, já que o Docker guarda os logs do container até ele ser recriado.
- **Relação com outras changes:** é independente da `add-restaurant-widget`. O contexto da execução é aberto no caso de uso de mensagem, que as duas rotas de conversa (a atual e a do widget) usam.
- **Dependências:** nenhuma nova.
