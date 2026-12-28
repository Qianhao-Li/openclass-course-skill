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
// Studio may classify an unlabelled example such as ~~~\n$x$\n~~~ as display
// math, including the dollar signs. Keep the source message unchanged and
// mark that fence as Markdown code only in the rendering input.
function literalExamples(source) {
  if (!source.includes("$") || !/^(?: {0,3})(?:~~~|```)/m.test(source)) return source;
  const MarkdownIt = requireWeb("markdown-it");
  const lines = source.split("\n");
  for (const token of new MarkdownIt("commonmark").parse(source, {})) {
    if (
      token.type !== "fence" || token.level !== 0 || !token.map ||
      !/^(?:text|txt|plain|plaintext)?$/.test(token.info.trim()) ||
      !token.content.includes("$")
    ) continue;
    const i = token.map[0];
    lines[i] = lines[i].match(/^ */)[0] + token.markup + "md";
  }
  return lines.join("\n");
}
const report = texts.map((s) => {
  const html = web.exports.markdownToChatHtml(literalExamples(s));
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
