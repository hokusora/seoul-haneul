"""Extract real hourly weather and air quality data from Open-Meteo into Bronze Parquet files."""

import argparse
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import time
from zoneinfo import ZoneInfo

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import requests

try:
    from cities import CITIES, DAILY_TARGET_LOCAL_HOUR
except ImportError:
    from src.cities import CITIES, DAILY_TARGET_LOCAL_HOUR

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BRONZE_DIR = PROJECT_ROOT / "data" / "bronze"

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

WEATHER_VARS = ["temperature_2m", "relative_humidity_2m", "precipitation"]
AIR_QUALITY_VARS = [
    "pm2_5",
    "pm10",
    "carbon_monoxide",
    "nitrogen_dioxide",
    "uv_index",
]
NUMERIC_COLUMNS = WEATHER_VARS + AIR_QUALITY_VARS

PAST_DAYS = 7
FORECAST_DAYS = 5
REQUEST_TIMEOUT_SECONDS = 30

BRONZE_SCHEMA = pa.schema(
    [
        ("city", pa.string()),
        ("recorded_at", pa.timestamp("us", tz="UTC")),
        ("temperature_2m", pa.float64()),
        ("relative_humidity_2m", pa.float64()),
        ("precipitation", pa.float64()),
        ("pm2_5", pa.float64()),
        ("pm10", pa.float64()),
        ("carbon_monoxide", pa.float64()),
        ("nitrogen_dioxide", pa.float64()),
        ("uv_index", pa.float64()),
        ("ingested_at", pa.timestamp("us", tz="UTC")),
    ]
)


def fetch_hourly_data(
    url: str,
    latitude: float,
    longitude: float,
    variables: list[str],
    start_date: date | None = None,
    end_date: date | None = None,
) -> pd.DataFrame:
    """Call an Open-Meteo hourly endpoint and return a DataFrame with UTC timestamps."""
    params: dict[str, object] = {
        "latitude": latitude,
        "longitude": longitude,
        "hourly": ",".join(variables),
        "timezone": "UTC",
    }
    if start_date is not None and end_date is not None:
        params["start_date"] = start_date.isoformat()
        params["end_date"] = end_date.isoformat()
    else:
        params["past_days"] = PAST_DAYS
        params["forecast_days"] = FORECAST_DAYS

    for attempt in range(3):
        response = requests.get(url, params=params, timeout=REQUEST_TIMEOUT_SECONDS)
        if response.status_code in (429, 500, 502, 503, 504) and attempt < 2:
            time.sleep(1.5 * (attempt + 1))
            continue
        response.raise_for_status()
        break

    payload = response.json()
    df = pd.DataFrame(payload["hourly"])
    df = df.rename(columns={"time": "recorded_at"})
    df["recorded_at"] = pd.to_datetime(df["recorded_at"], utc=True)
    return df


def filter_city_schedule(
    merged: pd.DataFrame,
    city_cfg: dict,
    target_dates: list[date] | None = None,
) -> pd.DataFrame:
    """Keep only rows matching the city's schedule (6h UTC or daily 08:00 local) and optional target dates."""
    target_set = set(target_dates) if target_dates else None

    if city_cfg["schedule"] == "6h_utc":
        mask = merged["recorded_at"].dt.hour % 6 == 0
        if target_set is not None:
            mask &= merged["recorded_at"].dt.date.isin(target_set)
        return merged[mask]

    local_dt = merged["recorded_at"].dt.tz_convert(ZoneInfo(city_cfg["local_timezone"]))
    mask = local_dt.dt.hour == DAILY_TARGET_LOCAL_HOUR
    if target_set is not None:
        mask &= local_dt.dt.date.isin(target_set)
    return merged[mask]


def extract_city(
    city: str,
    city_cfg: dict,
    ingested_at: datetime,
    target_dates: list[date] | None = None,
) -> tuple[int, int]:
    """Fetch, merge, and save partitioned Bronze Parquet files for one city."""
    latitude = city_cfg["latitude"]
    longitude = city_cfg["longitude"]

    if target_dates:
        frames = []
        for target_date in sorted(set(target_dates)):
            # Pad +-1 UTC day so 08:00 local time on target_date is covered across all timezones
            start_d = target_date - timedelta(days=1)
            end_d = target_date + timedelta(days=1)
            weather_df = fetch_hourly_data(ARCHIVE_URL, latitude, longitude, WEATHER_VARS, start_d, end_d)
            air_df = fetch_hourly_data(AIR_QUALITY_URL, latitude, longitude, AIR_QUALITY_VARS, start_d, end_d)
            frames.append(pd.merge(weather_df, air_df, on="recorded_at", how="outer"))
        merged = pd.concat(frames, ignore_index=True).drop_duplicates(subset=["recorded_at"])
    else:
        weather_df = fetch_hourly_data(FORECAST_URL, latitude, longitude, WEATHER_VARS)
        air_df = fetch_hourly_data(AIR_QUALITY_URL, latitude, longitude, AIR_QUALITY_VARS)
        merged = pd.merge(weather_df, air_df, on="recorded_at", how="outer")

    merged = filter_city_schedule(merged, city_cfg, target_dates=target_dates)
    merged = merged.sort_values("recorded_at").reset_index(drop=True)

    merged["city"] = city
    merged["ingested_at"] = pd.Timestamp(ingested_at)

    for col in NUMERIC_COLUMNS:
        merged[col] = pd.to_numeric(merged[col], errors="coerce").astype("float64")

    ordered_cols = ["city", "recorded_at", *NUMERIC_COLUMNS, "ingested_at"]
    merged = merged[ordered_cols]

    partition_dates = merged["recorded_at"].dt.strftime("%Y-%m-%d")
    partitions_written = 0

    for date_str, day_df in merged.groupby(partition_dates, sort=True):
        out_dir = BRONZE_DIR / f"city={city}" / f"date={date_str}"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / "raw.parquet"

        table = pa.Table.from_pandas(day_df, schema=BRONZE_SCHEMA, preserve_index=False)
        pq.write_table(table, out_path)
        partitions_written += 1

    return len(merged), partitions_written


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract Open-Meteo weather & air quality data into Bronze Parquet files."
    )
    parser.add_argument(
        "--dates",
        nargs="+",
        metavar="YYYY-MM-DD",
        help="Optional historical target dates (backfills from Open-Meteo Archive + Air Quality APIs).",
    )
    args = parser.parse_args()
    target_dates = [date.fromisoformat(d) for d in args.dates] if args.dates else None

    ingested_at = datetime.now(timezone.utc)
    total_rows = 0
    total_files = 0

    mode_desc = f"historical backfill ({len(target_dates)} dates)" if target_dates else "daily forecast/recent window"
    print(f"Starting Open-Meteo extraction [{mode_desc}] at {ingested_at.isoformat()}")
    for city, city_cfg in CITIES.items():
        rows, files = extract_city(
            city=city,
            city_cfg=city_cfg,
            ingested_at=ingested_at,
            target_dates=target_dates,
        )
        total_rows += rows
        total_files += files
        mode_label = "6h UTC" if city_cfg["schedule"] == "6h_utc" else "8am local"
        print(f"  - {city:10s} ({mode_label:9s}): {rows:4d} rows -> {files:2d} daily Parquet partitions")

    print(f"Done! Wrote {total_rows} total rows across {total_files} files in {BRONZE_DIR}")


if __name__ == "__main__":
    main()
