from __future__ import annotations

import random
import string

from . import model

FIRST = ["Ava", "Ben", "Chloe", "Dev", "Elena", "Farid", "Grace", "Hiro", "Ines", "Jamal", "Kira",
         "Liam", "Maya", "Noah", "Omar", "Priya", "Quinn", "Rosa", "Sam", "Tara", "Uma", "Victor",
         "Wen", "Yusuf", "Zoe"]
LAST = ["Smith", "Garcia", "Chen", "Patel", "Kim", "Nguyen", "Olsen", "Brown", "Lopez", "Ali"]
WORDS = ["North", "Central", "River", "Summit", "Oak", "Maple", "Harbor", "Pioneer", "Prairie",
         "Lincoln", "Union", "Cedar", "Valley", "Liberty", "Granite", "Willow", "Aurora", "Delta"]
NOUNS = ["Hall", "Center", "Plaza", "Annex", "Tower", "House", "Lab", "Studio", "Depot", "Point"]


def _snake(name: str) -> str:
    out = ""
    for i, ch in enumerate(name):
        if ch.isupper() and i:
            out += "_"
        out += ch.lower()
    return out


def build_structure(spec: dict) -> dict:
    ents, rels = {}, []

    def attr(t, nullable=True, unique=False):
        return {"type": t, "nullable": nullable, "unique": unique}

    for name, e in spec["entities"].items():
        a = {}
        for c, t in e.get("pk", {}).items():
            a[c] = attr(t, nullable=False)
        for c, t in e.get("attrs", {}).items():
            a[c] = attr(t, nullable=e.get("nullable_attrs", True) and c not in e.get("required", []),
                        unique=c in e.get("unique", []))
        ents[name] = {"weak": "weak_of" in e, "associative": "assoc" in e,
                      "attributes": a, "primary_key": list(e.get("pk", {}).keys())}

    def add_fk(rel_name, parent, child, card, child_total, parent_total, identifying=False):
        p, c = ents[parent], ents[child]
        cols = []
        for pc in p["primary_key"]:
            col = pc if pc not in c["attributes"] else f"{rel_name}_{pc}"
            c["attributes"][col] = attr(p["attributes"][pc]["type"], nullable=not child_total,
                                        unique=(card == "1:1" and len(p["primary_key"]) == 1))
            cols.append(col)
        rels.append({"name": rel_name, "parent": parent, "child": child, "cardinality": card,
                     "parent_participation": "total" if parent_total else "partial",
                     "child_participation": "total" if child_total else "partial",
                     "identifying": identifying,
                     "fk": {"table": child, "columns": cols, "ref_table": parent,
                            "ref_columns": list(p["primary_key"])}})
        return cols

    for name, e in spec["entities"].items():
        if "weak_of" in e:
            owner = e["weak_of"]
            cols = add_fk(e.get("rel", f"has_{_snake(name)}"), owner, name, "1:N", True,
                          e.get("owner_total", False), identifying=True)
            ents[name]["primary_key"] = cols + ents[name]["primary_key"]
    for name, e in spec["entities"].items():
        if "assoc" in e:
            pk = []
            for link in e["assoc"]:
                pk += add_fk(f"{_snake(name)}_{_snake(link)}", link, name, "1:N", True, False)
            ents[name]["primary_key"] = pk
    for r in spec.get("rels", []):
        name, parent, child, card, ct, pt = r
        add_fk(name, parent, child, card, ct, pt)
    return {"name": spec["name"], "entities": ents, "relationships": rels, "data": {}}


def _topo(schema: dict, include_optional: bool = True) -> list:
    deps = {e: set() for e in schema["entities"]}
    for r in schema["relationships"]:
        if r["child"] != r["parent"] and (include_optional or r["child_participation"] == "total"):
            deps[r["child"]].add(r["parent"])
    order, seen = [], set()

    def visit(n, stack=()):
        if n in seen:
            return
        if n in stack:
            raise ValueError(f"FK cycle through {n}")
        for d in sorted(deps[n]):
            visit(d, stack + (n,))
        seen.add(n)
        order.append(n)

    for n in schema["entities"]:
        visit(n)
    return order


def _value(t, col, i, rng):
    if t == "int":
        return rng.randint(1, 500)
    if t == "float":
        return round(rng.uniform(1, 1000), 2)
    if t == "date":
        return f"{rng.randint(2015, 2026)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
    c = col.lower()
    if "email" in c:
        return f"{rng.choice(FIRST).lower()}.{rng.choice(LAST).lower()}{i}@example.edu"
    if "name" in c and ("first" in c or "last" in c or c in ("name", "full_name")):
        return f"{rng.choice(FIRST)} {rng.choice(LAST)}"
    if "name" in c or "title" in c:
        return f"{rng.choice(WORDS)} {rng.choice(NOUNS)}"
    if "phone" in c:
        return f"402-555-{rng.randint(1000, 9999)}"
    return rng.choice(WORDS)


def populate(schema: dict, rng: random.Random) -> dict:
    ents, rels = schema["entities"], schema["relationships"]
    data = schema["data"] = {}
    child_rels = {e: [r for r in rels if r["child"] == e] for e in ents}
    try:
        order = _topo(schema)
    except ValueError:
        order = _topo(schema, include_optional=False)
    deferred = []

    def assign_fk(r, rows):
        pkeys = [tuple(p[c] for c in r["fk"]["ref_columns"]) for p in data[r["parent"]]]
        assign = []
        if r["parent_participation"] == "total":
            assign = rng.sample(pkeys, len(pkeys))
        if r["cardinality"] == "1:1":
            assign += [k for k in rng.sample(pkeys, len(pkeys)) if k not in assign]
        while len(assign) < len(rows):
            if r["cardinality"] == "1:1" or (r["child_participation"] == "partial" and rng.random() < 0.2):
                assign.append(None)
            else:
                assign.append(rng.choice(pkeys))
        if r["child_participation"] == "total" and r["cardinality"] != "1:1":
            assign = [a if a is not None else rng.choice(pkeys) for a in assign]
        idxs = list(range(len(rows)))
        rng.shuffle(idxs)
        for idx, a in zip(idxs, assign[:len(rows)]):
            for c, v in zip(r["fk"]["columns"], a if a else [None] * len(r["fk"]["columns"])):
                rows[idx][c] = v

    for name in order:
        ent = ents[name]
        attrs = ent["attributes"]
        ident = [r for r in child_rels[name] if r["identifying"]]
        rows = []
        if ent["weak"] and ident:
            ir = ident[0]
            partial = [c for c in ent["primary_key"] if c not in ir["fk"]["columns"]]
            for prow in data[ir["parent"]]:
                for k in range(rng.randint(1, 3)):
                    row = {c: prow[pc] for c, pc in zip(ir["fk"]["columns"], ir["fk"]["ref_columns"])}
                    for c in partial:
                        row[c] = k + 1 if attrs[c]["type"] == "int" else string.ascii_uppercase[k]
                    rows.append(row)
        elif ent["associative"]:
            links = child_rels[name]
            pools = [[tuple(p[c] for c in r["fk"]["ref_columns"]) for p in data[r["parent"]]] for r in links]
            target = min(len(pools[0]) * len(pools[1]), max(len(pools[0]), len(pools[1])) + rng.randint(2, 6))
            pairs = set()
            while len(pairs) < target:
                pairs.add((rng.choice(pools[0]), rng.choice(pools[1])))
            for pair in sorted(pairs, key=str):
                row = {}
                for r, keyv in zip(links, pair):
                    row.update(dict(zip(r["fk"]["columns"], keyv)))
                rows.append(row)
        else:
            n = rng.randint(4, 8)
            for r in child_rels[name]:
                if r["parent"] not in data:
                    continue
                np_ = len(data[r["parent"]])
                if r["cardinality"] == "1:1":
                    if r["parent_participation"] == "total":
                        n = np_
                    elif r["child_participation"] == "total":
                        n = min(n, np_)
                elif r["parent_participation"] == "total":
                    n = max(n, np_)
            prefix = "".join(ch for ch in name if ch.isupper())[:3].upper() or name[:3].upper()
            for i in range(n):
                row = {}
                for c in ent["primary_key"]:
                    row[c] = i + 1 if attrs[c]["type"] == "int" else f"{prefix}-{i + 1:02d}"
                rows.append(row)
        for r in child_rels[name]:
            if r["identifying"] or ent["associative"]:
                continue
            if r["parent"] not in data:
                for c in r["fk"]["columns"]:
                    for row in rows:
                        row[c] = None
                deferred.append((r, rows))
                continue
            assign_fk(r, rows)
        for i, row in enumerate(rows):
            for c, a in attrs.items():
                if c not in row:
                    row[c] = _value(a["type"], c, i, rng)
                    if a["unique"]:
                        row[c] = f"{row[c]}-{i + 1}" if a["type"] == "str" else i + 1000
        data[name] = rows
    for r, rws in deferred:
        assign_fk(r, rws)
    return schema


def build(spec: dict, seed: int = 0) -> dict:
    return populate(build_structure(spec), random.Random(seed))


ENTITY_POOL = ["Warehouse", "Supplier", "Product", "Shipment", "Region", "Store", "Clerk", "Invoice",
               "Vendor", "Contract", "Project", "Team", "Member", "Task", "Asset", "Site", "Sensor",
               "Reading", "Vehicle", "Driver", "Route", "Ticket", "Agent", "Client", "Policy", "Claim",
               "Clinic", "Doctor", "Visit", "Lab", "Sample", "Course", "Mentor", "Venue", "Event",
               "Sponsor", "Album", "Artist", "Track", "Garden", "Plot", "Crop", "Farm", "Batch"]
ATTR_POOL = {"str": ["name", "title", "status", "city", "category", "label", "code_name", "phone"],
             "int": ["quantity", "rating", "capacity", "level", "priority", "duration"],
             "float": ["price", "weight", "score", "cost"],
             "date": ["created_on", "due_date", "start_date"]}


def random_spec(idx: int, rng: random.Random) -> dict:
    k = rng.randint(4, 7)
    names = rng.sample(ENTITY_POOL, k)
    ents, rels = {}, []
    for n in names:
        pkt = rng.choice(["int", "int", "str"])
        attrs = {}
        for t in rng.sample(list(ATTR_POOL), rng.randint(2, 3)):
            attrs[rng.choice(ATTR_POOL[t])] = t
        ents[n] = {"pk": {f"{_snake(n)}_id" if pkt == "int" else f"{_snake(n)}_code": pkt},
                   "attrs": attrs}
        if rng.random() < 0.3:
            ents[n]["unique"] = [next(iter(attrs))] if next(iter(attrs.values())) == "str" else []
    for i in range(1, k):
        p = names[rng.randrange(0, i)]
        rels.append([f"{_snake(p)}_{_snake(names[i])}", p, names[i], "1:N",
                     rng.random() < 0.6, rng.random() < 0.25])
    if k >= 4 and rng.random() < 0.5:
        a, b = sorted(rng.sample(range(k), 2))
        if not any(r[1] == names[a] and r[2] == names[b] for r in rels):
            rels.append([f"{_snake(names[a])}_one_{_snake(names[b])}", names[a], names[b], "1:1",
                         False, False])
    if rng.random() < 0.6:
        owner = rng.choice(names)
        wname = f"{owner}Item" if f"{owner}Item" not in ents else f"{owner}Part"
        ents[wname] = {"weak_of": owner, "pk": {"item_no": rng.choice(["int", "str"])},
                       "attrs": {"note": "str", "amount": "float"}}
    if rng.random() < 0.6:
        a, b = rng.sample(names, 2)
        ents[f"{a}{b}Link"] = {"assoc": [a, b], "attrs": {"since": "date"}}
    return {"name": f"synthetic_{idx:03d}", "entities": ents, "rels": rels}
