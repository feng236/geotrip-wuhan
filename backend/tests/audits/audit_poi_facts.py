import argparse
from datetime import date, timedelta

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.services.pois import load_seed_pois


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review-days", type=int, default=180)
    args = parser.parse_args()
    if args.review_days < 1:
        parser.error("--review-days 必须大于 0")
    cutoff = date.today() - timedelta(days=args.review_days)
    seeds = load_seed_pois()
    pending = 0
    for poi in seeds:
        facts = poi["poiFacts"]
        if poi["category"] in {"FOOD", "BREAKFAST", "HOTEL"}:
            continue
        results = []
        for field, label in (("ticket", "门票"), ("reservation", "预约"), ("access", "入口")):
            fact = facts[field] or {}
            source = fact.get("source")
            checked_on = fact.get("checkedOn") or (source.get("checkedOn") if isinstance(source, dict) else None)
            try:
                checked = date.fromisoformat(checked_on or "")
            except ValueError:
                checked = None
            if not source or not checked or fact.get("status") in {"reference", "unknown"}:
                results.append(f"{label}待核实")
            elif checked < cutoff:
                results.append(f"{label}复核过期（{checked}）")
        if results:
            pending += 1
            print(f'{poi["amap_poi_id"]}\t{poi["name"]}\t{"、".join(results)}')
    print(f"共 {len(seeds)} 个入库点位，{pending} 个景点仍有待核实或需复查的字段。")


if __name__ == "__main__":
    main()
