/* Check labels, chart interactions and quiz attempts in the restored offline viewer. */
const { createRequire } = require("node:module");
const { resolve } = require("node:path");
const assert = require("node:assert/strict");
const { chromium } = createRequire(resolve("package.json"))("playwright");
const { pageHTML, quiz, parameter, labels, narrow, chart_checks: checks = [] } = JSON.parse(
  require("node:fs").readFileSync(0, "utf8"),
);

const nonempty = (s) => typeof s === "string" && s.trim();
const fragments = (v) => Array.isArray(v) && v.length && v.every(nonempty);
const escape = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

// Locate original SVG marks before ECharts moves emphasized marks to the front.
// Use actual bounds at this viewport, including an interior point for a wedge.
function markPosition(path, inset = false) {
  const host = path.closest("[data-oc-readout]").getBoundingClientRect();
  const box = path.getBBox();
  if (box.width && box.height &&
      path.checkVisibility({ opacityProperty: true, visibilityProperty: true })) {
    for (const n of [1, 5, 15])
      for (let i = 0; i < n; i++)
        for (let j = 0; j < n; j++) {
          const p = new DOMPoint(
            box.x + ((i + 0.5) * box.width) / n,
            box.y + ((j + 0.5) * box.height) / n,
          );
          if (path.isPointInFill(p)) {
            const { x, y } = p.matrixTransform(path.getScreenCTM());
            // A category endpoint may lie on a fractional grid boundary. Aim at
            // a full CSS pixel toward the plot, still inside this same SVG mark.
            if (inset) {
              const px = x < host.x + host.width / 2 ? Math.ceil(x) + 1 : Math.floor(x) - 1;
              const target = new DOMPoint(px, y).matrixTransform(path.getScreenCTM().inverse());
              if (path.isPointInFill(target)) return { x: px - host.x, y: y - host.y };
            }
            return { x: x - host.x, y: y - host.y };
          }
        }
  }
  throw Error("数据标记没有可悬浮的内部位置");
}

async function checkChart(page, root) {
  const host = root.locator("[data-oc-readout]");
  const payload = await host.evaluate(() => window.__OC_BOARD__.spec.payload);
  const series = [payload.series].flat();
  const type = series[0]?.type;
  const pie = type === "pie";
  assert(
    ["line", "scatter", "bar", "pie"].includes(type) &&
      (!pie || series.length === 1) &&
      series.every((s) => s.type === type && Array.isArray(s.data)),
    "请用同类型的显式 series.data，饼图使用单个系列",
  );
  // Studio's SVG renderer scales the individual point symbols. Legend glyphs
  // are translated. Ordinary bars and pie sectors use absolute coordinates.
  const marks = host.locator(
    pie || type === "bar"
      ? 'svg g path[fill]:not([transform]):not([fill="none"])'
      : 'svg g path[transform^="matrix("]',
  );
  const tip = host.locator(":scope > div:not(:has(svg))");
  async function read() {
    const rows = await host.evaluate(async (el) => {
      await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
      // This is Studio's read-only snapshot of the current chart selection.
      el.dispatchEvent(new Event("openclass-read-view"));
      return el.dataset.ocOutline.split("\n");
    });
    return { rows, marks: await marks.count() };
  }
  const before = await read();
  assert.equal(
    before.marks, series.reduce((total, s) => total + s.data.length, 0),
    "需要一一对应的可见数据标记，请检查隐藏项、缺失值和符号设置",
  );
  const targets = [];
  for (const check of checks) {
    const { series: name, index, expect, legend, hidden_expect: hiddenExpect } = check ?? {};
    assert(
      nonempty(name) && Number.isSafeInteger(index) && index >= 0 && fragments(expect) &&
        (legend === undefined || nonempty(legend)) &&
        (hiddenExpect === undefined || (pie && legend && fragments(hiddenExpect))) &&
        Object.keys(check).every((k) =>
          ["series", "index", "expect", "legend", "hidden_expect"].includes(k)),
      "需要系列名 series、从 0 起的数据下标 index、非空字符串数组 expect，可选图例名 legend",
    );
    const found = series.filter((s) => s.name === name);
    assert(found.length === 1 && index < found[0].data.length, `无法唯一定位 ${name}[${index}]`);
    const s = found[0], item = s.data[index];
    const target = pie ? item?.name : name;
    const row = (d) => pie ? d.name + "\t" + d.value : name;
    assert(nonempty(target) && before.rows.includes(row(item)), `缺少目标读数 ${target}`);
    let toggled = item, hiddenIndex;
    if (hiddenExpect) {
      const match = s.data.filter((d) => d.name === legend);
      assert(legend !== target && match.length === 1 && before.rows.includes(row(match[0])),
        "hidden_expect 须指定另一个可见扇区的图例");
      toggled = match[0];
      hiddenIndex = index - Number(s.data.indexOf(toggled) < index);
    } else {
      assert(legend === undefined || legend === target, `图例应为 ${target}`);
    }
    const start = series.slice(0, series.indexOf(s)).reduce((sum, v) => sum + v.data.length, 0);
    const axis = [payload.xAxis].flat()[0];
    const inset = type === "line" && payload.tooltip?.trigger === "axis" &&
      axis?.type === "category" && axis.boundaryGap === false &&
      (index === 0 || index === s.data.length - 1);
    const position = await marks.nth(start + index).evaluate(markPosition, inset);
    targets.push({ check, position, row: row(toggled), count: pie ? 1 : s.data.length, hiddenIndex });
  }
  const leave = async () => {
    await page.mouse.move(1, 750); // outside the 740px course frame
    await tip.waitFor({ state: "hidden", timeout: 2000 });
  };
  const results = [];
  for (const { check, position, row, count, hiddenIndex } of targets) {
    const { series: name, index, expect, legend } = check;
    const where = `${name}[${index}]`;
    async function hover(point, expected) {
      await host.hover({ position: point, timeout: 2000 });
      await tip.waitFor({ state: "visible", timeout: 2000 })
        .catch(() => { throw Error(`${where} 悬浮后没有显示提示`); });
      const lines = await tip.evaluate((el) => {
        const b = el.getBoundingClientRect();
        if (b.left < -1 || b.right > innerWidth + 1 || b.top < -1 || b.bottom > innerHeight + 1 ||
            !el.checkVisibility({ opacityProperty: true, visibilityProperty: true }))
          throw Error("悬浮提示超出可见范围或被隐藏");
        return el.innerText.trim().split(/\n+/).map((s) => s.trim().replace(/\s+/g, " "));
      });
      await leave();
      const text = lines.join(" ");
      let reading = text;
      if (series.length > 1 && payload.tooltip?.trigger === "axis" && !payload.tooltip.formatter) {
        // The default axis tooltip includes other series at this time too.
        const i = lines.indexOf(name);
        assert(i >= 0 && lines[i + 1], `${where} 悬浮提示缺少本系列的读数`);
        reading = [lines[0], name, lines[i + 1]].join(" ");
      }
      for (const part of expected) {
        const value = part.trim().replace(/\s+/g, " ");
        // A check for 5 must not match 15, -5 or 5.2.
        const left = /^\d/.test(value) ? "(?<![-+\\d.,])" : "";
        const right = /\d$/.test(value) ? "(?!\\d|[.,]\\d)" : "";
        assert(new RegExp(left + escape(value) + right).test(reading),
          `${where} 提示「${reading}」缺少「${value}」`);
      }
      return text;
    }
    await leave();
    const tooltip = await hover(position, expect);
    const result = { series: name, index, position, tooltip };
    if (legend) {
      const label = host.locator("svg text").filter({ hasText: new RegExp("^" + escape(legend) + "$") }).last();
      async function toggle() {
        await label.click({ timeout: 2000 });
        await leave();
        return read();
      }
      const hidden = await toggle();
      assert(!hidden.rows.includes(row) && hidden.marks === before.marks - count,
        `点击图例「${legend}」后目标读数或图形仍在`);
      let hiddenTooltip;
      if (check.hidden_expect) {
        const next = await marks.nth(hiddenIndex).evaluate(markPosition);
        hiddenTooltip = await hover(next, check.hidden_expect);
        assert.notEqual(hiddenTooltip, tooltip, `隐藏「${legend}」后读数未变`);
      }
      const restored = await toggle();
      assert.deepEqual(restored, before, `图例「${legend}」未复位`);
      assert.equal(await hover(position, expect), tooltip, `图例「${legend}」复位后读数有变化`);
      result.legend = {
        name: legend,
        hidden_tooltip: hiddenTooltip,
        states: [before, hidden, restored].map(({ marks, rows }) => ({ marks, present: rows.includes(row) })),
      };
    }
    results.push(result);
  }
  return results;
}

async function test(browser, width) {
  const context = await browser.newContext({
    offline: true,
    viewport: { width, height: 760 },
  });
  try {
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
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
    assert(Array.isArray(checks), "chart_checks 应为数组");
    if (checks.length) {
      try {
        out.chart_checks = await checkChart(page, root);
      } catch (error) {
        throw Error(`${width}px chart_checks ${error.message}`);
      }
    }
    if (parameter) {
      const knob=root.locator('input[type=range]');
      const initial=await knob.inputValue();
      const read=()=>root.locator(".reading output").allTextContents();
      const original=await read();
      out.interactions=[];
      // Equal endpoint values are valid for a symmetric relationship.
      for(const key of ["Home","End","Home","ArrowRight","End","ArrowLeft"]) {
        const from=await knob.inputValue(),before=await read();
        await knob.press(key);
        out.interactions.push({from,to:await knob.inputValue(),before:JSON.stringify(before),
          after:JSON.stringify(await read()),geometry_changed:false});
      }
      await root.locator("button").click();
      assert.equal(await knob.inputValue(),initial);
      assert.deepEqual(await read(),original);
    }
    if (quiz) {
      const sets = root.locator("fieldset"),
        actions = root.locator(".oc-activity-actions button");
      assert.equal(await sets.count(), quiz.length);
      out.attempts = [];
      // With tailored feedback, exercise each distractor, including when
      // different questions offer different numbers of choices.
      const errors = Math.max(1, ...quiz.map(q => q.choice_feedback ? q.choices.length - 1 : 1));
      for (let attempt = 0; attempt <= errors; attempt++) {
        const pass = attempt === errors;
        const selected = [];
        for (const [i, q] of quiz.entries()) {
          const offset = 1 + (attempt % (q.choices.length - 1));
          const j = pass ? q.answer : (q.answer + offset) % q.choices.length;
          selected.push(j);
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
        feedback.forEach((text, i) => {
          const detail = quiz[i].choice_feedback?.[selected[i]]?.trim();
          if (detail) assert(text.replace(/\s/g, "").includes(detail.replace(/\s/g, "")),
            "Wrong explanation for choice " + selected[i]);
        });
        out.attempts.push({ score, feedback, selected });
        await actions.nth(1).click();
        assert.equal(await root.locator(".oc-explanation").count(), 0);
        assert.equal(await root.locator("input:checked").count(), 0);
      }
    }
    assert.equal(errors.length,0,errors.join(" | "));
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
    process.stdout.write(JSON.stringify({viewports, ...(parameter ?
      {interactions:viewports[0].interactions} : {})}));
  } finally {
    await browser.close();
  }
})().catch((e) => {
  process.stderr.write(e.message);
  process.exitCode = 1;
});
