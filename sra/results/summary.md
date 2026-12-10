# Orchestrator share simulation

8 quarters, service stream $10000/quarter, fee rate 0.5%, minimum bond $5000.

| metric | attack | attacker share | honest share | attacker profit (USD) | shares sum |
| --- | --- | --- | --- | --- | --- |
| fpv | none | 0.0% | 99.9% | 0 | 0.999 |
| fpv | wash | 35.0% | 64.9% | -210000 | 0.999 |
| fpv | sybil | 10.7% | 89.2% | -30206 | 0.999 |
| fpv | cartel | 30.9% | 69.0% | -77462 | 0.999 |
| fees | none | 0.0% | 99.9% | 0 | 0.999 |
| fees | wash | 35.0% | 64.9% | -210000 | 0.999 |
| fees | sybil | 10.7% | 89.2% | -30206 | 0.999 |
| fees | cartel | 30.9% | 69.0% | -77462 | 0.999 |
| clients | none | 0.0% | 99.9% | 0 | 0.999 |
| clients | wash | 0.6% | 99.3% | -230621 | 0.999 |
| clients | sybil | 20.3% | 79.6% | -24429 | 0.999 |
| clients | cartel | 4.8% | 95.1% | -93094 | 0.999 |
| composite | none | 0.0% | 99.9% | 0 | 0.999 |
| composite | wash | 5.2% | 94.7% | -227856 | 0.999 |
| composite | sybil | 10.0% | 89.9% | -30625 | 0.999 |
| composite | cartel | 8.7% | 91.2% | -90755 | 0.999 |

## Phase 1 to Phase 2 transition

| plan (bps) | attacker | h1 (largest honest) | sum |
| --- | --- | --- | --- |
| 0 | 35.0% | 23.2% | 0.999 |
| 2500 | 27.6% | 25.6% | 0.999 |
| 5000 | 20.1% | 28.0% | 0.999 |
| 7500 | 12.7% | 30.3% | 0.999 |
| 10000 | 5.2% | 32.7% | 0.999 |
