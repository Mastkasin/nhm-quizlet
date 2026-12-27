# nhm-quizlet — The Entire Natural History Museum (London) on Quizlet

I imported the entire **Natural History Museum, London** specimen catalog ([CC0 1.0 Public Domain](https://data.nhm.ac.uk/)) into **Quizlet** as **316 public study sets** across 5 department folders—covering **625,517 unique species and minerals** distilled from **6,342,565 raw specimen records**.

Every entry is deduplicated by `scientificName`, sorted alphabetically, validated, and archived here as **316 clean UTF-8 `.tsv` files** (capped at 2,000 terms each). You can **study the full museum live on Quizlet right now**, or download the `.tsv` files from this repository to import the exact same collection into **Anki** or any other flashcard app.

> **Static Snapshot Notice:** Both the live Quizlet folders and this repository preserve a fixed snapshot extracted in **December 2026** (completed December 25, 2026). They are not automatically synced with future NHM catalog updates. If you would like to generate a fresh snapshot later, the Python extraction and validation scripts are included below.

## Study Live on Quizlet (All 5 Departments)

Click any department below to browse and study its complete folder directly on Quizlet, or grab its raw `.tsv` backup files here on GitHub:

| Department | Code | Quizlet Folder (Live) | Sets (≤2,000) | Unique Terms | Raw Specimens | `.tsv` Backup |
| :--- | :---: | :--- | :---: | :---: | :---: | :--- |
| **Mineralogy** | `MIN` | [Open on Quizlet →](https://quizlet.com/user/MuseaLover/folders/nhm-london-mineralogy) | 26 | 50,430 | 377,374 | [`quizlet_output/MIN`](quizlet_output/MIN) |
| **Palaeontology** | `PAL` | [Open on Quizlet →](https://quizlet.com/user/MuseaLover/folders/nhm-london-palaeontology) | 23 | 44,925 | 633,283 | [`quizlet_output/PAL`](quizlet_output/PAL) |
| **Botany** | `BOT` | [Open on Quizlet →](https://quizlet.com/user/MuseaLover/folders/nhm-london-botany) | 80 | 158,467 | 1,247,121 | [`quizlet_output/BOT`](quizlet_output/BOT) |
| **Zoology** | `ZOO` | [Open on Quizlet →](https://quizlet.com/user/MuseaLover/folders/nhm-london-zoology) | 111 | 221,113 | 1,341,477 | [`quizlet_output/ZOO`](quizlet_output/ZOO) |
| **Entomology** | `BMNH(E)` | [Open on Quizlet →](https://quizlet.com/user/MuseaLover/folders/nhm-london-entomology) | 76 | 150,582 | 2,743,310 | [`quizlet_output/BMNH_E`](quizlet_output/BMNH_E) |
| **Total** | **All 5** | **5 Public Folders** | **316** | **625,517** | **6,342,565** | [`quizlet_output/`](quizlet_output/) |

## Use This Archive in Any Flashcard App (Anki, Quizlet, and More)

Although this project was built for Quizlet first, every card is stored as plain, universal **Tab-Separated Values (`.tsv`)** so you aren't locked into a single platform.

### 1-Click Full Download

Grab the complete `.zip` containing all 316 verified `.tsv` files from the [**Releases**](../../releases) page on the right.

### Import into Anki

1. Open Anki and click **File -> Import**.
2. Select any `.tsv` file inside `quizlet_output/<DEPT>/` (or merge files from a department if you prefer larger decks).
3. Choose **Field separator: Tab**, map Field 1 to **Front** and Field 2 to **Back**, and click **Import**.

### Import into Other Flashcard Apps

Any study app, note tool, or spreadsheet that accepts tab-separated text (`UTF-8`, one card per line) can load these files out of the box—including **Knowt**, **RemNote**, **Memrise**, **Brainscape**, **Excel**, and **Google Sheets**:

* **Term / Front delimiter:** `Tab` (`\t`)
* **Card / Row delimiter:** `New line` (`\n`)

### Import Your Own Copy into Quizlet

1. Open any `.tsv` file inside `quizlet_output/<DEPT>/` and copy all lines.
2. On Quizlet, create a study set and click **+ Import**.
3. Set **Between term and definition** to **Tab** and **Between cards** to **New line**.
4. Paste and click **Import**.

## Flashcard Format

Every `.tsv` file contains strictly **one tab (`\t`) per line** (`Front \t Back`), with zero internal tabs or line breaks:

* **Front (Term):** `scientificName` (rows with blank `scientificName` were excluded)
* **Back (Definition):**

  ```text
  Dept: <Department> | Specimens: <Count> | Family: <Family> | Countries: <Top 3 Countries> | Locality: <Sample Locality>
  ```

**Example:**

```text
Quartz	Dept: Mineralogy | Specimens: 4,812 | Family: N/A | Countries: United Kingdom, Brazil, Switzerland | Locality: Cornwall, England
```

* **Specimens:** Total museum specimen rows matching that exact `scientificName` within that department.
* **Family:** First non-empty `family` recorded for that taxon/mineral (`N/A` if blank).
* **Countries:** Up to 3 countries ranked by descending specimen count (`N/A` if blank).
* **Locality:** Sample collection locality, truncated cleanly to 140 characters (`N/A` if blank).

Every department folder also includes a `manifest.txt` listing each `.tsv` part, its exact card count, and its alphabetical `(First Term – Last Term)` range.

## Repository Structure

```text
nhm-quizlet/
├── README.md              # Project overview, live Quizlet links & import guides
├── UPLOAD_TRACKER.md      # Final extraction & Quizlet upload log
├── requirements.txt       # Python dependency (requests; urllib fallback built-in)
├── script.py              # NHM CKAN API extractor, deduplicator & TSV exporter
├── verify_tsv.py          # Zero-dependency UTF-8, tab & 2,000-line validator
├── upload_helper.py       # Local macOS pbcopy helper used during the Quizlet import
└── quizlet_output/        # All 316 verified .tsv files + per-department manifest.txt
    ├── MIN/               # 26 sets (50,430 terms)
    ├── PAL/               # 23 sets (44,925 terms)
    ├── BOT/               # 80 sets (158,467 terms)
    ├── ZOO/               # 111 sets (221,113 terms)
    └── BMNH_E/            # 76 sets (150,582 terms)
```

## Verifying or Re-Running Locally (Optional)

If you want to verify all 316 `.tsv` files locally (checks UTF-8 encoding, exact tab count, card template, zero duplicates per department, and the 2,000-card cap):

```bash
python3 verify_tsv.py quizlet_output
```

To generate a new snapshot in the future via the NHM Data Portal API (Python 3.8+):

```bash
pip install -r requirements.txt
python3 script.py
```

## Data Source, Attribution & License

* **Source:** [Natural History Museum, London — Data Portal](https://data.nhm.ac.uk/) (`Specimens` resource `05ff2255-c38a-40c9-b657-4ccb55ab2feb`).
  * `MIN`, `PAL`, `BOT`, and `ZOO` were extracted via the NHM CKAN `datastore_search` API in December 2026.
  * `BMNH(E)` (Entomology, 2,743,310 records) was processed from the official NHM Data Portal bulk export query: **DOI [10.5519/qd.ty772cw6](https://doi.org/10.5519/qd.ty772cw6)** (created 2026-12-23).
* **License:** Specimen data from the Natural History Museum, London is released under **CC0 1.0 Universal (Public Domain Dedication)**. The generated `.tsv` archive and helper scripts in this repository are likewise dedicated to the public domain under **CC0 1.0**.