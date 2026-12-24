# Markdown Task Audit

An offline, read-only command-line tool for auditing Markdown checklists. It
finds overdue, upcoming, unfinished and malformed tasks across explicitly
selected notes, and emits a human-readable report or JSON for automation.
It uses only the Python 3.10+ standard library, does not modify inputs, and
does not contact any server.

## Quick start

Try the included synthetic `examples/sample.md` (or create your own UTF-8 Markdown file):

~~~markdown
- [ ] Review the demo @due(2030-04-10)
- [x] Create a synthetic example @due(2030-04-09)
- [ ] Add help text
- [ ] Publish release notes @due(2030-04-18)
~~~

Audit relative to a reproducible reference date:

~~~sh
python3 markdown_task_audit.py examples/sample.md --today 2030-04-12 --days 7
~~~

JSON report (multiple explicit input files are supported):

~~~sh
python3 markdown_task_audit.py sample.md backlog.md --format json
~~~

Gate a local workflow on overdue tasks:

~~~sh
python3 markdown_task_audit.py sample.md --fail-overdue
~~~

### Dates and statuses

A task is a Markdown checklist bullet using `- [ ]`, `- [x]`, `* [ ]`,
`+ [ ]`, or a numbered list marker such as `1. [ ]` / `1) [x]`.
Nested task bullets are allowed. At most one case-sensitive
`@due(YYYY-MM-DD)` marker is allowed, anywhere in its task text. Dates
must be real Gregorian calendar dates (including leap-year validation).

| Status | Meaning |
|---|---|
| overdue | Unchecked, due before the reference date |
| today | Unchecked, due on the reference date |
| upcoming | Unchecked, due within the next N calendar days (inclusive) |
| later | Unchecked, due after the upcoming window |
| unscheduled | Unchecked, no due marker |
| done | Checked and date marker, if present, valid |
| invalid | Malformed/duplicate recognized `@due` syntax or impossible date |

`--today` defaults to the machine's local calendar date, not UTC.
`--days` defaults to 7 (0 disables the upcoming window). Output preserves
argument order and source line order. JSON includes the reference date,
window length, summary counts, source file arguments, line numbers, text,
due dates, checked state, status, and validation errors.

Exit codes: **0** report produced normally; **1** overdue tasks when
`--fail-overdue` is specified; **2** malformed due markers, input or
argument errors (a report is still produced for malformed markers).

### Privacy and scope

Only the files you explicitly supply are read. Directories, leaf symlink
inputs, duplicate file paths and invalid UTF-8 are refused; there is no
recursive discovery or writing. The report contains task text and the file
names you supplied. Inspect it before sharing or committing it; do not
redirect it over an input file.

This is a small line-oriented parser, not a full CommonMark implementation.
It skips backtick/tilde fenced code blocks; indented code blocks, raw HTML,
blockquotes, inline-code delimiters, arbitrary escaping and multi-line task
text are not parsed structurally. Only the exact case-sensitive `@due` keyword is recognized. Due markers within task text are always
interpreted as metadata; tasks in indented code may be falsely recognized.
The tool loads the explicitly provided files into memory and is intended
for ordinary notes. It does not synchronize calendars or send reminders.

## 中文说明

**Markdown Task Audit** 是用于 Markdown 待办清单的纯本地审计工具。
支持多个明确指定的 UTF-8 文件，识别逾期、当天到期、近期到期、远期、
无截止日期、完成或日期错误的任务，可输出文本或 JSON。

任务示例：`- [ ] 完成演示 @due(2030-04-10)`。
截止日期采用真实公历 `YYYY-MM-DD`，每项最多一个标记；
`--today` 指定审计基准日，`--days` 控制近期窗口（默认 7 天，包含边界）。
`--fail-overdue` 遇到未完成的逾期任务返回退出码 1，
日期标记错误或输入错误优先返回 2。

~~~sh
python3 markdown_task_audit.py sample.md --today 2030-04-12 --format json
~~~

只读取明确指定的普通文件，不递归、不联网、不修改原文件。
输出包含任务原文、路径参数及行号，分享前请人工检查；不要通过 shell
重定向覆盖输入文件。本工具仅支持文档所述 Markdown 子集，跳过围栏代码块，
不能完整解析缩进代码、内嵌代码、HTML、引用块及多行任务，不是日历提醒应用。

## Tests / 测试

~~~sh
python3 -m unittest discover -s tests -v
~~~

MIT License. / MIT 开源许可。
