# 制作与打包

## 环境

所有相对路径从本技能目录解析。把当前 SKILL.md 所在目录的绝对路径赋给 S，再设 C="$S/scripts/course.py"，W 指向用户工作区本次的 work/ 子目录。使用 macOS、Linux 或 WSL2。制课需要 Git、Python 3.13+、Node.js 22.19+ 和 npm。先运行 python3 "$C" doctor。缺环境且允许安装依赖时运行 python3 "$C" setup 并再次检查。初装会联网下载固定提交的 [OpenClass Studio](https://github.com/Qianhao-Li/openclass-studio) 和 [agent-package-spec](https://github.com/Qianhao-Li/agent-package-spec)，安装依赖及用于检查课件的 Chromium。Linux 如果缺浏览器系统库，按 Playwright 的提示在有相应权限的环境中准备。

默认使用 XDG_CACHE_HOME（或 ~/.cache）下的 openclass-course/。可将 OPENCLASS_ROOT 设为已完成 npm run studio:setup 的可信公开 Studio 目录。脚本不向模型服务发请求，教学内容由调用本技能的 Agent 编写。脚本不会自动上传文件。若环境受限，继续可做的原件核读、清单、结构化课稿和 status，明确哪些包尚未生成。材料不要放进技能源代码目录。

## 任务清单

```sh
python3 "$C" intake "$W" "/path/讲义.pdf" "/path/练习.pdf" "/path/答案.pdf"
python3 "$C" pages "$W" s1 3 4 --scale 2
# 写好 plan.json 后
python3 "$C" plan "$W"
python3 "$C" status "$W"
```

- intake 与交互式 intake "$W" --pick 二选一。sources.json 记录原件路径、哈希、PDF 页数及书签，跳过字节相同的重复件。续做沿用原批次。若原件移动，可在核对哈希后更新路径。资料版本变更需重新核对受影响的任务。工作目录含私有信息。
- pages 将指定 PDF 物理页（从 1 开始）渲染到 pages/s1/，另存原生文本层。查看实际页面，图形、手写、上下标、分栏、答案分组以版面为准。其他类型用可用的授权读取工具并记录标题、段落、工作表或时间码。使用已获授权的平台来源时核对版本、页偏移和片段，未实际取得内容的目录不得冒充原件。
- 先写 W/plan.json。材料和数量不限，按如下格式。brief 写共用需求，单课可加局部说明，如 scope。任务 items 是从原件提取的待讲条目，每道小题、必要解法和知识点用可辨认的唯一标签。共页可在 loc 写明起止位置。可在核实后把 sources.json 的 title 改成简明、可公开的资料名称，真实路径留在工作目录中。

```json
{
  "title":"函数的变化",
  "brief":"高中入门。先预测再代入，讲清斜率。",
  "lessons":[
    {"id":"a01","title":"01.01 斜率与变化量","sources":[{"id":"s1","pages":[3,4],"loc":"第一节至例 1 结束"}],"items":["斜率","例1"]},
    {"id":"a02","title":"01.02 用两个点求斜率","sources":[{"id":"s2","pages":[8],"loc":"训练第一组"},{"id":"s3","pages":[2],"loc":"第一组解答"}],"items":["练1a","练1b"]}
  ]
}
```

非 PDF 来源写 {"id":"s1","loc":"第 2 节第 1–4 段"}。课次 id 使用英数字、下划线、短横线且以英数字开头。清单顺序决定最终课序。plan 在 tasks/ 写入逐课任务并校验来源哈希和页码。增补清单后再运行 plan。改了要求、来源、题号或标题时先对照新旧任务复核相应内容，再更新课稿。仅调整顺序可复用课稿。

## 课稿结构

每课写 W/lessons/<id>.json。用程序读取任务并拷贝 id、task_sha256，建议 Python 原始字符串配合 json.dumps(...,ensure_ascii=False)，避免手抄哈希及反斜线转义损坏。模型名称可核实时用 model 记录。以下为一课的字段示例。

```python
import json
from pathlib import Path
W = Path("work/course-01")
t = json.loads((W / "tasks/a01.json").read_text())
d = {
    "id": t["id"], "task_sha256": t["task_sha256"],
    "summary":"用两个点看懂单位输入变化引起的输出变化。",
    "sections":[{
        "title":"先算变化量，再算斜率",
        "items":["斜率","例1"],
        "body":r"""直线经过 $(1,3)$ 与 $(3,7)$。横坐标增加 2，纵坐标增加 4。
横坐标每增加 1，纵坐标增加多少？

$$
k=\frac{7-3}{3-1}=2
$$

试着改变横坐标增量，检查纵坐标增量是否始终为它的两倍。

[[visual:rise]]

当横坐标减少 1 时，纵坐标也减少 2。""",
        "turns":[
           {"ask":"为什么这里要除以 2？","answer":"从 1 走到 3 跨了两个单位，纵坐标一共升了 4。每走一个单位就上升 2，这就是这条直线的斜率。","items":["斜率","例1"]},
           {"kind":"followup","ask":"往左走斜率会变负吗？","answer":"把横坐标增量拖到 −1，纵坐标增量是 −2。两个增量同时变号，比值仍是 2。"}
        ]
    }],
    "closing":{"ask":"求斜率要检查什么？","answer":"两个差按同一顺序相减，再检查横坐标之差是否为零。竖直直线的斜率无定义。"},
    "visuals":{"rise":{
        "title":"改变横坐标增量","description":"向左或向右移动，读出纵坐标的变化量。",
        "purpose":"观察两种增量的比例。","engine":"parameter",
        "payload":{"input":{"label":"横坐标增量","min":-3,"max":3,"step":1,"initial":2},
                   "outputs":[{"label":"纵坐标增量","expression":"2*x","digits":0}]}
    }}
}
(W / "lessons" / (t["id"] + ".json")).write_text(json.dumps(d, ensure_ascii=False, indent=2))
```

- 一个 section 对应一个讲解位置，可以有多轮。正文 Markdown 由脚本加二级标题，段内可用三级标题。每段第一轮为主讲，默认 kind 为 explain，主讲的 items 合集须覆盖该段条目，纯引导段可写空数组。followup 用于就地追问。最后 closing 独立成轮。不要用累计总结替代原段主讲。所有段落 items 合集必须与清单一致。
- 每个 [[visual:名称]] 单独成段，前后空行，只用一次，在 visuals 下提供对应资源。无图可省略 visuals。见 [板书与互动设计](visuals.md)。正文和问答只写 Markdown 和显式公式，避免 HTML、外链图片、图位残留。用 $...$ 或单独成行的 $$ 块。分数明确写 \frac{分子}{分母}，检查 JSON 解码后是否损坏 \frac、\text、\nu 等命令。代码放在代码块里。
- 保留来源定位，关键图表和引用可另写简明来源说明。不要把个人路径、模型日志、审阅笔记、控制信息和整本原件写进板书。

## 检查和交付

```sh
python3 "$C" check "$W" a01
python3 "$C" status "$W"
python3 "$C" check "$W"
python3 "$C" build "$W" "$PWD/outputs/函数的变化"
```

check 不传 ID 时处理所有课。看 checks/<id>/preview.html、check.json 和 last-run.json。preview.html 从已保存课生成，展示板书和可展开问答，适合在浏览器复核。用实际控件检验桌面上的数值、图文对应与反馈，核读有疑点的图。脚本只检验声明的覆盖、公式转换、资源与回放，不能核实教材是否读全。内容复核结论与按课遗漏清单写在 work/，同时记住重做时同步更新正文、图、提问和答案。

build 自动补做必要检查，可直接运行。它通过 OpenClass 的原生服务创建外部编写的空白 C0、完整板书 C 和各轮预制 M。程序按资源自动升级 RIDOC，嵌入图像、交互、离线查看器及依赖。生成分开的单课和总包标识，验证重开、课序、历史、问答定位和资源一致性。相同输入可复用经回读的单课，只有新输出目录才会写入成品。超出原生容量上限按连续课序分卷。每课写简洁的 summary，说明学完能做什么。可在 plan.json 用 overview 写面向学生的全课介绍，写明读者、先修要求和学习建议。脚本会写入课程说明与总包概要，不要在该字段记录用户的私密提示。大批量可分组 check，最后整批 build，避免反复生成整套课程。课件分卷与逐课包避免同时导入。

只在确有缺课需交付可用部分时加 --partial。目录列出未纳入的课，无关课继续。原生校验失败看 last-run.json，修复该课后再跑。图的可选增强若持续失败，就地换成可验证的简图、表或文字并同步改动问答，说明退化及缺项。用户指定的核心交互未完成时必须标明。已有线上课程的版本更新应走原仓库版本流程，此新包生成器不改写既有历史。
