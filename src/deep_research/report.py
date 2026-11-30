"""Assemble the Markdown report. All model and web text is sanitised here."""

from collections import Counter
from datetime import datetime
from urllib.parse import quote, urlsplit

from .text import sanitise

FLAGS = {"partial": " *(partly supported)*", "unchecked": " *(not checked)*"}


def safe_url(url: str) -> str:
    if urlsplit(url).scheme not in ("http", "https"):
        return ""
    return quote(url, safe=":/?#=&%+,;@!$'*-._~")


def render(job: dict, plan, summary: list[dict], sections: list[dict], research) -> str:
    evidence = {e["id"]: e for e in research.evidence}
    sources: dict[str, int] = {}
    used: dict[str, set[str]] = {}
    removed: list[str] = []
    counts: Counter = Counter()
    rewritten = 0

    def paragraph(claims: list[dict]) -> str:
        nonlocal rewritten
        out = []
        for claim in claims:
            counts[claim["verdict"]] += 1
            rewritten += bool(claim["original"])
            if claim["verdict"] == "unsupported":
                removed.append(claim["original"] or claim["text"])
                continue
            numbers = []
            for ident in claim["evidence"]:
                url = evidence[ident]["url"]
                numbers.append(sources.setdefault(url, len(sources) + 1))
                used.setdefault(url, set()).add(ident)
            marks = "".join(f"[\\[{n}\\]](#ref-{n})" for n in sorted(set(numbers)))
            out.append(f"{sanitise(claim['text'])} {marks}{FLAGS.get(claim['verdict'], '')}")
        return " ".join(out)

    lines = [
        f"# {sanitise(plan.title)}",
        "",
        f"**Question:** {sanitise(job['question'])}",
        "",
        f"Job {job['id']}, started {datetime.fromtimestamp(job['created']):%Y-%m-%d %H:%M}, "
        f"profile `{job['profile']}`.",
        "",
    ]
    if text := paragraph(summary):
        lines += ["## Summary", "", text, ""]
    for section in sections:
        body = [text for p in section["paragraphs"] if (text := paragraph(p))]
        if body:
            lines += [f"## {sanitise(section['heading'])}", ""]
            for text in body:
                lines += [text, ""]

    answered = {
        s["question"]
        for s in sections
        if any(c["verdict"] != "unsupported" for p in s["paragraphs"] for c in p)
    }
    lines += [
        "## How far to trust this",
        "",
        f"- Pages read: {research.pages}. Quotes confirmed in the page text: "
        f"{len(research.evidence)}. Quotes discarded as not found: {research.rejected}.",
        f"- Claims (including summary): {counts['supported']} supported, "
        f"{counts['partial']} partly supported, {counts['unchecked']} not checked, "
        f"{counts['unsupported']} removed. {rewritten} were reworded during checking.",
        "- The same local model wrote and checked these claims. A quote being real does "
        "not make its source right: open the references for anything important.",
        f"- Research stopped because: {research.stop_reason}.",
    ]
    for sub in plan.subquestions:
        if sub.question not in answered:
            lines.append(f"- **Not answered:** {sanitise(sub.question)}")
    for warning in sorted(research.warnings)[:10]:
        lines.append(f"- Search warning: {sanitise(warning)}")

    lines += ["", "## References", ""]
    for url, number in sources.items():
        items = sorted((evidence[i] for i in used[url]), key=lambda e: int(e["id"][1:]))
        note = " (abstract only)" if items[0]["kind"] == "abstract" else ""
        lines += [
            f'<a id="ref-{number}"></a>',
            f"**{number}.** {sanitise(items[0]['title'])}{note}  ",
            f"<{safe_url(url)}>",
            "",
        ]
        for item in items:
            lines.append(f"> {sanitise(item['quote'])}")
            lines.append("")
    if removed:
        lines += [
            "## Removed claims",
            "",
            "These were drafted but not supported by the evidence. Do not rely on them.",
            "",
        ]
        lines += [f"- {sanitise(text)}" for text in removed] + [""]
    if research.failed:
        lines += ["## Pages that could not be read", ""]
        lines += [
            f"- {sanitise(urlsplit(f['url']).netloc)}: {sanitise(f['error'])}"
            for f in research.failed[:30]
        ] + [""]
    return "\n".join(lines)
