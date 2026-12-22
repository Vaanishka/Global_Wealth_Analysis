
import pandas as pd
import numpy as np

from pathlib import Path
from urllib.parse import unquote

# ---------------------------------
# 1. PROJECT PATHS
# ---------------------------------

BASE_DIR = Path(__file__).resolve().parents[1]

RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
REFERENCE_DIR = BASE_DIR / "data" / "reference"

SOURCE_DIR = RAW_DIR / "luxury_sources"

# ---------------------------------
# 2. HS CHAPTER MAPPING
# ---------------------------------

HS_CHAPTERS = {
    "33": "Perfumes, cosmetics and toiletries",
    "42": "Leather articles and travel goods",
    "61": "Knitted apparel",
    "62": "Non-knitted apparel",
    "64": "Footwear",
    "71": "Precious metals, gemstones and jewellery",
    "91": "Clocks and watches"
}

COUNTRY_KEYS = ["iso3", "year"]

CATEGORY_KEYS = [
    "iso3",
    "year",
    "product_code"
]

# ---------------------------------
# 3. LOAD EXISTING DATASETS
# ---------------------------------

print("=" * 65)
print("GLOBAL WEALTH DATA INTEGRATION")
print("=" * 65)

country_df = pd.read_csv(
    PROCESSED_DIR / "country_year.csv"
)

tax_df = pd.read_csv(
    SOURCE_DIR / "corporate_tax_raw.csv"
)

tariff_df = pd.read_csv(
    SOURCE_DIR / "luxury_tariffs_hs6.csv",
    dtype={"product_code": str}
)

imports_df = pd.read_csv(
    SOURCE_DIR / "luxury_imports_raw.csv",
    dtype={"product_code": str}
)

city_df = pd.read_csv(
    REFERENCE_DIR / "city_dim.csv"
)

prime_df = pd.read_csv(
    SOURCE_DIR / "prime_residential_raw.csv"
)

print("\nAll source datasets loaded.")

# ---------------------------------
# 4. PRIMARY KEY VALIDATION
# ---------------------------------

def validate_keys(df, keys, name):

    if df[keys].isna().any(axis=1).any():

        raise ValueError(
            f"{name}: Missing primary keys."
        )

    if df.duplicated(keys).any():

        raise ValueError(
            f"{name}: Duplicate primary keys."
        )

    print(f"{name}: Primary keys valid.")


validate_keys(
    country_df,
    COUNTRY_KEYS,
    "Country data"
)

validate_keys(
    tax_df,
    COUNTRY_KEYS,
    "Corporate tax"
)

validate_keys(
    imports_df,
    CATEGORY_KEYS,
    "Luxury imports"
)

validate_keys(
    tariff_df,
    [
        "iso3",
        "year",
        "hs_version",
        "product_code",
        "tariff_regime",
        "partner_iso3"
    ],
    "Luxury tariffs"
)

validate_keys(
    city_df,
    ["city_id"],
    "City reference"
)

validate_keys(
    prime_df,
    ["city_id", "report_year"],
    "Prime residential"
)

# ---------------------------------
# 5. VALIDATE COUNTRY-YEAR COVERAGE
# ---------------------------------

expected_countries = {
    "ARE", "CHE", "FRA", "GBR",
    "IDN", "IND", "ITA", "JPN",
    "KOR", "MEX", "SAU", "SGP",
    "THA", "USA"
}

expected_country_keys = {
    (iso3, year)
    for iso3 in expected_countries
    for year in range(2010, 2025)
}

for name, df in [
    ("Country data", country_df),
    ("Corporate tax", tax_df)
]:

    actual_keys = set(
        df[COUNTRY_KEYS]
        .itertuples(index=False, name=None)
    )

    if actual_keys != expected_country_keys:

        raise ValueError(
            f"{name}: Unexpected country-year coverage."
        )

# ---------------------------------
# 6. PREPARE CORPORATE TAX
# ---------------------------------

if set(tax_df["rate_type"]) != {
    "combined_statutory"
}:

    raise ValueError(
        "Unexpected corporate tax rate type."
    )

tax_clean = tax_df[
    [
        "iso3",
        "year",
        "corporate_tax_rate_pct"
    ]
].copy()

country_base = country_df.merge(
    tax_clean,
    on=COUNTRY_KEYS,
    how="left",
    validate="one_to_one"
)

# ---------------------------------
# 7. PREPARE LUXURY IMPORTS
# ---------------------------------

imports_df["product_code"] = (
    imports_df["product_code"].str.zfill(2)
)

if not imports_df["product_code"].isin(
    HS_CHAPTERS
).all():

    raise ValueError(
        "Unexpected import product codes."
    )

if not imports_df["partner_iso3"].eq("WLD").all():

    raise ValueError(
        "Unexpected import partner."
    )

if (
    not np.isfinite(
        imports_df["import_value_usd"]
    ).all()
    or
    imports_df["import_value_usd"].lt(0).any()
):

    raise ValueError(
        "Invalid import values."
    )

imports_clean = imports_df[
    [
        "iso3",
        "year",
        "product_code",
        "import_value_usd",
        "hs_version"
    ]
].rename(
    columns={
        "hs_version": "import_hs_version"
    }
)

validate_keys(
    imports_clean,
    CATEGORY_KEYS,
    "Prepared imports"
)

# ---------------------------------
# 8. PREPARE LUXURY TARIFFS
# ---------------------------------

tariff_df["product_code"] = (
    tariff_df["product_code"].str.zfill(6)
)

if not tariff_df["product_code"].str.fullmatch(
    r"\d{6}"
).all():

    raise ValueError(
        "Invalid HS6 product codes."
    )

tariff_df["hs2"] = (
    tariff_df["product_code"].str[:2]
)

if not tariff_df["hs2"].isin(
    HS_CHAPTERS
).all():

    raise ValueError(
        "Unexpected tariff chapters."
    )

if not tariff_df["tariff_regime"].eq("MFN").all():

    raise ValueError(
        "Unexpected tariff regime."
    )

if not tariff_df["partner_iso3"].eq("WLD").all():

    raise ValueError(
        "Unexpected tariff partner."
    )

if (
    not np.isfinite(
        tariff_df["applied_tariff_pct"]
    ).all()
    or
    tariff_df["applied_tariff_pct"].lt(0).any()
):

    raise ValueError(
        "Invalid tariff values."
    )

# Prevent mixing multiple HS versions
# within a country-year.

version_counts = (
    tariff_df
    .groupby(COUNTRY_KEYS)["hs_version"]
    .nunique()
)

if version_counts.gt(1).any():

    raise ValueError(
        "Multiple tariff HS versions detected "
        "within a country-year."
    )

# ---------------------------------
# 9. TARIFF REPORTER PROVENANCE
# ---------------------------------

# Preserve reporter identifiers from
# WITS source URLs where available.

tariff_df["tariff_reporter_code"] = (
    tariff_df["source_url"]
    .map(lambda x: unquote(str(x)))
    .str.extract(
        r"(?i)(?:/reporter/|[?&]reporter(?:code)?=)(\d+)"
    )[0]
)

# Retain EU aggregate proxy information.
# Do not silently label it as national data.

tariff_df["tariff_reporting_scope"] = np.select(
    [
        tariff_df["tariff_reporter_code"].eq("918"),
        tariff_df["tariff_reporter_code"].notna()
    ],
    [
        "EU aggregate",
        "Reporter code identified"
    ],
    default="Reporter code unverified"
)

print("\nTariff reporting scope:")

print(
    tariff_df["tariff_reporting_scope"]
    .value_counts()
)

# ---------------------------------
# 10. AGGREGATE HS6 TARIFFS TO HS2
# ---------------------------------

tariff_category = (
    tariff_df
    .groupby(
        ["iso3", "year", "hs2"],
        as_index=False
    )
    .agg(
        mean_tariff_pct=(
            "applied_tariff_pct",
            "mean"
        ),
        median_tariff_pct=(
            "applied_tariff_pct",
            "median"
        ),
        tariff_product_count=(
            "product_code",
            "nunique"
        ),
        tariff_hs_version=(
            "hs_version",
            "first"
        ),
        tariff_reporter_code=(
            "tariff_reporter_code",
            lambda x: ",".join(
                sorted(set(x.dropna()))
            ) or pd.NA
        ),
        tariff_reporting_scope=(
            "tariff_reporting_scope",
            lambda x: ",".join(
                sorted(set(x))
            )
        )
    )
    .rename(
        columns={
            "hs2": "product_code"
        }
    )
)

validate_keys(
    tariff_category,
    CATEGORY_KEYS,
    "Aggregated tariffs"
)

# ---------------------------------
# 11. CREATE COMPLETE CATEGORY GRID
# ---------------------------------

category_reference = pd.DataFrame({
    "product_code": list(HS_CHAPTERS.keys()),
    "product_description": list(
        HS_CHAPTERS.values()
    )
})

category_grid = country_df[
    ["iso3", "country", "year"]
].merge(
    category_reference,
    how="cross"
)

# Ensure no source records are silently
# discarded during left joins.

expected_category_keys = set(
    category_grid[CATEGORY_KEYS]
    .itertuples(index=False, name=None)
)

for name, df in [
    ("Imports", imports_clean),
    ("Tariffs", tariff_category)
]:

    actual_keys = set(
        df[CATEGORY_KEYS]
        .itertuples(index=False, name=None)
    )

    if actual_keys - expected_category_keys:

        raise ValueError(
            f"{name}: Unexpected category keys."
        )

# ---------------------------------
# 12. INTEGRATE CATEGORY DATASET
# ---------------------------------

category_df = category_grid.merge(
    imports_clean,
    on=CATEGORY_KEYS,
    how="left",
    validate="one_to_one"
)

category_df = category_df.merge(
    tariff_category,
    on=CATEGORY_KEYS,
    how="left",
    validate="one_to_one"
)

category_df["hs_version_match"] = (
    category_df["import_hs_version"]
    .eq(category_df["tariff_hs_version"])
    .astype("boolean")
)

missing_versions = (
    category_df["import_hs_version"].isna()
    |
    category_df["tariff_hs_version"].isna()
)

category_df.loc[
    missing_versions,
    "hs_version_match"
] = pd.NA

category_df = category_df.sort_values(
    CATEGORY_KEYS
).reset_index(drop=True)

# ---------------------------------
# 13. COUNTRY-LEVEL AGGREGATION
# ---------------------------------

country_luxury = (
    category_df
    .groupby(
        COUNTRY_KEYS,
        as_index=False
    )
    .agg(
        total_luxury_imports_usd=(
            "import_value_usd",
            lambda x: x.sum(min_count=7)
        ),
        mean_luxury_tariff_pct=(
            "mean_tariff_pct",
            lambda x: (
                x.mean()
                if x.count() == 7
                else np.nan
            )
        ),
        import_chapters_available=(
            "import_value_usd",
            "count"
        ),
        tariff_chapters_available=(
            "mean_tariff_pct",
            "count"
        ),
        tariff_reporting_scope=(
            "tariff_reporting_scope",
            lambda x: ",".join(
                sorted(set(x.dropna()))
            ) or pd.NA
        )
    )
)

country_final = country_base.merge(
    country_luxury,
    on=COUNTRY_KEYS,
    how="left",
    validate="one_to_one"
)

country_final = country_final.sort_values(
    COUNTRY_KEYS
).reset_index(drop=True)

# ---------------------------------
# 14. CREATE RECENT CITY DATASET
# ---------------------------------

city_reference = city_df.rename(
    columns={
        "city_name": "city"
    }
)

report_years = pd.DataFrame({
    "report_year": [2025, 2026]
})

city_grid = city_reference.merge(
    report_years,
    how="cross"
)

# Confirm consistency of city identifiers.

city_check = prime_df.merge(
    city_reference[
        ["city_id", "city", "iso3"]
    ],
    on=["city_id", "city", "iso3"],
    how="left",
    indicator=True,
    validate="many_to_one"
)

if not city_check["_merge"].eq("both").all():

    raise ValueError(
        "Unmatched prime residential city."
    )

prime_clean = prime_df.drop(
    columns=["city", "iso3"]
)

city_final = city_grid.merge(
    prime_clean,
    on=["city_id", "report_year"],
    how="left",
    validate="one_to_one"
)

city_final = city_final.sort_values(
    ["city_id", "report_year"]
).reset_index(drop=True)

# ---------------------------------
# 15. FINAL VALIDATION
# ---------------------------------

validate_keys(
    country_final,
    COUNTRY_KEYS,
    "Final country dataset"
)

validate_keys(
    category_df,
    CATEGORY_KEYS,
    "Final category dataset"
)

validate_keys(
    city_final,
    ["city_id", "report_year"],
    "Final city dataset"
)

if len(country_final) != 210:

    raise ValueError(
        "Unexpected country dataset size."
    )

if len(category_df) != 1470:

    raise ValueError(
        "Unexpected category dataset size."
    )

if len(city_final) != 38:

    raise ValueError(
        "Unexpected city dataset size."
    )

if (
    category_df["import_value_usd"].notna().sum()
    != len(imports_clean)
):

    raise ValueError(
        "Import observations were lost."
    )

if (
    city_final[
        "prime_residential_price_growth_pct"
    ].notna().sum() != len(prime_df)
):

    raise ValueError(
        "Prime residential observations were lost."
    )

# ---------------------------------
# 16. SAVE FINAL DATASETS
# ---------------------------------

outputs = {
    "country_luxury_year.csv": country_final,
    "country_luxury_category_year.csv": category_df,
    "city_luxury_recent.csv": city_final
}

# Prevent accidental overwrites.

for filename in outputs:

    path = PROCESSED_DIR / filename

    if path.exists():

        raise FileExistsError(
            f"Output already exists: {path}"
        )

for filename, df in outputs.items():

    path = PROCESSED_DIR / filename

    df.to_csv(path, index=False)

    print(f"\nSaved: {path}")
    print("Shape:", df.shape)

# ---------------------------------
# 17. FINAL INTEGRATION SUMMARY
# ---------------------------------

print("\n" + "=" * 65)
print("FINAL INTEGRATION SUMMARY")
print("=" * 65)

for filename, df in outputs.items():

    print(f"\n{filename}")

    print("Shape:", df.shape)

    missing = df.isna().sum()

    print("\nMissing values:")

    print(
        missing[missing > 0].to_string()
    )

print("\nMissing import observations:")

print(
    category_df.loc[
        category_df["import_value_usd"].isna(),
        CATEGORY_KEYS
    ].to_string(index=False)
)

print("\nMissing tariff country-years:")

print(
    country_final.loc[
        country_final["mean_luxury_tariff_pct"].isna(),
        [
            "iso3",
            "year",
            "tariff_chapters_available"
        ]
    ].to_string(index=False)
)

print("\nIntegration completed.")
print("No raw data was modified or deleted.")
print("No missing values were imputed.")
