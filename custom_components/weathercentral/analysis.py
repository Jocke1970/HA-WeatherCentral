"""Pure source selection, recovery and model-family-aware comparison."""
from statistics import median


class Recovery:
    """Hold a usable fallback until a higher-priority source stays fresh."""

    def __init__(self, seconds=120):
        self.seconds = seconds
        self.selected = {}
        self.fresh_since = {}

    def choose(self, field, candidates, now):
        keys = {item["source_entity"] for item in candidates if item["freshness"] == "fresh"}
        for key in list(self.fresh_since):
            if key[0] == field and key[1] not in keys:
                del self.fresh_since[key]
        for entity in keys:
            self.fresh_since.setdefault((field, entity), now)
        if not candidates:
            self.selected.pop(field, None)
            return None
        best = next((item for item in candidates if item["freshness"] != "stale"), candidates[0])
        previous = next((item for item in candidates if item["source_entity"] == self.selected.get(field)), None)
        if (previous and previous["freshness"] != "stale"
                and best["priority_rank"] < previous["priority_rank"]):
            since = self.fresh_since.get((field, best["source_entity"]))
            if self.seconds > 0 and (since is None or (now - since).total_seconds() < self.seconds):
                best = previous
        self.selected[field] = best["source_entity"]
        return best


def comparison(per_source, source_order):
    """Signed pairwise differences (right minus left), with explicit provenance."""
    pairs = []
    for index, left in enumerate(source_order):
        for right in source_order[index + 1:]:
            differences = {}
            for field, a in per_source[left].items():
                b = per_source[right].get(field)
                if (not b or a["unit"] != b["unit"]
                        or a["freshness"] not in ("fresh", "aging")
                        or b["freshness"] not in ("fresh", "aging")):
                    continue
                delta = b["value"] - a["value"]
                if field == "wind_bearing":
                    delta = (delta + 180) % 360 - 180
                differences[field] = {"difference": round(delta, 6), "unit": a["unit"],
                                      "left_entity": a["source_entity"], "right_entity": b["source_entity"]}
            pairs.append({"left": left, "right": right, "differences": differences})
    return pairs


def consensus(per_source, source_order, enabled):
    """Median of distinct known model families; no claims of calibrated accuracy."""
    if not enabled:
        return {"enabled": False, "readings": {}}
    fields = set().union(*(per_source[source].keys() for source in source_order))
    results = {}
    for field in sorted(fields):
        # Precipitation period and circular direction are not safely averaged here.
        if field in ("precipitation", "precipitation_rate", "wind_bearing"):
            continue
        families = {}
        for source in source_order:
            item = per_source[source].get(field)
            if not item or item["freshness"] not in ("fresh", "aging"):
                continue
            family = item.get("model_family")
            if family and family not in families:
                families[family] = item
        items = list(families.values())
        if len(items) < 2 or len({item["unit"] for item in items}) != 1:
            continue
        values = [item["value"] for item in items]
        results[field] = {"value": median(values), "unit": items[0]["unit"],
                          "method": "median", "model_family_count": len(items),
                          "model_families": list(families), "source_entities": [i["source_entity"] for i in items],
                          "spread": max(values) - min(values), "freshness": "aging" if any(i["freshness"] == "aging" for i in items) else "fresh"}
    return {"enabled": True, "readings": results}
