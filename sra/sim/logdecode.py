"""Decode real Filecoin Pay logs into the events this model scores.

`sra/sim/indexer.py` reads `Settled(payer, operator, amount_usd, epoch)` — a
modelled event. MILESTONES.md M2 promises the reference indexer behind that model
reads *Filecoin Pay settlement events on Calibration*, with the raw events
committed. This module is the missing front end: raw RPC logs in, `Settled`
events out, with every refusal named.

It decodes the contract's own shapes, copied from `FilecoinPayV1.sol`
(FilOzone/filecoin-pay):

    RailCreated(uint256 indexed railId, address indexed payer, address indexed payee,
                IERC20 token, address operator, address validator,
                address serviceFeeRecipient, uint256 commissionRateBps)
    RailSettled(uint256 indexed railId, uint256 totalSettledAmount,
                uint256 totalNetPayeeAmount, uint256 operatorCommission,
                uint256 networkFee, uint256 settledUpTo)

Three conversions are explicit, because they are where an indexer can lie:

* **who**: a settlement names a rail; the payer and the orchestrator come from
  the rail's creation log, never from the settlement. `validator` is the SRA's
  hook; when it is unset the operator is used.
* **how much**: amounts are token base units. `decimals` converts to USD — this
  assumes the settlement token is a USD stablecoin, and says so instead of
  reading a price feed, so the share map stays a pure function of the logs.
* **when**: Filecoin epochs are 30 s. The model counts days, so `settledUpTo` is
  floored to `epochs_per_day`.

Keccak is implemented here (not imported) so a clean clone with no third-party
packages decodes real logs; the vectors below and in the tests pin it.
"""

from __future__ import annotations

from dataclasses import dataclass

from .indexer import Settled

EPOCHS_PER_DAY = 2880


class LogError(ValueError):
    """A log claims one of our topics but does not have the shape it implies."""


# ----------------------------------------------------------------- keccak-256

_MASK = (1 << 64) - 1
_RC = (
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000,
    0x000000000000808B, 0x0000000080000001, 0x8000000080008081, 0x8000000000008009,
    0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003,
    0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
    0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
)
_ROT = (
    (0, 36, 3, 41, 18), (1, 44, 10, 45, 2), (62, 6, 43, 15, 61),
    (28, 55, 25, 21, 56), (27, 20, 39, 8, 14),
)
_RATE = 136


def _rotl(v: int, n: int) -> int:
    return v if n == 0 else ((v << n) | (v >> (64 - n))) & _MASK


def keccak256(data: bytes) -> bytes:
    block = bytearray(data)
    block.append(0x01)
    while len(block) % _RATE:
        block.append(0)
    block[-1] |= 0x80
    a = [[0] * 5 for _ in range(5)]
    for off in range(0, len(block), _RATE):
        for i in range(_RATE // 8):
            a[i % 5][i // 5] ^= int.from_bytes(block[off + i * 8:off + (i + 1) * 8], "little")
        for rnd in range(24):
            c = [a[x][0] ^ a[x][1] ^ a[x][2] ^ a[x][3] ^ a[x][4] for x in range(5)]
            d = [c[(x - 1) % 5] ^ _rotl(c[(x + 1) % 5], 1) for x in range(5)]
            for x in range(5):
                for y in range(5):
                    a[x][y] ^= d[x]
            b = [[0] * 5 for _ in range(5)]
            for x in range(5):
                for y in range(5):
                    b[y][(2 * x + 3 * y) % 5] = _rotl(a[x][y], _ROT[x][y])
            for x in range(5):
                for y in range(5):
                    a[x][y] = b[x][y] ^ ((~b[(x + 1) % 5][y]) & b[(x + 2) % 5][y] & _MASK)
            a[0][0] ^= _RC[rnd]
    out = bytearray()
    while len(out) < 32:
        for i in range(_RATE // 8):
            if len(out) >= 32:
                break
            out += a[i % 5][i // 5].to_bytes(8, "little")
        if len(out) < 32:
            raise AssertionError("keccak squeeze over one block is not needed here")
    return bytes(out[:32])


def topic0(signature: str) -> str:
    return "0x" + keccak256(signature.encode()).hex()


RAIL_CREATED_SIG = "RailCreated(uint256,address,address,address,address,address,address,uint256)"
RAIL_SETTLED_SIG = "RailSettled(uint256,uint256,uint256,uint256,uint256,uint256)"
RAIL_CREATED_TOPIC = topic0(RAIL_CREATED_SIG)
RAIL_SETTLED_TOPIC = topic0(RAIL_SETTLED_SIG)


# ---------------------------------------------------------------- ABI helpers


def _word(data: str, i: int) -> str:
    return data[i * 64:(i + 1) * 64]


def _uint(hexword: str, what: str) -> int:
    if len(hexword) != 64:
        raise LogError(f"{what}: word is {len(hexword)} hex chars, expected 64")
    return int(hexword, 16)


def _address(hexword: str, what: str) -> str:
    if len(hexword) != 64 or hexword[:24] != "0" * 24:
        raise LogError(f"{what}: not a clean 20-byte address word")
    return "0x" + hexword[24:]


def _topic(value: str) -> str:
    """A topic word as 64 hex chars. RPC nodes pad; a hand-built fixture may not."""
    raw = _hex(value)[2:]
    if len(raw) > 64:
        raise LogError(f"topic is {len(raw)} hex chars, longer than a word")
    return raw.rjust(64, "0")


def _hex(value: str) -> str:
    if not isinstance(value, str) or not value.startswith("0x"):
        raise LogError(f"not a hex string: {value!r}")
    return value.lower()


# --------------------------------------------------------------------- events


@dataclass(frozen=True)
class RailCreated:
    rail_id: int
    payer: str
    payee: str
    token: str
    operator: str
    validator: str
    commission_rate_bps: int
    block_number: int
    log_index: int

    @property
    def pair(self) -> tuple[str, str]:
        """The (payer, operator) pair the SRA registry binds to an orchestrator."""
        side = self.validator if int(self.validator, 16) != 0 else self.operator
        return (self.payer, side)


@dataclass(frozen=True)
class RailSettled:
    rail_id: int
    total_settled: int
    net_payee: int
    operator_commission: int
    network_fee: int
    settled_up_to: int
    block_number: int
    log_index: int

    def assert_splits(self) -> None:
        if self.total_settled != self.net_payee + self.operator_commission + self.network_fee:
            raise LogError(
                f"rail {self.rail_id} at {self.block_number}:{self.log_index}: settled "
                f"{self.total_settled} != net {self.net_payee} + commission "
                f"{self.operator_commission} + network {self.network_fee}")


@dataclass(frozen=True)
class Refused:
    """A log we examined and did not score, with the reason kept for the report."""
    block_number: int
    log_index: int
    reason: str


def decode_log(entry: dict):
    """One raw log -> RailCreated | RailSettled | None (not ours). Raises LogError."""
    topics = entry.get("topics") or []
    if not topics:
        raise LogError("log has no topics")
    data = _hex(entry.get("data", "0x"))[2:]
    head = _hex(topics[0])
    block = int(entry.get("blockNumber", 0), 16) if isinstance(entry.get("blockNumber"), str) \
        else int(entry.get("blockNumber", 0))
    index = int(entry.get("logIndex", 0), 16) if isinstance(entry.get("logIndex"), str) \
        else int(entry.get("logIndex", 0))
    if head == RAIL_CREATED_TOPIC:
        if len(topics) != 4 or len(data) != 5 * 64:
            raise LogError(f"RailCreated shape: {len(topics)} topics, {len(data) // 2} data bytes")
        return RailCreated(
            rail_id=_uint(_topic(topics[1]), "railId"),
            payer=_address(_topic(topics[2]), "payer"),
            payee=_address(_topic(topics[3]), "payee"),
            token=_address(_word(data, 0), "token"),
            operator=_address(_word(data, 1), "operator"),
            validator=_address(_word(data, 2), "validator"),
            commission_rate_bps=_uint(_word(data, 4), "commissionRateBps"),
            block_number=block, log_index=index,
        )
    if head == RAIL_SETTLED_TOPIC:
        if len(topics) != 2 or len(data) != 5 * 64:
            raise LogError(f"RailSettled shape: {len(topics)} topics, {len(data) // 2} data bytes")
        ev = RailSettled(
            rail_id=_uint(_topic(topics[1]), "railId"),
            total_settled=_uint(_word(data, 0), "totalSettledAmount"),
            net_payee=_uint(_word(data, 1), "totalNetPayeeAmount"),
            operator_commission=_uint(_word(data, 2), "operatorCommission"),
            network_fee=_uint(_word(data, 3), "networkFee"),
            settled_up_to=_uint(_word(data, 4), "settledUpTo"),
            block_number=block, log_index=index,
        )
        ev.assert_splits()
        return ev
    return None


def _addr_word(address: str) -> str:
    a = _hex(address)
    if len(a) != 42:
        raise LogError(f"address is not 20 bytes: {a}")
    return "0" * 24 + a[2:]


def encode_log(event) -> dict:
    """The inverse, so a fixture can be built and then read as bytes."""
    if isinstance(event, RailCreated):
        return {
            "topics": [RAIL_CREATED_TOPIC, hex(event.rail_id),
                       "0x" + _addr_word(event.payer), "0x" + _addr_word(event.payee)],
            "data": "0x" + "".join([_addr_word(event.token), _addr_word(event.operator),
                                    _addr_word(event.validator), _addr_word("0x" + "00" * 20),
                                    f"{event.commission_rate_bps:064x}"]),
            "blockNumber": hex(event.block_number), "logIndex": hex(event.log_index),
        }
    if isinstance(event, RailSettled):
        return {
            "topics": [RAIL_SETTLED_TOPIC, hex(event.rail_id)],
            "data": "0x" + "".join(f"{v:064x}" for v in (
                event.total_settled, event.net_payee, event.operator_commission,
                event.network_fee, event.settled_up_to)),
            "blockNumber": hex(event.block_number), "logIndex": hex(event.log_index),
        }
    raise TypeError(type(event).__name__)


# ------------------------------------------------------------ logs -> Settled


def to_settled(logs: list[dict], decimals: int = 6, epochs_per_day: int = EPOCHS_PER_DAY
               ) -> tuple[list[Settled], list[Refused]]:
    """The whole front end: raw logs in chain order -> modelled events + refusals.

    Ordering: logs are sorted by (blockNumber, logIndex), so the output does not
    depend on how an RPC provider paginated or re-delivered them.
    """
    if decimals < 0 or epochs_per_day <= 0:
        raise ValueError("decimals >= 0 and epochs_per_day > 0")
    scale = 10 ** decimals

    def ordered(entry):
        b = entry.get("blockNumber", 0)
        i = entry.get("logIndex", 0)
        return (int(b, 16) if isinstance(b, str) else int(b),
                int(i, 16) if isinstance(i, str) else int(i))

    rails: dict[int, RailCreated] = {}
    settlements: list[RailSettled] = []
    refused: list[Refused] = []
    for entry in sorted(logs, key=ordered):
        try:
            ev = decode_log(entry)
        except LogError as exc:
            # Keep the reason: a malformed log that claims our topic must be
            # visible in the report, never silently skipped.
            b, i = ordered(entry)
            refused.append(Refused(b, i, str(exc)))
            continue
        if isinstance(ev, RailCreated):
            old = rails.get(ev.rail_id)
            if old is not None and old.pair != ev.pair:
                refused.append(Refused(ev.block_number, ev.log_index,
                                       f"rail {ev.rail_id} created twice with different parties"))
                continue
            rails.setdefault(ev.rail_id, ev)
        elif isinstance(ev, RailSettled):
            settlements.append(ev)

    out: list[Settled] = []
    for ev in settlements:
        rail = rails.get(ev.rail_id)
        if rail is None:
            refused.append(Refused(ev.block_number, ev.log_index, f"unknown rail {ev.rail_id}"))
            continue
        payer, operator = rail.pair
        out.append(Settled(
            payer=payer,
            operator=operator,
            amount_usd=ev.total_settled / scale,
            epoch=ev.settled_up_to // epochs_per_day,
        ))
    return out, refused
