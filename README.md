# Seoul Haneul — Weather & Air Quality DE Pipeline (Day 1 & Day 2)

A minimal, beginner-friendly Data Engineering pipeline built on **WSL Ubuntu** that collects real weather and air quality observations for **Tokyo, Seoul, Busan, Taipei, and Hong Kong** from the free [Open-Meteo APIs](https://open-meteo.com/), stores partitioned raw snapshots in **Apache Parquet** (Bronze layer), cleans and deduplicates them with **DuckDB**, and upserts them into **Cloudflare D1** (`seoul-haneul`).

---

## 1. What Was Built

```text
Open-Meteo Forecast API  ──┐
                           ├──► src/extract.py (requests + pandas + pyarrow)
Open-Meteo Air Quality   ──┘         │
                                     ▼
             data/bronze/city=<city>/date=<YYYY-MM-DD>/raw.parquet
                                     │
                                     ▼
                  src/load_d1.py (DuckDB clean & deduplicate)
                                     │
                                     ▼
                 Cloudflare D1: seoul-haneul (hourly_weather)
```

- **Cities tracked:** `tokyo`, `seoul`, `busan`, `taipei`, `hong_kong`
- **Metrics collected:** `temperature_2m`, `relative_humidity_2m`, `precipitation`, `pm2_5`, `pm10`, `carbon_monoxide`, `nitrogen_dioxide`, `uv_index`
- **Time window & interval:** Last 7 days (`past_days=7`) + 5-day forecast (`forecast_days=5`), sampled every **6 hours** (`00:00`, `06:00`, `12:00`, `18:00` UTC) — 4 rows per city per day (20 rows/day across all 5 cities) so the database stays tiny (~0.07 MB) instead of bloating.
- **Zero bloat:** Reuses your existing Python virtual environment (`~/ml-env`) with zero extra packages installed.

### Exact Commands to Run Daily

Open a WSL Ubuntu terminal inside `~/seoul-haneul`:

```bash
cd ~/seoul-haneul
source ~/ml-env/bin/activate

# 1. Fetch real weather + air quality data and save partitioned Parquet files
python src/extract.py

# 2. Clean/deduplicate with DuckDB and upsert into Cloudflare D1
python src/load_d1.py
```

### Query Your Live Cloudflare D1 Database Anytime

```bash
# Check row counts and date range per city
npx wrangler d1 execute seoul-haneul --remote --command \
  "SELECT city, COUNT(*) AS rows, MIN(recorded_at) AS first_ts, MAX(recorded_at) AS last_ts FROM hourly_weather GROUP BY city ORDER BY city;"

# View the latest weather & air quality snapshot across all 5 cities
npx wrangler d1 execute seoul-haneul --remote --command \
  "SELECT city, recorded_at, temperature_2m, relative_humidity_2m, pm2_5, pm10, uv_index FROM hourly_weather ORDER BY recorded_at DESC, city LIMIT 10;"
```

### Safe Git Commands (Experiment Without Fear)

Your pipeline code lives on the working branch `feat/day1-day2-pipeline`, while `main` holds the clean initial repository setup:

```bash
# Check current branch and modified files
git status

# Save a checkpoint after a working change
git add . && git commit -m "describe your change"

# Undo unsaved edits if something breaks
git checkout -- .

# Switch back to the clean initial branch anytime
git checkout main
```

---

## 2. Every File Created & Its Exact Path

Project root: `/home/khuong/seoul-haneul`

```text
/home/khuong/seoul-haneul/
├── .gitignore                 # Keeps local Parquet data, caches, and secrets out of Git
├── README.md                  # This guide
├── wrangler.toml              # Connects Wrangler CLI to Cloudflare D1 database seoul-haneul
├── sql/
│   └── schema.sql             # Idempotent CREATE TABLE IF NOT EXISTS hourly_weather definition
├── src/
│   ├── extract.py             # Fetches Open-Meteo data & writes partitioned Bronze Parquet files
│   └── load_d1.py             # Cleans/deduplicates Bronze Parquet via DuckDB & upserts to D1
└── data/                      # (Git-ignored) Generated when you run src/extract.py
    └── bronze/
        └── city=<city>/
            └── date=<YYYY-MM-DD>/
                └── raw.parquet
```

| File Path | Purpose |
| --- | --- |
| `/home/khuong/seoul-haneul/.gitignore` | Excludes `data/`, `__pycache__/`, `.wrangler/`, and `.env` from Git history |
| `/home/khuong/seoul-haneul/wrangler.toml` | Cloudflare D1 configuration pointing to `seoul-haneul` (`4d744090-3acb-47d3-a12c-ac283ed4b469`) |
| `/home/khuong/seoul-haneul/sql/schema.sql` | Creates `hourly_weather` with composite primary key `(city, recorded_at)` |
| `/home/khuong/seoul-haneul/src/extract.py` | Calls Open-Meteo Forecast & Air Quality APIs, filters to 6-hour UTC intervals, writes Parquet partitions |
| `/home/khuong/seoul-haneul/src/load_d1.py` | Queries all Bronze Parquet files with DuckDB, removes null/duplicate keys, upserts into Cloudflare D1 |
| `/home/khuong/seoul-haneul/README.md` | Project overview, daily run commands, file map, and beginner DE concepts |

---

## 3. Data Engineering Concepts Learned (Real-World First → Technical Term)

### 1. Why put the project in `~/` instead of `/mnt/c/`?
- **Real-world intuition:** Imagine cooking in your own kitchen (`~/`) versus walking across the street to borrow every ingredient from a neighbor's house (`/mnt/c/`). In WSL, `/mnt/c/` crosses a translation bridge between Linux and Windows on every file read/write, making Git and dozens of small Parquet files noticeably slow.
- **Technical term:** **Native Linux Filesystem (`ext4`) vs. WSL 9P Bridge** — keeping code and Parquet files in `/home/khuong/seoul-haneul` gives full native disk speed and matches how Linux servers and GitHub Actions run in production.

### 2. Why split the pipeline into `extract.py` and `load_d1.py`?
- **Real-world intuition:** When you buy groceries, you put them in the fridge before cooking. If dinner burns, you don't have to drive back to the store — the raw ingredients are still in the fridge. Similarly, if a database upload fails or you change how you clean data, your downloaded snapshots are already safely stored on disk.
- **Technical term:** **ELT & Bronze Layer (Medallion Architecture)** — **Extract** raw data from the source first and land it in a raw **Bronze** zone (`data/bronze/`), then clean and **Load** it downstream.

### 3. Why save `.parquet` files instead of `.csv`?
- **Real-world intuition:** A CSV is like writing a spreadsheet out as plain text on paper: `"10.5"` is just text characters, so every time you reopen it you have to guess whether `"2026-12-12"` is a date or a string, and it wastes space. A Parquet file compresses each column tightly and remembers exact types (numbers stay floats, timestamps stay UTC timestamps).
- **Technical term:** **Columnar Storage (`Apache Parquet`) & Explicit Schema** — `pyarrow` writes typed, compressed columnar files using a fixed `BRONZE_SCHEMA` so every file has identical column types.

### 4. Why organize folders as `city=seoul/date=2026-12-12/raw.parquet`?
- **Real-world intuition:** Instead of throwing a whole year of receipts from 5 cities into one giant shoebox, you sort them into labeled folders by city and date. When you only want Seoul's data from December, you open just those folders instead of digging through everything.
- **Technical term:** **Data Lake Partitioning (Hive-style Partitioning)** — folder names encode partition keys (`city=.../date=...`), allowing engines like DuckDB, Spark, and BigQuery to skip irrelevant folders automatically.

### 5. Why sample every 6 hours instead of every 1 hour?
- **Real-world intuition:** Recording weather every hour fills storage 6× faster without adding much practical value for daily tracking. Sampling at `00:00`, `06:00`, `12:00`, and `18:00` UTC keeps only 4 snapshots per city per day (20 rows/day total across 5 cities), keeping the database super lean while still capturing morning, noon, evening, and night patterns.
- **Technical term:** **Data Granularity & Storage Trade-off** — choosing the right time grain balances analytical detail against storage size and query cost.

### 6. Why use DuckDB between Parquet files and Cloudflare D1?
- **Real-world intuition:** Opening 60 separate Parquet files one by one in Python loops is tedious. DuckDB lets you point one SQL query at all `city=*/date=*/raw.parquet` files at once — like running SQL directly over a whole folder of spreadsheets without installing a heavy local database server.
- **Technical term:** **In-Process OLAP Engine (`DuckDB`) & Window Deduplication** — `QUALIFY ROW_NUMBER() OVER (PARTITION BY city, recorded_at ORDER BY ingested_at DESC) = 1` keeps only the newest record for each `(city, recorded_at)` pair and drops duplicates or null timestamps before anything touches D1.

### 7. What happens if you accidentally run the pipeline 5 times today?
- **Real-world intuition:** If you save a friend's phone number again under the same name, you want it to update their contact — not create 5 duplicate contacts.
- **Technical term:** **Idempotency, Composite Primary Key & Upsert** — `PRIMARY KEY (city, recorded_at)` defines what makes each row unique, `CREATE TABLE IF NOT EXISTS` safely skips recreating the table, and `INSERT OR REPLACE` (**Upsert**) updates existing timestamps and inserts new ones so re-running never duplicates rows.

### 8. Why keep `data/` inside `.gitignore`?
- **Real-world intuition:** Git is a history book for your *recipes* (code), not for every meal you've ever cooked (data files). Committing binary Parquet files every day would bloat the repository forever.
- **Technical term:** **Code vs. Data Separation in Version Control** — Git tracks lightweight text files (`.py`, `.sql`, `.toml`, `.md`), while `data/` stays local and can always be regenerated by running `src/extract.py`.
