-- Ready-to-run analytical SQL queries for seoul-haneul (Cloudflare D1)
-- Run any query with:
--   npx wrangler d1 execute seoul-haneul --remote --command "<SQL>"

-- 1) Latest weather & air quality snapshot per city (Star Schema join)
SELECT
    c.city_name,
    c.country,
    w.recorded_at,
    w.temperature_2m AS temp_c,
    w.relative_humidity_2m AS humidity_pct,
    w.pm2_5,
    w.aqi_category,
    w.uv_index
FROM hourly_weather w
JOIN dim_city c ON w.city = c.city
WHERE w.recorded_at = (SELECT MAX(recorded_at) FROM hourly_weather WHERE pm2_5 IS NOT NULL)
ORDER BY w.pm2_5 DESC;

-- 2) Daily city summary from the Gold view (most recent 10 city-days)
SELECT
    obs_date_utc,
    city_name,
    avg_temp_c,
    total_precip_mm,
    avg_pm2_5,
    max_uv_index
FROM gold_daily_city_summary
ORDER BY obs_date_utc DESC, avg_pm2_5 DESC
LIMIT 10;

-- 3) Air quality category distribution by city (how often is air Good vs Unhealthy?)
SELECT
    c.city_name,
    w.aqi_category,
    COUNT(*) AS snapshots,
    ROUND(AVG(w.pm2_5), 1) AS avg_pm2_5
FROM hourly_weather w
JOIN dim_city c ON w.city = c.city
WHERE w.aqi_category != 'Unknown'
GROUP BY c.city_name, w.aqi_category
ORDER BY c.city_name, avg_pm2_5 DESC;

-- 4) Rain vs. PM2.5 effect (does rainfall coincide with cleaner air?)
SELECT
    c.city_name,
    CASE WHEN COALESCE(w.precipitation, 0) > 0 THEN 'Rainy' ELSE 'Dry' END AS weather_state,
    COUNT(*) AS snapshots,
    ROUND(AVG(w.pm2_5), 1) AS avg_pm2_5
FROM hourly_weather w
JOIN dim_city c ON w.city = c.city
WHERE w.pm2_5 IS NOT NULL
GROUP BY c.city_name, weather_state
ORDER BY c.city_name, weather_state;
