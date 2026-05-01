"""Print a summary of the variants in data/components.json."""
import json
from pathlib import Path

d = json.loads(Path("out/contentconfig-explorer/data/components.json").read_text(encoding="utf-8"))

print(f"\n=== AGGREGATES ===")
for k, v in d["aggregates"].items():
    print(f"  {k}: {v}")

print(f"\n=== {len(d['variants'])} VARIANTS (sorted by count desc) ===")
for v in sorted(d["variants"], key=lambda x: -x["count"]):
    var = v["variant"]
    sig = f"contentType={var['contentType']!r:20} chartType={str(var['chartType'])!r:18} tableType={str(var['tableType'])!r:24} comboPrimary={str(var['comboPrimary'])!r:8}"
    flags = []
    if v["any_column_groups"]: flags.append("colGroups")
    if v["any_rank_badges"]:   flags.append("rankBadges")
    if v["any_conditional"]:   flags.append("condFmt")
    print(f"  count={v['count']:4d}  {sig}  formats={v['all_cell_formats']}  flags={flags}")
    for ex in v["examples"][:2]:
        print(f"      ex: CI={ex['ContentIdentifier']:55} page={ex['page']!r}  section={ex['section']!r}  tab={ex['tabName']!r}")
