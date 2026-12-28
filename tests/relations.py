"""Render the standalone dependency example with Studio, then exercise its saved asset offline."""

import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]

# The Studio verifier handles the model probes and replay. Exercise all combinations
# on the serialized board asset too, including labels, waiting intervals and reset.
CHECK = r"""
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const html = require("node:fs").readFileSync(0, "utf8");

function inspect(root) {
  const texts = [...root.querySelectorAll("svg text")];
  const bounds = root.querySelector("svg").getBoundingClientRect();
  const boxes = texts.map(t => t.getBoundingClientRect());
  for (const [i, b] of boxes.entries()) {
    if (!b.width || !b.height || b.left < bounds.left || b.right > bounds.right ||
        b.top < bounds.top || b.bottom > bounds.bottom)
      throw Error("Clipped or missing label: " + texts[i].textContent);
    for (const a of boxes.slice(0, i))
      if (a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom)
        throw Error("Overlapping label: " + texts[i].textContent);
  }
  const ticks = texts.filter(t => /^\d+$/.test(t.textContent));
  const times = [...root.querySelectorAll("[data-job] rect")].map(rect => {
    const { x, width } = rect.getBBox();
    // Read the painted schedule against its own ticks. Allow the 1px gutters.
    return [x, x + width].map(edge =>
      ticks.findIndex(t => Math.abs(t.x.baseVal[0].value - edge) < 1.5));
  });
  const read = id => root.querySelector("#" + id).textContent.trim();
  return {
    times, values: window.__openclassState.observations,
    finish: +read("finish"), saved: +read("saved"), normal: +read("normal"),
    merge: read("merge"), path: read("critical"), reason: read("reason"),
    pagesWait: read("pages").includes("等"), coverWait: read("cover").includes("等"),
  };
}

(async () => {
  const browser = await chromium.launch({headless:true, args:[
    "--disable-background-networking", "--proxy-server=http://127.0.0.1:9",
    "--proxy-bypass-list=<-loopback>", "--force-webrtc-ip-handling-policy=disable_non_proxied_udp"
  ]});
  try {
    const page = await browser.newPage({offline:true, serviceWorkers:"block"});
    page.setDefaultTimeout(5000);
    await page.route("**/*", route => route.abort());
    await page.setContent('<body style="margin:0"><iframe sandbox="allow-scripts" ' +
      'style="display:block;width:100%;height:800px;border:0"></iframe></body>');
    await page.locator("iframe").evaluate((f, value) => { f.srcdoc = value; }, html);
    const frame = page.frameLocator("iframe").frameLocator("iframe");
    const scene = frame.locator("#oc-scene");
    const input = id => frame.locator('[data-control="' + id + '"]');
    await scene.locator("#finish").waitFor();
    const initial = await scene.evaluate(inspect);
    const cases = [];
    for (const width of [1120, 740, 320]) {
      await page.setViewportSize({width, height:820});
      for (const color of [2, 3, 4]) {
        await input("colorTime").selectOption(color + " 小时");
        for (const [pages, art] of [[false,false], [true,false], [true,true], [false,true]]) {
          await input("rushPages").setChecked(pages);
          await input("rushArt").setChecked(art);
          cases.push(await scene.evaluate(inspect));
        }
      }
      await frame.locator('[data-action="reset"]').click();
      assert.deepEqual(await scene.evaluate(inspect), initial);
      assert.equal(await input("colorTime").inputValue(), "2 小时");
      assert(!await input("rushPages").isChecked() && !await input("rushArt").isChecked());
    }
    process.stdout.write(JSON.stringify(cases));
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
"""


def main():
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(BASE / "scripts"))
    import course

    studio = course.runtime()
    if Path(sys.prefix).resolve() != (studio / ".venv").resolve():
        python = str(studio / ".venv/bin/python")
        os.execv(python, [python, "-B", str(Path(__file__).resolve())])
    sys.path.insert(0, str(studio / "apps/api"))
    import native

    data = course.parse(BASE / "references/relations.json")
    block, blobs, report = native.visual(studio, BASE, data, "relations")
    digest = block["attrs"]["artifactHash"]
    artifact = native.assets.parse_artifact(blobs[digest], digest)
    assert artifact.preview_png and not report["notes"]
    evidence = report["evidence"]
    assert len(evidence["probes"]) == 6
    assert {
        (e["control_id"], e["action"])
        for e in evidence["control_interactions"]
        if e["scene_changed"]
    } == {("rushPages", "click"), ("rushArt", "click"), ("colorTime", "select_option")}

    cases = native.node_json(studio, ["-e", CHECK], native.runtime.sandbox_document(artifact))
    # By color duration, in order: neither, layout only, both, art only.
    hours = [(9, 8, 7, 9), (9, 9, 7, 9), (10, 10, 8, 9)]
    assert len(cases) == 36
    for i, result in enumerate(cases):
        row, choice = divmod(i % 12, 4)
        pages = (7, 5, 5, 7)[choice]
        art = (4, 4, 2, 2)[choice]
        cover = art + 2 + row
        finish, normal = hours[row][choice], hours[row][0]
        critical = "两组" if pages == cover else "内页" if pages > cover else "封面"
        assert result["times"] == [
            [0, pages - 2],
            [pages - 2, pages],
            [0, art],
            [art, cover],
            [finish - 2, finish],
        ], result
        assert result["values"] == {
            "pages": pages,
            "cover": cover,
            "start": finish - 2,
            "finish": finish,
            "critical": critical,
            "wait": abs(pages - cover),
            "normal": normal,
            "saved": normal - finish,
        }, result
        assert result["finish"] == finish and result["normal"] == normal
        assert result["saved"] == normal - finish and result["merge"] == f"{finish - 2} 小时后开印"
        assert result["path"] == f"{critical} → 印刷"
        assert result["pagesWait"] == (pages < cover) and result["coverWait"] == (cover < pages)
        reason = "同时交稿" if pages == cover else f"等{critical} {abs(pages - cover)} 小时"
        assert reason in result["reason"], result
    print("relations: 6 probes, 3 controls, 12 combinations at 3 widths, reset verified")


if __name__ == "__main__":
    main()
