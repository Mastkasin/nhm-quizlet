#!/usr/bin/env python3
"""
Quizlet TSV Validator for NHM London Archive
============================================
Validates exported `.tsv` files before manual copy-paste into Quizlet's Import box.

Checks performed:
    1. Valid UTF-8 encoding.
    2. Between 1 and 2,000 non-empty lines per file (Quizlet hard cap).
    3. Strictly 1 tab (`\t`) per line separating non-empty Front and Back.
    4. Back matches required template:
       `Dept: ... | Specimens: ... | Family: ... | Countries: ... | Locality: ...`
    5. No duplicate Front (`scientificName`) terms within a department folder.

Usage:
    python verify_tsv.py                      # Validates all folders in quizlet_output/
    python verify_tsv.py quizlet_output/MIN   # Validates a single department folder
"""

import re
import sys
from pathlib import Path
from typing import List, Set, Tuple

QUIZLET_MAX_TERMS = 2000
BACK_PATTERN = re.compile(
    r"^Dept: .+ \| Specimens: [0-9,]+ \| Family: .+ \| Countries: .+ \| Locality: .+$"
)


def validate_tsv_file(
    tsv_path: Path, seen_terms: Set[str]
) -> Tuple[int, List[str], List[str]]:
    """
    Validate one `.tsv` file.
    Returns (line_count, errors, sample_lines).
    """
    errors: List[str] = []
    samples: List[str] = []

    try:
        raw_text = tsv_path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        return 0, [f"Invalid UTF-8 encoding: {exc}"], []

    lines = raw_text.splitlines()
    line_count = len(lines)

    if line_count == 0:
        errors.append("File is empty (0 cards).")
    elif line_count > QUIZLET_MAX_TERMS:
        errors.append(
            f"Exceeds Quizlet's {QUIZLET_MAX_TERMS:,}-term limit ({line_count:,} lines)."
        )

    for line_no, line in enumerate(lines, start=1):
        if "\r" in line:
            errors.append(f"Line {line_no}: contains raw carriage return (\\r).")

        tab_count = line.count("\t")
        if tab_count != 1:
            errors.append(
                f"Line {line_no}: expected strictly 1 tab, found {tab_count}."
            )
            continue

        front, back = line.split("\t")
        if not front.strip():
            errors.append(f"Line {line_no}: empty Front (scientificName).")
        if not back.strip():
            errors.append(f"Line {line_no}: empty Back (definition).")
        elif not BACK_PATTERN.match(back):
            errors.append(
                f"Line {line_no}: Back does not match required format -> {back[:100]}"
            )

        if front in seen_terms:
            errors.append(f"Line {line_no}: duplicate term across department -> '{front}'")
        else:
            seen_terms.add(front)

        if len(samples) < 3:
            samples.append(f"    Front: {front}\n    Back:  {back}")

        # Cap per-file error output so huge formatting bugs don't flood the terminal
        if len(errors) >= 20:
            errors.append("... (additional errors truncated at 20 for this file)")
            break

    return line_count, errors, samples


def validate_directory(target_dir: Path) -> bool:
    """Validate all `.tsv` files inside a department directory (or root output dir)."""
    if not target_dir.exists():
        print(f"[ERROR] Path does not exist: {target_dir}")
        return False

    # If pointed at quizlet_output/, validate each department subfolder separately
    subdirs = sorted(p for p in target_dir.iterdir() if p.is_dir())
    direct_tsvs = sorted(target_dir.glob("*.tsv"))

    if direct_tsvs:
        dept_dirs = [target_dir]
    elif subdirs:
        dept_dirs = subdirs
    else:
        print(f"[!] No .tsv files or department subfolders found in: {target_dir}")
        return False

    all_passed = True

    for dept_dir in dept_dirs:
        tsv_files = sorted(dept_dir.glob("*.tsv"))
        if not tsv_files:
            print(f"[SKIP] {dept_dir.name}: no .tsv files found.")
            continue

        print("=" * 78)
        print(f"VALIDATING DEPARTMENT FOLDER: {dept_dir}")
        print("=" * 78)

        seen_terms: Set[str] = set()
        dept_total_cards = 0
        dept_errors = 0
        first_samples: List[str] = []

        for tsv_path in tsv_files:
            count, errors, samples = validate_tsv_file(tsv_path, seen_terms)
            dept_total_cards += count
            if not first_samples and samples:
                first_samples = samples

            if errors:
                all_passed = False
                dept_errors += len(errors)
                print(f"  [FAIL] {tsv_path.name} ({count:,} cards)")
                for err in errors:
                    print(f"         - {err}")
            else:
                print(f"  [PASS] {tsv_path.name} ({count:,} cards)")

        print("-" * 78)
        print(
            f"Summary for {dept_dir.name}: {len(tsv_files)} file(s), "
            f"{dept_total_cards:,} total unique cards, {dept_errors} error(s)."
        )
        if first_samples:
            print("\nSample cards from first file:")
            for sample in first_samples:
                print(sample)
                print()

    return all_passed


def main() -> None:
    base_dir = Path(__file__).resolve().parent
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else (base_dir / "quizlet_output")
    ok = validate_directory(target)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()