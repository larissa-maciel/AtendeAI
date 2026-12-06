# Spec Delta

## Purpose

Define o chat que o restaurante coloca no próprio site com uma tag `<script>`: como ele é instalado e servido, o que mostra ao visitante e ao cliente logado, e como exibe as respostas do assistente com segurança. Inclui a página de demonstração que simula o site de um restaurante.

## ADDED Requirements

### Requirement: Instalação por uma tag script
O widget MUST funcionar em qualquer página HTML com uma única tag `<script>` que aponte para o arquivo do widget e informe a chave pública do restaurante (`data-restaurant-key`) e o endereço da API (`data-api-url`). Nenhum outro código na página MUST ser necessário para o visitante anônimo.

#### Scenario: Página com a tag
- **WHEN** uma página estática inclui a tag do widget com a chave da Cantina da Nonna
- **THEN** um botão de chat aparece no canto inferior direito da página

#### Scenario: Tag sem chave
- **WHEN** a tag não informa `data-restaurant-key`
- **THEN** o widget não aparece e registra um aviso no console do navegador

### Requirement: Visual isolado da página
O estilo do widget MUST NOT alterar a aparência da página que o recebe, e o estilo da página MUST NOT alterar a aparência do widget.

#### Scenario: Página com CSS agressivo
- **WHEN** a página define `button { background: red }` e `* { font-size: 30px }`
- **THEN** os botões e textos do widget mantêm a aparência própria
- **AND** os elementos da página continuam como estavam antes do widget

### Requirement: Abertura do chat
Ao abrir o chat, o widget MUST mostrar o nome do restaurante e uma saudação, abrindo uma sessão de convidado quando não houver sessão guardada. Se a chave for inválida ou a origem não for permitida, o widget MUST mostrar "Assistente indisponível no momento." sem o campo de mensagem.

#### Scenario: Primeira abertura
- **WHEN** o visitante clica no botão pela primeira vez
- **THEN** o chat abre com o nome "Cantina da Nonna" e a saudação

#### Scenario: Origem não permitida
- **WHEN** a página está numa origem fora da lista do restaurante e o visitante abre o chat
- **THEN** o chat mostra "Assistente indisponível no momento." e não oferece o campo de mensagem

### Requirement: Restrições do convidado no chat
Para o convidado, o widget MUST oferecer opções de restrição prontas ("sem glúten", "sem lactose", "vegetariano", "vegano", "alergia a amendoim" e "alergia a frutos do mar") e um campo para escrever outra. Cada mudança MUST ser gravada no backend antes da próxima mensagem ser enviada.

#### Scenario: Convidado marca uma restrição
- **WHEN** o convidado marca "sem lactose" e em seguida pergunta "tem sobremesa?"
- **THEN** a restrição já está gravada quando a mensagem é enviada e a resposta respeita "sem lactose"

#### Scenario: Restrição escrita pelo convidado
- **WHEN** o convidado escreve "alergia a kiwi" no campo de outra restrição e confirma
- **THEN** "alergia a kiwi" aparece entre as restrições dele

### Requirement: Restrições do cliente identificado só para leitura
Para o cliente identificado pelo site, o widget MUST mostrar as restrições do cadastro como informação, indicando que vêm do cadastro no restaurante, sem nenhum controle para alterá-las.

#### Scenario: Ana abre o chat logada
- **WHEN** a página identificou a `cli-ana` e ela abre o chat
- **THEN** o widget mostra "sem lactose" como restrição do cadastro, sem opção de editar

### Requirement: Identificação pelo site
O widget MUST expor `AtendeAI.identify(customerToken)`, que troca a sessão para a do cliente identificado, e `AtendeAI.logout()`, que volta para a sessão de convidado daquele navegador. Se o token for recusado, o widget MUST continuar como convidado e avisar que não foi possível identificar o cliente.

#### Scenario: Visitante entra no site
- **WHEN** o visitante conversou como convidado e a página chama `AtendeAI.identify` com o token da `cli-ana`
- **THEN** o chat passa a mostrar a conversa e as restrições da Ana
- **AND** a conversa do convidado não aparece

#### Scenario: Cliente sai do site
- **WHEN** a página chama `AtendeAI.logout()`
- **THEN** o chat volta a ser do convidado, com a conversa e as restrições dele

#### Scenario: Token recusado
- **WHEN** a página chama `AtendeAI.identify` com um token expirado
- **THEN** o chat continua como convidado e mostra o aviso

### Requirement: Envio da mensagem e espera da resposta
Enquanto a resposta não chega, o widget MUST bloquear um novo envio e mostrar um indicador de digitação. A resposta MUST aparecer inteira quando chegar. Uma falha MUST virar uma mensagem em português no chat, e o visitante MUST poder tentar de novo. O campo MUST limitar a mensagem a 2000 caracteres.

#### Scenario: Resposta do assistente
- **WHEN** o visitante envia "tem risoto?"
- **THEN** o indicador de digitação aparece até a resposta chegar, e a resposta aparece inteira

#### Scenario: Provedor indisponível
- **WHEN** o backend responde `503`
- **THEN** o chat mostra que o assistente está indisponível e permite enviar de novo

#### Scenario: Sem resposta
- **WHEN** o backend não responde em 90 segundos
- **THEN** o widget cancela a espera e mostra que não foi possível obter a resposta

### Requirement: Exibição segura da resposta
O texto das mensagens MUST ser exibido como texto, nunca interpretado como HTML. O widget MUST mostrar `**trecho**` em negrito, linhas que começam com `- ` como itens de lista e as quebras de linha da resposta. Nenhuma outra marcação MUST ser aplicada.

#### Scenario: Resposta com negrito e lista
- **WHEN** a resposta é "Sugestões:\n- **Risoto de cogumelos**\n- Salada verde"
- **THEN** o chat mostra uma lista com dois itens e "Risoto de cogumelos" em negrito, sem asteriscos

#### Scenario: Texto que parece HTML
- **WHEN** uma mensagem contém `<img src=x onerror=alert(1)>`
- **THEN** o texto aparece literalmente e nenhum elemento é criado a partir dele

### Requirement: Conversa mantida ao recarregar a página
O widget MUST guardar no navegador, separadas por restaurante, a sessão e a conversa atual do convidado e as do cliente identificado. Ao recarregar a página, MUST mostrar as trocas mais recentes da conversa guardada. Se a sessão guardada for recusada, MUST descartá-la; no caso do convidado, MUST abrir uma sessão nova.

#### Scenario: Página recarregada
- **WHEN** o convidado trocou 3 mensagens e recarrega a página
- **THEN** ao abrir o chat, as 3 trocas aparecem em ordem

#### Scenario: Sessão expirada
- **WHEN** a sessão guardada do convidado é recusada pelo backend
- **THEN** o widget abre uma sessão de convidado nova e mostra o chat vazio

### Requirement: Nenhum segredo no navegador
O arquivo do widget e a página de demonstração MUST NOT conter a chave de administração, o segredo do widget de nenhum restaurante nem o segredo das sessões. O navegador MUST receber apenas a chave pública, os tokens de sessão e, na demonstração, os tokens dos clientes de teste.

#### Scenario: Arquivos servidos
- **WHEN** os arquivos servidos pelo container do widget são inspecionados
- **THEN** nenhum deles contém `ADMIN_API_KEY`, `WIDGET_SESSION_SECRET` ou um segredo de widget

### Requirement: Container do widget
O `docker compose up` MUST subir também um container que serve o arquivo do widget em `/atendeai-widget.js` e a página de demonstração em `/demo/`, na porta definida por `WIDGET_PORT` (padrão 8030). O processo desse container MUST rodar sem privilégio de administrador.

#### Scenario: Widget no ar
- **WHEN** o ambiente sobe com a configuração padrão
- **THEN** `http://localhost:8030/atendeai-widget.js` devolve o script e `http://localhost:8030/demo/` devolve a página de demonstração

#### Scenario: Usuário do processo
- **WHEN** o usuário do processo do container do widget é consultado
- **THEN** ele não é `root`

### Requirement: Página de demonstração
A página de demonstração MUST simular o site estático de um restaurante e carregar o widget por uma tag `<script>` escrita no próprio HTML, com a chave pública da Cantina da Nonna e o endereço da API, como um restaurante real a colaria. O cabeçalho MUST ter um seletor "Entrar como…" com "Visitante" e os clientes de teste, que chama `AtendeAI.identify` ou `AtendeAI.logout`. Sem a configuração do seed, MUST explicar como gerá-la.

#### Scenario: Tag escrita no HTML
- **WHEN** o HTML da página de demonstração é lido
- **THEN** ele traz a tag do widget com `data-restaurant-key="rk_pub_demo_cantina_da_nonna"` e `data-api-url`, sem depender de script para montá-la

#### Scenario: Entrar como cliente de teste
- **WHEN** a pessoa escolhe "Bruno (alergia a amendoim)" no seletor
- **THEN** o widget passa a atender o `cli-bruno`, com a restrição que veio no token dele
- **AND** na primeira vez, o `cli-bruno` passa a existir no banco

#### Scenario: Demonstração sem seed
- **WHEN** a página é aberta antes de o seed ter gerado a configuração
- **THEN** ela mostra o comando que gera a configuração, em vez de um widget quebrado

### Requirement: Seed da demonstração
O seed MUST criar ou atualizar a Cantina da Nonna, com a chave pública fixa `rk_pub_demo_cantina_da_nonna`, a origem `http://localhost:8030` e o cardápio de um arquivo fixo, sem OCR nem LLM. Ele MUST imprimir a configuração da página com um token de 30 dias, com nome e restrições, para `cli-ana` ("sem lactose"), `cli-bruno` ("alergia a amendoim") e `cli-carla` ("vegetariano"). Rodar de novo MUST NOT duplicar dados.

#### Scenario: Primeira execução
- **WHEN** o seed roda num banco sem a Cantina da Nonna
- **THEN** o restaurante, com a chave `rk_pub_demo_cantina_da_nonna`, e o cardápio pesquisável passam a existir
- **AND** a saída é a configuração da página, com os três tokens, cada um com o nome e as restrições do cliente

#### Scenario: Segunda execução
- **WHEN** o seed roda de novo
- **THEN** continua existindo uma única Cantina da Nonna, com a mesma chave, o mesmo segredo e o mesmo cardápio

#### Scenario: Saída sem segredos
- **WHEN** a saída do seed é inspecionada
- **THEN** ela não contém o segredo do widget nem a chave de administração
