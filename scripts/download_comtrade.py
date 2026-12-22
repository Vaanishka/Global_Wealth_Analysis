
import requests
import pandas as pd
import time
import os
import argparse

from pathlib import Path
from datetime import date
from itertools import product

# ---------------------------------
# 1. PROJECT PATHS
# ---------------------------------

BASE_DIR = Path(__file__).resolve().parents[1]

RAW_DIR = BASE_DIR / "data" / "raw"

SOURCE_DIR = RAW_DIR / "luxury_sources"
SOURCE_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_FILE = SOURCE_DIR / "luxury_imports_raw.csv"

MISSING_FILE = SOURCE_DIR / "luxury_imports_missing_report.csv"

# ---------------------------------
# 2. COUNTRY MAPPING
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

reporter_codes = {
    "IND": 699,
    "ARE": 784,
    "SAU": 682,
    "JPN": 392,
    "SGP": 702,
    "KOR": 410,
    "THA": 764,
    "IDN": 360,
    "MEX": 484,
    "GBR": 826,
    "FRA": 251,
    "ITA": 380,
    "CHE": 757,
    "USA": 842
}

reverse_mapping = {
    code: iso3
    for iso3, code in reporter_codes.items()
}

# ---------------------------------
# 3. PRODUCT CONFIGURATION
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

START_YEAR = 2010
END_YEAR = 2024

URL = (
    "https://comtradeapi.un.org"
    "/public/v1/preview/C/A/HS"
)

REQUEST_DELAY = 15
MAX_RETRIES = 5

COLUMNS = [
    "iso3",
    "country",
    "year",
    "hs_version",
    "product_code",
    "product_description",
    "partner_iso3",
    "import_value_usd",
    "source",
    "source_url",
    "retrieval_date",
    "reporter_code",
    "reporter_description"
]

KEY_COLUMNS = [
    "iso3",
    "year",
    "product_code"
]

session = requests.Session()

# ---------------------------------
# 4. LOAD EXISTING DATA
# ---------------------------------

def load_existing():

    if not OUTPUT_FILE.exists():
        return pd.DataFrame(columns=COLUMNS)

    df = pd.read_csv(
        OUTPUT_FILE,
        dtype={"product_code": str}
    )

    if set(df.columns) != set(COLUMNS):
        raise ValueError(
            "Existing dataset has an unexpected schema."
        )

    if df.duplicated(KEY_COLUMNS).any():
        raise ValueError(
            "Existing dataset contains duplicate keys."
        )

    return df[COLUMNS]


# ---------------------------------
# 5. API REQUEST
# ---------------------------------

def fetch_data(year, chapter, iso3_list):

    codes = [
        reporter_codes[iso3]
        for iso3 in iso3_list
    ]

    params = {
        "period": str(year),
        "reporterCode": ",".join(map(str, codes)),
        "cmdCode": chapter,
        "flowCode": "M",
        "partnerCode": "0",
        "partner2Code": "0",
        "customsCode": "C00",
        "motCode": "0",
        "maxRecords": 500
    }

    for attempt in range(MAX_RETRIES):

        try:

            response = session.get(
                URL,
                params=params,
                timeout=90
            )

            if response.status_code == 429:

                retry_after = response.headers.get(
                    "Retry-After", ""
                )

                wait_time = 60 * (2 ** attempt)

                if retry_after.isdigit():
                    wait_time = max(
                        wait_time,
                        int(retry_after)
                    )

                print(
                    f"Rate limited. "
                    f"Waiting {wait_time} seconds."
                )

                time.sleep(wait_time)
                continue

            response.raise_for_status()

            payload = response.json()

            records = payload.get("data")

            if not isinstance(records, list):
                raise ValueError(
                    "Unexpected API response format."
                )

            return records, response.url

        except (
            requests.ConnectionError,
            requests.Timeout
        ) as exc:

            wait_time = 30 * (2 ** attempt)

            print(f"Connection error: {exc}")
            print(f"Retrying in {wait_time} seconds.")

            time.sleep(wait_time)

        except requests.HTTPError as exc:

            status = exc.response.status_code

            if status >= 500:

                wait_time = 30 * (2 ** attempt)

                print(
                    f"Server error {status}. "
                    f"Waiting {wait_time} seconds."
                )

                time.sleep(wait_time)

            else:
                print(f"HTTP error: {exc}")
                return None, None

    print("Maximum retries reached.")

    return None, None


# ---------------------------------
# 6. PARSE API RECORDS
# ---------------------------------

def parse_records(
    records,
    source_url,
    year,
    chapter,
    requested_countries
):

    output = []

    for row in records:

        code = int(row["reporterCode"])

        iso3 = reverse_mapping.get(code)

        if iso3 not in requested_countries:
            continue

        if str(row.get("period")) != str(year):
            continue

        if str(row.get("cmdCode")) != chapter:
            continue

        if row.get("flowCode") != "M":
            continue

        if row.get("partnerCode") != 0:
            continue

        if row.get("partner2Code") != 0:
            continue

        if row.get("customsCode") != "C00":
            continue

        if row.get("motCode") != 0:
            continue

        value = row.get("primaryValue")

        if value is None:
            continue

        if value < 0:
            print(f"Invalid negative value: {iso3}")
            continue

        output.append({
            "iso3": iso3,
            "country": countries[iso3],
            "year": year,
            "hs_version": row.get(
                "classificationCode"
            ),
            "product_code": chapter,
            "product_description": row.get(
                "cmdDesc",
                HS_CHAPTERS[chapter]
            ),
            "partner_iso3": "WLD",
            "import_value_usd": value,
            "source": "UN Comtrade",
            "source_url": source_url,
            "retrieval_date": date.today().isoformat(),
            "reporter_code": code,
            "reporter_description": row.get(
                "reporterDesc"
            )
        })

    df = pd.DataFrame(output, columns=COLUMNS)

    if df.duplicated(KEY_COLUMNS).any():

        raise ValueError(
            f"Duplicate aggregate records returned "
            f"for {year}, HS {chapter}."
        )

    return df


# ---------------------------------
# 7. SAVE DATA SAFELY
# ---------------------------------

def save_data(existing, new_data):

    if new_data.empty:
        return existing

    if existing.empty:
        combined = new_data.copy()
    else:
        combined = pd.concat(
            [existing, new_data],
            ignore_index=True
        )

    combined = combined.drop_duplicates(
        subset=KEY_COLUMNS,
        keep="first"
    )

    combined = combined.sort_values(
        KEY_COLUMNS
    ).reset_index(drop=True)

    temp_file = OUTPUT_FILE.with_suffix(".tmp")

    combined.to_csv(temp_file, index=False)

    os.replace(temp_file, OUTPUT_FILE)

    return combined


# ---------------------------------
# 8. FIND MISSING OBSERVATIONS
# ---------------------------------

def get_missing(df):

    expected = set(
        product(
            countries.keys(),
            range(START_YEAR, END_YEAR + 1),
            HS_CHAPTERS.keys()
        )
    )

    available = set(
        df[KEY_COLUMNS].itertuples(
            index=False,
            name=None
        )
    )

    return sorted(expected - available)


def save_missing_report(df):

    missing = get_missing(df)

    missing_df = pd.DataFrame(
        missing,
        columns=KEY_COLUMNS
    )

    missing_df.to_csv(
        MISSING_FILE,
        index=False
    )

    return missing


# ---------------------------------
# 9. MAIN DOWNLOAD
# ---------------------------------

def download():

    existing = load_existing()

    print("Existing observations:", len(existing))

    completed = set(
        existing[KEY_COLUMNS].itertuples(
            index=False,
            name=None
        )
    )

    for year in range(START_YEAR, END_YEAR + 1):

        for chapter in HS_CHAPTERS:

            pending = [
                iso3
                for iso3 in countries
                if (iso3, year, chapter)
                not in completed
            ]

            if not pending:

                print(
                    f"Skipping {year} | HS {chapter}"
                    " | Already complete"
                )

                continue

            print(
                f"\nDownloading {year} | HS {chapter}"
                f" | Countries: {len(pending)}"
            )

            records, source_url = fetch_data(
                year,
                chapter,
                pending
            )

            if records is not None:

                new_data = parse_records(
                    records,
                    source_url,
                    year,
                    chapter,
                    pending
                )

                existing = save_data(
                    existing,
                    new_data
                )

                completed.update(
                    new_data[KEY_COLUMNS].itertuples(
                        index=False,
                        name=None
                    )
                )

                print(
                    "Downloaded:",
                    len(new_data)
                )

                print(
                    "Total saved:",
                    len(existing),
                    "/ 1470"
                )

            else:

                print(
                    "Request failed. Stopping download "
                    "to avoid repeated API errors."
                )

                return

            time.sleep(REQUEST_DELAY)


# ---------------------------------
# 10. RETRY MISSING RECORDS
# ---------------------------------

def retry_missing():

    existing = load_existing()

    missing = get_missing(existing)

    print("Missing observations:", len(missing))

    for iso3, year, chapter in missing:

        print(
            f"\nRetrying {iso3} | {year}"
            f" | HS {chapter}"
        )

        records, source_url = fetch_data(
            year,
            chapter,
            [iso3]
        )

        if records is None:

            print(
                "Request failed. Stopping retry."
            )

            return

        new_data = parse_records(
            records,
            source_url,
            year,
            chapter,
            [iso3]
        )

        existing = save_data(
            existing,
            new_data
        )

        print("Downloaded:", len(new_data))

        time.sleep(REQUEST_DELAY)


# ---------------------------------
# 11. FINAL SUMMARY
# ---------------------------------

def summary():

    df = load_existing()

    missing = save_missing_report(df)

    print("\n" + "=" * 65)
    print("UN COMTRADE DOWNLOAD SUMMARY")
    print("=" * 65)

    print("Expected observations: 1470")
    print("Downloaded observations:", len(df))
    print("Missing observations:", len(missing))

    print(
        "Coverage:",
        f"{len(df) / 1470 * 100:.2f}%"
    )

    if not df.empty:

        print("\nCountry coverage:")
        print(df.groupby("iso3").size())

        print("\nYear coverage:")
        print(df.groupby("year").size())

        print("\nProduct coverage:")
        print(df.groupby("product_code").size())

    print("\nOutput file:")
    print(OUTPUT_FILE)

    print("\nMissing report:")
    print(MISSING_FILE)


# ---------------------------------
# 12. COMMAND LINE INTERFACE
# ---------------------------------

if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "mode",
        choices=[
            "download",
            "retry-missing",
            "summary"
        ],
        nargs="?",
        default="download"
    )

    args = parser.parse_args()

    try:

        if args.mode == "download":
            download()

        elif args.mode == "retry-missing":
            retry_missing()

    except KeyboardInterrupt:

        print("\nDownload stopped by user.")
        print("Previously saved data is preserved.")

    finally:

        summary()
