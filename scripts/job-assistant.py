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
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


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
ANALYSIS_DIMENSIONS = {
    "completeness": "完整度",
    "clarity": "清晰度",
    "impact": "成果力",
    "relevance": "相关性",
    "structure": "结构",
    "keywords": "关键词",
}
OUTREACH_STATUSES = ("queued", "confirmed", "sent", "replied", "failed", "skipped")
GREETING_TEMPLATE = (
    "{candidate_name}，我对贵司的{job_title}岗位很感兴趣。"
    "我的经历与{strength}较为匹配，希望有机会进一步沟通。"
)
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


def ai_config_path() -> Path:
    return data_dir() / "ai-config.json"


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
            advice TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL,
            PRIMARY KEY (job_id, resume_id)
        );

        CREATE TABLE IF NOT EXISTS resume_analyses (
            resume_id INTEGER PRIMARY KEY REFERENCES resumes(id) ON DELETE CASCADE,
            method TEXT NOT NULL DEFAULT 'heuristic',
            scores TEXT NOT NULL,
            summary TEXT NOT NULL,
            highlights TEXT NOT NULL,
            weaknesses TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS resume_optimizations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            resume_id INTEGER NOT NULL REFERENCES resumes(id) ON DELETE CASCADE,
            content TEXT NOT NULL,
            notes TEXT NOT NULL DEFAULT '',
            method TEXT NOT NULL DEFAULT 'codex-semantic',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS job_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
            event_type TEXT NOT NULL,
            from_status TEXT NOT NULL DEFAULT '',
            to_status TEXT NOT NULL DEFAULT '',
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS outreach (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
            greeting_text TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'queued',
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            sent_at TEXT NOT NULL DEFAULT '',
            replied_at TEXT NOT NULL DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS collection_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT NOT NULL,
            imported_count INTEGER NOT NULL,
            updated_count INTEGER NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )
    ensure_column(conn, "resumes", "analysis", "TEXT NOT NULL DEFAULT ''")
    ensure_column(conn, "matches", "method", "TEXT NOT NULL DEFAULT 'heuristic'")
    ensure_column(conn, "matches", "rationale", "TEXT NOT NULL DEFAULT ''")
    ensure_column(conn, "matches", "advice", "TEXT NOT NULL DEFAULT ''")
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


def validate_ai_base_url(value: str) -> str:
    value = require_nonempty(value, "AI base URL").rstrip("/")
    parsed = urlparse(value)
    if parsed.scheme == "https" and parsed.netloc:
        return value
    if parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}:
        return value
    raise ValueError("AI base URL must use HTTPS, except for localhost development endpoints")


def load_ai_config() -> dict[str, str]:
    path = ai_config_path()
    if not path.exists():
        raise ValueError("AI config not found; run ai-config-set first")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("AI config must be a JSON object")
    return {
        "provider": require_nonempty(str(payload.get("provider", "")), "AI provider"),
        "base_url": validate_ai_base_url(str(payload.get("base_url", ""))),
        "model": require_nonempty(str(payload.get("model", "")), "AI model"),
        "api_key_env": require_nonempty(
            str(payload.get("api_key_env", "")), "AI API-key environment variable"
        ),
    }


def cmd_ai_config_set(args: argparse.Namespace) -> None:
    config = {
        "provider": require_nonempty(args.provider, "AI provider"),
        "base_url": validate_ai_base_url(args.base_url),
        "model": require_nonempty(args.model, "AI model"),
        "api_key_env": require_nonempty(args.api_key_env, "AI API-key environment variable"),
    }
    data_dir().mkdir(parents=True, exist_ok=True)
    path = ai_config_path()
    path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    path.chmod(0o600)
    print_json({"config": str(path), **config, "api_key_stored": False})


def cmd_ai_config_show(_args: argparse.Namespace) -> None:
    print_json({**load_ai_config(), "api_key_stored": False})


def test_ai_connection(
    config: dict[str, str],
    timeout: float,
    opener: Any = None,
) -> dict[str, Any]:
    api_key = os.environ.get(config["api_key_env"])
    if not api_key:
        raise ValueError(f"set {config['api_key_env']} before testing the AI connection")
    request = urllib.request.Request(
        f"{config['base_url']}/models",
        headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
    )
    try:
        with (opener or urllib.request.urlopen)(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
            payload = json.loads(body) if body else {}
    except (urllib.error.HTTPError, urllib.error.URLError) as exc:
        raise ValueError(f"AI connection test failed: {exc}") from exc
    models = payload.get("data", []) if isinstance(payload, dict) else []
    return {
        "provider": config["provider"],
        "base_url": config["base_url"],
        "model": config["model"],
        "status": "ok",
        "models_visible": len(models) if isinstance(models, list) else 0,
    }


def cmd_ai_config_test(args: argparse.Namespace) -> None:
    print_json(test_ai_connection(load_ai_config(), args.timeout))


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
    conn.execute(
        """
        INSERT INTO job_events (job_id, event_type, to_status, note, created_at)
        VALUES (?, 'collected', 'collected', ?, ?)
        """,
        (cursor.lastrowid, f"source={str(item.get('source', 'manual')).strip() or 'manual'}", now()),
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


def heuristic_match_review(score: int, matched: list[str], missing: list[str]) -> tuple[str, str]:
    strengths = "、".join(matched[:4]) or "尚未检测到直接关键词重叠"
    gaps = "、".join(missing[:4]) or "未检测到明显关键词缺口"
    rationale = f"本地关键词初筛：匹配项 {strengths}；待确认项 {gaps}。"
    if score >= 75:
        advice = "优先复核并准备针对性沟通话术；面试前补充缺失关键词对应的案例。"
    elif score >= 45:
        advice = "建议人工复核岗位要求，并在简历中突出可迁移经验后再决定是否投递。"
    else:
        advice = "当前关键词重叠较低，除非存在未写入简历的相关经验，否则暂不优先投递。"
    return rationale, advice


def clamp_score(value: int) -> int:
    return max(0, min(100, value))


def baseline_resume_analysis(content: str) -> dict[str, Any]:
    lowered = content.lower()
    tokens = tokenize(content)
    sections = sum(
        marker in lowered
        for marker in (
            "experience",
            "education",
            "skills",
            "project",
            "工作经历",
            "教育",
            "技能",
            "项目",
        )
    )
    bullet_count = len(re.findall(r"(?m)^\s*[-*•]\s+", content))
    quantified = len(re.findall(r"\b\d+(?:\.\d+)?%?\b", content))
    action_words = sum(
        lowered.count(word)
        for word in (
            "built",
            "delivered",
            "improved",
            "led",
            "optimized",
            "负责",
            "实现",
            "优化",
            "提升",
            "主导",
        )
    )
    text_length = len(content.strip())
    unique_terms = len(tokens)
    scores = {
        "completeness": clamp_score(30 + min(35, text_length // 35) + sections * 8),
        "clarity": clamp_score(42 + min(28, bullet_count * 5) + min(20, sections * 4)),
        "impact": clamp_score(28 + min(42, quantified * 10) + min(25, action_words * 4)),
        "relevance": clamp_score(35 + min(55, unique_terms)),
        "structure": clamp_score(35 + min(35, sections * 10) + min(25, bullet_count * 3)),
        "keywords": clamp_score(35 + min(60, unique_terms * 2)),
    }
    highlights = [
        f"检测到 {unique_terms} 个可用于匹配的关键词",
        f"检测到 {sections} 个常见简历栏目",
    ]
    if quantified:
        highlights.append(f"包含 {quantified} 处可量化成果")
    if action_words:
        highlights.append(f"包含 {action_words} 处行动导向表达")
    weaknesses = []
    if sections < 3:
        weaknesses.append("建议补全经历、项目、技能和教育等清晰栏目")
    if quantified < 2:
        weaknesses.append("建议增加可量化成果，例如效率、规模或增长数据")
    if bullet_count < 3:
        weaknesses.append("建议用项目符号拆分职责与成果，提升可读性")
    if action_words < 2:
        weaknesses.append("建议使用主导、实现、优化、提升等行动词")
    summary = (
        f"本地六维基线分析完成，综合分 {round(sum(scores.values()) / len(scores))}。"
        "可让 Codex 进一步复核并覆盖为语义分析。"
    )
    return {
        "method": "heuristic",
        "scores": scores,
        "summary": summary,
        "highlights": highlights,
        "weaknesses": weaknesses,
    }


def normalize_scores(payload: str) -> dict[str, int]:
    scores = json.loads(payload)
    if not isinstance(scores, dict):
        raise ValueError("scores-json must be a JSON object")
    missing = set(ANALYSIS_DIMENSIONS) - set(scores)
    if missing:
        raise ValueError(f"scores-json missing dimensions: {', '.join(sorted(missing))}")
    normalized = {}
    for name in ANALYSIS_DIMENSIONS:
        value = scores[name]
        if not isinstance(value, int) or not 0 <= value <= 100:
            raise ValueError(f"score {name} must be an integer between 0 and 100")
        normalized[name] = value
    return normalized


def save_resume_analysis(
    conn: sqlite3.Connection,
    resume_id: int,
    method: str,
    scores: dict[str, int],
    summary: str,
    highlights: list[str],
    weaknesses: list[str],
) -> None:
    conn.execute(
        """
        INSERT INTO resume_analyses (
            resume_id, method, scores, summary, highlights, weaknesses, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(resume_id) DO UPDATE SET
            method = excluded.method,
            scores = excluded.scores,
            summary = excluded.summary,
            highlights = excluded.highlights,
            weaknesses = excluded.weaknesses,
            updated_at = excluded.updated_at
        """,
        (
            resume_id,
            method,
            json.dumps(scores, ensure_ascii=False),
            summary,
            json.dumps(highlights, ensure_ascii=False),
            json.dumps(weaknesses, ensure_ascii=False),
            now(),
        ),
    )
    conn.execute("UPDATE resumes SET analysis = ? WHERE id = ?", (summary, resume_id))


def latest_resume_analysis(
    conn: sqlite3.Connection, resume_id: int
) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM resume_analyses WHERE resume_id = ?", (resume_id,)
    ).fetchone()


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
        baseline = baseline_resume_analysis(resume["content"])
        scores = normalize_scores(args.scores_json) if args.scores_json else baseline["scores"]
        save_resume_analysis(
            conn,
            resume["id"],
            args.method,
            scores,
            analysis,
            split_keywords(args.highlights) or baseline["highlights"],
            split_keywords(args.weaknesses) or baseline["weaknesses"],
        )
        conn.commit()
    print_json({"resume_id": resume["id"], "analysis_saved": True, "method": args.method})


def cmd_resume_analyze(args: argparse.Namespace) -> None:
    with connect() as conn:
        resume = get_resume(conn, args.resume_id)
        analysis = baseline_resume_analysis(resume["content"])
        save_resume_analysis(conn, resume["id"], **analysis)
        conn.commit()
    print_json({"resume_id": resume["id"], **analysis})


def cmd_resume_analysis_show(args: argparse.Namespace) -> None:
    with connect() as conn:
        resume = get_resume(conn, args.resume_id)
        analysis = latest_resume_analysis(conn, resume["id"])
    if analysis is None:
        raise ValueError("resume analysis not found; run resume-analyze first")
    result = row_dict(analysis)
    for field in ("scores", "highlights", "weaknesses"):
        result[field] = json.loads(result[field])
    print_json(result)


def cmd_resume_optimize_set(args: argparse.Namespace) -> None:
    content = read_text(args.file) if args.file else args.text
    content = require_nonempty(content, "optimized resume")
    with connect() as conn:
        resume = get_resume(conn, args.resume_id)
        cursor = conn.execute(
            """
            INSERT INTO resume_optimizations (resume_id, content, notes, method, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (resume["id"], content, args.notes, args.method, now()),
        )
        conn.commit()
    print_json(
        {
            "optimization_id": int(cursor.lastrowid),
            "resume_id": resume["id"],
            "method": args.method,
        }
    )


def cmd_resume_optimize_list(args: argparse.Namespace) -> None:
    with connect() as conn:
        resume = get_resume(conn, args.resume_id)
        rows = conn.execute(
            """
            SELECT id, resume_id, content, notes, method, created_at
            FROM resume_optimizations
            WHERE resume_id = ?
            ORDER BY id DESC
            """,
            (resume["id"],),
        ).fetchall()
    print_json([row_dict(row) for row in rows])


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
    if not all(isinstance(item, dict) for item in items):
        raise ValueError("job payload must contain JSON objects")
    with connect() as conn:
        ids = [add_job(conn, item) for item in items]
    print_json({"job_ids": ids, "count": len(ids)})


def collect_job(conn: sqlite3.Connection, item: dict[str, Any]) -> tuple[int, str]:
    item = {**item, "source": str(item.get("source", "browser")).strip() or "browser"}
    url = str(item.get("url", "")).strip()
    existing = (
        conn.execute("SELECT * FROM jobs WHERE url = ? ORDER BY id LIMIT 1", (url,)).fetchone()
        if url
        else None
    )
    if existing is None:
        return add_job(conn, item), "imported"
    conn.execute(
        """
        UPDATE jobs SET
            title = ?, company = ?, location = ?, salary = ?, description = ?,
            source = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            require_nonempty(str(item.get("title", "")), "job title"),
            require_nonempty(str(item.get("company", "")), "company"),
            str(item.get("location", "")).strip(),
            str(item.get("salary", "")).strip(),
            str(item.get("description", "")).strip(),
            item["source"],
            now(),
            existing["id"],
        ),
    )
    conn.execute(
        """
        INSERT INTO job_events (job_id, event_type, note, created_at)
        VALUES (?, 'collection_refreshed', ?, ?)
        """,
        (existing["id"], f"source={item['source']}", now()),
    )
    conn.commit()
    return int(existing["id"]), "updated"


def cmd_job_collect_json(args: argparse.Namespace) -> None:
    payload = json.loads(read_text(args.file))
    items = payload if isinstance(payload, list) else [payload]
    if not all(isinstance(item, dict) for item in items):
        raise ValueError("collection payload must contain JSON objects")
    with connect() as conn:
        results = [
            collect_job(conn, {**item, "source": item.get("source") or args.source})
            for item in items
        ]
        imported = sum(action == "imported" for _, action in results)
        updated = sum(action == "updated" for _, action in results)
        cursor = conn.execute(
            """
            INSERT INTO collection_runs (source, imported_count, updated_count, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (args.source, imported, updated, now()),
        )
        conn.commit()
    print_json(
        {
            "collection_run_id": int(cursor.lastrowid),
            "job_ids": [job_id for job_id, _ in results],
            "imported": imported,
            "updated": updated,
        }
    )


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
            rationale, advice = heuristic_match_review(score, matched, missing)
            conn.execute(
                """
                INSERT INTO matches (
                    job_id, resume_id, score, matched_keywords,
                    missing_keywords, method, rationale, advice, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'heuristic', ?, ?, ?)
                ON CONFLICT(job_id, resume_id) DO UPDATE SET
                    score = excluded.score,
                    matched_keywords = excluded.matched_keywords,
                    missing_keywords = excluded.missing_keywords,
                    method = excluded.method,
                    rationale = excluded.rationale,
                    advice = excluded.advice,
                    updated_at = excluded.updated_at
                WHERE matches.method = 'heuristic'
                """,
                (
                    job["id"],
                    resume["id"],
                    score,
                    json.dumps(matched, ensure_ascii=False),
                    json.dumps(missing, ensure_ascii=False),
                    rationale,
                    advice,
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
                    "rationale": rationale,
                    "advice": advice,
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
                missing_keywords, method, rationale, advice, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(job_id, resume_id) DO UPDATE SET
                score = excluded.score,
                matched_keywords = excluded.matched_keywords,
                missing_keywords = excluded.missing_keywords,
                method = excluded.method,
                rationale = excluded.rationale,
                advice = excluded.advice,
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
                args.advice,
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
        job = get_job(conn, args.job_id)
        note = job["note"] if args.note is None else args.note
        conn.execute(
            "UPDATE jobs SET status = ?, note = ?, updated_at = ? WHERE id = ?",
            (args.status, note, now(), args.job_id),
        )
        conn.execute(
            """
            INSERT INTO job_events (
                job_id, event_type, from_status, to_status, note, created_at
            ) VALUES (?, 'status_changed', ?, ?, ?, ?)
            """,
            (args.job_id, job["status"], args.status, note, now()),
        )
        conn.commit()
    print_json({"job_id": args.job_id, "status": args.status, "note": note})


def cmd_job_history(args: argparse.Namespace) -> None:
    with connect() as conn:
        get_job(conn, args.job_id)
        rows = conn.execute(
            "SELECT * FROM job_events WHERE job_id = ? ORDER BY id",
            (args.job_id,),
        ).fetchall()
    print_json([row_dict(row) for row in rows])


def calculate_stats(conn: sqlite3.Connection) -> dict[str, Any]:
    jobs = conn.execute("SELECT status, COUNT(*) AS count FROM jobs GROUP BY status").fetchall()
    status_counts = {status: 0 for status in STATUSES}
    status_counts.update({row["status"]: row["count"] for row in jobs})
    outreach_rows = conn.execute(
        "SELECT status, COUNT(*) AS count FROM outreach GROUP BY status"
    ).fetchall()
    outreach_counts = {status: 0 for status in OUTREACH_STATUSES}
    outreach_counts.update({row["status"]: row["count"] for row in outreach_rows})
    contacted = conn.execute(
        "SELECT COUNT(*) FROM outreach WHERE sent_at != ''"
    ).fetchone()[0]
    replies = conn.execute(
        "SELECT COUNT(*) FROM outreach WHERE replied_at != ''"
    ).fetchone()[0]
    return {
        "jobs_total": sum(status_counts.values()),
        "status_counts": status_counts,
        "pipeline_active": sum(
            status_counts[status] for status in ("prepared", "applied", "interview", "offer")
        ),
        "outreach_counts": outreach_counts,
        "outreach_contacted": contacted,
        "outreach_replies": replies,
        "reply_rate_pct": round(100 * replies / contacted, 1) if contacted else 0.0,
    }


def cmd_stats(_args: argparse.Namespace) -> None:
    with connect() as conn:
        stats = calculate_stats(conn)
    print_json(stats)


def prepare_greeting(
    conn: sqlite3.Connection,
    job: sqlite3.Row,
    resume: sqlite3.Row,
    candidate_name: str,
    template: str,
) -> str:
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
                missing_keywords, method, rationale, advice, updated_at
            ) VALUES (?, ?, ?, ?, ?, 'heuristic', ?, ?, ?)
            """,
            (
                job["id"],
                resume["id"],
                score,
                json.dumps(matched, ensure_ascii=False),
                json.dumps(missing, ensure_ascii=False),
                *heuristic_match_review(score, matched, missing),
                now(),
            ),
        )
    else:
        matched = json.loads(match["matched_keywords"])
    strength = "、".join(matched[:3]) or "岗位相关经验"
    return template.format(
        candidate_name=candidate_name,
        job_title=job["title"],
        company=job["company"],
        strength=strength,
    )


def save_prepared_greeting(conn: sqlite3.Connection, job: sqlite3.Row, greeting: str) -> str:
    target_status = (
        "prepared" if job["status"] in {"collected", "shortlisted"} else job["status"]
    )
    conn.execute(
        """
        UPDATE jobs
        SET greeting_text = ?, status = ?, updated_at = ?
        WHERE id = ?
        """,
        (greeting, target_status, now(), job["id"]),
    )
    if target_status != job["status"]:
        conn.execute(
            """
            INSERT INTO job_events (
                job_id, event_type, from_status, to_status, note, created_at
            ) VALUES (?, 'greeting_prepared', ?, ?, '', ?)
            """,
            (job["id"], job["status"], target_status, now()),
        )
    return target_status


def cmd_greeting_create(args: argparse.Namespace) -> None:
    with connect() as conn:
        job = get_job(conn, args.job_id)
        resume = get_resume(conn, args.resume_id)
        greeting = prepare_greeting(conn, job, resume, args.candidate_name, args.template)
        status = save_prepared_greeting(conn, job, greeting)
        conn.commit()
    print_json({"job_id": job["id"], "status": status, "greeting": greeting})


def parse_ids(value: str) -> list[int]:
    try:
        ids = [int(item.strip()) for item in value.split(",") if item.strip()]
    except ValueError as exc:
        raise ValueError("job-ids must be comma-separated integers") from exc
    if not ids:
        raise ValueError("job-ids cannot be empty")
    return ids


def get_outreach(conn: sqlite3.Connection, outreach_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM outreach WHERE id = ?", (outreach_id,)).fetchone()
    if row is None:
        raise ValueError(f"outreach {outreach_id} not found")
    return row


def cmd_outreach_queue(args: argparse.Namespace) -> None:
    queued = []
    skipped = []
    with connect() as conn:
        resume = get_resume(conn, args.resume_id)
        for job_id in parse_ids(args.job_ids):
            job = get_job(conn, job_id)
            existing = conn.execute(
                """
                SELECT id FROM outreach
                WHERE job_id = ? AND status IN ('queued', 'confirmed')
                ORDER BY id DESC LIMIT 1
                """,
                (job["id"],),
            ).fetchone()
            if existing:
                skipped.append({"job_id": job["id"], "outreach_id": existing["id"]})
                continue
            greeting = job["greeting_text"] or prepare_greeting(
                conn, job, resume, args.candidate_name, args.template
            )
            save_prepared_greeting(conn, job, greeting)
            timestamp = now()
            cursor = conn.execute(
                """
                INSERT INTO outreach (job_id, greeting_text, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                (job["id"], greeting, timestamp, timestamp),
            )
            queued.append({"job_id": job["id"], "outreach_id": int(cursor.lastrowid)})
        conn.commit()
    print_json({"queued": queued, "skipped_existing": skipped})


def cmd_outreach_list(args: argparse.Namespace) -> None:
    query = """
        SELECT outreach.*, jobs.title, jobs.company, jobs.url
        FROM outreach JOIN jobs ON jobs.id = outreach.job_id
    """
    params: tuple[str, ...] = ()
    if args.status:
        query += " WHERE outreach.status = ?"
        params = (args.status,)
    query += " ORDER BY outreach.id DESC"
    with connect() as conn:
        rows = conn.execute(query, params).fetchall()
    print_json([row_dict(row) for row in rows])


def cmd_outreach_confirm(args: argparse.Namespace) -> None:
    with connect() as conn:
        outreach = get_outreach(conn, args.outreach_id)
        if outreach["status"] != "queued":
            raise ValueError("only queued outreach can be confirmed")
        conn.execute(
            "UPDATE outreach SET status = 'confirmed', updated_at = ? WHERE id = ?",
            (now(), outreach["id"]),
        )
        conn.commit()
    print_json({"outreach_id": outreach["id"], "status": "confirmed"})


def cmd_outreach_next(_args: argparse.Namespace) -> None:
    with connect() as conn:
        row = conn.execute(
            """
            SELECT outreach.*, jobs.title, jobs.company, jobs.url
            FROM outreach JOIN jobs ON jobs.id = outreach.job_id
            WHERE outreach.status = 'confirmed'
            ORDER BY outreach.id
            LIMIT 1
            """
        ).fetchone()
    print_json(row_dict(row) if row else {})


def cmd_outreach_export(args: argparse.Namespace) -> None:
    with connect() as conn:
        outreach = get_outreach(conn, args.outreach_id)
        if outreach["status"] != "confirmed":
            raise ValueError("only confirmed outreach can be exported for browser execution")
        job = get_job(conn, outreach["job_id"])
    payload = {
        "outreach_id": outreach["id"],
        "status": outreach["status"],
        "job_id": job["id"],
        "title": job["title"],
        "company": job["company"],
        "url": job["url"],
        "greeting_text": outreach["greeting_text"],
    }
    output = Path(args.output).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    output.chmod(0o600)
    print_json({"output": str(output), **payload})


def cmd_outreach_mark(args: argparse.Namespace) -> None:
    allowed_from = {
        "sent": {"confirmed"},
        "replied": {"sent"},
        "failed": {"confirmed", "sent"},
        "skipped": {"queued", "confirmed"},
    }
    with connect() as conn:
        outreach = get_outreach(conn, args.outreach_id)
        if outreach["status"] not in allowed_from[args.status]:
            raise ValueError(f"cannot mark {outreach['status']} outreach as {args.status}")
        timestamp = now()
        sent_at = timestamp if args.status == "sent" else outreach["sent_at"]
        replied_at = timestamp if args.status == "replied" else outreach["replied_at"]
        conn.execute(
            """
            UPDATE outreach
            SET status = ?, note = ?, updated_at = ?, sent_at = ?, replied_at = ?
            WHERE id = ?
            """,
            (args.status, args.note, timestamp, sent_at, replied_at, outreach["id"]),
        )
        job = get_job(conn, outreach["job_id"])
        if args.status == "sent":
            target_status = (
                "applied"
                if job["status"] in {"collected", "shortlisted", "prepared"}
                else job["status"]
            )
            if target_status != job["status"]:
                conn.execute(
                    "UPDATE jobs SET status = ?, updated_at = ? WHERE id = ?",
                    (target_status, timestamp, job["id"]),
                )
            conn.execute(
                """
                INSERT INTO job_events (
                    job_id, event_type, from_status, to_status, note, created_at
                ) VALUES (?, 'outreach_sent', ?, ?, ?, ?)
                """,
                (job["id"], job["status"], target_status, args.note, timestamp),
            )
        elif args.status == "replied":
            conn.execute(
                """
                INSERT INTO job_events (job_id, event_type, from_status, to_status, note, created_at)
                VALUES (?, 'outreach_replied', ?, ?, ?, ?)
                """,
                (job["id"], job["status"], job["status"], args.note, timestamp),
            )
        conn.commit()
    print_json({"outreach_id": outreach["id"], "status": args.status, "note": args.note})


def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def render_resume_analysis(analysis: sqlite3.Row | None) -> str:
    if analysis is None:
        return "<p>尚未生成六维分析</p>"
    scores = json.loads(analysis["scores"])
    highlights = "".join(f"<li>{esc(item)}</li>" for item in json.loads(analysis["highlights"]))
    weaknesses = "".join(f"<li>{esc(item)}</li>" for item in json.loads(analysis["weaknesses"]))
    dimensions = "".join(
        f'<span class="dimension">{esc(label)} <b>{esc(scores[name])}</b></span>'
        for name, label in ANALYSIS_DIMENSIONS.items()
    )
    return (
        f'<p><small>{esc(analysis["method"])}</small>{dimensions}</p>'
        f'<p>{esc(analysis["summary"])}</p>'
        f"<p><b>亮点</b></p><ul>{highlights or '<li>尚未填写</li>'}</ul>"
        f"<p><b>短板</b></p><ul>{weaknesses or '<li>尚未填写</li>'}</ul>"
    )


def render_dashboard(conn: sqlite3.Connection) -> str:
    resumes = conn.execute(
        "SELECT id, title, analysis, created_at FROM resumes ORDER BY id DESC"
    ).fetchall()
    jobs = conn.execute("SELECT * FROM jobs ORDER BY id DESC").fetchall()
    counts = Counter(row["status"] for row in jobs)
    stats = calculate_stats(conn)
    cards = "".join(
        f'<div class="card"><strong>{counts.get(status, 0)}</strong>'
        f"<span>{esc(label)}</span></div>"
        for status, label in STATUS_LABELS.items()
    )
    summary_cards = "".join(
        f'<div class="card"><strong>{esc(value)}</strong><span>{esc(label)}</span></div>'
        for label, value in (
            ("岗位总数", stats["jobs_total"]),
            ("进行中", stats["pipeline_active"]),
            ("已联系", stats["outreach_contacted"]),
            ("回复数", stats["outreach_replies"]),
            ("回复率", f'{stats["reply_rate_pct"]}%'),
        )
    )
    kanban = "".join(
        f'<div class="kanban-column"><h3>{esc(STATUS_LABELS[status])}</h3>'
        + "".join(
            f'<div class="kanban-job">#{job["id"]} {esc(job["title"])}<small>{esc(job["company"])}</small></div>'
            for job in jobs
            if job["status"] == status
        )
        + "</div>"
        for status in STATUSES
    )
    outreach_rows = conn.execute(
        """
        SELECT outreach.*, jobs.title, jobs.company
        FROM outreach JOIN jobs ON jobs.id = outreach.job_id
        ORDER BY outreach.id DESC
        """
    ).fetchall()
    outreach_table = "".join(
        "<tr>"
        f"<td>#{row['id']}</td>"
        f"<td>{esc(row['title'])}<small>{esc(row['company'])}</small></td>"
        f"<td>{esc(row['status'])}</td>"
        f"<td>{esc(row['greeting_text'])}</td>"
        f"<td>{esc(row['note'])}</td>"
        "</tr>"
        for row in outreach_rows
    ) or '<tr><td colspan="5">尚未生成海投确认队列</td></tr>'
    rows = []
    for job in jobs:
        match = latest_match(conn, job["id"])
        score = match["score"] if match else "-"
        matched = "、".join(json.loads(match["matched_keywords"])) if match else ""
        method = match["method"] if match else ""
        rationale = match["rationale"] if match else ""
        advice = match["advice"] if match else ""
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
            f"<p class=\"muted\"><b>建议：</b>{esc(advice)}</p>"
            f"<p class=\"muted\">{esc(job['note'])}</p></details></td>"
            "</tr>"
        )
    resume_items = []
    for row in resumes:
        analysis = latest_resume_analysis(conn, row["id"])
        optimization_count = conn.execute(
            "SELECT COUNT(*) FROM resume_optimizations WHERE resume_id = ?", (row["id"],)
        ).fetchone()[0]
        resume_items.append(
            f"<li>#{row['id']} {esc(row['title'])}<small>{esc(row['created_at'])}</small>"
            f"<small>STAR 优化版本：{esc(optimization_count)}</small>"
            f"<details><summary>六维分析</summary>{render_resume_analysis(analysis)}</details></li>"
        )
    resume_items_html = "".join(resume_items) or "<li>尚未导入简历</li>"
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
    .kanban {{ display:grid; grid-template-columns:repeat(8,minmax(150px,1fr)); gap:10px; min-width:1280px; }}
    .kanban-column {{ padding:10px; border-radius:10px; background:#f8fafc; }}
    .kanban-column h3 {{ margin:0 0 8px; font-size:14px; }}
    .kanban-job {{ margin:6px 0; padding:8px; border-radius:8px; background:white; border:1px solid #e6eaf0; font-size:13px; }}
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
    .dimension {{ display:inline-block; padding:4px 8px; margin:4px 6px 0 0; border-radius:999px; background:#eff6ff; font-size:12px; }}
    details p {{ max-width: 360px; white-space: pre-wrap; }} li {{ margin:8px 0; }}
  </style>
</head>
<body>
<main>
  <h1>Job Assistant Local Dashboard</h1>
  <p class="muted">本地静态看板，不连接第三方桌面 App。生成时间：{esc(now())}</p>
  <div class="cards">{summary_cards}</div>
  <div class="cards">{cards}</div>
  <section><h2>投递追踪看板</h2><div class="kanban">{kanban}</div></section>
  <section>
    <h2>岗位追踪</h2>
    <table>
      <thead><tr><th>ID</th><th>岗位</th><th>地点 / 薪资</th><th>本地匹配</th><th>状态</th><th>链接</th><th>待确认话术</th></tr></thead>
      <tbody>{"".join(rows) or '<tr><td colspan="7">尚未采集岗位</td></tr>'}</tbody>
    </table>
  </section>
  <section>
    <h2>海投确认队列</h2>
    <p class="muted">CLI 只准备和记录任务；发送前必须逐条确认。</p>
    <table>
      <thead><tr><th>ID</th><th>岗位</th><th>状态</th><th>话术</th><th>备注</th></tr></thead>
      <tbody>{outreach_table}</tbody>
    </table>
  </section>
  <section><h2>简历</h2><ul>{resume_items_html}</ul></section>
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
    resume_analysis.add_argument("--scores-json")
    resume_analysis.add_argument("--highlights", default="")
    resume_analysis.add_argument("--weaknesses", default="")
    resume_analysis.add_argument("--method", default="codex-semantic")
    resume_analysis.set_defaults(func=cmd_resume_analysis_set)

    resume_analyze = subparsers.add_parser(
        "resume-analyze", help="Run local six-dimension resume analysis."
    )
    resume_analyze.add_argument("--resume-id", type=int)
    resume_analyze.set_defaults(func=cmd_resume_analyze)

    resume_analysis_show = subparsers.add_parser(
        "resume-analysis-show", help="Show the saved six-dimension resume analysis."
    )
    resume_analysis_show.add_argument("--resume-id", type=int)
    resume_analysis_show.set_defaults(func=cmd_resume_analysis_show)

    resume_optimize = subparsers.add_parser(
        "resume-optimize-set", help="Save one STAR-optimized resume version."
    )
    resume_optimize.add_argument("--resume-id", required=True, type=int)
    resume_optimize_input = resume_optimize.add_mutually_exclusive_group(required=True)
    resume_optimize_input.add_argument("--file", help="UTF-8 text file path, or - for stdin.")
    resume_optimize_input.add_argument("--text", help="Inline optimized resume text.")
    resume_optimize.add_argument("--notes", default="")
    resume_optimize.add_argument("--method", default="codex-semantic")
    resume_optimize.set_defaults(func=cmd_resume_optimize_set)

    resume_optimize_list = subparsers.add_parser(
        "resume-optimize-list", help="List saved STAR-optimized resume versions."
    )
    resume_optimize_list.add_argument("--resume-id", type=int)
    resume_optimize_list.set_defaults(func=cmd_resume_optimize_list)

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

    job_collect_json = subparsers.add_parser(
        "job-collect-json", help="Import browser-collected jobs with URL deduplication."
    )
    job_collect_json.add_argument("--file", required=True, help="JSON file path, or - for stdin.")
    job_collect_json.add_argument("--source", default="browser")
    job_collect_json.set_defaults(func=cmd_job_collect_json)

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
    match_set.add_argument("--advice", default="")
    match_set.set_defaults(func=cmd_match_set)

    job_status = subparsers.add_parser("job-status", help="Update a job status.")
    job_status.add_argument("--job-id", required=True, type=int)
    job_status.add_argument("--status", required=True, choices=STATUSES)
    job_status.add_argument("--note")
    job_status.set_defaults(func=cmd_job_status)

    job_history = subparsers.add_parser("job-history", help="Show job status history.")
    job_history.add_argument("--job-id", required=True, type=int)
    job_history.set_defaults(func=cmd_job_history)

    stats = subparsers.add_parser("stats", help="Show pipeline and outreach statistics.")
    stats.set_defaults(func=cmd_stats)

    ai_config_set = subparsers.add_parser(
        "ai-config-set", help="Save optional OpenAI-compatible provider settings without a secret."
    )
    ai_config_set.add_argument("--provider", default="siliconflow")
    ai_config_set.add_argument("--base-url", default="https://api.siliconflow.cn/v1")
    ai_config_set.add_argument("--model", required=True)
    ai_config_set.add_argument("--api-key-env", default="SILICONFLOW_API_KEY")
    ai_config_set.set_defaults(func=cmd_ai_config_set)

    ai_config_show = subparsers.add_parser(
        "ai-config-show", help="Show optional AI settings without exposing a secret."
    )
    ai_config_show.set_defaults(func=cmd_ai_config_show)

    ai_config_test = subparsers.add_parser(
        "ai-config-test", help="Test the optional AI provider connection."
    )
    ai_config_test.add_argument("--timeout", type=float, default=10.0)
    ai_config_test.set_defaults(func=cmd_ai_config_test)

    greeting = subparsers.add_parser("greeting-create", help="Create a draft greeting.")
    greeting.add_argument("--job-id", required=True, type=int)
    greeting.add_argument("--resume-id", type=int)
    greeting.add_argument("--candidate-name", default="您好")
    greeting.add_argument(
        "--template",
        default=GREETING_TEMPLATE,
    )
    greeting.set_defaults(func=cmd_greeting_create)

    outreach_queue = subparsers.add_parser(
        "outreach-queue", help="Prepare a batch of greeting drafts for explicit confirmation."
    )
    outreach_queue.add_argument("--job-ids", required=True)
    outreach_queue.add_argument("--resume-id", type=int)
    outreach_queue.add_argument("--candidate-name", default="您好")
    outreach_queue.add_argument("--template", default=GREETING_TEMPLATE)
    outreach_queue.set_defaults(func=cmd_outreach_queue)

    outreach_list = subparsers.add_parser("outreach-list", help="List outreach tasks.")
    outreach_list.add_argument("--status", choices=OUTREACH_STATUSES)
    outreach_list.set_defaults(func=cmd_outreach_list)

    outreach_confirm = subparsers.add_parser(
        "outreach-confirm", help="Confirm one queued outreach task before any browser send."
    )
    outreach_confirm.add_argument("--outreach-id", required=True, type=int)
    outreach_confirm.set_defaults(func=cmd_outreach_confirm)

    outreach_next = subparsers.add_parser(
        "outreach-next", help="Return the next explicitly confirmed outreach task."
    )
    outreach_next.set_defaults(func=cmd_outreach_next)

    outreach_export = subparsers.add_parser(
        "outreach-export", help="Export one confirmed browser task without resume data or secrets."
    )
    outreach_export.add_argument("--outreach-id", required=True, type=int)
    outreach_export.add_argument("--output", required=True)
    outreach_export.set_defaults(func=cmd_outreach_export)

    outreach_mark = subparsers.add_parser(
        "outreach-mark", help="Record an externally performed outreach result."
    )
    outreach_mark.add_argument("--outreach-id", required=True, type=int)
    outreach_mark.add_argument(
        "--status", required=True, choices=("sent", "replied", "failed", "skipped")
    )
    outreach_mark.add_argument("--note", default="")
    outreach_mark.set_defaults(func=cmd_outreach_mark)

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
