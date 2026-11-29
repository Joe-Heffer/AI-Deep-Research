"""Search backends. Only the query text is ever sent to them."""

from dataclasses import asdict, dataclass


@dataclass
class Result:
    title: str
    url: str
    snippet: str = ""
    source: str = "web"
    text: str = ""  # abstract, used if the page itself cannot be fetched

    def dict(self) -> dict:
        return asdict(self)


class SearchError(RuntimeError):
    pass


class SearchUnavailable(SearchError):
    """The search service itself could not be reached; worth retrying later."""
