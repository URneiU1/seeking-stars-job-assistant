#!/usr/bin/env python3
"""Local-only job assistant with a static HTML dashboard."""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


STATUSES = (
    "collected",
    "shortlisted",
    "prepared",
    "applied",
    "interview",
    "offer",
    "rejected",
    "archived",
)
STATUS_LABELS = {
    "collected": "已采集",
    "shortlisted": "已筛选",
    "prepared": "待确认",
    "applied": "已投递",
    "interview": "面试中",
    "offer": "已录用",
    "rejected": "已拒绝",
    "archived": "已归档",
}
STOPWORDS = {
    "and",
    "are",
    "for",
    "from",
    "job",
    "our",
    "the",
    "this",
    "with",
    "you",
    "your",
    "以及",
    "任职",
    "优先",
    "公司",
    "具有",
    "岗位",
    "工作",
    "我们",
    "相关",
    "职位",
    "能力",
    "要求",
    "负责",
    "进行",
}


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def data_dir() -> Path:
    configured = os.environ.get("JOB_ASSISTANT_HOME") or os.environ.get(
        "SEEKING_STARS_HOME"
    )
    if configured:
        return Path(configured).expanduser()
    default = Path("~/.job-assistant").expanduser()
    legacy = Path("~/.seeking-stars-skill").expanduser()
    return legacy if not default.exists() and legacy.exists() else default


def db_path() -> Path:
    return data_dir() / "career.db"


def default_dashboard_path() -> Path:
    return data_dir() / "dashboard.html"


def connect() -> sqlite3.Connection:
    data_dir().mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    ensure_schema(conn)
    return conn


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS resumes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            source_path TEXT NOT NULL DEFAULT '',
            analysis TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            company TEXT NOT NULL,
            location TEXT NOT NULL DEFAULT '',
            salary TEXT NOT NULL DEFAULT '',
            url TEXT NOT NULL DEFAULT '',
            description TEXT NOT NULL DEFAULT '',
            source TEXT NOT NULL DEFAULT 'manual',
            status TEXT NOT NULL DEFAULT 'collected',
            note TEXT NOT NULL DEFAULT '',
            greeting_text TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS matches (
            job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
            resume_id INTEGER NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
            score INTEGER NOT NULL,
            matched_keywords TEXT NOT NULL,
            missing_keywords TEXT NOT NULL,
            method TEXT NOT NULL DEFAULT 'heuristic',
            rationale TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL,
            PRIMARY KEY (job_id, resume_id)
        );
        """
    )
    ensure_column(conn, "resumes", "analysis", "TEXT NOT NULL DEFAULT ''")
    ensure_column(conn, "matches", "method", "TEXT NOT NULL DEFAULT 'heuristic'")
    ensure_column(conn, "matches", "rationale", "TEXT NOT NULL DEFAULT ''")
    conn.commit()


def ensure_column(conn: sqlite3.Connection, table: str, name: str, ddl: str) -> None:
    columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
    if name not in columns:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}")


def print_json(value: Any) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def row_dict(row: sqlite3.Row) -> dict[str, Any]:
    return dict(row)


def read_text(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    return Path(path).expanduser().read_text(encoding="utf-8")


def require_nonempty(value: str, label: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError(f"{label} cannot be empty")
    return value


def add_resume(conn: sqlite3.Connection, title: str, content: str, source: str) -> int:
    title = require_nonempty(title, "resume title")
    content = require_nonempty(content, "resume content")
    cursor = conn.execute(
        """
        INSERT INTO resumes (title, content, source_path, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (title, content, source, now()),
    )
    conn.commit()
    return int(cursor.lastrowid)


def add_job(conn: sqlite3.Connection, item: dict[str, Any]) -> int:
    title = require_nonempty(str(item.get("title", "")), "job title")
    company = require_nonempty(str(item.get("company", "")), "company")
    timestamp = now()
    cursor = conn.execute(
        """
        INSERT INTO jobs (
            title, company, location, salary, url, description, source,
            status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 'collected', ?, ?)
        """,
        (
            title,
            company,
            str(item.get("location", "")).strip(),
            str(item.get("salary", "")).strip(),
            str(item.get("url", "")).strip(),
            str(item.get("description", "")).strip(),
            str(item.get("source", "manual")).strip() or "manual",
            timestamp,
            timestamp,
        ),
    )
    conn.commit()
    return int(cursor.lastrowid)


def get_resume(conn: sqlite3.Connection, resume_id: int | None) -> sqlite3.Row:
    if resume_id is None:
        row = conn.execute("SELECT * FROM resumes ORDER BY id DESC LIMIT 1").fetchone()
    else:
        row = conn.execute("SELECT * FROM resumes WHERE id = ?", (resume_id,)).fetchone()
    if row is None:
        raise ValueError("resume not found; import one with resume-add")
    return row


def get_job(conn: sqlite3.Connection, job_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if row is None:
        raise ValueError(f"job {job_id} not found")
    return row


def tokenize(text: str) -> Counter[str]:
    tokens: Counter[str] = Counter()
    for word in re.findall(r"[A-Za-z][A-Za-z0-9+#.-]{1,30}", text.lower()):
        word = word.strip(".-")
        if len(word) >= 2 and word not in STOPWORDS:
            tokens[word] += 1
    for chunk in re.findall(r"[\u4e00-\u9fff]+", text):
        for size in (2, 3, 4):
            for index in range(max(0, len(chunk) - size + 1)):
                word = chunk[index : index + size]
                if word not in STOPWORDS:
                    tokens[word] += 1
    return tokens


def term_weight(term: str) -> int:
    return max(1, min(len(term), 4))


def top_terms(terms: set[str], reference: Counter[str], limit: int = 10) -> list[str]:
    return sorted(
        terms,
        key=lambda term: (term_weight(term), reference[term], term),
        reverse=True,
    )[:limit]


def score_match(resume_text: str, job: sqlite3.Row) -> tuple[int, list[str], list[str]]:
    resume_terms = tokenize(resume_text)
    description_terms = tokenize(f"{job['title']} {job['description']}")
    title_terms = tokenize(job["title"])
    if not description_terms:
        return 0, [], []

    matched = set(description_terms) & set(resume_terms)
    missing = set(description_terms) - set(resume_terms)

    description_total = sum(term_weight(term) for term in description_terms)
    description_hit = sum(term_weight(term) for term in matched)
    title_total = sum(term_weight(term) for term in title_terms)
    title_hit = sum(term_weight(term) for term in set(title_terms) & set(resume_terms))

    description_score = 75 * description_hit / description_total
    title_score = 25 * title_hit / title_total if title_total else 0
    score = round(min(100, description_score + title_score))
    return (
        score,
        top_terms(matched, description_terms),
        top_terms(missing, description_terms),
    )


def latest_match(conn: sqlite3.Connection, job_id: int) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT matches.*, resumes.title AS resume_title
        FROM matches
        JOIN resumes ON resumes.id = matches.resume_id
        WHERE job_id = ?
        ORDER BY matches.updated_at DESC
        LIMIT 1
        """,
        (job_id,),
    ).fetchone()


def cmd_init(_args: argparse.Namespace) -> None:
    with connect():
        pass
    print_json({"database": str(db_path()), "dashboard": str(default_dashboard_path())})


def cmd_resume_add(args: argparse.Namespace) -> None:
    source = args.file or "inline"
    content = read_text(args.file) if args.file else args.text
    with connect() as conn:
        resume_id = add_resume(conn, args.title, content, source)
    print_json({"resume_id": resume_id, "title": args.title, "source": source})


def cmd_resume_list(_args: argparse.Namespace) -> None:
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT id, title, source_path, analysis != '' AS has_analysis, created_at
            FROM resumes
            ORDER BY id DESC
            """
        ).fetchall()
    print_json([row_dict(row) for row in rows])


def cmd_resume_analysis_set(args: argparse.Namespace) -> None:
    analysis = read_text(args.file) if args.file else args.text
    analysis = require_nonempty(analysis, "resume analysis")
    with connect() as conn:
        resume = get_resume(conn, args.resume_id)
        conn.execute("UPDATE resumes SET analysis = ? WHERE id = ?", (analysis, resume["id"]))
        conn.commit()
    print_json({"resume_id": resume["id"], "analysis_saved": True})


def cmd_job_add(args: argparse.Namespace) -> None:
    item = {
        "title": args.title,
        "company": args.company,
        "location": args.location,
        "salary": args.salary,
        "url": args.url,
        "description": args.description,
        "source": args.source,
    }
    with connect() as conn:
        job_id = add_job(conn, item)
    print_json({"job_id": job_id, "title": args.title, "company": args.company})


def cmd_job_add_json(args: argparse.Namespace) -> None:
    payload = json.loads(read_text(args.file))
    items = payload if isinstance(payload, list) else [payload]
    with connect() as conn:
        ids = [add_job(conn, item) for item in items]
    print_json({"job_ids": ids, "count": len(ids)})


def cmd_job_list(args: argparse.Namespace) -> None:
    query = "SELECT * FROM jobs"
    params: tuple[str, ...] = ()
    if args.status:
        query += " WHERE status = ?"
        params = (args.status,)
    query += " ORDER BY id DESC"
    with connect() as conn:
        jobs = [row_dict(row) for row in conn.execute(query, params).fetchall()]
        for job in jobs:
            match = latest_match(conn, job["id"])
            job["latest_match"] = row_dict(match) if match else None
    print_json(jobs)


def cmd_match_run(args: argparse.Namespace) -> None:
    with connect() as conn:
        resume = get_resume(conn, args.resume_id)
        jobs = conn.execute(
            "SELECT * FROM jobs WHERE status != 'archived' ORDER BY id"
        ).fetchall()
        results = []
        for job in jobs:
            score, matched, missing = score_match(resume["content"], job)
            conn.execute(
                """
                INSERT INTO matches (
                    job_id, resume_id, score, matched_keywords,
                    missing_keywords, method, rationale, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'heuristic', ?, ?)
                ON CONFLICT(job_id, resume_id) DO UPDATE SET
                    score = excluded.score,
                    matched_keywords = excluded.matched_keywords,
                    missing_keywords = excluded.missing_keywords,
                    method = excluded.method,
                    rationale = excluded.rationale,
                    updated_at = excluded.updated_at
                WHERE matches.method = 'heuristic'
                """,
                (
                    job["id"],
                    resume["id"],
                    score,
                    json.dumps(matched, ensure_ascii=False),
                    json.dumps(missing, ensure_ascii=False),
                    "Deterministic local keyword-overlap prefilter.",
                    now(),
                ),
            )
            results.append(
                {
                    "job_id": job["id"],
                    "title": job["title"],
                    "company": job["company"],
                    "score": score,
                    "matched_keywords": matched,
                    "missing_keywords": missing,
                }
            )
        conn.commit()
    results.sort(key=lambda result: (-result["score"], result["job_id"]))
    print_json({"resume_id": resume["id"], "results": results})


def split_keywords(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def cmd_match_set(args: argparse.Namespace) -> None:
    with connect() as conn:
        job = get_job(conn, args.job_id)
        resume = get_resume(conn, args.resume_id)
        matched = split_keywords(args.matched_keywords)
        missing = split_keywords(args.missing_keywords)
        conn.execute(
            """
            INSERT INTO matches (
                job_id, resume_id, score, matched_keywords,
                missing_keywords, method, rationale, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(job_id, resume_id) DO UPDATE SET
                score = excluded.score,
                matched_keywords = excluded.matched_keywords,
                missing_keywords = excluded.missing_keywords,
                method = excluded.method,
                rationale = excluded.rationale,
                updated_at = excluded.updated_at
            """,
            (
                job["id"],
                resume["id"],
                args.score,
                json.dumps(matched, ensure_ascii=False),
                json.dumps(missing, ensure_ascii=False),
                args.method,
                args.rationale,
                now(),
            ),
        )
        conn.commit()
    print_json(
        {
            "job_id": job["id"],
            "resume_id": resume["id"],
            "score": args.score,
            "method": args.method,
        }
    )


def cmd_job_status(args: argparse.Namespace) -> None:
    with connect() as conn:
        get_job(conn, args.job_id)
        conn.execute(
            "UPDATE jobs SET status = ?, note = ?, updated_at = ? WHERE id = ?",
            (args.status, args.note, now(), args.job_id),
        )
        conn.commit()
    print_json({"job_id": args.job_id, "status": args.status, "note": args.note})


def cmd_greeting_create(args: argparse.Namespace) -> None:
    with connect() as conn:
        job = get_job(conn, args.job_id)
        resume = get_resume(conn, args.resume_id)
        match = conn.execute(
            "SELECT * FROM matches WHERE job_id = ? AND resume_id = ?",
            (job["id"], resume["id"]),
        ).fetchone()
        if match is None:
            score, matched, missing = score_match(resume["content"], job)
            conn.execute(
                """
                INSERT INTO matches (
                    job_id, resume_id, score, matched_keywords,
                    missing_keywords, method, rationale, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'heuristic', ?, ?)
                """,
                (
                    job["id"],
                    resume["id"],
                    score,
                    json.dumps(matched, ensure_ascii=False),
                    json.dumps(missing, ensure_ascii=False),
                    "Deterministic local keyword-overlap prefilter.",
                    now(),
                ),
            )
        else:
            matched = json.loads(match["matched_keywords"])
        strength = "、".join(matched[:3]) or "岗位相关经验"
        greeting = args.template.format(
            candidate_name=args.candidate_name,
            job_title=job["title"],
            company=job["company"],
            strength=strength,
        )
        conn.execute(
            """
            UPDATE jobs
            SET greeting_text = ?, status = 'prepared', updated_at = ?
            WHERE id = ?
            """,
            (greeting, now(), job["id"]),
        )
        conn.commit()
    print_json({"job_id": job["id"], "status": "prepared", "greeting": greeting})


def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def render_dashboard(conn: sqlite3.Connection) -> str:
    resumes = conn.execute(
        "SELECT id, title, analysis, created_at FROM resumes ORDER BY id DESC"
    ).fetchall()
    jobs = conn.execute("SELECT * FROM jobs ORDER BY id DESC").fetchall()
    counts = Counter(row["status"] for row in jobs)
    cards = "".join(
        f'<div class="card"><strong>{counts.get(status, 0)}</strong>'
        f"<span>{esc(label)}</span></div>"
        for status, label in STATUS_LABELS.items()
    )
    rows = []
    for job in jobs:
        match = latest_match(conn, job["id"])
        score = match["score"] if match else "-"
        matched = "、".join(json.loads(match["matched_keywords"])) if match else ""
        method = match["method"] if match else ""
        rationale = match["rationale"] if match else ""
        greeting = job["greeting_text"] or "尚未生成"
        url = (
            f'<a href="{esc(job["url"])}" target="_blank" rel="noreferrer">打开</a>'
            if job["url"]
            else "-"
        )
        rows.append(
            "<tr>"
            f"<td>#{job['id']}</td>"
            f"<td><b>{esc(job['title'])}</b><small>{esc(job['company'])}</small></td>"
            f"<td>{esc(job['location'])}<small>{esc(job['salary'])}</small></td>"
            f"<td><span class=\"score\">{esc(score)}</span><small>{esc(method)}</small><small>{esc(matched)}</small></td>"
            f'<td><span class="status status-{esc(job["status"])}">'
            f'{esc(STATUS_LABELS[job["status"]])}</span></td>'
            f"<td>{url}</td>"
            f"<td><details><summary>查看</summary><p>{esc(greeting)}</p>"
            f"<p class=\"muted\">{esc(rationale)}</p>"
            f"<p class=\"muted\">{esc(job['note'])}</p></details></td>"
            "</tr>"
        )
    resume_items = "".join(
        f"<li>#{row['id']} {esc(row['title'])}<small>{esc(row['created_at'])}</small>"
        f"<details><summary>分析</summary><p>{esc(row['analysis'] or '尚未保存分析')}</p></details></li>"
        for row in resumes
    ) or "<li>尚未导入简历</li>"
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Job Assistant Local Dashboard</title>
  <style>
    :root {{ color-scheme: light; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
    body {{ margin: 0; background: #f5f7fb; color: #172033; }}
    main {{ max-width: 1200px; margin: 0 auto; padding: 32px 20px; }}
    h1 {{ margin: 0 0 6px; }} .muted, small {{ color: #697386; }}
    .cards {{ display: grid; grid-template-columns: repeat(auto-fit,minmax(120px,1fr)); gap: 10px; margin: 24px 0; }}
    .card, section {{ background: white; border: 1px solid #e6eaf0; border-radius: 12px; box-shadow: 0 4px 14px #dfe5ef66; }}
    .card {{ padding: 16px; }} .card strong {{ display:block; font-size: 26px; }} .card span {{ font-size: 13px; color:#697386; }}
    section {{ padding: 18px; margin-top: 18px; overflow-x: auto; }}
    table {{ width:100%; border-collapse: collapse; min-width: 960px; }}
    th, td {{ padding: 12px 10px; border-bottom: 1px solid #edf0f4; text-align: left; vertical-align: top; }}
    th {{ font-size: 12px; color:#697386; }} small {{ display:block; margin-top: 4px; }}
    .status {{ padding: 4px 8px; border-radius: 999px; background:#eef2ff; font-size:12px; white-space: nowrap; }}
    .status-applied, .status-interview, .status-offer {{ background:#dcfce7; }}
    .status-rejected, .status-archived {{ background:#f3f4f6; }}
    .score {{ font-weight:700; color:#2563eb; }} a {{ color:#2563eb; }}
    details p {{ max-width: 360px; white-space: pre-wrap; }} li {{ margin:8px 0; }}
  </style>
</head>
<body>
<main>
  <h1>Job Assistant Local Dashboard</h1>
  <p class="muted">本地静态看板，不连接第三方桌面 App。生成时间：{esc(now())}</p>
  <div class="cards">{cards}</div>
  <section>
    <h2>岗位追踪</h2>
    <table>
      <thead><tr><th>ID</th><th>岗位</th><th>地点 / 薪资</th><th>本地匹配</th><th>状态</th><th>链接</th><th>待确认话术</th></tr></thead>
      <tbody>{"".join(rows) or '<tr><td colspan="7">尚未采集岗位</td></tr>'}</tbody>
    </table>
  </section>
  <section><h2>简历</h2><ul>{resume_items}</ul></section>
</main>
</body>
</html>
"""


def cmd_dashboard(args: argparse.Namespace) -> None:
    output = Path(args.output).expanduser() if args.output else default_dashboard_path()
    output.parent.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        output.write_text(render_dashboard(conn), encoding="utf-8")
    print_json({"dashboard": str(output)})


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Local-only job assistant workflow; no third-party app required."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="Initialize local storage.")
    init_parser.set_defaults(func=cmd_init)

    resume_add = subparsers.add_parser("resume-add", help="Import a resume.")
    resume_add.add_argument("--title", required=True)
    resume_input = resume_add.add_mutually_exclusive_group(required=True)
    resume_input.add_argument("--file", help="UTF-8 text file path, or - for stdin.")
    resume_input.add_argument("--text", help="Inline resume text.")
    resume_add.set_defaults(func=cmd_resume_add)

    resume_list = subparsers.add_parser("resume-list", help="List imported resumes.")
    resume_list.set_defaults(func=cmd_resume_list)

    resume_analysis = subparsers.add_parser(
        "resume-analysis-set", help="Store a locally generated resume analysis."
    )
    resume_analysis.add_argument("--resume-id", required=True, type=int)
    resume_analysis_input = resume_analysis.add_mutually_exclusive_group(required=True)
    resume_analysis_input.add_argument("--file", help="UTF-8 text file path, or - for stdin.")
    resume_analysis_input.add_argument("--text", help="Inline analysis text.")
    resume_analysis.set_defaults(func=cmd_resume_analysis_set)

    job_add = subparsers.add_parser("job-add", help="Add one job listing.")
    job_add.add_argument("--title", required=True)
    job_add.add_argument("--company", required=True)
    job_add.add_argument("--location", default="")
    job_add.add_argument("--salary", default="")
    job_add.add_argument("--url", default="")
    job_add.add_argument("--description", default="")
    job_add.add_argument("--source", default="manual")
    job_add.set_defaults(func=cmd_job_add)

    job_add_json = subparsers.add_parser("job-add-json", help="Add jobs from JSON.")
    job_add_json.add_argument("--file", required=True, help="JSON file path, or - for stdin.")
    job_add_json.set_defaults(func=cmd_job_add_json)

    job_list = subparsers.add_parser("job-list", help="List tracked jobs.")
    job_list.add_argument("--status", choices=STATUSES)
    job_list.set_defaults(func=cmd_job_list)

    match_run = subparsers.add_parser("match-run", help="Run offline heuristic matching.")
    match_run.add_argument("--resume-id", type=int)
    match_run.set_defaults(func=cmd_match_run)

    match_set = subparsers.add_parser(
        "match-set", help="Store a semantic match score generated locally by Codex."
    )
    match_set.add_argument("--job-id", required=True, type=int)
    match_set.add_argument("--resume-id", required=True, type=int)
    match_set.add_argument("--score", required=True, type=int, choices=range(0, 101))
    match_set.add_argument("--matched-keywords", default="")
    match_set.add_argument("--missing-keywords", default="")
    match_set.add_argument("--method", default="codex-semantic")
    match_set.add_argument("--rationale", required=True)
    match_set.set_defaults(func=cmd_match_set)

    job_status = subparsers.add_parser("job-status", help="Update a job status.")
    job_status.add_argument("--job-id", required=True, type=int)
    job_status.add_argument("--status", required=True, choices=STATUSES)
    job_status.add_argument("--note", default="")
    job_status.set_defaults(func=cmd_job_status)

    greeting = subparsers.add_parser("greeting-create", help="Create a draft greeting.")
    greeting.add_argument("--job-id", required=True, type=int)
    greeting.add_argument("--resume-id", type=int)
    greeting.add_argument("--candidate-name", default="您好")
    greeting.add_argument(
        "--template",
        default=(
            "{candidate_name}，我对贵司的{job_title}岗位很感兴趣。"
            "我的经历与{strength}较为匹配，希望有机会进一步沟通。"
        ),
    )
    greeting.set_defaults(func=cmd_greeting_create)

    dashboard = subparsers.add_parser("dashboard", help="Generate a static dashboard.")
    dashboard.add_argument("--output")
    dashboard.set_defaults(func=cmd_dashboard)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        args.func(args)
    except (OSError, ValueError, json.JSONDecodeError, sqlite3.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
