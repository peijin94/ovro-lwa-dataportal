#!/usr/bin/env python3
"""Count imaging and spectrum files per day for the timeline page.

The portal database records indexed Stokes-I frames, but the archive also holds
Stokes-V images that were never indexed, and "no files at all" is only visible
on the filesystem. This walks one directory level per day and stores the counts
in a side database, so the page can show coverage, outages and polarisation
availability without the API touching 5M directory entries per request.

Run on ovsa (the archive is mounted there):

    /home/peijin/miniconda3/envs/solarml/bin/python \
        dbscripts/compute_timeline_counts.py --since 2023-05-02

Re-running only touches days missing from the cache unless --force is given.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from datetime import date, datetime, timedelta, timezone

IMG_LEV1 = "/nas7/ovro-lwa-data/hdf/slow/lev1"
SPEC_FITS = "/nas8/lwa/spec_v2/fits"
DEFAULT_DB = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dbscripts", "timeline_counts.db"
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS day_files (
    date        TEXT PRIMARY KEY,
    files_total INTEGER NOT NULL,
    mfs_i       INTEGER NOT NULL,
    mfs_v       INTEGER NOT NULL,
    fch_i       INTEGER NOT NULL,
    fch_v       INTEGER NOT NULL,
    spec_fits   INTEGER NOT NULL,
    spec_bytes  INTEGER NOT NULL,
    scanned_utc TEXT NOT NULL
)
"""


def count_day(root: str, day: date) -> dict:
    path = os.path.join(root, day.strftime("%Y"), day.strftime("%m"), day.strftime("%d"))
    mfs_i = mfs_v = fch_i = fch_v = total = 0
    if os.path.isdir(path):
        try:
            with os.scandir(path) as it:
                for entry in it:
                    name = entry.name
                    total += 1
                    if name.endswith("image_I.hdf"):
                        if "lev1_mfs" in name:
                            mfs_i += 1
                        elif "lev1_fch" in name:
                            fch_i += 1
                    elif name.endswith("image_V.hdf"):
                        if "lev1_mfs" in name:
                            mfs_v += 1
                        elif "lev1_fch" in name:
                            fch_v += 1
        except OSError as exc:
            print(f"[WARN] {day}: {exc}", file=sys.stderr)

    fits = os.path.join(SPEC_FITS, day.strftime("%Y%m%d") + ".fits")
    spec_fits = 1 if os.path.isfile(fits) else 0
    spec_bytes = 0
    if spec_fits:
        try:
            spec_bytes = os.path.getsize(fits)
        except OSError:
            spec_bytes = 0

    return {
        "files_total": total,
        "mfs_i": mfs_i,
        "mfs_v": mfs_v,
        "fch_i": fch_i,
        "fch_v": fch_v,
        "spec_fits": spec_fits,
        "spec_bytes": spec_bytes,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--since", default="2023-05-01")
    ap.add_argument("--until", default=datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--img-root", default=IMG_LEV1)
    args = ap.parse_args()

    if not os.path.isdir(args.img_root):
        print(f"imaging archive not found: {args.img_root}", file=sys.stderr)
        return 2

    conn = sqlite3.connect(args.db, timeout=30.0)
    conn.execute(SCHEMA)
    conn.commit()

    start = date.fromisoformat(args.since)
    end = date.fromisoformat(args.until)
    known = set()
    if not args.force:
        known = {r[0] for r in conn.execute("SELECT date FROM day_files")}

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    pending = []
    d = start
    while d <= end:
        iso = d.isoformat()
        if args.force or iso not in known:
            pending.append(d)
        d += timedelta(days=1)

    print(f"scanning {len(pending)} days ({args.since} .. {args.until})")
    rows = []
    empty = 0
    for i, day in enumerate(pending, 1):
        counts = count_day(args.img_root, day)
        if counts["files_total"] == 0:
            empty += 1
        rows.append((day.isoformat(), counts["files_total"], counts["mfs_i"], counts["mfs_v"],
                     counts["fch_i"], counts["fch_v"], counts["spec_fits"], counts["spec_bytes"], stamp))
        if i % 200 == 0:
            print(f"  {i}/{len(pending)} …", flush=True)

    conn.executemany(
        "INSERT OR REPLACE INTO day_files (date, files_total, mfs_i, mfs_v, fch_i, fch_v, "
        "spec_fits, spec_bytes, scanned_utc) VALUES (?,?,?,?,?,?,?,?,?)",
        rows,
    )
    conn.commit()

    tot = conn.execute("SELECT COUNT(*) FROM day_files").fetchone()[0]
    covered = conn.execute("SELECT COUNT(*) FROM day_files WHERE files_total > 0").fetchone()[0]
    vpol = conn.execute("SELECT COUNT(*) FROM day_files WHERE mfs_v > 0").fetchone()[0]
    fits = conn.execute("SELECT COUNT(*) FROM day_files WHERE spec_fits > 0").fetchone()[0]
    print(f"done: {len(rows)} days scanned ({empty} empty), cache holds {tot} days")
    print(f"  with imaging files: {covered} | with MFS Stokes-V: {vpol} | with spectrum FITS: {fits}")
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
