/* Bundled with Studio's safe expression parser for replay inside an offline course frame. */
import { compileExpression, compilePlotEquation } from "./math-expression";
const { spec, channel } = window.__OC_BOARD__;
const root = document.getElementById("board-component");
const data = spec.payload;
const post = (type, details = {}) =>
  parent.postMessage({ channel, type, ...details }, "*");
const fail = (message) => {
  throw new Error(message);
};
function add(parent, tag, value, attrs = {}) {
  const el = document.createElement(tag);
  if (value !== null) el.textContent = value;
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, String(v));
  parent.appendChild(el);
  return el;
}
function parameter() {
  const { label, min, max, initial, step } = data.input;
  if (
    !label ||
    ![min, max, initial, step].every(Number.isFinite) ||
    min >= max ||
    initial < min ||
    initial > max ||
    step <= 0 ||
    !data.outputs?.length
  )
    fail("Invalid range or missing results");
  if (data.plot) fail("Use a formula_plot for linked graphs.");
  const name = add(root, "label", label + " ");
  const reading = add(name, "strong", "");
  const input = add(name, "input", null, {
    type: "range",
    "aria-label": label,
    min,
    max,
    step,
    value: initial,
  });
  const rows = data.outputs.map(
    ({ label, expression, digits = 2, unit = "", range }) => {
      if (!label || !Number.isInteger(digits) || digits < 0 || digits > 8)
        fail("Invalid result");
      const evaluate = compileExpression(expression);
      if (!Number.isFinite(evaluate(initial))) fail("Undefined initial result");
      const row = add(root, "div", null, { class: "reading" });
      add(row, "span", label);
      const value = add(row, "output", null, { "aria-label": label });
      add(row, "span", unit);
      if (
        range &&
        !(
          range.length === 2 &&
          range.every(Number.isFinite) &&
          range[0] < range[1]
        )
      )
        fail("Invalid bar range");
      const bar = range
        ? add(root, "meter", null, {
            min: range[0],
            max: range[1],
            "aria-label": label,
          })
        : null;
      return (x) => {
        const y = evaluate(x);
        value.textContent = Number.isFinite(y)
          ? String(Number(y.toFixed(digits)))
          : "—";
        if (bar) {
          bar.hidden = !Number.isFinite(y);
          if (!bar.hidden) bar.value = y;
        }
      };
    },
  );
  const draw = () => {
    reading.textContent = input.value;
    for (const show of rows) show(input.valueAsNumber);
  };
  input.oninput = draw;
  add(
    root,
    "button",
    /[\u3400-\u9fff]/.test(label) ? "复位" : "Reset",
  ).onclick = () => {
    input.value = initial;
    draw();
  };
  draw();
}
function quiz() {
  const words = {
    zh: ["提交", "重试", "得分", "答对了，", "答错了，正确答案是 "],
    en: ["Submit", "Retry", "Score", "Correct. ", "Incorrect. The correct answer is "],
    fr: ["Valider", "Réessayer", "Score", "Bonne réponse. ", "Réponse incorrecte. La bonne réponse est "],
  }[data.locale || "zh"];
  if (!words || !data.questions?.length) fail("Empty quiz or unknown locale");
  const questions = data.questions.map((q, i) => {
    if (
      !q.prompt ||
      !q.explanation ||
      !Array.isArray(q.choices) ||
      q.choices.length < 2 ||
      new Set(q.choices).size !== q.choices.length ||
      !Number.isInteger(q.answer) ||
      q.answer < 0 ||
      q.answer >= q.choices.length
    )
      fail("Invalid quiz choices or answer");
    if (
      q.choice_feedback !== undefined &&
      (!Array.isArray(q.choice_feedback) ||
        q.choice_feedback.length !== q.choices.length ||
        !q.choice_feedback.every(
          (text, j) => typeof text === "string" && (j === q.answer || text.trim()),
        ))
    )
      fail("Match each distractor to a specific explanation");
    const group = add(root, "fieldset", null);
    add(group, "legend", i + 1 + ". " + q.prompt);
    const choices = q.choices.map((text) => {
      const label = add(group, "label", null);
      const el = add(label, "input", null, { type: "radio", name: "q" + i });
      add(label, "span", text);
      return el;
    });
    return { group, choices, q };
  });
  const controls = add(root, "div", null, { class: "oc-activity-actions" });
  const submit = add(controls, "button", words[0]),
    retry = add(controls, "button", words[1]);
  const output = add(controls, "output", "", { "aria-live": "polite" });
  submit.disabled = true;
  root.onchange = () => {
    submit.disabled = questions.some(
      ({ choices }) => !choices.some((input) => input.checked),
    );
  };
  submit.onclick = () => {
    let score = 0;
    for (const { group, choices, q } of questions) {
      const selected = choices.findIndex((input) => input.checked);
      const ok = selected === q.answer;
      const feedback = q.choice_feedback?.[selected]?.trim();
      if (ok) score++;
      group.disabled = true;
      add(
        group,
        "p",
        (ok ? "✓ " + words[3] : "✗ " + words[4]) + q.choices[q.answer] + " · " +
          (feedback ? feedback + " " : "") + q.explanation,
        { class: "oc-explanation" },
      );
    }
    output.textContent = words[2] + " " + score + " / " + questions.length;
    submit.disabled = true;
  };
  retry.onclick = () => {
    root.querySelectorAll(".oc-explanation").forEach((el) => el.remove());
    for (const { group, choices } of questions) {
      group.disabled = false;
      choices.forEach((el) => (el.checked = false));
    }
    output.textContent = "";
    submit.disabled = true;
  };
}
function geometry() {
  const bounds = data.bounds || [-5, 5, 5, -5];
  if (
    bounds.length !== 4 ||
    !bounds.every(Number.isFinite) ||
    bounds[0] >= bounds[2] ||
    bounds[1] <= bounds[3]
  )
    fail("Invalid axis bounds");
  const target = add(root, "div", null, {
    id: "geometry",
    style: "width:100%;height:340px;touch-action:none",
  });
  const board = window.JXG.JSXGraph.initBoard(target.id, {
    boundingbox: bounds,
    axis: true,
    grid: true,
    showNavigation: false,
    showCopyright: true,
    pan: { enabled: false },
  });
  const points = new Map(),
    reset = [];
  for (const item of data.geometry || []) {
    if (item.kind === "point") {
      if (
        !Number.isFinite(item.x) ||
        !Number.isFinite(item.y) ||
        points.has(item.id)
      )
        fail("Invalid point");
      const p = board.create("point", [item.x, item.y], {
        fixed: item.draggable !== true,
        name: String(item.label || item.id),
        size: 4,
        label: { display: "internal", parse: false },
      });
      points.set(item.id, p);
      if (item.draggable) reset.push(() => p.moveTo([item.x, item.y]));
    } else {
      if (
        !["line", "segment", "circle"].includes(item.kind) ||
        !points.has(item.from) ||
        !points.has(item.to)
      )
        fail("Unknown shape or point");
      board.create(item.kind, [points.get(item.from), points.get(item.to)], {
        fixed: true,
        strokeColor: "#02766f",
      });
    }
  }
  for (const src of data.expressions || []) {
    const fn = compilePlotEquation(src);
    if (fn.kind === "vertical")
      board.create(
        "line",
        [
          [fn.x, 0],
          [fn.x, 1],
        ],
        { fixed: true },
      );
    else
      board.create("curve", [(x) => x, fn.evaluate, bounds[0], bounds[2]], {
        strokeWidth: 2.5,
      });
  }
  if (!points.size && !data.expressions?.length) fail("Empty graph");
  const readings = add(root, "div", "", { "aria-live": "polite" });
  const read = () => {
    readings.textContent = Array.from(
      points,
      ([id, p]) => id + " (" + p.X().toFixed(2) + ", " + p.Y().toFixed(2) + ")",
    ).join("    ");
  };
  if (reset.length)
    add(
      root,
      "button",
      /[\u3400-\u9fff]/.test(spec.title) ? "复位" : "Reset",
    ).onclick = () => {
      reset.forEach((fn) => fn());
      read();
    };
  board.on("update", read);
  read();
}
try {
  root.style.cssText =
    "font:16px/1.55 system-ui;color:#17314a;padding:10px;overflow-wrap:anywhere";
  add(
    document.head,
    "style",
    "label{display:block;margin:.5em 0}input[type=range],meter{display:block;width:100%;margin:.4em 0;accent-color:#087367}fieldset{min-width:0;border:1px solid #cddde1;border-radius:8px;margin:.6em 0}legend{font-weight:600}button{padding:.4em .8em;margin:.7em .6em .4em 0;border:1px solid #b0c8c9;background:#eff9f7;border-radius:6px;font:inherit;cursor:pointer}output,strong{font-variant-numeric:tabular-nums;color:#04645f;font-weight:600}.reading{display:flex;align-items:baseline;gap:.5em}.reading output{margin-left:auto}.oc-explanation{padding:.5em;background:#eef7f6}",
  );
  if (spec.engine === "parameter") parameter();
  else if (spec.engine === "functions") geometry();
  else if (spec.engine === "activity" && data.kind === "quiz") quiz();
  else fail("Unknown viewer");
  new ResizeObserver(() =>
    post("layout", {
      height: Math.ceil(root.getBoundingClientRect().height + 14),
    }),
  ).observe(root);
  window.__OC_READY__ = true;
  post("ready");
} catch (error) {
  root.dataset.error = error.message;
  post("error", { message: error.message });
}
