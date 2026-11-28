"""Aggregate visitor statistics for the public dashboard page.

Reads the portal's own ``visitors.db`` (written by ``backend/visitors.py``) and
optionally the ``visitors_geo.db`` side table produced by
``dbscripts/enrich_visitors_geo.py``. Both are opened read-only.

Privacy: raw IP addresses never leave this module. IPs are used only to count
distinct visitors per day/country; every returned field is an aggregate.

Bot traffic is separated out with a user-agent heuristic so the headline
numbers describe people, while crawlers stay visible and countable.
"""

from __future__ import annotations

import os
import re
import sqlite3
import threading
import time
from collections import Counter
from datetime import datetime, timezone

_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
VISITS_DB = os.environ.get("VISITORS_DB_PATH", os.path.join(_BACKEND_DIR, "visitors.db"))
GEO_DB = os.environ.get("VISITORS_GEO_DB", os.path.join(_BACKEND_DIR, "visitors_geo.db"))

CACHE_TTL_SECONDS = 120.0
_cache_lock = threading.Lock()
_cache: dict[str, object] = {"key": None, "value": None}

# User agents matching this are treated as automated traffic.
BOT_PATTERN = re.compile(
    r"bot\b|bot/|crawl|spider|slurp|scrap|"
    r"python-requests|python-urllib|aiohttp|httpx|curl/|wget|libwww|go-http-client|okhttp|java/|"
    r"headless|phantom|puppeteer|playwright|selenium|"
    r"axiossearch|semrush|ahrefs|bytespider|petalbot|mj12|dotbot|yandex|baiduspider|"
    r"facebookexternalhit|applebot|amazonbot|dataforseo|gptbot|chatgpt|claude|ccbot|"
    r"perplexity|bingpreview|googlebot|google-inspectiontool|bingbot|duckduckbot|"
    r"uptime|monitor|pingdom|statuscake|nagios|zabbix",
    re.IGNORECASE,
)

# Named crawler families, matched in order (first hit wins).
BOT_FAMILIES = (
    ("Googlebot", re.compile(r"googlebot|google-inspectiontool|storebot-google", re.I)),
    ("Bingbot", re.compile(r"bingbot|bingpreview|msnbot", re.I)),
    ("GPTBot (OpenAI)", re.compile(r"gptbot|chatgpt|oai-searchbot", re.I)),
    ("ClaudeBot (Anthropic)", re.compile(r"claude", re.I)),
    ("AhrefsBot", re.compile(r"ahrefs", re.I)),
    ("SemrushBot", re.compile(r"semrush", re.I)),
    ("YandexBot", re.compile(r"yandex", re.I)),
    ("Bytespider", re.compile(r"bytespider", re.I)),
    ("PetalBot", re.compile(r"petalbot", re.I)),
    ("coccocbot", re.compile(r"coccoc", re.I)),
    ("AxioSearch", re.compile(r"axiosearch", re.I)),
    ("Python client", re.compile(r"python-requests|python-urllib|aiohttp|httpx|scrapy", re.I)),
    ("curl / wget", re.compile(r"curl/|wget|libwww", re.I)),
    ("Uptime monitor", re.compile(r"uptime|monitor|pingdom|statuscake|nagios|zabbix", re.I)),
)


def _browser_family(ua: str) -> str:
    """Coarse browser name from a user agent string."""
    if not ua:
        return "Unknown"
    for name, pat in (
        ("Edge", r"Edg/|EdgA/|Edge/"),
        ("Opera", r"OPR/|Opera"),
        ("Samsung Internet", r"SamsungBrowser"),
        ("Firefox", r"Firefox/|FxiOS"),
        ("Chrome", r"Chrome/|CriOS|Chromium"),
        ("Safari", r"Safari/"),
        ("Safari (WebKit)", r"AppleWebKit"),
    ):
        if re.search(pat, ua, re.I):
            return name
    return "Other"


def _os_family(ua: str) -> str:
    if not ua:
        return "Unknown"
    for name, pat in (
        ("iOS", r"iPhone|iPad|iPod"),
        ("Android", r"Android"),
        ("Windows", r"Windows"),
        ("macOS", r"Macintosh|Mac OS X"),
        ("Linux", r"Linux|X11"),
        ("ChromeOS", r"CrOS"),
    ):
        if re.search(pat, ua, re.I):
            return name
    return "Other"


def _bot_family(ua: str) -> str | None:
    for name, pat in BOT_FAMILIES:
        if pat.search(ua):
            return name
    if BOT_PATTERN.search(ua):
        return "Other crawler"
    return None


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{VISITS_DB}?mode=ro", uri=True, timeout=5.0)
    conn.row_factory = sqlite3.Row
    if os.path.isfile(GEO_DB):
        try:
            conn.execute("ATTACH DATABASE ? AS geo", (f"file:{GEO_DB}?mode=ro",))
        except sqlite3.Error:
            pass
    return conn


def _has_geo(conn: sqlite3.Connection) -> bool:
    try:
        conn.execute("SELECT 1 FROM geo.visits_geo LIMIT 1").fetchone()
        return True
    except sqlite3.Error:
        return False


def _with_residual(counter: "Counter[str]", total: int, label: str, limit: int = 12) -> list[dict]:
    """Top-N list plus an explicit remainder, so the list adds up to ``total``."""
    top = [{"name": k, "pageviews": v} for k, v in counter.most_common(limit)]
    listed = sum(item["pageviews"] for item in top)
    if total > listed:
        top.append({"name": label, "pageviews": total - listed})
    return top


def build_stats() -> dict:
    """Return the full dashboard payload (aggregates only)."""
    conn = _connect()
    try:
        geo = _has_geo(conn)
        has_archive = True
        try:
            archived = conn.execute("SELECT archived_count FROM visits_archive WHERE id = 1").fetchone()
            archived = int(archived[0]) if archived else 0
        except sqlite3.Error:
            has_archive = False
            archived = 0

        rows = conn.execute(
            """
            SELECT v.visited_at_utc AS ts,
                   v.ip AS ip,
                   COALESCE(v.user_agent, '') AS ua,
                   {geo_cols}
              FROM visits v
              {geo_join}
             ORDER BY v.visited_at_utc
            """.format(
                geo_cols=(
                    "g.iso_code AS iso, g.country AS country, g.city AS city, g.lat AS lat, g.lon AS lon"
                    if geo
                    else "NULL AS iso, NULL AS country, NULL AS city, NULL AS lat, NULL AS lon"
                ),
                geo_join="LEFT JOIN geo.visits_geo g ON g.ip = v.ip" if geo else "",
            )
        ).fetchall()
    finally:
        conn.close()

    daily: Counter[str] = Counter()
    daily_unique: dict[str, set[str]] = {}
    daily_human: Counter[str] = Counter()
    daily_human_unique: dict[str, set[str]] = {}
    monthly: Counter[str] = Counter()
    hourly: Counter[int] = Counter()
    countries: dict[str, dict] = {}
    cities: Counter[tuple[str, str, str]] = Counter()
    city_uniques: dict[tuple[str, str, str], set[str]] = {}
    city_human: Counter[tuple[str, str, str]] = Counter()
    city_human_uniques: dict[tuple[str, str, str], set[str]] = {}
    platforms: Counter[str] = Counter()
    browsers: Counter[str] = Counter()
    bot_families: Counter[str] = Counter()

    total = human_total = bot_total = 0
    ips: set[str] = set()
    human_ips: set[str] = set()
    first_ts = last_ts = None

    for row in rows:
        ts = row["ts"] or ""
        day = ts[:10]
        month = ts[:7]
        total += 1
        ua = row["ua"] or ""
        ip = row["ip"] or ""
        bot = _bot_family(ua)
        is_bot = bot is not None

        if first_ts is None or ts < first_ts:
            first_ts = ts
        if last_ts is None or ts > last_ts:
            last_ts = ts

        if ip:
            ips.add(ip)

        if is_bot:
            bot_total += 1
            bot_families[bot] += 1
        else:
            human_total += 1
            daily_human[day] += 1
            if ip:
                human_ips.add(ip)
                daily_human_unique.setdefault(day, set()).add(ip)
            platforms[f"{_browser_family(ua)} / {_os_family(ua)}"] += 1
            browsers[_browser_family(ua)] += 1

        daily[day] += 1
        monthly[month] += 1
        if ip:
            daily_unique.setdefault(day, set()).add(ip)

        try:
            hour = int(ts[11:13])
            hourly[hour] += 1
        except (ValueError, IndexError):
            pass

        iso = (row["iso"] or "").upper()
        name = row["country"] or ("Unknown" if geo else "Unknown")
        key = iso or name
        bucket = countries.setdefault(
            key,
            {
                "iso": iso,
                "country": name,
                "pageviews": 0,
                "human_pageviews": 0,
                "bot_pageviews": 0,
                "uniques": set(),
                "human_uniques": set(),
                "lat_sum": 0.0,
                "lon_sum": 0.0,
                "ll_n": 0,
            },
        )
        bucket["pageviews"] += 1
        if is_bot:
            bucket["bot_pageviews"] += 1
        else:
            bucket["human_pageviews"] += 1
            if ip:
                bucket["human_uniques"].add(ip)
        if ip:
            bucket["uniques"].add(ip)
        if row["lat"] is not None and row["lon"] is not None:
            bucket["lat_sum"] += float(row["lat"])
            bucket["lon_sum"] += float(row["lon"])
            bucket["ll_n"] += 1

        if row["city"]:
            ckey = (row["city"], row["country"] or "", iso)
            cities[ckey] += 1
            if ip:
                city_uniques.setdefault(ckey, set()).add(ip)
            if not is_bot:
                city_human[ckey] += 1
                if ip:
                    city_human_uniques.setdefault(ckey, set()).add(ip)

    country_list = []
    for bucket in countries.values():
        n = max(bucket["ll_n"], 1)
        country_list.append(
            {
                "iso": bucket["iso"],
                "country": bucket["country"],
                "pageviews": bucket["pageviews"],
                "human_pageviews": bucket["human_pageviews"],
                "bot_pageviews": bucket["bot_pageviews"],
                "uniques": len(bucket["uniques"]),
                "human_uniques": len(bucket["human_uniques"]),
                "lat": round(bucket["lat_sum"] / n, 3) if bucket["ll_n"] else None,
                "lon": round(bucket["lon_sum"] / n, 3) if bucket["ll_n"] else None,
            }
        )
    country_list.sort(key=lambda c: c["pageviews"], reverse=True)

    days = sorted(daily)
    payload = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "geo_available": geo,
        "source": {
            "first_visit": first_ts,
            "last_visit": last_ts,
            "retained_days": int(os.environ.get("VISITORS_RETAIN_DAYS", "365")),
            "archived_pageviews": archived,
            "has_archive_counter": has_archive,
        },
        "totals": {
            "pageviews": total,
            "cumulative_pageviews": total + archived,
            "unique_ips": len(ips),
            "human_pageviews": human_total,
            "human_unique_ips": len(human_ips),
            "bot_pageviews": bot_total,
            "bot_share": round(bot_total / total, 4) if total else 0.0,
            "days_with_traffic": len(days),
            "countries": len([c for c in country_list if c["iso"]]),
        },
        "daily": [
            {
                "date": d,
                "pageviews": daily[d],
                "uniques": len(daily_unique.get(d, ())),
                "human_pageviews": daily_human.get(d, 0),
                "human_uniques": len(daily_human_unique.get(d, ())),
            }
            for d in days
        ],
        "monthly": [{"month": m, "pageviews": monthly[m]} for m in sorted(monthly)],
        "hourly": [{"hour": h, "pageviews": hourly.get(h, 0)} for h in range(24)],
        "countries": country_list,
        "cities": [
            {
                "city": c,
                "country": country,
                "iso": iso,
                "pageviews": n,
                "uniques": len(city_uniques.get((c, country, iso), ())),
                "human_pageviews": city_human.get((c, country, iso), 0),
                "human_uniques": len(city_human_uniques.get((c, country, iso), ())),
            }
            for (c, country, iso), n in cities.most_common(25)
        ],
        "city_visits_total": sum(city_human.values()),
        "platforms": _with_residual(platforms, human_total, label="Other combinations"),
        "browsers": [{"name": k, "pageviews": v} for k, v in browsers.most_common(10)],
        "bots": [{"name": k, "pageviews": v} for k, v in bot_families.most_common(15)],
    }
    return payload


def get_stats_cached() -> dict:
    """Cached stats; the cache key includes both DB mtimes so fresh visits show up."""
    key = []
    for path in (VISITS_DB, GEO_DB):
        try:
            key.append(os.stat(path).st_mtime_ns)
        except OSError:
            key.append(None)
    key = tuple(key) + (int(time.time() // CACHE_TTL_SECONDS),)
    with _cache_lock:
        if _cache["key"] == key and _cache["value"] is not None:
            return _cache["value"]  # type: ignore[return-value]
    value = build_stats()
    with _cache_lock:
        _cache["key"] = key
        _cache["value"] = value
    return value
