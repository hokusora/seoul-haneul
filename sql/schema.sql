-- Mini Star Schema for seoul-haneul (Cloudflare D1 / SQLite)
-- 1) Dimension table: static city metadata
CREATE TABLE IF NOT EXISTS dim_city (
    city TEXT PRIMARY KEY,
    city_name TEXT NOT NULL,
    country TEXT NOT NULL,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    local_timezone TEXT NOT NULL
);

INSERT OR REPLACE INTO dim_city (city, city_name, country, latitude, longitude, local_timezone) VALUES
    ('tokyo',     'Tokyo',            'Japan',         35.6762,  139.6503, 'Asia/Tokyo'),
    ('seoul',     'Seoul',            'South Korea',   37.5665,  126.9780, 'Asia/Seoul'),
    ('busan',     'Busan',            'South Korea',   35.1796,  129.0756, 'Asia/Seoul'),
    ('taipei',    'Taipei',           'Taiwan',        25.0330,  121.5654, 'Asia/Taipei'),
    ('hong_kong', 'Hong Kong',        'Hong Kong',     22.3193,  114.1694, 'Asia/Hong_Kong'),
    ('sapporo',   'Sapporo',          'Japan',         43.0618,  141.3545, 'Asia/Tokyo'),
    ('beijing',   'Beijing',          'China',         39.9042,  116.4074, 'Asia/Shanghai'),
    ('hcmc',      'Ho Chi Minh City', 'Vietnam',       10.8231,  106.6297, 'Asia/Ho_Chi_Minh'),
    ('singapore', 'Singapore',        'Singapore',      1.3521,  103.8198, 'Asia/Singapore'),
    ('seattle',   'Seattle',          'United States', 47.6062, -122.3321, 'America/Los_Angeles'),
    ('auckland',  'Auckland',         'New Zealand',  -36.8485,  174.7633, 'Pacific/Auckland');

-- 2) Fact table: weather & air quality observations (6h UTC or daily 08:00 local)
-- Composite primary key (city, recorded_at) guarantees idempotent upserts.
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
    aqi_category TEXT,
    ingested_at TEXT NOT NULL,
    PRIMARY KEY (city, recorded_at),
    FOREIGN KEY (city) REFERENCES dim_city(city)
);

-- 3) Gold analytical view: zero-storage daily rollups joined with dim_city
CREATE VIEW IF NOT EXISTS gold_daily_city_summary AS
SELECT
    w.city,
    c.city_name,
    c.country,
    substr(w.recorded_at, 1, 10) AS obs_date_utc,
    COUNT(*) AS snapshots,
    ROUND(AVG(w.temperature_2m), 1) AS avg_temp_c,
    ROUND(MIN(w.temperature_2m), 1) AS min_temp_c,
    ROUND(MAX(w.temperature_2m), 1) AS max_temp_c,
    ROUND(SUM(COALESCE(w.precipitation, 0)), 2) AS total_precip_mm,
    ROUND(AVG(w.pm2_5), 1) AS avg_pm2_5,
    ROUND(MAX(w.pm2_5), 1) AS max_pm2_5,
    ROUND(MAX(w.uv_index), 2) AS max_uv_index
FROM hourly_weather w
JOIN dim_city c ON w.city = c.city
GROUP BY w.city, c.city_name, c.country, substr(w.recorded_at, 1, 10);
