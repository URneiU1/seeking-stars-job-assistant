---
name: job-assistant
description: Local-first job search workflow with SQLite storage and a static HTML dashboard. Use when Codex needs to import and analyze resume text, produce STAR resume rewrites, collect and track BOSS直聘 or other job listings, calculate offline resume-to-job match scores, save Codex semantic reviews and advice, prepare explicitly confirmed outreach tasks, record replies, calculate outreach statistics, configure an optional OpenAI-compatible model, or render a local dashboard without running a desktop app.
---

# Job Assistant

Run the core workflow locally. Do not launch the third-party desktop app, start
a local service, upload resumes, install third-party userscripts, or send BOSS
messages by default. The reviewed repository connector is optional.

## Use the Local CLI

Set the CLI path once:

```bash
CLI="$HOME/.codex/skills/job-assistant/scripts/job-assistant.py"
```

Initialize local storage:

```bash
"$CLI" init
```

The CLI stores data under `~/.job-assistant` by default:

- `career.db`: local SQLite data
- `dashboard.html`: generated static dashboard

Read [references/local-workflow.md](references/local-workflow.md) for command
examples and the browser collection procedure.

## Follow the Default Workflow

1. Import a UTF-8 text resume with `resume-add`.
2. Run `resume-analyze` for a local six-dimension baseline. Analyze its text in
   Codex and save the structured semantic review with `resume-analysis-set`.
3. Rewrite selected resume content with the STAR method in Codex and save each
   version with `resume-optimize-set`.
4. Collect job listings manually, with `job-collect-json`, through an approved
   browser extraction, or with the optional repository connector.
5. Run `match-run` to calculate offline heuristic scores for initial sorting.
6. Review selected resume and job text in Codex and save the semantic score,
   keywords, rationale, and advice with `match-set`.
7. Use `job-status`, `job-history`, and `stats` to track progress.
8. Use `greeting-create` for one draft or `outreach-queue` for a batch.
9. Run `dashboard` after mutations to refresh the static HTML dashboard.

State which scores came from the deterministic heuristic and which semantic
reviews came from Codex. The CLI does not parse PDF or DOCX directly; extract
text first.

## Enforce Side-Effect Boundaries

Local writes are allowed after the user asks to add, import, track, or update
data. Keep these separate confirmation boundaries:

1. Before opening or inspecting an authenticated browser tab, explain the
   browser action.
2. Before writing fields extracted from a BOSS page, show the extracted listing
   and obtain confirmation.
3. Treat generated greeting messages as drafts only.
4. Never click a BOSS send, apply, greet, or upload-resume control without a
   separate explicit user confirmation for that single bounded action.
5. Never install or run third-party desktop apps or userscripts for this flow.
   Use `assets/job-assistant-boss.user.js` only when the user asks for the
   optional local connector.
6. Never request API keys in chat or use secrets bundled inside third-party
   packages.

## Collect From a Browser

Use a profile-aware browser tool for authenticated BOSS pages. Extract only:

- `title`
- `company`
- `location`
- `salary`
- `url`
- `description`

Show the extracted JSON to the user. After approval, pass it to
`job-collect-json --file -`, run `match-run`, optionally save a Codex semantic
review with `match-set`, and regenerate the dashboard. Do not install a
third-party userscript for this flow. The optional reviewed repository
connector can export the same JSON for user review.

## Prepare Outreach Safely

Use `outreach-queue --job-ids ...` to prepare a batch of local drafts. Queueing
does not send anything. Before any browser send:

1. List queued tasks with `outreach-list --status queued`.
2. Show one draft and obtain explicit confirmation for that task.
3. Run `outreach-confirm --outreach-id ...`.
4. Read it with `outreach-next`, or export a connector payload with
   `outreach-export --outreach-id ... --output ...`.
5. Only then perform one confirmed browser action. The optional connector shows
   another browser confirmation dialog and locks after one send.
6. Record the result with `outreach-mark --status sent`, `replied`, `failed`,
   or `skipped`.

Do not turn confirmation into a blanket approval for an unattended batch.

## Configure an Optional AI Provider

Codex can perform semantic work directly. Only if the user asks for an external
OpenAI-compatible provider, use `ai-config-set`. Store an environment-variable
name with `--api-key-env`; never place the secret in command arguments, chat,
the database, or the config file. Use `ai-config-test` only after the user has
set the environment variable outside chat.

## Report Results

Report the local database path, refreshed dashboard path, records changed,
matching method, and any stages deliberately skipped. Keep live BOSS sending
out of scope unless the user separately requests and confirms it.
