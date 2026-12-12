from __future__ import annotations

import copy
import json
from pathlib import Path

TYPES = ("int", "str", "date", "float")


def load(path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(schema: dict, path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(schema, f, indent=2, ensure_ascii=False)


def clone(schema: dict) -> dict:
    return copy.deepcopy(schema)


def rel_by_name(schema: dict, name: str):
    for r in schema["relationships"]:
        if r["name"] == name:
            return r
    return None


def rows(schema: dict, entity: str) -> list:
    return schema.setdefault("data", {}).setdefault(entity, [])


def key_tuple(row: dict, cols) -> tuple:
    return tuple(row.get(c) for c in cols)


def is_unique_cols(schema: dict, entity: str, cols) -> bool:
    ent = schema["entities"].get(entity)
    if ent is None:
        return False
    if sorted(cols) == sorted(ent["primary_key"]):
        return True
    if len(cols) == 1:
        a = ent["attributes"].get(cols[0])
        return bool(a and a.get("unique"))
    return False


def fk_nullable(schema: dict, rel: dict) -> bool:
    ent = schema["entities"].get(rel["fk"]["table"], {})
    attrs = ent.get("attributes", {})
    return any(attrs.get(c, {}).get("nullable", True) for c in rel["fk"]["columns"])


def structure_size(schema: dict) -> int:
    return len(flatten({"entities": schema["entities"], "relationships": schema["relationships"]}))


def data_size(schema: dict) -> int:
    return sum(len(r) for rs in schema.get("data", {}).values() for r in rs)


def flatten(obj, prefix="") -> dict:
    out = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.update(flatten(v, f"{prefix}/{k}"))
    elif isinstance(obj, list):
        if obj and all(isinstance(x, dict) and "name" in x for x in obj):
            for x in obj:
                out.update(flatten(x, f"{prefix}/{x['name']}"))
        else:
            out[prefix] = json.dumps(obj, ensure_ascii=False)
    else:
        out[prefix] = obj
    return out
