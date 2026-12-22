
import pandas as pd
from pathlib import Path
from datetime import date

# ---------------------------------
# 1. PROJECT PATHS
# ---------------------------------

BASE_DIR = Path(__file__).resolve().parents[1]

RAW_DIR = BASE_DIR / "data" / "raw"
REFERENCE_DIR = BASE_DIR / "data" / "reference"

SOURCE_DIR = RAW_DIR / "luxury_sources"
SOURCE_DIR.mkdir(parents=True, exist_ok=True)

CITY_FILE = REFERENCE_DIR / "city_dim.csv"

OUTPUT_FILE = SOURCE_DIR / "prime_residential_raw.csv"

# ---------------------------------
# 2. LOAD CITY REFERENCE
# ---------------------------------

city_dim = pd.read_csv(CITY_FILE)

required_columns = [
    "city_id",
    "city_name",
    "iso3"
]

if not set(required_columns).issubset(city_dim.columns):
    raise ValueError("Unexpected city_dim.csv schema.")

if city_dim["city_name"].duplicated().any():
    raise ValueError("Duplicate city names in city_dim.csv.")

# ---------------------------------
# 3. KNIGHT FRANK DATA
# ---------------------------------

piri_2025 = {
    "Seoul": 18.4,
    "Dubai": 16.9,
    "Riyadh": 16.0,
    "Tokyo": 12.1,
    "Jeddah": 9.6,
    "Mexico City": 8.9,
    "Delhi": 6.7,
    "Mumbai": 6.1,
    "Zurich": 4.4,
    "Bengaluru": 4.1,
    "Singapore": 3.6,
    "Milan": 3.5,
    "Bangkok": 1.4,
    "Paris": 0.8,
    "Jakarta": 0.5,
    "New York": -0.3,
    "London": -1.0
}

piri_2026 = {
    "Tokyo": 58.5,
    "Dubai": 25.1,
    "Seoul": 14.7,
    "Mexico City": 9.4,
    "Bengaluru": 9.4,
    "Mumbai": 8.7,
    "Singapore": 7.9,
    "Jeddah": 7.2,
    "Delhi": 6.9,
    "Bangkok": 6.3,
    "Riyadh": 3.5,
    "Paris": 1.3,
    "Jakarta": 0.8,
    "New York": 0.8,
    "Milan": 0.4,
    "London": -4.7
}

reports = {
    2025: piri_2025,
    2026: piri_2026
}

# ---------------------------------
# 4. CREATE RECORDS
# ---------------------------------

records = []

for report_year, values in reports.items():

    for city, growth in values.items():

        records.append({
            "city": city,
            "report_year": report_year,
            "year": pd.NA,
            "prime_residential_price_growth_pct": growth,
            "source": "Knight Frank - PIRI",
            "source_url": "https://www.knightfrank.com/wealthreport",
            "retrieval_date": date.today().isoformat(),
            "observation_period_verified": False
        })

df = pd.DataFrame(records)

# ---------------------------------
# 5. MERGE CITY IDENTIFIERS
# ---------------------------------

city_reference = city_dim[
    ["city_id", "city_name", "iso3"]
].rename(columns={"city_name": "city"})

df = df.merge(
    city_reference,
    on="city",
    how="left",
    validate="many_to_one"
)

if df["city_id"].isna().any():
    unmatched = df.loc[df["city_id"].isna(), "city"]
    raise ValueError(
        f"Unmatched cities: {unmatched.tolist()}"
    )

# ---------------------------------
# 6. FINAL COLUMN ORDER
# ---------------------------------

df = df[
    [
        "city_id",
        "city",
        "iso3",
        "year",
        "report_year",
        "prime_residential_price_growth_pct",
        "source",
        "source_url",
        "retrieval_date",
        "observation_period_verified"
    ]
]

df = df.sort_values(
    ["report_year", "city_id"]
).reset_index(drop=True)

# ---------------------------------
# 7. VALIDATION
# ---------------------------------

assert len(df) == 33, "Unexpected record count."

assert not df.duplicated(
    ["city_id", "report_year"]
).any(), "Duplicate city-report records."

assert df["prime_residential_price_growth_pct"].notna().all()

# ---------------------------------
# 8. SAVE DATASET
# ---------------------------------

if OUTPUT_FILE.exists():
    raise FileExistsError(
        f"Output already exists: {OUTPUT_FILE}"
    )

df.to_csv(OUTPUT_FILE, index=False)

# ---------------------------------
# 9. SUMMARY
# ---------------------------------

print("=" * 65)
print("PRIME RESIDENTIAL PROPERTY DATA IMPORT")
print("=" * 65)

print("\nTotal observations:", len(df))

print("\nObservations by report year:")
print(df.groupby("report_year").size())

print("\nUnique cities:", df["city_id"].nunique())

missing_cities = sorted(
    set(city_dim["city_name"]) - set(df["city"])
)

print("\nCities without observations:")
print(missing_cities)

print("\nDuplicate records:")
print(df.duplicated(["city_id", "report_year"]).sum())

print("\nOutput file:")
print(OUTPUT_FILE)

print("\nImport completed.")
print("Observation periods require verification.")
print("Existing analytical datasets were not modified.")
