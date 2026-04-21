"""
JPNF_PSPersonell scraper
Dataset: Private School Personnel Pension Fund (Japan)
Source:  https://www.pmac.shigaku.go.jp/annai/joho/shisan/

Downloads welfare (kounen tsumitate) and transitional (choki tsumitate) PDF
reports, extracts asset table values from section 5 of each PDF, and returns
a DataFrame with one row per period.

Usage:
    from scraper import fetch_data
    df = fetch_data()               # latest period only
    df = fetch_data(backfill=True)  # all historical periods (FY2022+)
"""

import os
import re
import requests
import pdfplumber
from bs4 import BeautifulSoup

BASE_URL = "https://www.pmac.shigaku.go.jp"
MAIN_PAGE = f"{BASE_URL}/annai/joho/shisan/index.html"
BACKNUMBERS_PAGE = f"{BASE_URL}/annai/joho/shisan/detail/shisan_04.html"

# Earliest fiscal year to include in backfill (sample data starts FY2022_03)
MIN_FY = 2022

_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


# ---------------------------------------------------------------------------
# Period helpers
# ---------------------------------------------------------------------------

def _period_from_filename(fname):
    """
    Map PDF filename to calendar-quarter period string.

    FY quarter → calendar quarter:
      _YYYY_01 → YYYY-Q2  (Apr-Jun)
      _YYYY_02 → YYYY-Q3  (Jul-Sep)
      _YYYY_03 → YYYY-Q4  (Oct-Dec)
    Annual FY_YYYY → (YYYY+1)-Q1  (Jan-Mar of next year)
    """
    m = re.search(r'_(\d{4})_0([123])\.pdf$', fname, re.I)
    if m:
        fy, q = int(m.group(1)), int(m.group(2))
        if fy < MIN_FY:
            return None
        return f"{fy}-Q{q + 1}"
    # Annual: kounen_YYYY.pdf or chokikyosai_YYYY.pdf
    m = re.search(r'(?:kounen|chokikyosai)_(\d{4})\.pdf$', fname, re.I)
    if m:
        fy = int(m.group(1))
        if fy < MIN_FY:
            return None
        return f"{fy + 1}-Q1"
    return None


def _is_welfare(fname):
    # Match any "kounen...umitate" quarterly variant or annual "gaikyo_kounen"
    return bool(re.search(r'kounen\w*umitate|gaikyo_kounen', fname, re.I))


def _is_transitional(fname):
    # Match any "chouki/choki...umitate" quarterly variant or annual transitional
    return bool(re.search(r'chouk?i\w*umitate|gaikyo_keikatekichoki|gaikyo_chokikyosai', fname, re.I))


# ---------------------------------------------------------------------------
# Link collection
# ---------------------------------------------------------------------------

def _collect_pdf_links(*page_urls):
    """
    Scrape PDF links from each page and return:
      {period: {"welfare": url, "transitional": url}}
    """
    links: dict = {}
    for page_url in page_urls:
        r = requests.get(page_url, headers=_HEADERS, timeout=30)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        for a in soup.find_all("a", href=True):
            href: str = a["href"]
            if not href.lower().endswith(".pdf"):
                continue
            fname = href.split("/")[-1].lower()
            if "hoyumeigara" in fname:
                continue  # skip holdings PDFs
            period = _period_from_filename(fname)
            if period is None:
                continue
            full_url = (BASE_URL + href) if href.startswith("/") else href
            if _is_welfare(fname):
                links.setdefault(period, {})["welfare"] = full_url
            elif _is_transitional(fname):
                links.setdefault(period, {})["transitional"] = full_url
    return links


# ---------------------------------------------------------------------------
# PDF parsing
# ---------------------------------------------------------------------------

def _words_to_numbers(words):
    """
    Reconstruct floating-point numbers from character-level pdfplumber word
    objects. Adjacent characters (gap < 7 px) are merged into one token;
    wider gaps start a new number. △ prefix means negative.
    """
    sorted_words = sorted(words, key=lambda w: w["x0"])
    tokens = []
    current = ""
    last_x1 = None
    for w in sorted_words:
        if last_x1 is not None and (w["x0"] - last_x1) > 6:
            if current:
                tokens.append(current)
            current = ""
        current += w["text"]
        last_x1 = w["x1"]
    if current:
        tokens.append(current)

    numbers = []
    for tok in tokens:
        is_neg = "△" in tok
        clean = re.sub(r"[△,\s]", "", tok)
        try:
            v = float(clean)
            numbers.append(-v if is_neg else v)
        except ValueError:
            pass
    return numbers


def _extract_asset_table(pdf):
    """
    Locate section 5 '運用資産額の状況' in the PDF and extract the last-period
    時価 (market value) for each asset class.

    The table has columns: 前年度末, Q1末, Q2末, Q3末 [Q4末 for annual].
    Each column contains a triplet (簿価, 時価, 評価損益).
    We always take the LAST triplet's 時価, which is the current period's value.

    Returns:
      {"db": float, "de": float, "fb": float, "fe": float, "total": float}
      (all values in 億円) or None if not found.
    """
    label_map = {
        "国内債券": "db",
        "国内株式": "de",
        "外国債券": "fb",
        "外国株式": "fe",
        "合計":    "total",
        "合 計":   "total",
    }

    for page in pdf.pages:
        txt = page.extract_text() or ""
        if "運用資産額の状況" not in txt:
            continue
        # Skip the '参考' reference section (section 9 in transitional PDFs)
        if "参考" in txt[:120]:
            continue

        words = page.extract_words(x_tolerance=3, y_tolerance=3)
        y_groups: dict = {}
        for w in words:
            y_key = round(w["top"] / 5) * 5
            y_groups.setdefault(y_key, []).append(w)

        values: dict = {}
        y_keys = sorted(y_groups.keys())

        for idx, y in enumerate(y_keys):
            row_words = sorted(y_groups[y], key=lambda w: w["x0"])
            row_text = "".join(w["text"] for w in row_words).replace(" ", "")

            label = None
            for jp, code in label_map.items():
                if jp.replace(" ", "") in row_text:
                    label = code
                    break
            if label is None:
                continue

            # Extract numbers from this row; if none, try the next y-group
            num_words = [w for w in row_words
                         if any(c.isdigit() or c in ",△" for c in w["text"])]
            nums = _words_to_numbers(num_words)
            if not nums and idx + 1 < len(y_keys):
                next_words = sorted(y_groups[y_keys[idx + 1]], key=lambda w: w["x0"])
                num_words2 = [w for w in next_words
                              if any(c.isdigit() or c in ",△" for c in w["text"])]
                nums = _words_to_numbers(num_words2)

            if len(nums) < 3:
                continue

            # Each triplet = (簿価, 時価, 評価損益); take last triplet's 時価
            triplets = [nums[i: i + 3] for i in range(0, len(nums) - 2, 3)]
            if triplets:
                values[label] = abs(triplets[-1][1])

        if "total" in values and len(values) >= 5:
            return values

    return None


def _parse_pdf(pdf_path):
    """
    Extract total assets (10億円 units) and allocation percentages from PDF.

    Returns:
      {"total": float, "db": float, "de": float, "fb": float, "fe": float}
      or None on failure.
    """
    with pdfplumber.open(pdf_path) as pdf:
        vals = _extract_asset_table(pdf)
    if vals is None:
        return None

    total_oku = vals["total"]
    if total_oku == 0:
        return None

    db, de = vals.get("db", 0.0), vals.get("de", 0.0)
    fb, fe = vals.get("fb", 0.0), vals.get("fe", 0.0)

    return {
        "total": round(total_oku / 10, 1),
        "db":    round(db / total_oku * 100, 1),
        "de":    round(de / total_oku * 100, 1),
        "fb":    round(fb / total_oku * 100, 1),
        "fe":    round(fe / total_oku * 100, 1),
    }


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def fetch_data(downloads_dir="downloads", backfill=False):
    """
    Collect PDF links, download PDFs, parse asset data, and return a DataFrame.

    backfill=False (default): only downloads the single latest period.
    backfill=True:            downloads all periods from FY2022 onwards,
                              including backnumber pages.

    Returned DataFrame columns:
      period | w_total | w_db | w_de | w_fb | w_fe | t_total | t_db | t_de | t_fb | t_fe
    """
    import pandas as pd

    os.makedirs(downloads_dir, exist_ok=True)

    pages = [MAIN_PAGE]
    if backfill:
        pages.append(BACKNUMBERS_PAGE)

    print("Collecting PDF links...")
    links = _collect_pdf_links(*pages)
    print(f"  Found periods: {sorted(links.keys())}")

    if not backfill and links:
        # Exclude annual-derived periods (Q1) so we pick the latest quarterly period
        quarterly = {p: v for p, v in links.items() if not p.endswith("-Q1")}
        pool = quarterly if quarterly else links
        latest = max(pool.keys())
        links = {latest: links[latest]}
        print(f"  Latest-only mode: {latest}")

    rows = []
    for period in sorted(links.keys()):
        pdfs = links[period]
        row: dict = {"period": period}

        for kind in ("welfare", "transitional"):
            url = pdfs.get(kind)
            if not url:
                print(f"  [{period}] No {kind} PDF found, skipping")
                continue

            fname = url.split("/")[-1]
            local_path = os.path.join(downloads_dir, fname)

            if not os.path.exists(local_path):
                print(f"  Downloading {fname}...")
                resp = requests.get(url, headers=_HEADERS, timeout=60)
                resp.raise_for_status()
                with open(local_path, "wb") as f:
                    f.write(resp.content)
            else:
                print(f"  Using cached {fname}")

            data = _parse_pdf(local_path)
            if data is None:
                print(f"  WARNING: Could not parse {fname}")
                continue

            prefix = "w_" if kind == "welfare" else "t_"
            for k, v in data.items():
                row[prefix + k] = v

        if len(row) > 1:
            rows.append(row)

    df = pd.DataFrame(rows)
    return df
