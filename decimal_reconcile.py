import argparse
import csv
import json
import re
import sys
from pathlib import Path

NUMBER = re.compile(r"([+-]?)([0-9]+)(?:\.([0-9]+))?")


def minor_units(token, scale):
    value = token.strip()
    match = NUMBER.fullmatch(value)
    if not match or len(value) > 256:
        raise ValueError("expected a plain decimal of at most 256 characters")
    sign, whole, fraction = match.groups()
    fraction = fraction or ""
    if fraction[scale:].strip("0"):
        raise ValueError(f"amount exceeds scale {scale}; rounding is disabled")
    digits = whole + fraction[:scale].ljust(scale, "0")
    return int(digits) * (-1 if sign == "-" else 1)


def display(value, scale):
    digits = str(abs(value)).zfill(scale + 1)
    prefix = "-" if value < 0 else ""
    return prefix + (digits[:-scale] + "." + digits[-scale:] if scale else digits)


def read_ledger(path, key, amount, scale):
    values = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream, strict=True)
        names = next(rows, [])
        if not names or len(set(names)) != len(names):
            raise ValueError(f"{path}: expected a unique header")
        if key not in names or amount not in names or key == amount:
            raise ValueError(f"{path}: choose different key and amount columns present in the header")
        key_col, amount_col = names.index(key), names.index(amount)
        for row in rows:
            if len(row) != len(names):
                raise ValueError(f"{path}:{rows.line_num}: unexpected number of fields")
            ident = row[key_col]
            if not ident.strip() or ident in values:
                raise ValueError(f"{path}:{rows.line_num}: blank or duplicate key")
            try:
                value = minor_units(row[amount_col], scale)
            except ValueError as exc:
                raise ValueError(f"{path}:{rows.line_num}: {exc}") from exc
            values[ident] = value
    return values


def reconcile(source, imported, scale, limit):
    source_sum = sum(source.values())
    imported_sum = sum(imported.values())
    counts = {"changed": 0, "missing_from_import": 0, "extra_in_import": 0}
    details = []

    def finding(kind, ident, left, right):
        counts[kind] += 1
        if len(details) < limit:
            details.append({"kind": kind, "key": ident,
                            "source": None if left is None else display(left, scale),
                            "imported": None if right is None else display(right, scale)})

    for ident, left in source.items():
        if ident not in imported:
            finding("missing_from_import", ident, left, None)
        elif left != imported[ident]:
            finding("changed", ident, left, imported[ident])
    for ident, right in imported.items():
        if ident not in source:
            finding("extra_in_import", ident, None, right)
    count = sum(counts.values())
    return {
        "scale": scale, "source_rows": len(source), "imported_rows": len(imported),
        "source_total": display(source_sum, scale), "imported_total": display(imported_sum, scale),
        "imported_minus_source": display(imported_sum - source_sum, scale),
        "counts": counts, "match": count == 0, "differences": details,
        "omitted_details": count - len(details),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Reconcile exact fixed-point amounts in a source CSV and an imported CSV export.")
    parser.add_argument("source", type=Path)
    parser.add_argument("imported", type=Path)
    parser.add_argument("--key", required=True, help="unique text key column shared by both inputs")
    parser.add_argument("--column", required=True, help="amount column shared by both inputs")
    parser.add_argument("--scale", type=int, default=2, help="decimal places (0-36, default 2)")
    parser.add_argument("--limit", type=int, default=100, help="maximum number of differences printed (counts always complete)")
    args = parser.parse_args(argv)
    if not 0 <= args.scale <= 36 or args.limit < 0:
        parser.error("scale must be 0-36 and limit must be nonnegative")
    try:
        left = read_ledger(args.source, args.key, args.column, args.scale)
        right = read_ledger(args.imported, args.key, args.column, args.scale)
    except (ValueError, OSError, csv.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    report = reconcile(left, right, args.scale, args.limit)
    print(json.dumps(report, indent=2, ensure_ascii=True))
    return 0 if report["match"] else 1


if __name__ == "__main__":
    sys.exit(main())
