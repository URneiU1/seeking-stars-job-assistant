# Job Assistant

[简体中文](README.zh-CN.md) | English

A local-first Codex skill and standalone Python CLI for managing a job search
without launching a desktop app or running a background service.

It stores resume text, job listings, match results, application status, and
draft greetings in a local SQLite database. It can also generate a static HTML
dashboard that opens directly in a browser.

## Why Use It

- Keep resume and job-search data on your machine.
- Sort collected jobs with a deterministic offline heuristic.
- Ask Codex to review selected resume/job pairs and persist semantic scores.
- Track application progress in one local database.
- Prepare greeting drafts without sending messages automatically.
- Generate a dashboard without a server, daemon, cloud API, or userscript.

## Application Scenarios

### Private job-search workspace

Import your resume text, collect roles from multiple job boards, and maintain a
local shortlist without uploading your resume to another service.

### BOSS直聘 listing review

Use an authenticated browser session to read a visible listing, review the
extracted fields, then save the approved data locally. The skill does not
install a userscript or click send/apply controls automatically.

### Offline first-pass ranking

Run the heuristic matcher across many listings before spending model time on
the most relevant roles.

### Codex-assisted semantic review

Let Codex analyze a selected resume and job description, then store a score,
matched keywords, missing keywords, and a rationale for later review.

### Application pipeline tracking

Track roles from `collected` to `shortlisted`, `prepared`, `applied`,
`interview`, `offer`, `rejected`, or `archived`.

## Privacy Model

By default, the CLI writes only to:

```text
~/.job-assistant/
├── career.db
└── dashboard.html
```

The CLI has no network client, no telemetry, and no API-key configuration.
Codex semantic reviews are written only when you explicitly invoke
`match-set`. Draft greetings are never sent by the CLI.

## Requirements

- Python 3.10 or newer
- Git
- Codex CLI if you want automatic skill discovery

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

$CLI resume-analysis-set \
  --resume-id 1 \
  --text "Backend profile with Python, SQL, and API experience."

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
  --rationale "Strong backend overlap; deployment experience is not explicit."

$CLI greeting-create --job-id 1 --candidate-name "Hello"
$CLI job-status --job-id 1 --status shortlisted --note "Review before applying"
$CLI dashboard
```

Open `~/.job-assistant/dashboard.html` in your browser.

## Commands

| Command | Purpose |
| --- | --- |
| `init` | Initialize the local SQLite database |
| `resume-add` | Import plain-text resume content |
| `resume-list` | List imported resumes |
| `resume-analysis-set` | Store a Codex-generated resume analysis |
| `job-add` | Add one listing manually |
| `job-add-json` | Import one or more listings from JSON |
| `job-list` | List jobs, optionally filtered by status |
| `match-run` | Run deterministic offline heuristic matching |
| `match-set` | Save a Codex semantic review |
| `job-status` | Update pipeline status and notes |
| `greeting-create` | Generate a local draft greeting |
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

## Test

```bash
python3 scripts/test-job-assistant.py
```

Expected output:

```text
job assistant e2e: ok
```

## Limitations

- Resume input is plain UTF-8 text. Extract text from PDF or DOCX first.
- The CLI does not log in to job boards.
- The CLI does not send applications or messages.
- Live browser collection depends on your browser tool and authenticated
  session.
- The dashboard is static; regenerate it after updates.

## Disclaimer

This community project is not affiliated with BOSS直聘 or any third-party
desktop application. Follow each job board's terms of service and review every
outbound action before confirming it.

## License

[MIT](LICENSE)
