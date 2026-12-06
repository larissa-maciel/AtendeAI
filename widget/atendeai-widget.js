(function () {
  "use strict";

  const MAX_MESSAGE_LENGTH = 2000;
  const MAX_RESTRICTIONS = 20;
  const MAX_RESTRICTION_LENGTH = 100;
  const RESPONSE_TIMEOUT_MS = 90000;
  const HISTORY_PAGE_SIZE = 20;
  const RESTRICTION_OPTIONS = [
    "sem glúten",
    "sem lactose",
    "vegetariano",
    "vegano",
    "alergia a amendoim",
    "alergia a frutos do mar",
  ];
  const TEXT = {
    unavailable: "Assistente indisponível no momento.",
    providerDown: "O assistente está indisponível agora. Tente de novo em instantes.",
    timeout: "Não foi possível obter a resposta. Tente de novo.",
    network: "Não foi possível falar com o assistente. Confira a conexão e tente de novo.",
    invalidMessage: "Não foi possível enviar esta mensagem. Revise o texto e tente de novo.",
    sessionRenewed: "Sua sessão expirou e uma nova foi aberta. A conversa recomeça daqui.",
    identifyFailed: "Não foi possível identificar o cliente. Você continua como visitante.",
    restrictionsFailed: "Não foi possível salvar as restrições. Tente de novo.",
    typing: "Digitando",
    placeholder: "Escreva sua mensagem",
    send: "Enviar",
    open: "Abrir o chat do restaurante",
    close: "Fechar o chat",
    guestRestrictions: "Suas restrições",
    otherRestriction: "Outra restrição",
    add: "Adicionar",
    registryRestrictions: "Restrições do seu cadastro",
    registryNote: "Vêm do seu cadastro no restaurante.",
    noRestrictions: "Nenhuma",
    subtitle: "Assistente do cardápio",
  };

  /**
   * Divide uma linha em trechos de texto simples e de negrito.
   *
   * Só `**trecho**` fechado na mesma linha vira negrito; um `**` sem par,
   * ou vazio, fica como texto. Nenhuma outra marcação é interpretada.
   */
  function parseInline(line) {
    const spans = [];
    let rest = line;
    while (rest.length > 0) {
      const start = rest.indexOf("**");
      const end = start === -1 ? -1 : rest.indexOf("**", start + 2);
      if (start === -1 || end === -1) {
        spans.push({ text: rest, bold: false });
        break;
      }
      if (end === start + 2) {
        spans.push({ text: rest.slice(0, end + 2), bold: false });
        rest = rest.slice(end + 2);
        continue;
      }
      if (start > 0) {
        spans.push({ text: rest.slice(0, start), bold: false });
      }
      spans.push({ text: rest.slice(start + 2, end), bold: true });
      rest = rest.slice(end + 2);
    }
    return spans.reduce(function (merged, span) {
      const last = merged[merged.length - 1];
      if (last && !last.bold && !span.bold) {
        last.text += span.text;
      } else {
        merged.push({ text: span.text, bold: span.bold });
      }
      return merged;
    }, []);
  }

  /**
   * Transforma o texto de uma mensagem em blocos: parágrafos, com as quebras
   * de linha preservadas, e listas, feitas das linhas que começam com `- `.
   *
   * É uma função pura, sem DOM: o resultado diz o que mostrar, e quem monta
   * os nós usa só texto e elementos fixos. Assim, nada do texto do modelo
   * vira HTML.
   */
  function parseMessage(text) {
    const blocks = [];
    let paragraph = null;
    let list = null;
    String(text).split(/\r\n|\r|\n/).forEach(function (rawLine) {
      const line = rawLine.replace(/\s+$/, "");
      const item = /^\s*- (.*)$/.exec(line);
      if (item) {
        paragraph = null;
        if (!list) {
          list = { type: "list", items: [] };
          blocks.push(list);
        }
        list.items.push(parseInline(item[1]));
        return;
      }
      list = null;
      if (line.trim() === "") {
        paragraph = null;
        return;
      }
      if (!paragraph) {
        paragraph = { type: "paragraph", lines: [] };
        blocks.push(paragraph);
      }
      paragraph.lines.push(parseInline(line));
    });
    return blocks;
  }

  /**
   * Acrescenta os trechos de uma linha ao elemento, como nós de texto ou `strong`.
   */
  function appendSpans(doc, parent, spans) {
    spans.forEach(function (span) {
      if (span.bold) {
        const strong = doc.createElement("strong");
        strong.appendChild(doc.createTextNode(span.text));
        parent.appendChild(strong);
      } else {
        parent.appendChild(doc.createTextNode(span.text));
      }
    });
  }

  /**
   * Monta os nós de uma mensagem a partir dos blocos, só com `p`, `br`, `ul`,
   * `li` e `strong` e nós de texto: nunca com `innerHTML`.
   */
  function buildMessageContent(doc, blocks) {
    const fragment = doc.createDocumentFragment();
    blocks.forEach(function (block) {
      if (block.type === "list") {
        const list = doc.createElement("ul");
        block.items.forEach(function (spans) {
          const item = doc.createElement("li");
          appendSpans(doc, item, spans);
          list.appendChild(item);
        });
        fragment.appendChild(list);
        return;
      }
      const paragraph = doc.createElement("p");
      block.lines.forEach(function (spans, index) {
        if (index > 0) {
          paragraph.appendChild(doc.createElement("br"));
        }
        appendSpans(doc, paragraph, spans);
      });
      fragment.appendChild(paragraph);
    });
    return fragment;
  }

  const api = { parseInline: parseInline, parseMessage: parseMessage, buildMessageContent: buildMessageContent };
  if (typeof module === "object" && module.exports) {
    module.exports = api;
    return;
  }

  const STYLES = [
    ".root{all:initial;font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;font-size:14px;line-height:1.45;color:#1f2933}",
    ".root *{box-sizing:border-box;font:inherit;color:inherit;margin:0;padding:0;border:0;background:none;text-transform:none;letter-spacing:normal}",
    ".launcher{position:fixed;right:24px;bottom:24px;width:60px;height:60px;border-radius:50%;background:#1f6f50;color:#fff;cursor:pointer;box-shadow:0 6px 18px rgba(0,0,0,.25);display:flex;align-items:center;justify-content:center;font-size:26px;z-index:2147483000}",
    ".launcher:focus-visible,.panel button:focus-visible,.panel textarea:focus-visible,.panel input:focus-visible{outline:2px solid #f4b740;outline-offset:2px}",
    ".panel{position:fixed;right:24px;bottom:96px;width:370px;max-width:calc(100vw - 32px);height:560px;max-height:calc(100vh - 120px);background:#fff;border-radius:16px;box-shadow:0 12px 40px rgba(0,0,0,.25);display:flex;flex-direction:column;overflow:hidden;z-index:2147483000}",
    ".panel[hidden]{display:none}",
    ".header{background:#1f6f50;color:#fff;padding:14px 16px;display:flex;align-items:center;gap:12px}",
    ".title{font-weight:700;font-size:16px}",
    ".subtitle{font-size:12px;opacity:.85}",
    ".close{margin-left:auto;color:#fff;font-size:22px;cursor:pointer;line-height:1;padding:4px}",
    ".restrictions{padding:10px 14px;border-bottom:1px solid #e4e7eb;background:#f7f9f8}",
    ".section-title{font-size:12px;font-weight:700;color:#52606d;margin-bottom:6px}",
    ".chips{display:flex;flex-wrap:wrap;gap:6px}",
    ".chip{border:1px solid #9fb3c8;border-radius:999px;padding:3px 10px;font-size:12px;cursor:pointer;background:#fff}",
    ".chip[aria-pressed=true]{background:#1f6f50;border-color:#1f6f50;color:#fff}",
    ".other{display:flex;gap:6px;margin-top:8px}",
    ".other input{flex:1;border:1px solid #cbd2d9;border-radius:8px;padding:5px 8px;font-size:12px;background:#fff}",
    ".other button{border-radius:8px;padding:5px 10px;font-size:12px;background:#e4e7eb;cursor:pointer}",
    ".readonly{font-size:13px}",
    ".note{font-size:11px;color:#52606d;margin-top:4px}",
    ".messages{flex:1;overflow-y:auto;padding:14px;display:flex;flex-direction:column;gap:10px}",
    ".bubble{max-width:85%;padding:9px 12px;border-radius:14px;white-space:pre-wrap;word-wrap:break-word}",
    ".bubble p+p,.bubble p+ul,.bubble ul+p{margin-top:8px}",
    ".bubble ul{padding-left:18px;list-style:disc}",
    ".bubble strong{font-weight:700}",
    ".assistant{align-self:flex-start;background:#eef2f0;white-space:normal}",
    ".user{align-self:flex-end;background:#1f6f50;color:#fff}",
    ".error{align-self:center;background:#fdecea;color:#8a1c1c;font-size:13px}",
    ".typing{padding:0 14px 8px;font-size:12px;color:#52606d}",
    ".typing[hidden]{display:none}",
    ".notice{margin:0 14px 8px;padding:6px 10px;border-radius:8px;background:#fff4dc;font-size:12px}",
    ".notice[hidden]{display:none}",
    ".form{display:flex;gap:8px;padding:10px 12px;border-top:1px solid #e4e7eb}",
    ".form[hidden]{display:none}",
    ".form textarea{flex:1;resize:none;height:44px;border:1px solid #cbd2d9;border-radius:10px;padding:8px 10px;background:#fff}",
    ".form button{background:#1f6f50;color:#fff;border-radius:10px;padding:0 14px;cursor:pointer;font-weight:600}",
    ".form button:disabled,.form textarea:disabled{opacity:.6;cursor:not-allowed}",
    ".unavailable{margin:auto;padding:24px;text-align:center;color:#52606d}",
  ].join("");

  /**
   * Cria um elemento com classe, texto e atributos, sem nunca interpretar HTML.
   */
  function element(tag, options) {
    const node = document.createElement(tag);
    const settings = options || {};
    if (settings.className) {
      node.className = settings.className;
    }
    if (settings.text !== undefined) {
      node.textContent = settings.text;
    }
    Object.keys(settings.attributes || {}).forEach(function (name) {
      node.setAttribute(name, settings.attributes[name]);
    });
    return node;
  }

  /**
   * Lê a configuração da própria tag `<script>`: a chave pública do restaurante e o endereço da API.
   */
  function readConfig(script) {
    const dataset = (script && script.dataset) || {};
    const restaurantKey = (dataset.restaurantKey || "").trim();
    const apiUrl = (dataset.apiUrl || "").trim().replace(/\/+$/, "");
    if (!restaurantKey) {
      console.warn("[AtendeAI] A tag do widget não informa data-restaurant-key: o chat não será exibido.");
      return null;
    }
    if (!apiUrl) {
      console.warn("[AtendeAI] A tag do widget não informa data-api-url: o chat não será exibido.");
      return null;
    }
    return { restaurantKey: restaurantKey, apiUrl: apiUrl };
  }

  /**
   * Guarda, por restaurante, as duas vagas do widget no `localStorage`: a do
   * convidado e a do cliente identificado, cada uma com a sessão e a conversa.
   */
  function createSlots(restaurantKey) {
    function key(slot) {
      return "atendeai:" + restaurantKey + ":" + slot;
    }
    return {
      read: function (slot) {
        try {
          const value = JSON.parse(window.localStorage.getItem(key(slot)) || "null");
          return value && typeof value.sessionToken === "string" ? value : null;
        } catch (error) {
          return null;
        }
      },
      write: function (slot, value) {
        try {
          window.localStorage.setItem(key(slot), JSON.stringify(value));
        } catch (error) {
          return;
        }
      },
      remove: function (slot) {
        try {
          window.localStorage.removeItem(key(slot));
        } catch (error) {
          return;
        }
      },
    };
  }

  /**
   * Chama a API do widget e devolve `{ ok, status, data }`, sem lançar erro.
   *
   * A sessão vai em `Authorization: Bearer`; o `Origin` é posto pelo próprio
   * navegador. Sem resposta em 90 segundos, a chamada é cancelada e o status
   * vira `timeout`; sem rede, `network`. Nenhum cookie é enviado.
   */
  async function callApi(apiUrl, method, path, options) {
    const settings = options || {};
    const controller = new AbortController();
    const timer = setTimeout(function () {
      controller.abort();
    }, RESPONSE_TIMEOUT_MS);
    const headers = {};
    if (settings.body !== undefined) {
      headers["Content-Type"] = "application/json";
    }
    if (settings.session) {
      headers.Authorization = "Bearer " + settings.session;
    }
    try {
      const response = await fetch(apiUrl + path, {
        method: method,
        headers: headers,
        body: settings.body === undefined ? undefined : JSON.stringify(settings.body),
        signal: controller.signal,
        credentials: "omit",
        mode: "cors",
      });
      const data = await response.json().catch(function () {
        return null;
      });
      return { ok: response.ok, status: response.status, data: data };
    } catch (error) {
      return { ok: false, status: error && error.name === "AbortError" ? "timeout" : "network", data: null };
    } finally {
      clearTimeout(timer);
    }
  }

  /**
   * Cria o widget dentro de um Shadow DOM: o CSS da página não entra nele, e o dele não vaza para a página.
   *
   * O widget guarda duas vagas por restaurante (convidado e cliente
   * identificado). Ele começa como convidado; a página do restaurante chama
   * `identify` com o token do cliente logado e `logout` quando ele sai.
   */
  function createWidget(config) {
    const slots = createSlots(config.restaurantKey);
    const state = {
      slot: "guest",
      session: null,
      conversationId: null,
      profile: null,
      unavailable: false,
      busy: false,
      ready: null,
      restrictionsSaving: Promise.resolve(),
    };

    const host = document.createElement("atendeai-widget");
    host.style.setProperty("all", "initial", "important");
    const shadow = host.attachShadow({ mode: "open" });
    const style = element("style", { text: STYLES });
    const root = element("div", { className: "root" });
    const launcher = element("button", {
      className: "launcher",
      text: "💬",
      attributes: { type: "button", "aria-label": TEXT.open, "aria-expanded": "false" },
    });
    const panel = element("section", { className: "panel", attributes: { "aria-label": TEXT.subtitle } });
    panel.hidden = true;
    const header = element("div", { className: "header" });
    const titles = element("div");
    const title = element("div", { className: "title", text: TEXT.subtitle });
    const subtitle = element("div", { className: "subtitle", text: TEXT.subtitle });
    const close = element("button", { className: "close", text: "×", attributes: { type: "button", "aria-label": TEXT.close } });
    const restrictions = element("div", { className: "restrictions" });
    const messages = element("div", { className: "messages", attributes: { "aria-live": "polite" } });
    const typing = element("div", { className: "typing", text: TEXT.typing + "…" });
    typing.hidden = true;
    const notice = element("div", { className: "notice", attributes: { role: "status" } });
    notice.hidden = true;
    const form = element("form", { className: "form" });
    const input = element("textarea", {
      attributes: { maxlength: String(MAX_MESSAGE_LENGTH), placeholder: TEXT.placeholder, "aria-label": TEXT.placeholder },
    });
    const send = element("button", { text: TEXT.send, attributes: { type: "submit" } });

    titles.append(title, subtitle);
    header.append(titles, close);
    form.append(input, send);
    panel.append(header, restrictions, messages, typing, notice, form);
    root.append(launcher, panel);
    shadow.append(style, root);
    document.body.appendChild(host);

    /**
     * Mostra um aviso curto acima do campo de mensagem; texto vazio esconde o aviso.
     */
    function showNotice(text) {
      notice.textContent = text || "";
      notice.hidden = !text;
    }

    /**
     * Bloqueia ou libera o envio enquanto a resposta não chega, com o indicador de digitação.
     */
    function setBusy(busy) {
      state.busy = busy;
      input.disabled = busy;
      send.disabled = busy;
      typing.hidden = !busy;
    }

    /**
     * Acrescenta uma mensagem à conversa. As do assistente passam pela renderização segura de negrito e listas.
     */
    function appendMessage(role, text) {
      const bubble = element("div", { className: "bubble " + role });
      if (role === "assistant") {
        bubble.appendChild(buildMessageContent(document, parseMessage(text)));
      } else {
        bubble.textContent = text;
      }
      messages.appendChild(bubble);
      messages.scrollTop = messages.scrollHeight;
    }

    /**
     * Saudação inicial, que não é gravada: só abre a conversa na tela.
     */
    function greet() {
      const name = state.profile ? state.profile.restaurant_name : "";
      const user = state.profile && !state.profile.user.is_guest ? ", " + state.profile.user.name : "";
      appendMessage("assistant", "Olá" + user + "! Sou o assistente virtual do restaurante " + name + ". Me conte o que você procura e eu indico pratos do cardápio.");
    }

    /**
     * Mostra "Assistente indisponível no momento." no lugar da conversa, sem o campo de mensagem.
     */
    function renderUnavailable() {
      state.unavailable = true;
      restrictions.replaceChildren();
      restrictions.hidden = true;
      form.hidden = true;
      typing.hidden = true;
      showNotice("");
      messages.replaceChildren(element("p", { className: "unavailable", text: TEXT.unavailable }));
    }

    /**
     * Desenha as restrições: botões e campo livre para o convidado; só leitura para o cliente identificado.
     */
    function renderRestrictions() {
      restrictions.replaceChildren();
      restrictions.hidden = !state.profile;
      if (!state.profile) {
        return;
      }
      const user = state.profile.user;
      if (!user.is_guest) {
        restrictions.append(
          element("div", { className: "section-title", text: TEXT.registryRestrictions }),
          element("div", { className: "readonly", text: user.restrictions.length ? user.restrictions.join(", ") : TEXT.noRestrictions }),
          element("div", { className: "note", text: TEXT.registryNote }),
        );
        return;
      }
      const chips = element("div", { className: "chips" });
      const current = user.restrictions;
      const known = RESTRICTION_OPTIONS.concat(current.filter(function (item) {
        return !RESTRICTION_OPTIONS.some(function (option) {
          return option.toLowerCase() === item.toLowerCase();
        });
      }));
      known.forEach(function (option) {
        const selected = current.some(function (item) {
          return item.toLowerCase() === option.toLowerCase();
        });
        const chip = element("button", {
          className: "chip",
          text: option,
          attributes: { type: "button", "aria-pressed": String(selected) },
        });
        chip.addEventListener("click", function () {
          const next = selected
            ? current.filter(function (item) {
                return item.toLowerCase() !== option.toLowerCase();
              })
            : current.concat([option]);
          saveRestrictions(next);
        });
        chips.appendChild(chip);
      });
      const other = element("form", { className: "other" });
      const otherInput = element("input", {
        attributes: { maxlength: String(MAX_RESTRICTION_LENGTH), placeholder: TEXT.otherRestriction, "aria-label": TEXT.otherRestriction },
      });
      const add = element("button", { text: TEXT.add, attributes: { type: "submit" } });
      add.disabled = current.length >= MAX_RESTRICTIONS;
      other.append(otherInput, add);
      other.addEventListener("submit", function (event) {
        event.preventDefault();
        const value = otherInput.value.trim();
        if (value) {
          saveRestrictions(current.concat([value]));
        }
      });
      restrictions.append(element("div", { className: "section-title", text: TEXT.guestRestrictions }), chips, other);
    }

    /**
     * Grava a lista inteira de restrições do convidado. A próxima mensagem só sai depois desta gravação.
     */
    function saveRestrictions(next) {
      const saving = state.restrictionsSaving.then(async function () {
        const result = await callApi(config.apiUrl, "PUT", "/widget/me/restrictions", {
          session: state.session,
          body: { restrictions: next },
        });
        if (result.ok) {
          state.profile = result.data;
          showNotice("");
        } else if (result.status === 401) {
          await renewGuest();
        } else {
          showNotice(TEXT.restrictionsFailed);
        }
        renderRestrictions();
      });
      state.restrictionsSaving = saving.catch(function () {
        return undefined;
      });
      return saving;
    }

    /**
     * Ativa uma vaga: guarda a sessão, desenha as restrições e recupera as trocas mais recentes da conversa guardada.
     */
    async function activate(slot, session, conversationId, profile) {
      state.slot = slot;
      state.session = session;
      state.conversationId = conversationId || null;
      state.profile = profile;
      slots.write(slot, { sessionToken: session, conversationId: state.conversationId });
      title.textContent = profile.restaurant_name;
      messages.replaceChildren();
      renderRestrictions();
      greet();
      await restoreHistory();
    }

    /**
     * Busca as trocas mais recentes da conversa guardada (até 20), em ordem cronológica.
     *
     * A API pagina do começo para o fim; a primeira chamada descobre o total
     * e as seguintes pegam o fim da conversa. Uma conversa que não é do
     * cliente da sessão responde `404` e é esquecida.
     */
    async function restoreHistory() {
      if (!state.conversationId) {
        return;
      }
      const path = "/widget/conversations/" + encodeURIComponent(state.conversationId) + "/messages";
      const first = await callApi(config.apiUrl, "GET", path + "?page=1&page_size=" + HISTORY_PAGE_SIZE, { session: state.session });
      if (!first.ok) {
        forgetConversation();
        return;
      }
      let items = first.data.items;
      const lastPage = Math.ceil(first.data.total / HISTORY_PAGE_SIZE);
      if (lastPage > 1) {
        const last = await callApi(config.apiUrl, "GET", path + "?page=" + lastPage + "&page_size=" + HISTORY_PAGE_SIZE, { session: state.session });
        const previous = await callApi(config.apiUrl, "GET", path + "?page=" + (lastPage - 1) + "&page_size=" + HISTORY_PAGE_SIZE, { session: state.session });
        if (last.ok && previous.ok) {
          items = previous.data.items.concat(last.data.items).slice(-HISTORY_PAGE_SIZE);
        }
      }
      items.forEach(function (exchange) {
        appendMessage("user", exchange.user_message);
        appendMessage("assistant", exchange.ai_message);
      });
    }

    /**
     * Esquece a conversa guardada da vaga atual, que passa a começar uma conversa nova.
     */
    function forgetConversation() {
      state.conversationId = null;
      slots.write(state.slot, { sessionToken: state.session, conversationId: null });
    }

    /**
     * Abre uma sessão de convidado nova. Chave ou origem recusadas deixam o widget indisponível.
     */
    async function openGuestSession() {
      const result = await callApi(config.apiUrl, "POST", "/widget/sessions", { body: { restaurant_key: config.restaurantKey } });
      if (!result.ok) {
        if (result.status === 401 || result.status === 403) {
          renderUnavailable();
        } else {
          showNotice(TEXT.network);
        }
        return false;
      }
      await activate("guest", result.data.session_token, null, result.data);
      return true;
    }

    /**
     * Descarta a sessão de convidado recusada e abre outra, com o chat vazio.
     */
    async function renewGuest() {
      slots.remove("guest");
      const opened = await openGuestSession();
      if (opened) {
        showNotice(TEXT.sessionRenewed);
      }
    }

    /**
     * Volta para a vaga do convidado: retoma a sessão guardada ou abre uma nova.
     */
    async function useGuest() {
      const saved = slots.read("guest");
      if (!saved) {
        return openGuestSession();
      }
      const result = await callApi(config.apiUrl, "GET", "/widget/me", { session: saved.sessionToken });
      if (result.ok) {
        await activate("guest", saved.sessionToken, saved.conversationId, result.data);
        return true;
      }
      if (result.status === 403) {
        renderUnavailable();
        return false;
      }
      slots.remove("guest");
      return openGuestSession();
    }

    /**
     * Garante que o widget tem uma sessão: na primeira abertura, retoma ou cria a do convidado.
     */
    function ensureReady() {
      if (!state.ready) {
        state.ready = useGuest();
      }
      return state.ready;
    }

    /**
     * Envia a mensagem do campo, depois de gravadas as restrições pendentes, e mostra a resposta inteira.
     *
     * Em caso de falha, o texto fica no campo para o visitante tentar de novo.
     */
    async function sendMessage() {
      const content = input.value.trim();
      if (!content || state.busy || state.unavailable) {
        return;
      }
      await ensureReady();
      if (state.unavailable) {
        return;
      }
      setBusy(true);
      showNotice("");
      await state.restrictionsSaving;
      appendMessage("user", content);
      const body = { content: content };
      if (state.conversationId) {
        body.conversation_id = state.conversationId;
      }
      const result = await callApi(config.apiUrl, "POST", "/widget/messages", { session: state.session, body: body });
      setBusy(false);
      if (result.ok) {
        input.value = "";
        state.conversationId = result.data.conversation_id;
        slots.write(state.slot, { sessionToken: state.session, conversationId: state.conversationId });
        appendMessage("assistant", result.data.ai_message);
        input.focus();
        return;
      }
      messages.removeChild(messages.lastChild);
      if (result.status === 401) {
        if (state.slot === "customer") {
          slots.remove("customer");
          await useGuest();
          showNotice(TEXT.identifyFailed);
        } else {
          await renewGuest();
        }
        return;
      }
      if (result.status === 403) {
        renderUnavailable();
        return;
      }
      if (result.status === 404) {
        forgetConversation();
      }
      appendMessage("error", errorText(result.status));
    }

    /**
     * Texto em português para cada falha do envio.
     */
    function errorText(status) {
      if (status === 503) {
        return TEXT.providerDown;
      }
      if (status === "timeout") {
        return TEXT.timeout;
      }
      if (status === "network") {
        return TEXT.network;
      }
      return TEXT.invalidMessage;
    }

    /**
     * Abre ou fecha o painel; na primeira abertura, prepara a sessão.
     */
    function toggle(open) {
      panel.hidden = !open;
      launcher.setAttribute("aria-expanded", String(open));
      if (open) {
        ensureReady().then(function () {
          if (!state.unavailable) {
            input.focus();
          }
        });
      }
    }

    launcher.addEventListener("click", function () {
      toggle(panel.hidden);
    });
    close.addEventListener("click", function () {
      toggle(false);
    });
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      sendMessage();
    });
    input.addEventListener("keydown", function (event) {
      if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        sendMessage();
      }
    });

    return {
      /**
       * Troca o widget para o cliente logado no site, com o token assinado pelo restaurante.
       *
       * Vai direto para a sessão do cliente, sem criar um convidado antes. Só
       * com o token recusado o widget usa o convidado deste navegador, e avisa.
       * A conversa guardada da vaga de cliente só reaparece se for deste
       * cliente: a de outro responde `404` e é esquecida.
       */
      identify: function (customerToken) {
        const previous = state.ready || Promise.resolve();
        const attempt = previous.then(async function () {
          if (state.unavailable) {
            return false;
          }
          const result = await callApi(config.apiUrl, "POST", "/widget/sessions", {
            body: { restaurant_key: config.restaurantKey, customer_token: String(customerToken || "") },
          });
          if (result.ok) {
            const saved = slots.read("customer");
            await activate("customer", result.data.session_token, saved ? saved.conversationId : null, result.data);
            return true;
          }
          if (result.status === 403) {
            renderUnavailable();
            return false;
          }
          if (!state.session || state.slot === "customer") {
            slots.remove("customer");
            await useGuest();
          }
          showNotice(TEXT.identifyFailed);
          return false;
        });
        state.ready = attempt;
        return attempt;
      },
      /**
       * Volta para o convidado deste navegador, esquecendo a sessão do cliente que saiu do site.
       */
      logout: function () {
        slots.remove("customer");
        if (state.slot !== "customer") {
          return Promise.resolve();
        }
        state.ready = useGuest();
        return state.ready;
      },
    };
  }

  /**
   * Lê a configuração da tag e cria o widget uma única vez, expondo `window.AtendeAI`.
   */
  function boot() {
    if (window.AtendeAI) {
      return;
    }
    const config = readConfig(document.currentScript);
    if (!config) {
      return;
    }
    const start = function () {
      window.AtendeAI = createWidget(config);
      window.dispatchEvent(new Event("atendeai:ready"));
    };
    if (document.body) {
      start();
    } else {
      document.addEventListener("DOMContentLoaded", start);
    }
  }

  boot();
})();
