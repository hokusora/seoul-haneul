"""Clean Bronze Parquet files with DuckDB and upsert them into Cloudflare D1."""

import argparse
from datetime import datetime, timezone
import os
import shutil
import subprocess
from pathlib import Path

import duckdb

try:
    from cities import is_scheduled_timestamp
except ImportError:
    from src.cities import is_scheduled_timestamp

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BRONZE_GLOB = PROJECT_ROOT / "data" / "bronze" / "city=*" / "date=*" / "raw.parquet"
SCHEMA_FILE = PROJECT_ROOT / "sql" / "schema.sql"
TEMP_SQL_FILE = PROJECT_ROOT / ".wrangler" / "upsert_hourly_weather.sql"

DATABASE_NAME = "seoul-haneul"
BATCH_SIZE = 100

CLEAN_QUERY = """
SELECT
    city,
    strftime(recorded_at AT TIME ZONE 'UTC', '%Y-%m-%dT%H:%M:%SZ') AS recorded_at,
    temperature_2m,
    relative_humidity_2m,
    precipitation,
    pm2_5,
    pm10,
    carbon_monoxide,
    nitrogen_dioxide,
    uv_index,
    CASE
        WHEN pm2_5 IS NULL THEN 'Unknown'
        WHEN pm2_5 <= 12.0 THEN 'Good'
        WHEN pm2_5 <= 35.4 THEN 'Moderate'
        WHEN pm2_5 <= 55.4 THEN 'Unhealthy for Sensitive'
        WHEN pm2_5 <= 150.4 THEN 'Unhealthy'
        ELSE 'Very Unhealthy'
    END AS aqi_category,
    strftime(ingested_at AT TIME ZONE 'UTC', '%Y-%m-%dT%H:%M:%SZ') AS ingested_at
FROM read_parquet(?, hive_partitioning = false)
WHERE city IS NOT NULL
  AND recorded_at IS NOT NULL
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY city, recorded_at
    ORDER BY ingested_at DESC
) = 1
ORDER BY city, recorded_at
"""


def find_wrangler_command() -> tuple[list[str], dict[str, str]]:
    """Locate wrangler (or npx wrangler), including nvm-managed Node if needed."""
    env = os.environ.copy()
    env["WRANGLER_HIDE_BANNER"] = "true"

    if shutil.which("wrangler", path=env.get("PATH")):
        return ["wrangler"], env

    if shutil.which("npx", path=env.get("PATH")):
        return ["npx", "--yes", "wrangler"], env

    nvm_dir = Path.home() / ".nvm" / "versions" / "node"
    if nvm_dir.exists():
        node_bins = sorted(nvm_dir.glob("*/bin"), reverse=True)
        for bin_dir in node_bins:
            if (bin_dir / "wrangler").exists():
                env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
                return ["wrangler"], env
            if (bin_dir / "npx").exists():
                env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
                return ["npx", "--yes", "wrangler"], env

    raise FileNotFoundError(
        "Could not find 'wrangler' or 'npx' on PATH. Make sure Node/Wrangler is available in WSL."
    )


def format_sql_value(value: object) -> str:
    """Format a Python value as a safe SQLite literal."""
    if value is None:
        return "NULL"
    if isinstance(value, str):
        escaped = value.replace("'", "''")
        return f"'{escaped}'"
    if isinstance(value, float):
        if value != value:  # NaN check
            return "NULL"
        return repr(round(value, 4))
    return str(value)


def query_clean_rows() -> tuple[int, list[tuple]]:
    """Read and clean Bronze Parquet files using DuckDB."""
    parquet_files = list(PROJECT_ROOT.glob("data/bronze/city=*/date=*/raw.parquet"))
    if not parquet_files:
        raise FileNotFoundError(
            f"No Bronze Parquet files found matching {BRONZE_GLOB}. Run src/extract.py first."
        )

    glob_str = str(BRONZE_GLOB)
    with duckdb.connect() as con:
        raw_count = con.execute(
            "SELECT COUNT(*) FROM read_parquet(?, hive_partitioning = false)",
            [glob_str],
        ).fetchone()[0]
        deduped_rows = con.execute(CLEAN_QUERY, [glob_str]).fetchall()

    clean_rows = [
        row
        for row in deduped_rows
        if is_scheduled_timestamp(
            row[0],
            datetime.strptime(row[1], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc),
        )
    ]

    return raw_count, clean_rows


def write_upsert_sql(rows: list[tuple], output_path: Path) -> None:
    """Write batched INSERT OR REPLACE statements to a SQL file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    columns = (
        "city, recorded_at, temperature_2m, relative_humidity_2m, precipitation, "
        "pm2_5, pm10, carbon_monoxide, nitrogen_dioxide, uv_index, aqi_category, ingested_at"
    )

    with output_path.open("w", encoding="utf-8") as handle:
        for start in range(0, len(rows), BATCH_SIZE):
            batch = rows[start : start + BATCH_SIZE]
            values_sql = ",\n".join(
                "(" + ", ".join(format_sql_value(v) for v in row) + ")"
                for row in batch
            )
            handle.write(f"INSERT OR REPLACE INTO hourly_weather ({columns}) VALUES\n{values_sql};\n")


def run_d1_file(sql_file: Path, target_flag: str) -> None:
    """Execute a SQL file against Cloudflare D1 using Wrangler."""
    wrangler_cmd, env = find_wrangler_command()
    cmd = [
        *wrangler_cmd,
        "d1",
        "execute",
        DATABASE_NAME,
        target_flag,
        "--file",
        str(sql_file),
        "--yes",
    ]
    subprocess.run(cmd, cwd=PROJECT_ROOT, env=env, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Clean Bronze Parquet weather files with DuckDB and load into Cloudflare D1."
    )
    parser.add_argument(
        "--local",
        action="store_true",
        help="Target local Wrangler D1 emulation instead of remote Cloudflare D1.",
    )
    args = parser.parse_args()
    target_flag = "--local" if args.local else "--remote"

    raw_count, clean_rows = query_clean_rows()
    dropped = raw_count - len(clean_rows)
    print(f"DuckDB read {raw_count} raw rows -> {len(clean_rows)} clean rows ({dropped} null/duplicate dropped)")

    print(f"Applying idempotent schema ({SCHEMA_FILE.name}) to {DATABASE_NAME} ({target_flag})...")
    run_d1_file(SCHEMA_FILE, target_flag)

    try:
        write_upsert_sql(clean_rows, TEMP_SQL_FILE)
        print(f"Upserting {len(clean_rows)} rows into {DATABASE_NAME} ({target_flag})...")
        run_d1_file(TEMP_SQL_FILE, target_flag)
    finally:
        if TEMP_SQL_FILE.exists():
            TEMP_SQL_FILE.unlink()

    print(f"Done! Successfully upserted {len(clean_rows)} clean rows into {DATABASE_NAME}.")


if __name__ == "__main__":
    main()
