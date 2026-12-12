from __future__ import annotations

import json
from collections import Counter

from . import model


def _row_sig(row):
    return json.dumps(row, sort_keys=True, ensure_ascii=False)


def measure(seed: dict, mutant: dict) -> dict:
    a = model.flatten({"entities": seed["entities"], "relationships": seed["relationships"]})
    b = model.flatten({"entities": mutant["entities"], "relationships": mutant["relationships"]})
    struct = sum(1 for k in set(a) | set(b) if a.get(k, "<none>") != b.get(k, "<none>"))
    data_changed, data_total = 0, 0
    for en in set(seed.get("data", {})) | set(mutant.get("data", {})):
        sa = Counter(_row_sig(r) for r in seed.get("data", {}).get(en, []))
        sb = Counter(_row_sig(r) for r in mutant.get("data", {}).get(en, []))
        data_total += sum(sa.values())
        data_changed += max(sum((sa - sb).values()), sum((sb - sa).values()))
    return {"struct_edits": struct, "struct_frac": struct / max(1, len(a)),
            "data_rows_changed": data_changed, "data_frac": data_changed / max(1, data_total)}
