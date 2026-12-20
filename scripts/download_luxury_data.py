
from urllib import response
import shutil
from datetime import datetime
import requests
import pandas as pd
from pathlib import Path
from datetime import date
from io import StringIO
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import time
import argparse

# ---------------------------------
# 1. PROJECT PATHS
# ---------------------------------

BASE_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
REFERENCE_DIR = BASE_DIR / "data" / "reference"

SOURCE_DIR = RAW_DIR / "luxury_sources"
SOURCE_DIR.mkdir(parents=True, exist_ok=True)

TARIFF_FILE = SOURCE_DIR / "luxury_tariffs_hs6.csv"
TAX_FILE = SOURCE_DIR / "corporate_tax_raw.csv"

# ---------------------------------
# 2. API SESSION
# ---------------------------------

session = requests.Session()

retry_strategy = Retry(
    total=2,
    connect=2,
    read=2,
    status=2,
    backoff_factor=2,
    status_forcelist=[429, 500, 502, 503, 504],
    allowed_methods=["GET"]
)

adapter = HTTPAdapter(max_retries=retry_strategy)
session.mount("https://", adapter)

session.headers.update({
    "User-Agent": "Mozilla/5.0"
})

# ---------------------------------
# 3. COUNTRIES AND YEARS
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

# WITS uses numeric reporter codes.
# France and Italy share the EU tariff schedule.
# WITS uses numeric reporter codes.
# France and Italy have their own reporter codes.

reporter_codes = {
    "IND": "356",
    "ARE": "784",
    "SAU": "682",
    "JPN": "392",
    "SGP": "702",
    "KOR": "410",
    "THA": "764",
    "IDN": "360",
    "MEX": "484",
    "GBR": "826",
    "FRA": "250",
    "ITA": "380",
    "CHE": "756",
    "USA": "840"
}

START_YEAR = 2010
END_YEAR = 2024

HS_CHAPTERS = {
    "33", "42", "61", "62", "64", "71", "91"
}

# ---------------------------------
# 4. EXISTING CSV SCHEMAS
# ---------------------------------

TARIFF_COLUMNS = [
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

TAX_COLUMNS = [
    "iso3",
    "country",
    "year",
    "corporate_tax_rate_pct",
    "rate_type",
    "source",
    "source_url",
    "retrieval_date"
]

# ---------------------------------
# 5. SAFE CSV SAVING
# ---------------------------------

def save_data(records, file_path, columns, keys):

    if not records:
        print("No valid observations. Existing file preserved.")
        return

    new_df = pd.DataFrame(records, columns=columns)

    if file_path.exists() and file_path.stat().st_size > 0:

        old_df = pd.read_csv(file_path, dtype=str)

        if list(old_df.columns) != columns:
            raise ValueError(
                f"Unexpected columns in {file_path.name}"
            )

        new_df = pd.concat(
            [old_df, new_df],
            ignore_index=True
        )

    for key in keys:
        new_df[key] = new_df[key].astype(str)

    new_df = new_df.drop_duplicates(
        subset=keys,
        keep="last"
    )

    temp_file = file_path.with_suffix(".tmp")

    new_df.to_csv(temp_file, index=False)

    check_df = pd.read_csv(temp_file, dtype=str)

    if len(check_df) != len(new_df):
        raise ValueError("CSV validation failed.")

    temp_file.replace(file_path)

    print(f"Saved: {file_path.name}")
    print(f"Total records: {len(new_df):,}")


# ---------------------------------
# 6. OECD CORPORATE TAX API
# ---------------------------------

def download_corporate_tax():

    print("\n" + "=" * 65)
    print("DOWNLOADING CORPORATE TAX DATA")
    print("=" * 65)

    country_codes = "+".join(countries.keys())

    url = (
        "https://sdmx.oecd.org/public/rest/data/"
        "OECD.CTP.TPS,DSD_TAX_CIT@DF_CIT,2.0/"
        f"{country_codes}.A.CIT_C.ST..S13..."
    )

    response = session.get(
        url,
        params={
            "startPeriod": START_YEAR,
            "endPeriod": END_YEAR,
            "dimensionAtObservation": "AllDimensions"
        },
        headers={
            "Accept": "text/csv"
        },
        timeout=(15, 90)
    )

    response.raise_for_status()

    df = pd.read_csv(StringIO(response.text))

    required = {
        "REF_AREA",
        "TIME_PERIOD",
        "OBS_VALUE"
    }

    if not required.issubset(df.columns):
        raise ValueError(
            f"Unexpected OECD response: {df.columns.tolist()}"
        )

    records = []

    for _, row in df.iterrows():

        iso3 = str(row["REF_AREA"])

        if iso3 not in countries:
            continue

        value = pd.to_numeric(
            row["OBS_VALUE"],
            errors="coerce"
        )

        if pd.isna(value) or not 0 <= value <= 100:
            continue

        records.append({
            "iso3": iso3,
            "country": countries[iso3],
            "year": int(row["TIME_PERIOD"]),
            "corporate_tax_rate_pct": value,
            "rate_type": "combined_statutory",
            "source": "OECD",
            "source_url": response.url,
            "retrieval_date": date.today().isoformat()
        })

    save_data(
        records,
        TAX_FILE,
        TAX_COLUMNS,
        ["iso3", "year", "rate_type"]
    )


# ---------------------------------
# 7. SDMX JSON PARSER
# ---------------------------------

def parse_wits_response(payload):

    structure = payload["structure"]

    dimensions = structure["dimensions"]

    series_dimensions = dimensions.get("series", [])

    observation_dimensions = dimensions.get(
        "observation", []
    )

    attributes = structure.get("attributes", {})

    # WITS series key order confirmed from the API response.
    series_order = [
        "FREQ",
        "REPORTER",
        "PRODUCTCODE",
        "PARTNER",
        "DATATYPE"
    ]

    dimension_lookup = {
        definition["id"]: definition
        for definition in series_dimensions
    }

    if set(series_order) != set(dimension_lookup):
        raise ValueError(
            "Unexpected WITS series dimensions: "
            f"{list(dimension_lookup.keys())}"
        )

    # Arrange metadata definitions in actual key order.
    series_dimensions = [
        dimension_lookup[dimension_id]
        for dimension_id in series_order
    ]

    def decode(definitions, indexes):

        result = {}

        if len(definitions) != len(indexes):
            raise ValueError(
                "SDMX dimension count mismatch: "
                f"{len(definitions)} definitions, "
                f"{len(indexes)} indexes"
            )

        for definition, index in zip(
            definitions, indexes
        ):

            if index is None:
                continue

            idx = int(index)

            values = definition["values"]

            if not 0 <= idx < len(values):
                raise ValueError(
                    f"SDMX decoding error: "
                    f"{definition['id']} | "
                    f"index={idx} | "
                    f"available={len(values)}"
                )

            result[definition["id"]] = values[idx]

        return result

    for dataset in payload["dataSets"]:

        for series_key, series in dataset.get(
            "series", {}
        ).items():

            series_values = decode(
                series_dimensions,
                series_key.split(":")
            )

            series_attributes = decode(
                attributes.get("series", []),
                series.get("attributes", [])
            )

            for obs_key, obs in series.get(
                "observations", {}
            ).items():

                observation_values = decode(
                    observation_dimensions,
                    obs_key.split(":")
                )

                observation_attributes = decode(
                    attributes.get("observation", []),
                    obs[1:]
                )

                yield {
                    **series_values,
                    **series_attributes,
                    **observation_values,
                    **observation_attributes,
                    "OBS_VALUE": obs[0]
                }
# ---------------------------------
# 8. WITS TARIFF API
# ---------------------------------

def download_tariff(iso3, year):

    reporter = reporter_codes[iso3]

    # UK followed the EU tariff schedule
    # through the 2020 transition period.
    if iso3 == "GBR" and year <= 2020:
        reporter = "918"

    url = (
        "https://wits.worldbank.org/API/V1/SDMX/V21/"
        "datasource/TRN/"
        f"reporter/{reporter}/"
        "partner/000/"
        "product/ALL/"
        f"year/{year}/"
        "datatype/reported"
    )

    response = session.get(
        url,
        params={"format": "JSON"},
        timeout=(15, 90)
    )

    response.raise_for_status()

    payload = response.json()

    records = []

    for row in parse_wits_response(payload):
        if not hasattr(download_tariff, "_diagnostic_done"):

            download_tariff._diagnostic_done = True

        product = row.get(
            "PRODUCTCODE",
            row.get("PRODUCT", {})
        )

        product_code = str(
            product.get("id", "")
        ).zfill(6)

        if not product_code.isdigit():
            continue

        if len(product_code) != 6:
            continue

        if product_code[:2] not in HS_CHAPTERS:
            continue

        tariff_type = row.get("TARIFFTYPE", {})

        regime = str(
            tariff_type.get("id", "")
        ).upper()

        regime_name = str(
            tariff_type.get("name", "")
        ).upper()

        if regime != "MFN" and regime_name != "MFN":
            continue

        value = pd.to_numeric(
            row["OBS_VALUE"],
            errors="coerce"
        )

        if pd.isna(value) or value < 0:
            continue

        nomenclature = row.get("NOMENCODE", {})

        records.append({
            "iso3": iso3,
            "country": countries[iso3],
            "year": year,
            "hs_version": nomenclature.get("id", ""),
            "product_code": product_code,
            "product_description": product.get("name", ""),
            "tariff_regime": "MFN",
            "partner_iso3": "WLD",
            "applied_tariff_pct": value,
            "source": "World Bank WITS / UNCTAD TRAINS",
            "source_url": response.url,
            "retrieval_date": date.today().isoformat()
        })

    if not records:
        raise ValueError(
            "No matching MFN luxury tariff observations. "
            "Check availability and response structure."
        )

    return records


# ---------------------------------
# 9. DOWNLOAD AND SAVE PROGRESS
# ---------------------------------

def download_tariffs(test=False):

    print("\n" + "=" * 65)
    print("DOWNLOADING LUXURY TARIFF DATA")
    print("=" * 65)

    selected_countries = ["IND"] if test else countries

    selected_years = (
        [2022] if test
        else range(START_YEAR, END_YEAR + 1)
    )

    for iso3 in selected_countries:

        for year in selected_years:

            print(f"\nDownloading: {iso3} | {year}")

            try:

                records = download_tariff(iso3, year)

                save_data(
                    records,
                    TARIFF_FILE,
                    TARIFF_COLUMNS,
                    [
                        "iso3",
                        "year",
                        "hs_version",
                        "product_code",
                        "tariff_regime",
                        "partner_iso3"
                    ]
                )

                print(f"Downloaded {len(records):,} observations.")

            except Exception as error:

                print(f"FAILED: {iso3} | {year}")
                print(error)

                if test:
                    raise

            time.sleep(1)

    
# ---------------------------------
# 10. CORRECT FRANCE AND ITALY DATA
# ---------------------------------

def replace_france_italy_tariffs():

    print("\n" + "=" * 65)
    print("CORRECTING FRANCE AND ITALY TARIFF DATA")
    print("=" * 65)

    if not TARIFF_FILE.exists():
        raise FileNotFoundError(
            f"Existing tariff file not found: {TARIFF_FILE}"
        )

    # Existing data must have the expected schema.
    old_df = pd.read_csv(
        TARIFF_FILE,
        dtype={"product_code": str}
    )

    if list(old_df.columns) != TARIFF_COLUMNS:
        raise ValueError("Unexpected tariff CSV columns.")

    # Download only the affected countries and years.
    correction_countries = ["FRA", "ITA"]
    correction_years = range(2010, 2024)

    corrected_records = []
    failed_downloads = []

    for iso3 in correction_countries:

        for year in correction_years:

            print(f"\nDownloading: {iso3} | {year}")

            try:

                records = download_tariff(iso3, year)

                if not records:
                    raise ValueError("No records returned.")

                corrected_records.extend(records)

                print(
                    f"Downloaded {len(records):,} observations."
                )

            except Exception as error:

                print(f"FAILED: {iso3} | {year}")
                print(error)

                failed_downloads.append(
                    (iso3, year, str(error))
                )

            time.sleep(1)

    # Do not modify the existing CSV if even one year fails.
    if failed_downloads:

        print("\nCorrection aborted.")
        print("The original tariff CSV has NOT been modified.")

        for iso3, year, error in failed_downloads:
            print(f"{iso3} | {year} | {error}")

        raise RuntimeError(
            "Not all France and Italy downloads succeeded."
        )

    new_df = pd.DataFrame(
        corrected_records,
        columns=TARIFF_COLUMNS
    )

    # Verify that all 28 country-year combinations exist.
    coverage = (
        new_df.groupby(["iso3", "year"])
        .size()
    )

    expected = {
        (iso3, year)
        for iso3 in correction_countries
        for year in correction_years
    }

    actual = set(coverage.index)

    if actual != expected:
        raise ValueError(
            "Corrected download has incomplete country-year coverage."
        )

    # Remove the old France and Italy records.
    unaffected_df = old_df[
        ~old_df["iso3"].isin(["FRA", "ITA"])
    ].copy()

    # Combine unaffected records with corrected records.
    final_df = pd.concat(
        [unaffected_df, new_df],
        ignore_index=True
    )

    # Preserve the existing deduplication key.
    keys = [
        "iso3",
        "year",
        "hs_version",
        "product_code",
        "tariff_regime",
        "partner_iso3"
    ]

    for key in keys:
        final_df[key] = final_df[key].astype(str)

    # Do not silently discard conflicting records.
    if final_df.duplicated(subset=keys).any():
        raise ValueError(
            "Duplicate tariff records detected. "
            "Original CSV has NOT been modified."
        )

    final_df = final_df.sort_values(
        ["iso3", "year", "product_code"]
    ).reset_index(drop=True)

    # Create a timestamped backup before replacing the file.
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    backup_file = SOURCE_DIR / (
        f"luxury_tariffs_hs6_backup_before_fr_ita_{timestamp}.csv"
    )

    shutil.copy2(TARIFF_FILE, backup_file)

    # Write to a temporary file and validate before replacement.
    temp_file = TARIFF_FILE.with_name(
        "luxury_tariffs_hs6_corrected.tmp"
    )

    final_df.to_csv(temp_file, index=False)

    check_df = pd.read_csv(
        temp_file,
        dtype={"product_code": str}
    )

    if len(check_df) != len(final_df):
        temp_file.unlink(missing_ok=True)
        raise ValueError("Final CSV validation failed.")

    if check_df.duplicated(subset=keys).any():
        temp_file.unlink(missing_ok=True)
        raise ValueError("Duplicate records in final CSV.")

    temp_file.replace(TARIFF_FILE)

    print("\nCORRECTION COMPLETED")
    print(f"Backup: {backup_file.name}")
    print(f"Final records: {len(final_df):,}")

    print("\nFrance and Italy coverage:")

    print(
        final_df[
            final_df["iso3"].isin(["FRA", "ITA"])
        ].groupby("iso3")["year"]
        .agg(["min", "max", "nunique", "count"])
    )



# ---------------------------------
# RETRY MISSING TARIFF YEARS
# ---------------------------------

def retry_missing_tariff_years():

    print("\n" + "=" * 65)
    print("RETRYING MISSING TARIFF YEARS")
    print("=" * 65)

    retry_targets = {
        "MEX": [2019, 2020, 2021],
        "SAU": [2021],
        "THA": [2012]
    }

    if not TARIFF_FILE.exists():
        raise FileNotFoundError(TARIFF_FILE)

    old_df = pd.read_csv(
        TARIFF_FILE,
        dtype={"product_code": str}
    )

    retry_records = []
    failed = []

    for iso3, years in retry_targets.items():

        for year in years:

            print(f"\nRetrying: {iso3} | {year}")

            try:
                records = download_tariff(iso3, year)

                if not records:
                    raise ValueError("No observations returned.")

                retry_records.extend(records)

                print(
                    f"Downloaded {len(records):,} observations."
                )

            except Exception as error:

                print(f"FAILED: {iso3} | {year} | {error}")

                failed.append((iso3, year, str(error)))

            time.sleep(2)

    
    # Save successful downloads even if some years failed.

    new_df = pd.DataFrame(
        retry_records,
        columns=TARIFF_COLUMNS
    )

    if new_df.empty:
        print("No successful downloads. Original CSV unchanged.")
        return

    new_df["year"] = new_df["year"].astype(int)

    successful_pairs = set(
        zip(new_df["iso3"], new_df["year"])
    )

    # Verify downloaded records belong to requested combinations.
    allowed_pairs = {
        (iso3, year)
        for iso3, years in retry_targets.items()
        for year in years
    }

    if not successful_pairs.issubset(allowed_pairs):
        raise ValueError("Unexpected country-year in download.")

    old_df["year"] = old_df["year"].astype(int)

    # Remove old rows only for successfully downloaded combinations.
    unaffected_df = old_df[
        ~old_df.apply(
            lambda row: (
                row["iso3"], row["year"]
            ) in successful_pairs,
            axis=1
        )
    ].copy()

    final_df = pd.concat(
        [unaffected_df, new_df],
        ignore_index=True
    )

    keys = [
        "iso3",
        "year",
        "hs_version",
        "product_code",
        "tariff_regime",
        "partner_iso3"
    ]

    if final_df.duplicated(subset=keys).any():
        raise ValueError(
            "Duplicate records detected. Original CSV unchanged."
        )

    final_df = final_df.sort_values(
        ["iso3", "year", "product_code"]
    ).reset_index(drop=True)

    # Back up the original CSV.
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    backup_file = SOURCE_DIR / (
        f"luxury_tariffs_hs6_backup_before_retry_{timestamp}.csv"
    )

    shutil.copy2(TARIFF_FILE, backup_file)

    # Write and validate temporary CSV.
    temp_file = TARIFF_FILE.with_name(
        "luxury_tariffs_hs6_retry.tmp"
    )

    final_df.to_csv(temp_file, index=False)

    check_df = pd.read_csv(
        temp_file,
        dtype={"product_code": str}
    )

    if len(check_df) != len(final_df):
        temp_file.unlink(missing_ok=True)
        raise ValueError("Temporary CSV validation failed.")

    if check_df.duplicated(subset=keys).any():
        temp_file.unlink(missing_ok=True)
        raise ValueError("Duplicates in temporary CSV.")

    temp_file.replace(TARIFF_FILE)

    print("\nSUCCESSFUL DOWNLOADS SAVED")
    print("Backup:", backup_file.name)
    print("New observations:", len(new_df))
    print("Final records:", len(final_df))

    print("\nSUCCESSFUL COUNTRY-YEARS:")
    print(sorted(successful_pairs))

    print("\nUNRESOLVED DOWNLOADS:")
    for iso3, year, error in failed:
        print(f"{iso3} | {year} | {error}")

    print("\nExisting CSV updated with successful downloads.")



# ---------------------------------
# 10. MAIN
# ---------------------------------

if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--mode",
        choices=[
            "tax",
            "tariff-test",
            "tariffs",
            "fix-france-italy",
            "retry-missing-tariffs"
        ],
        required=True
    )

    args = parser.parse_args()

    print("=" * 65)
    print("GLOBAL WEALTH - LUXURY DATA DOWNLOAD")
    print("=" * 65)

    try:

        if args.mode == "tax":
            download_corporate_tax()

        elif args.mode == "tariff-test":
            download_tariffs(test=True)

        elif args.mode == "tariffs":
            download_tariffs()

        elif args.mode == "fix-france-italy":
            replace_france_italy_tariffs()

        elif args.mode == "retry-missing-tariffs":
            retry_missing_tariff_years()

    except KeyboardInterrupt:
        print("\nStopped by user.")
        print("Previously saved observations are preserved.")

    print("\nPROCESS FINISHED")
