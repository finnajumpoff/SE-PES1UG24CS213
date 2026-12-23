from collections import defaultdict
from statistics import median


def streaks(points, max_gap):
    """Minutes that consecutive profitable samples lasted. A hole in the data ends a streak."""
    out, start, prev = [], None, None
    for ts, good in points:
        if start is not None and (not good or ts - prev > max_gap):
            out.append((prev - start) / 60)
            start = None
        if good and start is None:
            start = ts
        prev = ts
    if start is not None:
        out.append((prev - start) / 60)
    return out


def summarise(rows, interval):
    groups = defaultdict(list)
    for route, usd, ts, res in rows:
        groups[route, usd].append((ts, res))
    out = []
    for (route, usd), pts in sorted(groups.items()):
        pts.sort(key=lambda p: p[0])
        nets = [r.net for _, r in pts if r]
        runs = streaks([(t, bool(r and r.net > 0)) for t, r in pts], 2.5 * interval)
        out.append(dict(route=route, usd=usd, n=len(pts), unfilled=len(pts) - len(nets),
                        profitable=sum(n > 0 for n in nets) / len(pts),
                        median=median(nets) if nets else None,
                        best=max(nets) if nets else None,
                        longest=max(runs) if runs else 0))
    return out


def render(summary):
    if not summary:
        return "No data yet. Run `collect` first."
    f = lambda x: "-" if x is None else f"{x:.0f}"
    lines = [f"{'route':34}{'USD':>6}{'n':>6}{'nofill':>7}{'profit%':>9}{'median Rs':>11}{'best Rs':>9}{'longest min':>13}"]
    for s in summary:
        lines.append(f"{s['route']:34}{s['usd']:>6}{s['n']:>6}{s['unfilled']:>7}{s['profitable']:>9.0%}"
                     f"{f(s['median']):>11}{f(s['best']):>9}{s['longest']:>13.0f}")
    lines.append("\nLargest profitable size tested:")
    best = {}
    for s in summary:
        best.setdefault(s["route"], None)
        if s["profitable"] > 0:
            best[s["route"]] = max(best[s["route"]] or 0, s["usd"])
    lines += [f"  {r:34}{'never profitable' if u is None else f'${u}'}" for r, u in best.items()]
    lines.append("\nAfter fees and tax. 1% TDS is locked cash and is NOT subtracted. "
                 "Hand-entered P2P quotes are too sparse for gap durations.")
    return "\n".join(lines)
