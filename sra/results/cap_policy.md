# Client-count cap: absolute vs relative

Honest population: 40 orchestrators, 157 paying clients, $30,150/quarter of fees, median **2 clients**, 90th percentile 8, largest 28. Cap re-quoted from the trailing quarter's on-chain client counts.

| policy | cap | break-even stream/q | $10k | $70k | $100k | $735k | honest truncated | honest score clipped |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| absolute 40 (draft) | 40 | $14,911 | $-95 (2%, 1x) | $13,573 (33%, 8x) | $23,453 (33%, 8x) | $365,606 (61%, 8x) | 0/40 | 0.0% |
| 2x median (SPEC suggestion) | 6 | $25,237 | $-113 (0%, 1x) | $4,564 (12%, 8x) | $10,072 (19%, 8x) | $233,617 (43%, 8x) | 6/40 | 19.7% |
| 1.5x p90 (proposed) | 12 | $21,163 | $-110 (1%, 1x) | $6,754 (23%, 8x) | $13,568 (23%, 8x) | $272,881 (48%, 8x) | 2/40 | 8.5% |
| 2x p90 | 16 | $19,520 | $-109 (1%, 1x) | $8,053 (25%, 8x) | $15,444 (25%, 8x) | $292,398 (51%, 8x) | 1/40 | 5.0% |
| no cap | uncapped | $10,369 | $-26 (7%, 1x) | $25,235 (52%, 8x) | $40,936 (52%, 8x) | $487,254 (78%, 8x) | 0/40 | 0.0% |

Parentheses: attacker profit at that stream size, its total share, and how many identities it split across. Shares are after the 35% per-orchestrator cap.

| policy | honest top-1 share (capped) | top-1 uncapped | Gini capped | Gini uncapped |
| --- | --- | --- | --- | --- |
| absolute 40 (draft) | 20% | 20% | 0.552 | 0.552 |
| 2x median (SPEC suggestion) | 12% | 20% | 0.458 | 0.552 |
| 1.5x p90 (proposed) | 15% | 20% | 0.513 | 0.552 |
| 2x p90 | 16% | 20% | 0.529 | 0.552 |
| no cap | 20% | 20% | 0.552 | 0.552 |

## Does the constant cap break as the base grows?

Same long tail scaled tenfold: 400 orchestrators, 1,570 paying clients, $301,500/quarter of fees (median 2, p90 9 clients).

| policy | cap | break-even stream/q | attack at $700k/q (profit, share) |
| --- | --- | --- | --- |
| absolute 40 (draft) | 40 | $143,214 | $29,932 (8%, 8x) |
| 1.5x p90 (proposed) | 14 | $196,354 | $12,363 (3%, 8x) |

The absolute cap keeps working at ten times the base: the attacker's client credit is still bounded per identity, and the honest side is not clipped because the tail did not get wider. A relative cap keeps its advantage but needs the percentile basis, not the median, to avoid clipping honest scale.
