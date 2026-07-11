"""
CSV ingestion service.

Handles:
- delimiter detection with fallback attempts
- encoding detection with fallback
- structural validation (empty file, zero rows, missing header, single-column parse)
- dataset preview generation

This runs BEFORE the profiler agent. If validation fails, the API should
return a 400 with the error message instead of proceeding to profiling.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field

import pandas as pd

CANDIDATE_DELIMITERS = [",", ";", "\t", "|"]
CANDIDATE_ENCODINGS = ["utf-8", "utf-8-sig", "latin-1"]


@dataclass
class CsvValidationResult:
    is_valid: bool
    detected_delimiter: str | None = None
    detected_encoding: str | None = None
    warnings: list[str] = field(default_factory=list)
    error: str | None = None
    dataframe: pd.DataFrame | None = None

    def to_public_dict(self) -> dict:
        """Serializable version for API responses (excludes the dataframe)."""
        return {
            "is_valid": self.is_valid,
            "detected_delimiter": self.detected_delimiter,
            "detected_encoding": self.detected_encoding,
            "warnings": self.warnings,
            "error": self.error,
        }


def _try_decode(raw_bytes: bytes) -> tuple[str | None, str | None]:
    """Try each candidate encoding in order. Returns (text, encoding_used)."""
    for encoding in CANDIDATE_ENCODINGS:
        try:
            return raw_bytes.decode(encoding), encoding
        except (UnicodeDecodeError, LookupError):
            continue
    return None, None


def _try_parse_with_delimiter(text: str, delimiter: str) -> pd.DataFrame | None:
    try:
        # dtype=str keeps every column as raw text. This matters for a governance
        # tool: pandas' automatic type inference silently mangles data that looks
        # numeric -- e.g. a phone number "09171234567" becomes the float
        # 9171234567.0, dropping the leading zero. We want the profiler/PII/policy
        # agents to see exactly what's in the file, not a reinterpreted version of it.
        df = pd.read_csv(
            io.StringIO(text),
            sep=delimiter,
            engine="python",
            dtype=str,
            keep_default_na=True,
        )
        return df
    except Exception:
        return None


def _looks_like_missing_header(df: pd.DataFrame) -> bool:
    """
    Heuristic: if the column names parsed by pandas look like data values
    (e.g. all numeric, or look like typical row values rather than labels),
    the file likely has no header row.
    """
    columns = list(df.columns)
    numeric_like = sum(1 for c in columns if str(c).strip().replace(".", "", 1).lstrip("-").isdigit())
    # If most "column names" are actually numbers, there's probably no real header
    return len(columns) > 0 and numeric_like >= max(1, len(columns) // 2)


def validate_and_parse_csv(raw_bytes: bytes, filename: str) -> CsvValidationResult:
    if not raw_bytes or len(raw_bytes.strip()) == 0:
        return CsvValidationResult(
            is_valid=False,
            error=f"'{filename}' is empty. Please upload a CSV file that contains data.",
        )

    text, encoding_used = _try_decode(raw_bytes)
    if text is None:
        return CsvValidationResult(
            is_valid=False,
            error=(
                f"Could not decode '{filename}' using any supported encoding "
                f"({', '.join(CANDIDATE_ENCODINGS)}). The file may be corrupted "
                f"or in an unsupported format."
            ),
        )

    warnings: list[str] = []
    if encoding_used != "utf-8":
        warnings.append(f"File was decoded using '{encoding_used}' encoding, not standard UTF-8.")

    # Try delimiters in order of likelihood; keep the first one that parses
    # into more than one column with more than zero rows.
    best_df: pd.DataFrame | None = None
    best_delimiter: str | None = None

    for delimiter in CANDIDATE_DELIMITERS:
        df = _try_parse_with_delimiter(text, delimiter)
        if df is None:
            continue
        if df.shape[1] > 1 and df.shape[0] > 0:
            best_df = df
            best_delimiter = delimiter
            break
        # Keep a fallback candidate even if single-column, in case nothing better is found
        if best_df is None and df.shape[0] > 0:
            best_df = df
            best_delimiter = delimiter

    if best_df is None:
        return CsvValidationResult(
            is_valid=False,
            error=(
                f"Could not parse '{filename}' as a CSV file with any of the "
                f"supported delimiters ({', '.join(repr(d) for d in CANDIDATE_DELIMITERS)}). "
                f"Please check that the file is a valid delimited text file."
            ),
        )

    if best_df.shape[0] == 0:
        return CsvValidationResult(
            is_valid=False,
            error=f"'{filename}' was parsed successfully but contains zero data rows.",
        )

    if best_df.shape[1] == 1:
        warnings.append(
            f"Only one column was detected using delimiter '{best_delimiter}'. "
            f"This usually means the delimiter is wrong for this file — please confirm "
            f"before continuing."
        )

    if _looks_like_missing_header(best_df):
        warnings.append(
            "The first row of this file doesn't look like column labels — it may be "
            "missing a header row. Column names may be unreliable."
        )

    return CsvValidationResult(
        is_valid=True,
        detected_delimiter=best_delimiter,
        detected_encoding=encoding_used,
        warnings=warnings,
        error=None,
        dataframe=best_df,
    )


def build_preview(df: pd.DataFrame, n_rows: int = 10) -> dict:
    """Returns a JSON-serializable preview of the first n_rows of the dataset."""
    preview_df = df.head(n_rows)
    return {
        "columns": list(df.columns.astype(str)),
        "rows": preview_df.astype(object).where(pd.notnull(preview_df), None).to_dict(orient="records"),
        "total_row_count": int(df.shape[0]),
        "total_column_count": int(df.shape[1]),
    }
