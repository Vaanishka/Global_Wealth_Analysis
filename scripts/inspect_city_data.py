
import pandas as pd

city_year = pd.read_csv("data/processed/city_year.csv")
city_dim = pd.read_csv("data/reference/city_dim.csv")

print("=" * 60)
print("CITY YEAR DATASET")
print("=" * 60)

print("\nShape:", city_year.shape)
print("\nColumns:")
print(city_year.columns.tolist())

print("\nData types:")
print(city_year.dtypes)

print("\nMissing values:")
print(pd.DataFrame({
    "missing_count": city_year.isna().sum(),
    "missing_pct": (
        city_year.isna().mean() * 100
    ).round(2),
    "available_count": city_year.notna().sum()
}))

print("\nDuplicate rows:", city_year.duplicated().sum())

print("\nSample records:")
print(city_year.head(10).to_string(index=False))

print("\nNumerical summary:")
print(city_year.describe().to_string())

print("=" * 60)
print("CITY DIMENSION DATASET")
print("=" * 60)

print(city_dim.to_string(index=False))

print("\nShape:", city_dim.shape)
print("\nColumns:", city_dim.columns.tolist())
