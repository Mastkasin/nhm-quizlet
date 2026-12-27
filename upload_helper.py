#!/usr/bin/env python3
"""
NHM London -> Quizlet Local Mac Clipboard Helper (One-Shot Up-Arrow Mode)
=========================================================================
100% local, zero-dependency macOS utility that copies each Quizlet Title and
`.tsv` file straight to your clipboard via `pbcopy` and exits immediately—no
timers, no sounds, no descriptions, and no interactive prompts.

How it works with Up Arrow + Enter:
    1. Run once:  `python3 upload_helper.py PAL`
       -> Copies `NHM London: Palaeontology — Part 01/XX` to clipboard & exits.
    2. Paste (Cmd+V) the Title into Quizlet.
    3. Press [Up Arrow + Enter] in Terminal to re-run the same command:
       -> Copies all lines of `NHM_PAL_Part_01_of_XX.tsv` to clipboard, marks
          Part 01 done in `upload_state.json` + `UPLOAD_TRACKER.md`, & exits.
    4. Press [Up Arrow + Enter] again whenever you're ready for Part 02 Title!

Optional flags:
    python3 upload_helper.py PAL --from 1801   # Copy lines 1801..end of last file
    python3 upload_helper.py PAL --part 5      # Jump to Part 5 Title
    python3 upload_helper.py --mark-done MIN   # Mark MIN as already uploaded
"""

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


# =============================================================================
# CONFIGURATION & CONSTANTS
# =============================================================================

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "quizlet_output"
STATE_FILE = BASE_DIR / "upload_state.json"
TRACKER_FILE = BASE_DIR / "UPLOAD_TRACKER.md"

# Mapping from filesystem folder slug -> (NHM API code, Display Name)
DEPT_INFO: Dict[str, Tuple[str, str]] = {
    "MIN": ("MIN", "Mineralogy"),
    "PAL": ("PAL", "Palaeontology"),
    "BOT": ("BOT", "Botany"),
    "ZOO": ("ZOO", "Zoology"),
    "BMNH_E": ("BMNH(E)", "Entomology"),
}

PART_FILENAME_RE = re.compile(r"Part_(\d+)_of_(\d+)\.tsv$", re.IGNORECASE)


# =============================================================================
# MACOS CLIPBOARD HELPER
# =============================================================================

def copy_to_clipboard(text: str) -> bool:
    """Copy UTF-8 text to the macOS clipboard via `pbcopy`."""
    try:
        subprocess.run(
            ["pbcopy"],
            input=text.encode("utf-8"),
            check=True,
        )
        return True
    except FileNotFoundError:
        print("  [!] `pbcopy` not found (are you on macOS?). Copy manually from the file.")
        return False
    except subprocess.SubprocessError as exc:
        print(f"  [!] Failed to copy to clipboard: {exc}")
        return False


# =============================================================================
# LOCAL STATE TRACKER (`upload_state.json`)
# =============================================================================

def load_state() -> Dict[str, Any]:
    """Load persistent upload progress and two-step (Title -> Cards) state."""
    if STATE_FILE.exists():
        try:
            with STATE_FILE.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                data.setdefault("completed_files", {})
                data.setdefault("pending_step", None)
                data.setdefault("last_cards_file", None)
                return data
        except (OSError, json.JSONDecodeError) as exc:
            print(f"  [!] Could not read {STATE_FILE.name} ({exc}); starting fresh state.")

    return {
        "completed_files": {},
        "pending_step": None,
        "last_cards_file": None,
    }


def save_state(state: Dict[str, Any]) -> None:
    """Atomically write upload progress so abrupt exits never corrupt the log."""
    tmp_path = STATE_FILE.with_suffix(".json.tmp")
    try:
        with tmp_path.open("w", encoding="utf-8") as fh:
            json.dump(state, fh, indent=2, ensure_ascii=False)
        os.replace(tmp_path, STATE_FILE)
    except OSError as exc:
        print(f"  [!] Warning: Could not save {STATE_FILE.name}: {exc}")


def mark_file_completed(state: Dict[str, Any], dept_slug: str, filename: str) -> None:
    """Record a `.tsv` part as completed and clear any pending Title->Cards step."""
    dept_done: List[str] = state["completed_files"].setdefault(dept_slug, [])
    if filename not in dept_done:
        dept_done.append(filename)
    state["pending_step"] = None
    state["last_cards_file"] = f"{dept_slug}/{filename}"
    save_state(state)


# =============================================================================
# `UPLOAD_TRACKER.md` SYNCHRONIZATION
# =============================================================================

def update_upload_tracker(
    dept_slug: str,
    uploaded_count: int,
    total_sets: int,
    total_terms: int,
) -> None:
    """Safely update the department's row in `UPLOAD_TRACKER.md`."""
    if not TRACKER_FILE.exists():
        return

    api_code, _ = DEPT_INFO.get(dept_slug, (dept_slug, dept_slug))
    status_label = (
        "Uploaded (Complete)"
        if total_sets > 0 and uploaded_count >= total_sets
        else f"Uploading ({uploaded_count}/{total_sets})"
    )

    try:
        content = TRACKER_FILE.read_text(encoding="utf-8")
        lines = content.splitlines()
        updated_lines: List[str] = []

        code_token = f"`{api_code}`"
        for line in lines:
            if line.strip().startswith("|") and code_token in line:
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                if len(cells) >= 10:
                    cells[3] = "[x]" if uploaded_count > 0 else cells[3]
                    cells[4] = "[x]"
                    if total_terms > 0:
                        cells[6] = f"{total_terms:,}"
                    if total_sets > 0:
                        cells[7] = str(total_sets)
                        cells[8] = f"{uploaded_count} / {total_sets}"
                    cells[9] = status_label
                    line = "| " + " | ".join(cells) + " |"
            updated_lines.append(line)

        TRACKER_FILE.write_text("\n".join(updated_lines) + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"  [!] Could not update {TRACKER_FILE.name}: {exc}")


# =============================================================================
# TSV FILE DISCOVERY & ONE-SHOT ACTIONS
# =============================================================================

def discover_department_files(dept_slug: str) -> List[Path]:
    """Return all `.tsv` files in `quizlet_output/<dept_slug>` sorted by part number."""
    dept_dir = OUTPUT_DIR / dept_slug
    if not dept_dir.exists():
        return []

    files = list(dept_dir.glob("*.tsv"))

    def sort_key(path: Path) -> Tuple[int, str]:
        match = PART_FILENAME_RE.search(path.name)
        return (int(match.group(1)), path.name) if match else (999999, path.name)

    return sorted(files, key=sort_key)


def parse_part_numbers(path: Path, fallback_idx: int, total_files: int) -> Tuple[int, int, str]:
    """Extract (part_int, total_int, padded_part_str) from a `.tsv` filename."""
    match = PART_FILENAME_RE.search(path.name)
    if match:
        part_str, total_str = match.group(1), match.group(2)
        return int(part_str), int(total_str), part_str
    pad = max(2, len(str(total_files)))
    return fallback_idx, total_files, str(fallback_idx).zfill(pad)


def count_department_terms(files: List[Path]) -> int:
    """Count total cards across all `.tsv` files in a department."""
    total = 0
    for fpath in files:
        try:
            with fpath.open("r", encoding="utf-8") as fh:
                total += sum(1 for line in fh if line.strip())
        except OSError:
            pass
    return total


def resolve_default_department(state: Dict[str, Any]) -> Optional[str]:
    """Pick the first department in DEPT_INFO that has uncompleted `.tsv` files."""
    for slug in DEPT_INFO:
        files = discover_department_files(slug)
        if not files:
            continue
        done = set(state["completed_files"].get(slug, []))
        if len(done) < len(files):
            return slug
    return None


def mark_department_done(dept_slug: str, state: Dict[str, Any]) -> None:
    """Mark all `.tsv` files of a department as already uploaded."""
    files = discover_department_files(dept_slug)
    if not files:
        print(f"[!] No `.tsv` files found for {dept_slug} in {OUTPUT_DIR / dept_slug}")
        return

    for fpath in files:
        mark_file_completed(state, dept_slug, fpath.name)

    total_terms = count_department_terms(files)
    update_upload_tracker(
        dept_slug=dept_slug,
        uploaded_count=len(files),
        total_sets=len(files),
        total_terms=total_terms,
    )
    _, name = DEPT_INFO.get(dept_slug, (dept_slug, dept_slug))
    print(
        f"[OK] Marked {name} ({dept_slug}) as done: "
        f"{len(files)}/{len(files)} sets ({total_terms:,} terms)."
    )


def copy_tail_from_line(dept_slug: str, start_line: int, state: Dict[str, Any]) -> None:
    """
    Copy lines `start_line..end` from the most recently copied `.tsv` file
    (or current uncompleted file) to `pbcopy` if Quizlet ever drops cards.
    """
    target_path: Optional[Path] = None
    last_rel = state.get("last_cards_file")
    if isinstance(last_rel, str) and last_rel.startswith(f"{dept_slug}/"):
        candidate = OUTPUT_DIR / last_rel
        if candidate.exists():
            target_path = candidate

    if target_path is None:
        files = discover_department_files(dept_slug)
        done = set(state["completed_files"].get(dept_slug, []))
        for fpath in files:
            if fpath.name not in done:
                target_path = fpath
                break

    if target_path is None or not target_path.exists():
        print(f"[!] No `.tsv` file found for {dept_slug} to slice from line {start_line}.")
        sys.exit(1)

    lines = [ln for ln in target_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if start_line < 1 or start_line > len(lines):
        print(f"[!] --from must be between 1 and {len(lines)} for {target_path.name}.")
        sys.exit(1)

    tail = lines[start_line - 1 :]
    copy_to_clipboard("\n".join(tail))
    print(
        f"[COPIED TAIL] {target_path.name}: lines {start_line}–{len(lines)} "
        f"({len(tail):,} cards) -> Ready to paste into '+ Importeren'."
    )


def run_one_shot_step(
    dept_slug: str,
    state: Dict[str, Any],
    jump_part: Optional[int] = None,
) -> None:
    """
    Execute ONE immediate clipboard action and exit:
      - Step 1 (Title): Copies clean Title to `pbcopy`, sets pending_step='cards', exits.
      - Step 2 (Cards): Copies `.tsv` cards to `pbcopy`, marks part done, updates tracker, exits.
    """
    if dept_slug not in DEPT_INFO:
        print(f"[ERROR] Unknown department code: '{dept_slug}'")
        print(f"        Valid codes: {', '.join(DEPT_INFO.keys())}")
        sys.exit(1)

    _, dept_name = DEPT_INFO[dept_slug]
    files = discover_department_files(dept_slug)
    if not files:
        print(f"[ERROR] No `.tsv` files found in: {OUTPUT_DIR / dept_slug}")
        sys.exit(1)

    total_files = len(files)
    total_terms = count_department_terms(files)
    completed_set = set(state["completed_files"].get(dept_slug, []))

    # If user explicitly passed --part N, reset pending_step so Part N starts at Title
    if jump_part is not None:
        state["pending_step"] = None

    # Find target file
    target_idx: Optional[int] = None
    target_file: Optional[Path] = None
    for idx, fpath in enumerate(files, start=1):
        part_num, _, _ = parse_part_numbers(fpath, idx, total_files)
        if jump_part is not None:
            if part_num == jump_part:
                target_idx, target_file = idx, fpath
                break
        elif fpath.name not in completed_set:
            target_idx, target_file = idx, fpath
            break

    if target_file is None or target_idx is None:
        if jump_part is not None:
            print(f"[!] Part {jump_part} not found in {dept_slug} (1–{total_files}).")
        else:
            print(f"[DONE] All {total_files}/{total_files} sets for {dept_name} ({dept_slug}) are already completed!")
        return

    part_num, total_num, padded_part = parse_part_numbers(target_file, target_idx, total_files)
    clean_title = f"NHM London: {dept_name} — Part {padded_part}/{total_num}"

    pending = state.get("pending_step")
    is_cards_turn = (
        jump_part is None
        and isinstance(pending, dict)
        and pending.get("dept") == dept_slug
        and pending.get("file") == target_file.name
        and pending.get("step") == "cards"
    )

    if not is_cards_turn:
        # ACTION 1: Copy Title and exit immediately
        copy_to_clipboard(clean_title)
        state["pending_step"] = {
            "dept": dept_slug,
            "file": target_file.name,
            "step": "cards",
        }
        save_state(state)
        print(f"[1/2 TITLE COPIED] {clean_title}")
        print("Paste (Cmd+V) into Title, then press [Up Arrow + Enter] to copy the cards.")
    else:
        # ACTION 2: Copy `.tsv` cards, mark part done, update tracker, and exit immediately
        lines = [ln for ln in target_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
        card_count = len(lines)
        copy_to_clipboard("\n".join(lines))

        mark_file_completed(state, dept_slug, target_file.name)
        completed_set.add(target_file.name)
        update_upload_tracker(
            dept_slug=dept_slug,
            uploaded_count=len(completed_set),
            total_sets=total_files,
            total_terms=total_terms,
        )

        print(
            f"[2/2 CARDS COPIED] {target_file.name} ({card_count:,} terms) "
            f"[{len(completed_set)}/{total_files} done]"
        )
        if len(completed_set) < total_files:
            print("Paste into '+ Importeren', publish in Quizlet, then press [Up Arrow + Enter] for the next Title.")
        else:
            print(f"[ALL DONE] {dept_name} ({dept_slug}) is 100% finished ({total_files}/{total_files} sets)!")


# =============================================================================
# CLI ENTRY POINT
# =============================================================================

def main() -> None:
    parser = argparse.ArgumentParser(
        description="One-shot macOS `pbcopy` helper for NHM Quizlet uploads (no timers)."
    )
    parser.add_argument(
        "department",
        nargs="?",
        help="Department slug: MIN, PAL, BOT, ZOO, or BMNH_E (auto-detects next unfinished if omitted)",
    )
    parser.add_argument(
        "--part",
        type=int,
        default=None,
        help="Jump to a specific part number's Title (e.g., --part 5)",
    )
    parser.add_argument(
        "--from",
        dest="from_line",
        type=int,
        default=None,
        help="Copy lines N..end from the last copied `.tsv` file (e.g., --from 1801)",
    )
    parser.add_argument(
        "--mark-done",
        metavar="DEPT",
        help="Mark all sets of a department as already uploaded (e.g., --mark-done MIN)",
    )
    args = parser.parse_args()

    state = load_state()

    if args.mark_done:
        slug = args.mark_done.upper().replace("(", "_").replace(")", "")
        mark_department_done(slug, state)
        return

    dept_slug: Optional[str]
    if args.department:
        dept_slug = args.department.upper().replace("(", "_").replace(")", "")
    else:
        dept_slug = resolve_default_department(state)

    if not dept_slug:
        print(f"[!] No unfinished `.tsv` files found in {OUTPUT_DIR}.")
        print("    Specify a department (e.g., `python3 upload_helper.py PAL`) or extract the next one first.")
        return

    if args.from_line is not None:
        copy_tail_from_line(dept_slug, args.from_line, state)
        return

    run_one_shot_step(dept_slug=dept_slug, state=state, jump_part=args.part)


if __name__ == "__main__":
    main()