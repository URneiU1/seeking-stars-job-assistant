# Job Assistant

[简体中文](README.zh-CN.md) | English

A local-first Codex skill and standalone Python CLI for managing a job search
without launching a desktop app or running a background service.

It stores resume text, job listings, match results, application status, and
draft greetings in a local SQLite database. It can also generate a static HTML
dashboard that opens directly in a browser.

## Why Use It

- Keep resume and job-search data on your machine.
- Generate a six-dimension local resume baseline and save Codex reviews.
- Store STAR-method resume rewrites as versioned drafts.
- Sort collected jobs with a deterministic offline heuristic.
- Ask Codex to review selected resume/job pairs and persist semantic scores.
- Track application progress in one local database.
- Prepare batch outreach drafts with an explicit per-task confirmation queue.
- Measure outreach progress and reply rate.
- Generate a dashboard without a server, daemon, or cloud API.
- Optionally use the reviewed local BOSS connector for JSON export and one
  explicitly confirmed chat send.

## Application Scenarios

### Private job-search workspace

Import your resume text, collect roles from multiple job boards, and maintain a
local shortlist without uploading your resume to another service.

### BOSS直聘 listing review

Use an authenticated browser session to read visible listings, review the
extracted fields, then save the approved data locally. The optional local
connector exports JSON without a background service.

### Offline first-pass ranking

Run the heuristic matcher across many listings before spending model time on
the most relevant roles.

### Codex-assisted semantic review

Let Codex analyze a selected resume and job description, then store a score,
matched keywords, missing keywords, and a rationale for later review.

### Application pipeline tracking

Track roles from `collected` to `shortlisted`, `prepared`, `applied`,
`interview`, `offer`, `rejected`, or `archived`.

### Confirmed outreach workflow

Prepare a batch of greeting drafts, confirm each outbound task separately,
record externally performed sends, and measure recruiter reply rate.

## Desktop Feature Mapping

| Desktop-style capability | Local implementation |
| --- | --- |
| Six-dimension AI resume analysis | `resume-analyze`, then optional Codex review via `resume-analysis-set` |
| AI resume optimization with STAR | Codex rewrite saved with `resume-optimize-set` |
| Job application tracking | `job-status`, `job-history`, `stats`, and the static dashboard |
| BOSS listing collection | Browser extraction or optional local connector export, then `job-collect-json` |
| Intelligent job matching | `match-run` prefilter plus Codex review via `match-set` |
| Bulk greeting workflow | `outreach-queue`, explicit per-task `outreach-confirm`, `outreach-export`, one confirmed browser action, `outreach-mark` |
| Outreach visualization | Dashboard metrics and `stats`, including reply rate |
| AI settings | Optional `ai-config-set`, `ai-config-show`, and `ai-config-test` |

## Privacy Model

By default, the CLI writes only to:

```text
~/.job-assistant/
├── career.db
├── dashboard.html
└── ai-config.json       # optional; never contains the API key
```

The default workflow has no telemetry and does not upload resumes. Optional AI
connection testing is the only built-in network request. The config stores the
name of an API-key environment variable, never the key itself. Codex semantic
reviews are written only when you explicitly invoke `resume-analysis-set` or
`match-set`. Draft greetings are never sent by the CLI.

The optional browser connector is the reviewed
[`assets/job-assistant-boss.user.js`](assets/job-assistant-boss.user.js) file
in this repository. It has no userscript grants, telemetry, local service, or
resume and API-key access. It can export visible BOSS listings and click one
chat send only after loading one CLI-exported `confirmed` task and showing a
browser confirmation dialog.

## Requirements

- Python 3.10 or newer
- Git
- Codex CLI if you want automatic skill discovery
- ScriptCat or Tampermonkey only if you want the optional BOSS browser connector
- Node.js 18 or newer only if you want to run the connector development test

The runtime uses only the Python standard library.

## Install as a Codex Skill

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

Restart Codex after installation so the skill list refreshes.

## Install as a Standalone CLI

Clone the repository anywhere and call the Python script directly.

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

## Configuration

No configuration file is required. The default data directory is
`~/.job-assistant`.

Set `JOB_ASSISTANT_HOME` when you want a different location, such as an
encrypted volume or an isolated test directory.

For compatibility with the previous project name, the CLI still reads
`SEEKING_STARS_HOME`. If no environment variable is set and an existing
`~/.seeking-stars-skill` directory is found, it is reused automatically.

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

## Quick Start

The examples below use macOS/Linux syntax. On Windows, replace `python3` with
`py` and use Windows paths.

```bash
CLI="python3 scripts/job-assistant.py"

$CLI init

$CLI resume-add \
  --title "Backend Resume" \
  --file ~/Documents/resume.txt

$CLI resume-analyze --resume-id 1

$CLI resume-analysis-set \
  --resume-id 1 \
  --text "Backend profile with Python, SQL, and API experience." \
  --scores-json '{"completeness":82,"clarity":86,"impact":74,"relevance":91,"structure":80,"keywords":89}' \
  --highlights "Clear backend focus,Strong API evidence" \
  --weaknesses "Add production metrics"

$CLI resume-optimize-set \
  --resume-id 1 \
  --text "Situation: legacy API. Task: improve latency. Action: optimized SQL. Result: reduced latency by 35%." \
  --notes "Rewritten with STAR structure."

$CLI job-add \
  --title "Backend Engineer" \
  --company "Example Tech" \
  --location "Remote" \
  --salary "20k-30k" \
  --url "https://example.com/jobs/backend" \
  --description "Build Python API services with SQL and Docker."

$CLI match-run --resume-id 1

$CLI match-set \
  --job-id 1 \
  --resume-id 1 \
  --score 88 \
  --matched-keywords "Python,SQL,API design" \
  --missing-keywords "deployment" \
  --rationale "Strong backend overlap; deployment experience is not explicit." \
  --advice "Prioritize this role and prepare a deployment example."

$CLI greeting-create --job-id 1 --candidate-name "Hello"
$CLI job-status --job-id 1 --status shortlisted --note "Review before applying"
$CLI outreach-queue --job-ids 1 --resume-id 1
$CLI outreach-list --status queued
$CLI dashboard
```

Open `~/.job-assistant/dashboard.html` in your browser.

## Commands

| Command | Purpose |
| --- | --- |
| `init` | Initialize the local SQLite database |
| `resume-add` | Import plain-text resume content |
| `resume-list` | List imported resumes |
| `resume-analyze` | Run local six-dimension resume analysis |
| `resume-analysis-set` | Store a Codex-generated resume analysis |
| `resume-analysis-show` | Show a saved six-dimension analysis |
| `resume-optimize-set` | Save one STAR-optimized resume draft |
| `resume-optimize-list` | List saved resume optimization versions |
| `job-add` | Add one listing manually |
| `job-add-json` | Import one or more listings from JSON |
| `job-collect-json` | Import browser-collected listings with URL deduplication |
| `job-list` | List jobs, optionally filtered by status |
| `match-run` | Run deterministic offline heuristic matching |
| `match-set` | Save a Codex semantic review |
| `job-status` | Update pipeline status and notes |
| `job-history` | Show a listing's local status history |
| `stats` | Show pipeline, outreach, and reply-rate statistics |
| `greeting-create` | Generate a local draft greeting |
| `outreach-queue` | Prepare a batch of local greeting drafts |
| `outreach-list` | List outreach tasks |
| `outreach-confirm` | Confirm one outbound task |
| `outreach-next` | Read the next confirmed task |
| `outreach-export` | Export one confirmed browser task without resume data or secrets |
| `outreach-mark` | Record a sent, replied, failed, or skipped task |
| `ai-config-set` | Save optional OpenAI-compatible settings without a secret |
| `ai-config-show` | Show optional AI settings |
| `ai-config-test` | Test the optional provider connection |
| `dashboard` | Render the static HTML dashboard |

See [references/local-workflow.md](references/local-workflow.md) for detailed
examples and the browser-assisted collection procedure.

## Matching Methods

`match-run` stores a `heuristic` score based on local keyword overlap. It is
useful for sorting, not as a hiring prediction.

`match-set` stores a `codex-semantic` review generated after Codex reads the
resume and listing text. Running `match-run` again does not overwrite an
existing semantic review.

## Browser Collection Safety

When collecting from an authenticated job board:

1. Read only the visible title, company, location, salary, URL, and job
   description.
2. Show the extracted fields before writing them locally.
3. Ask for confirmation before saving them.
4. Treat greeting messages as drafts.
5. Never click send, apply, greet, or upload-resume controls without a separate
   explicit confirmation.

## Optional BOSS Browser Connector

The CLI workflow works without a browser extension. For one-click JSON export
and a confirmed chat send, install ScriptCat or Tampermonkey in your browser
and import [`assets/job-assistant-boss.user.js`](assets/job-assistant-boss.user.js).
The same connector file works on macOS and Windows.

To collect listings:

1. Open a logged-in BOSS listing or search page.
2. Use `导出当前岗位` or `导出当前页岗位` in the local connector panel.
3. Review the downloaded JSON.
4. Import it with `$CLI job-collect-json --file /path/to/download.json`.

To send one confirmed greeting:

```bash
$CLI outreach-confirm --outreach-id 1
$CLI outreach-export --outreach-id 1 --output /private/tmp/outreach-1.json
```

On Windows PowerShell, call `py scripts\job-assistant.py` and use
`--output "$env:TEMP\outreach-1.json"`.

Load that JSON in the connector panel, click `发送当前已确认话术`, and approve the
browser dialog. Then record the result:

```bash
$CLI outreach-mark --outreach-id 1 --status sent
```

Do not install third-party BOSS automation scripts. The repository connector
does not provide unattended batch sending or automatic applications.

## Optional AI Provider

Codex can perform semantic reviews without configuring an external provider.
To test an optional SiliconFlow or OpenAI-compatible endpoint:

```bash
export SILICONFLOW_API_KEY="set-this-outside-chat"
$CLI ai-config-set \
  --provider siliconflow \
  --base-url https://api.siliconflow.cn/v1 \
  --model your-model-name \
  --api-key-env SILICONFLOW_API_KEY
$CLI ai-config-test
```

The CLI stores only `SILICONFLOW_API_KEY`, not its value. HTTPS is required
except for localhost development endpoints.

## Test

```bash
python3 scripts/test-job-assistant.py
node scripts/test-boss-connector.js
```

Expected output includes:

```text
job assistant e2e: ok
boss connector e2e: ok
```

## Limitations

- Resume input is plain UTF-8 text. Extract text from PDF or DOCX first.
- The CLI does not log in to job boards.
- The CLI does not send applications or messages. The optional connector can
  click one BOSS chat send after two explicit confirmations.
- Bulk outreach is a preparation, confirmation, and result-recording workflow;
  any browser send remains an explicitly confirmed external action.
- Live browser actions depend on an authenticated BOSS session and may require
  selector updates when BOSS changes its pages.
- The dashboard is static; regenerate it after updates.

## Disclaimer

This community project is not affiliated with BOSS直聘 or any third-party
desktop application. Follow each job board's terms of service and review every
outbound action before confirming it.

## License

[MIT](LICENSE)
