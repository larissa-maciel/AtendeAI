# Proposal

## Why

Hoje o assistente só é alcançado por chamadas diretas à API, feitas em nome de um cliente já cadastrado pelo restaurante, e a API inteira não tem autenticação, por isso não pode sair do `127.0.0.1`. Para o restaurante colocar o assistente no próprio site, falta um chat embutível que funcione numa página qualquer com uma tag `<script>`, que saiba de qual restaurante é o cardápio, que atenda tanto o visitante anônimo quanto o cliente logado no site, e que não abra caminho para alguém ler ou alterar as restrições alimentares (dado de saúde) de outro cliente.

## What Changes

- **Chat embutível:** um script em JavaScript puro, sem build, que o restaurante cola no site com uma tag `<script>` e a chave pública do restaurante. Ele abre um chat no canto da página, isolado do CSS do site, mostra a resposta do assistente com negrito e listas sem usar `innerHTML` e recupera a conversa quando a página é recarregada. As respostas chegam inteiras, já aprovadas pelo validador: não há streaming.
- **Visitante e cliente cadastrado:**
  - Sem login no site, o visitante vira um cliente convidado do restaurante, criado pelo backend, e marca as próprias restrições no chat.
  - Com login, o site entrega ao chat um token assinado pelo backend do restaurante, com o `external_id`, o nome e as restrições do cliente. A cada entrada, o backend cria o cliente (na primeira vez) ou atualiza nome e restrições a partir do token. O chat não altera essas restrições.
- **Rotas do widget:** um conjunto novo de rotas para o navegador (`/widget/...`): abertura de sessão, consulta e alteração das restrições do convidado, envio de mensagem e histórico paginado. O restaurante e o cliente vêm sempre da sessão assinada, nunca do corpo da requisição nem do LLM. Elas passam a ser a única forma de conversar com o assistente.
- **Remoção das rotas de clientes e de conversa de `/restaurants`:** saem o cadastro, a consulta e a atualização de clientes e o envio de mensagem e o histórico por `external_id`. **BREAKING**. Em `/restaurants` ficam só as rotas de configuração: cadastro do restaurante, origens do widget, envio e listagem do cardápio.
- **Origem do site:** cada restaurante tem a lista de origens em que o widget pode rodar, e o CORS é liberado apenas nas rotas do widget.
- **Credenciais do widget no restaurante:** o cadastro do restaurante passa a gerar a chave pública e o segredo do widget, e aceita a lista de origens, que também pode ser substituída depois. O segredo só aparece na resposta do cadastro.
- **Autenticação das rotas do restaurante:** todas as rotas `/restaurants/...` que ficam passam a exigir a chave de administração no header `X-API-Key`. **BREAKING** para quem chama a API hoje: sem a chave, a resposta é `401`.
- **Segredos obrigatórios:** a aplicação não sobe sem `ADMIN_API_KEY` e `WIDGET_SESSION_SECRET` configurados.
- **Container e demo:**
  - O compose ganha um container próprio para o widget, que faz o papel da CDN e serve também uma página estática de restaurante para teste.
  - Um script de seed cria o restaurante da demo e o cardápio (a partir de um arquivo fixo, sem OCR nem Groq). Ele gera a configuração da página com a chave e os tokens de três clientes de teste, que já trazem nome e restrições. Os clientes nascem na primeira entrada pelo widget.
  - O "Entrar como…" fica no cabeçalho da página, e a API não ganha nenhuma rota de login de teste.

## Capabilities

### New Capabilities
- `widget-api`: rotas que o navegador usa para conversar com o assistente de um restaurante (sessão de convidado ou de cliente identificado por token assinado pelo restaurante, que cria ou atualiza o cliente; restrições; mensagens; histórico) e as regras de origem e de CORS que as protegem.
- `chat-widget`: o script embutível (como é instalado, o que mostra, como identifica o cliente e como exibe as respostas com segurança), o container que o serve e a página de demonstração com o seed.
- `admin-auth`: exigência da chave de administração nas rotas do sistema do restaurante e recusa de subir sem os segredos configurados.

### Modified Capabilities
- `restaurant-tenancy`:
  - o cadastro do restaurante passa a gerar as credenciais do widget e a aceitar as origens permitidas;
  - surge a substituição das origens;
  - o cadastro, a consulta e a atualização de clientes pela API saem: os clientes nascem pelo widget, como convidados ou a partir do token do restaurante;
  - a unicidade do `external_id` e o formato das restrições passam a valer para o token e para o convidado.
- `menu-assistant`: o envio de mensagem e a listagem do histórico por `external_id` saem. A conversa acontece só pelas rotas do widget, com as mesmas regras do assistente.
- `backend-container`: a porta publicada em `127.0.0.1` por padrão deixa de depender da falta de autenticação e passa a valer também para o container do widget.

## Impact

- **Backend:**
  - `models/restaurant.py` ganha as colunas do widget;
  - `models/user.py` ganha `is_guest`;
  - novos `schemas`, `controllers`, `routes` e `services` do widget;
  - dependência de chave de administração em todos os routers de `/restaurants`;
  - CORS por prefixo em `/widget`;
  - `core/settings.py` ganha `ADMIN_API_KEY` e `WIDGET_SESSION_SECRET`.
  - O envio de mensagem do widget reaproveita o caso de uso atual (`MessageController`), sem mudar o grafo.
  - Saem as rotas, os controllers e os schemas de clientes e de conversa de `/restaurants` que ficarem sem uso. Os testes delas que continuam valendo migram para os testes do widget.
- **Banco:** colunas novas em `restaurants` e `users`. Como o projeto usa `create_all` sem Alembic, o banco de desenvolvimento precisa ser recriado.
- **API:**
  - as rotas de clientes e de conversa deixam de existir;
  - as rotas de configuração que ficam passam a exigir `X-API-Key`; `/health` continua aberto;
  - testar a conversa pela documentação interativa passa a exigir abrir uma sessão do widget, e o `README` traz um exemplo em `curl`.
- **Dependências:** `pyjwt`, para o token do cliente (JWT HS256, que qualquer backend de restaurante gera com biblioteca pronta) e para a sessão do widget.
- **Novos arquivos fora do backend:**
  - pasta `widget/` com o script, o `Dockerfile` (nginx sem privilégio), a página de demonstração e os testes do script com `node --test`, sem `package.json`;
  - serviço `widget` no `docker-compose.yml`.
- **Configuração e documentação:** `.env.example` e `README.md` ganham as variáveis novas e o roteiro da demo. A configuração gerada pelo seed (`widget/demo/demo-config.js`) fica fora do git.
- **Segurança e privacidade:**
  - As restrições do cliente cadastrado só aparecem para quem tem um token assinado pelo restaurante.
  - O segredo do widget nunca vai ao navegador.
  - Os rótulos e as mensagens de erro não expõem dados do cliente.
- **Riscos aceitos no MVP:**
  - não há limite de requisições (custo de Groq em caso de abuso);
  - cada visitante novo cria um cliente convidado no banco;
  - o segredo do widget fica guardado em texto no banco e não tem rota de troca.
