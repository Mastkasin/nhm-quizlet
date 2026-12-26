# Natural History Museum (London) — Public Flashcard Archive (December 2026 Snapshot)

A complete, static open-data flashcard archive of **625,517 unique species and minerals** distilled from **6,342,565 specimen records** across all five departments of the **Natural History Museum, London** ([CC0 1.0 Public Domain](https://data.nhm.ac.uk/)).

All entries are deduplicated by `scientificName`, alphabetically sorted, validated, and split into **316 clean UTF-8 `.tsv` files** capped at **2,000 terms per file**—ready for direct import into **Quizlet**, **Anki**, or any flashcard/study tool.

> **Static Snapshot Notice:** This repository preserves a fixed snapshot extracted in **December 2026** (completed December 25, 2026). It is not automatically synced with future NHM catalog updates. If you would like to generate a fresh snapshot in the future, the original Python extraction and validation scripts are included below.

---

## Archive Totals (All 5 Departments)

| Department | NHM Code | Folder | Raw Specimens Scanned | Unique Terms | `.tsv` Sets (≤2,000) |
| :--- | :--- | :--- | ---: | ---: | ---: |
| **Mineralogy** | `MIN` | [`quizlet_output/MIN`](quizlet_output/MIN) | 377,374 | 50,430 | 26 |
| **Palaeontology** | `PAL` | [`quizlet_output/PAL`](quizlet_output/PAL) | 633,283 | 44,925 | 23 |
| **Botany** | `BOT` | [`quizlet_output/BOT`](quizlet_output/BOT) | 1,247,121 | 158,467 | 80 |
| **Zoology** | `ZOO` | [`quizlet_output/ZOO`](quizlet_output/ZOO) | 1,341,477 | 221,113 | 111 |
| **Entomology** | `BMNH(E)` | [`quizlet_output/BMNH_E`](quizlet_output/BMNH_E) | 2,743,310 | 150,582 | 76 |
| **Total** | **All 5** | [`quizlet_output/`](quizlet_output/) | **6,342,565** | **625,517** | **316** |

---

## Live Quizlet Folders *(Optional — Update or Remove)*

All 316 sets are also published live on Quizlet:

- **Mineralogy (26 sets):** `[Add your Quizlet folder URL here]`
- **Palaeontology (23 sets):** `[Add your Quizlet folder URL here]`
- **Botany (80 sets):** `[Add your Quizlet folder URL here]`
- **Zoology (111 sets):** `[Add your Quizlet folder URL here]`
- **Entomology (76 sets):** `[Add your Quizlet folder URL here]`

---

## Download & How to Use

### 1-Click Full Download
Grab the complete `.zip` of all 316 verified `.tsv` files from the **[Releases](../../releases)** page on the right.

### Import into Quizlet
1. Open any `.tsv` file inside `quizlet_output/<DEPT>/` and copy all lines.
2. On Quizlet, create a study set and click **+ Import**.
3. Set **Between term and definition** to **Tab** and **Between cards** to **New line**.
4. Paste and click **Import**.

### Import into Anki
1. Open Anki and click **File -> Import**.
2. Select any `.tsv` file (or combine files per department).
3. Choose **Field separator: Tab**, map Field 1 to **Front** and Field 2 to **Back**, and import.

---

## Flashcard Format

Every `.tsv` file contains strictly **one tab (`\t`) per line** (`Front \t Back`), with zero internal tabs or line breaks:

- **Front (Term):** `scientificName` (rows with blank `scientificName` were excluded)
- **Back (Definition):**
  ```text
  Dept: <Department> | Specimens: <Count> | Family: <Family> | Countries: <Top 3 Countries> | Locality: <Sample Locality>
  ```

**Example:**
```text
Quartz	Dept: Mineralogy | Specimens: 4,812 | Family: N/A | Countries: United Kingdom, Brazil, Switzerland | Locality: Cornwall, England
```

- **Specimens:** Total museum specimen rows matching that exact `scientificName` within that department.
- **Family:** First non-empty `family` recorded for that taxon/mineral (`N/A` if blank).
- **Countries:** Up to 3 countries ranked by descending specimen count (`N/A` if blank).
- **Locality:** Sample collection locality, truncated cleanly to 140 characters (`N/A` if blank).

Every department folder also includes a `manifest.txt` listing each `.tsv` part, its exact card count, and its alphabetical `(First Term – Last Term)` range.

---

## Repository Structure

```text
.
├── README.md              # Project overview & snapshot documentation
├── PLAN.md                # Full technical specification & extraction notes
├── UPLOAD_TRACKER.md      # Final extraction & upload verification log
├── requirements.txt       # Python dependency (requests; urllib fallback built-in)
├── script.py              # NHM CKAN API extractor, deduplicator & TSV exporter
├── verify_tsv.py          # Zero-dependency UTF-8, tab & 2,000-line validator
├── upload_helper.py       # Local macOS pbcopy helper used during manual Quizlet uploads
└── quizlet_output/        # All 316 verified .tsv files + per-department manifest.txt
    ├── MIN/               # 26 sets (50,430 terms)
    ├── PAL/               # 23 sets (44,925 terms)
    ├── BOT/               # 80 sets (158,467 terms)
    ├── ZOO/               # 111 sets (221,113 terms)
    └── BMNH_E/            # 76 sets (150,582 terms)
```

---

## Re-Running / Verifying Locally (Optional)

If you want to verify all 316 `.tsv` files locally (checks UTF-8 encoding, exact tab count, card template, zero duplicates per department, and the 2,000-card cap):

```bash
python3 verify_tsv.py quizlet_output
```

To generate a new snapshot in the future via the NHM Data Portal API (Python 3.8+):

```bash
pip install -r requirements.txt
python3 script.py
```

---

## Data Source, Attribution & License

- **Source:** [Natural History Museum, London — Data Portal](https://data.nhm.ac.uk/) (`Specimens` resource `05ff2255-c38a-40c9-b657-4ccb55ab2feb`).
  - `MIN`, `PAL`, `BOT`, and `ZOO` were extracted via the NHM CKAN `datastore_search` API in December 2026.
  - `BMNH(E)` (Entomology, 2,743,310 records) was processed from the official NHM Data Portal bulk export query: **DOI [10.5519/qd.ty772cw6](https://doi.org/10.5519/qd.ty772cw6)** (created 2026-12-23).
- **License:** Specimen data from the Natural History Museum, London is released under **CC0 1.0 Universal (Public Domain Dedication)**. The generated `.tsv` archive and helper scripts in this repository are likewise dedicated to the public domain under **CC0 1.0**.