#!/usr/bin/env python3
"""
NHM London -> Quizlet Public Archive Extractor (Step-by-Step)
=============================================================
Extracts unique species and mineral entries across all 5 Natural History Museum
(London) departments in ascending order of size:
    MIN -> PAL -> BOT -> ZOO -> BMNH(E)

Data Source:
    NHM Data Portal CKAN Datastore API (CC0 Public Domain)
    Endpoint:    https://data.nhm.ac.uk/api/3/action/datastore_search
    Resource ID: 05ff2255-c38a-40c9-b657-4ccb55ab2feb

Key Features:
    - Uses cursor-based pagination ("after" token) with automatic fallback to
      "offset" so large departments (>10,000 rows, e.g., Entomology) do not hit
      Elasticsearch's 10,000-row result window limit.
    - Deduplicates specimen rows on-the-fly by `scientificName`, aggregating
      specimen counts, family, top 3 countries by frequency, and a sample locality.
    - Atomic JSON checkpointing per department so interrupted runs (network drop,
      computer sleep, or Ctrl+C) resume seamlessly from the last saved page.
    - Interactive pause (`input()`) after each department before moving on.
    - Exports clean, alphabetically sorted, 2,000-line `.tsv` files ready for
      Quizlet's Import box, plus a set-title manifest with A-Z ranges.
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Use `requests` for faster HTTP keep-alive sessions if installed;
# gracefully fall back to Python's built-in `urllib.request` otherwise.
try:
    import requests  # type: ignore

    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False


# =============================================================================
# CONFIGURATION CONSTANTS
# =============================================================================

API_ENDPOINT = "https://data.nhm.ac.uk/api/3/action/datastore_search"
RESOURCE_ID = "05ff2255-c38a-40c9-b657-4ccb55ab2feb"

# Exact processing order from smallest to largest department:
# (collectionCode used in NHM API filter, clean display name for flashcards)
DEPARTMENTS: List[Tuple[str, str]] = [
    ("MIN", "Mineralogy"),
    ("PAL", "Palaeontology"),
    ("BOT", "Botany"),
    ("ZOO", "Zoology"),
    ("BMNH(E)", "Entomology"),
]

# Only request the fields we actually need (drastically reduces bandwidth & time).
# `_id` is required because NHM's CKAN datastore_search returns HTTP 500 at
# limit > 100 when `fields` omits `_id`.
REQUEST_FIELDS: List[str] = [
    "_id",
    "scientificName",
    "family",
    "country",
    "locality",
]

# Pagination, politeness, and reliability settings
BATCH_SIZE = 5000                # Records requested per API call (API may cap lower)
REQUEST_TIMEOUT_SEC = 60         # Per-request socket timeout
REQUEST_DELAY_SEC = 0.35         # Polite pause between API calls
MAX_RETRIES = 6                  # Exponential backoff retries on transient errors
CHECKPOINT_EVERY_BATCHES = 5     # Save progress to disk every N batches (~25k rows)

# Quizlet formatting constraints
QUIZLET_MAX_TERMS = 2000         # Hard Quizlet limit per study set
MAX_LOCALITY_LEN = 140           # Keep sample locality readable on flashcards
TOP_COUNTRIES_COUNT = 3          # Top N countries shown on back of card

# Local directories
BASE_DIR = Path(__file__).resolve().parent
CHECKPOINT_DIR = BASE_DIR / "checkpoints"
OUTPUT_DIR = BASE_DIR / "quizlet_output"

# User-Agent header to identify our respectful research/archive script
USER_AGENT = "NHM-Quizlet-CC0-ArchiveBuilder/1.0 (Python; polite-rate-limited)"


# =============================================================================
# TEXT CLEANING & FILESYSTEM HELPERS
# =============================================================================

WHITESPACE_RE = re.compile(r"\s+")


def safe_dept_slug(dept_code: str) -> str:
    """
    Convert an NHM collectionCode into a filesystem-safe identifier.
    Example: 'BMNH(E)' -> 'BMNH_E'
    """
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", dept_code).strip("_")
    return cleaned or "DEPT"


def clean_field(value: Any, max_len: Optional[int] = None) -> str:
    """
    Sanitize a raw API field so it can never break TSV formatting (no tabs,
    newlines, or control characters) and collapse repeated whitespace.
    """
    if value is None:
        return ""
    # Occasionally fields can arrive as lists in JSON responses
    if isinstance(value, list):
        value = ", ".join(str(item) for item in value if item is not None)
    text = str(value)
    # Replace tabs, carriage returns, newlines, and control chars with spaces
    text = text.replace("\t", " ").replace("\r", " ").replace("\n", " ")
    text = WHITESPACE_RE.sub(" ", text).strip()

    if max_len and len(text) > max_len:
        text = text[: max_len - 3].rstrip() + "..."
    return text


def format_duration(seconds: float) -> str:
    """Format elapsed seconds into a human-readable H:MM:SS string."""
    secs = max(0, int(seconds))
    hrs, rem = divmod(secs, 3600)
    mins, secs = divmod(rem, 60)
    if hrs > 0:
        return f"{hrs}h {mins:02d}m {secs:02d}s"
    return f"{mins}m {secs:02d}s"


# =============================================================================
# HTTP CLIENT WITH EXPONENTIAL BACKOFF RETRIES
# =============================================================================

class NHMApiClient:
    """
    Resilient HTTP POST client for the NHM Data Portal CKAN Datastore API.
    Automatically retries on network drops, timeouts, rate limits (429),
    and transient server errors (5xx).
    """

    def __init__(self) -> None:
        self.headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        self.session = requests.Session() if HAS_REQUESTS else None
        if self.session is not None:
            self.session.headers.update(self.headers)

    def close(self) -> None:
        """Close the persistent HTTP session if one is open."""
        if self.session is not None:
            self.session.close()

    def post_json(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Send a POST request with JSON payload to `API_ENDPOINT` with retries.
        Returns the parsed `result` dictionary from the CKAN API response.
        """
        retryable_statuses = {408, 429, 500, 502, 503, 504}
        last_error: Optional[Exception] = None

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                status_code, raw_data = self._execute_request(payload)

                if status_code in retryable_statuses:
                    wait_sec = min(60, 2 ** attempt)
                    print(
                        f"\n  [!] HTTP {status_code} from NHM API "
                        f"(attempt {attempt}/{MAX_RETRIES}). Retrying in {wait_sec}s..."
                    )
                    time.sleep(wait_sec)
                    continue

                if status_code != 200:
                    raise RuntimeError(
                        f"NHM API returned unexpected HTTP {status_code}: {raw_data[:400]}"
                    )

                parsed = json.loads(raw_data)
                if not parsed.get("success", False):
                    err_info = parsed.get("error", "Unknown CKAN API error")
                    raise RuntimeError(f"CKAN API returned success=False: {err_info}")

                result = parsed.get("result")
                if not isinstance(result, dict):
                    raise RuntimeError("CKAN API response missing valid 'result' object.")
                return result

            except (
                urllib.error.URLError,
                TimeoutError,
                ConnectionError,
                json.JSONDecodeError,
            ) as exc:
                last_error = exc
            except Exception as exc:
                # Handle requests.RequestException dynamically if `requests` is installed
                if HAS_REQUESTS and isinstance(exc, requests.RequestException):
                    last_error = exc
                else:
                    raise

            if attempt < MAX_RETRIES:
                wait_sec = min(60, 2 ** attempt)
                print(
                    f"\n  [!] Network/decode error ({type(last_error).__name__}: {last_error}) "
                    f"[attempt {attempt}/{MAX_RETRIES}]. Retrying in {wait_sec}s..."
                )
                time.sleep(wait_sec)

        raise RuntimeError(
            f"Failed after {MAX_RETRIES} attempts. Last error: {last_error}"
        )

    def _execute_request(self, payload: Dict[str, Any]) -> Tuple[int, str]:
        """Perform the raw HTTP POST using either `requests` or `urllib`."""
        if self.session is not None:
            resp = self.session.post(
                API_ENDPOINT,
                json=payload,
                timeout=REQUEST_TIMEOUT_SEC,
            )
            return resp.status_code, resp.text

        # Zero-dependency fallback via standard library urllib
        encoded_body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            API_ENDPOINT,
            data=encoded_body,
            headers=self.headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_SEC) as resp:
                return resp.getcode(), resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as http_err:
            err_body = http_err.read().decode("utf-8", errors="replace")
            return http_err.code, err_body


# =============================================================================
# CHECKPOINT MANAGEMENT (ATOMIC JSON PERSISTENCE)
# =============================================================================

def checkpoint_path(dept_code: str) -> Path:
    """Return the checkpoint JSON path for a specific department."""
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    return CHECKPOINT_DIR / f"checkpoint_{safe_dept_slug(dept_code)}.json"


def load_checkpoint(dept_code: str, dept_name: str) -> Dict[str, Any]:
    """
    Load an existing department checkpoint if present, or return a fresh state.

    State schema:
        dept_code:        NHM collectionCode (e.g., "MIN")
        dept_name:        Display name (e.g., "Mineralogy")
        completed:        bool - True once all API pages have been fetched
        exported:         bool - True once TSV files have been generated
        rows_processed:   int  - Total raw specimen rows scanned so far (offset)
        skipped_no_name:  int  - Rows missing a valid `scientificName`
        total_records:    int|None - Total rows reported by NHM API
        pagination_mode:  "auto" | "after" | "offset"
        after_cursor:     Any  - Last `result["after"]` token for deep paging
        entries:          Dict[scientificName, {c, f, co, l}]
                            c  = specimen count (int)
                            f  = family (str)
                            co = country counts dict ({country: int})
                            l  = sample locality (str)
    """
    path = checkpoint_path(dept_code)
    if path.exists():
        try:
            with path.open("r", encoding="utf-8") as fh:
                state = json.load(fh)
            print(
                f"  [*] Loaded checkpoint for {dept_name} ({dept_code}): "
                f"{state.get('rows_processed', 0):,} rows scanned, "
                f"{len(state.get('entries', {})):,} unique terms."
            )
            return state
        except (OSError, json.JSONDecodeError) as exc:
            print(f"  [!] Warning: Could not read checkpoint {path.name}: {exc}")
            print("  [!] Starting fresh state for this department.")

    return {
        "dept_code": dept_code,
        "dept_name": dept_name,
        "completed": False,
        "exported": False,
        "rows_processed": 0,
        "skipped_no_name": 0,
        "total_records": None,
        "pagination_mode": "auto",
        "after_cursor": None,
        "entries": {},
    }


def save_checkpoint(state: Dict[str, Any]) -> None:
    """
    Atomically save department checkpoint state to JSON.
    Writes to a `.tmp` file first and renames it in place so a power outage
    or sleep cycle mid-write cannot corrupt existing progress.
    """
    path = checkpoint_path(state["dept_code"])
    tmp_path = path.with_suffix(".json.tmp")
    try:
        with tmp_path.open("w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp_path, path)
    except OSError as exc:
        print(f"\n  [!] Warning: Failed to save checkpoint {path.name}: {exc}")


# =============================================================================
# RECORD AGGREGATION & QUIZLET TSV EXPORT
# =============================================================================

def ingest_records(records: List[Dict[str, Any]], state: Dict[str, Any]) -> None:
    """
    Deduplicate a batch of NHM specimen records into `state['entries']`
    keyed by cleaned `scientificName`.
    """
    entries: Dict[str, Dict[str, Any]] = state["entries"]
    skipped = 0

    for rec in records:
        sci_name = clean_field(rec.get("scientificName"))
        if not sci_name:
            skipped += 1
            continue

        family = clean_field(rec.get("family"))
        country = clean_field(rec.get("country"))
        locality = clean_field(rec.get("locality"), max_len=MAX_LOCALITY_LEN)

        item = entries.get(sci_name)
        if item is None:
            # Create compact entry for newly discovered species/mineral
            countries_map = {country: 1} if country else {}
            entries[sci_name] = {
                "c": 1,
                "f": family,
                "co": countries_map,
                "l": locality,
            }
        else:
            # Update existing unique species/mineral aggregates
            item["c"] += 1
            if not item["f"] and family:
                item["f"] = family
            if not item["l"] and locality:
                item["l"] = locality
            if country:
                co_map = item["co"]
                co_map[country] = co_map.get(country, 0) + 1

    state["rows_processed"] += len(records)
    state["skipped_no_name"] += skipped


def format_flashcard_line(
    sci_name: str, item: Dict[str, Any], dept_name: str
) -> str:
    """
    Format a single deduplicated entry into a Quizlet-compatible TSV line:
        Front: scientificName
        Back:  Dept: <Department> | Specimens: <Count> | Family: <Family> |
               Countries: <Top 3 Countries> | Locality: <Sample Locality>
    """
    specimen_count = f"{item['c']:,}"
    family = item["f"] if item["f"] else "N/A"
    locality = item["l"] if item["l"] else "N/A"

    # Sort countries by descending specimen count, then alphabetically for ties
    co_map: Dict[str, int] = item.get("co", {})
    if co_map:
        top_countries = sorted(
            co_map.items(),
            key=lambda pair: (-pair[1], pair[0].lower()),
        )[:TOP_COUNTRIES_COUNT]
        countries_str = ", ".join(name for name, _ in top_countries)
    else:
        countries_str = "N/A"

    front = clean_field(sci_name)
    back = (
        f"Dept: {dept_name} | "
        f"Specimens: {specimen_count} | "
        f"Family: {family} | "
        f"Countries: {countries_str} | "
        f"Locality: {locality}"
    )
    # Final guarantee: exactly one tab separating Front and Back, zero newlines
    back = back.replace("\t", " ").replace("\r", " ").replace("\n", " ")
    return f"{front}\t{back}"


def export_department_tsvs(state: Dict[str, Any]) -> Tuple[Path, int, int]:
    """
    Sort unique terms alphabetically and split them into `.tsv` files capped at
    `QUIZLET_MAX_TERMS` (2,000) lines per file. Also writes a `manifest.txt`
    with suggested Quizlet set titles and A-Z ranges.

    Returns:
        (dept_output_dir, num_tsv_files, total_unique_terms)
    """
    dept_code = state["dept_code"]
    dept_name = state["dept_name"]
    dept_slug = safe_dept_slug(dept_code)
    entries: Dict[str, Dict[str, Any]] = state["entries"]

    dept_dir = OUTPUT_DIR / dept_slug
    dept_dir.mkdir(parents=True, exist_ok=True)

    # Clear older TSV files for this department if re-exporting cleanly
    for old_file in dept_dir.glob("*.tsv"):
        old_file.unlink()

    sorted_names = sorted(entries.keys(), key=lambda s: s.casefold())
    total_terms = len(sorted_names)

    if total_terms == 0:
        print(f"  [!] No unique terms found for {dept_name} ({dept_code}); no TSVs written.")
        return dept_dir, 0, 0

    total_parts = (total_terms + QUIZLET_MAX_TERMS - 1) // QUIZLET_MAX_TERMS
    pad_width = max(2, len(str(total_parts)))
    manifest_lines: List[str] = [
        f"NHM London Quizlet Archive — {dept_name} ({dept_code})",
        f"Total Raw Specimens Scanned: {state['rows_processed']:,}",
        f"Unique Terms Exported:       {total_terms:,}",
        f"Total Quizlet Sets (<=2000): {total_parts}",
        "=" * 78,
        "",
    ]

    for part_idx in range(total_parts):
        start = part_idx * QUIZLET_MAX_TERMS
        end = min(start + QUIZLET_MAX_TERMS, total_terms)
        chunk_names = sorted_names[start:end]

        part_num = str(part_idx + 1).zfill(pad_width)
        filename = f"NHM_{dept_slug}_Part_{part_num}_of_{str(total_parts).zfill(pad_width)}.tsv"
        file_path = dept_dir / filename

        with file_path.open("w", encoding="utf-8", newline="\n") as fh:
            for sci_name in chunk_names:
                line = format_flashcard_line(sci_name, entries[sci_name], dept_name)
                fh.write(line + "\n")

        first_term = chunk_names[0]
        last_term = chunk_names[-1]
        suggested_title = (
            f"NHM London: {dept_name} — Part {part_num}/{total_parts} "
            f"({first_term} – {last_term})"
        )
        manifest_lines.append(
            f"{filename} | {len(chunk_names):,} terms | Title: {suggested_title}"
        )

    manifest_path = dept_dir / "manifest.txt"
    manifest_path.write_text("\n".join(manifest_lines) + "\n", encoding="utf-8")

    state["exported"] = True
    save_checkpoint(state)
    return dept_dir, total_parts, total_terms


# =============================================================================
# DEPARTMENT FETCH PIPELINE
# =============================================================================

def fetch_department(client: NHMApiClient, dept_code: str, dept_name: str) -> Dict[str, Any]:
    """
    Fetch and deduplicate all specimen records for one NHM department,
    auto-resuming from checkpoint if interrupted previously.
    """
    print("\n" + "=" * 78)
    print(f"DEPARTMENT: {dept_name}  [collectionCode = '{dept_code}']")
    print("=" * 78)

    state = load_checkpoint(dept_code, dept_name)

    if state.get("completed"):
        print(f"  [OK] {dept_name} ({dept_code}) was already fully fetched.")
        if not state.get("exported"):
            print("  [*] Exporting TSV files from saved checkpoint...")
            dept_dir, num_files, total_terms = export_department_tsvs(state)
            print(
                f"  [OK] Exported {total_terms:,} unique terms into "
                f"{num_files} TSV file(s) -> {dept_dir}"
            )
        else:
            dept_dir = OUTPUT_DIR / safe_dept_slug(dept_code)
            existing_tsvs = list(dept_dir.glob("*.tsv"))
            print(f"  [OK] Existing export ready: {len(existing_tsvs)} TSV file(s) in {dept_dir}")
        return state

    start_time = time.time()
    batches_since_save = 0

    try:
        while True:
            # Build CKAN datastore_search POST payload
            payload: Dict[str, Any] = {
                "resource_id": RESOURCE_ID,
                "filters": {"collectionCode": dept_code},
                "fields": REQUEST_FIELDS,
                "limit": BATCH_SIZE,
            }

            # Apply cursor ("after") or "offset" depending on pagination mode
            mode = state.get("pagination_mode", "auto")
            if mode == "after" and state.get("after_cursor") is not None:
                payload["after"] = state["after_cursor"]
            elif mode == "offset" and state["rows_processed"] > 0:
                payload["offset"] = state["rows_processed"]
            elif mode == "auto" and state["rows_processed"] > 0:
                # Defensive resume if an older checkpoint lacked pagination_mode
                if state.get("after_cursor") is not None:
                    payload["after"] = state["after_cursor"]
                else:
                    payload["offset"] = state["rows_processed"]

            result = client.post_json(payload)
            records: List[Dict[str, Any]] = result.get("records", [])

            # Record total matching count once reported by the API
            if state["total_records"] is None and "total" in result:
                try:
                    state["total_records"] = int(result["total"])
                except (TypeError, ValueError):
                    state["total_records"] = None

            # Detect whether NHM's datastore_search returned a search_after cursor
            has_after_key = "after" in result
            next_after = result.get("after")

            if state["pagination_mode"] == "auto":
                if has_after_key and next_after:
                    state["pagination_mode"] = "after"
                else:
                    state["pagination_mode"] = "offset"

            if not records:
                # End of stream reached
                break

            ingest_records(records, state)

            if state["pagination_mode"] == "after":
                state["after_cursor"] = next_after

            batches_since_save += 1

            # Live progress readout
            total = state["total_records"]
            rows_done = state["rows_processed"]
            unique_count = len(state["entries"])
            elapsed = format_duration(time.time() - start_time)

            if total and total > 0:
                pct = min(100.0, (rows_done / total) * 100.0)
                print(
                    f"\r  -> Scanned {rows_done:,} / {total:,} rows ({pct:5.1f}%) | "
                    f"Unique terms: {unique_count:,} | Mode: {state['pagination_mode']} | "
                    f"Elapsed: {elapsed}   ",
                    end="",
                    flush=True,
                )
            else:
                print(
                    f"\r  -> Scanned {rows_done:,} rows | "
                    f"Unique terms: {unique_count:,} | Elapsed: {elapsed}   ",
                    end="",
                    flush=True,
                )

            # Periodic atomic checkpoint save
            if batches_since_save >= CHECKPOINT_EVERY_BATCHES:
                save_checkpoint(state)
                batches_since_save = 0

            # Termination checks
            if total is not None and rows_done >= total:
                break
            if state["pagination_mode"] == "after" and not next_after:
                break

            time.sleep(REQUEST_DELAY_SEC)

        print()  # Finish progress line cleanly
        state["completed"] = True
        save_checkpoint(state)

        # Export Quizlet TSV sets immediately upon completing the department
        dept_dir, num_files, total_terms = export_department_tsvs(state)
        total_elapsed = format_duration(time.time() - start_time)

        print("\n  " + "-" * 74)
        print(f"  [COMPLETE] {dept_name} ({dept_code}) finished in {total_elapsed}")
        print(f"    • Raw specimens scanned:  {state['rows_processed']:,}")
        print(f"    • Skipped (blank name):   {state['skipped_no_name']:,}")
        print(f"    • Unique species/terms:   {total_terms:,}")
        print(f"    • Quizlet TSV sets (2k):  {num_files}")
        print(f"    • Output folder:          {dept_dir}")
        print(f"    • Set titles & A-Z index: {dept_dir / 'manifest.txt'}")
        print("  " + "-" * 74)

        return state

    except KeyboardInterrupt:
        print("\n\n  [!] Paused by user (Ctrl+C). Saving checkpoint before exiting...")
        save_checkpoint(state)
        print(
            f"  [OK] Saved progress at {state['rows_processed']:,} rows "
            f"({len(state['entries']):,} unique terms)."
        )
        print("  [*] Re-run this script anytime to resume right where you left off.")
        raise

    except Exception as exc:
        print(f"\n\n  [ERROR] Interrupted during {dept_name} ({dept_code}): {exc}")
        print("  [*] Saving checkpoint so no fetched data is lost...")
        save_checkpoint(state)
        print(
            f"  [OK] Checkpoint saved at {state['rows_processed']:,} rows. "
            "Fix the connection/issue and re-run to auto-resume."
        )
        raise


# =============================================================================
# MAIN INTERACTIVE STEP-BY-STEP DRIVER
# =============================================================================

def main() -> None:
    """
    Process NHM departments one by one from smallest to largest, pausing for
    explicit user confirmation (`input()`) between departments.
    """
    print("=" * 78)
    print("  NHM LONDON -> QUIZLET ARCHIVE BUILDER (STEP-BY-STEP WITH AUTO-RESUME)")
    print("=" * 78)
    print(f"  API Endpoint:  {API_ENDPOINT}")
    print(f"  Resource ID:   {RESOURCE_ID}")
    print(f"  HTTP Engine:   {'requests (keep-alive)' if HAS_REQUESTS else 'urllib (built-in)'}")
    print(f"  Checkpoints:   {CHECKPOINT_DIR}")
    print(f"  TSV Output:    {OUTPUT_DIR}")
    print("  Order:         MIN -> PAL -> BOT -> ZOO -> BMNH(E)")
    print("=" * 78)

    client = NHMApiClient()

    try:
        total_depts = len(DEPARTMENTS)
        for idx, (dept_code, dept_name) in enumerate(DEPARTMENTS, start=1):
            print(f"\n[Step {idx}/{total_depts}] Ready for {dept_name} ({dept_code})")

            # Run (or auto-resume / skip if already completed) this department
            fetch_department(client, dept_code, dept_name)

            # Pause for approval before moving to the next department
            if idx < total_depts:
                next_code, next_name = DEPARTMENTS[idx]
                print("\n  Quizlet Upload Pacing Reminder:")
                print("    • Wait 2-3 min between sets | Max 20-25 sets/hr | Max 50-60 sets/day")
                print(
                    f"\n  Next up: Step {idx + 1}/{total_depts} -> "
                    f"{next_name} ({next_code})"
                )
                choice = input(
                    "  Press [Enter] to start the next department, or type 'q' to stop for now: "
                ).strip().lower()
                if choice in {"q", "quit", "exit", "stop"}:
                    print(
                        "\n  [*] Stopping cleanly. All progress is saved—run this script "
                        f"again whenever you're ready for {next_name} ({next_code})."
                    )
                    break
        else:
            print("\n" + "=" * 78)
            print("  ALL 5 NHM DEPARTMENTS COMPLETED!")
            print(f"  Your Quizlet-ready .tsv files are in: {OUTPUT_DIR}")
            print("=" * 78)

    except KeyboardInterrupt:
        sys.exit(130)
    except Exception:
        sys.exit(1)
    finally:
        client.close()


if __name__ == "__main__":
    main()