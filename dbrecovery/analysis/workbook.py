"""One Excel workbook per run, so teammates can make their own charts in Excel or Google Sheets.

Sheets: README (what each sheet is), one sheet per results table (mean ± SD), `measured`
(every measured repetition, warm-up and failed attempts left out) and `raw` (every row as written).
"""
from __future__ import annotations

from pathlib import Path
from typing import Mapping

import pandas as pd

SHEET_NOTES = {
    "datasets": "Orders and total rows in every dataset size",
    "backup": "Backup time (s) and size (MB) per engine, size and technique: mean, SD and n",
    "recovery": "Restore time (RTO, s), records lost (RPO), completeness and integrity per failure case",
    "pitr": "S3: full restore vs point-in-time recovery, side by side",
    "corruption": "S4: was the corrupted backup caught by the SHA-256 check, and what did the restore do",
    "resources": "Client CPU, server CPU and peak memory per operation",
    "privileges": "Privileges each database needs for backup, restore and PITR",
    "measured": "Every measured repetition (1 row = 1 recovery attempt). Warm-up and failed rows left out",
    "raw": "Every row exactly as the experiment wrote it, warm-up (warmup = True) and errors included",
}


def write_workbook(path: Path, tables: Mapping[str, pd.DataFrame], measured: pd.DataFrame,
                   raw: pd.DataFrame) -> Path:
    sheets = {**tables, "measured": measured, "raw": raw}
    readme = pd.DataFrame(
        [{"sheet": name, "what it is": SHEET_NOTES.get(name, "")} for name in sheets]
        + [{"sheet": "", "what it is": "Times are seconds, sizes MB. SD = sample standard deviation "
                                       "over the 5 measured repetitions (1 warm-up excluded)."}]
    )
    tmp = path.with_name(f".{path.name}.tmp")
    with pd.ExcelWriter(tmp, engine="openpyxl") as xl:
        readme.to_excel(xl, sheet_name="README", index=False)
        for name, frame in sheets.items():
            frame.to_excel(xl, sheet_name=name[:31], index=False)
    tmp.replace(path)
    return path
