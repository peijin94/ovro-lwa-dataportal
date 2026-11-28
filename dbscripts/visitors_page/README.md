# Visitor statistics page

Generates `frontend/public/visitors.html` — the single-file dashboard served at
<https://ovsa.njit.edu/lwa/visitors.html>. The page has no runtime dependencies:
inline CSS/JS, an inline SVG world map, and one JSON call to
`/lwa/portal/visitors/stats`.

## Pieces

| Piece | Role |
|---|---|
| `backend/visitors.py` | existing logging of every front-page visit into `backend/visitors.db` |
| `dbscripts/enrich_visitors_geo.py` | resolves visit IPs to country/city with a local DB-IP Lite database, writing the side table `backend/visitors_geo.db` (never touches `visitors.db`) |
| `backend/visitors_stats.py` | aggregates visits + geolocation into the dashboard JSON; no IP ever leaves it |
| `backend/routes/portal.py` | exposes `GET /portal/visitors/stats` |
| `backend/main.py` | serves `/visitors.html` from the built frontend |
| `dbscripts/visitors_page/build_world_map.py` | turns Natural Earth 110m country outlines into simplified SVG paths (`world.json`) |
| `dbscripts/visitors_page/build_visitors_page.py` | assembles `visitors.html` from the template plus `world.json` |

## Regenerating after an edit

```bash
cd /home/peijin/ovro-lwa-dataportal/dbscripts/visitors_page
python3 build_world_map.py world.json            # only when the map itself changes
python3 build_visitors_page.py world.json ../../frontend/public/visitors.html

cd /home/peijin/ovro-lwa-dataportal/frontend
npm run build                                    # copies public/visitors.html into dist/
```

The backend route serves `dist/visitors.html`, so a rebuild is required after
regenerating; no service restart is needed for the page itself.

## Refreshing geolocation

Only IPs not already cached are resolved, so a daily run is cheap:

```bash
/home/peijin/ovsa-portal-backfill/geo/venv/bin/python \
  /home/peijin/ovro-lwa-dataportal/dbscripts/enrich_visitors_geo.py
```

Interpreter and database live outside the repo (they are ~130 MB):

- `/home/peijin/ovsa-portal-backfill/geo/venv` — venv with `maxminddb`
- `/home/peijin/ovsa-portal-backfill/geo/dbip-city-lite.mmdb` — DB-IP City Lite, refreshed monthly from
  <https://download.db-ip.com/free/dbip-city-lite-YYYY-MM.mmdb.gz>

Without them the page still renders: `geo_available` is false and everything
falls into an "Unknown" country bucket.

## Notes

- Nothing here publishes an IP address. The API returns only counts and
  country/city aggregates.
- Bots are classified from the user-agent string (`BOT_FAMILIES` in
  `backend/visitors_stats.py`); the page defaults to people-only and lets a
  reader switch to all traffic.
- `visitors_geo.db` is gitignored (`*.db`); it is a rebuildable cache.
- Attribution required by the data licences is in the page footer: DB-IP
  (CC BY 4.0) and Natural Earth (public domain).
