from __future__ import annotations

from collections import Counter, defaultdict

from . import model, textnorm


def _plain_rels(s):
    out = []
    for r in s["relationships"]:
        c = s["entities"][r["child"]]
        if (r["cardinality"] == "1:N" and not r["identifying"] and r["parent"] != r["child"]
                and not c["associative"] and not c["weak"] and model.rows(s, r["child"])):
            out.append(r)
    return out


def _fresh_col(ent, base):
    col, k = base, 2
    while col in ent["attributes"]:
        col, k = f"{base}{k}", k + 1
    return col


class Fault:
    name = ""
    level = "structure"

    def candidates(self, s):
        return []

    def inject(self, s, target, rng):
        raise NotImplementedError

    def camouflage(self, s, info, rng):
        return []

    def holds(self, seed, m, info) -> bool:
        raise NotImplementedError


class FkFlip(Fault):
    name = "F1_fk_flip"

    def candidates(self, s):
        return [{"rel": r["name"]} for r in _plain_rels(s) if model.rows(s, r["parent"])]

    def inject(self, s, t, rng):
        r = model.rel_by_name(s, t["rel"])
        P, C = r["parent"], r["child"]
        pe, ce = s["entities"][P], s["entities"][C]
        old_cols = r["fk"]["columns"]
        kids = defaultdict(list)
        for row in model.rows(s, C):
            kids[model.key_tuple(row, old_cols)].append(model.key_tuple(row, ce["primary_key"]))
        for c in old_cols:
            del ce["attributes"][c]
            for row in model.rows(s, C):
                row.pop(c, None)
        new_cols = []
        for pc in ce["primary_key"]:
            col = _fresh_col(pe, f"{r['name']}_{pc}")
            pe["attributes"][col] = {"type": ce["attributes"][pc]["type"], "nullable": True, "unique": False}
            new_cols.append(col)
        for row in model.rows(s, P):
            ks = kids.get(model.key_tuple(row, r["fk"]["ref_columns"]))
            pick = rng.choice(ks) if ks else (None,) * len(new_cols)
            for c, v in zip(new_cols, pick):
                row[c] = v
        r["fk"] = {"table": P, "columns": new_cols, "ref_table": C, "ref_columns": list(ce["primary_key"])}
        return {"rel": r["name"], "seed_parent": P, "seed_child": C}

    def camouflage(self, s, info, rng):
        def relabel(x, rng=None):
            r = model.rel_by_name(x, info["rel"])
            r["parent"], r["child"] = r["child"], r["parent"]
            r["parent_participation"], r["child_participation"] = r["child_participation"], r["parent_participation"]
        return [relabel]

    def holds(self, seed, m, info):
        r = model.rel_by_name(m, info["rel"])
        return bool(r) and r["fk"]["table"] == info["seed_parent"] and r["fk"]["ref_table"] == info["seed_child"]


class FkToNonKey(Fault):
    name = "F2_fk_to_nonkey"

    def candidates(self, s):
        out = []
        for r in _plain_rels(s):
            p = s["entities"][r["parent"]]
            if len(r["fk"]["columns"]) != 1:
                continue
            for a, spec in p["attributes"].items():
                if a in p["primary_key"] or spec.get("unique"):
                    continue
                if any(x["fk"]["table"] == r["parent"] and a in x["fk"]["columns"] for x in s["relationships"]):
                    continue
                out.append({"rel": r["name"], "attr": a})
        return out

    def inject(self, s, t, rng):
        r = model.rel_by_name(s, t["rel"])
        P, a = r["parent"], t["attr"]
        col, rc = r["fk"]["columns"][0], r["fk"]["ref_columns"][0]
        lookup = {row[rc]: row.get(a) for row in model.rows(s, P)}
        for row in model.rows(s, r["child"]):
            if row.get(col) is not None:
                row[col] = lookup.get(row[col])
        r["fk"]["ref_columns"] = [a]
        return {"rel": r["name"], "attr": a, "parent": P}

    def holds(self, seed, m, info):
        r = model.rel_by_name(m, info["rel"])
        return bool(r) and r["fk"]["ref_columns"] == [info["attr"]] and \
            not model.is_unique_cols(seed, info["parent"], [info["attr"]])


class CardinalityCollapse(Fault):
    name = "F3_cardinality_collapse"

    def candidates(self, s):
        out = []
        for r in _plain_rels(s):
            c = s["entities"][r["child"]]
            if any(x["fk"]["ref_table"] == r["child"] for x in s["relationships"]):
                continue
            if not model.is_unique_cols(s, r["child"], r["fk"]["columns"]) and c["primary_key"] != r["fk"]["columns"]:
                out.append({"rel": r["name"]})
        return out

    def inject(self, s, t, rng):
        r = model.rel_by_name(s, t["rel"])
        c = s["entities"][r["child"]]
        for col in r["fk"]["columns"]:
            c["attributes"][col]["nullable"] = False
        c["primary_key"] = list(r["fk"]["columns"])
        return {"rel": r["name"], "child": r["child"], "cols": list(r["fk"]["columns"])}

    def holds(self, seed, m, info):
        r = model.rel_by_name(m, info["rel"])
        return bool(r) and r["fk"]["table"] == info["child"] and r["fk"]["columns"] == info["cols"] \
            and model.is_unique_cols(m, info["child"], info["cols"])


class WeakOwnerDrop(Fault):
    name = "F4_weak_owner_drop"

    def candidates(self, s):
        out = []
        for r in s["relationships"]:
            if r["identifying"] and s["entities"][r["child"]]["weak"]:
                if not any(x["fk"]["ref_table"] == r["child"] for x in s["relationships"]):
                    out.append({"rel": r["name"]})
        return out

    def inject(self, s, t, rng):
        r = model.rel_by_name(s, t["rel"])
        e = s["entities"][r["child"]]
        owner_cols = list(r["fk"]["columns"])
        e["primary_key"] = [c for c in e["primary_key"] if c not in owner_cols]
        return {"rel": r["name"], "entity": r["child"], "owner_cols": owner_cols}

    def holds(self, seed, m, info):
        e = m["entities"].get(info["entity"])
        return bool(e) and e["primary_key"] and not set(info["owner_cols"]) & set(e["primary_key"]) \
            and all(c in e["attributes"] for c in info["owner_cols"])


def has_notnull_cycle(s) -> bool:
    g = defaultdict(set)
    for r in s["relationships"]:
        if r["fk"]["table"] in s["entities"] and not model.fk_nullable(s, r):
            g[r["fk"]["table"]].add(r["fk"]["ref_table"])
    color = {}

    def dfs(u):
        color[u] = 1
        for v in g[u]:
            if color.get(v) == 1 or (v not in color and dfs(v)):
                return True
        color[u] = 2
        return False

    return any(dfs(u) for u in list(g) if u not in color)


class MandatoryCycle(Fault):
    name = "F5_mandatory_cycle"

    def candidates(self, s):
        return [{"rel": r["name"]} for r in _plain_rels(s)
                if r["child_participation"] == "total" and model.rows(s, r["parent"])]

    def inject(self, s, t, rng):
        r = model.rel_by_name(s, t["rel"])
        P, C = r["parent"], r["child"]
        pe, ce = s["entities"][P], s["entities"][C]
        cols = []
        for pc in ce["primary_key"]:
            col = _fresh_col(pe, f"main_{pc}")
            pe["attributes"][col] = {"type": ce["attributes"][pc]["type"], "nullable": False, "unique": False}
            cols.append(col)
        ckeys = [model.key_tuple(x, ce["primary_key"]) for x in model.rows(s, C)]
        for row in model.rows(s, P):
            for c, v in zip(cols, rng.choice(ckeys)):
                row[c] = v
        name = f"main_{C.lower()}_of_{P.lower()}"
        s["relationships"].append({"name": name, "parent": C, "child": P, "cardinality": "1:N",
                                   "parent_participation": "partial", "child_participation": "total",
                                   "identifying": False,
                                   "fk": {"table": P, "columns": cols, "ref_table": C,
                                          "ref_columns": list(ce["primary_key"])}})
        return {"rel": name}

    def holds(self, seed, m, info):
        return has_notnull_cycle(m) and not has_notnull_cycle(seed)


class DuplicateKey(Fault):
    name = "F6_duplicate_key"
    level = "data"

    def candidates(self, s):
        return [{"entity": en} for en, e in s["entities"].items()
                if model.rows(s, en) and not e["weak"] and not e["associative"]]

    def inject(self, s, t, rng):
        en = t["entity"]
        e = s["entities"][en]
        rs = model.rows(s, en)
        src = rng.choice(rs)
        dup = dict(src)
        donor = rng.choice(rs)
        for c in e["attributes"]:
            if c not in e["primary_key"]:
                dup[c] = donor.get(c)
        rs.insert(rng.randint(0, len(rs)), dup)
        return {"entity": en, "key": [textnorm.skeleton(src[c]) for c in e["primary_key"]]}

    def holds(self, seed, m, info):
        e = m["entities"].get(info["entity"])
        if not e:
            return False
        cnt = Counter(tuple(textnorm.skeleton(r.get(c)) for c in e["primary_key"]) for r in model.rows(m, info["entity"]))
        return cnt.get(tuple(info["key"]), 0) > 1


ALL = [FkFlip(), FkToNonKey(), CardinalityCollapse(), WeakOwnerDrop(), MandatoryCycle(), DuplicateKey()]
BY_NAME = {f.name: f for f in ALL}
