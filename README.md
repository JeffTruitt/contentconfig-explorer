# ContentConfig Explorer

A standalone tool to **browse**, **build**, and **analyse** the `Fact_ContentDefinition.ContentConfig` JSON shapes used by the Empyrean Explorer Angular frontend.

The catalog is sourced **directly from the live database** — every variant shown is a real shape currently rendering on a real page in the live application. The skill PRDs (`component-types.md` / `reference.md`) are useful but sometimes diverge from what this DB's renderer actually accepts; this tool always wins ties because it reflects observed reality.

## Tabs

| Tab | What it does |
|---|---|
| **Catalog** | All distinct ContentConfig variants discovered in the DB. Sidebar lists them grouped by `contentType`; the detail panel shows the example JSON, every documented attribute, every place the variant is used, and a slot for a screenshot. |
| **Pages & Sections** | The opposite navigation: pick a Page → Section → Tab from the tree on the left and see the exact ContentConfig that renders there. Sections / tabs without a wired `ContentIdentifier` get a `NO CONTENT` badge. |
| **Builder** | Pick a `contentType`, tick attributes and chart/table options, and the JSON output updates live. Click "Fetch from live API" to auto-prefill `categoryField` / `valueField` / `columns[]` from a registered Data Component dataset's actual schema. Copy or download the result. |
| **Analyser** | Paste a ContentConfig JSON (or load one from the catalog) and get an attribute breakdown, structural validation, and — if the live API is reachable — field-name validation against the actual dataset schema. The fastest way to catch the most common cause of "Unable to load content" (a `sourceField` / `categoryField` / `valueField` that doesn't exist in the dataset). |
| **Reference** | Stats, where the data came from, how to refresh, top-level discriminator cheat sheet. |

The detail panes on Catalog and Pages & Sections each have **Copy**, **Open in Builder**, and **Open in Analyser** buttons so you can clone an existing ContentConfig as a starting point or jump straight to validation.

---

## Quick start

### Option A — Open the static catalog (no setup)

Double-click `index.html`. Catalog + Pages & Sections + Analyser breakdown all work immediately against the most recently committed `data/components.json` snapshot. **The "Fetch from live API" button and live-validation block in the Analyser are inactive in this mode** — browsers block `file://` origins from calling the Data Component API (CORS).

### Option B — Local server (full features)

Run **either** launcher from the folder:

```powershell
.\start.ps1     # PowerShell
```

```cmd
start.bat       :: cmd
```

Both spin up `python -m http.server` on `http://localhost:8765` and open the browser. The live-API features (dataset schema fetch, field-name validation) work in this mode — the live-status badge in the header turns green.

Stop with `Ctrl+C` in the launcher window.

---

## Refreshing the catalog

The catalog data lives in `data/components.json`. Whenever a ContentDefinition is INSERTed/UPDATEd in the live DB, regenerate it:

### One-time setup

The regenerator reads DB credentials from environment variables. The simplest setup is a `.env` file alongside `regenerate-catalog.py`:

1. Copy `.env.example` to `.env` in this folder.
2. Fill in `DB_HOST`, `DB_USER`, `DB_PASS`, `TARGET_DB`.
3. **`.env` is git-ignored — never commit it.**

Or set the four variables in your shell directly. Real environment variables always win over `.env`, which is convenient in CI.

### Install the one Python dependency

```powershell
pip install -r requirements.txt
```

### Run

```powershell
python regenerate-catalog.py
```

Then hard-refresh the browser (`Ctrl+Shift+R`).

---

## Adding screenshots

`screenshots/INVENTORY.md` lists every variant and where to find one in the live application. To attach a screenshot:

1. Open the live app, navigate to the location listed in the "Where to find one" column.
2. Capture the rendered visual (PNG, lossless, just the component).
3. Save with the **exact filename** from the **Filename** column into `screenshots/`.
4. Reload the catalog page — the screenshot appears automatically.

To regenerate `INVENTORY.md` after a catalog refresh:

```powershell
python _generate_inventory.py
```

---

## Repository layout

| Path | Purpose |
|---|---|
| `index.html` | The single-file application (HTML + CSS + JS embedded). |
| `data/components.json` | Catalog data — generated, machine-written. **Committed**, refreshed by re-running the regenerator. |
| `regenerate-catalog.py` | Re-extracts catalog data from the configured DB. |
| `requirements.txt` | Python dependencies (just `pymssql`). |
| `.env.example` | Template for the local credentials file. |
| `.env` | Real credentials, **git-ignored**. |
| `_generate_inventory.py` | Re-creates `screenshots/INVENTORY.md` from the catalog data. |
| `_inspect_variants.py` | Quick CLI dump of variants — handy for debugging. |
| `screenshots/INVENTORY.md` | Numbered list of every screenshot needed + where to capture each. |
| `screenshots/*.png` | Real captures of each variant. |
| `start.ps1` / `start.bat` | One-click launchers for the local-server mode. |
| `.github/workflows/deploy-pages.yml` | Auto-publishes the static folder to GitHub Pages on push to `main`. |

---

## Hosting on GitHub Pages

This repo is set up to publish to GitHub Pages on every push to `main` via `.github/workflows/deploy-pages.yml`. The deployed site is the static catalog (Mode A). Live-API features won't work on the deployed site (the Data Component API likely doesn't allow the Pages origin) — for live validation, clone the repo and run the launcher locally.

### One-time enable

After you push the repo to GitHub:

1. Repo **Settings** → **Pages** → **Source** = **GitHub Actions**.
2. Push any commit to `main` — the workflow runs automatically.
3. The Pages URL appears under **Settings → Pages → Visit site** once the run completes (usually 1–2 minutes).

---

## Known limitations

- **No write-back to the DB.** The Builder produces JSON; you still wrap it in your own `INSERT`/`UPDATE` against `Fact_ContentDefinition` and the linkage tables.
- **CORS in static mode.** `file://` and the deployed Pages origin can't call the Data Component API in any browser. Use the local launcher for full functionality.
- **The "Reference" tab is intentionally light** — for deep schema docs see the report-creation skill's `component-types.md` and `reference.md`. This tool focuses on what's actually rendering.
- **Unwired definitions** (no Page+Section linkage) appear in the catalog with `(unwired)` in the usage row. They're real ContentDefinitions sitting in the DB unused — useful for stealing JSON shapes, not for finding live screenshots.

---

## Built for / regenerated against

- Source DB: configured via `TARGET_DB` env var (default expectation: a `Fact_ContentDefinition` schema in an Azure SQL DB).
- Live API: `https://edp-data-component.azurewebsites.net/api`
- Catalog snapshot timestamp + counts visible at the bottom of the **Reference** tab.
