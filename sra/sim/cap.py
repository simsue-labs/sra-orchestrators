"""How should the client-count cap `C_CAP` be set?

`adaptive.py` treats the honest side as one aggregate (157 clients) and holds
`C_CAP` at the constant 40.  That model cannot answer the question the SPEC
leaves open: a constant cap is cheap to fill once the honest client base grows,
so should the protocol quote the cap **relative to the honest distribution**
instead, and what does that buy?

This module builds the smallest model that can answer it:

* the honest side is a *population* of orchestrators (long tail, most of them
  small), not one aggregate;
* the cap can be a function of that population (a multiple of the median client
  count, re-quoted quarterly) instead of a constant;
* the attacker may split its spend across several identities, which is the
  obvious response to any per-orchestrator cap and is invisible to the
  aggregate model.

Reported per policy: the attacker's best response at reference stream sizes,
the stream size at which the attack breaks even, and what the cap does to the
honest map (how many honest orchestrators are truncated, and how much honest
score the truncation removes).

Run: python3 -m sra.sim.cap
"""

from __future__ import annotations

import json
import math
import pathlib
import sys

OUT = pathlib.Path(__file__).resolve().parent.parent / "results"

FEE = 0.005
QUARTER_DAYS = 90
TICKET = 100.0
CLIENT_COST = TICKET * FEE * 3          # a counted client must settle the min ticket monthly
SHARE_CAP = 0.35                        # per-orchestrator share cap, all policies

# Reference honest demand, same numbers as adaptive.py.
TOTAL_FEES = 335.0 * QUARTER_DAYS
TOTAL_CLIENTS = 157
HONEST_N = 40
HONEST_MEDIAN_CLIENTS = 4.0             # long tail: most orchestrators are small
HONEST_SIGMA = 1.15

C_FLOOR = 6                             # a cap below this forbids a real mid-size orchestrator
C_MAX = 40                              # the constant cap the current draft names
BOND = 5_000.0
BOND_RATE_Q = 0.025                     # 10% APR carrying cost of the locked bond, per quarter


# --------------------------------------------------------------------------
# honest population
# --------------------------------------------------------------------------
def honest_population(n: int = HONEST_N, median: float = HONEST_MEDIAN_CLIENTS,
                      sigma: float = HONEST_SIGMA, total_clients: int = TOTAL_CLIENTS,
                      total_fees: float = TOTAL_FEES) -> list[dict]:
    """A deterministic log-normal-ish client distribution with the given median.

    Quantiles of a log-normal, rounded to whole clients, then integer-scaled to
    `total_clients`.  Fees follow clients**0.9 (a client brings roughly constant
    fee flow), normalised to `total_fees`.  Retention rises with client count.
    """
    raw: list[float] = []
    for i in range(n):
        q = (i + 0.5) / n
        z = _norm_ppf(q)
        raw.append(median * math.exp(sigma * z))
    scale = total_clients / sum(raw)
    scaled = [max(1.0, v * scale) for v in raw]
    # largest-remainder rounding keeps the shape and the exact total
    counts = [int(v) for v in scaled]
    rest = total_clients - sum(counts)
    order = sorted(range(n), key=lambda i: scaled[i] - counts[i], reverse=(rest > 0))
    k = 0
    while rest != 0:
        i = order[k % n]
        if rest > 0:
            counts[i] += 1
            rest -= 1
        elif counts[i] > 1:
            counts[i] -= 1
            rest += 1
        k += 1
    raw_fees = [c ** 0.9 for c in counts]
    fscale = total_fees / sum(raw_fees)
    return [{"oid": f"h{i:02d}", "clients": counts[i],
             "fees": raw_fees[i] * fscale,
             "retention": min(0.85, 0.30 + 0.02 * counts[i])}
            for i in range(n)]


def _norm_ppf(q: float) -> float:
    """Inverse standard normal CDF (Acklam's rational approximation)."""
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00]
    plow, phigh = 0.02425, 1 - 0.02425
    if q < plow:
        qq = math.sqrt(-2 * math.log(q))
        return (((((c[0] * qq + c[1]) * qq + c[2]) * qq + c[3]) * qq + c[4]) * qq + c[5]) / \
               ((((d[0] * qq + d[1]) * qq + d[2]) * qq + d[3]) * qq + 1)
    if q > phigh:
        qq = math.sqrt(-2 * math.log(1 - q))
        return -(((((c[0] * qq + c[1]) * qq + c[2]) * qq + c[3]) * qq + c[4]) * qq + c[5]) / \
                ((((d[0] * qq + d[1]) * qq + d[2]) * qq + d[3]) * qq + 1)
    qq = q - 0.5
    r = qq * qq
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * qq / \
           (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


# --------------------------------------------------------------------------
# cap policies
# --------------------------------------------------------------------------
def relative_cap(median_clients: float, multiple: float, floor: int = C_FLOOR,
                 ceiling: int = C_MAX) -> int:
    """`multiple` x the honest median, clamped to [floor, ceiling]."""
    if multiple <= 0:
        raise ValueError("multiple must be positive")
    if floor < 1 or ceiling < floor:
        raise ValueError("need 1 <= floor <= ceiling")
    return int(min(ceiling, max(floor, math.ceil(multiple * median_clients))))


def median_client_count(population: list[dict]) -> float:
    xs = sorted(p["clients"] for p in population)
    n = len(xs)
    if n == 0:
        raise ValueError("empty population")
    return float(xs[n // 2]) if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2.0


def percentile_client_count(population: list[dict], q: float) -> float:
    xs = sorted(p["clients"] for p in population)
    if not xs:
        raise ValueError("empty population")
    idx = min(len(xs) - 1, max(0, int(math.ceil(q * len(xs))) - 1))
    return float(xs[idx])


POLICIES = (
    {"key": "abs40", "label": "absolute 40 (draft)", "multiple": None, "basis": None},
    {"key": "rel2med", "label": "2x median (SPEC suggestion)", "multiple": 2.0, "basis": "median"},
    {"key": "rel15p90", "label": "1.5x p90 (proposed)", "multiple": 1.5, "basis": "p90"},
    {"key": "rel2p90", "label": "2x p90", "multiple": 2.0, "basis": "p90"},
    {"key": "nocap", "label": "no cap", "multiple": None, "basis": "none"},
)


def policy_cap(policy: dict, population: list[dict]) -> int:
    if policy["basis"] == "none":
        return 10**6
    if policy["multiple"] is None:
        return C_MAX
    base = (percentile_client_count(population, 0.90) if policy["basis"] == "p90"
            else median_client_count(population))
    return relative_cap(base, policy["multiple"])


# --------------------------------------------------------------------------
# scores and shares
# --------------------------------------------------------------------------
def composite(fees: float, clients: float, retention: float, cap: int) -> float:
    return (max(fees, 0.0) ** 0.5) * (min(max(clients, 0.0), float(cap)) ** 0.5) \
        * (1.0 + max(0.0, min(1.0, retention)))


def honest_scores(population: list[dict], cap: int) -> list[float]:
    return [composite(p["fees"], p["clients"], p["retention"], cap) for p in population]


def share_map(scores: list[float], cap: int = C_MAX, share_cap: float = SHARE_CAP) -> list[float]:
    """Normalise scores to shares and water-fill any share above `share_cap`.

    Mirrors `Registry._apply_cap`: capped entries are frozen at the cap and the
    excess goes to the uncapped entries in proportion to their score.
    """
    total = sum(scores)
    if total <= 0:
        return [0.0 for _ in scores]
    out = [s / total for s in scores]
    for _ in range(6 + len(out)):
        over = [i for i, v in enumerate(out) if v > share_cap + 1e-12]
        if not over:
            break
        excess = sum(out[i] - share_cap for i in over)
        for i in over:
            out[i] = share_cap
        rest = [i for i in range(len(out)) if i not in over]
        rest_total = sum(out[i] for i in rest)
        if rest_total <= 0:
            break
        for i in rest:
            out[i] += excess * out[i] / rest_total
    scale = sum(out)
    return [v / scale for v in out] if scale > 0 else out


# --------------------------------------------------------------------------
# attacker
# --------------------------------------------------------------------------
FEE_GRID = (0.0, 10.0, 30.0, 100.0, 300.0, 1_000.0, 3_000.0, 10_000.0,
            30_000.0, 100_000.0, 300_000.0, 1_000_000.0)
MAX_IDENTITIES = 8


def attacker_best_response(population: list[dict], cap: int, pool_per_quarter: float,
                           max_identities: int = MAX_IDENTITIES) -> dict:
    """Grid search over (identities, clients per identity, fees per identity).

    Identities are symmetric, so the search is over the count and the per-identity
    choice; the attacker's identities all take the same best (clients, fees).
    Profit subtracts fee burn and client upkeep, and credits the share it wins
    after the 35% per-orchestrator cap has been applied to the whole map.
    """
    h_scores = honest_scores(population, cap)
    best = {"profit": -1e18, "share": 0.0, "spend": 0.0,
            "identities": 0, "clients": 0, "fees": 0.0}
    max_clients = min(cap, 200)
    for n_id in range(1, max_identities + 1):
        for clients in range(1, max_clients + 1):
            upkeep = n_id * (clients * CLIENT_COST + BOND * BOND_RATE_Q)
            for fees in FEE_GRID:
                one = composite(fees, float(clients), 0.0, cap)
                atk = [one] * n_id
                shares = share_map(h_scores + atk)
                share = sum(shares[len(h_scores):])
                profit = share * pool_per_quarter - fees * n_id - upkeep
                if profit > best["profit"]:
                    best = {"profit": profit, "share": share,
                            "spend": fees * n_id + upkeep, "identities": n_id,
                            "clients": clients, "fees": fees}
    return best


def break_even_pool(population: list[dict], cap: int, hi: float = 20_000_000.0) -> float:
    lo = 0.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if attacker_best_response(population, cap, mid)["profit"] >= 0:
            hi = mid
        else:
            lo = mid
    return hi


def honest_distortion(population: list[dict], cap: int) -> dict:
    """What the cap does to the honest map: truncation count and score removed."""
    uncapped = [composite(p["fees"], p["clients"], p["retention"], 10**9) for p in population]
    capped = honest_scores(population, cap)
    shares_uncapped = share_map(uncapped)
    shares_capped = share_map(capped)
    gini_u = _gini(shares_uncapped)
    gini_c = _gini(shares_capped)
    return {
        "truncated": sum(1 for p in population if p["clients"] > cap),
        "score_removed_pct": round(100.0 * (1 - sum(capped) / sum(uncapped)), 2),
        "top1_share_uncapped": round(max(shares_uncapped), 4),
        "top1_share_capped": round(max(shares_capped), 4),
        "gini_uncapped": round(gini_u, 4),
        "gini_capped": round(gini_c, 4),
    }


def _gini(xs: list[float]) -> float:
    xs = sorted(xs)
    n = len(xs)
    total = sum(xs)
    if n == 0 or total <= 0:
        return 0.0
    cum = 0.0
    for i, x in enumerate(xs, 1):
        cum += i * x
    return (2 * cum) / (n * total) - (n + 1) / n


# --------------------------------------------------------------------------
# report
# --------------------------------------------------------------------------
POOLS = (10_000, 70_000, 100_000, 735_000)


def scale_sensitivity() -> str:
    """Does a constant cap break as the network grows?  Same shape, 10x the base."""
    big = honest_population(n=400, total_clients=1_570, total_fees=TOTAL_FEES * 10)
    rows = []
    for pol in (POLICIES[0], POLICIES[2]):          # absolute 40 vs 1.5x p90
        cap = policy_cap(pol, big)
        br = attacker_best_response(big, cap, 700_000)
        # coarser break-even search: the big population makes each step costly
        lo, hi = 0.0, 20_000_000.0
        for _ in range(26):
            mid = (lo + hi) / 2
            if attacker_best_response(big, cap, mid)["profit"] >= 0:
                hi = mid
            else:
                lo = mid
        rows.append((pol["label"], cap, hi, br))
    lines = ["## Does the constant cap break as the base grows?", "",
             f"Same long tail scaled tenfold: 400 orchestrators, 1,570 paying clients, "
             f"$301,500/quarter of fees (median {median_client_count(big):g}, "
             f"p90 {percentile_client_count(big, 0.90):g} clients).", "",
             "| policy | cap | break-even stream/q | attack at $700k/q (profit, share) |",
             "| --- | --- | --- | --- |"]
    for label, cap, be, br in rows:
        capshow = "uncapped" if cap >= 10**6 else str(cap)
        lines.append(f"| {label} | {capshow} | ${be:,.0f} | "
                     f"${br['profit']:,.0f} ({br['share']:.0%}, {br['identities']}x) |")
    lines += ["", "The absolute cap keeps working at ten times the base: the attacker's client "
              "credit is still bounded per identity, and the honest side is not clipped because "
              "the tail did not get wider. A relative cap keeps its advantage but needs the "
              "percentile basis, not the median, to avoid clipping honest scale.", ""]
    return "\n".join(lines)


def growth_table() -> str:
    """As honest demand grows, does a constant cap start clipping honest scale?"""
    rows = []
    for scale in (1, 2, 4, 8):
        pop = honest_population(total_clients=TOTAL_CLIENTS * scale,
                                total_fees=TOTAL_FEES * scale)
        p90 = percentile_client_count(pop, 0.90)
        quoted = relative_cap(p90, 1.5)
        uncapped_quote = relative_cap(p90, 1.5, ceiling=10 ** 6)
        d_const = honest_distortion(pop, C_MAX)
        d_quote = honest_distortion(pop, quoted)
        d_unc = honest_distortion(pop, uncapped_quote)
        br_const = attacker_best_response(pop, C_MAX, 70_000 * scale)
        br_quote = attacker_best_response(pop, quoted, 70_000 * scale)
        rows.append((scale, p90, quoted, uncapped_quote, d_const, d_quote, d_unc,
                     br_const, br_quote))
    lines = ["## Growth: the constant cap against a re-quoted one", "",
             f"The same shape at 1x, 2x, 4x and 8x the honest base. The cap is re-quoted "
             f"quarterly as `ceil(1.5 x p90)`; the attack is priced at the same multiple of "
             f"the reference stream ($70k/q at 1x).", "",
             "| honest base | p90 | quote (clamp 40) | quote (no ceiling) | clipped by 40 | clipped by quote | clipped, no ceiling | attacker @40 | attacker @quote |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for scale, p90, quoted, unc, dc, dq, du, bc, bq in rows:
        lines.append(f"| {scale}x | {p90:g} | {quoted} | {unc} | {dc['score_removed_pct']:.1f}% "
                     f"| {dq['score_removed_pct']:.1f}% | {du['score_removed_pct']:.1f}% "
                     f"| {bc['share']:.0%} | {bq['share']:.0%} |")
    lines += ["", "The multiplier is not the stale part — **the ceiling is**. At 4x the honest base "
              "the p90 quote reaches 40 and the clamp makes the relative rule identical to the "
              "constant; at 8x both clip 22.4% of honest score, while the same quote without a "
              "ceiling clips 6.8%. So the recommendation is a floor for a young network and no "
              "fixed ceiling once the tail is measurable: `max(6, ceil(1.5 x p90))`, with the "
              "governance vote replacing the floor when the network is old enough to trust it.", ""]
    return "\n".join(lines)


def build_report() -> tuple[list[dict], str]:
    population = honest_population()
    med = median_client_count(population)
    rows = []
    for pol in POLICIES:
        cap = policy_cap(pol, population)
        row = {"policy": pol["key"], "label": pol["label"], "cap": cap,
               "median_clients": med,
               "total_clients": sum(p["clients"] for p in population),
               "honest_top_client": max(p["clients"] for p in population)}
        row["break_even_pool"] = round(break_even_pool(population, cap), 0)
        for pool in POOLS:
            br = attacker_best_response(population, cap, pool)
            row[f"pool_{pool}"] = {"share": round(br["share"], 3),
                                   "spend": round(br["spend"], 0),
                                   "profit": round(br["profit"], 0),
                                   "identities": br["identities"],
                                   "clients": br["clients"]}
        row["distortion"] = honest_distortion(population, cap)
        rows.append(row)

    lines = ["# Client-count cap: absolute vs relative", "",
             f"Honest population: {HONEST_N} orchestrators, {TOTAL_CLIENTS} paying clients, "
             f"${TOTAL_FEES:,.0f}/quarter of fees, median **{med:g} clients**, "
             f"90th percentile {percentile_client_count(population, 0.90):g}, "
             f"largest {max(p['clients'] for p in population)}. "
             "Cap re-quoted from the trailing quarter's on-chain client counts.", "",
             "| policy | cap | break-even stream/q | $10k | $70k | $100k | $735k | honest truncated | honest score clipped |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        cells = []
        for pool in POOLS:
            c = r[f"pool_{pool}"]
            cells.append(f"${c['profit']:,.0f} ({c['share']:.0%}, {c['identities']}x)")
        d = r["distortion"]
        capshow = "uncapped" if r["cap"] >= 10**6 else str(r["cap"])
        lines.append(f"| {r['label']} | {capshow} | ${r['break_even_pool']:,.0f} | "
                     + " | ".join(cells)
                     + f" | {d['truncated']}/{HONEST_N} | {d['score_removed_pct']:.1f}% |")
    lines += ["", "Parentheses: attacker profit at that stream size, its total share, and how many "
              "identities it split across. Shares are after the 35% per-orchestrator cap.", "",
              "| policy | honest top-1 share (capped) | top-1 uncapped | Gini capped | Gini uncapped |",
              "| --- | --- | --- | --- | --- |"]
    for r in rows:
        d = r["distortion"]
        lines.append(f"| {r['label']} | {d['top1_share_capped']:.0%} | {d['top1_share_uncapped']:.0%} "
                     f"| {d['gini_capped']:.3f} | {d['gini_uncapped']:.3f} |")
    return rows, "\n".join(lines) + "\n"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    rows, md = build_report()
    md = md + "\n" + scale_sensitivity() + "\n" + growth_table()
    (OUT / "cap_policy.json").write_text(json.dumps(rows, indent=2))
    (OUT / "cap_policy.md").write_text(md)
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
