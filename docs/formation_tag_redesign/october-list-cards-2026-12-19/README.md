# October analog-list card verdicts loaded as tag seeds (2026-12-19)

In October Michael scored cards while the BOX analog well lists were built (Delaware step 1 / step 15, Midland step 20).
A verdict moved the well inside the lists (`box_reason` "card verdict ..."), but it was never loaded into the formation-tag
workflow, so the live tag kept the vendor crosswalk's bench. Found 2026-12-19 when the lists were rebuilt from the live
tags (`box/pool_live.py`): 79 such wells whose live tag was not a later human call. Michael's go to load them: 2026-12-19.

`cards_sample.csv` holds the 48 verdicts that name one bench: AGREE (X->Y) seeds Y, REJECT (X->Y) seeds the tag
the well carried on the card. `verdict_source` quotes the October verdict and the list file it came from. Every row is
`ACCEPT` on `proposed` = that bench.

`held.csv` holds the 31 Delaware verdicts that read "-> WCA". The October lists pooled Wolfcamp A, so the card
never said WCA_1 or WCA_2. `detector_member` is what the consensus detector suggested at the time; it is not a human
call and is NOT seeded. 4 of them are planned-survey wells, which are not judged since 2026-11-04. They stay
carried in the analog lists (`carried_cards.csv`) until Michael names the member.
