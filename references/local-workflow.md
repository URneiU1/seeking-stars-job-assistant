# Local Workflow

This workflow replaces the third-party desktop app. It does not require a
running service, browser extension, or cloud API.

## Setup

```bash
CLI="$HOME/.codex/skills/seeking-stars-job-assistant/scripts/local-assistant.py"
"$CLI" init
```

Override the data directory only when isolation is needed:

```bash
SEEKING_STARS_HOME=/private/tmp/seeking-stars-demo "$CLI" init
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

After Codex analyzes the resume text, save its local summary:

```bash
"$CLI" resume-analysis-set --resume-id 1 --file /private/tmp/resume-analysis.txt
```

Or pipe the summary through stdin:

```bash
printf '%s' "$ANALYSIS" | "$CLI" resume-analysis-set --resume-id 1 --file -
```

The MVP does not parse PDF or DOCX directly. Extract plain text first.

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

## Collect From BOSS

Use a profile-aware browser tool after explaining the browser action:

1. Open the authenticated BOSS job detail page.
2. Read the visible title, company, location, salary, URL, and job description.
3. Show the extracted JSON to the user.
4. Ask before writing it to the local database.
5. After approval, pipe the JSON into `job-add-json --file -`.
6. Run `match-run` and `dashboard`.

Do not install third-party userscripts. Do not click greeting, application,
resume-upload, or message-send controls during collection.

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
  --rationale "Strong backend overlap; deployment experience is not explicit."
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

## Generate the Static Dashboard

```bash
"$CLI" dashboard
```

Open `~/.seeking-stars-skill/dashboard.html` in a browser when the user wants a
visual view. The file is static and needs no local server.
