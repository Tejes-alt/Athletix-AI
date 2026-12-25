// Renders the real Markdown component on the server side. No browser or dev server needed.
// Run: node --test tests/markdown.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { build } from "esbuild";
import { rmSync, writeFileSync } from "node:fs";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";

const out = await build({ entryPoints: ["src/components/Markdown.tsx"], bundle: true, write: false, format: "esm", platform: "node", jsx: "automatic",
  external: ["react", "react/jsx-runtime", "react-markdown"] });
const file = new URL("./.markdown.bundle.mjs", import.meta.url);
writeFileSync(file, out.outputFiles[0].text);
const { Markdown } = await import(file.href);
rmSync(file);
const html = (text, props = {}) => renderToStaticMarkup(createElement(Markdown, { text, ...props }));

test("renders headings, emphasis, lists, quotes and code", () => {
  const out = html("# Title\n\n#### Small\n\nPara with **bold**, *italic* and `code`.\n\n- one\n  - nested\n- two\n\n3. third\n\n> quoted\n\n```js\nconst a = 1;\n```");
  for (const part of ["<h3", "Title", "<h4", "<strong>bold</strong>", "<em>italic</em>", "<code", "<ul", "<ol start=\"3\"", "<blockquote", "<pre tabindex=\"0\"", "const a = 1;"]) assert.ok(out.includes(part), part);
  assert.ok(/<li>one\s*<ul/.test(out), "nested list");
  assert.ok(!out.includes("<h1"), "model text cannot create a page heading");
});

const hostile = [
  "<script>window.pwned=1</script>", "<img src=x onerror=alert(1)>", "<iframe src=\"https://evil.example\"></iframe>",
  "<svg onload=alert(1)>", "<a href=\"javascript:alert(1)\">x</a>", "[x](javascript:alert(1))", "[x](data:text/html,<script>alert(1)</script>)",
  "![x](https://evil.example/track.png)", "<javascript:alert(1)>", "<https://evil.example>", "[ref][1]\n\n[1]: javascript:alert(1)",
  "```\"><script>alert(1)</script>\ncode\n```", "<div style=\"background:url(//evil.example)\">d</div>", "<!-- --><form action=//evil.example><input></form>",
];
test("hostile input never becomes live markup", () => {
  for (const text of hostile) for (const inline of [false, true]) {
    const out = html(text, { inline });
    const tags = [...out.matchAll(/<([a-z0-9]+)([^>]*)>/g)];
    for (const [, tag, attributes] of tags) {
      assert.ok(!["script", "img", "iframe", "svg", "a", "form", "input", "style", "object", "embed"].includes(tag), `${tag} from ${text}`);
      assert.ok(!/\s(on\w+|href|src|style|action)=/.test(attributes), `${attributes} from ${text}`);
    }
  }
});
test("raw HTML is shown as text", () => assert.ok(html("<b>hi</b>").includes("&lt;b&gt;hi")));
