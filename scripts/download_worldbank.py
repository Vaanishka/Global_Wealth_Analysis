
import requests
import pandas as pd
from pathlib import Path
from datetime import date
import time

# ---------------------------------
# 1. PROJECT PATHS
# ---------------------------------

from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

session = requests.Session()

retry_strategy = Retry(
    total=5,
    connect=5,
    read=5,
    status=5,
    backoff_factor=2,
    status_forcelist=[429, 500, 502, 503, 504],
    allowed_methods=["GET"]
)

adapter = HTTPAdapter(max_retries=retry_strategy)

session.mount("https://", adapter)


BASE_DIR = Path(__file__).resolve().parents[1]

RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
REFERENCE_DIR = BASE_DIR / "data" / "reference"

for folder in [RAW_DIR, PROCESSED_DIR, REFERENCE_DIR]:
    folder.mkdir(parents=True, exist_ok=True)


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
# 3. WORLD BANK INDICATORS
# ---------------------------------

indicators = {
    "NY.GDP.MKTP.KD.ZG": "gdp_growth",
    "SM.POP.NETM": "net_migration",
    "IS.AIR.PSGR": "air_passengers_carried",
    "PA.NUS.PPPC.RF": "price_level_ratio",
    "VC.IHR.PSRC.P5": "homicide_rate",
}

START_YEAR = 2010
END_YEAR = 2024


# ---------------------------------
# 4. DOWNLOAD FUNCTION
# ---------------------------------

def download_indicator(indicator_code):

    country_codes = ";".join(countries.keys())

    url = (
        f"https://api.worldbank.org/v2/country/"
        f"{country_codes}/indicator/{indicator_code}"
    )

    params = {
        "format": "json",
        "date": f"{START_YEAR}:{END_YEAR}",
        "per_page": 20000
    }

    all_records = []
    page = 1

    while True:

        params["page"] = page

        response = session.get(
            url,
            params=params,
            timeout=(20, 180)
        )

        response.raise_for_status()
        result = response.json()

        if not isinstance(result, list) or len(result) < 2:
            print(f"No usable response for {indicator_code}")
            break

        metadata = result[0]
        observations = result[1] or []

        for item in observations:

            iso3 = item.get("countryiso3code")

            if iso3 not in countries:
                continue

            all_records.append({
                "iso3": iso3,
                "country": countries[iso3],
                "year": int(item["date"]),
                "indicator_code": indicator_code,
                "indicator_name": indicators[indicator_code],
                "value": item.get("value"),
                "unit": item.get("unit"),
                "source": "World Bank",
                "source_url": response.url,
                "retrieval_date": date.today().isoformat()
            })

        total_pages = int(metadata.get("pages", 1))

        if page >= total_pages:
            break

        page += 1

    return all_records


# ---------------------------------
# 5. DOWNLOAD ALL INDICATORS
# ---------------------------------

raw_file = RAW_DIR / "worldbank_raw_long.csv"

if raw_file.exists():

    raw_df = pd.read_csv(raw_file)

    all_data = raw_df.to_dict("records")

    print("Existing raw data loaded.")
    print(f"Existing observations: {len(all_data)}")

else:

    all_data = []

    raw_df = pd.DataFrame()

    print("No existing raw data found. Starting fresh.")


for code, name in indicators.items():

    print(f"\nDownloading: {name}")

    # Identify countries already downloaded
    if not raw_df.empty and "indicator_code" in raw_df.columns:

        existing_countries = set(
            raw_df.loc[
                raw_df["indicator_code"] == code,
                "iso3"
            ].dropna().astype(str)
        )

    else:

        existing_countries = set()

    missing_countries = [
        iso3 for iso3 in countries
        if iso3 not in existing_countries
    ]

    if not missing_countries:

        print("Already downloaded for all countries.")
        continue

    print(f"Countries remaining: {len(missing_countries)}")

    # Download only countries that are missing
    new_records = []

    for iso3 in missing_countries:

        try:

            country_codes = ";".join([iso3])

            url = (
                f"https://api.worldbank.org/v2/country/"
                f"{country_codes}/indicator/{code}"
            )

            params = {
                "format": "json",
                "date": f"{START_YEAR}:{END_YEAR}",
                "per_page": 20000
            }

            page = 1
            country_records = []

            while True:

                params["page"] = page

                response = session.get(
                    url,
                    params=params,
                    timeout=(20, 180)
                )

                response.raise_for_status()
                result = response.json()

                if not isinstance(result, list) or len(result) < 2:
                    break

                metadata = result[0]
                observations = result[1] or []

                for item in observations:

                    country_records.append({
                        "iso3": iso3,
                        "country": countries[iso3],
                        "year": int(item["date"]),
                        "indicator_code": code,
                        "indicator_name": name,
                        "value": item.get("value"),
                        "unit": item.get("unit"),
                        "source": "World Bank",
                        "source_url": response.url,
                        "retrieval_date": date.today().isoformat()
                    })

                total_pages = int(metadata.get("pages", 1))

                if page >= total_pages:
                    break

                page += 1

            new_records.extend(country_records)

            print(
                f"Downloaded {len(country_records)} observations "
                f"for {countries[iso3]}."
            )

        except Exception as error:

            print(f"Error downloading {code} for {iso3}: {error}")

        time.sleep(0.5)

    # Save successful downloads immediately
    if new_records:

        all_data.extend(new_records)

        raw_df = pd.DataFrame(all_data)

        raw_df = raw_df.drop_duplicates(
            subset=["iso3", "year", "indicator_code"],
            keep="last"
        )

        raw_df.to_csv(raw_file, index=False)

        all_data = raw_df.to_dict("records")

    print(f"Completed: {name}")


# ---------------------------------
# 6. SAVE RAW LONG-FORMAT DATA
# ---------------------------------

raw_df = pd.DataFrame(all_data)

if not raw_df.empty:

    raw_df = raw_df.drop_duplicates(
        subset=["iso3", "year", "indicator_code"],
        keep="last"
    )

raw_df.to_csv(raw_file, index=False)

print(f"\nRaw data saved: {raw_file}")


# ---------------------------------
# 7. CREATE COUNTRY_YEAR.CSV
# ---------------------------------

if not raw_df.empty:

    country_year = raw_df.pivot_table(
        index=["iso3", "country", "year"],
        columns="indicator_name",
        values="value",
        aggfunc="first"
    ).reset_index()

    country_year.columns.name = None

    country_year = country_year.sort_values(
        ["iso3", "year"]
    )

    output_file = PROCESSED_DIR / "country_year.csv"

    country_year.to_csv(output_file, index=False)

    print(f"Country dataset saved: {output_file}")

    print("\nCountry dataset preview:")
    print(country_year.head())

else:
    print("No country observations downloaded.")


# ---------------------------------
# 8. CREATE CITY_YEAR.CSV TEMPLATE
# ---------------------------------

cities = [
    ("Dubai", "ARE"),
    ("Abu Dhabi", "ARE"),
    ("Riyadh", "SAU"),
    ("Jeddah", "SAU"),
    ("Mumbai", "IND"),
    ("Delhi", "IND"),
    ("Bengaluru", "IND"),
    ("Tokyo", "JPN"),
    ("Osaka", "JPN"),
    ("Singapore", "SGP"),
    ("Seoul", "KOR"),
    ("Bangkok", "THA"),
    ("Jakarta", "IDN"),
    ("Mexico City", "MEX"),
    ("London", "GBR"),
    ("Paris", "FRA"),
    ("Milan", "ITA"),
    ("Zurich", "CHE"),
    ("New York", "USA")
]

city_indicators = [
    "uhnwi_count",
    "prime_retail_rent_usd_sqm_year",
    "prime_residential_price_index",
    "airport_passengers",
    "direct_international_destinations",
    "pm25_annual_mean",
    "internet_speed_mbps",
    "city_gdp_proxy"
]

if not (PROCESSED_DIR / "city_year.csv").exists():

    city_records = []

    for city, iso3 in cities:

        city_id = (
            city.lower()
            .replace(" ", "_")
        )

        for year in range(START_YEAR, END_YEAR + 1):

            record = {
                "city_id": city_id,
                "city": city,
                "iso3": iso3,
                "year": year,
                "proxy_flag": None
            }

            for indicator in city_indicators:
                record[indicator] = None

            city_records.append(record)

    city_year = pd.DataFrame(city_records)

    city_file = PROCESSED_DIR / "city_year.csv"
    city_year.to_csv(city_file, index=False)

    print(f"City template saved: {city_file}")

else:

    print("Existing city_year.csv preserved.")


# ---------------------------------
# 9. CREATE CITY DIMENSION FILE
# ---------------------------------

if not (REFERENCE_DIR / "city_dim.csv").exists():

    city_dim = pd.DataFrame([
        {
            "city_id": city.lower().replace(" ", "_"),
            "city_name": city,
            "iso3": iso3,
            "city_state": city == "Singapore"
        }
        for city, iso3 in cities
    ])

    city_dim.to_csv(
        REFERENCE_DIR / "city_dim.csv",
        index=False
    )

    print("\nCity dimension file created.")

else:

    print("\nExisting city_dim.csv preserved.")


print("\nAll files created successfully!")
