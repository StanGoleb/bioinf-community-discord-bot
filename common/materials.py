"""Course materials without Discord or the API: loading pages, picking the relevant ones, checking quotes.

One .txt file per document in DATA_DIR/materialy, pages separated with a form feed (what `pdftotext` writes).
"""

import re
from collections import Counter
from dataclasses import dataclass

MAX_QUOTE = 300
_LETTERS = str.maketrans("ąćęłńóśźż", "acelnoszz")
_STOP = {"jest", "jaki", "jaka", "jakie", "czym", "oraz", "ktory", "ktora", "ktore", "dlaczego", "kiedy", "gdzie", "tego"}


@dataclass
class Page:
    doc: str
    number: int
    text: str


@dataclass
class Document:
    """Pages of one file joined for the API; remembers where each page starts."""

    title: str
    text: str
    starts: list   # (offset, page number)

    def page_at(self, offset):
        return max((s for s in self.starts if s[0] <= offset), default=self.starts[0])[1]


def stems(text):
    """Words cut to 5 letters: a rough answer to Polish inflection."""
    words = re.findall(r"\w+", text.lower().translate(_LETTERS))
    return [w[:5] for w in words if len(w) > 2 and w not in _STOP]


def load_pages(folder):
    pages = []
    for path in sorted(folder.glob("*.txt")):
        for number, text in enumerate(path.read_text(encoding="utf-8").split("\f"), 1):
            if text.strip():
                pages.append(Page(path.stem, number, text.strip()))
    return pages


def search(pages, question, limit=5):
    """Pages sharing the most (and the rarest) words with the question, best first."""
    wanted = set(stems(question))
    counts = [Counter(stems(p.text)) for p in pages]
    spread = Counter(word for c in counts for word in c)
    scored = []
    for i, c in enumerate(counts):
        score = sum((1 + min(c[w], 3) / 3) / spread[w] ** 0.5 for w in wanted if w in c)
        if score:
            scored.append((-score, i))
    return [pages[i] for _, i in sorted(scored)[:limit]]


def select(pages, question, max_chars):
    """Everything when it fits, otherwise the best matching pages, in reading order."""
    if sum(len(p.text) for p in pages) <= max_chars:
        return pages
    chosen, size = [], 0
    for page in search(pages, question, limit=len(pages)):
        if size + len(page.text) <= max_chars:
            chosen.append(page)
            size += len(page.text)
    return sorted(chosen, key=lambda p: (p.doc, p.number))


def documents(pages):
    docs = {}
    for page in pages:
        doc = docs.setdefault(page.doc, Document(page.doc, "", []))
        if doc.text:
            doc.text += "\n\n"
        doc.starts.append((len(doc.text), page.number))
        doc.text += page.text
    return list(docs.values())


def shorten(text, limit=MAX_QUOTE):
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def render(blocks, docs):
    """Answer with numbered quotes below it, or None when no quote is really in the materials.

    blocks: [(text, [(document index, start offset, cited text), ...]), ...]
    """
    answer, sources = "", []
    for text, citations in blocks:
        marks = []
        for index, start, cited in citations:
            if not 0 <= index < len(docs) or not cited.strip() or cited not in docs[index].text:
                continue
            source = f"„{shorten(cited)}” ({docs[index].title}, str. {docs[index].page_at(start)})"
            if source not in sources:
                sources.append(source)
            marks.append(sources.index(source) + 1)
        answer += text + "".join(f" [{m}]" for m in dict.fromkeys(marks))
    if not sources:
        return None
    return answer.strip() + "\n\n" + "\n".join(f"[{i}] {s}" for i, s in enumerate(sources, 1))


def chunks(text, size=1900):
    """Splits a message at line ends (or hard, for a very long line)."""
    parts = [""]
    for line in text.split("\n"):
        while len(line) > size:
            parts.append(line[:size])
            line = line[size:]
        if len(parts[-1]) + len(line) + 1 > size:
            parts.append("")
        parts[-1] += line + "\n"
    return [p.strip() for p in parts if p.strip()]
