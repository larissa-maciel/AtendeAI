# Tasks

Antes de criar arquivos em qualquer pasta, listar o que já existe nela e usar a estrutura que o usuário criou (D11 do design é indicativo).

## 1. Branch e dependência

- [x] 1.1 Criar a branch `feat/restaurant-widget` a partir da `main` atualizada e fazer o primeiro commit só com os arquivos desta change (`docs: add restaurant widget change`). Verificar com `git log` que a branch parte da `main` publicada e com `git status` que nenhum outro arquivo entrou no commit.
- [x] 1.2 Adicionar `pyjwt` com `uv add pyjwt`. Verificar que `uv run python -c "import jwt"` funciona e que `pyproject.toml` e `uv.lock` mudaram só por essa dependência.

## 2. Chave de administração

- [x] 2.1 Adicionar `admin_api_key` e `widget_session_secret` em `core/settings.py`, como `SecretStr` obrigatórios com no mínimo 32 caracteres. Definir valores fictícios no `pytest_configure` do `conftest.py` e incluir as duas variáveis no `.env.example`. Verificar em `tests/core/test_settings.py`:
  - a ausência de cada uma gera erro que cita o nome;
  - um valor de 10 caracteres gera erro sem mostrar o valor.
- [x] 2.2 Criar `UnauthorizedError` (401) e `ForbiddenError` (403) em `core/exceptions.py`. Criar a dependência da chave (`APIKeyHeader` `X-API-Key`, `hmac.compare_digest`, mensagem fixa) e ligá-la aos routers de restaurante, usuário, cardápio e mensagem. Fazer o `client` dos testes mandar a chave por padrão e criar um `anonymous_client` sem headers. Verificar com testes da spec `admin-auth`:
  - `401` sem chave em uma rota de cada router;
  - chave errada não repetida na resposta;
  - `POST /restaurants` sem chave não cria nada;
  - envio de cardápio sem chave preserva o cardápio;
  - mensagem sem chave não chama o grafo falso;
  - `/health` responde sem chave;
  - o OpenAPI declara o esquema de segurança nas rotas protegidas;
  - a suíte atual continua passando.
- [x] 2.3 Atualizar o `README.md`:
  - o header `X-API-Key` nos exemplos;
  - como gerar os segredos;
  - o aviso de que a mudança é incompatível para quem chama a API.
  Verificar rodando um exemplo documentado contra a API local: `201` com a chave e `401` sem ela.

## 3. Credenciais do widget no restaurante

- [x] 3.1 Adicionar `widget_key` (única, indexada), `widget_secret` e `widget_allowed_origins` em `Restaurant`, e `is_guest` em `User`. Criar a geração da chave e do segredo (`rk_pub_`/`rk_sec_`) em `core/credentials.py`, usada como valor padrão das colunas para todo restaurante nascer com credenciais (inclusive os criados pelos scripts e testes), e a busca por `widget_key` no repository. Verificar com testes de repository e de serviço:
  - as credenciais são geradas com o prefixo certo;
  - são diferentes entre dois restaurantes;
  - a busca por chave inexistente devolve `None`.
- [x] 3.2 Criar o tipo da origem em `schemas/fields.py` (só `http`/`https`, sem caminho, consulta ou fragmento, em minúsculas, sem barra final, até 20 itens, sem repetidos). Incluir `widget_allowed_origins` no pedido de cadastro, e criar `RestaurantCreatedResponse` (com o segredo) e `WidgetOriginsUpdateRequest`. Verificar com testes de schema: normalização de `https://Cantina.com.br/`, recusa de caminho, de esquema `ftp` e de 21 itens, e remoção de repetidos.
- [x] 3.3 Fazer `POST /restaurants` gerar e devolver as credenciais, e criar `PUT /restaurants/{restaurant_id}/widget-origins`. Verificar com os cenários de `restaurant-tenancy`:
  - criado sem e com origens;
  - credenciais diferentes;
  - origem inválida `422` sem criar;
  - `PUT` substitui e não devolve o segredo;
  - `PUT` com origem com caminho não altera;
  - `404` para restaurante inexistente.
- [x] 3.4 Documentar no `README.md` as credenciais do widget, a rota das origens e a necessidade de recriar o banco de desenvolvimento. Verificar rodando o exemplo documentado de cadastro: `201` com `widget_key` e `widget_secret`.

## 4. Sessão do widget

- [x] 4.1 Criar em `services/widget/`:
  - a comparação de origens;
  - a verificação do `customer_token` (HS256 fixo; `sub`, `name`, `restrictions` e `exp` obrigatórios; `name` e `restrictions` validados com as regras do cadastro);
  - a criação ou atualização do cliente a partir das claims, recusando o `sub` de um convidado e tratando a inserção concorrente;
  - a emissão e a verificação da sessão (`rid`, `uid`, validade de no máximo 7 dias, limitada ao `exp` do token do cliente);
  - a criação do convidado (`guest-<uuid4>`, "Visitante", sem restrições).
  Verificar com testes unitários:
  - token adulterado, expirado, sem `exp`, assinado com outro segredo, com `alg` `none`;
  - 21 restrições, restrição vazia e `name` vazio recusados;
  - primeira entrada cria, segunda atualiza nome e restrições, `sub` de convidado recusado sem alterar o convidado;
  - sessão limitada a 1 h quando o token vale 1 h; sessão adulterada recusada.
- [x] 4.2 Criar os schemas da sessão, o controller e as rotas `POST /widget/sessions` e `GET /widget/me`. Criar as dependências do widget (sessão Bearer, carga do `User`, conferência de `restaurant_id` e de `Origin`), separadas de `routes/dependencies.py`. Verificar com os cenários de `widget-api`:
  - primeira visita cria convidado;
  - chave inexistente `401` sem criar cliente;
  - origem ausente, de terceiro ou lista vazia `403` sem criar cliente;
  - a primeira entrada da `cli-ana` cria a cliente, e a segunda, com restrições novas, a atualiza;
  - assinatura inválida, token de outro restaurante, expirado, sem `exp`, com restrições fora do formato ou com `sub` de convidado: todos `401` com a mesma mensagem, sem criar nem alterar cliente;
  - `GET /widget/me` reflete as restrições do token mais recente;
  - `X-API-Key` não substitui a sessão.
- [x] 4.3 Criar `PUT /widget/me/restrictions`. Verificar com os cenários:
  - convidado substitui as restrições;
  - restrição inválida `422` sem alterar;
  - sessão de cliente identificado `403` sem alterar.
- [x] 4.4 Aplicar o CORS só ao prefixo `/widget` em `core/` e ligá-lo em `index.py`. Verificar com testes:
  - `OPTIONS /widget/messages` permite a origem, os métodos e o `Authorization`, sem `Access-Control-Allow-Credentials`;
  - `OPTIONS /restaurants` não traz `Access-Control-Allow-Origin`.
- [x] 4.5 Garantir que tokens e segredos não aparecem em log, e que tokens, segredos e restrições não aparecem nas respostas de erro do widget. Verificar com testes usando `caplog` nos caminhos de falha de sessão e de token, e conferindo o corpo das respostas `401` e `403`.

## 5. Mensagens e histórico do widget

- [x] 5.1 Criar `POST /widget/messages`, delegando a `MessageController.send` com o `User` da sessão. Verificar com grafo falso:
  - a primeira mensagem cria conversa;
  - o estado do grafo recebe as restrições do convidado lidas do banco;
  - a conversa de outro cliente responde `404`, inclusive a do convidado na sessão da Ana;
  - sem sessão, `401` sem chamar o grafo;
  - falha da Groq gera `503` sem gravar troca.
- [x] 5.2 Criar `GET /widget/conversations/{conversation_id}/messages`, paginado, delegando a `MessageController.list_messages`. Verificar com os cenários:
  - 3 trocas em ordem cronológica com `total` 3;
  - conversa de cliente de outro restaurante `404`;
  - conversa do convidado `404` na sessão da Ana.
- [x] 5.3 Remover de `/restaurants` as rotas de cadastro, consulta e atualização de clientes e as de mensagem e histórico por `external_id`. Saem junto:
  - `routes/user.py`, `controllers/user.py`, `routes/message.py` e `UserCreateRequest`;
  - as dependências de `routes/dependencies.py` que ficarem sem uso;
  - `tests/api/test_users_api.py`, `tests/api/test_messages_api.py` e `tests/api/test_message_logging_api.py`.
  Antes de apagar, migrar para os testes do widget os casos que continuam valendo:
  - conversa nova, conversa de outro cliente, `503` sem gravar e paginação;
  - os testes da trilha do log: abertura e fechamento com os ids gravados, um identificador por mensagem e falha da Groq sem fechamento;
  - a garantia de que nome, `external_id`, texto da mensagem e lista de restrições nunca entram na trilha, agora com o cliente identificado pelo token assinado, que traz esses dados;
  - a falha do formatter da trilha sem mudar a resposta.
  Verificar:
  - as rotas removidas respondem `404`;
  - o OpenAPI não as lista;
  - `MessageController` e a trilha continuam cobertos pelos testes do widget;
  - a suíte passa.
- [x] 5.4 Documentar as rotas do widget no `README.md` (sessão, `Origin`, `Authorization: Bearer`) com a conversa em `curl`, e remover os exemplos das rotas que saíram. Verificar rodando o exemplo contra a API local com um restaurante que permite a origem usada.

## 6. Seed da demonstração

- [x] 6.1 Criar o cardápio fixo da Cantina da Nonna e os dados dos três clientes de teste em `backend/scripts/demo/`, e criar `backend/scripts/seed_demo.py`:
  - cria ou atualiza o restaurante, com a chave pública fixa `rk_pub_demo_cantina_da_nonna`, as origens e o cardápio, sem criar clientes;
  - reconstrói o índice;
  - assina os tokens de 30 dias com `sub`, `name` e `restrictions` de cada cliente;
  - imprime `window.ATENDEAI_DEMO = { customers }` na saída padrão e o andamento na de erro.
  Verificar com testes usando embeddings falsos:
  - a primeira execução cria o restaurante, com a chave fixa, e o cardápio;
  - a segunda não duplica e mantém a chave e o segredo;
  - uma Cantina criada antes recebe a chave fixa;
  - os tokens validam com o segredo do restaurante e trazem nome e restrições;
  - um token gerado abre sessão e cria o cliente;
  - a saída não contém `rk_sec_` nem a chave de administração.
- [x] 6.2 Incluir `widget/demo/demo-config.js` no `.gitignore`. Verificar com `git check-ignore widget/demo/demo-config.js`.

## 7. Script do widget e página de demonstração

- [x] 7.1 Criar em `widget/atendeai-widget.js` a função pura que transforma o texto em blocos e trechos (negrito, listas, quebras de linha), exportada para teste. Criar `widget/tests/render.test.js`. Verificar com `node --test "widget/tests/*.test.js"`: os cenários de "Exibição segura da resposta", `**` sem fechamento mantido como texto e texto com `<img onerror>` mantido literal.
- [x] 7.2 Criar `widget/demo/index.html`:
  - página estática da Cantina da Nonna;
  - seletor "Entrar como…" no cabeçalho;
  - a tag do widget escrita no HTML, com a chave fixa da Cantina e o endereço da API, e a mesma tag como texto na seção "Como instalar";
  - carga do `demo-config.js` só para os tokens do seletor;
  - aviso com o comando do seed quando o config falta.
  Verificar servindo a pasta com `python -m http.server 8030 -d widget`, sem e depois com o config gerado pelo seed, e com um teste de que o HTML traz a tag com a chave fixa.
- [x] 7.3 Montar a interface no Shadow DOM:
  - botão no canto, painel com o nome do restaurante e a saudação;
  - lista de mensagens com a renderização segura;
  - indicador de digitação, envio bloqueado durante a espera, limite de 2000 caracteres;
  - mensagens de erro em português, cancelamento em 90 s;
  - "Assistente indisponível no momento." para chave ou origem recusadas.
  Verificar na demo:
  - pergunta e resposta;
  - `503` simulado parando a Groq (chave inválida no `.env`);
  - a tag sem `data-restaurant-key` mostra o aviso no console;
  - injetar `button{background:red} *{font-size:30px}` pelo console não altera o widget.
- [x] 7.4 Implementar as restrições do convidado (opções prontas e campo livre, gravadas antes da próxima mensagem) e as do cliente identificado (só leitura, indicadas como "do seu cadastro"). Verificar na demo: marcar "sem lactose" e conferir a requisição `PUT` antes do `POST` da mensagem; como Ana, nenhum controle de edição aparece.
- [x] 7.5 Implementar `AtendeAI.identify`, `AtendeAI.logout` e as duas vagas por restaurante no `localStorage`, com recuperação das trocas ao recarregar e sessão nova quando a guardada é recusada. Verificar na demo:
  - entrar como Ana esconde a conversa do convidado;
  - sair a traz de volta;
  - recarregar mostra as trocas;
  - corromper a sessão no `localStorage` abre um convidado novo;
  - um token expirado mantém o convidado e mostra o aviso.
- [x] 7.6 Verificar que nenhum arquivo de `widget/` contém segredo: `grep -rE "rk_sec_|ADMIN_API_KEY|WIDGET_SESSION_SECRET" widget/` não encontra nada, com o `demo-config.js` gerado presente.

## 8. Container do widget

- [x] 8.1 Criar `widget/Dockerfile` (`nginxinc/nginx-unprivileged` em versão alpine fixada, sem comentários) e `widget/.dockerignore` (sem `tests/`). Verificar:
  - `docker compose up -d --build --wait` sobe o serviço;
  - `curl -I http://localhost:8030/atendeai-widget.js` e `/demo/` respondem `200`;
  - `docker compose exec widget id -u` não é `0`;
  - `tests/` não está na imagem.
- [x] 8.2 Adicionar o serviço `widget` ao `docker-compose.yml` com `${WIDGET_HOST:-127.0.0.1}:${WIDGET_PORT:-8030}:8080` e healthcheck, e incluir `WIDGET_HOST` e `WIDGET_PORT` no `.env.example`. Verificar com `docker compose ps` (saudável) e `docker compose port widget 8080` (publicado em `127.0.0.1`).
- [x] 8.3 Documentar no `README.md` o roteiro da demo:
  - segredos no `.env`;
  - recriar o banco com `docker volume rm atendeai_data`, preservando o cache do modelo;
  - subir, rodar o seed redirecionando para `widget/demo/demo-config.js`;
  - reconstruir o widget e abrir `http://localhost:8030/demo/`;
  - o aviso sobre `file://`.
  Verificar executando o roteiro do zero, exatamente como escrito.

## 9. Verificação ponta a ponta

- [x] 9.1 Rodar na demo, com a Groq de verdade, os cenários de `chat-widget` e `widget-api`:
  - convidado com "sem glúten" pergunta "tem massa?";
  - na primeira entrada, a `cli-ana` passa a existir no banco; ela vê "sem lactose" só para leitura e recebe resposta compatível;
  - Bruno com "alergia a amendoim";
  - sair volta ao convidado, recarregar mantém a conversa;
  - cópia da demo servida em outra porta (`python -m http.server 8031`) mostra "Assistente indisponível no momento.".
  Registrar o resultado de cada cenário para a descrição do PR.
- [x] 9.2 Rodar a suíte completa (`cd backend && uv run pytest`), `node --test "widget/tests/*.test.js"` e `npx --offline @fission-ai/openspec validate add-restaurant-widget --strict`. Verificar que os três passam sem falhas.

## 10. Documentação do projeto

- [x] 10.1 Propor ao usuário a atualização do `CLAUDE.md`:
  - a decisão "Sem autenticação até o widget";
  - a armadilha 13 (porta em `127.0.0.1` "porque a API não tem autenticação");
  - armadilhas novas: CORS por prefixo, `docker volume rm atendeai_data` em vez de `down -v`, `Origin: null` em `file://`, nginx sem privilégio na porta 8080;
  - a estrutura com `widget/`.
  Aplicar só depois da aprovação explícita e verificar que o texto aprovado é o que foi gravado.

## Workflow follow-up

- Atualizar a branch com a `main` e criar o commit `chore: bump version to X.Y.Z` com a próxima versão MINOR no `pyproject.toml` e no `uv.lock` (`uv lock`), conferindo que `uv lock --check` passa e que é o último commit da branch. Fica aqui, e não entre as tarefas, porque é um passo do fluxo de release: o `tasks.md` já entra pronto no commit da change, antes do aumento de versão.
- Abrir o PR "feat: add embeddable restaurant chat widget" com o resultado da verificação 9.1. Push, PR, merge, tag e release só com a confirmação do usuário em cada passo.
- Notas da release:
  - em `## Adicionado`: o widget, as rotas `/widget`, as credenciais e as origens;
  - em `## Alterado`: a chave de administração e a remoção das rotas de clientes e de conversa de `/restaurants`, ambas marcadas como **Incompatível**;
  - em seguida, as notas geradas pelo GitHub.
- Arquivar a change depois do merge, sincronizando `widget-api`, `chat-widget`, `admin-auth`, `restaurant-tenancy`, `menu-assistant` e `backend-container` com as specs principais. Ajustar à mão o *Purpose* da spec principal `restaurant-tenancy`, que fala em "cadastre os próprios clientes".
- Changes futuras: limite de requisições, limpeza de convidados, troca do segredo do widget e autenticação por restaurante nas rotas do restaurante.
