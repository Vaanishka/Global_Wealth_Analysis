
import pandas as pd
from pathlib import Path
from datetime import datetime
import shutil

# ---------------------------------
# 1. PROJECT PATHS
# ---------------------------------

BASE_DIR = Path(__file__).resolve().parents[1]

RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"

RAW_FILE = RAW_DIR / "worldbank_raw_long.csv"
PROCESSED_FILE = PROCESSED_DIR / "country_year.csv"

START_YEAR = 2010
END_YEAR = 2024

# ---------------------------------
# 2. COUNTRIES
# ---------------------------------

countries = {
    "IND": "India",
    "ARE": "United Arab Emirates",
    "SAU": "Saudi Arabia",
    "JPN": "Japan",
    "SGP": "Singapore",
    "KOR": "South Korea",
    "THA": "Thailand",
    "IDN": "Indonesia",
    "MEX": "Mexico",
    "GBR": "United Kingdom",
    "FRA": "France",
    "ITA": "Italy",
    "CHE": "Switzerland",
    "USA": "United States"
}

# ---------------------------------
# 3. INDICATORS
# ---------------------------------

indicators = {
    "NY.GDP.PCAP.PP.KD": "gdp_per_capita_ppp",
    "NY.GDP.MKTP.KD.ZG": "gdp_growth",
    "SI.POV.GINI": "gini_index",
    "BX.KLT.DINV.WD.GD.ZS": "fdi_net_inflows_pct_gdp",
    "SM.POP.NETM": "net_migration",
    "ST.INT.RCPT.CD": "tourism_receipts_usd",
    "IS.AIR.PSGR": "air_passengers_carried"
}

indicator_order = list(indicators.values())

# ---------------------------------
# 4. CHECK FILES
# ---------------------------------

if not RAW_FILE.exists():
    raise FileNotFoundError(f"Raw file not found: {RAW_FILE}")

if not PROCESSED_FILE.exists():
    raise FileNotFoundError(
        f"Processed file not found: {PROCESSED_FILE}"
    )

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

print("Loading raw data...")

raw_df = pd.read_csv(RAW_FILE)

required_columns = [
    "iso3",
    "country",
    "year",
    "indicator_code",
    "indicator_name",
    "value"
]

missing_columns = [
    col for col in required_columns
    if col not in raw_df.columns
]

if missing_columns:
    raise ValueError(
        f"Missing columns in raw file: {missing_columns}"
    )

# ---------------------------------
# 5. DATA TYPE CLEANING
# ---------------------------------

raw_df["year"] = pd.to_numeric(
    raw_df["year"], errors="coerce"
)

raw_df["value"] = pd.to_numeric(
    raw_df["value"], errors="coerce"
)

raw_df = raw_df.dropna(
    subset=["iso3", "year", "indicator_name"]
).copy()

raw_df["year"] = raw_df["year"].astype(int)

# Keep only the required countries and years.
raw_df = raw_df[
    raw_df["iso3"].isin(countries.keys())
    & raw_df["year"].between(START_YEAR, END_YEAR)
].copy()

# ---------------------------------
# 6. REMOVE UNWANTED INDICATOR
# ---------------------------------

# Do not modify the raw CSV on disk.
# Exclude price_level_ratio only from the
# processed dataset.

raw_df = raw_df[
    raw_df["indicator_name"] != "price_level_ratio"
].copy()

# Keep only the seven selected indicators.
raw_df = raw_df[
    raw_df["indicator_name"].isin(indicator_order)
].copy()

# ---------------------------------
# 7. CHECK DUPLICATES
# ---------------------------------

duplicate_mask = raw_df.duplicated(
    subset=["iso3", "year", "indicator_name"],
    keep=False
)

if duplicate_mask.any():
    print("\nDuplicate records found:")
    print(
        raw_df.loc[
            duplicate_mask,
            ["iso3", "year", "indicator_name"]
        ].sort_values(
            ["iso3", "year", "indicator_name"]
        )
    )

    raise ValueError(
        "Duplicates detected. No processed file was replaced."
    )

print("Duplicate check passed.")

# ---------------------------------
# 8. CHECK INDICATOR AVAILABILITY
# ---------------------------------

available_indicators = set(raw_df["indicator_name"])

missing_indicators = (
    set(indicator_order) - available_indicators
)

if missing_indicators:
    raise ValueError(
        f"Indicators missing from raw data: {missing_indicators}"
    )

# ---------------------------------
# 9. CREATE COMPLETE COUNTRY-YEAR GRID
# ---------------------------------

base = pd.MultiIndex.from_product(
    [
        list(countries.keys()),
        range(START_YEAR, END_YEAR + 1)
    ],
    names=["iso3", "year"]
).to_frame(index=False)

base["country"] = base["iso3"].map(countries)

# ---------------------------------
# 10. PIVOT RAW DATA
# ---------------------------------

wide = raw_df.pivot(
    index=["iso3", "year"],
    columns="indicator_name",
    values="value"
)

wide = wide.reindex(columns=indicator_order)

wide = wide.reset_index()

# ---------------------------------
# 11. MERGE INTO FINAL DATASET
# ---------------------------------

country_year = base.merge(
    wide,
    on=["iso3", "year"],
    how="left",
    validate="one_to_one"
)

country_year = country_year[
    ["iso3", "country", "year"] + indicator_order
]

country_year = country_year.sort_values(
    ["iso3", "year"]
).reset_index(drop=True)

# ---------------------------------
# 12. VALIDATION
# ---------------------------------

expected_rows = (
    len(countries) * (END_YEAR - START_YEAR + 1)
)

if len(country_year) != expected_rows:
    raise ValueError(
        f"Expected {expected_rows} rows, "
        f"found {len(country_year)}."
    )

if country_year.duplicated(
    subset=["iso3", "year"]
).any():
    raise ValueError("Duplicate country-year rows found.")

if country_year[indicator_order].notna().sum().sum() == 0:
    raise ValueError("No indicator values found.")

print("\nDATA QUALITY REPORT")
print("-----------------------------")

print("Total rows:", len(country_year))
print("Total countries:", country_year["iso3"].nunique())
print("Year range:", START_YEAR, "-", END_YEAR)

print("\nIndicator availability:")

for indicator in indicator_order:
    available = country_year[indicator].notna().sum()
    missing = country_year[indicator].isna().sum()

    print(
        f"{indicator}: "
        f"{available} available, "
        f"{missing} missing"
    )

# ---------------------------------
# 13. CREATE MISSING DATA REPORT
# ---------------------------------

missing_report = pd.DataFrame({
    "indicator": indicator_order,
    "expected_records": len(country_year),
    "available_values": [
        country_year[col].notna().sum()
        for col in indicator_order
    ],
    "missing_values": [
        country_year[col].isna().sum()
        for col in indicator_order
    ]
})

MISSING_REPORT_FILE = (
    PROCESSED_DIR / "country_year_missing_report.csv"
)

# ---------------------------------
# 14. BACKUP EXISTING PROCESSED FILE
# ---------------------------------

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

BACKUP_FILE = PROCESSED_DIR / (
    f"country_year_backup_{timestamp}.csv"
)

shutil.copy2(PROCESSED_FILE, BACKUP_FILE)

print("\nBackup created:", BACKUP_FILE.name)

# ---------------------------------
# 15. SAVE TEMPORARY FILES
# ---------------------------------

TEMP_FILE = PROCESSED_DIR / "country_year_temp.csv"
TEMP_REPORT = PROCESSED_DIR / "country_year_missing_report_temp.csv"

country_year.to_csv(TEMP_FILE, index=False)
missing_report.to_csv(TEMP_REPORT, index=False)

# Read back and verify saved file.
check_df = pd.read_csv(TEMP_FILE)

if len(check_df) != expected_rows:
    raise ValueError("Saved CSV row count verification failed.")

if list(check_df.columns) != list(country_year.columns):
    raise ValueError("Saved CSV column verification failed.")

if check_df.duplicated(["iso3", "year"]).any():
    raise ValueError("Saved CSV contains duplicate country-year rows.")

# ---------------------------------
# 16. REPLACE PROCESSED FILE
# ---------------------------------

TEMP_FILE.replace(PROCESSED_FILE)
TEMP_REPORT.replace(MISSING_REPORT_FILE)

print("\nFINALISATION SUCCESSFUL")
print("-----------------------------")
print("Updated:", PROCESSED_FILE)
print("Missing report:", MISSING_REPORT_FILE)
print("Backup preserved:", BACKUP_FILE.name)
print("Raw data was not modified.")

print("\nFinal columns:")
print(list(country_year.columns))
