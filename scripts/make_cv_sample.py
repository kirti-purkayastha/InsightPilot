"""Build the shipped Canada Vigilance sample from a full extract ZIP.

Keeps a deterministic ~1% of reports (``report_id % 100 == 7``) and every reaction, drug,
ingredient and link row that belongs to them, in the original raw ``"$"`` format.
Licence: Open Government Licence - Canada (attribution in domains/drug_shortages/README.md).

Usage: uv run python scripts/make_cv_sample.py <full_extract.zip> <out.zip>
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

SEP = b'"$"'


def _id(line: bytes, pos: int) -> int | None:
    parts = line.split(SEP)
    if len(parts) <= pos:
        return None
    try:
        return int(parts[pos].strip(b'"\r\n'))
    except ValueError:
        return None


def main(src: Path, dst: Path) -> None:
    with zipfile.ZipFile(src) as zin:
        names = {Path(n).name: n for n in zin.namelist()}
        folder = next(iter(names.values())).split("/")[0]
        keep_reports: set[int] = set()
        out: dict[str, list[bytes]] = {}
        with zin.open(names["reports.txt"]) as fh:
            rows = []
            for line in fh:
                rid = _id(line, 0)
                if rid is not None and rid % 100 == 7:
                    keep_reports.add(rid)
                    rows.append(line)
            out["reports.txt"] = rows
        drug_products: set[int] = set()
        for fname in ("reactions.txt", "report_drug.txt", "report_links.txt"):
            rows, pending = [], b""
            with zin.open(names[fname]) as fh:
                for line in fh:
                    # rows broken across lines: keep fragments attached to their record
                    candidate = pending + line if pending else line
                    if _id(candidate, 1) is None and not pending:
                        continue
                    pending = b""
                    if _id(candidate, 1) in keep_reports:
                        rows.append(candidate)
                        if fname == "report_drug.txt" and (dp := _id(candidate, 2)) is not None:
                            drug_products.add(dp)
            out[fname] = rows
        with zin.open(names["drug_product_ingredients.txt"]) as fh:
            out["drug_product_ingredients.txt"] = [ln for ln in fh if _id(ln, 1) in drug_products]
    with zipfile.ZipFile(dst, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zout:
        for fname, rows in out.items():
            zout.writestr(f"{folder}/{fname}", b"".join(rows))
            print(f"{fname}: {len(rows)} rows")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
