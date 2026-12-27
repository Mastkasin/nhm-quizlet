# NHM London -> Quizlet Upload & Progress Tracker

## Safety & Pacing Guardrails (Secondary Quizlet Account Only)
- **Account:** Dedicated secondary Quizlet account (NOT main account)
- **Wait between sets:** 2–3 minutes
- **Hourly cap:** Max 20–25 sets/hour
- **Daily cap:** Max 50–60 sets/day
- **Import settings:** Term/Definition separator = `Tab` | Card separator = `New line`
- **Title convention:** `NHM London: <Department> — Part XX/YY` (no `(First – Last)` suffix; no description)
- **Clipboard helper:** `python3 upload_helper.py <DEPT>` (one-shot macOS `pbcopy`, alternating Title -> `.tsv` cards via `Up Arrow + Enter`, no timers/descriptions)
- **Verification workflow:** 2-tab Quizlet workflow (Create Set tab + Folder verification tab to confirm each published set and card count before continuing)

---

## Department Extraction & Upload Overview

| Order | Code | Department | Quizlet Folder Created? | Extracted? | `verify_tsv.py` Passed? | Unique Terms | Total Sets | Sets Uploaded | Status |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| 1 | `MIN` | Mineralogy | [x] | [x] | [x] | 50,430 | 26 | 26 / 26 | Uploaded (Complete) |
| 2 | `PAL` | Palaeontology | [x] | [x] | [x] | 44,925 | 23 | 23 / 23 | Uploaded (Complete) |
| 3 | `BOT` | Botany | [x] | [x] | [x] | 158,467 | 80 | 80 / 80 | Uploaded (Complete) |
| 4 | `ZOO` | Zoology | [x] | [x] | [x] | 221,113 | 111 | 111 / 111 | Uploaded (Complete) |
| 5 | `BMNH(E)` | Entomology | [x] | [x] | [x] | 150,582 | 76 | 76 / 76 | Uploaded (Complete) |

> **Project Status: 100% Complete** — All **316 / 316** Quizlet sets (**625,517** unique `scientificName` terms deduplicated from **6,342,565** raw specimen rows) across all 5 NHM London departments are extracted, verified (`verify_tsv.py`, 0 errors), and uploaded.
>
> **Data Source & Attribution:** Natural History Museum, London Data Portal specimen records (**CC0 1.0 Public Domain**, resource ID `05ff2255-c38a-40c9-b657-4ccb55ab2feb`; Entomology `BMNH(E)` bulk CSV export DOI: `10.5519/qd.ty772cw6`).

---

## Daily Upload Session Log

> Record every manual upload session below so you never exceed 20–25 sets/hour or 50–60 sets/day.

| Date (YYYY-MM-DD) | Department | Parts Uploaded (e.g., Part 01–20) | Sets This Session | Running Daily Total (Max 60) | Notes |
| :--- | :--- | :--- | :---: | :---: | :--- |
| 2026-12-16 | Mineralogy (MIN) | Part 01–26 | 26 | 26 | 50,430 terms (`scientificName`-only); 26/26 complete |
| 2026-12-16 | Palaeontology (PAL) | Part 01–23 | 23 | 49 | 44,925 terms (`scientificName`-only); 23/23 complete |
