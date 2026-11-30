"""Measure speed and memory for a profile using its real server settings."""

import random
import time

from .config import load_config
from .llm import LLM
from .server import LlamaServer, available_gb


def bench(name: str, extra_args: list[str]) -> dict:
    cfg = load_config()
    profile = dict(cfg["profiles"][name])
    profile["server_args"] = [*profile.get("server_args", []), *extra_args]
    # Random words so that nothing can be served from the prompt cache.
    words = "river engine market protein orbit library contract signal glacier theory".split()
    prompt = " ".join(random.choice(words) for _ in range(1500))
    before = available_gb()
    start = time.monotonic()
    with LlamaServer(profile, cfg["server"]) as server:
        load = time.monotonic() - start
        used = before - available_gb()
        llm = LLM(
            server.url,
            server.api_key,
            profile.get("thinking", False),
            cfg["server"]["read_timeout"],
        )
        llm.chat("You are concise.", f"{prompt}\n\nWrite about 200 words about rivers.", None, 400)
        timings = llm.last_timings
    return {
        "profile": name,
        "extra_args": " ".join(extra_args),
        "load_s": round(load),
        "memory_gb": round(used, 1),
        "prompt_tok_s": round(timings.get("prompt_per_second", 0), 1),
        "prompt_tokens": timings.get("prompt_n", 0),
        "gen_tok_s": round(timings.get("predicted_per_second", 0), 2),
        "gen_tokens": timings.get("predicted_n", 0),
    }
