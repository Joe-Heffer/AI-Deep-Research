"""Start and stop llama-server for a profile."""

import ctypes
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import time

import httpx

from .config import data_dir, model_path

PR_SET_PDEATHSIG = 1


def llama_binary() -> str:
    path = data_dir() / "llama.cpp/current/llama-server"
    if not path.exists():
        raise RuntimeError("llama.cpp is not installed: run scripts/install-llama.sh")
    return str(path)


def available_gb() -> float:
    """RAM available to new processes plus free VRAM."""
    total = 0.0
    with open("/proc/meminfo") as f:
        for line in f:
            if line.startswith("MemAvailable:"):
                total += int(line.split()[1]) * 1024
    drm = "/sys/class/drm"
    for card in os.listdir(drm) if os.path.isdir(drm) else []:
        if not re.fullmatch(r"card\d+", card):  # renderD* would count the same GPU twice
            continue
        try:
            with open(f"{drm}/{card}/device/mem_info_vram_total") as f_total:
                vram = int(f_total.read())
            with open(f"{drm}/{card}/device/mem_info_vram_used") as f_used:
                total += vram - int(f_used.read())
        except OSError:
            continue
    return total / 1e9


def port_in_use(port: int) -> bool:
    with socket.socket() as sock:
        return sock.connect_ex(("127.0.0.1", port)) == 0


class LlamaServer:
    def __init__(self, profile: dict, server_cfg: dict):
        self.profile = profile
        self.port = server_cfg["port"]
        self.startup_timeout = server_cfg["startup_timeout"]
        self.url = f"http://127.0.0.1:{self.port}"
        self.api_key = secrets.token_hex(16)
        self.process: subprocess.Popen | None = None
        self.log_path = data_dir() / "llama-server.log"

    def command(self) -> list[str]:
        model = model_path(self.profile["model"])
        if not model.exists():
            raise RuntimeError(
                f"model missing: run scripts/download-models.py {self.profile['model']}"
            )
        cmd = [
            llama_binary(),
            "--model",
            str(model),
            "--host",
            "127.0.0.1",
            "--port",
            str(self.port),
            "--ctx-size",
            str(self.profile["ctx"]),
            "--parallel",
            "1",
            "--no-mmproj",
            "--cache-ram",
            "0",
            *self.profile.get("server_args", []),
        ]
        if ionice := shutil.which("ionice"):
            cmd = [ionice, "-c", "2", "-n", "7", *cmd]
        return cmd

    def start(self) -> None:
        if port_in_use(self.port):
            raise RuntimeError(f"port {self.port} is already in use")
        libc = ctypes.CDLL(None, use_errno=True)
        niceness = self.profile.get("nice", 0)

        def child_setup() -> None:
            libc.prctl(PR_SET_PDEATHSIG, signal.SIGKILL)  # never outlive the worker
            os.nice(niceness)

        with open(self.log_path, "w") as log:
            self.process = subprocess.Popen(
                self.command(),
                stdout=log,
                stderr=subprocess.STDOUT,
                env={**os.environ, "LLAMA_API_KEY": self.api_key},
                preexec_fn=child_setup,
            )
        deadline = time.monotonic() + self.startup_timeout
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError(f"llama-server exited on startup, see {self.log_path}")
            try:
                if httpx.get(f"{self.url}/health", timeout=5, trust_env=False).status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(1)
        self.stop()
        raise RuntimeError(f"llama-server did not become ready, see {self.log_path}")

    def alive(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(30)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        self.process = None

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc) -> None:
        self.stop()
