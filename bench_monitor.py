#!/usr/bin/env python3
"""External harness for comparing the CPU overhead of GlobalMonitor strategies.

This script does NOT import or modify the framework. It drives `psrecord`
(https://pypi.org/project/psrecord/) over repeated launches of the benchmarking
framework -- one set of runs per implementation -- and then overlays the
CPU-over-time traces in a single figure plus a summary table, both suitable for
the thesis.

Requirements:
    pip install psrecord      # for `collect`
    pip install matplotlib    # for `plot`

Typical workflow (comparing two git branches without touching your working
tree, by checking the other branch out into a throwaway worktree):

    # branch A == current checkout, e.g. the p.children(recursive=True) version
    python experiments/bench_monitor.py collect \\
        --label children-recursive --repeats 5 \\
        -- python src/main.py --config experiments/configs/config_snarks.json

    # branch B in a throwaway worktree
    git worktree add /tmp/bench-process-iter monitor-process-iter
    python experiments/bench_monitor.py collect \\
        --label process-iter --repeats 5 \\
        -- python /tmp/bench-process-iter/src/main.py \\
           --config "$PWD/experiments/configs/config_snarks.json"
    git worktree remove /tmp/bench-process-iter

    # overlay everything collected so far
    python experiments/bench_monitor.py plot --title "GlobalMonitor CPU overhead"

Logs land under --outdir/<label>/runNN.txt in psrecord's native format
(columns: elapsed_s, CPU%, real_MB, virtual_MB). `plot` reads every
<label>/*.txt it finds.

Notes:
  * By default psrecord measures only the launched python process -- i.e. the
    framework plus its monitor threads, EXCLUDING solver subprocesses. That is
    the right scope for an overhead comparison, since the solvers are identical
    between runs and would only add noise. Pass --include-children to measure
    the whole process tree instead.
  * Always use several repeats per implementation: the residual cost varies
    with system-wide process churn, so one run is not representative.
  * Everything after `--` is passed to psrecord as the command to launch;
    keep options like --label before the `--`, and avoid spaces in paths.
"""

import argparse
import csv
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_OUTDIR = Path("experiments/monitor_bench")

LogRow = tuple[float, float, float, float]  # elapsed_s, cpu_pct, real_mb, virtual_mb


def _read_psrecord_log(path: Path) -> list[LogRow]:
    """Parse a psrecord log file, skipping the `#` header and any junk lines."""
    rows: list[LogRow] = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        try:
            elapsed = float(parts[0])
            cpu = float(parts[1])
            real = float(parts[2]) if len(parts) > 2 else float("nan")
            virt = float(parts[3]) if len(parts) > 3 else float("nan")
        except ValueError:
            continue
        rows.append((elapsed, cpu, real, virt))
    return rows


def _percentile(values: list[float], q: float) -> float:
    if not values:
        return float("nan")
    s = sorted(values)
    k = (len(s) - 1) * (q / 100.0)
    lo = int(k)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def _print_table(rows: list[dict[str, object]]) -> None:
    if not rows:
        return
    headers = list(rows[0].keys())
    widths = {h: max(len(h), *(len(str(r[h])) for r in rows)) for h in headers}
    sep = "  "
    header_line = sep.join(h.ljust(widths[h]) for h in headers)
    print(header_line)
    print("-" * len(header_line))
    for r in rows:
        print(sep.join(str(r[h]).ljust(widths[h]) for h in headers))


def cmd_collect(args: argparse.Namespace) -> int:
    if shutil.which("psrecord") is None:
        sys.exit("psrecord not found on PATH. Install it with: pip install psrecord")
    if not args.command:
        sys.exit("Provide the command to run after `--`, "
                 "e.g. `-- python src/main.py --config experiments/configs/config_snarks.json`")

    label_dir: Path = args.outdir / args.label
    label_dir.mkdir(parents=True, exist_ok=True)

    # psrecord takes the command to launch as a single string and shlex-splits it.
    cmd_str = " ".join(args.command)

    for i in range(1, args.repeats + 1):
        log_path = label_dir / f"run{i:02d}.txt"
        psrecord_cmd = [
            "psrecord", cmd_str,
            "--interval", str(args.interval),
            "--log", str(log_path),
        ]
        if args.include_children:
            psrecord_cmd.append("--include-children")
        print(f"[{args.label}] run {i}/{args.repeats}: {cmd_str}")
        t0 = time.perf_counter()
        rc = subprocess.run(psrecord_cmd).returncode
        wall = time.perf_counter() - t0
        if rc != 0:
            print(f"  WARNING: psrecord/command exited with code {rc}", file=sys.stderr)
        rows = _read_psrecord_log(log_path) if log_path.exists() else []
        if rows:
            cpus = [r[1] for r in rows]
            peak_rss = max((r[2] for r in rows), default=float("nan"))
            print(f"  wall={wall:7.1f}s  mean_cpu={statistics.fmean(cpus):6.1f}%  "
                  f"max_cpu={max(cpus):6.1f}%  peak_rss={peak_rss:8.1f}MB  ({len(rows)} samples)")
        else:
            print("  WARNING: no samples recorded (run too short, or psrecord failed)", file=sys.stderr)

    print(f"\nLogs written under {label_dir}/")
    return 0


def _summarize_folded(path: Path, top: int) -> None:
    """Parse py-spy `--format raw` (folded stacks) and print the hottest functions.

    SELF time = the function is the leaf of the sample (direct CPU cost).
    TOTAL time = the function appears anywhere in the sample's stack.
    Only on-CPU samples are recorded by py-spy unless --idle was passed.
    """
    self_samples: dict[str, int] = {}
    total_samples: dict[str, int] = {}
    grand_total = 0
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            stack, count_s = line.rsplit(" ", 1)
            count = int(count_s)
        except ValueError:
            continue
        grand_total += count
        frames = stack.split(";")
        # Drop the leading process/thread labels py-spy prepends.
        leaf = frames[-1]
        self_samples[leaf] = self_samples.get(leaf, 0) + count
        for fr in set(frames):
            total_samples[fr] = total_samples.get(fr, 0) + count
    if grand_total == 0:
        print("(no samples in folded output)")
        return

    def show(title: str, d: dict[str, int]) -> None:
        rows = sorted(d.items(), key=lambda kv: kv[1], reverse=True)[:top]
        width = max((len(k) for k, _ in rows), default=10)
        print(f"\n{title}")
        print(f"  {'function (file:line)'.ljust(width)}  {'samples':>8}  {'%':>7}")
        print("  " + "-" * (width + 19))
        for name, cnt in rows:
            print(f"  {name.ljust(width)}  {cnt:8d}  {100.0 * cnt / grand_total:6.2f}%")

    print(f"\nOn-CPU samples: {grand_total}")
    show(f"Top {top} by SELF time (leaf frame -- direct CPU cost):", self_samples)
    show(f"Top {top} by TOTAL time (frame appears anywhere in the stack):", total_samples)


def cmd_profile(args: argparse.Namespace) -> int:
    if shutil.which("py-spy") is None:
        sys.exit("py-spy not found on PATH. Install it with: pip install py-spy")
    if not args.command:
        sys.exit("Provide the command to run after `--`, "
                 "e.g. `-- python src/main.py --config experiments/configs/config_regular_bench.json`")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    pyspy_cmd = [
        "py-spy", "record",
        "--format", args.format,
        "--rate", str(args.rate),
        "--output", str(args.out),
    ]
    if args.subprocesses:
        pyspy_cmd.append("--subprocesses")
    if args.idle:
        pyspy_cmd.append("--idle")
    pyspy_cmd += ["--", *args.command]

    print("Running:", " ".join(pyspy_cmd))
    t0 = time.perf_counter()
    rc = subprocess.run(pyspy_cmd).returncode
    print(f"py-spy exited {rc} after {time.perf_counter() - t0:.1f}s")
    if not args.out.exists():
        sys.exit("py-spy produced no output (check ptrace permissions / kernel.yama.ptrace_scope).")
    print(f"Wrote {args.out}")

    if args.format == "raw":
        _summarize_folded(args.out, top=args.top)
        print("\n(Turn the raw file into an interactive view at https://www.speedscope.app, "
              "or an SVG with `inferno-flamegraph < FILE > out.svg`.)")
    elif args.format == "flamegraph":
        print("Open the .svg in a browser. Re-run with `--format raw` for a text breakdown.")
    return 0


def _collect_labels(outdir: Path) -> dict[str, list[Path]]:
    labels: dict[str, list[Path]] = {}
    if not outdir.exists():
        return labels
    for sub in sorted(p for p in outdir.iterdir() if p.is_dir()):
        logs = sorted(sub.glob("*.txt"))
        if logs:
            labels[sub.name] = logs
    return labels


def _mean_trace(runs: list[list[LogRow]], step: float) -> tuple[list[float], list[float]]:
    """Resample each run onto a common time grid (nearest sample) and average.

    The grid is aligned to the shortest run so the mean is over a like-for-like
    window; individual full traces are still drawn underneath, so nothing is
    hidden.
    """
    max_t = min(run[-1][0] for run in runs)
    n = max(1, int(max_t / step))
    grid = [j * step for j in range(n + 1)]
    mean_ys: list[float] = []
    for g in grid:
        vals = [min(run, key=lambda row: abs(row[0] - g))[1] for run in runs]
        mean_ys.append(statistics.fmean(vals))
    return grid, mean_ys


def _moving_average(ys: list[float], window: int) -> list[float]:
    """Centered moving average; window is in samples (>=1). Edges shrink the window."""
    window = max(1, window)
    if window == 1:
        return list(ys)
    half = window // 2
    out: list[float] = []
    for i in range(len(ys)):
        lo = max(0, i - half)
        hi = min(len(ys), i + half + 1)
        out.append(statistics.fmean(ys[lo:hi]))
    return out


def cmd_plot(args: argparse.Namespace) -> int:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        sys.exit("matplotlib is required for the plot step: pip install matplotlib")

    labels = _collect_labels(args.outdir)
    if not labels:
        sys.exit(f"No logs found under {args.outdir}/. Run `collect` first.")

    colors = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    fig, ax = plt.subplots(figsize=(9, 5))

    summary_rows: list[dict[str, object]] = []
    for idx, (label, logs) in enumerate(labels.items()):
        color = colors[idx % len(colors)]
        runs = [r for r in (_read_psrecord_log(p) for p in logs) if r]
        if not runs:
            continue

        for run in runs:
            ax.plot([t for t, *_ in run], [c for _, c, *_ in run],
                    color=color, alpha=0.12, linewidth=0.7)

        grid, mean_ys = _mean_trace(runs, args.interval)
        window = max(1, round(args.smooth_s / args.interval))
        smoothed = _moving_average(mean_ys, window)
        ax.plot(grid, smoothed, color=color, linewidth=2.4,
                label=f"{label}  (mean of {len(runs)}, {args.smooth_s:g}s avg)")

        all_cpu = [c for run in runs for _, c, *_ in run]
        walls = [run[-1][0] for run in runs]
        peak_rss_per_run = [max(r[2] for r in run) for run in runs]
        summary_rows.append({
            "label": label,
            "runs": len(runs),
            "mean_cpu_%": round(statistics.fmean(all_cpu), 1),
            "median_cpu_%": round(statistics.median(all_cpu), 1),
            "p95_cpu_%": round(_percentile(all_cpu, 95), 1),
            "max_cpu_%": round(max(all_cpu), 1),
            "mean_wall_s": round(statistics.fmean(walls), 1),
            "mean_peak_rss_mb": round(statistics.fmean(peak_rss_per_run), 1),
        })

    ax.set_xlabel("Elapsed time (s)")
    ax.set_ylabel("Process CPU (%)  -- can exceed 100% (multithreaded)")
    ax.set_title(args.title)
    ax.grid(True, alpha=0.3)
    if args.ymax is not None:
        ax.set_ylim(0, args.ymax)
    ax.legend()
    fig.tight_layout()

    args.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.out, dpi=150)
    pdf_path = args.out.with_suffix(".pdf")
    fig.savefig(pdf_path)
    print(f"Wrote {args.out}")
    print(f"Wrote {pdf_path}")

    if summary_rows:
        csv_path = args.outdir / "summary.csv"
        with csv_path.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
            writer.writeheader()
            writer.writerows(summary_rows)
        print(f"Wrote {csv_path}\n")
        _print_table(summary_rows)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("collect", help="run psrecord N times for one implementation label")
    c.add_argument("--label", required=True,
                   help="name for this implementation; becomes a sub-directory under --outdir")
    c.add_argument("--repeats", type=int, default=5, help="number of runs (default: 5)")
    c.add_argument("--interval", type=float, default=0.5,
                   help="psrecord sampling interval in seconds (default: 0.5)")
    c.add_argument("--include-children", action="store_true",
                   help="measure the whole process tree (default: framework process only)")
    c.add_argument("--outdir", type=Path, default=DEFAULT_OUTDIR,
                   help=f"output root (default: {DEFAULT_OUTDIR})")
    c.add_argument("command", nargs=argparse.REMAINDER, help="-- <command to launch>")
    c.set_defaults(func=cmd_collect)

    g = sub.add_parser("plot", help="overlay all collected traces + write a summary table")
    g.add_argument("--outdir", type=Path, default=DEFAULT_OUTDIR,
                   help=f"input root (default: {DEFAULT_OUTDIR})")
    g.add_argument("--out", type=Path, default=DEFAULT_OUTDIR / "monitor_overhead.png",
                   help="output image path (a .pdf is written alongside)")
    g.add_argument("--interval", type=float, default=0.5,
                   help="time-grid step for the mean trace; match collect's --interval (default: 0.5)")
    g.add_argument("--smooth-s", type=float, default=3.0,
                   help="centered moving-average window for the bold mean line, in seconds (default: 3.0)")
    g.add_argument("--ymax", type=float, default=None,
                   help="clip the y-axis at this CPU%% (default: auto; useful to hide shutdown spikes)")
    g.add_argument("--title", default="GlobalMonitor CPU overhead", help="figure title")
    g.set_defaults(func=cmd_plot)

    p = sub.add_parser("profile",
                       help="profile a run with py-spy to see which functions burn CPU")
    p.add_argument("--out", type=Path, default=DEFAULT_OUTDIR / "profile.svg",
                   help="output path; extension should match --format (default: profile.svg)")
    p.add_argument("--format", choices=["flamegraph", "raw", "speedscope"], default="flamegraph",
                   help="py-spy output format; 'raw' (folded stacks) also prints a text breakdown (default: flamegraph)")
    p.add_argument("--rate", type=int, default=200, help="py-spy sampling rate in Hz (default: 200)")
    p.add_argument("--subprocesses", action="store_true",
                   help="also profile child processes (useful only for Python solver helpers, e.g. CP-SAT)")
    p.add_argument("--idle", action="store_true",
                   help="include idle/blocked threads in the profile (default: on-CPU only)")
    p.add_argument("--top", type=int, default=25, help="how many functions to list with --format raw (default: 25)")
    p.add_argument("command", nargs=argparse.REMAINDER, help="-- <command to launch>")
    p.set_defaults(func=cmd_profile)

    args = parser.parse_args()
    # argparse.REMAINDER keeps a leading '--'; drop it.
    if getattr(args, "command", None) and args.command and args.command[0] == "--":
        args.command = args.command[1:]
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
