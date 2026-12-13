/* Check visible labels and grade actual attempts in the restored course's offline viewer. */
const { createRequire } = require("node:module");
const { resolve } = require("node:path");
const assert = require("node:assert/strict");
const { chromium } = createRequire(resolve("package.json"))("playwright");
const { pageHTML, quiz, labels, narrow } = JSON.parse(
  require("node:fs").readFileSync(0, "utf8"),
);

async function test(browser, width) {
  const context = await browser.newContext({
    offline: true,
    viewport: { width, height: 760 },
  });
  try {
    const page = await context.newPage();
    page.setDefaultTimeout(6000);
    const url = "https://class-preview.invalid/";
    await context.route("**/*", (route) => {
      const r = route.request();
      if (
        r.url() === url &&
        r.isNavigationRequest() &&
        r.frame() === page.mainFrame()
      )
        return route.fulfill({
          contentType: "text/html",
          body: '<body style="margin:0"><iframe style="width:100%;height:740px;border:none" sandbox="allow-scripts"></iframe></body>',
        });
      return route.abort();
    });
    await page.goto(url);
    await page.locator("iframe").evaluate((f, content) => {
      f.srcdoc = content;
    }, pageHTML);
    const root = page.frameLocator("iframe").locator("#board-component");
    await root.waitFor();
    await root.evaluate(async (el) => {
      await document.fonts.ready;
      for (let i = 0; i < 150; i++) {
        if (
          window.__OC_READY__ &&
          el.children.length &&
          el.getBoundingClientRect().height > 20
        )
          return;
        await new Promise((resolve) => setTimeout(resolve, 50));
      }
      throw Error("OpenClass viewer did not render");
    });
    const state = await root.evaluate((el) => ({
      overflow: el.scrollWidth > innerWidth + 2,
      graphics: Array.from(
        el.querySelectorAll("svg path,svg rect,svg circle,canvas"),
      ).filter((n) => {
        const b = n.getBoundingClientRect();
        return b.width > 0 && b.height > 0;
      }).length,
      visible: Array.from(el.querySelectorAll("svg text"))
        .filter((n) => {
          const b = n.getBoundingClientRect(),
            s = getComputedStyle(n);
          return (
            b.width > 0 &&
            b.height > 0 &&
            b.left >= -2 &&
            b.right <= innerWidth + 2 &&
            s.visibility !== "hidden" &&
            s.opacity !== "0"
          );
        })
        .map((n) => n.textContent.trim()),
    }));
    const out = { width, ...state };
    for (const label of labels)
      assert(
        state.visible.includes(label),
        width + "px 缺少指定可见标签 " + label,
      );
    if (quiz) {
      const sets = root.locator("fieldset"),
        actions = root.locator(".oc-activity-actions button");
      assert.equal(await sets.count(), quiz.length);
      out.attempts = [];
      for (const pass of [false, true]) {
        for (const [i, q] of quiz.entries()) {
          const j = pass ? q.answer : (q.answer + 1) % q.choices.length;
          await sets
            .nth(i)
            .locator('input[type="radio"]')
            .nth(j)
            .check({ force: true });
        }
        await actions.first().click();
        const score = await root
          .locator(".oc-activity-actions output")
          .innerText();
        assert(
          score.endsWith((pass ? quiz.length : 0) + " / " + quiz.length),
          "Incorrect grade " + score,
        );
        const feedback = await root.locator(".oc-explanation").allInnerTexts();
        assert.equal(feedback.length, quiz.length);
        feedback.forEach((v, i) =>
          assert(
            v.includes(pass ? "✓" : "✗") &&
              (pass || /正确答案是|correct answer is|bonne réponse est/.test(v)) &&
              v.replace(/\s/g, "").includes(quiz[i].choices[quiz[i].answer].replace(/\s/g, "")) &&
              v
                .replace(/\s/g, "")
                .includes(quiz[i].explanation.replace(/\s/g, "")),
          ),
        );
        out.attempts.push({ score, feedback });
        await actions.nth(1).click();
        assert.equal(await root.locator("input:checked").count(), 0);
      }
    }
    return out;
  } finally {
    await context.close();
  }
}
(async () => {
  const browser = await chromium.launch(
    process.env.OPENCLASS_TEST_CHROME_CHANNEL === "chrome"
      ? { channel: "chrome" }
      : {},
  );
  try {
    const viewports = [];
    for (const width of narrow ? [740, 360] : [740])
      viewports.push(await test(browser, width));
    process.stdout.write(JSON.stringify({ viewports }));
  } finally {
    await browser.close();
  }
})().catch((e) => {
  process.stderr.write(e.message);
  process.exitCode = 1;
});
