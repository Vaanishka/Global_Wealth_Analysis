
import pandas as pd

from pathlib import Path
from urllib.parse import urlparse, unquote

# ---------------------------------
# 1. PROJECT PATHS
# ---------------------------------

BASE_DIR = Path(__file__).resolve().parents[1]

RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"

SOURCE_DIR = RAW_DIR / "luxury_sources"

# ---------------------------------
# 2. LOAD DATA
# ---------------------------------

country_df = pd.read_csv(
    PROCESSED_DIR / "country_year.csv"
)

tariff_df = pd.read_csv(
    SOURCE_DIR / "luxury_tariffs_hs6.csv",
    dtype={"product_code": str}
)

imports_df = pd.read_csv(
    SOURCE_DIR / "luxury_imports_raw.csv",
    dtype={"product_code": str}
)

# ---------------------------------
# 3. WORLD BANK MISSING VALUES
# ---------------------------------

print("=" * 65)
print("1. COUNTRY-WISE MISSING VALUES")
print("=" * 65)

features = [
    "gdp_growth",
    "gini_index",
    "tourism_receipts_usd",
    "air_passengers_carried"
]

missing = (
    country_df
    .groupby("iso3")[features]
    .agg(lambda x: x.isna().sum())
)

print(missing.to_string())

# ---------------------------------
# 4. TARIFF SOURCE URL CHECK
# ---------------------------------

print("\n" + "=" * 65)
print("2. TARIFF REPORTER SOURCE CHECK")
print("=" * 65)

for iso3 in ["GBR", "FRA", "ITA"]:

    print(f"\nCOUNTRY: {iso3}")

    subset = tariff_df[
        tariff_df["iso3"] == iso3
    ]

    for year, group in subset.groupby("year"):

        urls = group["source_url"].dropna().unique()

        print(f"\nYear: {year}")

        for url in urls[:2]:
            print(unquote(str(url)))

# ---------------------------------
# 5. TARIFF HS VERSION CHECK
# ---------------------------------

print("\n" + "=" * 65)
print("3. TARIFF HS VERSION CHECK")
print("=" * 65)

versions = (
    tariff_df
    .groupby(["iso3", "year"])["hs_version"]
    .nunique()
)

multiple_versions = versions[versions > 1]

print(
    "Country-years with multiple HS versions:",
    len(multiple_versions)
)

if not multiple_versions.empty:
    print(multiple_versions.to_string())

# ---------------------------------
# 6. TARIFF CHAPTER COVERAGE
# ---------------------------------

print("\n" + "=" * 65)
print("4. TARIFF CHAPTER COVERAGE")
print("=" * 65)

tariff_df["hs2"] = (
    tariff_df["product_code"]
    .str.zfill(6)
    .str[:2]
)

expected_chapters = {
    "33", "42", "61", "62", "64", "71", "91"
}

print(
    "Unexpected chapters:",
    sorted(
        set(tariff_df["hs2"]) - expected_chapters
    )
)

coverage = (
    tariff_df
    .groupby(["iso3", "year"])["hs2"]
    .nunique()
    .unstack()
    .reindex(
        index=sorted(country_df["iso3"].unique()),
        columns=range(2010, 2025)
    )
)

print(coverage.to_string())

# ---------------------------------
# 7. TARIFF REGIME VALIDATION
# ---------------------------------

print("\n" + "=" * 65)
print("5. TARIFF REGIMES AND PARTNERS")
print("=" * 65)

print(tariff_df["tariff_regime"].value_counts())
print(tariff_df["partner_iso3"].value_counts())

print("\nNegative tariff values:")

print(
    (tariff_df["applied_tariff_pct"] < 0).sum()
)

# ---------------------------------
# 8. IMPORT COVERAGE
# ---------------------------------

print("\n" + "=" * 65)
print("6. IMPORT CHAPTER COVERAGE")
print("=" * 65)

import_coverage = (
    imports_df
    .groupby(["iso3", "year"])["product_code"]
    .nunique()
    .unstack()
    .reindex(
        index=sorted(country_df["iso3"].unique()),
        columns=range(2010, 2025)
    )
)

print(import_coverage.to_string())

print("\nNegative import values:")

print(
    (imports_df["import_value_usd"] < 0).sum()
)

# ---------------------------------
# 9. HS CLASSIFICATION COMPARISON
# ---------------------------------

print("\n" + "=" * 65)
print("7. IMPORT AND TARIFF HS COMPARISON")
print("=" * 65)

import_versions = (
    imports_df
    .groupby(["iso3", "year"])["hs_version"]
    .agg(lambda x: ",".join(sorted(set(x))))
    .rename("import_hs_version")
)

tariff_versions = (
    tariff_df
    .groupby(["iso3", "year"])["hs_version"]
    .agg(lambda x: ",".join(sorted(set(x))))
    .rename("tariff_hs_version")
)

comparison = pd.concat(
    [import_versions, tariff_versions],
    axis=1
).dropna()

mismatch = comparison[
    comparison["import_hs_version"]
    != comparison["tariff_hs_version"]
]

print(
    "Country-years with different HS versions:",
    len(mismatch)
)

if not mismatch.empty:
    print(mismatch.to_string())

print("\nIntegration readiness check completed.")
print("No API requests were made.")
print("No existing files were modified.")
