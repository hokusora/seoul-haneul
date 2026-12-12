"""Day 3 Fail-Fast Data Quality Gate: validate Bronze Parquet files before loading to D1."""

import sys
from pathlib import Path

import duckdb

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BRONZE_GLOB = PROJECT_ROOT / "data" / "bronze" / "city=*" / "date=*" / "raw.parquet"
EXPECTED_CITIES = {"tokyo", "seoul", "busan", "taipei", "hong_kong"}


def run_checks() -> list[tuple[str, bool, str]]:
    """Run data quality assertions on Bronze Parquet files using DuckDB."""
    parquet_files = list(PROJECT_ROOT.glob("data/bronze/city=*/date=*/raw.parquet"))
    if not parquet_files:
        return [("Bronze files exist", False, f"No files matched {BRONZE_GLOB}")]

    glob_str = str(BRONZE_GLOB)
    results: list[tuple[str, bool, str]] = []

    with duckdb.connect() as con:
        # 1. Non-empty dataset
        total_rows = con.execute(
            "SELECT COUNT(*) FROM read_parquet(?, hive_partitioning = false)",
            [glob_str],
        ).fetchone()[0]
        results.append(("Non-empty dataset", total_rows > 0, f"{total_rows} rows across {len(parquet_files)} files"))

        # 2. All expected cities present
        found_cities = {
            row[0]
            for row in con.execute(
                "SELECT DISTINCT city FROM read_parquet(?, hive_partitioning = false)",
                [glob_str],
            ).fetchall()
        }
        missing_cities = sorted(EXPECTED_CITIES - found_cities)
        results.append(
            (
                "All 5 cities present",
                len(missing_cities) == 0,
                "all present" if not missing_cities else f"missing: {', '.join(missing_cities)}",
            )
        )

        # 3. Required keys not null
        null_keys = con.execute(
            """
            SELECT COUNT(*)
            FROM read_parquet(?, hive_partitioning = false)
            WHERE city IS NULL OR recorded_at IS NULL OR ingested_at IS NULL
            """,
            [glob_str],
        ).fetchone()[0]
        results.append(("No NULL primary keys", null_keys == 0, f"{null_keys} invalid rows"))

        # 4. Unique (city, recorded_at) keys
        duplicate_keys = con.execute(
            """
            SELECT COUNT(*) FROM (
                SELECT city, recorded_at
                FROM read_parquet(?, hive_partitioning = false)
                GROUP BY city, recorded_at
                HAVING COUNT(*) > 1
            )
            """,
            [glob_str],
        ).fetchone()[0]
        results.append(("No duplicate (city, recorded_at)", duplicate_keys == 0, f"{duplicate_keys} duplicate keys"))

        # 5. Strictly 6-hour sampling grain (00:00, 06:00, 12:00, 18:00 UTC)
        off_schedule = con.execute(
            """
            SELECT COUNT(*)
            FROM read_parquet(?, hive_partitioning = false)
            WHERE EXTRACT(HOUR FROM recorded_at) % 6 != 0
            """,
            [glob_str],
        ).fetchone()[0]
        results.append(("6-hour UTC interval grain", off_schedule == 0, f"{off_schedule} off-interval rows"))

        # 6. Physical sensor/model bounds (NULLs allowed for far-forecast gaps, impossible values fail)
        out_of_range = con.execute(
            """
            SELECT COUNT(*)
            FROM read_parquet(?, hive_partitioning = false)
            WHERE (temperature_2m IS NOT NULL AND (temperature_2m < -40 OR temperature_2m > 60))
               OR (relative_humidity_2m IS NOT NULL AND (relative_humidity_2m < 0 OR relative_humidity_2m > 100))
               OR (precipitation IS NOT NULL AND precipitation < 0)
               OR (pm2_5 IS NOT NULL AND pm2_5 < 0)
               OR (pm10 IS NOT NULL AND pm10 < 0)
               OR (carbon_monoxide IS NOT NULL AND carbon_monoxide < 0)
               OR (nitrogen_dioxide IS NOT NULL AND nitrogen_dioxide < 0)
               OR (uv_index IS NOT NULL AND uv_index < 0)
            """,
            [glob_str],
        ).fetchone()[0]
        results.append(("Physical value ranges valid", out_of_range == 0, f"{out_of_range} out-of-range rows"))

    return results


def main() -> None:
    print("Running Fail-Fast Data Quality Checks on Bronze Parquet...")
    results = run_checks()
    all_passed = True

    for name, passed, detail in results:
        status = "PASS" if passed else "FAIL"
        print(f"  [{status}] {name:34s} ({detail})")
        if not passed:
            all_passed = False

    if not all_passed:
        print("\nValidation FAILED! Blocking load to Cloudflare D1.")
        sys.exit(1)

    print("\nAll Data Quality checks PASSED. Safe to load into Cloudflare D1.")


if __name__ == "__main__":
    main()
