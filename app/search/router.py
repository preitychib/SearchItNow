"""
app/search/router.py

Rule-based intent detection for query routing.
No ML, no external models — pure string heuristics evaluated in priority order.

The output Intent controls how much weight the hybrid search assigns to the
BM25 (keyword) vs. dense vector retrieval system.
"""

import re
from app.models.schemas import Intent

# ---------------------------------------------------------------------------
# Vocabulary sets used in rules 4 and 5
# ---------------------------------------------------------------------------

_MOOD_WORDS: frozenset[str] = frozenset({
    "scary", "funny", "sad", "romantic", "dark", "feel-good",
    "feelgood", "feel good", "heartwarming", "uplifting", "depressing",
    "tense", "intense", "emotional", "terrifying", "hilarious",
})

_GENRE_WORDS: frozenset[str] = frozenset({
    "horror", "comedy", "thriller", "documentary", "action", "drama",
    "romance", "animation", "animated", "sci-fi", "scifi",
    "science fiction", "fantasy", "mystery", "crime", "western",
    "musical", "biography", "biographical", "war", "adventure",
})


def detect_intent(query: str) -> Intent:
    """Classify a raw query string into a routing Intent using ordered heuristic rules.

    Rules are evaluated in strict priority order; the first rule that matches wins.

    Rule priority:
        1. Quoted text present           → navigational  (bm25=0.9, vec=0.1)
        2. 1-2 words, all title-cased    → navigational  (bm25=0.8, vec=0.2)
        3. Query length > 6 words        → exploratory   (bm25=0.2, vec=0.8)
        4. Contains a mood word          → exploratory   (bm25=0.25, vec=0.75)
        5. Contains a genre word         → genre-based   (bm25=0.35, vec=0.65)
        6. Default fallback              → balanced      (bm25=0.5, vec=0.5)

    Parameters
    ----------
    query:
        Raw query string from the user, before any normalisation.

    Returns
    -------
    Intent
        Routing intent with type label, BM25/vector weights that sum to 1.0,
        and a ``matched_rule`` string describing which rule fired (useful for
        debug logging and eval).
    """
    stripped = query.strip()
    lower = stripped.lower()
    words = stripped.split()

    # ------------------------------------------------------------------
    # Rule 1 – quoted text indicates the user is looking for an exact
    # title or phrase, strongly preferring precise keyword matching.
    # ------------------------------------------------------------------
    if re.search(r'["\']', stripped):
        return Intent(
            type="navigational",
            bm25_weight=0.9,
            vector_weight=0.1,
            matched_rule="rule_1:quoted_text",
        )

    # ------------------------------------------------------------------
    # Rule 2 – short title-cased query (1-2 words) suggests direct title
    # lookup (e.g. "Inception", "The Matrix").  All words must start with
    # an uppercase letter to distinguish from vague single-word queries
    # like "scary" or "war".
    # ------------------------------------------------------------------
    if 1 <= len(words) <= 2 and all(w[0].isupper() for w in words if w):
        return Intent(
            type="navigational",
            bm25_weight=0.8,
            vector_weight=0.2,
            matched_rule="rule_2:short_titlecase",
        )

    # ------------------------------------------------------------------
    # Rule 3 – long descriptive query (> 6 words) is almost always a
    # natural-language description of a plot or mood, where dense vector
    # retrieval outperforms keyword matching.
    # ------------------------------------------------------------------
    if len(words) > 6:
        return Intent(
            type="exploratory",
            bm25_weight=0.2,
            vector_weight=0.8,
            matched_rule="rule_3:long_query",
        )

    # ------------------------------------------------------------------
    # Rule 4 – explicit mood word signals the user wants a feeling rather
    # than a specific title.  Vector search captures semantic similarity
    # better than BM25 for subjective mood descriptors.
    # ------------------------------------------------------------------
    # Check individual tokens and also the full lowercased string for
    # multi-word mood phrases like "feel-good" or "feel good".
    mood_hit = any(token in _MOOD_WORDS for token in lower.split()) or any(
        phrase in lower for phrase in _MOOD_WORDS if " " in phrase or "-" in phrase
    )
    if mood_hit:
        return Intent(
            type="exploratory",
            bm25_weight=0.25,
            vector_weight=0.75,
            matched_rule="rule_4:mood_word",
        )

    # ------------------------------------------------------------------
    # Rule 5 – explicit genre word: the user has a concrete category in
    # mind.  BM25 can still help (genre labels appear in keyword fields),
    # but vector search covers genre-adjacent concepts better.
    # ------------------------------------------------------------------
    genre_hit = any(token in _GENRE_WORDS for token in lower.split()) or any(
        phrase in lower for phrase in _GENRE_WORDS if " " in phrase
    )
    if genre_hit:
        return Intent(
            type="genre_based",
            bm25_weight=0.35,
            vector_weight=0.65,
            matched_rule="rule_5:genre_word",
        )

    # ------------------------------------------------------------------
    # Rule 6 – default fallback: no strong signal, split evenly.
    # ------------------------------------------------------------------
    return Intent(
        type="balanced",
        bm25_weight=0.5,
        vector_weight=0.5,
        matched_rule="rule_6:default",
    )
