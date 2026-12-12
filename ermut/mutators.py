from __future__ import annotations

import random

from . import model, repairs, validators


def findings(s, vs=None):
    return [f for v in (vs or validators.IN_LOOP) for f in v.check(s)]


def mutate(seed: dict, fault, target: dict, rng: random.Random, method: str = "naive",
           budget: int = 10, max_candidates: int = 40, in_loop=None):
    m = model.clone(seed)
    info = fault.inject(m, target, rng)
    log = [f"inject {fault.name} {target}"]
    if method == "naive":
        return m, info, log
    for step in fault.camouflage(m, info, rng):
        trial = model.clone(m)
        step(trial, rng)
        if fault.holds(seed, trial, info):
            m = trial
            log.append(f"disguise {getattr(step, '__name__', 'step')}")
    cur = findings(m, in_loop)
    used = 0
    while cur and used < budget:
        rules = {f["rule"] for f in cur}
        cands = repairs.candidates(m, rules)
        if len(cands) > max_candidates:
            cands = rng.sample(cands, max_candidates)
        best = None
        for label, fn in cands:
            trial = model.clone(m)
            try:
                fn(trial, random.Random(rng.random()))
            except (IndexError, KeyError, ValueError, TypeError):
                continue
            if not fault.holds(seed, trial, info):
                continue
            n = len(findings(trial, in_loop))
            if best is None or n < best[0]:
                best = (n, label, trial)
        if best is None or best[0] >= len(cur):
            break
        m = best[2]
        cur = findings(m, in_loop)
        used += 1
        log.append(f"repair {best[1]} -> {len(cur)} findings")
    return m, info, log
