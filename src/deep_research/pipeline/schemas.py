from typing import Literal

from pydantic import BaseModel, Field


class SubQuestion(BaseModel):
    question: str
    queries: list[str] = Field(min_length=1, max_length=6)


class Plan(BaseModel):
    title: str
    subquestions: list[SubQuestion] = Field(min_length=1, max_length=8)


class Quote(BaseModel):
    quote: str
    point: str


class Extraction(BaseModel):
    quotes: list[Quote] = Field(max_length=6)


class Gap(BaseModel):
    subquestion: int
    missing: str
    queries: list[str] = Field(max_length=4)


class Reflection(BaseModel):
    gaps: list[Gap] = Field(max_length=8)


class Sentence(BaseModel):
    text: str
    evidence: list[str] = Field(max_length=6)


class Paragraph(BaseModel):
    sentences: list[Sentence] = Field(max_length=8)


class Section(BaseModel):
    heading: str
    paragraphs: list[Paragraph] = Field(max_length=4)


class Summary(BaseModel):
    sentences: list[Sentence] = Field(max_length=8)


class Verdict(BaseModel):
    claim: int
    verdict: Literal["supported", "partial", "unsupported"]


class Verdicts(BaseModel):
    verdicts: list[Verdict]


class Rewrite(BaseModel):
    claim: int
    text: str


class Rewrites(BaseModel):
    rewrites: list[Rewrite]
