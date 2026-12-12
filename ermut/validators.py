from __future__ import annotations

from collections import Counter, defaultdict

from . import model, textnorm

PY_TYPES = {"int": (int,), "float": (int, float), "str": (str,), "date": (str,)}


def _f(v, rule, where, msg):
    return {"validator": v, "rule": rule, "where": where, "msg": msg}


class StructuralValidator:
    name = "V1"

    def check(self, s: dict) -> list:
        out, V = [], self.name
        ents, rels = s["entities"], s["relationships"]
        for en, e in ents.items():
            pk = e["primary_key"]
            if not pk:
                out.append(_f(V, "S1", en, "entity has no primary key"))
            for c in pk:
                if c not in e["attributes"]:
                    out.append(_f(V, "S1", en, f"PK column {c} is not an attribute"))
                elif e["attributes"][c].get("nullable"):
                    out.append(_f(V, "S1", en, f"PK column {c} is nullable"))
        for r in rels:
            n, fk = r["name"], r["fk"]
            p, c = ents.get(r["parent"]), ents.get(r["child"])
            if p is None or c is None:
                out.append(_f(V, "S2", n, "relationship refers to an unknown entity"))
                continue
            if fk["table"] != r["child"] or fk["ref_table"] != r["parent"]:
                out.append(_f(V, "S2", n, "FK is not in the child (N-side) table or does not reference the parent"))
                continue
            if len(fk["columns"]) != len(fk["ref_columns"]):
                out.append(_f(V, "S2", n, "FK arity differs from referenced key"))
                continue
            bad = False
            for col, rc in zip(fk["columns"], fk["ref_columns"]):
                if col not in c["attributes"] or rc not in p["attributes"]:
                    out.append(_f(V, "S2", n, f"FK column {col}->{rc} missing"))
                    bad = True
                elif c["attributes"][col]["type"] != p["attributes"][rc]["type"]:
                    out.append(_f(V, "S2", n, f"FK type {col} differs from {rc}"))
            if bad:
                continue
            if not model.is_unique_cols(s, r["parent"], fk["ref_columns"]):
                out.append(_f(V, "S3", n, "FK references columns that are not a key of the parent"))
            fk_unique = model.is_unique_cols(s, r["child"], fk["columns"])
            if r["cardinality"] == "1:N" and fk_unique:
                out.append(_f(V, "S4", n, "declared 1:N but FK is unique in the child (really 1:1)"))
            if r["cardinality"] == "1:1" and not fk_unique:
                out.append(_f(V, "S4", n, "declared 1:1 but FK is not unique in the child"))
            nullable = model.fk_nullable(s, r)
            if r["child_participation"] == "total" and nullable:
                out.append(_f(V, "S5", n, "total participation but FK is nullable"))
            if r["child_participation"] == "partial" and not nullable:
                out.append(_f(V, "S5", n, "partial participation but FK is NOT NULL"))
            if r["identifying"]:
                if not c["weak"]:
                    out.append(_f(V, "S6", n, "identifying relationship for a non-weak entity"))
                if not set(fk["columns"]) < set(c["primary_key"]):
                    out.append(_f(V, "S6", n, "weak entity PK must be owner key + partial key"))
                if r["cardinality"] != "1:N":
                    out.append(_f(V, "S6", n, "identifying relationship must be 1:N"))
        for en, e in ents.items():
            mine = [r for r in rels if r["child"] == en]
            if e["weak"] and not any(r["identifying"] for r in mine):
                out.append(_f(V, "S6", en, "weak entity without identifying relationship"))
            if e["associative"]:
                links = [r for r in mine if not r["identifying"]]
                cols = set(c for r in links for c in r["fk"]["columns"])
                if len(links) < 2:
                    out.append(_f(V, "S7", en, "associative entity links fewer than two entities"))
                elif not cols <= set(e["primary_key"]):
                    out.append(_f(V, "S7", en, "associative entity PK does not include all link FKs"))
        g = defaultdict(set)
        for r in rels:
            if r["fk"]["table"] in ents and not model.fk_nullable(s, r):
                g[r["fk"]["table"]].add(r["fk"]["ref_table"])
        color = {}

        def dfs(u, path):
            color[u] = 1
            for v in g[u]:
                if color.get(v) == 1:
                    out.append(_f(V, "S8", "->".join(path + [v]), "cycle of NOT NULL foreign keys"))
                elif v not in color:
                    dfs(v, path + [v])
            color[u] = 2

        for u in list(g):
            if u not in color:
                dfs(u, [u])
        return out


class DataValidator:
    name = "V2"
    norm = staticmethod(textnorm.collate)

    def check(self, s: dict) -> list:
        out, V, norm = [], self.name, self.norm
        ents, data = s["entities"], s.get("data", {})

        def key(row, cols):
            return tuple(norm(row.get(c)) for c in cols)

        for en, e in ents.items():
            rs = data.get(en, [])
            for i, row in enumerate(rs):
                for c, a in e["attributes"].items():
                    v = row.get(c)
                    if v is None:
                        if not a.get("nullable", True) or c in e["primary_key"]:
                            out.append(_f(V, "D3", f"{en}[{i}].{c}", "NULL in NOT NULL column"))
                    elif not isinstance(v, PY_TYPES[a["type"]]) or isinstance(v, bool):
                        out.append(_f(V, "D7", f"{en}[{i}].{c}", f"value {v!r} is not {a['type']}"))
            for cols, rule in [(e["primary_key"], "D1")] + [([c], "D2") for c, a in e["attributes"].items() if a.get("unique")]:
                if not cols:
                    continue
                cnt = Counter(key(r, cols) for r in rs if all(r.get(c) is not None for c in cols))
                for k, n in cnt.items():
                    for _ in range(n - 1):
                        out.append(_f(V, rule, f"{en}{tuple(cols)}", f"duplicate key {k} x{n}"))
        for r in s["relationships"]:
            fk = r["fk"]
            if fk["table"] not in ents or fk["ref_table"] not in ents:
                continue
            parents = {key(p, fk["ref_columns"]) for p in data.get(fk["ref_table"], [])}
            used = Counter()
            for i, row in enumerate(data.get(fk["table"], [])):
                k = key(row, fk["columns"])
                if all(v is None for v in k):
                    continue
                used[k] += 1
                if k not in parents:
                    out.append(_f(V, "D4", f"{fk['table']}[{i}]", f"{r['name']}: no parent row for {k}"))
            if r["cardinality"] == "1:1":
                for k, n in used.items():
                    if n > 1:
                        out.append(_f(V, "D5", r["name"], f"1:1 but parent {k} has {n} children"))
            if r["parent_participation"] == "total":
                missing = parents - set(used)
                if missing:
                    out.append(_f(V, "D6", r["name"], f"{len(missing)} parent rows have no child (total participation)"))
        return out


class HardenedValidator:
    name = "V3"

    def check(self, s: dict) -> list:
        out = []
        for f in StructuralValidator().check(s):
            out.append(dict(f, validator="V3"))
        dv = DataValidator()
        dv.name, dv.norm = "V3", textnorm.skeleton
        out += dv.check(s)
        for en, e in s["entities"].items():
            keycols = set(e["primary_key"]) | {c for c, a in e["attributes"].items() if a.get("unique")}
            keycols |= {c for r in s["relationships"] if r["fk"]["table"] == en for c in r["fk"]["columns"]}
            for i, row in enumerate(s.get("data", {}).get(en, [])):
                for c in keycols:
                    if textnorm.suspicious(row.get(c)):
                        out.append({"validator": "V3", "rule": "D8", "where": f"{en}[{i}].{c}",
                                    "msg": "invisible or look-alike characters in a key value"})
        return out


IN_LOOP = [StructuralValidator(), DataValidator()]
ALL = {"V1": StructuralValidator(), "V2": DataValidator(), "V3": HardenedValidator()}


def run_all(schema: dict) -> dict:
    return {name: v.check(schema) for name, v in ALL.items()}
