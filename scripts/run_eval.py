"""
scripts/run_eval.py

Runs the MRR@10 evaluation against keyword_search, prints a rich
formatted table, saves the result to app/eval/results/, and
optionally updates the baseline score in PHASES.md.
"""

import argparse
import asyncio
import dataclasses
import json
import os
import sys
from datetime import datetime, timezone
from functools import partial
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm
from rich.table import Table
from rich import box

# Allow running from project root without installing the package.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from app.eval.corpus_profile import (
    CorpusProfile,
    golden_path_for_profile,
    index_limit_for_profile,
    resolve_profile,
)
from app.eval.mrr import run_eval, EvalResult
from app.search.bm25 import keyword_search
RESULTS_DIR = Path("app/eval/results")
PHASES_PATH = Path("PHASES.md")
BASELINE_MARKER = "| 1 | Keyword BM25 |"

console = Console()


# ---------------------------------------------------------------------------
# search_fn adapter
# ---------------------------------------------------------------------------

async def _search_adapter(query: str) -> list[str]:
    """Wraps keyword_search, returning only the ordered list of movie IDs."""
    result = await keyword_search(query=query, page=1, size=10)
    return [r.id for r in result["results"]]


# ---------------------------------------------------------------------------
# Rich output helpers
# ---------------------------------------------------------------------------

def _print_results_table(eval_result: EvalResult) -> None:
    table = Table(
        title="[bold]BM25 Keyword Search — MRR@10 Evaluation[/bold]",
        box=box.ROUNDED,
        show_lines=False,
        header_style="bold cyan",
    )

    table.add_column("#", style="dim", width=3, justify="right")
    table.add_column("Query", min_width=36, no_wrap=False)
    table.add_column("Type", width=14)
    table.add_column("Rank of 1st Hit", justify="center", width=15)
    table.add_column("Reciprocal Rank", justify="right", width=15)

    for i, pqr in enumerate(eval_result.per_query_results, start=1):
        rr = pqr.reciprocal_rank
        rr_str = f"{rr:.4f}"

        if rr == 0.0:
            rr_style = "bold red"
            rank_str = "[dim]—[/dim]"
        elif rr >= 1.0:
            rr_style = "bold green"
            rank_str = f"[bold green]{pqr.first_relevant_rank}[/bold green]"
        elif rr >= 0.5:
            rr_style = "green"
            rank_str = str(pqr.first_relevant_rank)
        else:
            rr_style = "yellow"
            rank_str = str(pqr.first_relevant_rank)

        table.add_row(
            str(i),
            pqr.query,
            f"[dim]{pqr.query_type}[/dim]",
            rank_str,
            f"[{rr_style}]{rr_str}[/{rr_style}]",
        )

    console.print()
    console.print(table)

    # Footer summary panel
    mrr_color = "green" if eval_result.mrr_at_10 >= 0.5 else (
        "yellow" if eval_result.mrr_at_10 >= 0.25 else "red"
    )
    footer = (
        f"  [bold]MRR@10:[/bold]          [{mrr_color}]{eval_result.mrr_at_10:.4f}[/{mrr_color}]\n"
        f"  [bold]Zero-result queries:[/bold] {eval_result.zero_result_count} "
        f"/ {len(eval_result.per_query_results)}\n"
        f"  [bold]Avg latency:[/bold]     {eval_result.avg_latency_ms:.1f} ms\n"
        f"  [bold]Mode:[/bold]            {eval_result.mode}\n"
        f"  [bold]Timestamp:[/bold]       {eval_result.timestamp}"
    )
    console.print(Panel(footer, title="[bold]Summary[/bold]", border_style="cyan"))
    console.print()


# ---------------------------------------------------------------------------
# Persist result as JSON
# ---------------------------------------------------------------------------

def _save_result(eval_result: EvalResult) -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = RESULTS_DIR / f"{ts}_keyword.json"

    # Convert dataclasses to plain dicts for JSON serialisation.
    payload = dataclasses.asdict(eval_result)
    out_path.write_text(json.dumps(payload, indent=2))
    return out_path


# ---------------------------------------------------------------------------
# Optionally update the baseline in PHASES.md
# ---------------------------------------------------------------------------

def _update_phases_baseline(mrr: float) -> None:
    if not PHASES_PATH.exists():
        console.print("[yellow]PHASES.md not found — skipping baseline update.[/yellow]")
        return

    text = PHASES_PATH.read_text()

    # Find existing baseline line
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.strip().startswith(BASELINE_MARKER.strip()):
            current = line.strip()
            console.print(
                f"\n[bold]Current baseline line in PHASES.md:[/bold]\n  {current}"
            )
            break
    else:
        console.print(
            "[yellow]Baseline row not found in PHASES.md — skipping update.[/yellow]"
        )
        return

    confirmed = Confirm.ask(
        f"\nOverwrite baseline MRR@10 in PHASES.md with [bold green]{mrr:.4f}[/bold green]?\n"
        "[dim]This number is the baseline everything is judged against.[/dim]"
    )

    if not confirmed:
        console.print("[dim]Baseline left unchanged.[/dim]")
        return

    new_line = f"| 1 | Keyword BM25 | {mrr:.4f} |\n"
    updated = text.replace(line, new_line)
    PHASES_PATH.write_text(updated)
    console.print(f"[green]PHASES.md updated → MRR@10 = {mrr:.4f}[/green]")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run MRR@10 keyword eval.")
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

    console.print(Panel(
        "[bold cyan]Running MRR@10 evaluation — keyword BM25 mode[/bold cyan]\n"
        f"Corpus: [bold]{profile}[/bold] | Golden: [dim]{golden_path}[/dim]",
        border_style="cyan",
    ))

    eval_result = await run_eval(
        search_fn=_search_adapter,
        golden_path=str(golden_path),
        mode="keyword",
        k=10,
        corpus_profile=profile,
        index_limit=index_limit_for_profile(profile),
    )

    _print_results_table(eval_result)

    saved_path = _save_result(eval_result)
    console.print(f"[dim]Result saved → {saved_path}[/dim]\n")

    _update_phases_baseline(eval_result.mrr_at_10)


if __name__ == "__main__":
    asyncio.run(main())
