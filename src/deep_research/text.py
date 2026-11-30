"""Chunking, ranking, quote verification and output sanitising. No model needed."""

import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from rank_bm25 import BM25Plus
from rapidfuzz import fuzz

WORD = re.compile(r"\w+")
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
# Digits that are part of a name (IPv6, H2, HTTP/3) are not factual figures.
NAME_WITH_DIGITS = re.compile(r"\b[A-Za-z]+(?:/|-(?=\d\b))?\d+(?:\.\d+)*[A-Za-z]*\b")
EVIDENCE_MARK = re.compile(r"\s*[\[(]\s*E\d+(?:\s*[,;]\s*E\d+)*\s*[\])]")
NEGATIONS = {"no", "not", "never", "none", "nor", "cannot", "without", "neither"}
TRANSLATE = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", "−": "-"})
MIN_QUOTE = 25


def chunk(text: str, words: int = 350, overlap: int = 50) -> list[str]:
    tokens = text.split()
    if not tokens:
        return []
    step = words - overlap
    return [" ".join(tokens[i : i + words]) for i in range(0, max(len(tokens) - overlap, 1), step)]


def tokens(text: str) -> list[str]:
    return WORD.findall(text.lower())


def rank(query: str, docs: list[str], top: int) -> list[int]:
    """Indices of the `top` documents most relevant to `query` (BM25)."""
    if not docs:
        return []
    scores = BM25Plus([tokens(d) or [""] for d in docs]).get_scores(tokens(query))
    return sorted(range(len(docs)), key=lambda i: -scores[i])[:top]


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(TRANSLATE)
    return " ".join(text.split())


def numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in NUMBER.findall(normalise(text))}


def figures(text: str) -> set[str]:
    """Numbers a claim asserts, ignoring digits inside names."""
    return numbers(NAME_WITH_DIGITS.sub(" ", normalise(text)))


def strip_marks(text: str) -> str:
    """Remove evidence IDs that the model wrote into a sentence."""
    return EVIDENCE_MARK.sub("", text).strip()


def find_quote(quote: str, source: str, threshold: float = 92) -> str | None:
    """Locate `quote` in `source` and return the source's own wording, else None.

    Small typos are tolerated; changed numbers or negations are not.
    """
    needle = re.sub(r"^(?:\.{3}|…|[\s\"'])+|(?:\.{3}|…|[\s\"'])+$", "", normalise(quote))
    hay = normalise(source)
    if len(needle) < MIN_QUOTE:
        return None
    lower_hay, lower_needle = hay.lower(), needle.lower()
    if len(lower_hay) != len(hay) or len(lower_needle) != len(needle):
        hay, needle = lower_hay, lower_needle  # rare: lower() changed length
    start = lower_hay.find(lower_needle)
    exact = start >= 0
    if exact:
        end = start + len(needle)
    else:
        match = fuzz.partial_ratio_alignment(lower_needle, lower_hay, score_cutoff=threshold)
        if match is None or match.dest_end - match.dest_start < 0.9 * len(needle):
            return None
        start, end = match.dest_start, match.dest_end
    while start > 0 and hay[start - 1].isalnum() and hay[start].isalnum():
        start -= 1
    while end < len(hay) and hay[end].isalnum() and hay[end - 1].isalnum():
        end += 1
    if needle[-1] in ".!?":  # fuzzy alignment can stop just short of the full stop
        while end < len(hay) and hay[end] in ".!?":
            end += 1
    found = hay[start:end].strip()
    if not exact:
        if numbers(needle) - numbers(found):
            return None
        negated = lambda s: sorted(  # noqa: E731
            w for w in tokens(s.replace("n't", " not")) if w in NEGATIONS
        )
        if negated(needle) != negated(found):
            return None
    return found


def canonical_url(url: str) -> str:
    """Key for de-duplication: ignores fragments, tracking parameters and `www.`."""
    parts = urlsplit(url.strip())
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in ("fbclid", "gclid")
    ]
    host = parts.netloc.lower().removeprefix("www.")
    return urlunsplit(("https", host, parts.path.rstrip("/"), urlencode(query), ""))


def sanitise(text: str) -> str:
    """Make untrusted or model-written text inert inside Markdown.

    Removes links, images and HTML so a malicious page cannot plant them in a report.
    """
    text = " ".join(text.split())
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"(?i)\b(?:https?|ftp|file|data|javascript):\S+", "(link removed)", text)
    text = re.sub(r"(?i)\bwww\.\S+", "(link removed)", text)
    return re.sub(r"([\\`*_\[\]<>|#!])", r"\\\1", text)
