# 制作与打包

新建前按 [用途确认](../SKILL.md) 等到明确选择。discover 与 intake 传已确认的 `--purpose personal` 或 `--purpose public`。公共课先读 [传播流程](publication.md)，课稿补 public_work，逐课审阅后完成 audit。公共批次用 check 预览，build 只交付完整版本。

## 环境

所有相对路径从本技能目录解析。把当前 SKILL.md 所在目录的绝对路径赋给 S，再设 C="$S/scripts/course.py"，W 指向用户工作区本次的 work/ 子目录。使用 macOS、Linux 或 WSL2。制课需要 Git、Python 3.13+、Node.js 22.19+ 和 npm。先运行 python3 "$C" doctor。缺环境且允许安装依赖时运行 python3 "$C" setup 并再次检查。初装会联网下载固定提交的 [OpenClass Studio](https://github.com/Qianhao-Li/openclass-studio) 和 [agent-package-spec](https://github.com/Qianhao-Li/agent-package-spec)，安装依赖及用于检查课件的 Chromium。Linux 如果缺浏览器系统库，按 Playwright 的提示在有相应权限的环境中准备。

默认使用 XDG_CACHE_HOME（或 ~/.cache）下的 openclass-course/。可将 OPENCLASS_ROOT 设为已完成 npm run studio:setup 的可信公开 Studio 目录。脚本不向模型服务发请求，教学内容由调用本技能的 Agent 编写。脚本不会自动上传文件。若环境受限，继续可做的原件核读、清单、结构化课稿和 status，明确哪些包尚未生成。材料不要放进技能源代码目录。

板书和讲解默认共用同一份固定版本的公开 Studio。setup 会安装缺失的依赖，保留旧缓存。运行 doctor，检查 board_tools 为 true，并核对 openclass 和 chat_renderer 两个目录。若使用自备的讲解环境，可以通过 OPENCLASS_ROOT 指定它，再用 OPENCLASS_BOARD_ROOT 指向含 oc-author.cjs 的板书环境。

## 新批次的课表

按 [从资料到课表](planning.md) 运行 discover，核读实际资料，按[出处选择与示例](citations.md)确认学生可见范围，填写 intent.json 的 source_display，执行 arrange。课表、来源映射、任务摘要和课序由工具生成。用户无需填表。教材可在 lessons.title 写课名，tags 提供逐课主题。题库或纯学习目标改用[课程设计](design.md)，填写知识模块和结课任务。arrange 会自动加课号和 #标签。下文给出一个假定首课 ID 为 a01 的课稿例子，换成实际任务 ID 和内容。单独制作多本书时，输出目录的分包/ 下每本有独立总包，公共课程目录列明对应关系。

PDF 按从 1 开始的物理页读取。示例命令为 python3 "$C" pages "$W" s1 3 4 --scale 2，图像和原生文本层在 pages/s1/。工作目录含路径和资料，勿公开。用 status 查看待办。旧版已经有 sources.json 和手工 plan.json 的工作目录，先确认出处选择，在手工 plan.json 顶层加入 source_display，再用 plan 生成 tasks/。

## 逐课备课、深化与讲解

课表顺序就是总包和文件顺序。原目录课的 `lessons` 可以写可见 `chapter`（如 `02 城市观察`）及 `number`（如 `02.03`），标题无需再加序号。章节目录用带序号的知识主题，避免把隐藏来源路径当作章节名。没有分章的课程直接按课序输出。

以下演示只说明格式。沿用实际任务编号、学习语言、`items` 和出处要求。作者按[板书提示词](author.md)先完成整篇讲义。长文可以多次编辑同一份原稿。只交一份板书，用 Markdown 编辑器或文件工具执行大纲、分块写入、回读、调整和局部修订。

### 1. 先备课，再写独立板书

下列命令分阶段执行。新建批次按[完整备课与深化](workshop.md)走，记录只留在 W，当前 Agent 自行填写。初次运行 `prepare` 创建表，完成后重跑即可核对。旧签名课稿可沿用原流程，显式运行 `prepare` 可为未完成的旧任务启用新流程。

~~~sh
python3 "$C" prepare "$W" a01
# 按本节原件或原创任务填写 authoring/a01/preparation.json
python3 "$C" prepare "$W" a01
~~~

把完整正文写到 `W/boards/a01.md`，无需预排讲课节点。若用插图或组件，将定义写到 `W/boards/a01.json` 的 `visuals`，格式见 [视觉表达](visuals.md)。没有组件时可省略。也可在该附表顶层设 `"teaching_level":2`，按二级标题连续讲解，其下的步骤标题都保留在同一段，例如 `{"teaching_level":2,"visuals":{}}`。可选 1 至 6，省略时沿最末级有正文的标题分段。按需在同一附表的 `citations` 用讲解范围编号标注[出处](citations.md)。可先查 authoring/<id>/draft.json 中的初稿范围，再按终稿的标题和图位核定编号。

~~~markdown
# 观察次数与结论范围

## 读一次现场记录

同一个路口，每次观察十分钟。

### 对齐记录

| 观察时段 | 通过人数 |
| --- | --- |
| 上午 | 20 |
| 下午 | 30 |

### 哪些结论需要更多证据

两次相差 10 人。要判断每天下午是否都更繁忙，还需要在其他日期重复观察。
~~~

### 2. 打开初稿并深化板书

~~~sh
python3 "$C" deepen "$W" a01
# 查看 authoring/a01/draft.html，按三种视角修订，填写 authoring/a01/deepening.json
python3 "$C" guide "$W" a01
~~~

`guide` 只把经核对的最终正文和图位作为授课范围。初稿不参与回放。status 中的 prepare、write_board、deepen、revise_board_then_guide 和 write_dialogue 分别表示下一步。若改变了当前资料或备课，重新核对任务、备课、初稿和终稿，按新的版本重新衔接主讲。

先打开只含板书的 `guides/a01.html`，核对排版、图示及读数，再检查 `guides/a01.json`。脚本用 Studio 的标题解析器建立顺序，核对原生公式和图位，返回板书版本与讲解单元。标题路径、正文摘录和图位随单元保存。父标题的引入跟随第一个有正文的子节，代码围栏里的标题保持为代码。短文没有标题时按一项讲。脚本不会调用模型，也不会用标题概括替换正文。

### 3. 主讲

按[讲解提示词](teaching.md)阅读当前单元的正文、图和原件。将全部有序主讲以及收尾写入 `W/lessons/a01.json`。用程序从导读复制 `guide_sha256`。示例假定课前清单恰有下面两项。按授课语言填写 `teaching_language`（zh、en 或 fr），可记录实际使用的 `model`。公共课把 `public_work` 放在同一个文件顶层。

~~~json
{
  "guide_sha256": "从本课导读复制的值",
  "teaching_language": "zh",
  "summary": "区分两次观察得到的差异与长期趋势。",
  "lectures": [
    {"unit":1,"items":["比较口径"],"request":"开始讲第一节","text":"先看表格上方的观察条件。要比较上午和下午的客流，我们选了同一个路口，每次都数十分钟。这样就能排除地点不同或观察时间长短带来的差异。"},
    {"unit":1,"items":["比较口径"],"request":"继续讲下一节","text":"两次观察的时长相同，可以直接比较表格右列的人数。下午有三十人，上午有二十人。用三十减二十，下午多了十人。"},
    {"unit":2,"items":["推断范围"],"request":"继续讲下一节","text":"回到表中两次各十分钟的记录。下午多了十人，证据只覆盖当天的这两个时段。要判断这样的差距是否经常出现，还要选其他日期，在同一路口按相同时段和时长重复观察。"}
  ],
  "closing":{"request":"请总结这节课","text":"比较前先对齐地点和时长。结论写到哪一天、哪个时段，取决于实际观察了哪些时间。"}
}
~~~

每段主讲和 `closing` 都要填 `request` 与 `text`。按[三语短句](teaching.md)逐字填 `request`。上例第二轮仍在讲第一节，第三轮进入第二节，两轮都用 `继续讲下一节`。编译 `requests-v2` 时会统一旧写法的推进请求。老师在 `text` 里交代题意、上一步的结果和当前板书位置，确保只看固定短句也能读懂回答。

简单内容一轮讲完，复杂单元可连续有多段主讲，`unit` 从 1 起，不能漏项或倒序。同一范围分轮讲解时，首轮从范围起点开始，续讲可用 `"start_at":"验证测量结果"` 指定本范围内唯一的子标题原文。按实际顺序从这处开始新一段定位，不能倒退。前一轮的定位止于此处之前。追问随 `basis` 所属回答定位，尽量摘取该回答独有的片段。只分轮不指定子标题时仍用当前定位。每段 `items` 只列实际讲清的清单条目，纯过渡可用空数组。每课的条目并集须与任务一致。用原始字符串或 JSON 序列化器保护公式反斜线。问答和板书中避免 HTML、外链图片。只在板书插入图位，主讲直接指向图名和实际读数。

~~~sh
python3 "$C" listen "$W" a01
~~~

这一命令单独检查完整主线并给出 `lecture_sha256`。输出是版本校验结果，教学是否充分须看真实内容。

### 4. 只为有必要的疑问增加问答

上面的讲义已经可以直接进入 check。只有读完主讲确实发现值得单独讨论的误解或迁移难点，才创建 `W/questions/a01.json`。按出现顺序仅列选中的问题。每条有 `unit`、`basis`（同一单元已讲过的原词）、`ask`（学生具体疑问）、`answer`、`value`（删去这轮将损失的具体理解），可加 `citations`。下例检验学生能否识别观察时长改变后比较方法的变化。

~~~json
{
  "lecture_sha256": "由 listen 返回的值",
  "questions": [
    {"unit":1,"basis":"两次观察的时长相同","ask":"如果下午数了十五分钟才有三十人，还能说下午更忙吗？","answer":"得先换算成每分钟通过的人数。上午十分钟二十人，平均每分钟两人。下午十五分钟三十人，平均每分钟也是两人。这两段时间的平均客流量相同。","value":"发现观察时长不同时，总人数更多也可能对应相同的每分钟人数。"}
  ]
}
~~~

追问接在该单元最后一次主讲之后。上例先讲完第一节两轮，再回答时长改变的疑问，接着由 `继续讲下一节` 引出第二节，最后用 `请总结这节课` 收束。继续追问可引用上一条解答。无需追问时省略整个文件。更新板书或组件后重新 guide，核对新范围并重写受影响的讲解。主讲变化后重新 listen，检查是否还要保留原来的疑问，切勿盲目更新摘要。不要改写既有成品。

旧批次仅有 `sections[].body`、`lecture`、可选 `followups` 的课稿仍可照常检查、审阅和构建。新课优先使用上述文档流程。

## 检查和交付

```sh
python3 "$C" check "$W" a01
python3 "$C" status "$W"
python3 "$C" check "$W"
# 对每课执行 review、独立 inventory 和 record，返修后重新送审
python3 "$C" status "$W"
python3 "$C" build "$W" "$PWD/outputs/函数的变化"
```

check 不传 ID 时处理所有课。看 checks/<id>/preview.html、check.json 和 last-run.json。preview.html 从已保存课生成，展示板书、直接可读的主讲和紧跟主讲的追问解答，适合在浏览器复核。用实际控件检验桌面上的数值、图文对应与反馈，核读有疑点的图。脚本只检验声明的覆盖、公式转换、资源与回放，不能核实教材是否读全。内容复核结论与按课遗漏清单写在 work/，同时记住重做时同步更新正文、图、提问和答案。

按[逐课独立审阅与返修](review.md)完成每课核读、独立审阅和必要复审，再执行 build。build 核对审批与实际内容并补做必要检查。它通过 OpenClass 的原生服务创建外部编写的空白 C0、完整板书 C 和各轮预制 M。程序按资源自动升级 RIDOC，嵌入图像、交互、离线查看器及依赖。生成分开的单课和总包标识，验证重开、课序、历史、问答定位和资源一致性。相同输入可复用经回读的单课，只有新输出目录才会写入成品。超出原生容量上限按连续课序分卷。每课写简洁的 summary，说明学完能做什么。在 intent.json 中用 overview 写面向学生的全课介绍，再运行 arrange。仅旧版手工流程在 plan.json 中填写。介绍中写明读者、先修要求和学习建议。脚本会写入课程说明与总包概要，不要在该字段记录用户的私密提示。大批量可分组 check，最后整批 build，避免反复生成整套课程。课件分卷与逐课包避免同时导入。

只在确有缺课需交付可用部分时加 --partial。目录列出未纳入的课，无关课继续。原生校验失败看 last-run.json，修复该课后再跑。图的可选增强若持续失败，就地换成可验证的简图、表或文字并同步改动问答，说明退化及缺项。用户指定的核心交互未完成时必须标明。已有线上课程的版本更新应走原仓库版本流程，此新包生成器不改写既有历史。
