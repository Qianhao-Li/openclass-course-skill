/* Run the selected OpenClass Web chat renderer on every question and answer. */
const fs = require("node:fs");
const path = require("node:path");
const Module = require("node:module");
const requireWeb = Module.createRequire(path.resolve("apps/web/package.json"));
const { buildSync } = requireWeb("esbuild");
const { decodeHTML } = requireWeb("entities");
const result = buildSync({
  entryPoints: ["packages/studio-ui/src/lib/markdown.ts"],
  bundle: true,
  platform: "node",
  format: "cjs",
  write: false,
  target: "node20",
});
const web = new Module(path.resolve("apps/web/markdown.cjs"));
web._compile(result.outputFiles[0].text, web.id);
const texts = JSON.parse(fs.readFileSync(0, "utf8"));
const report = texts.map((s) => {
  const html = web.exports.markdownToChatHtml(s);
  if (/class="katex-error"/.test(html)) throw new Error("KaTeX failed in chat");
  const formulas = Array.from(
    html.matchAll(
      /<annotation encoding="application\/x-tex">([\s\S]*?)<\/annotation>/g,
    ),
    (m) => decodeHTML(m[1]).replace(/\\text\{[。；;.,]+\}$/, ""),
  );
  const plain = decodeHTML(
    html
      .replace(/<(code|pre)\b[^>]*>[\s\S]*?<\/\1>/gi, "")
      .replace(/<span class="katex">[\s\S]*?<\/math>/g, "")
      .replace(/<[^>]+>/g, ""),
  );
  return { html, formulas, plain };
});
process.stdout.write(JSON.stringify(report));
