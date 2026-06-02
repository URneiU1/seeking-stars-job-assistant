# Local Workflow

This workflow replaces the third-party desktop app. It does not require a
running service, browser extension, or cloud API. A reviewed local browser
connector is optional.

## Setup

```bash
CLI="$HOME/.codex/skills/job-assistant/scripts/job-assistant.py"
"$CLI" init
```

Override the data directory only when isolation is needed:

```bash
JOB_ASSISTANT_HOME=/private/tmp/job-assistant-demo "$CLI" init
```

## Import Resume Text

Use a UTF-8 text file:

```bash
"$CLI" resume-add --title "Backend Resume" --file ~/resume.txt
```

Or pipe text through stdin:

```bash
pbpaste | "$CLI" resume-add --title "Backend Resume" --file -
```

List imported resumes:

```bash
"$CLI" resume-list
```

Generate a local six-dimension baseline:

```bash
"$CLI" resume-analyze --resume-id 1
```

After Codex analyzes the resume text, save its structured local review:

```bash
"$CLI" resume-analysis-set \
  --resume-id 1 \
  --file /private/tmp/resume-analysis.txt \
  --scores-json '{"completeness":82,"clarity":86,"impact":74,"relevance":91,"structure":80,"keywords":89}' \
  --highlights "Clear backend focus,Strong API evidence" \
  --weaknesses "Add production metrics"
```

Or pipe the summary through stdin:

```bash
printf '%s' "$ANALYSIS" | "$CLI" resume-analysis-set --resume-id 1 --file -
```

The MVP does not parse PDF or DOCX directly. Extract plain text first.

Save Codex STAR-method rewrites as versioned drafts:

```bash
"$CLI" resume-optimize-set \
  --resume-id 1 \
  --file /private/tmp/resume-star-version.txt \
  --notes "Rewritten with STAR structure."

"$CLI" resume-optimize-list --resume-id 1
```

## Add Job Listings

Add one listing manually:

```bash
"$CLI" job-add \
  --title "Backend Engineer" \
  --company "Example Tech" \
  --location "Kuala Lumpur" \
  --salary "RM 8k-12k" \
  --url "https://www.zhipin.com/job_detail/example.html" \
  --description "Build Python API services and maintain SQL databases."
```

Add one or more listings from JSON:

```bash
"$CLI" job-add-json --file /private/tmp/jobs.json
```

Accepted JSON fields:

```json
{
  "title": "Backend Engineer",
  "company": "Example Tech",
  "location": "Kuala Lumpur",
  "salary": "RM 8k-12k",
  "url": "https://www.zhipin.com/job_detail/example.html",
  "description": "Build Python API services and maintain SQL databases.",
  "source": "browser"
}
```

`title` and `company` are required. Pass either one object or an array.

For browser-collected listings, use URL-deduplicated import:

```bash
"$CLI" job-collect-json --file /private/tmp/jobs.json
```

Repeated collection of the same non-empty URL refreshes the existing listing.

## Collect From BOSS

Use a profile-aware browser tool after explaining the browser action:

1. Open the authenticated BOSS job detail page.
2. Read the visible title, company, location, salary, URL, and job description.
3. Show the extracted JSON to the user.
4. Ask before writing it to the local database.
5. After approval, pipe the JSON into `job-collect-json --file -`.
6. Run `match-run` and `dashboard`.

Do not install third-party userscripts. Do not click greeting, application,
resume-upload, or message-send controls during collection.

### Optional local connector

For one-click export, install ScriptCat or Tampermonkey and import
[`../assets/job-assistant-boss.user.js`](../assets/job-assistant-boss.user.js).
It works on macOS and Windows, has no userscript grants, and does not connect to
a local service. Use `导出当前岗位` or `导出当前页岗位`, review the downloaded
JSON, then import it:

```bash
"$CLI" job-collect-json --file /path/to/download.json
```

## Match and Rank

Run local offline matching against the newest resume:

```bash
"$CLI" match-run
```

Or select a resume:

```bash
"$CLI" match-run --resume-id 1
```

The score is a deterministic keyword-overlap heuristic. It is useful for local
sorting, not as a hiring prediction or AI analysis.

After Codex reviews a selected resume and job description, save the semantic
review locally:

```bash
"$CLI" match-set \
  --job-id 1 \
  --resume-id 1 \
  --score 88 \
  --matched-keywords "Python,SQL,API design" \
  --missing-keywords "deployment" \
  --rationale "Strong backend overlap; deployment experience is not explicit." \
  --advice "Prioritize this role and prepare a deployment example."
```

The dashboard identifies each score as `heuristic` or `codex-semantic`.
Running `match-run` again keeps saved `codex-semantic` reviews intact.

## Track Applications

List all jobs:

```bash
"$CLI" job-list
```

Filter by status:

```bash
"$CLI" job-list --status shortlisted
```

Update status:

```bash
"$CLI" job-status --job-id 1 --status shortlisted --note "Review before applying"
```

Valid statuses:

`collected`, `shortlisted`, `prepared`, `applied`, `interview`, `offer`,
`rejected`, `archived`.

Show status history and pipeline statistics:

```bash
"$CLI" job-history --job-id 1
"$CLI" stats
```

## Prepare Draft Greetings

Generate a draft from local match keywords:

```bash
"$CLI" greeting-create --job-id 1 --candidate-name "您好"
```

Use a custom template when needed:

```bash
"$CLI" greeting-create \
  --job-id 1 \
  --template "{candidate_name}，我对{company}的{job_title}很感兴趣。我的{strength}经验与岗位较匹配，方便进一步沟通吗？"
```

Draft creation never sends a message. Treat every greeting as review material.

## Prepare a Confirmed Outreach Queue

Prepare drafts in a batch:

```bash
"$CLI" outreach-queue --job-ids 1,2,3 --resume-id 1
"$CLI" outreach-list --status queued
```

Before one external browser send, confirm exactly one task:

```bash
"$CLI" outreach-confirm --outreach-id 1
"$CLI" outreach-next
```

For the optional local connector, export the confirmed task:

```bash
"$CLI" outreach-export --outreach-id 1 --output /private/tmp/outreach-1.json
```

Load that JSON in the connector panel, click `发送当前已确认话术`, and approve the
browser dialog. The connector locks after one send.

After the explicitly confirmed browser action, record the result:

```bash
"$CLI" outreach-mark --outreach-id 1 --status sent
"$CLI" outreach-mark --outreach-id 1 --status replied --note "Recruiter replied"
"$CLI" stats
```

The CLI never clicks a browser send control. The optional connector clicks only
one send after loading a CLI-exported confirmed task and showing another
browser dialog. Do not treat confirmation of one task as approval for an
unattended batch.

## Configure an Optional AI Provider

Codex can perform semantic work without an external provider. If the user asks
for a SiliconFlow or OpenAI-compatible endpoint, store only the environment
variable name:

```bash
export SILICONFLOW_API_KEY="set-this-outside-chat"
"$CLI" ai-config-set \
  --provider siliconflow \
  --base-url https://api.siliconflow.cn/v1 \
  --model your-model-name \
  --api-key-env SILICONFLOW_API_KEY
"$CLI" ai-config-show
"$CLI" ai-config-test
```

Never place the secret in chat or command arguments. HTTPS is required except
for localhost development endpoints.

## Generate the Static Dashboard

```bash
"$CLI" dashboard
```

Open `~/.job-assistant/dashboard.html` in a browser when the user wants a
visual view. The file is static and needs no local server.
