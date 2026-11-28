#!/usr/bin/env python3
"""Resolve visitor IPs to countries/cities with a local DB-IP Lite database.

Writes a side table (``visitors_geo.db``) instead of touching ``visitors.db``,
so the portal's own logging schema stays untouched and the enrichment can be
re-run or deleted without affecting visit history.

Run with the geo interpreter (maxminddb is only installed there):

    /home/peijin/ovsa-portal-backfill/geo/venv/bin/python \
        dbscripts/enrich_visitors_geo.py --limit 5000

Re-running is cheap: IPs already in the cache are skipped, so a daily timer
only resolves the handful of new addresses.
"""

from __future__ import annotations

import argparse
import ipaddress
import os
import sqlite3
import sys
from datetime import datetime, timezone

DEFAULT_VISITS_DB = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend", "visitors.db"
)
DEFAULT_GEO_DB = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend", "visitors_geo.db"
)
DEFAULT_MMDB = "/home/peijin/ovsa-portal-backfill/geo/dbip-city-lite.mmdb"

SCHEMA = """
CREATE TABLE IF NOT EXISTS visits_geo (
    ip TEXT PRIMARY KEY,
    iso_code TEXT,
    country TEXT,
    city TEXT,
    lat REAL,
    lon REAL,
    net_type TEXT,
    resolved_at TEXT NOT NULL
)
"""


def _is_public(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return addr.is_global


def _name(node) -> str:
    """Pull the English name out of a DB-IP ``names`` mapping."""
    if not isinstance(node, dict):
        return ""
    names = node.get("names") or {}
    if isinstance(names, dict):
        return names.get("en") or next(iter(names.values()), "") or ""
    return ""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--visits-db", default=os.environ.get("VISITORS_DB_PATH", DEFAULT_VISITS_DB))
    ap.add_argument("--geo-db", default=DEFAULT_GEO_DB)
    ap.add_argument("--mmdb", default=DEFAULT_MMDB)
    ap.add_argument("--limit", type=int, default=0, help="max IPs to resolve this run (0 = all)")
    args = ap.parse_args()

    try:
        import maxminddb
    except ImportError:
        print("maxminddb is required; run with the geo venv interpreter", file=sys.stderr)
        return 2

    if not os.path.isfile(args.mmdb):
        print(f"database not found: {args.mmdb}", file=sys.stderr)
        return 2

    visits = sqlite3.connect(f"file:{args.visits_db}?mode=ro", uri=True)
    geo = sqlite3.connect(args.geo_db, timeout=30.0)
    geo.execute(SCHEMA)
    geo.commit()

    known = {row[0] for row in geo.execute("SELECT ip FROM visits_geo")}
    pending = [
        ip
        for (ip,) in visits.execute("SELECT DISTINCT ip FROM visits WHERE ip IS NOT NULL AND ip != ''")
        if ip not in known
    ]
    pending.sort()
    if args.limit:
        pending = pending[: args.limit]

    print(f"distinct IPs pending resolution: {len(pending)}")

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = []
    private = 0
    unresolved = 0
    with maxminddb.open_database(args.mmdb) as reader:
        for ip in pending:
            if not _is_public(ip):
                private += 1
                rows.append((ip, None, "Private / reserved", None, None, None, "private", stamp))
                continue
            rec = reader.get(ip) or {}
            if not rec:
                unresolved += 1
                rows.append((ip, None, "Unknown", None, None, None, None, stamp))
                continue
            country = rec.get("country") or {}
            location = rec.get("location") or {}
            rows.append(
                (
                    ip,
                    country.get("iso_code"),
                    _name(country) or "Unknown",
                    _name(rec.get("city")) or None,
                    location.get("latitude"),
                    location.get("longitude"),
                    "public",
                    stamp,
                )
            )

    geo.executemany(
        "INSERT OR REPLACE INTO visits_geo "
        "(ip, iso_code, country, city, lat, lon, net_type, resolved_at) VALUES (?,?,?,?,?,?,?,?)",
        rows,
    )
    geo.commit()
    total = geo.execute("SELECT COUNT(*) FROM visits_geo").fetchone()[0]
    print(f"resolved {len(rows)} IPs this run ({private} private/reserved, {unresolved} unknown); cache now {total}")
    geo.close()
    visits.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
