
import pandas as pd

FILE = "data/raw/luxury_sources/corporate_tax_raw.csv"

df = pd.read_csv(FILE)

print("=" * 65)
print("CORPORATE TAX DATA VALIDATION")
print("=" * 65)

# 1. Country-year coverage
print("\n1. COUNTRY-YEAR COVERAGE")

coverage = df.groupby("iso3").agg(
    min_year=("year", "min"),
    max_year=("year", "max"),
    unique_years=("year", "nunique"),
    observations=("year", "count")
)

print(coverage.to_string())

# 2. Missing country-year combinations
print("\n2. MISSING COUNTRY-YEARS")

expected_years = set(range(2010, 2025))
missing = {}

for iso3 in sorted(df["iso3"].unique()):
    actual_years = set(
        df.loc[df["iso3"] == iso3, "year"].astype(int)
    )
    missing[iso3] = sorted(expected_years - actual_years)

print(missing)

# 3. Duplicate country-year records
print("\n3. DUPLICATES")

duplicates = df.duplicated(
    subset=["iso3", "year"],
    keep=False
)

print("Duplicate rows:", duplicates.sum())

if duplicates.any():
    print(df.loc[duplicates].to_string(index=False))

# 4. Tax rate range
print("\n4. TAX RATE STATISTICS")

print(
    df["corporate_tax_rate_pct"].describe().to_string()
)

# 5. Tax rate changes
print("\n5. TAX RATE CHANGES")

for country in ["IND", "ARE", "SGP", "USA", "GBR", "FRA"]:
    print(f"\n{country}")

    print(
        df[df["iso3"] == country][
            ["year", "corporate_tax_rate_pct"]
        ].sort_values("year").to_string(index=False)
    )

# 6. Rate types and sources
print("\n6. RATE TYPES")
print(df["rate_type"].value_counts().to_string())

print("\n7. SOURCES")
print(df["source"].value_counts().to_string())

print("\nVALIDATION FINISHED")
