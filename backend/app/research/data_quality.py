"""Safe CSV parsing, injection protection, and transparent data-quality assessment."""
import csv
import io
from typing import Any
import numpy as np
import pandas as pd

MAX_CSV_BYTES = 10 * 1024 * 1024  # 10 MB
DANGEROUS_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: Any) -> str:
    s = "" if value is None else str(value)
    if s and s[0] in DANGEROUS_PREFIXES:
        return "'" + s
    return s


def parse_csv_bytes(data: bytes) -> tuple[list[dict[str, Any]], list[str]]:
    if len(data) == 0:
        raise ValueError("CSV file is empty")
    if len(data) > MAX_CSV_BYTES:
        raise ValueError("CSV file exceeds maximum size (10 MB)")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("CSV must be UTF-8 encoded")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV file has no header row")
    rows = []
    for i, row in enumerate(reader):
        if i >= 5000:
            raise ValueError("CSV exceeds maximum row limit (5000 rows)")
        clean = {}
        for k, v in row.items():
            if k is None:
                continue
            val = v.strip() if isinstance(v, str) else v
            if val == "":
                clean[k.strip()] = None
            else:
                try:
                    clean[k.strip()] = float(val) if ("." in str(val)) else int(val)
                except ValueError:
                    clean[k.strip()] = str(val)
        rows.append(clean)
    return rows, [h.strip() for h in reader.fieldnames if h]


def assess_data_quality(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {"row_count": 0, "duplicate_rows": 0, "missing_by_column": {}, "outliers_by_column": {}, "warnings": ["Dataset is empty."], "quality_score": 0.0}
    df = pd.DataFrame(rows)
    row_count = int(len(df))
    dupes = int(df.duplicated().sum())
    missing_by_col = {col: int(df[col].isna().sum()) for col in df.columns}
    total_cells = row_count * max(1, len(df.columns))
    missing_cells = sum(missing_by_col.values())

    outliers_by_col: dict[str, int] = {}
    for col in df.columns:
        nums = pd.to_numeric(df[col], errors="coerce").dropna()
        if len(nums) >= 4:
            q1, q3 = np.percentile(nums, [25, 75])
            iqr = q3 - q1
            if iqr > 0:
                outliers = int(((nums < q1 - 1.5 * iqr) | (nums > q3 + 1.5 * iqr)).sum())
                if outliers > 0:
                    outliers_by_col[col] = outliers

    warnings = []
    if dupes > 0:
        warnings.append(f"Detected {dupes} duplicate row(s). Raw rows are preserved.")
    if missing_cells > 0:
        warnings.append(f"Detected {missing_cells} missing value(s) across {total_cells} cells.")
    if outliers_by_col:
        warnings.append(f"Potential IQR outliers detected in: {list(outliers_by_col.keys())}.")

    completeness = 1.0 - (missing_cells / max(1, total_cells))
    dup_penalty = min(0.2, (dupes / max(1, row_count)) * 0.5)
    score = round(max(0.0, min(100.0, (completeness - dup_penalty) * 100.0)), 1)

    return {
        "row_count": row_count,
        "columns": list(df.columns),
        "duplicate_rows": dupes,
        "missing_by_column": missing_by_col,
        "outliers_by_column": outliers_by_col,
        "warnings": warnings,
        "quality_score": score,
        "formula": "(completeness_ratio - min(0.2, duplicate_ratio * 0.5)) * 100",
    }
