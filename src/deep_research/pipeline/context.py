import secrets
import time
from collections.abc import Callable
from datetime import date
from string import Template
from typing import Any, TypeVar

from pydantic import BaseModel

from ..config import ROOT, in_window
from ..db import DB

T = TypeVar("T", bound=BaseModel)


class Stopped(Exception):
    """The user paused or cancelled the job."""


class Deferred(Exception):
    """The job's time window closed; continue later."""


class Context:
    def __init__(
        self,
        db: DB,
        job: dict,
        llm,
        searcher,
        fetcher,
        window: str = "",
        clock: Callable[[], bool] | None = None,
    ):
        self.db = db
        self.job = job
        self.llm = llm
        self.searcher = searcher
        self.fetcher = fetcher
        self.question: str = job["question"]
        self.options: dict = job["options"]
        self.budget: dict = job["options"]["budget"]
        self._in_window = clock or (lambda: not window or in_window(window))

    def check(self) -> None:
        current = self.db.job(self.job["id"])
        if current["status"] != "running":
            raise Stopped(current["status"])
        if not current["options"].get("run_now") and not self._in_window():
            raise Deferred()

    def step(self, key: str, fn: Callable[[], Any]) -> Any:
        def guarded():
            self.check()
            result = fn()
            # Progress was made, so earlier temporary errors no longer count against the job.
            self.db.update(self.job["id"], attempts=0)
            return result

        return self.db.step(self.job["id"], key, guarded)

    def log(self, message: str) -> None:
        self.db.log(self.job["id"], message)

    def stage(self, name: str) -> None:
        self.db.update(self.job["id"], stage=name)

    def ask(self, template: str, model: type[T], max_tokens: int = 2048, **values) -> T:
        return ask(self.llm, self.job["created"], template, model, max_tokens, **values)


def ask[M: BaseModel](
    llm, created: float, template: str, model: type[M], max_tokens: int = 2048, **values
) -> M:
    """Fill a prompt template, fencing untrusted text, and parse the model's reply."""
    tag = secrets.token_hex(4)
    cleaned = {k: str(v).replace("</source", "< /source") for k, v in values.items()}
    cleaned.update(tag=tag, date=date.fromtimestamp(created or time.time()).isoformat())
    prompts = ROOT / "prompts"
    system = Template((prompts / "system.txt").read_text()).substitute(cleaned)
    user = Template((prompts / f"{template}.txt").read_text()).substitute(cleaned)
    return llm.json(system, user, model, max_tokens)
