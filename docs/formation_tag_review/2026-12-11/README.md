# Review queues, 2026-12-11

Live run of `python -m scripts.tag_neighbor_screen --queue delaware_wcc_wcb2` (read-only), after the 29 OTHER
calls of 2026-12-10 were loaded. Only the queue files and the run summary are kept here; the full tables of
record are in `../2026-12-09/`.

| File | Wells | What |
|---|---|---|
| `review_queue_delaware_wcc_wcb2.csv` | 54 | Delaware WCC / WCB_2 flags that pass the radius pre-check: 34 WCC -> WCB_2, 20 WCB_2 -> WCC. Loaded in anduin as batch `wcc-wcb2-2026-12-11`. |
| `review_queue_delaware_wcc_wcb2_held_back.csv` | 42 | Same flag group, pre-check failed (20 WCC -> WCB_2, 22 WCB_2 -> WCC). Not queued. |
| `review_queue.csv` | 6 | OTHER wells at a tagged depth that pass the pre-check today. New since 2026-12-09: the wells called then are now witnesses. Not queued. |
| `review_queue_held_back.csv` | 9 | OTHER wells, pre-check failed. |

Verdicts are recorded in anduin (Map -> Tag review) and come back as a card file. Nothing here changes a tag.
