# OpenClass Course

Turn selected books, lesson notes and exercises into **editable OpenClass courses**. This [Agent Skill](https://agentskills.io/specification) also reads the teaching sequence of an existing RIDOC file. Use it with Claude Code, Codex or another agent that can read instructions, access the selected files and run local commands.

选择教材、讲义、练习或答案，告诉 Agent 学习者和目标。它会安排课序，撰写完整板书、逐段问答和难点追问，选择合适的图表与互动，交付能在 [开放课堂](https://open-classes.com/) 打开的课程包。也可以读入已有课程，解释学生会按什么顺序学到哪些内容。

## OpenClass Course desktop plugin

[Qianhao-Li](https://github.com/Qianhao-Li) maintains the skill bundled in the OpenClass Course plugin. The plugin uses local tools to build and reopen RIDOC courses, inspect lesson sequences and convert selected courses to Agent Packages. It requires a desktop environment with local command execution. No OpenClass account is needed to build a course locally.

Use the [plugin privacy notice](PLUGIN-PRIVACY.md) to see what stays on disk, what your host agent may process and how to remove local files. The [MIT license](LICENSE) covers this project's code. Use of the optional OpenClass online service is subject to the [OpenClass terms](https://open-classes.com/terms) and [online privacy policy](https://open-classes.com/privacy).

For help, [open a GitHub issue](https://github.com/Qianhao-Li/openclass-course-skill/issues) with a minimal, anonymized example. Issues are public. Keep student details, credentials and private course files out of reports.

桌面插件使用本地工具生成课程、检查教学顺序并转换交换包。请查看[插件隐私说明](PLUGIN-PRIVACY.md)和[官网服务条款](https://open-classes.com/terms)。[问题反馈](https://github.com/Qianhao-Li/openclass-course-skill/issues)对外公开，请先移除个人信息和私有资料。

## Install

Choose your client's skill directory. The folder containing `SKILL.md` must be named `openclass-course`. Each installation command below is independent.

**Claude Code**

```sh
git clone https://github.com/Qianhao-Li/openclass-course-skill.git ~/.claude/skills/openclass-course
```

**Codex**

```sh
git clone https://github.com/Qianhao-Li/openclass-course-skill.git ~/.agents/skills/openclass-course
```

For another client, install the same folder in its supported skills directory or point the agent to [SKILL.md](SKILL.md). In environments without terminal access, an agent can prepare lesson drafts but cannot build or verify a native file.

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
python3 tests/smoke.py
```

Initial setup downloads pinned public revisions of [OpenClass Studio](https://github.com/Qianhao-Li/openclass-studio) and [Agent Package Specification](https://github.com/Qianhao-Li/agent-package-spec), their dependencies and Chromium. It uses the user cache, normally `~/.cache/openclass-course`. An existing prepared Studio checkout can be selected with `OPENCLASS_ROOT`. Use `XDG_CACHE_HOME` to select another cache root. On a minimal Linux installation install the system libraries required by Playwright. The build and inspection tools run locally after setup. No private repository, OpenClass account or provider key is required to build a course.

## What learners receive

- The ordered course package and individual lessons in native `.ridoc` format, a lesson directory and a study guide. The builder uses a blank initial Board, a completed Board and a sequence of authored questions, explanations, follow-ups and a summary.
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
