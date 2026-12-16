from dataclasses import dataclass
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


@dataclass(frozen=True)
class Chunk:
    source: str
    section: str
    text: str


def chunk_markdown(source: str, markdown: str) -> list[Chunk]:
    """Trocea un documento por encabezados '## ' para citar fuente y sección."""
    chunks: list[Chunk] = []
    section, buffer = "Introducción", []

    def flush() -> None:
        body = "\n".join(buffer).strip()
        if body:
            chunks.append(Chunk(source, section, body))

    for line in markdown.splitlines():
        if line.startswith("## "):
            flush()
            section, buffer = line[3:].strip(), []
        else:
            buffer.append(line)
    flush()
    return chunks


def load_chunks(kb_dir: str) -> list[Chunk]:
    chunks: list[Chunk] = []
    for path in sorted(Path(kb_dir).glob("*.md")):
        chunks.extend(chunk_markdown(path.name, path.read_text(encoding="utf-8")))
    return chunks


SPANISH_STOPWORDS = [
    "a", "al", "con", "de", "del", "el", "en", "es", "la", "las", "lo", "los", "o", "para",
    "por", "que", "qué", "se", "sigo", "si", "sin", "su", "sus", "un", "una", "y", "ante",
    "ahora", "mismo", "hay", "cuál", "cual", "como", "cómo",
]


class KnowledgeBase:
    """Recuperación TF-IDF sobre procedimientos de referencia, con citas."""

    def __init__(self, chunks: list[Chunk]):
        self._chunks = chunks
        # El título de la sección forma parte del texto indexado para que las consultas
        # que lo mencionan le den peso.
        self._vectorizer = TfidfVectorizer(strip_accents="unicode", lowercase=True,
                                           ngram_range=(1, 2), sublinear_tf=True,
                                           stop_words=SPANISH_STOPWORDS)
        self._matrix = (self._vectorizer.fit_transform([f"{c.section}\n{c.text}" for c in chunks])
                        if chunks else None)

    def __len__(self) -> int:
        return len(self._chunks)

    def search(self, query: str, k: int = 2, min_score: float = 0.05) -> list[dict]:
        if self._matrix is None or not query.strip():
            return []
        scores = cosine_similarity(self._vectorizer.transform([query]), self._matrix)[0]
        ranked = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:k]
        return [
            {
                "source": self._chunks[i].source,
                "section": self._chunks[i].section,
                "text": self._chunks[i].text,
                "score": round(float(scores[i]), 3),
            }
            for i in ranked if scores[i] >= min_score
        ]
