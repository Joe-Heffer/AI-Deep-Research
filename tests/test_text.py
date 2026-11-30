from deep_research.text import (
    canonical_url,
    chunk,
    figures,
    find_quote,
    rank,
    sanitise,
    strip_marks,
)

from .conftest import PAGE

QUOTE = "The Zorvex bridge opened to traffic in 1932 after six years of construction work."


def test_exact_quote_returns_source_wording():
    assert find_quote(QUOTE.upper(), PAGE) == QUOTE


def test_small_typo_tolerated_and_corrected():
    assert find_quote(QUOTE.replace("traffic", "trafic"), PAGE) == QUOTE


def test_changed_number_rejected():
    assert find_quote(QUOTE.replace("1932", "1933"), PAGE) is None


def test_dropped_negation_rejected():
    claim = "It was closed to vehicles during the 1987 repairs, according to the city archive."
    assert find_quote(claim, PAGE) is None


def test_invented_and_tiny_quotes_rejected():
    invented = "The bridge was painted bright orange by volunteers last spring."
    assert find_quote(invented, PAGE) is None
    assert find_quote("steel arch", PAGE) is None


def test_chunk_overlaps_and_covers_everything():
    words = [f"w{i}" for i in range(1000)]
    chunks = chunk(" ".join(words), words=300, overlap=50)
    assert chunks[0].split()[-50:] == chunks[1].split()[:50]
    assert set(" ".join(chunks).split()) == set(words)
    assert chunk("") == []
    assert chunk("short text") == ["short text"]


def test_rank_prefers_relevant_document():
    docs = ["cats and dogs", "steel arch bridge design", "cooking rice"]
    assert rank("bridge design", docs, 1) == [1]


def test_canonical_url():
    assert canonical_url("http://www.Example.com/a/?utm_source=x&id=2#top") == (
        "https://example.com/a?id=2"
    )


def test_sanitise_removes_links_images_and_html():
    out = sanitise(
        "See ![x](https://evil.test/?q=secret) <img src=x> [here](http://e.test) www.evil.test"
    )
    assert "evil.test" not in out and "http" not in out
    assert "<img" not in out.replace("\\<", "")


def test_figures_ignore_names_but_keep_quantities():
    assert figures("HTTP/3, TLS 1.3, IPv6 and H2 appeared in 2021 at 5,000 sites") == {
        "1.3",
        "2021",
        "5000",
    }
    assert figures("pre-1990 costs rose 40% to $12") == {"1990", "40", "12"}


def test_strip_marks():
    assert strip_marks("It opened [E3]. Twice (E1, E2).") == "It opened. Twice."
