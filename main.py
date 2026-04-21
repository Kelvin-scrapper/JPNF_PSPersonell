"""
JPNF_PSPersonell pipeline
Dataset:  Private School Personnel Pension Fund (Japan)
Outputs:  JPNF_PSP_DATA_YYYYMMDD.xlsx
          JPNF_PSP_META_YYYYMMDD.xlsx
          JPNF_PSP_YYYYMMDD.ZIP

Run from inside the JPNF_PSPersonell/ folder:
    python main.py
"""

import os
import zipfile
from datetime import datetime, timezone

import openpyxl
import pandas as pd

import scraper
import mapper

OUTPUT_DIR    = "output"
DOWNLOADS_DIR = "downloads"
OUTPUT_PREFIX = "JPNF_PSP"

# Next expected release (update after each run)
NEXT_RELEASE_DATE = "2026-07-31T00:00:00"


def _datestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d")


def _apply_number_format(filepath: str) -> None:
    """Apply comma number format to all numeric cells (data rows start at row 3)."""
    wb = openpyxl.load_workbook(filepath)
    ws = wb.active
    for row in ws.iter_rows(min_row=3, min_col=2):
        for cell in row:
            if isinstance(cell.value, (int, float)):
                cell.number_format = "#,##0.##"
    wb.save(filepath)


def _save_data(df: pd.DataFrame, datestamp: str) -> str:
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    path = os.path.join(OUTPUT_DIR, f"{OUTPUT_PREFIX}_DATA_{datestamp}.xlsx")
    df.to_excel(path, index=False, header=False)
    _apply_number_format(path)
    return path


def _save_metadata(datestamp: str) -> str:
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    path = os.path.join(OUTPUT_DIR, f"{OUTPUT_PREFIX}_META_{datestamp}.xlsx")
    rows = mapper.build_metadata_rows()
    meta_df = pd.DataFrame(rows)
    meta_df["NEXT_RELEASE_DATE"] = NEXT_RELEASE_DATE
    meta_df.to_excel(path, index=False)
    return path


def _create_zip(data_path: str, meta_path: str, datestamp: str) -> str:
    zip_path = os.path.join(OUTPUT_DIR, f"{OUTPUT_PREFIX}_{datestamp}.ZIP")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(data_path, os.path.basename(data_path))
        zf.write(meta_path, os.path.basename(meta_path))
    return zip_path


def scrape(backfill: bool = False) -> None:
    datestamp = _datestamp()
    print(f"=== {OUTPUT_PREFIX} pipeline — {datestamp} ===")

    raw_df = scraper.fetch_data(downloads_dir=DOWNLOADS_DIR, backfill=backfill)
    print(f"Raw data: {len(raw_df)} periods")

    out_df = mapper.map_to_output(raw_df)
    data_path = _save_data(out_df, datestamp)
    print(f"Saved: {data_path}")

    meta_path = _save_metadata(datestamp)
    print(f"Saved: {meta_path}")

    zip_path = _create_zip(data_path, meta_path, datestamp)
    print(f"Saved: {zip_path}")


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--all", action="store_true", help="Backfill all periods from FY2022")
    args = parser.parse_args()
    scrape(backfill=args.all)


if __name__ == "__main__":
    main()
