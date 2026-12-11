"""Research gates only. Never grants a formal selection or changes probabilities."""
from datetime import datetime
from math import isfinite

FAMILIES=frozenset(("market","roster","tactics","schedule","conditions"))

def timestamp(x):
    d=datetime.fromisoformat(x)
    if d.utcoffset() is None:
        raise ValueError("timestamp must include offset")
    return d

def replace_last(old, candidate, probabilities, evidence, cutoff, kickoff, min_gap_pp):
    """CPS/EMC shared persistence gate. Evidence must support this exact swap.
    Producer is responsible for verifying source, lineage and feature accuracy.
    """
    old=tuple(old)
    if len(old) not in (2,3) or len(set(old))!=len(old) or set(old)-probabilities.keys() or candidate not in probabilities:
        raise ValueError("complete candidates and probabilities required")
    if not all(type(v) in (int,float) and isfinite(v) and 0<=v<=1 for v in probabilities.values()) or abs(sum(probabilities.values())-1)>1e-7:
        raise ValueError("provide a normalized marginal")
    if not isfinite(min_gap_pp) or min_gap_pp<=0 or timestamp(cutoff)>=timestamp(kickoff):
        raise ValueError("invalid margin or prematch cutoff")
    if candidate in old:
        return old,"ALREADY_COVERED"
    if (probabilities[candidate]-probabilities[old[-1]])*100 < min_gap_pp-1e-12:
        return old,"GAP"
    eligible=set()
    for e in evidence:
        if (e["family"] in FAMILIES and e["add"]==candidate and e["drop"]==old[-1]
            and e["source_id"] and e["lineage_id"] and timestamp(e["available_at"])<=timestamp(cutoff)):
            eligible.add((e["family"],e["lineage_id"]))
    if not any(f1!=f2 and l1!=l2 for f1,l1 in eligible for f2,l2 in eligible):
        return old,"INSUFFICIENT_INDEPENDENT_EVIDENCE"
    return (*old[:-1],candidate),"SHADOW_REPLACEMENT"

