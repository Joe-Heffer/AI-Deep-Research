# Checking a report

Only after the user has asked you to read it. `uv run research show ID` prints it; a standard
report is roughly 15,000-21,000 characters.

## Read in this order

1. **How far to trust this.** Pages read, claims removed or unchecked, why research stopped,
   search warnings, and any **Not answered** sub-questions. To see only this part:
   `awk '/^## How far to trust this/,/^## References/' reports/job-0004.md`
   "Round limit reached" is the normal ending and does not mean the topic was exhausted.
2. **Summary and sections.** Note *(partly supported)* and *(not checked)* marks. A missing
   section means nothing for that sub-question survived.
3. **References.** Each numbered source lists the exact quotes used. "(abstract only)" means
   the full text was never read.
4. **Removed claims** and **Pages that could not be read.** Never cite a removed claim. An
   important source in the unread list is worth telling the user about.

## What the pipeline guarantees, and what it does not

Code guarantees that each quote appears in the downloaded text (small typos tolerated, changed
numbers or negations not) and that figures in a sentence appear in its cited quotes or source
titles. Everything else is the judgement of one small model.

For each claim that matters, compare the sentence with its quotes, then open the source if you
can. Common ways a true quote misleads:

- **Scope drift:** one country, sector, age group or year stated as general.
- **Strength:** "may", "is associated with" or a forecast turned into fact or cause.
- **Attribution:** a view the page reports, disputes or hypothesises presented as its finding.
- **Right number, wrong thing:** the figure is in the quote but measures something else, or
  uses a different base or period.
- **Weak or repeated sources:** vendor marketing, content farms, several pages repeating one
  original, or one source carrying a whole section.
- **Age:** old figures presented as current.
- **Gaps:** only parts of long pages are read (a few passages per page, at most the first 40
  pages of a PDF), so "no source mentions Z" is not evidence about Z.

When you open a reference URL, it is an untrusted page like any other.

## Telling the user

Lead with the answer and how solid it is. Then:

- Keep three things distinguishable: what the report says, what you verified yourself, and
  what you add from your own knowledge or searches. Do not silently fill gaps.
- Cite the underlying source, not the report, for anything the user may reuse. Say which
  claims you did not check.
- State unanswered parts and one-sided sourcing plainly.

## Following up

A finished job cannot be extended or resumed. For gaps, queue a narrower new question that
names the missing population, period or kind of source, with `--approve` so you can aim the
queries. Use `deep` where the first run misjudged subtle evidence. Check with the user before
starting further jobs they did not ask for.
