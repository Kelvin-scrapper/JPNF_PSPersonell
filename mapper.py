"""
JPNF_PSPersonell mapper
Transforms raw scraper DataFrame → AfricaAI 2-header-row output format.

Raw DataFrame columns:
  period   | w_total | w_db | w_de | w_fb | w_fe
           | t_total | t_db | t_de | t_fb | t_fe

  - total: total assets in 10億円 (billion JPY)
  - db/de/fb/fe: domestic bonds / domestic equities / foreign bonds /
                 foreign equities allocation % (0-100)

Output format (12 series, ≤20 → hardcoded headers):
  Row 0: series codes
  Row 1: series descriptions
  Row 2+: period | val1 | val2 | ...
"""

import pandas as pd

# ---------------------------------------------------------------------------
# Column headers — 12 series, hardcoded (≤ 20 series rule)
# ---------------------------------------------------------------------------

COLUMN_HEADERS = {
    "codes": [
        None,
        "PRIVATESCHOOLPERSONNELWELFARE.TOTAL.LEVEL.NONE.Q.1@PSPERSONNEL",
        "PRIVATESCHOOLPERSONNELWELFARE.DOMESTICBONDS.ACTUALALLOCATION.NONE.Q.1@PSPERSONNEL",
        "PRIVATESCHOOLPERSONNELWELFARE.DOMESTICEQUITIES.ACTUALALLOCATION.NONE.Q.1@PSPERSONNEL",
        "PRIVATESCHOOLPERSONNELWELFARE.FOREIGNBONDS.ACTUALALLOCATION.NONE.Q.1@PSPERSONNEL",
        "PRIVATESCHOOLPERSONNELWELFARE.FOREIGNEQUITIES.ACTUALALLOCATION.NONE.Q.1@PSPERSONNEL",
        "PRIVATESCHOOLPERSONNELWELFARE.TOTAL.ACTUALALLOCATION.NONE.Q.1@PSPERSONNEL",
        "PRIVATESCHOOLPERSONNELTRANSITIONAL.TOTAL.LEVEL.NONE.Q.1@PSPERSONNEL",
        "PRIVATESCHOOLPERSONNELTRANSITIONAL.DOMESTICBONDS.ACTUALALLOCATION.NONE.Q.1@PSPERSONNEL",
        "PRIVATESCHOOLPERSONNELTRANSITIONAL.DOMESTICEQUITIES.ACTUALALLOCATION.NONE.Q.1@PSPERSONNEL",
        "PRIVATESCHOOLPERSONNELTRANSITIONAL.FOREIGNBONDS.ACTUALALLOCATION.NONE.Q.1@PSPERSONNEL",
        "PRIVATESCHOOLPERSONNELTRANSITIONAL.FOREIGNEQUITIES.ACTUALALLOCATION.NONE.Q.1@PSPERSONNEL",
        "PRIVATESCHOOLPERSONNELTRANSITIONAL.TOTAL.ACTUALALLOCATION.NONE.Q.1@PSPERSONNEL",
    ],
    "descriptions": [
        None,
        "Private School Personnel Welfare, Total, Level",
        "Private School Personnel Welfare, DomesticBonds, ActualAllocation",
        "Private School Personnel Welfare, Domestic Equities, Actual Allocation",
        "Private School Personnel Welfare, Foreign Bonds, Actual Allocation",
        "Private School Personnel Welfare, Foreign Equities, Actual Allocation",
        "Private School Personnel Welfare, Total, Actual Allocation",
        "Private School Personnel Transitional, Total, Level",
        "Private School Personnel Transitional, Domestic Bonds, Actual Allocation",
        "Private School Personnel Transitional, Domestic Equities, Actual Allocation",
        "Private School Personnel Transitional, Foreign Bonds, Actual Allocation",
        "Private Schoo lPersonnel Transitional, Foreign Equities, Actual Allocation",
        "Private School Personnel Transitional, Total, Actual Allocation",
    ],
}


# ---------------------------------------------------------------------------
# Output builder
# ---------------------------------------------------------------------------

def map_to_output(raw_df: pd.DataFrame) -> pd.DataFrame:
    """
    Convert raw scraper DataFrame to AfricaAI 2-header-row format.

    Row 0: series codes   (COLUMN_HEADERS["codes"])
    Row 1: descriptions   (COLUMN_HEADERS["descriptions"])
    Row 2+: data rows     [period, w_total, w_db, w_de, w_fb, w_fe, 100.0,
                                   t_total, t_db, t_de, t_fb, t_fe, 100.0]
    """
    n_cols = len(COLUMN_HEADERS["codes"])

    # Build data rows
    data_rows = []
    for _, r in raw_df.sort_values("period").iterrows():
        row = [
            r.get("period"),
            r.get("w_total"),
            r.get("w_db"),
            r.get("w_de"),
            r.get("w_fb"),
            r.get("w_fe"),
            100.0,
            r.get("t_total"),
            r.get("t_db"),
            r.get("t_de"),
            r.get("t_fb"),
            r.get("t_fe"),
            100.0,
        ]
        data_rows.append(row)

    header_row0 = COLUMN_HEADERS["codes"]
    header_row1 = COLUMN_HEADERS["descriptions"]

    all_rows = [header_row0, header_row1] + data_rows
    out_df = pd.DataFrame(all_rows, columns=range(n_cols))
    return out_df


# ---------------------------------------------------------------------------
# Metadata builder
# ---------------------------------------------------------------------------

def build_metadata_rows() -> list:
    codes = COLUMN_HEADERS["codes"][1:]
    descs = COLUMN_HEADERS["descriptions"][1:]
    return [
        {
            "Code":        code,
            "Description": desc,
            "Source":      "pmac.shigaku.go.jp",
            "Frequency":   "Quarterly",
            "Unit":        "10億円 (level) / % (allocation)",
            "Country":     "Japan",
        }
        for code, desc in zip(codes, descs)
    ]
