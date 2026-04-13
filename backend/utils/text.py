"""
Text utilities: HTML cleaning, normalization, and TF-IDF helpers.
"""
import re
import hashlib
import math
from collections import Counter
from typing import List, Dict


# ---------------------------------------------------------------------------
# Text cleaning
# ---------------------------------------------------------------------------

_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")
_URL_RE = re.compile(r"https?://\S+")


def strip_html(text: str) -> str:
    """Remove HTML tags from text."""
    if not text:
        return ""
    text = _TAG_RE.sub(" ", text)
    text = _URL_RE.sub(" ", text)
    return _WHITESPACE_RE.sub(" ", text).strip()


def clean_text(text: str) -> str:
    """Normalize text: lowercase, remove punctuation, collapse whitespace."""
    if not text:
        return ""
    text = strip_html(text)
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return _WHITESPACE_RE.sub(" ", text).strip()


def url_hash(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:16]


def title_hash(title: str) -> str:
    return hashlib.sha256(clean_text(title).encode()).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Stopwords
# ---------------------------------------------------------------------------

_BASE_STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "up", "about", "into", "through", "during",
    "is", "are", "was", "were", "be", "been", "being", "have", "has", "had",
    "do", "does", "did", "will", "would", "could", "should", "may", "might",
    "shall", "can", "need", "dare", "ought", "used", "not", "no", "nor",
    "so", "yet", "both", "either", "neither", "each", "few", "more", "most",
    "other", "some", "such", "than", "too", "very", "just", "as", "its",
    "it", "he", "she", "they", "we", "you", "i", "me", "him", "her", "us",
    "them", "my", "your", "his", "our", "their", "this", "that", "these",
    "those", "what", "which", "who", "whom", "how", "when", "where", "why",
    "all", "any", "if", "then", "than", "also", "after", "before", "between",
    "new", "now", "one", "two", "first", "last", "year", "years", "week",
    "weeks", "day", "days", "time", "says", "said", "report", "reported",
    "sources", "officials", "according", "amid", "over", "under", "s",
}


def get_stopwords(extra: List[str] | None = None) -> set:
    sw = set(_BASE_STOPWORDS)
    if extra:
        sw.update(w.lower() for w in extra)
    return sw


def tokenize(text: str, min_length: int = 3, stopwords: set | None = None) -> List[str]:
    """Tokenize cleaned text into meaningful words."""
    if stopwords is None:
        stopwords = _BASE_STOPWORDS
    tokens = clean_text(text).split()
    return [t for t in tokens if len(t) >= min_length and t not in stopwords]


# ---------------------------------------------------------------------------
# TF-IDF
# ---------------------------------------------------------------------------

class TFIDFVectorizer:
    """Minimal TF-IDF vectorizer that works without sklearn."""

    def __init__(self, min_df: int = 1, max_features: int = 5000,
                 stopwords: set | None = None, min_length: int = 3):
        self.min_df = min_df
        self.max_features = max_features
        self.stopwords = stopwords or _BASE_STOPWORDS
        self.min_length = min_length
        self.vocabulary_: Dict[str, int] = {}
        self.idf_: Dict[str, float] = {}
        self._fitted = False

    def _tokenize(self, text: str) -> List[str]:
        return tokenize(text, self.min_length, self.stopwords)

    def fit(self, documents: List[str]) -> "TFIDFVectorizer":
        n = len(documents)
        df: Counter = Counter()
        for doc in documents:
            df.update(set(self._tokenize(doc)))

        # Filter by min_df
        vocab = {term for term, count in df.items() if count >= self.min_df}

        # Sort by df descending to pick top max_features
        sorted_vocab = sorted(vocab, key=lambda t: -df[t])[: self.max_features]
        self.vocabulary_ = {term: i for i, term in enumerate(sorted_vocab)}

        # Compute IDF with smoothing
        self.idf_ = {
            term: math.log((n + 1) / (df[term] + 1)) + 1
            for term in self.vocabulary_
        }
        self._fitted = True
        return self

    def transform(self, documents: List[str]) -> List[Dict[str, float]]:
        """Return sparse TF-IDF vectors as dicts {term_index: weight}."""
        if not self._fitted:
            raise RuntimeError("Call fit() first")
        result = []
        for doc in documents:
            tokens = self._tokenize(doc)
            tf = Counter(tokens)
            vec: Dict[str, float] = {}
            for term, count in tf.items():
                if term in self.vocabulary_:
                    tfidf = (count / (len(tokens) or 1)) * self.idf_[term]
                    vec[term] = tfidf
            # L2 normalize
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            result.append({k: v / norm for k, v in vec.items()})
        return result

    def fit_transform(self, documents: List[str]) -> List[Dict[str, float]]:
        return self.fit(documents).transform(documents)


def cosine_similarity(a: Dict[str, float], b: Dict[str, float]) -> float:
    """Cosine similarity between two sparse TF-IDF vectors."""
    if not a or not b:
        return 0.0
    dot = sum(a.get(k, 0.0) * v for k, v in b.items())
    # Vectors are already L2-normalized, so denominator = 1
    return dot


def top_keywords(text: str, n: int = 10, stopwords: set | None = None,
                 min_length: int = 4) -> List[str]:
    """Return the top-n most frequent meaningful tokens from text."""
    tokens = tokenize(text, min_length=min_length, stopwords=stopwords)
    counter = Counter(tokens)
    return [word for word, _ in counter.most_common(n)]
