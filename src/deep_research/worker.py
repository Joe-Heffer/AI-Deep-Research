"""Background worker: picks queued jobs, runs llama-server for them, handles retries."""

import fcntl
import shutil
import signal
import subprocess
import time
import traceback

from .config import data_dir, in_window, load_config, reports_dir
from .db import DB
from .llm import LLM, LLMError
from .net import Fetcher
from .pipeline import Context, Deferred, Stopped, run_job
from .search import SearchError
from .search.router import Searcher
from .server import LlamaServer, available_gb

POLL = 30
MAX_ATTEMPTS = 8


def open_db() -> DB:
    return DB(data_dir() / "research.db")


def acquire_lock():
    """Only one worker may run. Returns the open lock file, or None."""
    handle = open(data_dir() / "worker.lock", "w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle


def next_job(db: DB, cfg: dict, now: float, window_open: bool) -> dict | None:
    eligible = []
    for job in db.jobs():
        if job["status"] != "queued" or job["not_before"] > now:
            continue
        profile = cfg["profiles"].get(job["profile"], {})
        run_now = job["options"].get("run_now")
        if profile.get("windowed") and not run_now and not window_open:
            continue
        # --now jobs first; then, inside the window, the overnight jobs; then by age.
        eligible.append((not run_now, not profile.get("windowed"), job["id"], job))
    return min(eligible, key=lambda e: e[:3])[3] if eligible else None


def notify(title: str, body: str) -> None:
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", "--app-name=Deep Research", title, body], check=False)


class Inhibitor:
    """Block system sleep while a job runs (the screen may still lock and blank)."""

    def __enter__(self):
        self.process = None
        if shutil.which("systemd-inhibit"):
            # `cat` exits when our end of the pipe closes, even if the worker is killed.
            self.process = subprocess.Popen(
                [
                    "systemd-inhibit",
                    "--what=sleep",
                    "--who=deep-research",
                    "--why=Research job running",
                    "cat",
                ],
                stdin=subprocess.PIPE,
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        return self

    def __exit__(self, *exc):
        if self.process:
            self.process.stdin.close()
            self.process.wait()


class Worker:
    def __init__(self):
        self.db = open_db()
        self.server: LlamaServer | None = None
        self.server_profile = ""

    def stop_server(self) -> None:
        if self.server:
            self.server.stop()
            self.server = None

    def ensure_server(self, name: str, cfg: dict) -> LlamaServer:
        if self.server and self.server_profile == name and self.server.alive():
            return self.server
        self.stop_server()
        profile = cfg["profiles"][name]
        free = available_gb()
        if free < profile.get("min_free_gb", 0):
            raise MemoryError(
                f"only {free:.1f} GB RAM+VRAM free, profile {name} needs "
                f"{profile['min_free_gb']} GB (close some applications)"
            )
        server = LlamaServer(profile, cfg["server"])
        server.start()
        self.server, self.server_profile = server, name
        return server

    def execute(self, job: dict, cfg: dict) -> None:
        job_id = job["id"]
        if not self.db.transition(job_id, ("queued",), "running", error=""):
            return
        self.db.log(job_id, "started")
        try:
            profile = cfg["profiles"][job["profile"]]
            server = self.ensure_server(job["profile"], cfg)
            llm = LLM(
                server.url,
                server.api_key,
                profile.get("thinking", False),
                cfg["server"]["read_timeout"],
            )
            ctx = Context(
                self.db,
                self.db.job(job_id),
                llm,
                Searcher(cfg["search"], job["options"]["academic"]),
                Fetcher(),
                window=cfg["schedule"]["window"] if profile.get("windowed") else "",
            )
            with Inhibitor():
                report = run_job(ctx)
            if report is None:
                notify("Plan ready for review", f"research plan {job_id}")
                return
            path = reports_dir() / f"job-{job_id:04d}.md"
            path.write_text(report)
            if self.db.transition(
                job_id, ("running",), "done", report_path=str(path), stage="finished", attempts=0
            ):
                self.db.log(job_id, "report written")
                notify("Research finished", f"Job {job_id}: {path}")
        except Stopped as exc:
            self.db.log(job_id, f"stopped ({exc})")
        except Deferred:
            self.db.transition(job_id, ("running",), "queued")
            self.db.log(job_id, "time window closed; will continue in the next one")
        except MemoryError as exc:
            self.stop_server()
            self.requeue(job_id, str(exc), delay=900, count=False)
        except (LLMError, SearchError) as exc:
            self.stop_server()
            self.requeue(job_id, str(exc), delay=None)
        except Exception as exc:  # keep the worker alive; the job keeps its saved steps
            self.stop_server()
            self.db.log(job_id, traceback.format_exc()[-2000:])
            self.fail(job_id, f"{type(exc).__name__}: {exc}")
        except BaseException:  # shutdown: hand the job back untouched
            self.db.transition(job_id, ("running",), "queued")
            raise

    def requeue(self, job_id: int, error: str, delay: float | None, count: bool = True) -> None:
        attempts = self.db.job(job_id)["attempts"] + count
        if attempts >= MAX_ATTEMPTS:
            self.fail(job_id, error)
            return
        delay = delay if delay is not None else min(3600, 60 * 2**attempts)
        self.db.transition(
            job_id,
            ("running",),
            "queued",
            error=error,
            attempts=attempts,
            not_before=time.time() + delay,
        )
        self.db.log(job_id, f"retry in {delay / 60:.0f} min: {error}")

    def fail(self, job_id: int, error: str) -> None:
        if self.db.transition(job_id, ("running",), "failed", error=error):
            self.db.log(job_id, f"failed: {error}")
            notify("Research failed", f"Job {job_id}: {error[:150]}")

    def run(self, once: bool = False) -> None:
        lock = acquire_lock()
        if lock is None:
            raise RuntimeError("another worker is already running")

        def terminate(*_):
            raise SystemExit(0)

        signal.signal(signal.SIGTERM, terminate)
        # We hold the lock, so anything marked running was interrupted.
        for job in self.db.jobs():
            if job["status"] == "running":
                self.db.transition(job["id"], ("running",), "queued")
                self.db.log(job["id"], "recovered after interruption")
        try:
            while True:
                cfg = load_config()
                job = next_job(self.db, cfg, time.time(), in_window(cfg["schedule"]["window"]))
                if job:
                    self.execute(job, cfg)
                    continue
                self.stop_server()  # free RAM and VRAM while idle
                if once:
                    return
                time.sleep(POLL)
        finally:
            self.stop_server()
            lock.close()
