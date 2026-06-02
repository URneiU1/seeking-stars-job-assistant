# Job Assistant

简体中文 | [English](README.md)

一个本地优先的 Codex skill 和独立 Python CLI。它用于管理求职流程，不需要启动桌面
App，也不需要运行后台服务。

它会将简历文本、岗位信息、匹配结果、投递状态和沟通话术草稿保存到本地 SQLite
数据库，并生成可直接在浏览器打开的静态 HTML 看板。

## 为什么使用

- 简历和求职数据默认只保存在本机。
- 生成六维本地简历基线分析，并保存 Codex 语义复核。
- 将 STAR 法则简历改写保存为多个版本。
- 使用确定性的离线启发式算法批量初筛岗位。
- 让 Codex 复核重点岗位，并保存语义评分和理由。
- 在一个本地数据库中维护完整投递进度。
- 批量生成沟通话术，并通过逐条确认队列控制外发。
- 统计海投进度和回复率。
- 不依赖服务器、daemon 或云 API。
- 可选使用仓库内经过审查的 BOSS 本地连接器，导出 JSON，并发送一条经过明确确认的话术。

## 应用场景

### 私密的本地求职工作区

导入简历文本，从多个招聘平台采集岗位，并在本地维护 shortlist，无需把简历上传到
额外的第三方服务。

### BOSS直聘岗位复核

通过已登录的浏览器会话读取当前可见岗位。确认提取字段后，再保存到本地。可选的本地
连接器无需后台服务，即可导出 JSON。

### 离线批量初筛

先用启发式匹配筛选大量岗位，再让 Codex 对最值得关注的岗位做语义复核。

### Codex 语义匹配复核

让 Codex 阅读简历和岗位描述，保存评分、匹配关键词、缺失关键词和复核理由，便于后续
决策。

### 投递流程跟踪

跟踪岗位状态：`collected`、`shortlisted`、`prepared`、`applied`、`interview`、
`offer`、`rejected`、`archived`。

### 逐条确认的海投流程

批量准备沟通话术，逐条确认外发任务，记录浏览器实际执行结果，并统计招聘方回复率。

## 桌面版功能映射

| 桌面版能力 | 本地实现 |
| --- | --- |
| 六维 AI 简历分析 | `resume-analyze`，可再通过 `resume-analysis-set` 保存 Codex 复核 |
| STAR 法则 AI 简历优化 | Codex 改写后使用 `resume-optimize-set` 保存版本 |
| 岗位投递追踪 | `job-status`、`job-history`、`stats` 和静态看板 |
| BOSS 职位采集 | 浏览器提取或可选本地连接器导出，复核后通过 `job-collect-json` 写入 |
| AI 岗位智能匹配 | `match-run` 初筛，加上 `match-set` 保存 Codex 复核 |
| 批量打招呼流程 | `outreach-queue`、逐条 `outreach-confirm`、`outreach-export`、单次浏览器执行、`outreach-mark` |
| 海投可视化统计 | 看板和 `stats`，包含回复率 |
| AI 设置 | 可选 `ai-config-set`、`ai-config-show`、`ai-config-test` |

## 隐私模型

默认情况下，CLI 只写入：

```text
~/.job-assistant/
├── career.db
├── dashboard.html
└── ai-config.json       # 可选；不会保存 API Key
```

默认流程没有遥测，也不会上传简历。可选的 AI 连接测试是唯一内置网络请求。配置文件
只保存 API Key 对应的环境变量名，不保存 Key 本身。只有明确调用
`resume-analysis-set` 或 `match-set` 时，Codex 语义复核才会写入本地数据库。CLI
生成的话术始终只是草稿。

可选浏览器连接器是仓库内经过审查的
[`assets/job-assistant-boss.user.js`](assets/job-assistant-boss.user.js)。它没有
userscript 权限、遥测、本地服务，也不读取简历或 API Key。它可以导出 BOSS 当前可见
岗位；只有加载 CLI 导出的单个 `confirmed` 任务并再次弹窗确认后，才会点击一次发送。

## 环境要求

- Python 3.10 或更高版本
- Git
- 如果需要 Codex 自动发现 skill，则需要 Codex CLI
- 只有需要可选 BOSS 浏览器连接器时，才需要 ScriptCat 或 Tampermonkey
- 只有运行连接器开发测试时，才需要 Node.js 18 或更高版本

运行时只使用 Python 标准库。

## 作为 Codex Skill 安装

### macOS

```bash
mkdir -p "$HOME/.codex/skills"
git clone https://github.com/URneiU1/job-assistant.git \
  "$HOME/.codex/skills/job-assistant"
chmod +x "$HOME/.codex/skills/job-assistant/scripts/"*.py
"$HOME/.codex/skills/job-assistant/scripts/job-assistant.py" init
```

### Windows PowerShell

```powershell
New-Item -ItemType Directory -Force "$HOME\.codex\skills" | Out-Null
git clone https://github.com/URneiU1/job-assistant.git `
  "$HOME\.codex\skills\job-assistant"
py "$HOME\.codex\skills\job-assistant\scripts\job-assistant.py" init
```

安装后重启 Codex，让 skill 列表刷新。

## 作为独立 CLI 安装

将仓库克隆到任意目录，然后直接调用 Python 脚本。

### macOS

```bash
git clone https://github.com/URneiU1/job-assistant.git
cd job-assistant
python3 scripts/job-assistant.py init
```

### Windows PowerShell

```powershell
git clone https://github.com/URneiU1/job-assistant.git
Set-Location job-assistant
py scripts\job-assistant.py init
```

## 配置

无需配置文件。默认数据目录为 `~/.job-assistant`。

如果需要将数据放到加密磁盘或独立测试目录，可设置 `JOB_ASSISTANT_HOME`。

为了兼容旧项目名称，CLI 仍会读取 `SEEKING_STARS_HOME`。如果未设置环境变量，但检测到
已有的 `~/.seeking-stars-skill` 目录，CLI 会自动继续使用原目录。

### macOS

```bash
export JOB_ASSISTANT_HOME="$HOME/Documents/private-job-search"
python3 scripts/job-assistant.py init
```

### Windows PowerShell

```powershell
$env:JOB_ASSISTANT_HOME = "$HOME\Documents\private-job-search"
py scripts\job-assistant.py init
```

## 快速开始

以下示例使用 macOS/Linux 语法。Windows 用户请将 `python3` 替换为 `py`，并使用
Windows 路径。

```bash
CLI="python3 scripts/job-assistant.py"

$CLI init

$CLI resume-add \
  --title "后端简历" \
  --file ~/Documents/resume.txt

$CLI resume-analyze --resume-id 1

$CLI resume-analysis-set \
  --resume-id 1 \
  --text "后端方向，具备 Python、SQL 和 API 开发经验。" \
  --scores-json '{"completeness":82,"clarity":86,"impact":74,"relevance":91,"structure":80,"keywords":89}' \
  --highlights "后端方向清晰,API 经验明确" \
  --weaknesses "补充生产环境指标"

$CLI resume-optimize-set \
  --resume-id 1 \
  --text "背景：旧 API 延迟较高。任务：降低延迟。行动：优化 SQL。结果：延迟降低 35%。" \
  --notes "按 STAR 法则重写。"

$CLI job-add \
  --title "后端工程师" \
  --company "示例科技" \
  --location "远程" \
  --salary "20k-30k" \
  --url "https://example.com/jobs/backend" \
  --description "负责 Python API 服务、SQL 数据库和 Docker 部署。"

$CLI match-run --resume-id 1

$CLI match-set \
  --job-id 1 \
  --resume-id 1 \
  --score 88 \
  --matched-keywords "Python,SQL,API 设计" \
  --missing-keywords "部署经验" \
  --rationale "后端能力匹配度较高，但需要确认生产部署经验。" \
  --advice "优先考虑该岗位，并准备部署案例。"

$CLI greeting-create --job-id 1 --candidate-name "您好"
$CLI job-status --job-id 1 --status shortlisted --note "投递前复核"
$CLI outreach-queue --job-ids 1 --resume-id 1
$CLI outreach-list --status queued
$CLI dashboard
```

在浏览器中打开 `~/.job-assistant/dashboard.html`。

## 命令列表

| 命令 | 用途 |
| --- | --- |
| `init` | 初始化本地 SQLite 数据库 |
| `resume-add` | 导入纯文本简历 |
| `resume-list` | 查看已导入简历 |
| `resume-analyze` | 执行本地六维简历分析 |
| `resume-analysis-set` | 保存 Codex 生成的简历分析 |
| `resume-analysis-show` | 查看六维简历分析 |
| `resume-optimize-set` | 保存一个 STAR 优化简历版本 |
| `resume-optimize-list` | 查看已保存的简历优化版本 |
| `job-add` | 手动添加一个岗位 |
| `job-add-json` | 通过 JSON 导入一个或多个岗位 |
| `job-collect-json` | 导入浏览器采集岗位，并通过 URL 去重 |
| `job-list` | 查看岗位，可按状态过滤 |
| `match-run` | 执行确定性的离线启发式匹配 |
| `match-set` | 保存 Codex 语义复核 |
| `job-status` | 更新投递状态和备注 |
| `job-history` | 查看岗位本地状态历史 |
| `stats` | 查看投递、海投和回复率统计 |
| `greeting-create` | 生成本地沟通话术草稿 |
| `outreach-queue` | 批量准备本地话术草稿 |
| `outreach-list` | 查看外发任务 |
| `outreach-confirm` | 逐条确认一个外发任务 |
| `outreach-next` | 读取下一个已确认任务 |
| `outreach-export` | 导出单个已确认浏览器任务，不包含简历或密钥 |
| `outreach-mark` | 记录已发送、已回复、失败或跳过 |
| `ai-config-set` | 保存可选 AI 设置，不保存密钥 |
| `ai-config-show` | 查看可选 AI 设置 |
| `ai-config-test` | 测试可选 AI 连接 |
| `dashboard` | 生成静态 HTML 看板 |

详细示例和浏览器辅助采集流程参见
[references/local-workflow.md](references/local-workflow.md)。

## 匹配方式

`match-run` 会保存 `heuristic` 分数，它来自本地关键词重叠算法，适合排序，不代表招聘
结果预测。

`match-set` 会保存 Codex 阅读简历和岗位描述后生成的 `codex-semantic` 复核。再次执行
`match-run` 不会覆盖已经保存的语义复核。

## 浏览器采集安全边界

从已登录招聘平台采集岗位时：

1. 只读取当前可见的岗位名称、公司、地点、薪资、URL 和岗位描述。
2. 写入本地数据库前展示提取字段。
3. 获得确认后再保存。
4. 将沟通话术视为草稿。
5. 未获得单独明确确认时，不点击发送、投递、打招呼或上传简历按钮。

## 可选 BOSS 浏览器连接器

纯 CLI 流程不依赖浏览器扩展。如需一键导出 JSON 和确认后发送一条话术，请在浏览器中
安装 ScriptCat 或 Tampermonkey，然后导入
[`assets/job-assistant-boss.user.js`](assets/job-assistant-boss.user.js)。macOS 和
Windows 使用同一个连接器文件。

采集岗位：

1. 打开已登录的 BOSS 岗位详情页或搜索页。
2. 在本地连接器面板点击 `导出当前岗位` 或 `导出当前页岗位`。
3. 复核下载的 JSON。
4. 使用 `$CLI job-collect-json --file /下载文件路径.json` 导入。

发送一条经过确认的话术：

```bash
$CLI outreach-confirm --outreach-id 1
$CLI outreach-export --outreach-id 1 --output /private/tmp/outreach-1.json
```

Windows PowerShell 请使用 `py scripts\job-assistant.py`，并将输出参数写为
`--output "$env:TEMP\outreach-1.json"`。

在连接器面板中加载该 JSON，点击 `发送当前已确认话术`，并确认浏览器弹窗。然后记录
结果：

```bash
$CLI outreach-mark --outreach-id 1 --status sent
```

不要安装第三方 BOSS 自动化脚本。仓库内连接器不提供无人值守批量发送或自动投递。

## 可选 AI Provider

不配置外部 Provider 时，Codex 仍可完成语义复核。如需测试可选的 SiliconFlow 或
OpenAI-compatible 接口：

```bash
export SILICONFLOW_API_KEY="请在聊天窗口之外设置"
$CLI ai-config-set \
  --provider siliconflow \
  --base-url https://api.siliconflow.cn/v1 \
  --model your-model-name \
  --api-key-env SILICONFLOW_API_KEY
$CLI ai-config-test
```

CLI 只保存 `SILICONFLOW_API_KEY` 这个环境变量名，不保存它的值。除本机开发地址外，
接口必须使用 HTTPS。

## 测试

```bash
python3 scripts/test-job-assistant.py
node scripts/test-boss-connector.js
```

预期输出包含：

```text
job assistant e2e: ok
boss connector e2e: ok
```

## 当前限制

- 简历输入必须是 UTF-8 纯文本。PDF 或 DOCX 请先提取文本。
- CLI 不会登录招聘平台。
- CLI 不会自动发送投递或消息。可选连接器会在两次明确确认后点击一次 BOSS 聊天发送。
- 批量海投是准备、确认和结果记录流程；任何浏览器发送仍然是经过明确确认的外部操作。
- 浏览器实时操作依赖已登录的 BOSS 会话；BOSS 页面结构变化时，可能需要更新选择器。
- 看板是静态文件，数据更新后需要重新生成。

## 免责声明

这是社区开源项目，与 BOSS直聘或任何第三方桌面应用无关联。请遵守招聘平台服务条款，
并在确认前复核所有对外操作。

## License

[MIT](LICENSE)
