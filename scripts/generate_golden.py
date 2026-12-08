"""
scripts/generate_golden.py

Build a golden evaluation set from the Movies Dataset CSV files.

All generated queries use movie IDs that exist in the selected corpus slice,
so eval scores are not capped by missing documents.

Usage
-----
    python scripts/generate_golden.py
    python scripts/generate_golden.py --limit 5000 --output app/eval/golden_smoke.json
    python scripts/generate_golden.py --seed 42 --counts navigational=10,exploratory=12
"""

from __future__ import annotations

import argparse
import ast
import csv
import json
import random
import re
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, DefaultDict, Iterable, Sequence

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
CSV_PATH = DATA_DIR / "movies_metadata.csv"
DEFAULT_OUTPUT = PROJECT_ROOT / "app" / "eval" / "golden_generated.json"

DEFAULT_COUNTS: dict[str, int] = {
    "navigational": 8,
    "exploratory": 11,
    "vague": 8,
    "genre_combo": 7,
    "actor_director": 7,
}

QUERY_TYPES = tuple(DEFAULT_COUNTS.keys())


def is_usable_movie_id(value: object) -> bool:
    """True when the metadata id can be stored as a movie id."""
    if value is None:
        return False
    text = str(value).strip()
    if text == "" or text.lower() == "nan":
        return False
    try:
        number = float(text)
    except ValueError:
        return False
    return number.is_integer() and number >= 0


def parse_genres(genres_str: object) -> list[str]:
    """Parse a genres cell into name strings."""
    if not isinstance(genres_str, str):
        return []
    try:
        parsed: object = ast.literal_eval(genres_str)
    except (ValueError, SyntaxError):
        try:
            parsed = json.loads(genres_str)
        except (json.JSONDecodeError, TypeError):
            return []
    if not isinstance(parsed, list):
        return []
    names: list[str] = []
    for item in parsed:
        if isinstance(item, dict):
            name = item.get("name")
            if isinstance(name, str) and name:
                names.append(name)
    return names


@dataclass(frozen=True)
class GoldenQuery:
    query: str
    relevant_ids: list[str]
    query_type: str
    notes: str


@dataclass(frozen=True)
class MovieRecord:
    movie_id: str
    title: str
    overview: str
    genres: list[str]
    year: int
    vote_count: int
    popularity: float


def _to_int(value: object, default: int = 0) -> int:
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return default


def _to_float(value: object, default: float = 0.0) -> float:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return default


def _parse_year(release_date: object) -> int | None:
    if release_date is None:
        return None
    text = str(release_date).strip()
    if not text or text.lower() == "nan":
        return None
    try:
        return datetime.fromisoformat(text[:10]).year
    except ValueError:
        return None


def load_clean_movies(csv_path: Path = CSV_PATH) -> list[MovieRecord]:
    """Load and clean movies using the same rules as scripts/load_data.py."""
    if not csv_path.exists():
        raise SystemExit(f"movies_metadata.csv not found at {csv_path}")

    records: list[MovieRecord] = []
    with csv_path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            if not is_usable_movie_id(row.get("id")):
                continue

            title = (row.get("title") or "").strip()
            overview = (row.get("overview") or "").strip()
            genres = parse_genres(row.get("genres"))
            year = _parse_year(row.get("release_date"))

            if not title or not overview or not genres or year is None:
                continue

            records.append(
                MovieRecord(
                    movie_id=str(int(float(str(row["id"]).strip()))),
                    title=title,
                    overview=overview,
                    genres=genres,
                    year=year,
                    vote_count=_to_int(row.get("vote_count")),
                    popularity=_to_float(row.get("popularity")),
                )
            )
    return records


def parse_keywords_cell(cell: object) -> list[str]:
    """Parse a keywords.csv cell into lowercase keyword names."""
    if not isinstance(cell, str):
        return []
    try:
        parsed: object = ast.literal_eval(cell)
    except (ValueError, SyntaxError):
        return []
    if not isinstance(parsed, list):
        return []
    names: list[str] = []
    for item in parsed:
        if isinstance(item, dict):
            name = item.get("name")
            if isinstance(name, str) and name.strip():
                names.append(name.strip().lower())
    return names


def load_keyword_index(movie_ids: set[str]) -> dict[str, list[str]]:
    """Map keyword -> movie IDs (restricted to the selected corpus)."""
    keywords_path = DATA_DIR / "keywords.csv"
    if not keywords_path.exists():
        return {}

    keyword_to_movies: DefaultDict[str, list[str]] = defaultdict(list)
    with keywords_path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            movie_id = str(int(row["id"]))
            if movie_id not in movie_ids:
                continue
            for keyword in parse_keywords_cell(row.get("keywords")):
                keyword_to_movies[keyword].append(movie_id)
    return dict(keyword_to_movies)


def load_credits_index(movie_ids: set[str]) -> dict[str, dict[str, list[str]]]:
    """Map movie_id -> {cast, directors} for movies in the corpus."""
    credits_path = DATA_DIR / "credits.csv"
    if not credits_path.exists():
        return {}

    index: dict[str, dict[str, list[str]]] = {}
    with credits_path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            movie_id = str(int(row["id"]))
            if movie_id not in movie_ids:
                continue

            cast_names: list[str] = []
            director_names: list[str] = []

            cast_cell = row.get("cast")
            if isinstance(cast_cell, str):
                try:
                    parsed_cast: object = ast.literal_eval(cast_cell)
                except (ValueError, SyntaxError):
                    parsed_cast = []
                if isinstance(parsed_cast, list):
                    for person in parsed_cast[:3]:
                        if isinstance(person, dict):
                            name = person.get("name")
                            if isinstance(name, str) and name.strip():
                                cast_names.append(name.strip())

            crew_cell = row.get("crew")
            if isinstance(crew_cell, str):
                try:
                    parsed_crew: object = ast.literal_eval(crew_cell)
                except (ValueError, SyntaxError):
                    parsed_crew = []
                if isinstance(parsed_crew, list):
                    for person in parsed_crew:
                        if not isinstance(person, dict):
                            continue
                        if person.get("job") == "Director":
                            name = person.get("name")
                            if isinstance(name, str) and name.strip():
                                director_names.append(name.strip())

            if cast_names or director_names:
                index[movie_id] = {
                    "cast": cast_names,
                    "directors": director_names,
                }
    return index


def sort_by_quality(movies: Sequence[MovieRecord]) -> list[MovieRecord]:
    """Prefer well-known titles when sampling."""
    return sorted(movies, key=lambda movie: (movie.vote_count, movie.popularity), reverse=True)


def extract_overview_phrase(overview: str, rng: random.Random) -> str | None:
    """Pick a natural-language phrase from an overview for exploratory queries."""
    sentences = [part.strip() for part in re.split(r"[.!?]+", overview) if part.strip()]
    candidates = [sentence for sentence in sentences if 35 <= len(sentence) <= 140]
    if not candidates:
        words = overview.split()
        if len(words) < 8:
            return None
        return " ".join(words[:12]).lower()

    sentence = rng.choice(candidates)
    words = sentence.split()
    if len(words) > 14:
        start = rng.randint(0, max(0, len(words) - 10))
        sentence = " ".join(words[start : start + 12])
    return sentence.lower()


def overview_descriptor_words(overview: str, count: int = 2) -> list[str]:
    """Return rare-ish content words from an overview for actor/director queries."""
    stopwords = {
        "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
        "of", "with", "by", "from", "as", "is", "are", "was", "were", "be",
        "been", "being", "have", "has", "had", "do", "does", "did", "will",
        "would", "could", "should", "may", "might", "must", "shall", "can",
        "his", "her", "their", "its", "our", "your", "who", "that", "this",
        "when", "where", "what", "which", "while", "after", "before", "into",
        "through", "during", "than", "then", "them", "they", "she", "he", "it",
        "we", "you", "him", "her", "one", "two", "new", "old", "young", "life",
    }
    words = re.findall(r"[a-zA-Z']+", overview.lower())
    content = [word for word in words if len(word) > 3 and word not in stopwords]
    if not content:
        return []
    # Prefer later words — they often carry plot specifics.
    return content[-count:]


def dedupe_queries(queries: Iterable[GoldenQuery]) -> list[GoldenQuery]:
    seen: set[tuple[str, str]] = set()
    unique: list[GoldenQuery] = []
    for item in queries:
        key = (item.query.lower(), item.query_type)
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


def generate_navigational(
    movies: Sequence[MovieRecord],
    count: int,
    rng: random.Random,
) -> list[GoldenQuery]:
    """Exact-title lookups sampled from popular in-corpus movies."""
    candidates = sort_by_quality(movies)
    rng.shuffle(candidates)

    queries: list[GoldenQuery] = []
    for movie in candidates:
        if len(queries) >= count:
            break
        if len(movie.title) < 3:
            continue
        queries.append(
            GoldenQuery(
                query=movie.title,
                relevant_ids=[movie.movie_id],
                query_type="navigational",
                notes=(
                    f"Generated navigational title lookup for '{movie.title}' "
                    f"(vote_count={movie.vote_count})."
                ),
            )
        )
    return queries


def generate_exploratory(
    movies: Sequence[MovieRecord],
    count: int,
    rng: random.Random,
) -> list[GoldenQuery]:
    """Paraphrase-style queries derived from overview text."""
    candidates = [movie for movie in sort_by_quality(movies) if len(movie.overview) >= 80]
    rng.shuffle(candidates)

    queries: list[GoldenQuery] = []
    for movie in candidates:
        if len(queries) >= count:
            break
        phrase = extract_overview_phrase(movie.overview, rng)
        if not phrase:
            continue
        queries.append(
            GoldenQuery(
                query=phrase,
                relevant_ids=[movie.movie_id],
                query_type="exploratory",
                notes=(
                    f"Generated exploratory paraphrase for '{movie.title}' "
                    f"from overview text."
                ),
            )
        )
    return queries


def generate_vague(
    movies: Sequence[MovieRecord],
    keyword_index: dict[str, list[str]],
    count: int,
    rng: random.Random,
) -> list[GoldenQuery]:
    """Single broad terms mapped to a small set of highly-rated in-corpus movies."""
    movie_lookup = {movie.movie_id: movie for movie in movies}
    keyword_candidates: list[tuple[str, list[str], int]] = []

    for keyword, movie_ids in keyword_index.items():
        unique_ids = sorted(set(movie_ids), key=lambda mid: movie_lookup[mid].vote_count, reverse=True)
        if not (2 <= len(unique_ids) <= 5):
            continue
        if len(keyword.split()) > 2:
            continue
        if len(keyword) < 4:
            continue
        total_votes = sum(movie_lookup[mid].vote_count for mid in unique_ids if mid in movie_lookup)
        keyword_candidates.append((keyword, unique_ids[:3], total_votes))

    keyword_candidates.sort(key=lambda item: item[2], reverse=True)
    rng.shuffle(keyword_candidates)

    queries: list[GoldenQuery] = []
    for keyword, relevant_ids, _score in keyword_candidates:
        if len(queries) >= count:
            break
        queries.append(
            GoldenQuery(
                query=keyword,
                relevant_ids=relevant_ids,
                query_type="vague",
                notes=(
                    f"Generated vague keyword query; {len(relevant_ids)} in-corpus "
                    f"movies share keyword '{keyword}'."
                ),
            )
        )

    # Fallback: common genre labels if keywords are sparse.
    if len(queries) < count:
        genre_groups: DefaultDict[str, list[str]] = defaultdict(list)
        for movie in movies:
            for genre in movie.genres:
                genre_groups[genre.lower()].append(movie.movie_id)

        for genre, movie_ids in sorted(
            genre_groups.items(),
            key=lambda item: len(item[1]),
            reverse=True,
        ):
            if len(queries) >= count:
                break
            if not (3 <= len(movie_ids) <= 20):
                continue
            ranked_ids = sorted(
                movie_ids,
                key=lambda mid: movie_lookup[mid].vote_count,
                reverse=True,
            )[:3]
            queries.append(
                GoldenQuery(
                    query=genre,
                    relevant_ids=ranked_ids,
                    query_type="vague",
                    notes=f"Generated vague genre query for '{genre}'.",
                )
            )

    return queries


def generate_genre_combo(
    movies: Sequence[MovieRecord],
    count: int,
    rng: random.Random,
) -> list[GoldenQuery]:
    """Multi-genre phrases with the seed movie plus close genre neighbors."""
    candidates = [movie for movie in movies if len(movie.genres) >= 2]
    candidates = sort_by_quality(candidates)
    rng.shuffle(candidates)

    queries: list[GoldenQuery] = []
    for movie in candidates:
        if len(queries) >= count:
            break

        genre_terms = [genre.lower() for genre in movie.genres[:3]]
        query = " ".join(genre_terms)
        if len(query.split()) < 2:
            continue

        relevant_ids = [movie.movie_id]
        genre_set = set(movie.genres)
        neighbors = [
            other
            for other in movies
            if other.movie_id != movie.movie_id
            and len(genre_set & set(other.genres)) >= 2
        ]
        neighbors = sort_by_quality(neighbors)
        for neighbor in neighbors[:2]:
            relevant_ids.append(neighbor.movie_id)

        queries.append(
            GoldenQuery(
                query=query,
                relevant_ids=relevant_ids,
                query_type="genre_combo",
                notes=(
                    f"Generated genre combination from '{movie.title}' genres: "
                    f"{', '.join(movie.genres)}."
                ),
            )
        )
    return queries


def generate_actor_director(
    movies: Sequence[MovieRecord],
    credits_index: dict[str, dict[str, list[str]]],
    count: int,
    rng: random.Random,
) -> list[GoldenQuery]:
    """Director/actor name plus overview descriptors."""
    movie_lookup = {movie.movie_id: movie for movie in movies}
    candidates = [
        movie
        for movie in sort_by_quality(movies)
        if movie.movie_id in credits_index
    ]
    rng.shuffle(candidates)

    queries: list[GoldenQuery] = []
    for movie in candidates:
        if len(queries) >= count:
            break

        credits = credits_index[movie.movie_id]
        descriptors = overview_descriptor_words(movie.overview, count=2)
        if not descriptors:
            continue

        person_name: str | None = None
        role_label = "creator"
        if credits.get("directors"):
            person_name = credits["directors"][0]
            role_label = "director"
        elif credits.get("cast"):
            person_name = credits["cast"][0]
            role_label = "actor"

        if not person_name:
            continue

        query = f"{person_name} {' '.join(descriptors)}"
        queries.append(
            GoldenQuery(
                query=query,
                relevant_ids=[movie.movie_id],
                query_type="actor_director",
                notes=(
                    f"Generated {role_label} query for '{movie.title}' "
                    f"using credits.csv + overview descriptors."
                ),
            )
        )
    return queries


def parse_counts(raw: str | None) -> dict[str, int]:
    if not raw:
        return dict(DEFAULT_COUNTS)

    counts = dict(DEFAULT_COUNTS)
    for part in raw.split(","):
        if "=" not in part:
            raise ValueError(f"Invalid counts segment: {part}")
        key, value = part.split("=", 1)
        key = key.strip()
        if key not in QUERY_TYPES:
            raise ValueError(f"Unknown query type '{key}'. Valid: {', '.join(QUERY_TYPES)}")
        counts[key] = int(value.strip())
    return counts


def generate_golden_set(
    movies: Sequence[MovieRecord],
    counts: dict[str, int],
    seed: int,
) -> list[GoldenQuery]:
    rng = random.Random(seed)
    movie_ids = {movie.movie_id for movie in movies}

    keyword_index = load_keyword_index(movie_ids)
    credits_index = load_credits_index(movie_ids)

    generated: list[GoldenQuery] = []
    generated.extend(generate_navigational(movies, counts["navigational"], rng))
    generated.extend(generate_exploratory(movies, counts["exploratory"], rng))
    generated.extend(generate_vague(movies, keyword_index, counts["vague"], rng))
    generated.extend(generate_genre_combo(movies, counts["genre_combo"], rng))
    generated.extend(generate_actor_director(movies, credits_index, counts["actor_director"], rng))

    return dedupe_queries(generated)


def coverage_report(queries: Sequence[GoldenQuery], movie_ids: set[str]) -> dict[str, Any]:
    all_relevant = {rid for query in queries for rid in query.relevant_ids}
    missing = sorted(all_relevant - movie_ids, key=int)
    by_type: dict[str, int] = defaultdict(int)
    for query in queries:
        by_type[query.query_type] += 1

    return {
        "query_count": len(queries),
        "unique_relevant_ids": len(all_relevant),
        "missing_relevant_ids": missing,
        "coverage_pct": round(100.0 * (len(all_relevant) - len(missing)) / max(len(all_relevant), 1), 2),
        "counts_by_type": dict(by_type),
    }


def write_golden_json(queries: Sequence[GoldenQuery], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = [asdict(query) for query in queries]
    output_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate a golden eval dataset from movies_metadata.csv.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"Output JSON path (default: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Only use the first N cleaned rows (matches load_data.py dev slice when 5000).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for reproducible sampling (default: 42).",
    )
    parser.add_argument(
        "--counts",
        type=str,
        default=None,
        help="Per-type counts, e.g. navigational=8,exploratory=11,vague=8",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print summary stats without writing a file.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    try:
        counts = parse_counts(args.counts)
    except ValueError as exc:
        parser.error(str(exc))

    all_movies = load_clean_movies()
    if args.limit is not None:
        if args.limit <= 0:
            parser.error("--limit must be a positive integer")
        movies = all_movies[: args.limit]
    else:
        movies = all_movies

    if not movies:
        parser.error("No movies available after cleaning.")

    queries = generate_golden_set(movies, counts, seed=args.seed)
    movie_ids = {movie.movie_id for movie in movies}
    report = coverage_report(queries, movie_ids)

    print(f"Loaded {len(all_movies)} cleaned movies from CSV.")
    if args.limit is not None:
        print(f"Using corpus slice: first {len(movies)} movies.")
    print(f"Generated {report['query_count']} queries across {len(report['counts_by_type'])} types.")
    for query_type, type_count in sorted(report["counts_by_type"].items()):
        print(f"  - {query_type}: {type_count}")
    print(f"Unique relevant IDs: {report['unique_relevant_ids']}")
    print(f"Corpus coverage: {report['coverage_pct']}%")

    if report["missing_relevant_ids"]:
        print("WARNING: missing relevant IDs detected:", report["missing_relevant_ids"])
        return 1

    if args.dry_run:
        print("Dry run complete — no file written.")
        return 0

    write_golden_json(queries, args.output)
    print(f"Wrote golden set to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
