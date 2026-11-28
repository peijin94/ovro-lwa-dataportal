# Data timeline page

Generates `frontend/public/timeline.html` — served at
<https://ovsa.njit.edu/lwa/timeline.html>. One interactive timeline plus three
calendar heatmaps, all in a single self-contained file (inline CSS/JS, no CDN).

## Pieces

| Piece | Role |
|---|---|
| `dbscripts/compute_timeline_counts.py` | walks the level-1 imaging archive one day at a time and counts MFS/FCH Stokes-I and Stokes-V files into `dbscripts/timeline_counts.db` (separate from the portal DB, gitignored) |
| `backend/timeline_stats.py` | merges those counts with `lwa_data.db` (`datacount`, `spec_daily_fits`) and the annotation file; exposes `/portal/timeline/data` |
| `backend/data/timeline_annotations.json` | curated pipeline epochs, campaigns, outages and saved events, each with its evidence string |
| `backend/main.py` | serves `/timeline.html` from the built frontend |
| `dbscripts/timeline_page/build_timeline_page.py` | writes the page |

## Regenerating the page

```bash
cd /home/peijin/ovro-lwa-dataportal/dbscripts/timeline_page
python3 build_timeline_page.py ../../frontend/public/timeline.html
cd ../../frontend && npm run build
```

## Refreshing the file counts

Run after new data lands (only days missing from the cache are scanned):

```bash
/home/peijin/miniconda3/envs/solarml/bin/python \
  /home/peijin/ovro-lwa-dataportal/dbscripts/compute_timeline_counts.py --since 2023-05-01
```

A full first scan of ~1,300 days takes a few minutes on ovsa and yields one
`scandir` per day directory.

## Interpreting the page

- **Coverage strip** — files per day in the archive, coloured by fixed count
  bins shared with both heatmaps: `<100, 100–300, 300–500, 500–700, 700–1,000,
  1,000–1,300, 1,300–1,700, 1,700–2,500, 2,500+`. A given shade therefore means
  the same number of files in every panel. Days before the first recorded file
  are muted ("before operations"), days after the last recorded file are brown
  ("still missing"), and zero-file days inside the operational window are marked
  as gaps.
- **Outages lane** — the curated outage ranges plus any zero-file day inside the
  operational window.
- **Producer / portal lanes** — version epochs, drawn from the two repositories'
  history with the commit hash recorded in each entry.
- **Campaigns, saved events** — bars and markers; hover for the detail and the
  source string.
- **Heatmaps** — one small multiple per calendar year (a single 187-week grid
  would squeeze the month labels to illegibility). Stokes-V starts in 2026-05,
  so earlier years are genuinely empty, not missing rendering.

## Notes

- Stokes-V frames exist on disk but were never indexed by the portal, which is
  why this page reads the filesystem rather than the catalog. Any comparison of
  "indexed" versus "on disk" counts must say which one it means.
- Days that were never scanned return `null` (the page draws them with a hatched
  pattern); they are not silently reported as zero.
