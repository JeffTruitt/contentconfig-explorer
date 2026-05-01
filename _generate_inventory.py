"""
Generates screenshots/INVENTORY.md -- a numbered list of every screenshot we want,
each row mapped to the catalog variant, the example ContentIdentifier, and the page
and section to navigate to in order to find that example in the live application.

Run after regenerate-catalog.py.
"""
from __future__ import annotations
import json
import re
from pathlib import Path

ROOT = Path(__file__).parent
DATA_PATH = ROOT / "data" / "components.json"
OUT       = ROOT / "screenshots" / "INVENTORY.md"


def filename_for(variant_key: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", variant_key)
    s = re.sub(r"^_+|_+$", "", s)
    return s + ".png"


def main() -> int:
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))

    lines = [
        "# Screenshot inventory",
        "",
        f"Generated from `data/components.json` ({data['source_db']}, generated {data['generated_at']}).",
        "",
        f"**{len(data['variants'])} variants** documented. Drop a PNG into `screenshots/` using the exact filename in the **Filename** column and the catalog will auto-display it.",
        "",
        "| # | Filename | contentType | chartType | tableType | combo layout | Where to find one | Example ContentIdentifier |",
        "|---|----------|-------------|-----------|-----------|--------------|-------------------|---------------------------|",
    ]

    sorted_variants = sorted(data["variants"], key=lambda v: -v["count"])

    for i, v in enumerate(sorted_variants, 1):
        var = v["variant"]
        ex  = (v["examples"] or [{}])[0]
        page    = ex.get("page")    or "(unwired)"
        section = ex.get("section") or ""
        tab     = ex.get("tabName") or ""
        where = page
        if section: where += f" › {section}"
        if tab:     where += f" › {tab}"
        combo = ""
        if var.get("comboPrimary") or var.get("comboSecondary"):
            combo = f"{var.get('comboPrimary') or '?'} / {var.get('comboSecondary') or '?'}"
        lines.append(
            "| {n} | `{fn}` | {ct} | {x} | {t} | {co} | {wh} | `{ci}` |".format(
                n=i,
                fn=filename_for(v["variant_key"]),
                ct=var.get("contentType") or "-",
                x=var.get("chartType") or "-",
                t=var.get("tableType") or "-",
                co=combo or "-",
                wh=where,
                ci=ex.get("ContentIdentifier") or "-",
            )
        )

    lines += [
        "",
        "## How to capture",
        "",
        "1. Open the application, navigate to the page listed in **Where to find one**.",
        "2. Click into the section / tab if applicable.",
        "3. Capture the rendered visual at a sensible zoom (whole component, not the whole window).",
        "4. Save as PNG using the exact filename. PNG > JPEG (lossless edges on the catalog UI).",
        "5. Drop into `screenshots/`. The catalog tab auto-detects on next page reload.",
        "",
        "## Skipping a variant",
        "",
        "Some variants in the catalog are server-side only (e.g. `(unwired)` rows have no live placement on any page). Mark these out by leaving the screenshot slot empty -- the catalog renders a placeholder for missing screenshots automatically.",
        "",
    ]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"[ok] wrote {OUT} -- {len(sorted_variants)} variants documented")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
