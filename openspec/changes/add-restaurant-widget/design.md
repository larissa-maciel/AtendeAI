# Design

## Context

A motivação está em `proposal.md`, e o comportamento esperado nas specs `widget-api`, `chat-widget`, `admin-auth`, `restaurant-tenancy` e `backend-container`.

Estado atual que molda as escolhas:

- **Rotas:** todas ficam sob `/restaurants/{restaurant_id}/...`, sem autenticação. O cliente final é resolvido pelo par `(restaurant_id, external_id)` em `routes/dependencies.py`. O compose publica a porta só em `127.0.0.1` justamente por falta de autenticação.
- **Mensagem:** o envio é síncrono. `MessageController.send` recebe um `User` já resolvido, monta o estado com as restrições lidas do banco, roda o grafo (assistente → validador → correção ou resposta segura) e grava só a resposta entregue.
- **Latência:** medida no `baseline.jsonl` do estudo do validador (85 execuções na Groq com `openai/gpt-oss-20b`), o grafo inteiro leva 2,1 s na mediana, 2,8 s no p90 e 8,2 s no pior caso (3 tentativas).
- **Banco:** as tabelas nascem por `create_all`, sem Alembic, então colunas novas exigem recriar o banco de desenvolvimento.
- **Dependências:** FastAPI 0.165 e Starlette 1.10. Não há biblioteca de JWT nem `itsdangerous` no ambiente.
- **Testes:** `tests/conftest.py` cria a aplicação com `get_db` sobrescrito e um `TestClient` sem headers. Define também uma `GROQ_API_KEY` fictícia.

## Goals / Non-Goals

**Goals:**
- O restaurante e o cliente de toda requisição do widget vêm de um token assinado pelo AtendeAI, nunca de um valor que o navegador escolhe.
- O site do restaurante identifica o cliente logado, e entrega o nome e as restrições dele, com um padrão que qualquer backend implementa com uma biblioteca pronta e sem precisar chamar a API do AtendeAI.
- O widget é a única porta de conversa com o assistente.
- O widget é um único arquivo JavaScript, sem build, que não depende do CSS nem do JavaScript da página e nunca transforma texto em HTML.
- Reaproveitar o caso de uso de mensagem e o grafo sem nenhuma mudança neles.

**Non-Goals:**
- Resposta em streaming. As respostas já são curtas (2,1 s na mediana). Enviar o rascunho aos pedaços mostraria ao cliente um texto que o validador ainda pode reprovar, o que a spec `menu-assistant` proíbe.
- Limite de requisições, cota por restaurante e cobrança.
- Troca do segredo do widget, revogação individual de sessões, várias chaves de administração e permissões por restaurante.
- Personalização visual por restaurante (cores, textos, posição).
- Limpeza de convidados antigos.
- Alembic.

## Decisions

### D1. Duas superfícies na mesma aplicação, e o widget como única porta de conversa

```
                              backend :8020
 +------------------------------------------------------------------+
 | /health            aberto                                        |
 |------------------------------------------------------------------|
 | /restaurants/...   operador (configuracao)                       |
 |   X-API-Key == ADMIN_API_KEY          sem CORS                   |
 |   POST /restaurants                   cria e gera credenciais    |
 |   PUT  /restaurants/{id}/widget-origins                          |
 |   POST /restaurants/{id}/menu         fotos -> OCR -> pratos     |
 |   GET  /restaurants/{id}/menu/dishes                             |
 |   (saem: clientes, mensagens e historico por external_id)        |
 |------------------------------------------------------------------|
 | /widget/...        navegador do visitante                        |
 |   POST /widget/sessions             chave publica (+ token)      |
 |   GET  /widget/me                   \                            |
 |   PUT  /widget/me/restrictions       | Authorization: Bearer     |
 |   POST /widget/messages              | <sessao assinada>         |
 |   GET  /widget/conversations/{id}/messages                       |
 |   Origin na lista do restaurante     CORS liberado               |
 +------------------------------------------------------------------+
```

- **Por que separar:** as rotas atuais recebem `restaurant_id` e `external_id` na URL, o que serve para um sistema confiável, mas não para o navegador. As rotas do widget não recebem nenhum dos dois. Assim, a regra "o restaurante vem da rota, nunca do LLM" vira "o restaurante vem da sessão, nunca do navegador".
- **Por que as rotas de clientes e de conversa saem:** o produto é o widget, e nenhum outro consumidor usa essas rotas. Mantê-las seria manter uma segunda porta para o mesmo dado de saúde, com outra regra de acesso. Em `/restaurants` fica só o que o widget não faz: criar o restaurante, configurar as origens e enviar o cardápio.
- **Alternativas descartadas:**
  - Chamar as rotas atuais direto do navegador, com o `external_id` no HTML: qualquer pessoa trocaria o id e leria ou alteraria as restrições de outro cliente, e a API inteira teria que ficar pública.
  - Aceitar a chave **ou** a sessão nas rotas atuais, conferindo em cada uma se a sessão bate com o cliente do endereço: uma conferência esquecida numa rota vaza dado de saúde, e o CORS teria que abrir parte de `/restaurants`.
  - Manter a conversa servidor a servidor para integrações futuras: hoje não há nenhuma. Um canal sem navegador, como o WhatsApp, ganha a própria rota quando existir.
- **O que se perde:** testar a conversa pela documentação interativa exige abrir uma sessão do widget e mandar o `Origin`. O `README` traz o exemplo em `curl`.

### D2. O restaurante: chave pública e lista de origens

- **O que o cadastro gera:**
  - `widget_key`: `rk_pub_` + `secrets.token_urlsafe(24)`, pública, vai no HTML;
  - `widget_secret`: `rk_sec_` + `secrets.token_urlsafe(32)`, só no backend do restaurante.
  - Os prefixos ajudam a reconhecer uma chave vazada e a não confundir uma com a outra.
- **Uso da chave:** ela só aparece em `POST /widget/sessions`. Depois disso, o restaurante vem da sessão.
- **Origens:** `widget_allowed_origins` é uma lista de origens exatas (`esquema://host[:porta]`), conferida no header `Origin` em **toda** rota do widget. Lista vazia nega tudo.
  - A chave pública fica exposta, e a lista é o que impede outro site de usar o chat do restaurante no navegador dos visitantes dele.
  - Conferir em toda rota, e não só na abertura da sessão, custa uma comparação e impede que uma sessão vazada seja usada a partir de outra página.
- **Alternativas descartadas:**
  - `data-restaurant-id` com o id sequencial: dá para adivinhar e não dá para revogar.
  - Curingas de subdomínio (`*.cantina.com.br`): não fazem falta no MVP e complicam a normalização.

### D3. O cliente: convidado ou identificado por token do restaurante

```
 POST /widget/sessions
   |
   +-- confere Origin com a lista do restaurante da restaurant_key --> 403
   |
   +-- sem customer_token:
   |     cria User(is_guest=True, external_id="guest-<uuid4>", name="Visitante",
   |               restrictions=[]) no restaurante da chave
   |
   +-- com customer_token (JWT HS256):
         valida assinatura com o widget_secret do restaurante da chave ---> 401
         exige sub, name, restrictions e exp; aplica o formato das restricoes -> 401
         busca User(restaurant, external_id = sub):
           convidado     -> 401 (nada muda)
           nao existe    -> cria User(is_guest=False, name, restrictions)
           existe        -> atualiza name e restrictions
   |
   v
 sessao = JWT HS256 com WIDGET_SESSION_SECRET
          { rid, uid, exp = min(agora + 7 dias, exp do customer_token) }
```

- **Por que JWT HS256 no `customer_token`:**
  - É o formato que qualquer backend de restaurante, em qualquer linguagem, gera com uma biblioteca pronta.
  - Por ser HMAC, o segredo é por restaurante: um token assinado por um restaurante não vale em outro, sem precisar de `aud`.
  - Um formato próprio obrigaria cada restaurante a reimplementá-lo.
- **Biblioteca:** `pyjwt`. A validação fixa `algorithms=["HS256"]`, o que impede o ataque de `alg: none` ou de troca de algoritmo, e exige `exp`.
- **Por que o token traz nome e restrições, em vez de rotas de cadastro de clientes:**
  - O restaurante integra num ponto só: assina o token no login. Não precisa chamar a API para cadastrar nem para sincronizar restrições.
  - As restrições chegam atualizadas a cada entrada. A página do restaurante renova o token a cada carregamento, então uma mudança no cadastro dele vale já na próxima página aberta.
  - Elas continuam determinísticas: vêm assinadas pelo restaurante, o visitante não consegue alterá-las e nunca saem do texto do chat. O dado não muda de dono, só o meio por onde chega.
  - O formato das claims (`name` como `DisplayName`, `restrictions` com as regras atuais) é validado com os mesmos schemas do cadastro. Um token fora do formato é recusado com `401` e a mesma mensagem da assinatura inválida, e o motivo só vai para o log, sem os valores.
  - Alternativa descartada: rotas de cadastro e atualização chamadas pelo backend do restaurante. São duas integrações (API e token), e as restrições ficam desatualizadas se a sincronização falhar.
- **Duas entradas simultâneas do mesmo cliente novo:** a restrição única `(restaurant_id, external_id)` recusa a segunda inserção. O serviço trata o `IntegrityError` relendo o cliente e atualizando, sem responder erro.
- **Convidado:** existe porque a página estática não tem cliente logado.
  - Ele é um `User` comum com `is_guest`, e por isso o caso de uso de mensagem, o histórico e o isolamento por cliente valem sem nenhum código novo.
  - O `external_id` é gerado pelo servidor, com prefixo `guest-`, e o token do restaurante nunca resolve um convidado. Assim, um restaurante não consegue assumir a conversa de um visitante, nem o contrário.
- **Restrições:**
  - As do convidado são editadas no widget, pelos botões. Elas nunca vêm do texto do chat, e a decisão "restrições determinísticas" se mantém.
  - As do cliente identificado chegam no token e são só leitura no widget (`403`), porque quem as mantém é o sistema do restaurante. Isso evita dois lugares escrevendo o mesmo dado de saúde.
- **Entrar não junta conversas:** a conversa de convidado continua dele. Juntar exigiria mover dado de saúde de um cadastro anônimo para um identificado, sem pedido explícito do cliente.
- **Alternativas descartadas:**
  - Rota de "login de teste" na API, recebendo o `external_id`: seria uma porta dos fundos que, ligada por engano em produção, entrega as restrições de qualquer cliente.
  - Cookie de sessão: navegadores bloqueiam cookie de terceiro, e ele exigiria `SameSite=None` e proteção contra CSRF.

### D4. A sessão do widget

- **Formato:** JWT HS256 assinado com `WIDGET_SESSION_SECRET` e enviado em `Authorization: Bearer`. A sessão é sem estado: nenhuma tabela nova, nenhuma limpeza.
- **Validade:** no máximo 7 dias. Quando vem de um `customer_token`, ela nunca vale mais que ele: se o site desloga o cliente e para de renovar o token, a sessão morre junto.
- **Validação a cada requisição:**
  1. confere a assinatura e o `exp`;
  2. carrega o `User` pelo `uid`;
  3. confere que `user.restaurant_id == rid`;
  4. confere o `Origin` com a lista do restaurante.
  - O passo 3 é redundante de propósito: se um dia um `uid` for reaproveitado, a sessão não cruza restaurantes.
- **Alternativa descartada:** tabela de sessões no banco. Ela permitiria revogar uma sessão específica, o que o MVP não precisa. Trocar o `WIDGET_SESSION_SECRET` derruba todas.

### D5. CORS só no prefixo `/widget`

- **Como:** uma função em `core/` envolve a aplicação ASGI e aplica o `CORSMiddleware` do Starlette apenas quando o caminho começa com `/widget`.
  - Configuração: `allow_origins=["*"]`, `allow_credentials=False`, métodos `GET`/`POST`/`PUT`, headers `Authorization` e `Content-Type`.
  - Quem decide a origem de verdade é a lista do restaurante (D2). O `*` só deixa o navegador entregar a resposta.
- **Por que não CORS global:** uma página qualquer aberta no navegador do operador poderia chamar `/restaurants` na API local. Sem os headers de CORS, o navegador bloqueia o preflight de JSON.
- **Por que não montar uma subaplicação em `/widget`:**
  - ela teria OpenAPI própria;
  - teria `dependency_overrides` e exception handlers próprios;
  - os testes precisariam sobrescrever `get_db` em dois lugares.
  - O envoltório por prefixo mantém uma aplicação só.

### D6. Chave de administração

- **Onde:** uma dependência com `APIKeyHeader(name="X-API-Key", auto_error=False)` é ligada aos routers de `/restaurants` (`dependencies=[...]` no `APIRouter`). `health` e as rotas do widget ficam de fora. Enquanto as rotas de clientes e de conversa ainda existirem na branch, elas também recebem a dependência, até serem removidas (D8).
  - O `APIKeyHeader` faz a documentação interativa mostrar o botão de autorização e marcar as rotas protegidas.
- **Comparação e erro:** `hmac.compare_digest`. Chave ausente ou errada levanta `UnauthorizedError` (novo, `401`) com mensagem fixa, sem repetir a chave.
- **Segredos obrigatórios:** `ADMIN_API_KEY` e `WIDGET_SESSION_SECRET` entram em `Settings` como `SecretStr` obrigatórios, com no mínimo 32 caracteres. Falha fechada: sem eles a aplicação não sobe, como já acontece com a chave da Groq.
- **Ordem com o limite de upload:** o middleware de tamanho do cardápio roda antes das rotas, então um corpo gigante recebe `413` mesmo sem chave. Nenhum dado é processado em nenhum dos dois casos.
- **Alternativa adiada:** segredo por restaurante autenticando as rotas daquele restaurante. É o modelo multi-tenant correto, mas exige separar "operador" de "restaurante" em todas as rotas.

### D7. Modelo de dados

```
Restaurant
  id, name
  widget_key              String(64)  UNIQUE, indice   (publica)
  widget_secret           String(64)                   (so na resposta do cadastro)
  widget_allowed_origins  JSON list[str]               (origens exatas)
     |
     +--1:N--> User
                 id, restaurant_id, external_id, name, restrictions
                 is_guest   Boolean, padrao False
                 UNIQUE (restaurant_id, external_id)
```

- **Segredo em texto no banco:** o `widget_secret` precisa ser guardado assim, porque a verificação HMAC precisa da chave original. Diferente de uma senha, ele não pode virar hash. Esse risco está aceito na proposta.
- **Respostas da API:** o segredo aparece só em `RestaurantCreatedResponse`, a resposta do `201`. `RestaurantResponse` (devolvida pelo `PUT .../widget-origins`) não o inclui.
- **Validação das origens:** fica num tipo anotado em `schemas/fields.py`, no mesmo estilo das restrições. Ele normaliza (minúsculas, sem barra final), recusa caminho, consulta e fragmento, só aceita `http` e `https`, e limita a lista a 20 itens sem repetidos.

### D8. Rotas do widget reaproveitam os casos de uso

- **Envio e histórico:** depois de resolver o `User` pela sessão, o controller do widget chama `MessageController.send` e `MessageController.list_messages` com esse `User`.
  - Assim, validação, resposta segura, histórico de 10 trocas, `503` da Groq e "nada gravado até o fim" valem igual, sem código duplicado.
  - Para buscar uma conversa, `ConversationRepository.get_for_user` já recusa a conversa de outro cliente com `404`, inclusive a do convidado do mesmo navegador.
- **Corpo da resposta:** o envio devolve o `MessageResponse` atual.
- **Remoção das rotas antigas:** acontece depois que as rotas do widget existem e têm testes, para que os casos que continuam valendo (conversa nova, conversa de outro cliente, `503` sem gravar, paginação) migrem sem ficar sem cobertura. `MessageController.send` e `MessageController.list_messages` ficam, chamados só pelo widget.

### D9. O script do widget

- **Formato:** um arquivo clássico (`<script>`, sem `type="module"`), envolvido numa IIFE.
  - Lê a configuração de `document.currentScript.dataset` (`restaurantKey`, `apiUrl`).
  - Expõe só `window.AtendeAI = { identify(token), logout() }`.
- **Interface:** tudo fica num Shadow DOM, porque o CSS da página não atravessa a fronteira e o do widget não vaza.
  - A interface é montada só com `createElement` e `textContent`.
- **Renderização das respostas:** uma função pura transforma o texto em blocos (parágrafo ou lista) com trechos (texto ou negrito). Outra função monta os nós a partir desses blocos.
  - A função pura é exportada com `if (typeof module === "object") module.exports = ...` para os testes com `node --test`. Ela não toca no DOM.
- **Armazenamento:** no `localStorage`, por restaurante, ficam duas vagas, cada uma com `{ sessionToken, conversationId }`:
  - `atendeai:<widget_key>:guest`;
  - `atendeai:<widget_key>:customer`.
  - `identify` abre a sessão e ocupa a vaga de cliente. Se a conversa guardada for de outra pessoa, o histórico responde `404` e o widget começa uma conversa nova.
  - `logout` apaga a vaga de cliente e volta para a de convidado.
- **Rede:** `fetch` com `AbortController` de 90 s. Respostas `401` de sessão descartam a vaga, e no convidado uma sessão nova é aberta. As mensagens de erro são fixas, em português.
- **Alternativas descartadas:**
  - React ou Vite: build e `package.json` para um chat de uma tela.
  - `iframe`: o isolamento é mais forte, mas exigiria uma página hospedada e `postMessage` para o `identify`.
  - `innerHTML` com sanitizador: proibido pela regra do projeto.

### D10. Container do widget, página de demonstração e seed

```
widget/
  Dockerfile             nginx sem privilegio (nginxinc/nginx-unprivileged, alpine), porta 8080
  .dockerignore          deixa tests/ fora da imagem
  atendeai-widget.js
  demo/
    index.html           site estatico da "Cantina da Nonna" com "Entrar como..."
    demo-config.js       gerado pelo seed, fora do git
  tests/
    render.test.js       node --test, sem dependencias
```

- **Container:**
  - O serviço `widget` do compose constrói `./widget` e publica `${WIDGET_HOST:-127.0.0.1}:${WIDGET_PORT:-8030}:8080`.
  - A imagem sem privilégio roda o nginx com um usuário comum, como o backend.
  - A configuração padrão do nginx já serve os arquivos estáticos, e por isso não há `nginx.conf` próprio.
- **Página demo:**
  - A tag do widget fica escrita no próprio HTML, igual à que um restaurante real colaria: `data-restaurant-key="rk_pub_demo_cantina_da_nonna"` e `data-api-url="http://localhost:8000"`. Para isso, o seed grava uma chave pública fixa na Cantina (ver Seed). Se o backend rodar em outra porta, o `data-api-url` da página precisa ser editado.
  - Ela carrega `demo-config.js` (`window.ATENDEAI_DEMO = { customers }`) só para o seletor "Entrar como…": os tokens dependem do segredo sorteado para a Cantina em cada banco e não podem ficar no HTML.
  - Uma seção "Como instalar" mostra a mesma tag como texto.
  - O seletor "Entrar como…" chama `AtendeAI.identify` ou `AtendeAI.logout` e guarda a escolha no `sessionStorage` da página; ao recarregar, a escolha é reaplicada quando o widget avisa que está pronto (`atendeai:ready`).
  - Sem o config, a página mostra o comando do seed.
  - Alternativa descartada: o widget aceitar a configuração também por uma variável global definida pelo `demo-config.js`. A tag ficaria sem a chave, e o widget ganharia um segundo jeito de ser configurado só por causa da demonstração.
- **Seed:**
  - O arquivo é `backend/scripts/seed_demo.py`, e os dados fixos (cardápio em JSON e clientes) ficam em `backend/scripts/demo/`.
  - Ele roda no container do backend, que já tem o banco e o modelo de embedding: `docker compose exec -T backend python -m scripts.seed_demo > widget/demo/demo-config.js`.
    - `-m` faz o Python incluir a pasta atual (`backend/`) nos imports, como os outros scripts fazem com `PYTHONPATH=.`.
    - `-T` impede o `docker compose exec` de abrir um terminal virtual, que juntaria a saída de erro (o andamento e as mensagens do modelo) à saída padrão redirecionada para o arquivo.
  - Escreve os pratos pelos repositories e reconstrói o índice com o `DishIndexStore` real. Não há rota que crie pratos a partir de JSON, e o envio por foto chamaria OCR e Groq.
  - Localiza a "Cantina da Nonna" pelo nome e a atualiza: chave pública, origens e cardápio (substituição), sem duplicar nada.
  - A chave pública da Cantina é fixa (`rk_pub_demo_cantina_da_nonna`), ao contrário da dos restaurantes cadastrados pela API, para a página trazer a tag escrita no HTML. Não abre brecha: a chave pública é pública por natureza e a Cantina só aceita a origem da demonstração. O segredo do widget continua sorteado e só no banco.
  - Ele faz o papel do backend do restaurante: assina os `customer_token` de 30 dias com o `widget_secret`, cada um com `sub`, `name` e `restrictions` do cliente de teste.
  - Não cria clientes: a Ana, o Bruno e a Carla nascem na primeira entrada pelo widget, como os clientes de um restaurante real.
  - Só o seed **emite** tokens de cliente. O backend apenas os verifica, e por isso a geração fica no script, não em `services/`.
  - A configuração vai para a saída padrão, e as mensagens de andamento para a saída de erro, para o redirecionamento capturar só o JavaScript.
  - Depois do seed, `docker compose up -d --build widget` coloca o config na imagem.
- **Alternativa descartada:** imagem pronta do nginx com a pasta montada. O Dockerfile próprio gera um artefato fechado, como uma CDN recebe, e reconstruir leva segundos.

### D11. Organização dos arquivos

Segue a regra de um arquivo por responsabilidade, com `__init__.py` reexportando. A lista abaixo é indicativa: antes de criar arquivos numa pasta, a implementação lista o que já existe nela.

- **core:**
  - `admin_auth.py`: dependência da chave de administração;
  - `credentials.py`: gera a chave e o segredo do widget. Fica em `core/`, e não em `services/widget/`, porque é o valor padrão das colunas do `Restaurant`: todo restaurante nasce com credenciais, inclusive os criados pelos scripts e testes, e o `models/` não passa a depender de `services/`;
  - `cors.py`: CORS por prefixo;
  - `exceptions.py`: `UnauthorizedError` (401) e `ForbiddenError` (403);
  - `settings.py`: os segredos novos.
- **models:** `restaurant.py` e `user.py`, com as colunas novas.
- **schemas:**
  - `restaurant.py`: `RestaurantCreatedResponse` e `WidgetOriginsUpdateRequest`;
  - `user.py`: sai o `UserCreateRequest`; `RestrictionsUpdateRequest` é reaproveitado no `PUT` do convidado;
  - `fields.py`: o tipo da origem;
  - `widget_session.py`: pedido e resposta da sessão, o cliente da sessão e as claims validadas do token do restaurante.
- **repositories:**
  - `restaurant.py`: busca por `widget_key`;
  - `user.py`: busca por `external_id` dentro do restaurante e inserção.
- **services/widget/**:
  - `origins.py`: normaliza e compara origens;
  - `customer_tokens.py`: verifica o token do restaurante e valida as claims;
  - `customers.py`: cria ou atualiza o cliente a partir das claims, recusando o `sub` de um convidado;
  - `session_tokens.py`: emite e verifica a sessão;
  - `guests.py`: cria o convidado.
- **controllers:** `widget_session.py` (sessão, consulta e restrições). Mensagem e histórico não ganham controller próprio: as rotas do widget chamam o `MessageController` direto, com o cliente da sessão, porque um controller do widget só repassaria a chamada.
- **routes:**
  - `widget_session.py` e `widget_message.py`;
  - `widget_dependencies.py`: resolução da sessão e checagem de origem. Fica separada de `dependencies.py` para não misturar as duas superfícies.
- **Saem:** `routes/user.py`, `controllers/user.py`, `routes/message.py` e as dependências de `routes/dependencies.py` que ficarem sem uso (`get_user`, `get_conversation`).

### D12. Testes

- **Configuração:** `conftest.py` define valores fictícios de `ADMIN_API_KEY` e `WIDGET_SESSION_SECRET`, como já faz com a Groq.
- **Clientes de teste:**
  - o `client` passa a mandar `X-API-Key` por padrão, então os testes atuais continuam valendo;
  - um `anonymous_client` sem headers serve para os `401`;
  - um `widget_client` manda o `Origin` permitido.
- **Tokens nos testes:** os de cliente são assinados com `jwt.encode` direto nos testes, que fazem o papel do restaurante, com `sub`, `name` e `restrictions`. O grafo continua falso, como nos testes de mensagem atuais.
- **Testes que saem:** `tests/api/test_users_api.py`, `tests/api/test_messages_api.py` e `tests/api/test_message_logging_api.py` saem com as rotas. Os casos que continuam valendo migram para os testes do widget antes da remoção, inclusive os da trilha do log (spec `assistant-logging`), que hoje entram pela rota de mensagem por `external_id`. No widget, a garantia de que nome, `external_id`, mensagem e lista de restrições nunca entram na trilha passa a ser testada com o cliente identificado pelo token, que é justamente quem traz esses dados.
- **Script:** `node --test "widget/tests/*.test.js"` cobre a renderização (negrito, listas, quebras de linha, texto com cara de HTML).
- **Ponta a ponta:** verificação manual dos cenários de `chat-widget` com a demo no navegador, com chamadas reais à Groq.

## Risks / Trade-offs

- **Clientes fora do navegador:** a chave pública e a lista de origens não impedem um script (curl, bot) de mandar qualquer `Origin` e gastar chamadas à Groq em nome do restaurante. → No MVP, o risco é aceito e documentado. Limite de requisições por restaurante e por sessão é a próxima proteção.
- **Convidados acumulados:** cada visitante novo cria um convidado, e um bot pode inflar a tabela `users`. → Fica aceito. Uma limpeza de convidados sem conversa, ou criar o convidado só na primeira mensagem, entram junto com o limite de requisições.
- **Vazamento do banco:** quem tiver o arquivo do banco tem os `widget_secret` e consegue assinar tokens de qualquer cliente. → O banco fica fora da imagem e do git, e a porta não sai do `127.0.0.1` por padrão. Troca e cifra do segredo ficam para depois.
- **Sessão no `localStorage`:** um script malicioso na página do restaurante (XSS no site dele) leria a sessão e veria a conversa e as restrições daquele cliente. → A sessão vale para um único cliente, por no máximo 7 dias e nunca além do token do restaurante. Cookie `HttpOnly` não é opção sem cookie de terceiro (D3).
- **Sessões sem revogação individual:** → Trocar o `WIDGET_SESSION_SECRET` derruba todas as sessões, e os convidados ganham sessão nova automaticamente.
- **BREAKING para quem chama a API:** as rotas de clientes e de conversa deixam de existir, e as de configuração precisam do `X-API-Key`. → O `README` e a documentação interativa mostram a chave, e o `README` traz a conversa em `curl` pela sessão do widget. Os scripts de verificação e de avaliação não usam HTTP e não mudam.
- **Restrições legíveis no token:** o JWT é assinado, não cifrado, então quem tiver o token lê as restrições. → O token circula só entre o servidor do restaurante e o navegador do próprio cliente (por HTTPS em produção) e vale pouco tempo: o restaurante escolhe; a demo usa 30 dias. Ele não revela nada além do que `GET /widget/me` já mostra ao próprio cliente.
- **Restrições mudam só na próxima entrada:** se o restaurante muda o cadastro, o AtendeAI só fica sabendo no próximo token. → A página do restaurante chama `AtendeAI.identify` a cada carregamento com um token novo.
- **Tokens da demo:** valem 30 dias e ficam num arquivo local. → Eles só identificam os três clientes de teste, e o arquivo fica fora do git.
- **Demo aberta por `file://`:** o navegador manda `Origin: null` e a sessão é recusada. → A demo é sempre servida pelo container. O `README` avisa.

## Migration Plan

1. Gerar os dois segredos (`python -c "import secrets; print(secrets.token_urlsafe(32))"`) e preencher `ADMIN_API_KEY` e `WIDGET_SESSION_SECRET` no `.env`.
2. Recriar o banco de desenvolvimento, porque `create_all` não adiciona as colunas novas:
   - local: apagar `backend/data/db.sqlite3`;
   - Docker: `docker compose down` e depois `docker volume rm atendeai_data`. Esse comando preserva o volume do modelo de embedding, que o `down -v` apagaria.
3. Subir com `docker compose up -d --build --wait`.
4. Rodar o seed redirecionando para `widget/demo/demo-config.js`.
5. Reconstruir o widget e abrir `http://localhost:8030/demo/`.

Para reverter, basta voltar ao commit anterior e recriar o banco de novo: o código antigo não preenche as colunas novas, que são obrigatórias.

O `CLAUDE.md` traz a decisão "Sem autenticação até o widget" e a armadilha da porta em `127.0.0.1` "porque a API não tem autenticação". Esses textos e as armadilhas novas desta change (CORS por prefixo, recriação do banco sem apagar o cache do modelo) são atualizados na implementação, só depois da autorização explícita do usuário.

## Open Questions

- Texto da saudação e do aviso de confirmação com a equipe no widget: dá para ajustar na implementação sem mudar specs nem tarefas.
