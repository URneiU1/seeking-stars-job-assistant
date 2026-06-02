#!/usr/bin/env python3
"""End-to-end regression test for the local assistant CLI."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


SCRIPT = Path(__file__).with_name("job-assistant.py")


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
        run(
            home,
            "resume-analysis-set",
            "--resume-id",
            str(resume["resume_id"]),
            "--text",
            "Strong backend profile with Python API and SQL experience.",
        )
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
        dashboard = run(home, "dashboard")
        dashboard_path = Path(dashboard["dashboard"])
        content = dashboard_path.read_text(encoding="utf-8")
        assert "Example Tech" in content
        assert "Review before applying" in content
        assert "codex-semantic" in content
        assert '<span class="score">0</span>' in content
        assert "Strong backend profile" in content
        assert "Job Assistant Local Dashboard" in content
        assert (home / "career.db").exists()
        print("job assistant e2e: ok")


if __name__ == "__main__":
    main()
