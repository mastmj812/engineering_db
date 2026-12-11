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
| `review_queue_lea_east_wcc.csv` | 29 | Hand-picked, not a screen flag: every judged WCC-tagged producer within 8 mi of 3002547831 (eastern Lea), proposed WCB_2 on Michael's reading of 2026-12-11. The screen cannot flag these: the local Wolfcamp B interval carries almost no WCB_1 / WCB_2 tags to form a band. Median 310 ft below the local WCA_2 median (quartiles 210 to 398 ft). Two (LOE FEDERAL #801H, #802H) were already called WCB_2 in the batch above. Loaded in anduin as batch `lea-east-wcc-2026-12-11`. |
| `review_queue_delaware_wcc_wcd.csv` | 32 | Delaware WCC -> WCD flags that pass the radius pre-check, from a second live run the same day (after the 81 WCC / WCB_2 calls were loaded; `--queue-class "delaware WCC->WCD"`). Loaded in anduin as batch `wcc-wcd-2026-12-11`. |
| `review_queue_delaware_wcc_wcd_held_back.csv` | 19 | Same class, pre-check failed. Not queued. |

Verdicts are recorded in anduin (Map -> Tag review) and come back as a card file. Nothing here changes a tag.
