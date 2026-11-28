#!/usr/bin/env python3
"""Build a compact inline SVG world map (ISO-A2 keyed) for visitors.html.

Source: Natural Earth 110m admin-0 countries (public domain).
Output: JSON list of {iso, name, d} paths in an equirectangular projection,
simplified so the whole map embeds in a few tens of KB with no CDN.
"""

from __future__ import annotations

import json
import math
import sys
import urllib.request

SRC = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/ne_110m_admin_0_countries.geojson"
W, H = 1000.0, 500.0
TOL = 0.28          # simplification tolerance in degrees
MIN_RING_AREA = 0.8  # drop specks smaller than this (deg^2) to keep size down

# Natural Earth leaves ISO_A2 as "-99" for these; DB-IP returns proper codes.
ISO_BY_NAME = {
    "France": "FR",
    "Norway": "NO",
    "Somaliland": "SO",
    "Kosovo": "XK",
    "N. Cyprus": "CY",
    "Northern Cyprus": "CY",
}


def project(lon: float, lat: float) -> tuple[float, float]:
    return ((lon + 180.0) / 360.0 * W, (90.0 - lat) / 180.0 * H)


def ring_area(pts: list[tuple[float, float]]) -> float:
    s = 0.0
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        s += x1 * y2 - x2 * y1
    return abs(s) / 2.0


def dp(points: list[tuple[float, float]], tol: float) -> list[tuple[float, float]]:
    """Douglas-Peucker on (lon, lat)."""
    if len(points) < 3:
        return points
    stack = [(0, len(points) - 1)]
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    while stack:
        start, end = stack.pop()
        (x1, y1), (x2, y2) = points[start], points[end]
        dx, dy = x2 - x1, y2 - y1
        norm = math.hypot(dx, dy)
        best, best_i = -1.0, -1
        for i in range(start + 1, end):
            px, py = points[i]
            if norm == 0:
                dist = math.hypot(px - x1, py - y1)
            else:
                dist = abs(dy * px - dx * py + x2 * y1 - y2 * x1) / norm
            if dist > best:
                best, best_i = dist, i
        if best > tol and best_i > 0:
            keep[best_i] = True
            stack.append((start, best_i))
            stack.append((best_i, end))
    return [p for p, k in zip(points, keep) if k]


def rings_of(geom: dict) -> list[list[tuple[float, float]]]:
    if geom["type"] == "Polygon":
        return [geom["coordinates"][0]]
    out = []
    for poly in geom["coordinates"]:
        out.append(poly[0])
    return out


def main() -> int:
    out_path = sys.argv[1] if len(sys.argv) > 1 else "world.json"
    src_path = sys.argv[2] if len(sys.argv) > 2 else ""
    if src_path:
        with open(src_path, encoding="utf-8") as fh:
            data = json.load(fh)
    else:
        with urllib.request.urlopen(SRC, timeout=120) as fh:
            data = json.load(fh)

    features = []
    total_pts = 0
    for feat in data["features"]:
        props = feat["properties"]
        iso = (props.get("ISO_A2") or props.get("ISO_A2_EH") or "").upper()
        name = props.get("NAME") or props.get("ADMIN") or ""
        if name in ("Antarctica",):
            continue
        if iso in ("", "-99"):
            iso = ISO_BY_NAME.get(name, "")
        pieces = []
        for ring in rings_of(feat["geometry"]):
            pts = [(float(x), float(y)) for x, y in ring]
            if len(pts) < 4:
                continue
            if ring_area(pts) < MIN_RING_AREA:
                continue
            simp = dp(pts, TOL)
            if len(simp) < 4:
                continue
            pieces.append(simp)
        if not pieces:
            continue
        d = []
        for simp in pieces:
            xy = [project(lon, lat) for lon, lat in simp]
            d.append("M" + " ".join(f"{x:.1f},{y:.1f}" for x, y in xy) + "Z")
            total_pts += len(xy)
        features.append({"iso": iso, "name": name, "d": "".join(d)})

    payload = {"w": W, "h": H, "countries": features}
    text = json.dumps(payload, separators=(",", ":"))
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(f"countries: {len(features)}  points: {total_pts}  bytes: {len(text)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
