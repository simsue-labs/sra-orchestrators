"""Orchestrator registry and share computation (FIP-0118 Phase 2).

Phase 1: SRA Governance admits and removes orchestrators by judgement, and
SplitRule divides the service stream in proportion to Filecoin Pay Volume (FPV).
Phase 2, as scoped by RFP 4, makes admission permissionless and replaces that
judgement with a mechanism.

This module is the executable part of the proposal:

* admission is a bond plus a burn, and a pair (payer, operator) can belong to
  exactly one orchestrator;
* the share metric is a composite of fees, distinct paying clients and
  retention, not gross volume, so a wash flow has to burn real fees for months;
* every quarterly share map is a pure function of settlement events plus the
  published parameters, and the map has a per-quarter floor so no honest
  orchestrator loses more than `MAX_STEP` of share in one transition quarter;
* a bond is slashed when self-dealing is proven, and the slashed orchestrator's
  share goes to burn rather than being redistributed to the survivors (that
  redistribution is what makes collusion profitable).

All arithmetic is exact integer arithmetic on 1e-18 shares.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .fixed import SCALE, InvariantError, checked_weights

MAX_STEP_BPS = 2_000          # a share cannot fall by more than 20% of itself per quarter
MIN_SHARE = SCALE // 10_000   # dust floor: 0.01% of the stream
CLIENT_CAP = 40
CAP_FLOOR = 6
CAP_MULTIPLE = 1.5      # C_CAP = ceil(CAP_MULTIPLE x p90 of trailing-quarter client counts)


def quote_client_cap(client_counts: list[int], multiple: float = CAP_MULTIPLE,
                     floor: int = CAP_FLOOR, ceiling: int = CLIENT_CAP) -> int:
    """The relative cap SPEC.md §3.2 recommends, quoted from a quarter's counts.

    Measured by `sra/sim/cap.py`: raising the cap costs the attacker more, but a
    cap below the honest tail clips legitimate orchestrators, so the basis is the
    90th percentile rather than the median and the result is clamped.
    """
    if not client_counts:
        raise ValueError("no client counts to quote from")
    if multiple <= 0 or floor < 1 or ceiling < floor:
        raise ValueError("need multiple > 0 and 1 <= floor <= ceiling")
    xs = sorted(client_counts)
    p90 = xs[min(len(xs) - 1, max(0, math.ceil(0.9 * len(xs)) - 1))]
    return int(min(ceiling, max(floor, math.ceil(multiple * p90))))


METRICS = ("fpv", "fees", "clients", "composite")


@dataclass
class Orchestrator:
    oid: str
    bond: int
    pairs: set[tuple[str, str]] = field(default_factory=set)
    fees: float = 0.0          # USD/day of network fees, trailing 90 days
    volume: float = 0.0        # USD/day of settled volume, trailing 90 days
    clients: float = 0.0       # distinct paying client keys
    retention: float = 0.0     # 0..1 share of clients paying > 90 days
    registered_q: int = 0
    slashed: bool = False
    defending: bool = False     # set while a self-dealing challenge is open

    def score(self, metric: str, client_cap: int = CLIENT_CAP) -> float:
        if self.slashed:
            return 0.0
        if metric == "fpv":
            return self.volume
        if metric == "fees":
            return self.fees
        if metric == "clients":
            return self.clients
        if metric == "composite":
            return (max(self.fees, 0.0) ** 0.5
                    * min(max(self.clients, 0.0), float(client_cap)) ** 0.5
                    * (1.0 + max(0.0, min(1.0, self.retention))))
        raise ValueError(metric)


class Registry:
    def __init__(self, min_bond: int, burn_share: int = SCALE // 1000,
                 share_cap: int = SCALE * 35 // 100,
                 client_cap: int = CLIENT_CAP,
                 share_bond=None) -> None:
        self.min_bond = min_bond
        # Optional bond-backed share (`sra/sim/bond.py::ShareBond`): a bond buys
        # at most the share it could pay for over its months, so the per-quarter
        # share cap becomes min(share_cap, bond-backed share). Off by default:
        # the calibration numbers in results/ were measured without it.
        self.share_bond = share_bond
        if share_bond is not None and share_bond.floor > min_bond:
            # The policy's floor is part of the same rule, so admission cannot
            # take a bond the share rule would immediately refuse.
            self.min_bond = share_bond.floor
        # Per-identity client credit. SPEC.md §3.2 quotes this from the trailing
        # quarter (quote_client_cap); the constant remains the default.
        if client_cap < 1:
            raise ValueError("client_cap must be positive")
        self.client_cap = client_cap
        self.burn_share = burn_share      # never distributed, always burned
        # No single orchestrator may hold more than this share of the stream.
        # The best-response analysis (sra/sim/adaptive.py) shows why: without a
        # cap, an attacker with a budget buys most of the stream on any metric.
        self.share_cap = share_cap
        self.orchestrators: dict[str, Orchestrator] = {}
        self.owner_of_pair: dict[tuple[str, str], str] = {}
        self.burned = 0

    # ------------------------------------------------------------ admission
    def register(self, oid: str, bond: int, pairs: list[tuple[str, str]], q: int) -> Orchestrator:
        if oid in self.orchestrators and not self.orchestrators[oid].slashed:
            raise InvariantError(f"orchestrator {oid} already registered")
        if bond < self.min_bond:
            raise PermissionError(f"bond {bond} below the floor {self.min_bond}")
        for pair in pairs:
            holder = self.owner_of_pair.get(pair)
            if holder is not None and holder != oid:
                raise PermissionError(f"pair {pair} already belongs to {holder}")
        for pair in pairs:
            self.owner_of_pair[pair] = oid
        o = Orchestrator(oid=oid, bond=bond, pairs=set(pairs), registered_q=q)
        self.orchestrators[oid] = o
        self.assert_invariants()
        return o

    def exit(self, oid: str, q: int) -> int:
        o = self.orchestrators[oid]
        if q - o.registered_q < 1:
            raise PermissionError("an orchestrator must serve at least one quarter")
        for pair in o.pairs:
            self.owner_of_pair.pop(pair, None)
        o.pairs.clear()
        refund = 0 if o.slashed else o.bond
        o.bond = 0
        self.orchestrators.pop(oid, None)
        return refund

    def slash(self, oid: str) -> None:
        """Proven self-dealing: bond goes to the challenger/burn, share to burn."""
        o = self.orchestrators[oid]
        o.slashed = True
        o.bond = 0
        for pair in o.pairs:
            self.owner_of_pair.pop(pair, None)
        o.pairs.clear()
        self.assert_invariants()

    # ---------------------------------------------------------------- shares
    def shares(self, metric: str, prev: dict[str, int] | None = None,
               apply_cap: bool = True) -> dict[str, int]:
        """The quarterly map. `apply_cap=False` returns the proportional map before
        any cap, which is what an analyst wants when asking how a parameter moves
        one orchestrator's weight (the cap flattens the answer by design)."""
        if metric not in METRICS:
            raise ValueError(metric)
        live = {oid: o.score(metric, self.client_cap) for oid, o in self.orchestrators.items()
                if not o.slashed}
        live = {oid: s for oid, s in live.items() if s > 0}
        pool = SCALE - self.burn_share
        out = {oid: 0 for oid in self.orchestrators}
        total = sum(live.values())
        if total <= 0:
            return out
        for oid, s in live.items():
            out[oid] = int(pool * s / total)
        out = self._apply_dust(out)
        self.last_uncapped = dict(out)
        if apply_cap:
            out = self._apply_cap(out, self._bond_caps())

        if prev:
            out = self._apply_floor(out, prev)
        out = self._apply_dust(out)
        self.assert_invariants(out)
        return out

    def _bond_caps(self) -> dict[str, int] | None:
        """Per-orchestrator caps from the bond each one posted, if a bond policy
        is set. `None` means one cap for everyone (the historic behaviour)."""
        if self.share_bond is None:
            return None
        return {oid: min(self.share_cap, self.share_bond.max_share_units(o.bond))
                for oid, o in self.orchestrators.items()}

    def bond_shortfalls(self, shares: dict[str, int]) -> dict[str, float]:
        """Bond still missing for the share each orchestrator holds.

        A bond policy caps the share a bond buys, so a shortfall means the cap
        bound (the orchestrator wanted more than its bond allowed) — the number
        a reviewer needs to answer "is this bond the deterrent?".
        """
        if self.share_bond is None:
            return {}
        wanted = getattr(self, "last_uncapped", {}) or {}
        out = {}
        for oid, o in self.orchestrators.items():
            held = max(shares.get(oid, 0), wanted.get(oid, 0))
            if not held:
                continue
            gap = round(max(0.0, self.share_bond.required_bond_usd(held) - o.bond), 2)
            if gap > 0:
                out[oid] = gap
        return out

    def cap_withheld(self, shares: dict[str, int]) -> dict[str, int]:
        """Share units the cap (stream cap or bond-backed cap) withheld.

        A reviewer reads this next to `bond_shortfalls`: the first says how much
        weight was clipped, the second whether a bond was the reason.
        """
        wanted = getattr(self, "last_uncapped", {}) or {}
        out = {}
        for oid in shares:
            withheld = wanted.get(oid, 0) - shares.get(oid, 0)
            if withheld > 0:
                out[oid] = withheld
        return out

    def _apply_cap(self, out: dict[str, int], caps: dict[str, int] | None = None) -> dict[str, int]:
        """Water-fill: cap any share above its cap (the stream cap, or the share
        the orchestrator's bond buys) and hand the excess to the orchestrators
        with room, in proportion to their share. Whatever nobody can hold is
        burned, never handed to an orchestrator past its own cap."""
        cap_for = (lambda o: caps.get(o, self.share_cap)) if caps else (lambda o: self.share_cap)
        for _ in range(8):
            over = [o for o, v in out.items() if v > cap_for(o)]
            if not over:
                break
            excess = 0
            for o in over:
                excess += out[o] - cap_for(o)
                out[o] = cap_for(o)
            excess = self._share_excess(out, excess, cap_for)
            if excess:
                break          # no room left anywhere: the rest is burned
        return out

    def _share_excess(self, out: dict[str, int], excess: int, cap_for) -> int:
        """Hand `excess` to the orchestrators below their cap, proportionally,
        never past a cap. Returns what could not be placed."""
        for _ in range(8):
            if excess <= 0:
                break
            recv = [o for o in out if out[o] > 0 and out[o] < cap_for(o)]
            if not recv:
                break
            base = sum(out[o] for o in recv)
            moved = 0
            for o in recv:
                room = cap_for(o) - out[o]
                add = min(room, (excess * out[o]) // base) if base else 0
                out[o] += add
                moved += add
            if moved == 0:
                break
            excess -= moved
        return excess

    def _apply_floor(self, new: dict[str, int], prev: dict[str, int]) -> dict[str, int]:
        """No live orchestrator loses more than MAX_STEP_BPS of its previous
        share in a single quarter, funded out of what other orchestrators
        gained (proportionally), so the map still sums to the pool. If nobody
        gained, the floor cannot be honoured without diluting another loser,
        and the raw map stands: the guarantee is bounded by available gain and
        is stated that way in SPEC.md."""
        out = dict(new)
        deficit = 0
        floored: set[str] = set()
        for oid, got in new.items():
            was = prev.get(oid, 0)
            if was and got < was - (was * MAX_STEP_BPS) // 10_000:
                floor = was - (was * MAX_STEP_BPS) // 10_000
                deficit += floor - got
                out[oid] = floor
                floored.add(oid)
        if deficit:
            gainers = [o for o in out if o not in floored
                       and out[o] > prev.get(o, 0)]
            room = sum(out[o] - prev.get(o, 0) for o in gainers)
            if room <= 0:
                return new
            for o in gainers:
                take = min(out[o] - prev.get(o, 0),
                           ((out[o] - prev.get(o, 0)) * deficit) // room)
                out[o] -= take
        return out

    def _apply_dust(self, out: dict[str, int]) -> dict[str, int]:
        """Zero dust and hand its share to the live orchestrators in proportion,
        so a dust row does not silently reduce the distributed total."""
        dust = 0
        for oid, s in list(out.items()):
            if 0 < s < MIN_SHARE:
                dust += s
                out[oid] = 0
        rest = [o for o, v in out.items() if v > 0]
        room = sum(out[o] for o in rest)
        if dust and room:
            for o in rest:
                out[o] += (out[o] * dust) // room
        return out

    # --------------------------------------------------------------- checks
    def assert_invariants(self, shares: dict[str, int] | None = None) -> None:
        for oid, o in self.orchestrators.items():
            if o.bond < 0:
                raise InvariantError(f"negative bond for {oid}")
            for pair in o.pairs:
                if self.owner_of_pair.get(pair) != oid:
                    raise InvariantError(f"pair {pair} bound to {oid} but owned by "
                                         f"{self.owner_of_pair.get(pair)}")
        if shares is not None:
            checked_weights({i: s for i, s in enumerate(shares.values())})
            for oid, s in shares.items():
                if s < 0:
                    raise InvariantError(f"negative share for {oid}")
                if s > 0 and (oid not in self.orchestrators or self.orchestrators[oid].slashed):
                    raise InvariantError(f"share given to a non-live orchestrator {oid}")
            if sum(shares.values()) > SCALE:
                raise InvariantError("shares exceed the stream")


def blend(phase1: dict[str, int], phase2: dict[str, int], plan: int) -> dict[str, int]:
    """Linear migration from the Phase 1 map to the Phase 2 map.

    `plan` is 0..10000. The result must still sum to at most the stream; the
    rounding remainder is dropped (burn), never handed out.
    """
    if not 0 <= plan <= 10_000:
        raise InvariantError("plan out of range")
    out = {}
    for oid in set(phase1) | set(phase2):
        a = phase1.get(oid, 0)
        b = phase2.get(oid, 0)
        v = (a * (10_000 - plan) + b * plan) // 10_000
        if v:
            out[oid] = v
    return out
