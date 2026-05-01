"""
Catalog regenerator for the ContentConfig Explorer.

Inspects every row in explorerba-dev-esd.explorer.Fact_ContentDefinition,
groups by structural shape, and writes data/components.json -- the static
data the HTML app reads.

Variants captured:
  * contentType                                                    (top-level)
  * chartPayload.chartType                                         (per chart)
  * tablePayload.tableType                                         (per table)
  * comboLayout.{primaryPosition, secondaryPosition}               (per combo)
  * tablePayload.columns[].format                                  (cell formats)
  * tablePayload.dataMapping.columnGroups (presence)
  * tablePayload.showRankBadges                                    (presence)
  * kpiPayload.dataMapping.rows[].format                           (kpi row formats)
  * summaryTablePayload.columns[].format                           (summary table formats)
  * any cell-level highlightPositive / highlightNegative
  * conditionalFormat blocks (when present)

For each distinct variant, we capture:
  * one example ContentIdentifier
  * the Page + Section title where that example is wired (if linked)
  * an "all" count of how many definitions share that variant

The output JSON is the single source the HTML catalog reads.

Run:
    python out/contentconfig-explorer/regenerate-catalog.py
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

import pymssql

ROOT = Path(__file__).parent
OUT = ROOT / "data" / "components.json"
ENV_FILE = ROOT / ".env"


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader. Avoids the python-dotenv dependency.

    Recognises KEY=VALUE lines, ignores blanks and lines starting with '#'.
    Surrounding single or double quotes on the value are stripped. Existing
    environment variables win -- a .env file never overrides what the shell
    or the CI runner already set.
    """
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
            value = value[1:-1]
        os.environ.setdefault(key, value)


def _read_db_config() -> tuple[str, str, str, str]:
    """Resolve DB connection parameters from environment variables.

    Order of precedence:
      1. real environment variables (CI / shell)
      2. a .env file alongside this script (developer-local convenience)

    Fails fast with a helpful message if any required value is missing so
    we never silently fall back to a hard-coded default that could leak.
    """
    _load_dotenv(ENV_FILE)
    required = ("DB_HOST", "DB_USER", "DB_PASS", "TARGET_DB")
    values = {key: os.environ.get(key, "").strip() for key in required}
    missing = [key for key, val in values.items() if not val]
    if missing:
        msg = (
            "[!!] Missing required environment variable(s): "
            + ", ".join(missing)
            + "\n     Set them in your shell, or create a .env file next to "
            + "regenerate-catalog.py (see .env.example for the format)."
        )
        raise SystemExit(msg)
    return values["DB_HOST"], values["DB_USER"], values["DB_PASS"], values["TARGET_DB"]


def safe_json(s: str | None):
    if not s:
        return None
    try:
        return json.loads(s)
    except Exception:
        return None


def fetch_dicts(cur):
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def build_pages_index(sections, tabs, section_by_pid):
    """Group every Page -> Section -> Tab into a navigable tree.

    Sections come back keyed by (PageId, SectionId). Tabs only attach to
    Detail sections (TypeCodeId = 4) via PyramidId. Sections and tabs both
    expose ContentIdentifier (may be None / empty). Empty ContentIdentifier
    is preserved so the UI can render "(no content)" markers per the user's
    request to keep gaps visible.
    """
    # Group sections by page
    pages: dict[int, dict] = {}
    sections_by_pageid_sectionid: dict[tuple, dict] = {}
    for s in sections:
        pid = s["PageId"]
        if pid not in pages:
            pages[pid] = {
                "PageId": pid,
                "PageName": s["PageName"],
                "PageTypeId": s["PageTypeId"],
                "sections": [],
            }
        sec_node = {
            "SectionId": s["SectionId"],
            "SectionTitle": s["SectionTitle"],
            "TypeCodeId": s["TypeCodeId"],
            "OrderBy": s["SectionOrderBy"],
            "PyramidId": s["PyramidId"],
            "ContentIdentifier": (s.get("ContentIdentifier") or "").strip() or None,
            "tabs": [],
        }
        pages[pid]["sections"].append(sec_node)
        sections_by_pageid_sectionid[(pid, s["SectionId"])] = sec_node

    # Attach tabs to their Detail section (matched via PyramidId on the section row)
    for t in tabs:
        sec_row = section_by_pid.get(t["PyramidId"])
        if not sec_row:
            continue
        sec_node = sections_by_pageid_sectionid.get((sec_row["PageId"], sec_row["SectionId"]))
        if not sec_node:
            continue
        sec_node["tabs"].append({
            "TabId": t["TabId"],
            "TabName": t["TabName"],
            "TabOrderBy": t["TabOrderBy"],
            "SlideNumber": t["SlideNumber"],
            "ContentIdentifier": (t.get("ContentIdentifier") or "").strip() or None,
        })

    # Sort everything for stable rendering
    for p in pages.values():
        p["sections"].sort(key=lambda s: ((s["OrderBy"] is None, s["OrderBy"] or 0), s["SectionId"]))
        for s in p["sections"]:
            s["tabs"].sort(key=lambda t: ((t["TabOrderBy"] is None, t["TabOrderBy"] or 0), t["TabId"]))

    return sorted(pages.values(), key=lambda p: ((p["PageName"] or "").lower(), p["PageId"]))


def main() -> int:
    db_host, db_user, db_pass, target_db = _read_db_config()
    print(f"[i] connecting to {target_db}...")
    with pymssql.connect(server=db_host, user=db_user, password=db_pass, database=target_db, timeout=120) as conn:
        cur = conn.cursor()

        print("[i] pulling all Fact_ContentDefinition rows...")
        cur.execute(
            """SELECT row_sid, ContentIdentifier, ContentName, ContentConfig,
                      DateCreated, DateUpdated, UpdatedBy
               FROM   explorer.Fact_ContentDefinition
               ORDER BY ContentIdentifier"""
        )
        defs = fetch_dicts(cur)
        print(f"[i] {len(defs)} ContentDefinition rows loaded")

        print("[i] pulling Section + SectionEmbed + Page + TabConfig linkages...")
        cur.execute(
            """SELECT s.SectionId, s.Title AS SectionTitle, s.TypeCodeId, s.PyramidId,
                      s.OrderBy AS SectionOrderBy, s.ContentIdentifier,
                      se.PageId, p.PageName, p.PageTypeId,
                      se.ParentSectionId
               FROM   explorer.Dim_Section          s
               INNER JOIN explorer.Dim_SectionEmbed se ON se.SectionId = s.SectionId
               INNER JOIN explorer.Dim_Page         p  ON p.PageId     = se.PageId"""
        )
        sections = fetch_dicts(cur)

        cur.execute(
            """SELECT tc.TabId, tc.TabName, tc.PyramidId, tc.OrderBy AS TabOrderBy,
                      tc.SlideNumber, tc.ContentIdentifier
               FROM   explorer.Dim_TabConfig tc"""
        )
        tabs = fetch_dicts(cur)

    # Build CI -> usage list
    usage: dict[str, list[dict]] = defaultdict(list)
    for s in sections:
        ci = (s.get("ContentIdentifier") or "").strip()
        if ci:
            usage[ci].append({
                "kind": "section",
                "PageId": s["PageId"],
                "PageName": s["PageName"],
                "PageTypeId": s["PageTypeId"],
                "SectionId": s["SectionId"],
                "SectionTitle": s["SectionTitle"],
                "TypeCodeId": s["TypeCodeId"],
                "OrderBy": s["SectionOrderBy"],
            })
    # Match tabs to a Detail section by PyramidId so we can show the page+section context.
    # Detail sections have TypeCodeId = 4; tab rows are linked to those via PyramidId.
    section_by_pid = {s["PyramidId"]: s for s in sections if s["TypeCodeId"] == 4}
    for t in tabs:
        ci = (t.get("ContentIdentifier") or "").strip()
        sec = section_by_pid.get(t["PyramidId"])
        if ci:
            usage[ci].append({
                "kind": "tab",
                "PageId": sec["PageId"] if sec else None,
                "PageName": sec["PageName"] if sec else None,
                "PageTypeId": sec["PageTypeId"] if sec else None,
                "SectionId": sec["SectionId"] if sec else None,
                "SectionTitle": sec["SectionTitle"] if sec else None,
                "TabId": t["TabId"],
                "TabName": t["TabName"],
                "TabOrderBy": t["TabOrderBy"],
                "SlideNumber": t["SlideNumber"],
            })

    # ------------------------------------------------------------------
    # Pages index: every Page -> Section -> Tab, even when no ContentIdentifier
    # is wired. The Pages & Sections tab in index.html navigates this tree.
    # ------------------------------------------------------------------
    pages_index = build_pages_index(sections, tabs, section_by_pid)

    # Now classify every definition
    classified: list[dict] = []
    parse_failures: list[str] = []

    for d in defs:
        ci = d["ContentIdentifier"]
        cc = safe_json(d["ContentConfig"])
        if cc is None:
            parse_failures.append(ci)
            continue

        ct = cc.get("contentType")
        chart = cc.get("chartPayload") or {}
        table = cc.get("tablePayload") or {}
        combo = cc.get("comboLayout") or {}
        kpi   = cc.get("kpiPayload") or {}
        summ  = cc.get("summaryTablePayload") or {}

        chart_type = chart.get("chartType")
        table_type = table.get("tableType")
        combo_pp   = combo.get("primaryPosition")   or combo.get("chartPosition")
        combo_sp   = combo.get("secondaryPosition") or combo.get("tablePosition")

        # Cell formats present
        cell_formats: set[str] = set()
        column_groups_present = False
        rank_badges_present = bool(table.get("showRankBadges"))
        cond_format_present = False
        for col in (table.get("dataMapping") or {}).get("columns") or []:
            fmt = col.get("format")
            if fmt:
                cell_formats.add(fmt)
            if col.get("highlightPositive") or col.get("highlightNegative"):
                cell_formats.add("__hl_pos_neg__")
            if col.get("conditionalFormat"):
                cond_format_present = True
        if (table.get("dataMapping") or {}).get("columnGroups"):
            column_groups_present = True

        kpi_row_formats: set[str] = set()
        for r in (kpi.get("dataMapping") or {}).get("rows") or []:
            if r.get("format"):
                kpi_row_formats.add(r["format"])

        summ_col_formats: set[str] = set()
        for c in (summ.get("dataMapping") or {}).get("columns") or []:
            if c.get("format"):
                summ_col_formats.add(c["format"])

        # Build a structural variant key (the catalog "row")
        variant = {
            "contentType": ct,
            "chartType":   chart_type,
            "tableType":   table_type,
            "comboPrimary":   combo_pp,
            "comboSecondary": combo_sp,
        }
        # Make a stable string key for grouping
        variant_key = "|".join(f"{k}={v}" for k, v in sorted(variant.items()))

        classified.append({
            "ContentIdentifier": ci,
            "ContentName":       d["ContentName"],
            "row_sid":           d["row_sid"],
            "DateUpdated":       str(d["DateUpdated"]),
            "UpdatedBy":         d["UpdatedBy"],
            "variant":           variant,
            "variant_key":       variant_key,
            "cell_formats":      sorted(cell_formats),
            "column_groups":     column_groups_present,
            "rank_badges":       rank_badges_present,
            "conditional_format": cond_format_present,
            "kpi_row_formats":   sorted(kpi_row_formats),
            "summary_col_formats": sorted(summ_col_formats),
            "raw_config":        cc,
            "usage":             usage.get(ci, []),
        })

    # Group into variants for the catalog sidebar
    variants: dict[str, dict] = {}
    for c in classified:
        key = c["variant_key"]
        if key not in variants:
            variants[key] = {
                "variant":            c["variant"],
                "variant_key":        key,
                "count":              0,
                "examples":           [],   # list of {CI, Name, page+section}
                "all_cell_formats":   set(),
                "all_kpi_formats":    set(),
                "all_summ_formats":   set(),
                "any_column_groups":  False,
                "any_rank_badges":    False,
                "any_conditional":    False,
            }
        v = variants[key]
        v["count"] += 1
        if len(v["examples"]) < 5:
            best_use = (c["usage"] or [None])[0]
            v["examples"].append({
                "ContentIdentifier": c["ContentIdentifier"],
                "ContentName":       c["ContentName"],
                "row_sid":           c["row_sid"],
                "page":               best_use["PageName"]    if best_use else None,
                "section":            best_use["SectionTitle"] if best_use else None,
                "tabName":            (best_use or {}).get("TabName") if best_use else None,
            })
        v["all_cell_formats"].update(c["cell_formats"])
        v["all_kpi_formats"].update(c["kpi_row_formats"])
        v["all_summ_formats"].update(c["summary_col_formats"])
        v["any_column_groups"] |= c["column_groups"]
        v["any_rank_badges"]   |= c["rank_badges"]
        v["any_conditional"]   |= c["conditional_format"]

    # Convert sets to sorted lists for JSON
    variants_list = []
    for v in variants.values():
        v["all_cell_formats"] = sorted(v["all_cell_formats"])
        v["all_kpi_formats"]  = sorted(v["all_kpi_formats"])
        v["all_summ_formats"] = sorted(v["all_summ_formats"])
        variants_list.append(v)
    variants_list.sort(key=lambda v: (v["variant"]["contentType"] or "", v["variant"]["chartType"] or "", v["variant"]["tableType"] or ""))

    # Aggregates for the "About / Reference" tab
    aggregates = {
        "contentType":        sorted({c["variant"]["contentType"]   for c in classified if c["variant"]["contentType"]}),
        "chartType":          sorted({c["variant"]["chartType"]     for c in classified if c["variant"]["chartType"]}),
        "tableType":          sorted({c["variant"]["tableType"]     for c in classified if c["variant"]["tableType"]}),
        "comboPositions":     sorted({(c["variant"]["comboPrimary"], c["variant"]["comboSecondary"]) for c in classified if c["variant"]["comboPrimary"] or c["variant"]["comboSecondary"]}),
        "cellFormats":        sorted({fmt for c in classified for fmt in c["cell_formats"]}),
        "kpiRowFormats":      sorted({fmt for c in classified for fmt in c["kpi_row_formats"]}),
        "summaryColFormats":  sorted({fmt for c in classified for fmt in c["summary_col_formats"]}),
        "anyColumnGroups":    any(c["column_groups"] for c in classified),
        "anyRankBadges":      any(c["rank_badges"] for c in classified),
        "anyConditional":     any(c["conditional_format"] for c in classified),
    }

    payload = {
        "generated_at":     dt.datetime.now(dt.timezone.utc).isoformat(),
        "source_db":        target_db,
        "total_definitions":len(defs),
        "parse_failures":   parse_failures,
        "aggregates":       aggregates,
        "pages_index":      pages_index,
        "variants":         variants_list,
        "all_definitions":  [
            {
                "ContentIdentifier": c["ContentIdentifier"],
                "ContentName":       c["ContentName"],
                "row_sid":           c["row_sid"],
                "variant":           c["variant"],
                "variant_key":       c["variant_key"],
                "cell_formats":      c["cell_formats"],
                "column_groups":     c["column_groups"],
                "rank_badges":       c["rank_badges"],
                "conditional_format":c["conditional_format"],
                "usage":             c["usage"],
                "raw_config":        c["raw_config"],
            }
            for c in classified
        ],
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    print(f"[ok] wrote {OUT} ({OUT.stat().st_size:,} bytes)")
    print(f"[ok] {len(variants_list)} distinct variants across {len(defs)} definitions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
