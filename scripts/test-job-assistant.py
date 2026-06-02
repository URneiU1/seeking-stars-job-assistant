#!/usr/bin/env python3
"""End-to-end regression test for the local assistant CLI."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


SCRIPT = Path(__file__).with_name("job-assistant.py")


class FakeResponse:
    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *_args: object) -> None:
        return

    def read(self) -> bytes:
        return json.dumps({"data": [{"id": "test-model"}]}).encode()


def run(home: Path, *args: str) -> dict | list:
    env = {**os.environ, "JOB_ASSISTANT_HOME": str(home)}
    return invoke(env, *args)


def invoke(env: dict[str, str], *args: str) -> dict | list:
    completed = subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )
    return json.loads(completed.stdout)


def run_error(home: Path, *args: str) -> str:
    env = {**os.environ, "JOB_ASSISTANT_HOME": str(home)}
    completed = subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    assert completed.returncode == 1
    return completed.stderr


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="job-assistant-test-") as temp:
        home = Path(temp)
        legacy_home = home / "legacy-user"
        legacy_data = legacy_home / ".seeking-stars-skill"
        legacy_data.mkdir(parents=True)
        legacy_env = {**os.environ, "HOME": str(legacy_home)}
        legacy_env.pop("JOB_ASSISTANT_HOME", None)
        legacy_env.pop("SEEKING_STARS_HOME", None)
        legacy_init = invoke(legacy_env, "init")
        assert Path(legacy_init["database"]) == legacy_data / "career.db"

        run(home, "init")
        resume = run(
            home,
            "resume-add",
            "--title",
            "Backend Resume",
            "--text",
            "Python Flask SQL SQLite API backend development and testing",
        )
        baseline_analysis = run(
            home, "resume-analyze", "--resume-id", str(resume["resume_id"])
        )
        assert baseline_analysis["method"] == "heuristic"
        assert set(baseline_analysis["scores"]) == {
            "completeness",
            "clarity",
            "impact",
            "relevance",
            "structure",
            "keywords",
        }
        run(
            home,
            "resume-analysis-set",
            "--resume-id",
            str(resume["resume_id"]),
            "--text",
            "Strong backend profile with Python API and SQL experience.",
            "--scores-json",
            '{"completeness":82,"clarity":86,"impact":74,"relevance":91,"structure":80,"keywords":89}',
            "--highlights",
            "Clear backend focus,Strong API evidence",
            "--weaknesses",
            "Add production metrics",
        )
        analysis = run(
            home, "resume-analysis-show", "--resume-id", str(resume["resume_id"])
        )
        assert analysis["method"] == "codex-semantic"
        assert analysis["scores"]["relevance"] == 91
        assert analysis["highlights"] == ["Clear backend focus", "Strong API evidence"]
        optimization = run(
            home,
            "resume-optimize-set",
            "--resume-id",
            str(resume["resume_id"]),
            "--text",
            "Situation: legacy API. Task: improve latency. Action: optimized SQL. Result: reduced latency by 35%.",
            "--notes",
            "Rewritten with STAR structure.",
        )
        optimizations = run(
            home, "resume-optimize-list", "--resume-id", str(resume["resume_id"])
        )
        assert optimizations[0]["id"] == optimization["optimization_id"]
        assert "reduced latency by 35%" in optimizations[0]["content"]
        job = run(
            home,
            "job-add",
            "--title",
            "Python Backend Engineer",
            "--company",
            "Example Tech",
            "--location",
            "Remote",
            "--salary",
            "20k-30k",
            "--description",
            "Build Python Flask API services with SQL and automated testing.",
        )
        weak_job_file = home / "jobs.json"
        weak_job_file.write_text(
            json.dumps(
                {
                    "title": "Visual Designer",
                    "company": "Design Studio",
                    "description": "Create branding illustration and motion graphics.",
                    "source": "browser",
                }
            ),
            encoding="utf-8",
        )
        run(home, "job-add-json", "--file", str(weak_job_file))
        matches = run(home, "match-run", "--resume-id", str(resume["resume_id"]))
        assert matches["results"][0]["job_id"] == job["job_id"]
        assert matches["results"][0]["score"] > matches["results"][1]["score"]
        assert matches["results"][0]["rationale"].startswith("本地关键词初筛")
        assert matches["results"][0]["advice"]
        run(
            home,
            "match-set",
            "--job-id",
            str(job["job_id"]),
            "--resume-id",
            str(resume["resume_id"]),
            "--score",
            "92",
            "--matched-keywords",
            "Python,Flask,SQL",
            "--missing-keywords",
            "deployment",
            "--rationale",
            "Strong API overlap; verify production deployment depth.",
            "--advice",
            "Prioritize this role and prepare a deployment example.",
        )
        run(home, "match-run", "--resume-id", str(resume["resume_id"]))
        greeting = run(
            home,
            "greeting-create",
            "--job-id",
            str(job["job_id"]),
            "--candidate-name",
            "您好",
        )
        assert greeting["status"] == "prepared"
        assert "Python Backend Engineer" in greeting["greeting"]
        run(
            home,
            "job-status",
            "--job-id",
            str(job["job_id"]),
            "--status",
            "shortlisted",
            "--note",
            "Review before applying",
        )
        history = run(home, "job-history", "--job-id", str(job["job_id"]))
        assert [event["event_type"] for event in history] == [
            "collected",
            "greeting_prepared",
            "status_changed",
        ]
        stats = run(home, "stats")
        assert stats["jobs_total"] == 2
        assert stats["status_counts"]["shortlisted"] == 1
        assert stats["reply_rate_pct"] == 0.0
        collected_job_file = home / "collected-jobs.json"
        collected_job_file.write_text(
            json.dumps(
                {
                    "title": "Platform Engineer",
                    "company": "Browser Collected Ltd",
                    "url": "https://example.com/jobs/platform",
                    "description": "Build Python platform automation.",
                }
            ),
            encoding="utf-8",
        )
        collection = run(home, "job-collect-json", "--file", str(collected_job_file))
        assert collection["imported"] == 1
        assert collection["updated"] == 0
        collected_job_id = collection["job_ids"][0]
        collected_job_file.write_text(
            json.dumps(
                {
                    "title": "Senior Platform Engineer",
                    "company": "Browser Collected Ltd",
                    "url": "https://example.com/jobs/platform",
                    "description": "Build Python platform automation and improve reliability.",
                }
            ),
            encoding="utf-8",
        )
        refreshed = run(home, "job-collect-json", "--file", str(collected_job_file))
        assert refreshed["imported"] == 0
        assert refreshed["updated"] == 1
        queued = run(
            home,
            "outreach-queue",
            "--job-ids",
            f"{job['job_id']},{collected_job_id}",
            "--resume-id",
            str(resume["resume_id"]),
        )
        first_outreach = queued["queued"][0]["outreach_id"]
        second_outreach = queued["queued"][1]["outreach_id"]
        assert "cannot mark queued outreach as sent" in run_error(
            home, "outreach-mark", "--outreach-id", str(first_outreach), "--status", "sent"
        )
        assert "only confirmed outreach can be exported" in run_error(
            home,
            "outreach-export",
            "--outreach-id",
            str(second_outreach),
            "--output",
            str(home / "queued-outreach.json"),
        )
        confirmed = run(home, "outreach-confirm", "--outreach-id", str(first_outreach))
        assert confirmed["status"] == "confirmed"
        next_outreach = run(home, "outreach-next")
        assert next_outreach["id"] == first_outreach
        browser_task_path = home / "confirmed-outreach.json"
        browser_task = run(
            home,
            "outreach-export",
            "--outreach-id",
            str(first_outreach),
            "--output",
            str(browser_task_path),
        )
        assert browser_task["status"] == "confirmed"
        browser_task_text = browser_task_path.read_text(encoding="utf-8")
        assert "greeting_text" in browser_task_text
        assert "Python Flask SQL SQLite" not in browser_task_text
        run(home, "outreach-mark", "--outreach-id", str(first_outreach), "--status", "sent")
        run(
            home,
            "outreach-mark",
            "--outreach-id",
            str(first_outreach),
            "--status",
            "replied",
            "--note",
            "Recruiter replied",
        )
        repeated_queue = run(
            home,
            "outreach-queue",
            "--job-ids",
            str(collected_job_id),
            "--resume-id",
            str(resume["resume_id"]),
        )
        assert repeated_queue["skipped_existing"][0]["outreach_id"] == second_outreach
        outreach = run(home, "outreach-list", "--status", "replied")
        assert outreach[0]["id"] == first_outreach
        stats = run(home, "stats")
        assert stats["jobs_total"] == 3
        assert stats["outreach_contacted"] == 1
        assert stats["outreach_replies"] == 1
        assert stats["reply_rate_pct"] == 100.0
        run(home, "outreach-confirm", "--outreach-id", str(second_outreach))
        run(home, "outreach-mark", "--outreach-id", str(second_outreach), "--status", "sent")
        run(
            home,
            "outreach-mark",
            "--outreach-id",
            str(second_outreach),
            "--status",
            "failed",
            "--note",
            "Browser send result was uncertain",
        )
        stats = run(home, "stats")
        assert stats["outreach_contacted"] == 2
        assert stats["outreach_replies"] == 1
        assert stats["reply_rate_pct"] == 50.0
        run(home, "job-status", "--job-id", str(job["job_id"]), "--status", "interview")
        interview_queue = run(
            home,
            "outreach-queue",
            "--job-ids",
            str(job["job_id"]),
            "--resume-id",
            str(resume["resume_id"]),
        )
        interview_outreach = interview_queue["queued"][0]["outreach_id"]
        run(home, "outreach-confirm", "--outreach-id", str(interview_outreach))
        run(home, "outreach-mark", "--outreach-id", str(interview_outreach), "--status", "sent")
        jobs = run(home, "job-list")
        assert next(item for item in jobs if item["id"] == job["job_id"])["status"] == "interview"
        history = run(home, "job-history", "--job-id", str(job["job_id"]))
        assert any(
            event["event_type"] == "outreach_sent"
            and event["from_status"] == "interview"
            and event["to_status"] == "interview"
            for event in history
        )
        stats = run(home, "stats")
        assert stats["outreach_contacted"] == 3
        assert stats["reply_rate_pct"] == 33.3
        spec = importlib.util.spec_from_file_location("job_assistant_cli", SCRIPT)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        captured_request = {}

        def fake_urlopen(request: object, timeout: float) -> FakeResponse:
            captured_request["request"] = request
            captured_request["timeout"] = timeout
            return FakeResponse()

        try:
            os.environ["JOB_ASSISTANT_TEST_KEY"] = "test-key"
            ai_config = run(
                home,
                "ai-config-set",
                "--base-url",
                "http://127.0.0.1:18080/v1",
                "--model",
                "test-model",
                "--api-key-env",
                "JOB_ASSISTANT_TEST_KEY",
            )
            assert ai_config["api_key_stored"] is False
            config = run(home, "ai-config-show")
            assert config["model"] == "test-model"
            ai_test = module.test_ai_connection(config, 3.0, fake_urlopen)
            assert ai_test["status"] == "ok"
            assert ai_test["models_visible"] == 1
            assert captured_request["request"].headers["Authorization"] == "Bearer test-key"
            assert captured_request["timeout"] == 3.0
            assert "test-key" not in (home / "ai-config.json").read_text(encoding="utf-8")
        finally:
            os.environ.pop("JOB_ASSISTANT_TEST_KEY", None)
        assert "set JOB_ASSISTANT_TEST_KEY" in run_error(home, "ai-config-test")
        dashboard = run(home, "dashboard")
        dashboard_path = Path(dashboard["dashboard"])
        content = dashboard_path.read_text(encoding="utf-8")
        assert "Example Tech" in content
        assert "Review before applying" in content
        assert "codex-semantic" in content
        assert "Prioritize this role" in content
        assert '<span class="score">0</span>' in content
        assert "Strong backend profile" in content
        assert "STAR 优化版本：1" in content
        assert "完整度" in content
        assert "Clear backend focus" in content
        assert "投递追踪看板" in content
        assert "回复率" in content
        assert "海投确认队列" in content
        assert "Recruiter replied" in content
        assert "33.3%" in content
        assert "Job Assistant Local Dashboard" in content
        assert (home / "career.db").exists()
        print("job assistant e2e: ok")


if __name__ == "__main__":
    main()
