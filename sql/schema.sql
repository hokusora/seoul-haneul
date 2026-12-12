-- Idempotent schema for weather and air quality observations (sampled every 6 hours).
-- Composite primary key (city, recorded_at) guarantees one row per city per timestamp.
CREATE TABLE IF NOT EXISTS hourly_weather (
    city TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    temperature_2m REAL,
    relative_humidity_2m REAL,
    precipitation REAL,
    pm2_5 REAL,
    pm10 REAL,
    carbon_monoxide REAL,
    nitrogen_dioxide REAL,
    uv_index REAL,
    ingested_at TEXT NOT NULL,
    PRIMARY KEY (city, recorded_at)
);
