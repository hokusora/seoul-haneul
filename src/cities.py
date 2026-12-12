"""Shared city metadata and sampling schedule configuration for seoul-haneul."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

CITIES = {
    # Original 5 cities: sampled every 6 hours UTC (00:00, 06:00, 12:00, 18:00 UTC)
    "tokyo": {
        "city_name": "Tokyo",
        "country": "Japan",
        "latitude": 35.6762,
        "longitude": 139.6503,
        "local_timezone": "Asia/Tokyo",
        "schedule": "6h_utc",
    },
    "seoul": {
        "city_name": "Seoul",
        "country": "South Korea",
        "latitude": 37.5665,
        "longitude": 126.9780,
        "local_timezone": "Asia/Seoul",
        "schedule": "6h_utc",
    },
    "busan": {
        "city_name": "Busan",
        "country": "South Korea",
        "latitude": 35.1796,
        "longitude": 129.0756,
        "local_timezone": "Asia/Seoul",
        "schedule": "6h_utc",
    },
    "taipei": {
        "city_name": "Taipei",
        "country": "Taiwan",
        "latitude": 25.0330,
        "longitude": 121.5654,
        "local_timezone": "Asia/Taipei",
        "schedule": "6h_utc",
    },
    "hong_kong": {
        "city_name": "Hong Kong",
        "country": "Hong Kong",
        "latitude": 22.3193,
        "longitude": 114.1694,
        "local_timezone": "Asia/Hong_Kong",
        "schedule": "6h_utc",
    },
    # 6 daily cities: sampled once per day at 08:00 local time (DST-aware via ZoneInfo)
    "sapporo": {
        "city_name": "Sapporo",
        "country": "Japan",
        "latitude": 43.0618,
        "longitude": 141.3545,
        "local_timezone": "Asia/Tokyo",
        "schedule": "daily_8am_local",
    },
    "beijing": {
        "city_name": "Beijing",
        "country": "China",
        "latitude": 39.9042,
        "longitude": 116.4074,
        "local_timezone": "Asia/Shanghai",
        "schedule": "daily_8am_local",
    },
    "hcmc": {
        "city_name": "Ho Chi Minh City",
        "country": "Vietnam",
        "latitude": 10.8231,
        "longitude": 106.6297,
        "local_timezone": "Asia/Ho_Chi_Minh",
        "schedule": "daily_8am_local",
    },
    "singapore": {
        "city_name": "Singapore",
        "country": "Singapore",
        "latitude": 1.3521,
        "longitude": 103.8198,
        "local_timezone": "Asia/Singapore",
        "schedule": "daily_8am_local",
    },
    "seattle": {
        "city_name": "Seattle",
        "country": "United States",
        "latitude": 47.6062,
        "longitude": -122.3321,
        "local_timezone": "America/Los_Angeles",
        "schedule": "daily_8am_local",
    },
    "auckland": {
        "city_name": "Auckland",
        "country": "New Zealand",
        "latitude": -36.8485,
        "longitude": 174.7633,
        "local_timezone": "Pacific/Auckland",
        "schedule": "daily_8am_local",
    },
}

DAILY_TARGET_LOCAL_HOUR = 8


def is_scheduled_timestamp(city: str, recorded_at_utc: datetime) -> bool:
    """Return True if a UTC timestamp matches the city's configured sampling schedule."""
    cfg = CITIES.get(city)
    if cfg is None:
        return False

    utc_dt = (
        recorded_at_utc.replace(tzinfo=timezone.utc)
        if recorded_at_utc.tzinfo is None
        else recorded_at_utc.astimezone(timezone.utc)
    )
    if utc_dt.minute != 0:
        return False

    if cfg["schedule"] == "6h_utc":
        return utc_dt.hour % 6 == 0

    local_dt = utc_dt.astimezone(ZoneInfo(cfg["local_timezone"]))
    return local_dt.hour == DAILY_TARGET_LOCAL_HOUR
