"""
scripts/compare_eval.py

Runs MRR@10 evaluation for all three search modes (keyword, vector, hybrid),
prints a per-query three-way comparison table plus an aggregate footer, saves
hybrid results to app/eval/results/, and offers to update PHASES.md.
"""

import argparse
import asyncio
import dataclasses
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm
from rich.table import Table
from rich import box

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from app.eval.corpus_profile import (
    CorpusProfile,
    golden_path_for_profile,
    index_limit_for_profile,
    resolve_profile,
)
from app.eval.mrr import run_eval, EvalResult, QueryEvalResult
from app.search.bm25 import keyword_search
from app.search.hybrid import hybrid_search
from app.search.vector import vector_search
RESULTS_DIR = Path("app/eval/results")
PHASES_PATH = Path("PHASES.md")

console = Console()


def _eval_run_kwargs(profile: CorpusProfile) -> dict[str, object]:
    golden_path = golden_path_for_profile(profile)
    return {
        "golden_path": str(golden_path),
        "corpus_profile": profile,
        "index_limit": index_limit_for_profile(profile),
    }


def _eval_from_payload(payload: dict[str, Any]) -> EvalResult:
    return EvalResult(
        mrr_at_10=payload["mrr_at_10"],
        per_query_results=[QueryEvalResult(**r) for r in payload["per_query_results"]],
        zero_result_count=payload["zero_result_count"],
        avg_latency_ms=payload["avg_latency_ms"],
        mode=payload["mode"],
        timestamp=payload["timestamp"],
        corpus_profile=payload.get("corpus_profile", "full"),
        golden_path=payload.get("golden_path", ""),
        index_limit=payload.get("index_limit"),
        query_count=payload.get("query_count", len(payload["per_query_results"])),
    )


# ---------------------------------------------------------------------------
# Search adapters — each returns list[str] of doc IDs in ranked order
# ---------------------------------------------------------------------------

async def _kw_adapter(query: str) -> List[str]:
    result = await keyword_search(query=query, page=1, size=10)
    return [r.id for r in result["results"]]


async def _vec_adapter(query: str) -> List[str]:
    result = await vector_search(query=query, page=1, size=10)
    return [r.id for r in result["results"]]


async def _hybrid_adapter(query: str) -> List[str]:
    results, _, _ = await hybrid_search(query=query, page=1, size=10)
    return [r.id for r in results]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_latest(suffix: str) -> Optional[Tuple[Dict[str, Any], Path]]:
    """Return (payload_dict, path) for the most-recent *_{suffix}.json, or None."""
    if not RESULTS_DIR.exists():
        return None
    files = sorted(RESULTS_DIR.glob(f"*_{suffix}.json"))
    if not files:
        return None
    path = files[-1]
    return json.loads(path.read_text()), path


def _save(eval_result: EvalResult, suffix: str) -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = RESULTS_DIR / f"{ts}_{suffix}.json"
    path.write_text(json.dumps(dataclasses.asdict(eval_result), indent=2))
    return path


def _rr_map(per_query: List[Dict[str, Any]]) -> Dict[str, float]:
    """Build {query → reciprocal_rank} from a saved result's per_query_results list."""
    return {r["query"]: r["reciprocal_rank"] for r in per_query}


def _type_mrr(per_query: List[Dict[str, Any]]) -> Dict[str, float]:
    totals: Dict[str, float] = {}
    counts: Dict[str, int] = {}
    for r in per_query:
        t = r["query_type"]
        totals[t] = totals.get(t, 0.0) + r["reciprocal_rank"]
        counts[t] = counts.get(t, 0) + 1
    return {t: totals[t] / counts[t] for t in totals}


def _rr_cell(rr: float) -> str:
    if rr == 0.0:
        return "[bold red]0.0000[/bold red]"
    if rr >= 1.0:
        return "[bold green]1.0000[/bold green]"
    if rr >= 0.5:
        return f"[green]{rr:.4f}[/green]"
    return f"[yellow]{rr:.4f}[/yellow]"


def _best_of(kw: float, vec: float, hy: float) -> str:
    """Return a markup string tagging the winner across three values."""
    best = max(kw, vec, hy)
    if best == 0.0:
        return "[dim]—[/dim]"
    if hy == best:
        return "[bold green]hybrid[/bold green]"
    if vec == best:
        return "[green]vector[/green]"
    return "[cyan]keyword[/cyan]"


# ---------------------------------------------------------------------------
# Printing
# ---------------------------------------------------------------------------

def _print_per_query_table(
    golden: List[Dict[str, Any]],
    kw_rr: Dict[str, float],
    vec_rr: Dict[str, float],
    hy_rr: Dict[str, float],
) -> None:
    table = Table(
        title="[bold]Per-Query RR: Keyword vs Vector vs Hybrid[/bold]",
        box=box.ROUNDED,
        show_lines=False,
        header_style="bold magenta",
    )
    table.add_column("#", style="dim", width=3, justify="right")
    table.add_column("Query", min_width=34)
    table.add_column("Type", width=13)
    table.add_column("Keyword RR", justify="right", width=11)
    table.add_column("Vector RR", justify="right", width=10)
    table.add_column("Hybrid RR", justify="right", width=10)
    table.add_column("Best", width=9)

    for i, entry in enumerate(golden, start=1):
        q = entry["query"]
        qt = entry.get("query_type", "?")
        kw = kw_rr.get(q, 0.0)
        vec = vec_rr.get(q, 0.0)
        hy = hy_rr.get(q, 0.0)
        table.add_row(
            str(i), q, f"[dim]{qt}[/dim]",
            _rr_cell(kw), _rr_cell(vec), _rr_cell(hy),
            _best_of(kw, vec, hy),
        )

    console.print()
    console.print(table)


def _print_aggregate_table(
    kw_res: Dict[str, Any],
    vec_res: EvalResult,
    hy_res: EvalResult,
) -> None:
    kw_pq = kw_res["per_query_results"]
    vec_pq = [dataclasses.asdict(r) for r in vec_res.per_query_results]
    hy_pq = [dataclasses.asdict(r) for r in hy_res.per_query_results]

    kw_type = _type_mrr(kw_pq)
    vec_type = _type_mrr(vec_pq)
    hy_type = _type_mrr(hy_pq)

    table = Table(
        title="[bold]Aggregate MRR@10 by Query Type[/bold]",
        box=box.DOUBLE_EDGE,
        show_lines=True,
        header_style="bold cyan",
    )
    table.add_column("Metric / Query Type", style="bold")
    table.add_column("Keyword", justify="right", style="cyan")
    table.add_column("Vector", justify="right", style="green")
    table.add_column("Hybrid", justify="right", style="yellow")
    table.add_column("Best", width=9)

    kw_mrr = kw_res["mrr_at_10"]
    vec_mrr = vec_res.mrr_at_10
    hy_mrr = hy_res.mrr_at_10

    table.add_row(
        "[bold]Overall MRR@10[/bold]",
        f"{kw_mrr:.4f}", f"{vec_mrr:.4f}", f"{hy_mrr:.4f}",
        _best_of(kw_mrr, vec_mrr, hy_mrr),
    )
    table.add_row(
        "Avg Latency (ms)",
        f"{kw_res['avg_latency_ms']:.1f}",
        f"{vec_res.avg_latency_ms:.1f}",
        f"{hy_res.avg_latency_ms:.1f}",
        "",
    )
    table.add_row(
        "Zero-Result Queries",
        str(kw_res["zero_result_count"]),
        str(vec_res.zero_result_count),
        str(hy_res.zero_result_count),
        "",
    )

    all_types = sorted(set(kw_type) | set(vec_type) | set(hy_type))
    for qtype in all_types:
        kv = kw_type.get(qtype, 0.0)
        vv = vec_type.get(qtype, 0.0)
        hv = hy_type.get(qtype, 0.0)
        table.add_row(
            f"  {qtype}",
            f"{kv:.4f}", f"{vv:.4f}", f"{hv:.4f}",
            _best_of(kv, vv, hv),
        )

    console.print()
    console.print(table)

    # Sanity check
    if hy_mrr <= kw_mrr or hy_mrr <= vec_mrr:
        console.print(Panel(
            "[bold red]WARNING: Hybrid MRR@10 does NOT beat both single-mode baselines.\n"
            "Check RRF k, candidate_size, or router weight assignments.[/bold red]",
            border_style="red",
        ))
    else:
        console.print(Panel(
            f"[bold green]Hybrid beats both baselines "
            f"(+{hy_mrr - kw_mrr:.4f} vs keyword, "
            f"+{hy_mrr - vec_mrr:.4f} vs vector).[/bold green]",
            border_style="green",
        ))


# ---------------------------------------------------------------------------
# PHASES.md update
# ---------------------------------------------------------------------------

def _update_phases(kw_mrr: float, vec_mrr: float, hy_mrr: float) -> None:
    if not PHASES_PATH.exists():
        console.print("[yellow]PHASES.md not found — skipping.[/yellow]")
        return

    confirmed = Confirm.ask(
        f"\nUpdate PHASES.md with keyword={kw_mrr:.4f}, vector={vec_mrr:.4f}, hybrid={hy_mrr:.4f}?"
    )
    if not confirmed:
        console.print("[dim]PHASES.md left unchanged.[/dim]")
        return

    text = PHASES_PATH.read_text()
    replacements = {
        "| 1 | Keyword BM25 |": f"| 1 | Keyword BM25 | {kw_mrr:.4f} |",
        "| 3 | Vector only |": f"| 3 | Vector only | {vec_mrr:.4f} |",
        "| 4 | Hybrid RRF |": f"| 4 | Hybrid RRF | {hy_mrr:.4f} |",
    }
    for needle, replacement in replacements.items():
        for line in text.splitlines(keepends=True):
            if line.strip().startswith(needle.strip()):
                text = text.replace(line, replacement + "\n")
                break

    PHASES_PATH.write_text(text)
    console.print("[green]PHASES.md updated.[/green]")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Three-way MRR@10 comparison.")
    parser.add_argument(
        "--corpus",
        choices=["local_5k", "full"],
        default=None,
        help="Golden set / constraints (default: CORPUS_PROFILE env).",
    )
    return parser.parse_args()


async def main() -> None:
    args = _parse_args()
    profile: CorpusProfile = resolve_profile(args.corpus, settings.corpus_profile)
    golden_path = golden_path_for_profile(profile)
    run_meta = _eval_run_kwargs(profile)

    console.print(Panel(
        "[bold cyan]Three-Way Eval: Keyword · Vector · Hybrid[/bold cyan]\n"
        f"Corpus: [bold]{profile}[/bold] | Golden: [dim]{golden_path}[/dim]",
        border_style="cyan",
    ))

    # --- keyword: load from disk or run fresh ---
    kw_loaded = _load_latest("keyword")
    if kw_loaded:
        kw_payload, kw_path = kw_loaded
        console.print(f"[dim]Keyword: loaded from {kw_path.name}[/dim]")
    else:
        console.print("[yellow]No saved keyword result — running keyword eval now…[/yellow]")
        kw_eval = await run_eval(_kw_adapter, mode="keyword", **run_meta)
        kw_path = _save(kw_eval, "keyword")
        kw_payload = dataclasses.asdict(kw_eval)
        console.print(f"[dim]Keyword: saved to {kw_path.name}[/dim]")

    # --- vector: load from disk or run fresh ---
    vec_loaded = _load_latest("vector")
    if vec_loaded:
        vec_payload, vec_path = vec_loaded
        console.print(f"[dim]Vector: loaded from {vec_path.name}[/dim]")
        # Re-inflate into EvalResult for uniform access
        vec_result = _eval_from_payload(vec_payload)
    else:
        console.print("[yellow]No saved vector result — running vector eval now…[/yellow]")
        vec_result = await run_eval(_vec_adapter, mode="vector", **run_meta)
        vec_path = _save(vec_result, "vector")
        console.print(f"[dim]Vector: saved to {vec_path.name}[/dim]")

    # --- hybrid: always run fresh ---
    console.print("\n[bold]Running hybrid search eval…[/bold]")
    hy_result = await run_eval(_hybrid_adapter, mode="hybrid", **run_meta)
    hy_path = _save(hy_result, "hybrid")
    console.print(f"[dim]Hybrid: saved to {hy_path.name}[/dim]\n")

    # --- per-query table ---
    golden = json.loads(golden_path.read_text())
    kw_rr = _rr_map(kw_payload["per_query_results"])
    vec_rr = _rr_map([dataclasses.asdict(r) for r in vec_result.per_query_results])
    hy_rr = _rr_map([dataclasses.asdict(r) for r in hy_result.per_query_results])

    _print_per_query_table(golden, kw_rr, vec_rr, hy_rr)

    # --- aggregate / footer table ---
    _print_aggregate_table(kw_payload, vec_result, hy_result)

    # --- PHASES.md ---
    _update_phases(kw_payload["mrr_at_10"], vec_result.mrr_at_10, hy_result.mrr_at_10)


if __name__ == "__main__":
    asyncio.run(main())
