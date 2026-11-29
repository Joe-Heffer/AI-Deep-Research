"""A small fixed question set for comparing profiles and prompt changes."""

import json
import tomllib
from pathlib import Path

from .config import ROOT
from .db import DB


def questions() -> list[dict]:
    return tomllib.loads((ROOT / "evals/questions.toml").read_text())["question"]


def score(db: DB) -> list[dict]:
    by_text = {q["text"]: q for q in questions()}
    rows = []
    for job in db.jobs():
        spec = by_text.get(job["question"])
        if not spec or job["status"] != "done":
            continue
        report = Path(job["report_path"]).read_text()
        # Only the answer itself counts, not quotes, removed claims or the question.
        body = report.split("## How far to trust this")[0]
        body = "\n".join(x for x in body.splitlines() if not x.startswith("**Question:**"))
        verdicts: list[str] = []
        for row in db.execute(
            "SELECT result FROM steps WHERE job_id = ? AND key LIKE 'verify:%:judge:%'",
            (job["id"],),
        ):
            verdicts += json.loads(row["result"])
        found = [e for e in spec["expect"] if e.lower() in body.lower()]
        rows.append({
            "job": job["id"], "id": spec["id"], "profile": job["profile"],
            "expected_found": f"{len(found)}/{len(spec['expect'])}",
            "first_pass_supported":
                f"{verdicts.count('supported')}/{len(verdicts)}" if verdicts else "-",
            "hours": round(db.active_seconds(job["id"]) / 3600, 2),
        })
    return rows
