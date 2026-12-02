"""One credit agreement as text, with the three lookups a reader needs: search, definitions, sections.

These are the tools the agent calls. They are plain string work, so the same lookups also
power the rules baseline and the tests.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .text import normalize

ROOT = Path(__file__).resolve().parent.parent
AGREEMENTS = ROOT / "data" / "agreements"

# A defined term opens with its quoted name followed by "means" (or a close variant).
_DEF_OPEN = re.compile(r'"([A-Z][^"]{1,90})"\s*(?:means|shall mean|has the meaning|shall have the meaning)')
_STOP = {"the", "a", "an", "of", "to", "and", "or", "in", "for", "on", "any", "such", "as", "by", "be", "is", "with"}


@dataclass
class Passage:
    start: int
    text: str

    def as_dict(self) -> dict:
        return {"offset": self.start, "text": self.text}


@dataclass
class Agreement:
    ticker: str
    text: str
    calls: list[dict] = field(default_factory=list)

    @classmethod
    def load(cls, ticker: str, folder: Path = AGREEMENTS) -> "Agreement":
        return cls(ticker, normalize((folder / f"{ticker}.txt").read_text(encoding="utf-8")))

    # The table of contents repeats every heading with a page number. The body starts at the first definition.
    @property
    def body_start(self) -> int:
        m = _DEF_OPEN.search(self.text)
        return max(0, m.start() - 2000) if m else 0

    def contains(self, quote: str) -> bool:
        q = normalize(quote).strip(" .;,")
        return bool(q) and q.lower() in self.text.lower()

    # ---- tools ---------------------------------------------------------------------------
    def search(self, query: str, k: int = 5, window: int = 1100) -> list[Passage]:
        """Rank windows of the body by how many query words they contain, closest matches first."""
        words = [w for w in re.findall(r"[a-z0-9.$%]+", query.lower()) if w not in _STOP]
        if not words:
            return []
        low = self.text.lower()
        anchor = max(words, key=len)
        scored: list[tuple[float, int]] = []
        for m in re.finditer(re.escape(anchor), low):
            if m.start() < self.body_start:
                continue
            lo = max(0, m.start() - window // 3)
            chunk = low[lo: lo + window]
            score = sum(1 for w in set(words) if w in chunk)
            phrase = " ".join(words)
            if phrase in chunk:
                score += 2
            scored.append((score, lo))
        scored.sort(key=lambda s: (-s[0], s[1]))
        out: list[Passage] = []
        for _, lo in scored:
            if any(abs(lo - p.start) < window // 2 for p in out):
                continue
            out.append(Passage(lo, self.text[lo: lo + window]))
            if len(out) == k:
                break
        return out

    def definition(self, term: str, limit: int = 9000) -> Passage | None:
        """The full text of a defined term, up to the next defined term."""
        pat = re.compile(r'"' + re.escape(term.strip('" ')) + r'"\s*(?:means|shall mean|has the meaning|shall have the meaning)', re.I)
        m = pat.search(self.text, self.body_start)
        if not m:
            return None
        nxt = _DEF_OPEN.search(self.text, m.end())
        end = nxt.start() if nxt else m.start() + limit
        return Passage(m.start(), self.text[m.start(): min(end, m.start() + limit)])

    def section(self, number: str, window: int = 3000) -> list[Passage]:
        """Body headings for a section number, such as 7.15 or 6.1. Cross-references are skipped."""
        num = number.strip().rstrip(".")
        pat = re.compile(r"(?<![\d.(])(?:Section\s+)?" + re.escape(num) + r"\.?\s*(?=[A-Z\[])")
        hits = []
        for m in pat.finditer(self.text, self.body_start):
            before = self.text[max(0, m.start() - 25): m.start()].lower()
            if re.search(r"(pursuant to|under|in|of|with|and|see)\s+$", before):
                continue  # "pursuant to Section 7.15 ..." is a reference, not the heading
            hits.append(Passage(m.start(), self.text[m.start(): m.start() + window]))
        return hits[-3:]

    def defined_terms_in(self, text: str) -> list[str]:
        """Capitalized multi-word terms in a passage that the agreement defines."""
        cands = set(re.findall(r"\b((?:[A-Z][a-zA-Z]+\s){1,5}[A-Z][a-zA-Z]+)\b", text))
        return sorted(t for t in cands if self.definition(t, limit=200))

    # ---- tool dispatch for the agent -----------------------------------------------------
    def call(self, name: str, args: dict) -> dict:
        self.calls.append({"tool": name, "args": args})
        if name == "search_agreement":
            return {"passages": [p.as_dict() for p in self.search(args.get("query", ""))]}
        if name == "read_definition":
            p = self.definition(args.get("term", ""))
            if not p:
                return {"error": f"no definition found for {args.get('term')!r}"}
            return {"definition": p.text, "offset": p.start, "terms_it_uses": self.defined_terms_in(p.text)[:25]}
        if name == "read_section":
            hits = self.section(args.get("number", ""))
            return {"headings": [p.as_dict() for p in hits]} if hits else {"error": "no heading found for that number"}
        return {"error": f"unknown tool {name}"}


TOOL_SPECS = [
    {
        "name": "search_agreement",
        "description": "Keyword search over the body of the credit agreement (the table of contents is skipped). Returns up to 5 passages of about 1,100 characters with their character offsets.",
        "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    },
    {
        "name": "read_definition",
        "description": 'Read the full definition of a defined term, for example "Consolidated EBITDA" or "Unrestricted Cash". Also lists other defined terms the definition uses.',
        "input_schema": {"type": "object", "properties": {"term": {"type": "string"}}, "required": ["term"]},
    },
    {
        "name": "read_section",
        "description": "Read a section of the agreement by its number, for example 7.15 or 6.1. Returns the heading and about 3,000 characters after it.",
        "input_schema": {"type": "object", "properties": {"number": {"type": "string"}}, "required": ["number"]},
    },
]
