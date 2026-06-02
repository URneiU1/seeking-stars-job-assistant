# Seeking Stars Job Assistant

简体中文 | [English](README.md)

一个本地优先的 Codex skill 和独立 Python CLI。它用于管理求职流程，不需要启动桌面
App，也不需要运行后台服务。

它会将简历文本、岗位信息、匹配结果、投递状态和沟通话术草稿保存到本地 SQLite
数据库，并生成可直接在浏览器打开的静态 HTML 看板。

## 为什么使用

- 简历和求职数据默认只保存在本机。
- 使用确定性的离线启发式算法批量初筛岗位。
- 让 Codex 复核重点岗位，并保存语义评分和理由。
- 在一个本地数据库中维护完整投递进度。
- 生成待确认沟通话术，不自动发送消息。
- 不依赖服务器、daemon、云 API 或 userscript。

## 应用场景

### 私密的本地求职工作区

导入简历文本，从多个招聘平台采集岗位，并在本地维护 shortlist，无需把简历上传到
额外的第三方服务。

### BOSS直聘岗位复核

通过已登录的浏览器会话读取当前可见岗位。确认提取字段后，再保存到本地。skill 不会
安装 userscript，也不会自动点击发送或投递按钮。

### 离线批量初筛

先用启发式匹配筛选大量岗位，再让 Codex 对最值得关注的岗位做语义复核。

### Codex 语义匹配复核

让 Codex 阅读简历和岗位描述，保存评分、匹配关键词、缺失关键词和复核理由，便于后续
决策。

### 投递流程跟踪

跟踪岗位状态：`collected`、`shortlisted`、`prepared`、`applied`、`interview`、
`offer`、`rejected`、`archived`。

## 隐私模型

默认情况下，CLI 只写入：

```text
~/.seeking-stars-skill/
├── career.db
└── dashboard.html
```

CLI 没有网络客户端、遥测或 API Key 配置。只有明确调用 `match-set` 时，Codex 语义
复核才会写入本地数据库。CLI 生成的话术始终只是草稿。

## 环境要求

- Python 3.10 或更高版本
- Git
- 如果需要 Codex 自动发现 skill，则需要 Codex CLI

运行时只使用 Python 标准库。

## 作为 Codex Skill 安装

### macOS

```bash
mkdir -p "$HOME/.codex/skills"
git clone https://github.com/URneiU1/seeking-stars-job-assistant.git \
  "$HOME/.codex/skills/seeking-stars-job-assistant"
chmod +x "$HOME/.codex/skills/seeking-stars-job-assistant/scripts/"*.py
"$HOME/.codex/skills/seeking-stars-job-assistant/scripts/local-assistant.py" init
```

### Windows PowerShell

```powershell
New-Item -ItemType Directory -Force "$HOME\.codex\skills" | Out-Null
git clone https://github.com/URneiU1/seeking-stars-job-assistant.git `
  "$HOME\.codex\skills\seeking-stars-job-assistant"
py "$HOME\.codex\skills\seeking-stars-job-assistant\scripts\local-assistant.py" init
```

安装后重启 Codex，让 skill 列表刷新。

## 作为独立 CLI 安装

将仓库克隆到任意目录，然后直接调用 Python 脚本。

### macOS

```bash
git clone https://github.com/URneiU1/seeking-stars-job-assistant.git
cd seeking-stars-job-assistant
python3 scripts/local-assistant.py init
```

### Windows PowerShell

```powershell
git clone https://github.com/URneiU1/seeking-stars-job-assistant.git
Set-Location seeking-stars-job-assistant
py scripts\local-assistant.py init
```

## 配置

无需配置文件。默认数据目录为 `~/.seeking-stars-skill`。

如果需要将数据放到加密磁盘或独立测试目录，可设置 `SEEKING_STARS_HOME`。

### macOS

```bash
export SEEKING_STARS_HOME="$HOME/Documents/private-job-search"
python3 scripts/local-assistant.py init
```

### Windows PowerShell

```powershell
$env:SEEKING_STARS_HOME = "$HOME\Documents\private-job-search"
py scripts\local-assistant.py init
```

## 快速开始

以下示例使用 macOS/Linux 语法。Windows 用户请将 `python3` 替换为 `py`，并使用
Windows 路径。

```bash
CLI="python3 scripts/local-assistant.py"

$CLI init

$CLI resume-add \
  --title "后端简历" \
  --file ~/Documents/resume.txt

$CLI resume-analysis-set \
  --resume-id 1 \
  --text "后端方向，具备 Python、SQL 和 API 开发经验。"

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
  --rationale "后端能力匹配度较高，但需要确认生产部署经验。"

$CLI greeting-create --job-id 1 --candidate-name "您好"
$CLI job-status --job-id 1 --status shortlisted --note "投递前复核"
$CLI dashboard
```

在浏览器中打开 `~/.seeking-stars-skill/dashboard.html`。

## 命令列表

| 命令 | 用途 |
| --- | --- |
| `init` | 初始化本地 SQLite 数据库 |
| `resume-add` | 导入纯文本简历 |
| `resume-list` | 查看已导入简历 |
| `resume-analysis-set` | 保存 Codex 生成的简历分析 |
| `job-add` | 手动添加一个岗位 |
| `job-add-json` | 通过 JSON 导入一个或多个岗位 |
| `job-list` | 查看岗位，可按状态过滤 |
| `match-run` | 执行确定性的离线启发式匹配 |
| `match-set` | 保存 Codex 语义复核 |
| `job-status` | 更新投递状态和备注 |
| `greeting-create` | 生成本地沟通话术草稿 |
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

## 测试

```bash
python3 scripts/test-local-assistant.py
```

预期输出：

```text
local assistant e2e: ok
```

## 当前限制

- 简历输入必须是 UTF-8 纯文本。PDF 或 DOCX 请先提取文本。
- CLI 不会登录招聘平台。
- CLI 不会自动发送投递或消息。
- 浏览器实时采集依赖用户自己的浏览器工具和已登录会话。
- 看板是静态文件，数据更新后需要重新生成。

## 免责声明

这是社区开源项目，与 BOSS直聘或任何第三方桌面应用无关联。请遵守招聘平台服务条款，
并在确认前复核所有对外操作。

## License

[MIT](LICENSE)
