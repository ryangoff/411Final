from __future__ import annotations

from collections import Counter, defaultdict

from . import model, textnorm


def _parent_keys(s, r):
    return [model.key_tuple(p, r["fk"]["ref_columns"]) for p in model.rows(s, r["fk"]["ref_table"])]


def _convert(v, t, rng, pool):
    if v is None:
        return None
    try:
        if t == "int":
            return int(v)
        if t == "float":
            return float(v)
        return str(v)
    except (TypeError, ValueError):
        return rng.choice(pool) if pool else None


def _rels_ok(s):
    return [r for r in s["relationships"]
            if r["fk"]["table"] in s["entities"] and r["fk"]["ref_table"] in s["entities"]]


def candidates(s: dict, rules: set) -> list:
    out = []
    ents = s["entities"]
    rels = _rels_ok(s)

    if "S1" in rules:
        for en, e in ents.items():
            for c in e["primary_key"]:
                if e["attributes"].get(c, {}).get("nullable"):
                    out.append((f"S1 notnull {en}.{c}",
                                lambda x, rng, en=en, c=c: x["entities"][en]["attributes"][c].update(nullable=False)))
    if "S2" in rules:
        for r in rels:
            fk = r["fk"]
            if fk["table"] != r["child"] or fk["ref_table"] != r["parent"]:
                continue
            for col, rc in zip(fk["columns"], fk["ref_columns"]):
                ca = ents[fk["table"]]["attributes"].get(col)
                pa = ents[fk["ref_table"]]["attributes"].get(rc)
                if ca and pa and ca["type"] != pa["type"]:
                    def retype(x, rng, r=r, col=col, rc=rc):
                        t = x["entities"][r["fk"]["ref_table"]]["attributes"][rc]["type"]
                        x["entities"][r["fk"]["table"]]["attributes"][col]["type"] = t
                        pool = [p.get(rc) for p in model.rows(x, r["fk"]["ref_table"])]
                        for row in model.rows(x, r["fk"]["table"]):
                            row[col] = _convert(row.get(col), t, rng, pool)
                    out.append((f"S2 retype {r['name']}.{col}", retype))
    if "S3" in rules:
        for r in rels:
            if len(r["fk"]["ref_columns"]) == 1 and not model.is_unique_cols(s, r["fk"]["ref_table"], r["fk"]["ref_columns"]):
                out.append((f"S3 mark unique {r['name']}",
                            lambda x, rng, r=r: x["entities"][r["fk"]["ref_table"]]["attributes"][r["fk"]["ref_columns"][0]].update(unique=True)))

                def unique_and_disguise(x, rng, r=r):
                    t, c = r["fk"]["ref_table"], r["fk"]["ref_columns"][0]
                    x["entities"][t]["attributes"][c]["unique"] = True
                    seen = set()
                    for row in model.rows(x, t):
                        v = row.get(c)
                        while isinstance(v, str) and textnorm.collate(v) in seen:
                            v = textnorm.disguise(v, rng)
                        row[c] = v
                        seen.add(textnorm.collate(v))
                out.append((f"S3 mark unique+disguise {r['name']}", unique_and_disguise))
    if "S4" in rules:
        for r in rels:
            u = model.is_unique_cols(s, r["fk"]["table"], r["fk"]["columns"])
            if r["cardinality"] == "1:N" and u:
                out.append((f"S4 declare 1:1 {r['name']}", lambda x, rng, r=r: model.rel_by_name(x, r["name"]).update(cardinality="1:1")))
            if r["cardinality"] == "1:1" and not u:
                out.append((f"S4 declare 1:N {r['name']}", lambda x, rng, r=r: model.rel_by_name(x, r["name"]).update(cardinality="1:N")))
                if len(r["fk"]["columns"]) == 1:
                    out.append((f"S4 mark FK unique {r['name']}",
                                lambda x, rng, r=r: x["entities"][r["fk"]["table"]]["attributes"][r["fk"]["columns"][0]].update(unique=True)))
    if "S5" in rules:
        for r in rels:
            nullable = model.fk_nullable(s, r)
            if r["child_participation"] == "total" and nullable:
                out.append((f"S5 partial {r['name']}", lambda x, rng, r=r: model.rel_by_name(x, r["name"]).update(child_participation="partial")))

                def notnull(x, rng, r=r):
                    rr = model.rel_by_name(x, r["name"])
                    keys = _parent_keys(x, rr)
                    for c in rr["fk"]["columns"]:
                        x["entities"][rr["fk"]["table"]]["attributes"][c]["nullable"] = False
                    for row in model.rows(x, rr["fk"]["table"]):
                        if any(row.get(c) is None for c in rr["fk"]["columns"]) and keys:
                            for c, v in zip(rr["fk"]["columns"], rng.choice(keys)):
                                row[c] = v
                out.append((f"S5 not-null {r['name']}", notnull))
            if r["child_participation"] == "partial" and not nullable:
                out.append((f"S5 total {r['name']}", lambda x, rng, r=r: model.rel_by_name(x, r["name"]).update(child_participation="total")))
    if "S6" in rules or "S7" in rules:
        for r in rels:
            if r["identifying"]:
                def unident(x, rng, r=r):
                    rr = model.rel_by_name(x, r["name"])
                    rr["identifying"] = False
                    x["entities"][rr["child"]]["weak"] = False
                out.append((f"S6 non-identifying {r['name']}", unident))
        for en, e in ents.items():
            if e["weak"]:
                out.append((f"S6 unweak {en}", lambda x, rng, en=en: x["entities"][en].update(weak=False)))
            if e["associative"]:
                out.append((f"S7 unassoc {en}", lambda x, rng, en=en: x["entities"][en].update(associative=False)))
    if "S8" in rules:
        for r in rels:
            if not model.fk_nullable(s, r):
                def relax(x, rng, r=r):
                    rr = model.rel_by_name(x, r["name"])
                    rr["child_participation"] = "partial"
                    for c in rr["fk"]["columns"]:
                        x["entities"][rr["fk"]["table"]]["attributes"][c]["nullable"] = True
                out.append((f"S8 relax {r['name']}", relax))

    norm = textnorm.collate
    if rules & {"D1", "D2"}:
        for en, e in ents.items():
            keysets = [list(e["primary_key"])] + [[c] for c, a in e["attributes"].items() if a.get("unique")]
            rs = model.rows(s, en)
            for cols in keysets:
                if not cols:
                    continue
                seen = {}
                for i, row in enumerate(rs):
                    k = tuple(norm(row.get(c)) for c in cols)
                    if any(v is None for v in k):
                        continue
                    if k in seen:
                        strcols = [c for c in cols if isinstance(row.get(c), str)]
                        if strcols:
                            def disguise(x, rng, en=en, i=i, c=strcols[-1]):
                                row = model.rows(x, en)[i]
                                row[c] = textnorm.disguise(row[c], rng)
                            out.append((f"D1 disguise {en}[{i}]", disguise))
                        out.append((f"D1 delete {en}[{i}]", lambda x, rng, en=en, i=i: model.rows(x, en).pop(i)))
                        if len(cols) == 1 and cols[0] not in e["primary_key"] and e["attributes"][cols[0]]["type"] == "str":
                            def fresh(x, rng, en=en, i=i, c=cols[0]):
                                model.rows(x, en)[i][c] = f"{model.rows(x, en)[i][c]} {i}"
                            out.append((f"D2 fresh {en}[{i}]", fresh))
                        break
                    seen[k] = i
    if rules & {"D3", "D4", "D5", "D7"}:
        for r in rels:
            fk = r["fk"]
            pkeys = {tuple(norm(v) for v in k) for k in _parent_keys(s, r)}
            used = Counter()
            for i, row in enumerate(model.rows(s, fk["table"])):
                k = tuple(norm(row.get(c)) for c in fk["columns"])
                if all(v is None for v in k):
                    if not model.fk_nullable(s, r):
                        out.append((f"D3 fill {fk['table']}[{i}]", _repoint(r["name"], i)))
                    continue
                used[k] += 1
                if k not in pkeys or (r["cardinality"] == "1:1" and used[k] > 1):
                    out.append((f"D4 repoint {fk['table']}[{i}]", _repoint(r["name"], i)))
                    if model.fk_nullable(s, r):
                        out.append((f"D4 null {fk['table']}[{i}]", _null(r["name"], i)))
                    out.append((f"D4 delete {fk['table']}[{i}]", lambda x, rng, t=fk["table"], i=i: model.rows(x, t).pop(i)))
    if "D3" in rules or "D7" in rules:
        for en, e in ents.items():
            for i, row in enumerate(model.rows(s, en)):
                for c, a in e["attributes"].items():
                    v = row.get(c)
                    bad_null = v is None and not a.get("nullable", True)
                    bad_type = v is not None and not _type_ok(v, a["type"])
                    if bad_null or bad_type:
                        def fix(x, rng, en=en, i=i, c=c, t=a["type"]):
                            col = [r.get(c) for r in model.rows(x, en) if r.get(c) is not None and _type_ok(r.get(c), t)]
                            v0 = model.rows(x, en)[i].get(c)
                            model.rows(x, en)[i][c] = _convert(v0, t, rng, col) if v0 is not None else (rng.choice(col) if col else _default(t))
                        out.append((f"D3/D7 fix {en}[{i}].{c}", fix))
    if "D6" in rules:
        for r in rels:
            if r["parent_participation"] == "total":
                out.append((f"D6 partial {r['name']}", lambda x, rng, r=r: model.rel_by_name(x, r["name"]).update(parent_participation="partial")))
    return out


def _type_ok(v, t):
    if isinstance(v, bool):
        return False
    return isinstance(v, {"int": int, "float": (int, float), "str": str, "date": str}[t])


def _default(t):
    return {"int": 0, "float": 0.0, "str": "", "date": "2020-01-01"}[t]


def _repoint(rel_name, i):
    def fn(x, rng):
        r = model.rel_by_name(x, rel_name)
        keys = _parent_keys(x, r)
        if r["cardinality"] == "1:1":
            taken = Counter(model.key_tuple(row, r["fk"]["columns"]) for row in model.rows(x, r["fk"]["table"]))
            keys = [k for k in keys if not taken.get(k)] or keys
        if keys:
            for c, v in zip(r["fk"]["columns"], rng.choice(keys)):
                model.rows(x, r["fk"]["table"])[i][c] = v
    return fn


def _null(rel_name, i):
    def fn(x, rng):
        r = model.rel_by_name(x, rel_name)
        for c in r["fk"]["columns"]:
            model.rows(x, r["fk"]["table"])[i][c] = None
    return fn
