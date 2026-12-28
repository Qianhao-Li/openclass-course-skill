# OpenClass Course

Turn a textbook, a selection of problems or a learning goal into **editable OpenClass courses**. This [Agent Skill](https://agentskills.io/specification) also reads the teaching sequence of an existing RIDOC file. Use it with Claude Code, Codex or another agent that can read instructions, access the selected files and run local commands.

给出教材、一批题目或学习目标，说明学习者的起点。它会安排课序，撰写完整板书，逐项讲解，按需加入难点追问，选择合适的图表与互动，交付能在 [开放课堂](https://open-classes.com/) 打开的课程包。也可以读入已有课程，解释学生会按什么顺序学到哪些内容。

## 1.7.0 · Studio 互动板书 / Interactive boards

[下载独立 Skill](https://github.com/Qianhao-Li/openclass-course-skill/releases/download/v1.7.0/openclass-course.zip) · [校验值](https://github.com/Qianhao-Li/openclass-course-skill/releases/download/v1.7.0/SHA256SUMS.txt) · [安装说明](#install) · [板书工具示例](references/studio-board.md)

> 个人学习。请用一节课讲清参数 a 如何改变 y = ax² − 1 的图像。给出例子、推导和一道变式，隐藏出处，交付本地课包。

制课 Agent 可在本地调用 Studio 工具写板书、选图、读取图形状态和局部修改。它可以组合现成的图表、数轴和控件，或为一道题生成专用演示。选择交互时要说明改变什么、观察什么、为什么。可操作三维模型适合需要观察空间关系的任务，具体效果由题目和制课 Agent 决定。

板书可以单独阅读。讲解沿着板书展开，在需要时插入学习者追问。独立审阅后交付可编辑的 RIDOC 和离线预览。首次完整安装需要下载公开 Studio、读取器、相关依赖及 Chromium。创建和阅读本地课包无需 OpenClass 账号。

The authoring agent can write, inspect and revise an interactive board with local Studio tools. Use reusable components for standard diagrams or a custom demonstration for a specific model. The skill keeps the board readable on its own and ties the dialogue to its sections. The standalone ZIP and desktop plugin are released separately.

### 局部复审与自动验算

原作者可按 [返修工作单](references/repair.md) 核准定位、图注和原句修改。程序核对旧版和实际修改，更新关联文件，保留独立审核、同版回放及全课定位检查。

每节课可用 [独立审核工作单](references/lesson-reviewer.md) 提交一次具体证据供各项检查引用。审阅者记录核心段和引用关系后，返修会计算受影响的段落，单独展示相邻上下文，追溯原版记录。核心变化、依赖不明、无法绑定旧记录时做整课审核。由独立审阅者确认范围并给出新的结论。涉及公式、数据、边界和计数时，可按 [自动验算说明](references/verification.md) 复算分数、表格、条件、反例及一元多项式。

### 集中验证与独立审阅

完成规划后，作者可以用 [单课工作单](references/lesson-author.md) 完整备课、撰写与深化板书，再写教学对话。scripts/flow.py 按课提供简明任务和原生互动预设，自动生成固定推进语。协调者统一检查渲染与回放。独立审阅者先解题再核对课稿。修订后提供段落差异，保留不可自动签署的教学审核。使用方法见[协调流程](references/coordination.md)。

## OpenClass Course desktop plugin

[官网安装与教程 / Install and learn](https://open-classes.com/plugin) · [制课插件 / Desktop plugin](https://github.com/Qianhao-Li/openclass-course-plugin#openclass-course) · [独立 Skill ZIP / Standalone skill](https://github.com/Qianhao-Li/openclass-course-skill/releases/download/v1.7.0/openclass-course.zip)

[Qianhao-Li](https://github.com/Qianhao-Li) maintains the skill bundled in the OpenClass Course plugin. The plugin uses local tools to build and reopen RIDOC courses, inspect lesson sequences and convert selected courses to Agent Packages. It requires a desktop environment with local command execution. No OpenClass account is needed to build a course locally.

Use the [plugin privacy notice](PLUGIN-PRIVACY.md) to see what stays on disk, what your host agent may process and how to remove local files. The [MIT license](LICENSE) covers this project's code. Use of the optional OpenClass online service is subject to the [OpenClass terms](https://open-classes.com/terms) and [online privacy policy](https://open-classes.com/privacy).

For help, [open a GitHub issue](https://github.com/Qianhao-Li/openclass-course-skill/issues) with a minimal, anonymized example. Issues are public. Keep student details, credentials and private course files out of reports.

桌面插件使用本地工具生成课程、检查教学顺序并转换交换包。请查看[插件隐私说明](PLUGIN-PRIVACY.md)和[官网服务条款](https://open-classes.com/terms)。[问题反馈](https://github.com/Qianhao-Li/openclass-course-skill/issues)对外公开，请先移除个人信息和私有资料。

## 1.6.0 · 先确认用途 / Choose the audience first

新建课程先确认**个人学习**或**公共传播**。用途不明会先问，得到明确选择才开始。两种用途都支持教材、题库和学习目标。只读已有课程无需选择。这里介绍独立 Skill，桌面插件的功能以其内置版本为准。

- **个人学习**　“只给我自己复习。按书中各节和配套题的顺序逐项讲解，给题干标页码。”
- **公共传播**　“准备给班里的学生用。以允许处理的资料确定能力和难度，重新设计讲解、练习和可操作实验，检查每项能力都能用新题验证。先交本地课程包。”

公共课把来源和可传播内容分开。受限例题要有新题和检验，图示与实验要有对应的可见内容。可复用材料保留必要署名。逐课核查后再检查整套编排、复用范围和导出内容。详见[公共课流程与示例](references/publication.md)。这些检查辅助作者判断，不提供法律保证。生成课程不会自动发布。

New courses require an explicit choice between private study and sharing with others. With textbooks, finite problem sets or a goal, public authoring maps learning outcomes to fresh examples, exercises, visuals and experiments. Reviewers check the actual replacements and course-wide use of sources. Required credits remain visible. Publishing is a separate action.

For command-line use pass `--purpose personal` or `--purpose public` to `discover` or `intake` after the user confirms. Without a choice, the command returns `ask_user` and exits with code 3 before opening new sources. See the [public workflow](references/publication.md) for the new `audit` step.

## 1.5.0 · 三种起点与逐课标签 / Three ways to plan a course

个人学习可按教材目录。题库按知识和方法的先修关系编排，先讲基础与例题，再做变式，最后安排综合迁移和独立验收。目标驱动从结课任务和达标标准倒推，按学习者的缺口补齐子能力，可以没有附件。两种新模式都交付课程总包、按模块编号的逐课文件夹和可点击的学习路线。详细流程见[课程设计](references/design.md)。

> 用这四年的高考数学题和模拟题做课。逐卷清点小问，分批解题核验，合并真重复，保留变式。按先修关系讲解，最后留新题独立检验。先给课表和题量统计，隐藏学生端出处。

> 我会算平均数，希望能独立判断合并两组数据后的平均数。请用原创算例安排三课，最后用新情境检验我能否说明为什么需要加权。

每节都由制课 Agent 按内容选标签，例如「用切线判断变化趋势 #导数 #切线」。标签同时写入课名和 RIDOC 元数据。多词标签可写成 #[Linear algebra]。发布后在社区点标签，或搜索 #导数。在工作空间选中单节课，使用“编辑课节标签”修改并预览课名。已发布版本保持原样，提交并发布新版本后读者才能看到修改。

For private study, follow the book’s table of contents. With a finite set of problems, inventory and solve them in batches, preserve variants and build a prerequisite sequence from examples to independent assessment. With a goal, work backwards from a measurable final task, then teach the missing skills in order. The last two modes include numbered module folders and an offline learning path. Each lesson carries its own reviewed hashtags in both its title and its RIDOC metadata. [Design guide](references/design.md).

[1.4.0 Skill](https://github.com/Qianhao-Li/openclass-course-skill/releases/tag/v1.4.0) · [1.4.0 Plugin](https://github.com/Qianhao-Li/openclass-course-plugin/releases/tag/v1.4.0)

## 1.4.0 · 逐课独立审阅 / Independent lesson review

写课 Agent 先讲解每段板书，再回答针对难点的追问。另一位审阅者先读原件，独立列出题目、小问和预期答案，随后逐段核对讲解、解法、图表和控件。发现缺漏就返修，下一轮复查每条意见。更新课稿、来源或图形后，受影响的课需重新审阅。

正式打包需要宿主安排独立 Agent 或另一位协作者。暂时无法安排时，请保留待审预览和作者工作目录，之后从原目录续审。仅向学生分享成品。脚本检查记录和内容版本，审阅身份由宿主确认。详见[逐课审阅与返修](references/review.md)。

An independent reviewer builds an inventory from the original materials before opening the draft. The reviewer checks each explanation, solution and interactive visual. After revisions, the reviewer verifies the fixes against the source. Only approved lesson versions enter the final package. The host assigns a separate agent or collaborator. Without a reviewer, keep the preview and private workspace for later review. [Review workflow](references/review.md).

> 把第一节讲义和配套练习做成一节互动课。逐段先讲后问，隐藏所有出处。请独立审阅每个小问和演示，修订后复审，再交付 .ridoc。

## Install

从 ZIP 安装时，把解压出的整个 openclass-course 文件夹放在 Codex 的 ~/.agents/skills/ 或 Claude Code 的 ~/.claude/skills/ 下。重开会话后选择 $openclass-course 或 /openclass-course。升级时先保留自己的修改，替换同一安装目录中的旧版本。Git 安装也可在干净的安装目录内运行 git pull --ff-only。

For the ZIP, extract the full openclass-course folder into the client’s skills directory below. Open a new session. For a fresh Git installation, choose your client's skill directory. The folder containing `SKILL.md` must be named `openclass-course`. Each installation command below is independent.

**Claude Code**

```sh
git clone https://github.com/Qianhao-Li/openclass-course-skill.git ~/.claude/skills/openclass-course
```

**Codex**

```sh
git clone https://github.com/Qianhao-Li/openclass-course-skill.git ~/.agents/skills/openclass-course
```

For another client, install the same folder in its supported skills directory or point the agent to [SKILL.md](SKILL.md). In environments without terminal access, an agent can prepare lesson drafts but cannot build or verify a native file.

## 从零开始制作课程 / Start with your materials

提供资料和一句需求即可，无需 OpenClass 账号或预制目录。确认用途后，个人学习模式会查看教材目录和正文、项目 README 与教学文件，再按实际教学小节列出课表。没有教学目录时，Agent 会根据内容和学习目标组织课程。原件目录和课程计划分开保存，每课可追溯至原页或项目文件。

- **整本制作**　“为初学者讲完这本书，每个最小教学小节一课，附上逐步讲解和难点追问。”
- **分别制作**　“两本书分别做成两套课，保留各自顺序。”
- **合并或主辅**　“融合两本书，重复概念只讲一次，保留不同解法。”也可以说“以第二本为主，第一本只补例题。”
- **讲练配套**　“每讲完一节就接同节训练。答案册只用于核对。”
- **项目学习**　“按这个 GitHub 教学仓库的课程顺序制作全套课。”对软件项目可以指定“沿调用链讲清实现，并用测试验证每一步。”
- **先看规划**　“只给我课表、预计课数和来源位置，先不写课。”

如果只给了两本独立教材并说“帮我制课”，Agent 会先确认用途，再问是分开、融合还是指定主教材。回答后在同一对话继续。已确认编排和出处后即可批量制作。项目地址使用 HTTPS 仓库根链接或本地目录。首次获取链接需要联网，仅读取授权快照中的支持文件，不运行项目代码。扫描件由 Agent 查看原页，受限或缺失的资料会单列说明。

Attach your files or provide a GitHub repository and say what learners should achieve. No prebuilt syllabus or platform upload is required. Once the audience is confirmed, the agent checks the original hierarchy, asks about consequential ambiguity, then maps the smallest teachable units to lessons. Ask for separate courses, one integrated course, a primary source with supplements or a custom path. For an outline only, say so explicitly.

### 从完整板书开始 / Teach from the finished board

先运行 `prepare`，按本次原件或目标安排学习起点、方法联系、难点和必要互动，预留一个新情境用来检验迁移。重做时隔离旧课件。写好 Markdown 初稿后用 `deepen` 打开板书预览，从初学、复习和迁移三个角度修订，核对图表的实际反馈。备课、初稿和修订记录留在作者工作区。运行 `guide` 按板书自身的标题树确定讲解范围，保留层次、引入、表格和推导。板书把前置知识、原理、例证和使用条件连起来，跨案例归纳方法并用新情境检验。同一任务的步骤保持连续，延伸分析放在任务完成后。原目录课也可按章节输出有序单课、离线预览和学习路线。

新课左侧用固定短句推进。每课从 `开始讲第一节` 起，后续每段主讲都用 `继续讲下一节`，同节续讲也一样。最后用 `请总结这节课` 收束。老师主动点明正在讲哪段板书、如何接上一步。用 `listen` 核对完整主线。讲透当前内容后，有值得深究的疑问才由学生追问，老师答完再继续。整课可以零追问。

Use `prepare` to plan the lesson from the current material or goal. Draft a standalone Markdown board. Use `deepen` to inspect its rendered state, test a fresh application and revise before teaching. The guide follows its heading tree. The ordered package includes a browsable offline index. Existing lessons keep their previous scripts.

Each new English lesson opens with `Start the first section.` Every later explanation follows `Continue to the next section.` even when a section takes several turns. The teacher connects each step to the board. After the teacher finishes a section, an optional student question can explore a difficulty. The teacher answers before moving on. The final request is `Please summarize this lesson.` See the [Chinese, English and French prompts](references/teaching.md).

[备课与深化](references/workshop.md) · [板书写作](references/author.md) · [交互图表](references/charts.md) · [条件与依赖](references/relations.md) · [讲解与追问](references/teaching.md) · [文件与命令](references/build.md)

### 出处由创作者决定 / Choose which sources learners see

用户明确用途后，Agent 会确认学生应看到哪些可选出处。许可或引用要求的署名需保留。已经说清的选择会直接采用。只说“部分显示”时，Agent 会追问具体内容。题干、答案和解析可以分开处理，也可以限定书名、页码、题号、章节或图表。

- **全部显示**　“各段标明参考资料，题目、答案、解析分别标明对应的书名和页码。”
- **部分显示**　“只给《五三高考》的题干标书名和页码，答案与解析照常讲，不标出处。”
- **不显示**　“学生看到的课里不标任何出处。备课时照常核对原题和答案。”

The agent confirms which optional references to show. Required attribution remains visible. For a partial choice, specify the content and details to show. For example, cite the book and page for questions only. Answer keys and solution notes remain available for author verification without exposing their locations to learners. Keep the author workspace private.

[出处规则与课稿示例 / Citation examples](references/citations.md)

[资料分析与规划示例 / Planning examples](references/planning.md)

## Use the skill

Attach one or more files or give their paths. On an interactive Mac you can ask the agent to open a file picker. Use `/openclass-course` in Claude Code or `$openclass-course` in Codex.

> /openclass-course 用这三份讲义、练习和答案，给刚开始学运动学的高中生制作前两节课。讲解后接同节训练。用可拖动的时间轴展示速度和位移，逐题讲透并补难点追问。

> $openclass-course Inspect this .ridoc file. List the lessons, then explain the first lesson in its actual teaching order. Identify the question that introduces the interactive chart.

The agent reads the source pages, authors the lessons and checks the explanations. The scripts verify source identities, coverage links, formulas, rendered controls and native replay. They have no model provider configuration. Host model usage and file handling depend on your agent.

### Runtime

The agent can run setup from the skill directory. For inspection alone use `python3 scripts/course.py setup --reader-only` with Git and Python 3.11+. For full authoring use macOS, Linux or WSL2 with Git, Python 3.13+, Node.js 22.19+ and npm.

```sh
python3 scripts/course.py setup
python3 scripts/course.py doctor
```

The Git checkout also includes these synthetic course checks. The standalone ZIP contains just the skill.

```sh
python3 tests/studio_author.py
python3 tests/smoke.py
python3 tests/review_flow.py
python3 tests/publication.py
```

Initial setup downloads pinned public revisions of [OpenClass Studio](https://github.com/Qianhao-Li/openclass-studio) and [Agent Package Specification](https://github.com/Qianhao-Li/agent-package-spec), their dependencies and Chromium. It uses the user cache, normally `~/.cache/openclass-course`. Setup uses one public Studio revision for boards and dialogue. To use a prepared checkout, set `OPENCLASS_ROOT`. To select a separate compatible board runtime, set `OPENCLASS_BOARD_ROOT`. Use `XDG_CACHE_HOME` to select another cache root. On a minimal Linux installation install the system libraries required by Playwright. The build and inspection tools run locally after setup. No private repository, OpenClass account or provider key is required to build a course.

## What learners receive

- The ordered course package and individual lessons in native `.ridoc` format, a lesson directory and a study guide. The builder uses a blank initial Board, a completed Board and a sequence of teaching prompts, explanations, optional follow-ups and a summary.
- Tables for exact readings, plots for comparisons, adjustable parameters for supported relationships and seekable processes when intermediate states matter. Choose a representation for the observation it enables. See [visual authoring](references/visuals.md) and [a working process specification](references/process.json).
- To open the native file, sign in to [OpenClass](https://open-classes.com/), open **Profile → Projects → Upload .ridoc**, and choose the course package. You can also import it in local Studio. Local generation does not automatically upload or publish a course.

## How another agent reads the course

The [RIDOC mapping](https://github.com/Qianhao-Li/agent-package-spec/blob/main/profiles/openclass.lesson/ridoc-v3-mapping.md) describes the native archive. The [teaching script guide](https://github.com/Qianhao-Li/agent-package-spec/blob/main/profiles/openclass.lesson/course-scripts.md) explains the event graph, branch order and the difference between a recorded event and the displayed Board.

```sh
python3 scripts/course.py inspect lesson.ridoc
python3 scripts/course.py inspect lesson.ridoc --lesson LESSON_ID --include-text
python3 scripts/course.py convert lesson.ridoc lesson.agentpkg
```

Inspection supports RIDOC 3.0–3.8. Optional conversion to the `openclass.lesson` interchange profile also supports legacy RIDOC 1.0. It retains the original members. Review names, messages, source references and media before sharing. Keep the original `.ridoc` for native import.

## Authoring references

[制课与验收](references/build.md) · [课程脚本](references/ridoc.md) · [图表与交互](references/visuals.md) · [打开和发布](references/publish.md)

## License

[MIT](LICENSE) for this skill. The public reader is Apache-2.0 and OpenClass Studio is MIT. Their dependencies, bundled viewers and your course materials retain their respective licenses.
