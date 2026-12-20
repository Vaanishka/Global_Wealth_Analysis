
import pandas as pd
from pathlib import Path

# ---------------------------------
# 1. PROJECT FILE
# ---------------------------------

FILE = Path(
    "data/raw/luxury_sources/luxury_tariffs_hs6.csv"
)

START_YEAR = 2010
END_YEAR = 2023

countries = {
    "IND": "356",
    "ARE": "784",
    "SAU": "682",
    "JPN": "392",
    "SGP": "702",
    "KOR": "410",
    "THA": "764",
    "IDN": "360",
    "MEX": "484",
    "GBR": None,
    "FRA": "250",
    "ITA": "380",
    "CHE": "756",
    "USA": "840"
}

expected_columns = [
    "iso3",
    "country",
    "year",
    "hs_version",
    "product_code",
    "product_description",
    "tariff_regime",
    "partner_iso3",
    "applied_tariff_pct",
    "source",
    "source_url",
    "retrieval_date"
]

# ---------------------------------
# 2. LOAD DATA
# ---------------------------------

print("=" * 65)
print("LUXURY TARIFF DATA VALIDATION")
print("=" * 65)

if not FILE.exists():
    raise FileNotFoundError(FILE)

df = pd.read_csv(
    FILE,
    dtype={"product_code": str}
)

print("\nTOTAL OBSERVATIONS:", len(df))

# ---------------------------------
# 3. SCHEMA VALIDATION
# ---------------------------------

print("\n1. COLUMN VALIDATION")

print("Actual columns:", df.columns.tolist())

missing_columns = [
    col for col in expected_columns
    if col not in df.columns
]

extra_columns = [
    col for col in df.columns
    if col not in expected_columns
]

print("Missing columns:", missing_columns)
print("Extra columns:", extra_columns)

# ---------------------------------
# 4. COUNTRY COVERAGE
# ---------------------------------

print("\n2. COUNTRY COVERAGE")

print(
    df.groupby("iso3")["year"]
    .agg(["min", "max", "nunique", "count"])
    .to_string()
)

# ---------------------------------
# 5. MISSING COUNTRY-YEARS
# ---------------------------------

print("\n3. MISSING COUNTRY-YEARS")

expected_years = set(
    range(START_YEAR, END_YEAR + 1)
)

missing_country_years = {}

for iso3 in countries:

    actual_years = set(
        df.loc[
            df["iso3"] == iso3,
            "year"
        ].dropna().astype(int)
    )

    missing = sorted(
        expected_years - actual_years
    )

    if missing:
        missing_country_years[iso3] = missing

print(missing_country_years)

# ---------------------------------
# 6. DUPLICATE VALIDATION
# ---------------------------------

print("\n4. DUPLICATE VALIDATION")

keys = [
    "iso3",
    "year",
    "hs_version",
    "product_code",
    "tariff_regime",
    "partner_iso3"
]

duplicates = df.duplicated(
    subset=keys,
    keep=False
)

print("Duplicate rows:", duplicates.sum())

if duplicates.any():
    print(df.loc[duplicates, keys].head(20).to_string(index=False))

# ---------------------------------
# 7. REPORTER CODE VALIDATION
# ---------------------------------

print("\n5. REPORTER CODE VALIDATION")

df["reporter"] = df["source_url"].str.extract(
    r"/reporter/(\d+)/"
)[0]

reporter_summary = (
    df.groupby(["iso3", "reporter"])
    .size()
    .reset_index(name="observations")
)

print(reporter_summary.to_string(index=False))

print("\nFrance reporter codes:")
print(
    sorted(
        df.loc[df["iso3"] == "FRA", "reporter"]
        .dropna().unique()
    )
)

print("\nItaly reporter codes:")
print(
    sorted(
        df.loc[df["iso3"] == "ITA", "reporter"]
        .dropna().unique()
    )
)

print("\nUK reporter codes by year:")

print(
    df[df["iso3"] == "GBR"]
    .groupby(["year", "reporter"])
    .size()
    .to_string()
)

# ---------------------------------
# 8. HS VERSION VALIDATION
# ---------------------------------

print("\n6. HS VERSION DISTRIBUTION")

print(
    df.groupby(["year", "hs_version"])
    .size()
    .to_string()
)

print("\nUnique HS versions:")
print(sorted(df["hs_version"].dropna().unique()))

# ---------------------------------
# 9. LUXURY PRODUCT CHAPTERS
# ---------------------------------

print("\n7. PRODUCT CHAPTER VALIDATION")

df["product_code"] = (
    df["product_code"].astype(str).str.strip()
)

df["hs_chapter"] = df["product_code"].str[:2]

expected_chapters = {
    "42", "61", "62", "64", "71", "91", "33"
}

actual_chapters = set(
    df["hs_chapter"].dropna().unique()
)

print("Expected chapters:", sorted(expected_chapters))
print("Actual chapters:", sorted(actual_chapters))

print(
    "Unexpected chapters:",
    sorted(actual_chapters - expected_chapters)
)

print("\nObservations by HS chapter:")
print(
    df["hs_chapter"].value_counts().sort_index().to_string()
)

# ---------------------------------
# 10. TARIFF VALUE VALIDATION
# ---------------------------------

print("\n8. TARIFF VALUE VALIDATION")

df["applied_tariff_pct"] = pd.to_numeric(
    df["applied_tariff_pct"],
    errors="coerce"
)

print(
    df["applied_tariff_pct"]
    .describe()
    .to_string()
)

print(
    "Missing tariff values:",
    df["applied_tariff_pct"].isna().sum()
)

print(
    "Negative tariff values:",
    (df["applied_tariff_pct"] < 0).sum()
)

# ---------------------------------
# 11. REGIME AND SOURCE VALIDATION
# ---------------------------------

print("\n9. TARIFF REGIMES")

print(
    df["tariff_regime"]
    .value_counts(dropna=False)
    .to_string()
)

print("\n10. PARTNER CODES")

print(
    df["partner_iso3"]
    .value_counts(dropna=False)
    .head(15)
    .to_string()
)

print("\n11. DATA SOURCES")

print(
    df["source"]
    .value_counts(dropna=False)
    .to_string()
)

# ---------------------------------
# 12. MISSING VALUES
# ---------------------------------

print("\n12. MISSING VALUES BY COLUMN")

print(
    df[expected_columns]
    .isna()
    .sum()
    .to_string()
)

# ---------------------------------
# 13. FINAL SUMMARY
# ---------------------------------

print("\n" + "=" * 65)
print("VALIDATION SUMMARY")
print("=" * 65)

print("Total observations:", len(df))
print("Countries:", df["iso3"].nunique())
print("Year range:", df["year"].min(), "-", df["year"].max())
print("Duplicate rows:", duplicates.sum())
print("Missing country-years:", missing_country_years)

print("\nVALIDATION FINISHED")
print("Original CSV was not modified.")
