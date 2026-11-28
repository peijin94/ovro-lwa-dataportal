"""Data assembled for the /timeline.html coverage timeline.

Three sources are merged per day:

* ``lwa_data.db`` — the portal's indexed catalog: ``datacount`` (frames that are
  actually indexed and visible) and ``spec_daily_fits`` (dynamic spectrum FITS).
* ``timeline_counts.db`` — filesystem counts written by
  ``dbscripts/compute_timeline_counts.py``, which also records Stokes-V images
  the catalog never indexed and days with no files at all.
* ``timeline_annotations.json`` — curated pipeline epochs, campaigns, outages
  and saved events, each entry carrying its own provenance string.

The response is deliberately compact: one record per calendar day with short
keys, plus the annotation lists. Nothing here is inferred silently — a day with
no filesystem count is reported as ``null`` rather than as zero.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from datetime import datetime, timezone

_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
PORTAL_DB = os.environ.get(
    "TIMELINE_PORTAL_DB",
    os.path.join(os.path.dirname(_BACKEND_DIR), "dbscripts", "lwa_data.db"),
)
COUNTS_DB = os.environ.get(
    "TIMELINE_COUNTS_DB",
    os.path.join(os.path.dirname(_BACKEND_DIR), "dbscripts", "timeline_counts.db"),
)
ANNOTATIONS = os.environ.get(
    "TIMELINE_ANNOTATIONS",
    os.path.join(_BACKEND_DIR, "data", "timeline_annotations.json"),
)

CACHE_TTL_SECONDS = 300.0
_cache_lock = threading.Lock()
_cache: dict[str, object] = {"key": None, "value": None}


def _ro(path: str) -> sqlite3.Connection | None:
    if not os.path.isfile(path):
        return None
    try:
        return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5.0)
    except sqlite3.Error:
        return None


def load_annotations() -> dict:
    try:
        with open(ANNOTATIONS, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {"pipeline": [], "campaigns": [], "outages": [], "events": []}
    for key in ("pipeline", "campaigns", "outages", "events"):
        data.setdefault(key, [])
    return data


def build_timeline() -> dict:
    days: dict[str, dict] = {}

    def day(d: str) -> dict:
        return days.setdefault(
            d,
            {
                "d": d,
                "files": None,      # total files in the archive day directory
                "mfs_i": None,      # MFS Stokes-I images on disk
                "mfs_v": None,      # MFS Stokes-V images on disk
                "fch_i": None,
                "fch_v": None,
                "idx_mfs": None,    # frames indexed in the portal catalog
                "idx_fch": None,
                "spec": None,       # dynamic spectrum FITS present (1/0)
                "fits_bytes": None,
            },
        )

    # 1) filesystem counts
    conn = _ro(COUNTS_DB)
    scanned = 0
    if conn is not None:
        try:
            for row in conn.execute(
                "SELECT date, files_total, mfs_i, mfs_v, fch_i, fch_v, spec_fits, spec_bytes FROM day_files"
            ):
                rec = day(row[0])
                rec["files"] = row[1]
                rec["mfs_i"] = row[2]
                rec["mfs_v"] = row[3]
                rec["fch_i"] = row[4]
                rec["fch_v"] = row[5]
                if rec["spec"] is None:
                    rec["spec"] = row[6]
                    rec["fits_bytes"] = row[7]
                scanned += 1
        finally:
            conn.close()

    # 2) portal catalog
    conn = _ro(PORTAL_DB)
    indexed = 0
    if conn is not None:
        try:
            for row in conn.execute(
                "SELECT date, n_img_lev1_mfs, n_img_lev1_fch, n_spec_daily_fits FROM datacount"
            ):
                rec = day(row[0])
                rec["idx_mfs"] = row[1]
                rec["idx_fch"] = row[2]
                if rec["spec"] is None:
                    rec["spec"] = 1 if row[3] else 0
                indexed += 1
            for (d,) in conn.execute("SELECT date FROM spec_daily_fits"):
                rec = day(d)
                if rec["spec"] is None:
                    rec["spec"] = 1
        finally:
            conn.close()

    ordered = [days[k] for k in sorted(days)]
    annotations = load_annotations()

    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "range": {
            "first": ordered[0]["d"] if ordered else None,
            "last": ordered[-1]["d"] if ordered else None,
            "days": len(ordered),
        },
        "sources": {
            "filesystem_days": scanned,
            "catalog_days": indexed,
            "counts_db": os.path.basename(COUNTS_DB),
            "portal_db": os.path.basename(PORTAL_DB),
        },
        # short keys keep the payload small: d/mfs_i/mfs_v/fch_i/fch_v/files/idx_mfs/idx_fch/spec
        "days": ordered,
        "annotations": annotations,
    }


def get_timeline_cached() -> dict:
    key = []
    for path in (PORTAL_DB, COUNTS_DB, ANNOTATIONS):
        try:
            key.append(os.stat(path).st_mtime_ns)
        except OSError:
            key.append(None)
    key = tuple(key) + (int(time.time() // CACHE_TTL_SECONDS),)
    with _cache_lock:
        if _cache["key"] == key and _cache["value"] is not None:
            return _cache["value"]  # type: ignore[return-value]
    value = build_timeline()
    with _cache_lock:
        _cache["key"] = key
        _cache["value"] = value
    return value
