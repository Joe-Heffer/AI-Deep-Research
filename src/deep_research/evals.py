"""A small fixed question set for comparing profiles and prompt changes."""

import json
import tomllib
from pathlib import Path

from .config import ROOT, load_config
from .db import DB
from .llm import LLM
from .pipeline.context import ask
from .pipeline.schemas import Verdicts
from .pipeline.verify import BATCH, render_claims
from .server import LlamaServer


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
        rows.append(
            {
                "job": job["id"],
                "id": spec["id"],
                "profile": job["profile"],
                "expected_found": f"{len(found)}/{len(spec['expect'])}",
                "first_pass_supported": f"{verdicts.count('supported')}/{len(verdicts)}"
                if verdicts
                else "-",
                "hours": round(db.active_seconds(job["id"]) / 3600, 2),
            }
        )
    return rows


def judge(profile_name: str) -> dict:
    """How well a profile's model tells supported claims from unsupported ones."""
    cases = tomllib.loads((ROOT / "evals/judge.toml").read_text())["case"]
    cfg = load_config()
    profile = cfg["profiles"][profile_name]
    verdicts: list[str] = []
    with LlamaServer(profile, cfg["server"]) as server:
        llm = LLM(
            server.url,
            server.api_key,
            profile.get("thinking", False),
            cfg["server"]["read_timeout"],
        )
        for start in range(0, len(cases), BATCH):
            batch = cases[start : start + BATCH]
            evidence = {
                str(i): {"quote": c["quote"], "title": "source"} for i, c in enumerate(batch)
            }
            claims = [{"text": c["claim"], "evidence": [str(i)]} for i, c in enumerate(batch)]
            reply = ask(llm, 0, "verify", Verdicts, claims=render_claims(claims, evidence))
            by_number = {v.claim: v.verdict for v in reply.verdicts}
            verdicts += [by_number.get(n, "unchecked") for n in range(1, len(batch) + 1)]
    paired = list(zip(cases, verdicts, strict=True))
    true = [v for c, v in paired if c["true"]]
    false = [v for c, v in paired if not c["true"]]
    return {
        "profile": profile_name,
        "false_claims_caught": f"{sum(v != 'supported' for v in false)}/{len(false)}",
        "true_claims_accepted": f"{sum(v == 'supported' for v in true)}/{len(true)}",
    }
