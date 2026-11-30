"""Whole pipeline with a scripted model and fake web: resume, stop, checks, report."""

import time

import pytest

from deep_research.config import in_window
from deep_research.llm import LLMError
from deep_research.net import FetchError, Page
from deep_research.pipeline import Context, Deferred, Stopped, run_job, schemas
from deep_research.pipeline.verify import verify
from deep_research.search import Result
from deep_research.worker import next_job

from .conftest import PAGE

QUOTE = "The Zorvex bridge opened to traffic in 1932 after six years of construction work."
BUDGET = {
    "subquestions": 1,
    "queries": 1,
    "results": 5,
    "pages_per_query": 2,
    "max_pages": 2,
    "chunks_per_page": 2,
    "rounds": 1,
    "evidence_per_section": 5,
    "max_hours": 1,
}


def sentence(text, *ids):
    return schemas.Sentence(text=text, evidence=list(ids))


class FakeLLM:
    def __init__(self, fail_on=None):
        self.calls = []
        self.fail_on = fail_on
        self.verdicts = {}

    def json(self, system, user, model, max_tokens=2048):
        self.calls.append(model.__name__)
        if model.__name__ == self.fail_on:
            self.fail_on = None
            raise LLMError("crash")
        if model is schemas.Plan:
            return model(
                title="Bridge",
                subquestions=[
                    {"question": "When did it open?", "queries": ["zorvex bridge opened"]}
                ],
            )
        if model is schemas.Extraction:
            return model(
                quotes=[
                    {"quote": QUOTE, "point": "opening year"},
                    {
                        "quote": "An invented sentence that is not on the page at all.",
                        "point": "fake",
                    },
                ]
            )
        if model is schemas.Section:
            return model(
                heading="Opening",
                paragraphs=[
                    {
                        "sentences": [
                            sentence("The bridge opened in 1932 [E1].", "E1"),
                            sentence("It cost 5000000 pounds.", "E1"),
                            sentence("Nobody cites this.", "E99"),
                        ]
                    }
                ],
            )
        if model is schemas.Summary:
            return model(sentences=[sentence("It opened in 1932 [x](http://evil.test).", "E1")])
        if model is schemas.Verdicts:
            count = user.count("\nQuotes:")
            return model(
                verdicts=[{"claim": n, "verdict": "supported"} for n in range(1, count + 1)]
            )
        if model is schemas.Rewrites:
            return model(rewrites=[{"claim": 1, "text": ""}])
        raise AssertionError(model)


class FakeSearcher:
    def search(self, query, limit):
        return [
            Result("Down", "https://down.test/x"),
            Result("Archive", "https://archive.test/bridge"),
        ], []


class FakeFetcher:
    def fetch(self, url):
        if "down" in url:
            raise FetchError("HTTP 500")
        return Page(url, "text/plain", PAGE.encode())


def start(db, **options):
    job_id = db.create_job(
        "When did the Zorvex bridge open?",
        "day",
        {"budget": BUDGET, "run_now": False, "approve": False, **options},
    )
    db.transition(job_id, ("queued",), "running")
    return job_id


def context(db, job_id, llm, **kwargs):
    return Context(db, db.job(job_id), llm, FakeSearcher(), FakeFetcher(), **kwargs)


def test_report_keeps_only_supported_claims(db):
    llm = FakeLLM()
    report = run_job(context(db, start(db), llm))
    answer = report.split("## Removed claims")[0]
    assert "The bridge opened in 1932. [\\[1\\]](#ref-1)" in answer
    assert "5000000" not in answer and "5000000" in report
    assert "Nobody cites this" not in answer
    assert "evil.test" not in report
    assert "Quotes discarded as not found: 1" in report
    assert "down.test: HTTP 500" in report
    assert f"> {QUOTE}" in report


def test_resume_repeats_no_finished_step(db):
    job_id = start(db)
    first = FakeLLM(fail_on="Section")
    with pytest.raises(LLMError):
        run_job(context(db, job_id, first))
    second = FakeLLM()
    assert run_job(context(db, job_id, second))
    assert "Plan" not in second.calls and "Extraction" not in second.calls
    third = FakeLLM()
    assert run_job(context(db, job_id, third))
    assert third.calls == []


def test_cancel_and_window_stop_before_next_step(db):
    job_id = start(db)
    llm = FakeLLM()
    with pytest.raises(Deferred):
        run_job(context(db, job_id, llm, clock=lambda: False))
    db.transition(job_id, ("running",), "cancelled")
    with pytest.raises(Stopped):
        run_job(context(db, job_id, llm))
    assert llm.calls == []


def test_plan_approval_pauses(db):
    job_id = start(db, approve=True)
    assert run_job(context(db, job_id, FakeLLM())) is None
    assert db.job(job_id)["status"] == "awaiting_approval"


def test_rewrite_is_rechecked(db):
    class Judge(FakeLLM):
        def json(self, system, user, model, max_tokens=2048):
            self.calls.append(model.__name__)
            if model is schemas.Verdicts:
                verdict = "partial" if self.calls.count("Verdicts") == 1 else "supported"
                return model(verdicts=[{"claim": 1, "verdict": verdict}])
            return model(rewrites=[{"claim": 1, "text": "It opened in 1932."}])

    evidence = {"E1": {"quote": QUOTE, "title": "t"}}
    out = verify(
        context(db, start(db), Judge()),
        [sentence("It famously opened in 1932.", "E1")],
        evidence,
        "v",
    )
    assert out == [
        {
            "text": "It opened in 1932.",
            "evidence": ["E1"],
            "verdict": "supported",
            "original": "It famously opened in 1932.",
        }
    ]


def test_scheduling(db):
    cfg = {"profiles": {"day": {"windowed": False}, "deep": {"windowed": True}}}
    day = db.create_job("a", "day", {"run_now": False})
    deep = db.create_job("b", "deep", {"run_now": False})
    assert next_job(db, cfg, time.time(), False)["id"] == day
    assert next_job(db, cfg, time.time(), True)["id"] == deep
    urgent = db.create_job("c", "deep", {"run_now": True})
    assert next_job(db, cfg, time.time(), False)["id"] == urgent
    db.update(day, not_before=time.time() + 100)
    db.update(urgent, status="paused")
    assert next_job(db, cfg, time.time(), False) is None


def test_window_across_midnight():
    from datetime import datetime

    at = lambda h: datetime(2026, 1, 1, h)  # noqa: E731
    assert in_window("23:00-08:00", at(23)) and in_window("23:00-08:00", at(3))
    assert not in_window("23:00-08:00", at(12))


def test_progress_resets_retry_count(db):
    job_id = start(db)
    db.update(job_id, attempts=5)
    context(db, job_id, FakeLLM()).step("anything", lambda: 1)
    assert db.job(job_id)["attempts"] == 0
