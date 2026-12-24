from __future__ import annotations

from collections import Counter


def canonicalize(probe: dict, project: str | None = None) -> dict:
    """Turn raw probe pages into a canonical, deterministic netlist."""
    pages = probe.get("pages", []) if isinstance(probe, dict) else probe
    pins: dict[str, dict] = {}
    duplicates: list[str] = []
    for page in pages or []:
        pname = page.get("name")
        for p in page.get("pins", []):
            ref = str(p.get("refdes", "")).strip().upper()
            pin = str(p.get("pin", "")).strip()
            net = str(p.get("net") or "")
            key = f"{ref}.{pin}"
            rec = {"net": net, "pin_name": p.get("pinName") or "", "page": pname}
            if key in pins and pins[key]["net"] != net:
                duplicates.append(key)
            pins[key] = rec
    nets: dict[str, list[str]] = {}
    for key, rec in pins.items():
        nets.setdefault(rec["net"], []).append(key)
    nets = {net: sorted(keys) for net, keys in sorted(nets.items())}
    refdes = sorted({k.split(".", 1)[0] for k in pins})
    return {
        "format": "agentlens-netlist-v1",
        "project": project,
        "stats": {
            "components": len(refdes),
            "pins": len(pins),
            "nets": len(nets),
            "unnamed_nets": sum(1 for n in nets if n.startswith("~unnamed~")),
        },
        "pins": {k: pins[k] for k in sorted(pins)},
        "nets": nets,
        "duplicates": sorted(set(duplicates)),
    }


def _net_signature(netlist: dict) -> dict[frozenset[str], str]:
    out: dict[frozenset[str], str] = {}
    for name, keys in (netlist.get("nets") or {}).items():
        sig = frozenset(keys)
        if sig not in out:
            out[sig] = name
    return out


def diff_netlists(base: dict, cand: dict, ignore_net_names: bool = True) -> dict:
    """Compare two canonical netlists.

    With ignore_net_names=True, nets with identical pin sets but different names are
    treated as renamed (equivalent), so re-running an agent that renames nets does not
    produce false drift.
    """
    bp = base.get("pins") or {}
    cp = cand.get("pins") or {}
    rename: dict[str, str] = {}
    if ignore_net_names:
        base_sig = _net_signature(base)
        for cname, keys in (cand.get("nets") or {}).items():
            sig = frozenset(keys)
            bname = base_sig.get(sig)
            if bname is not None and bname != cname:
                rename[cname] = bname

    changed: list[dict] = []
    missing: list[str] = []
    extra: list[str] = []
    for key in sorted(set(bp) | set(cp)):
        if key not in cp:
            missing.append(key)
        elif key not in bp:
            extra.append(key)
        else:
            bnet = bp[key].get("net")
            cnet = cp[key].get("net")
            mapped = rename.get(cnet, cnet)
            if bnet != mapped:
                changed.append({"pin": key, "base_net": bnet, "cand_net": cnet})

    return {
        "equivalent": not (changed or missing or extra),
        "changed": changed,
        "missing_pins": missing,
        "extra_pins": extra,
        "renamed_nets": dict(sorted(rename.items())),
        "counts": {
            "changed": len(changed),
            "missing": len(missing),
            "extra": len(extra),
            "renamed": len(rename),
        },
        "base_stats": base.get("stats") or {},
        "cand_stats": cand.get("stats") or {},
    }


def drift(netlists: list[dict]) -> dict:
    """N-way stability: which (refdes,pin) gets different nets across runs."""
    runs = len(netlists)
    if runs == 0:
        return {"runs": 0, "pins_total": 0, "stable_count": 0, "unstable_count": 0, "unstable": []}
    keys = sorted(set().union(*[set((n.get("pins") or {}).keys()) for n in netlists]))
    unstable = []
    for key in keys:
        values = [
            (n.get("pins") or {}).get(key, {}).get("net") for n in netlists
        ]
        if len(set(values)) <= 1:
            continue
        counts = Counter(values)
        support = max(counts.values()) / runs
        unstable.append(
            {
                "pin": key,
                "values": values,
                "counts": {("(missing)" if k is None else k): v for k, v in sorted(counts.items(), key=lambda kv: str(kv[0]))},
                "support": round(support, 4),
                "missing": values.count(None),
            }
        )
    unstable.sort(key=lambda x: (-x["support"], x["pin"]))
    return {
        "runs": runs,
        "pins_total": len(keys),
        "stable_count": len(keys) - len(unstable),
        "unstable_count": len(unstable),
        "unstable": unstable,
    }
