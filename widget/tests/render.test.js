const test = require("node:test");
const assert = require("node:assert/strict");

const { parseInline, parseMessage, buildMessageContent } = require("../atendeai-widget.js");

/**
 * Documento falso que registra cada elemento criado, para conferir a montagem sem navegador.
 */
function fakeDocument() {
  const created = [];
  function node(tag) {
    return {
      tag: tag,
      children: [],
      appendChild(child) {
        this.children.push(child);
        return child;
      },
    };
  }
  return {
    created: created,
    createElement(tag) {
      created.push(tag);
      return node(tag);
    },
    createTextNode(text) {
      return { text: text };
    },
    createDocumentFragment() {
      return node("#fragment");
    },
  };
}

/**
 * Junta todo o texto de uma árvore montada pelo documento falso.
 */
function textOf(node) {
  if (node.text !== undefined) {
    return node.text;
  }
  return node.children.map(textOf).join("");
}

test("resposta com negrito e lista", () => {
  const blocks = parseMessage("Sugestões:\n- **Risoto de cogumelos**\n- Salada verde");

  assert.deepEqual(blocks, [
    { type: "paragraph", lines: [[{ text: "Sugestões:", bold: false }]] },
    {
      type: "list",
      items: [[{ text: "Risoto de cogumelos", bold: true }], [{ text: "Salada verde", bold: false }]],
    },
  ]);
});

test("quebras de linha ficam no parágrafo e linha em branco separa parágrafos", () => {
  const blocks = parseMessage("Linha um\nLinha dois\n\nOutro parágrafo");

  assert.equal(blocks.length, 2);
  assert.equal(blocks[0].lines.length, 2);
  assert.equal(blocks[1].lines[0][0].text, "Outro parágrafo");
});

test("negrito no meio do texto", () => {
  assert.deepEqual(parseInline("Experimente o **Risoto** hoje"), [
    { text: "Experimente o ", bold: false },
    { text: "Risoto", bold: true },
    { text: " hoje", bold: false },
  ]);
});

test("asteriscos sem fechamento continuam como texto", () => {
  assert.deepEqual(parseInline("preço **especial hoje"), [{ text: "preço **especial hoje", bold: false }]);
  assert.deepEqual(parseInline("****"), [{ text: "****", bold: false }]);
});

test("texto que parece HTML é mostrado literalmente, sem criar elementos", () => {
  const doc = fakeDocument();
  const text = "<img src=x onerror=alert(1)> e <script>alert(2)</script>";

  const fragment = buildMessageContent(doc, parseMessage(text));

  assert.equal(textOf(fragment), text);
  assert.deepEqual(doc.created, ["p"]);
});

test("a montagem usa só elementos fixos", () => {
  const doc = fakeDocument();

  buildMessageContent(doc, parseMessage("Opções:\n- **A**\n- B\n\nLinha 1\nLinha 2"));

  assert.deepEqual([...new Set(doc.created)].sort(), ["br", "li", "p", "strong", "ul"]);
});
