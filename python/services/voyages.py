"""Integration layer: the dashboard calls the existing optimizer modules through here.
optimize_voyage.py and optimize_milp.py are used unchanged."""
import threading
from copy import deepcopy
from unittest.mock import patch

import networkx as nx

from optimize_milp import solve_maritime_milp
from optimize_voyage import (STAKEHOLDER_PROFILES, build_feasible_digraph, evaluate_path,
                             recommend_by_stakeholder, tag_pareto_frontier)

_LOCK = threading.Lock()  # recommend() briefly swaps the engine's profile table


def relax_conditional(net: dict, reg_ids) -> dict:
    """SIMULATED scenario: copy of the network with the access bans of the given regulations switched off."""
    net = deepcopy(net)
    regs = [r for p in net["ports"].values() for r in p["regulations"]]
    regs += [r for leg in net["legs"].values() for z in leg["zones"] for r in z["regulations"]]
    for r in regs:
        if r["regulation_id"] in set(reg_ids):
            r["banned_types"] = []
    return net


def _unmet_mandate(leg: dict, ship: dict):
    return next(((z, r) for z in leg["zones"] for r in z["regulations"]
                 if r.get("is_hard") and r["required_eq_id"] and r["required_eq_id"] not in ship["equipment"]
                 and not ship["exemptions"].get(r["regulation_id"], False)), None)


def feasible_graph(ship: dict, net: dict):
    """The engine's own pruning, plus one gap closed: a hard zone mandate for equipment the ship lacks removes the
    leg even when that equipment is sold at some port (neither optimizer buys it mid-route)."""
    G, log = build_feasible_digraph(ship, net)
    for u, v, key, leg in list(G.edges(keys=True, data=True)):
        if (hit := _unmet_mandate(leg, ship)):
            G.remove_edge(u, v, key)
            log.append(f"{key}: {hit[0]['zone_name']} requires {hit[1]['required_eq_name']}, which {ship['name']} lacks")
    return G, log


def candidate_routes(ship, net, origin, dest, via=None):
    """All feasible routes at cruising speed, scored by evaluate_path and Pareto-tagged. Fastest first."""
    G, log = feasible_graph(ship, net)
    if origin == dest or origin not in G or dest not in G:
        return [], log
    found = []
    for path in nx.all_simple_edge_paths(G, origin, dest):
        if via and via not in {v for _, v, _ in path}:
            continue
        if (r := evaluate_path(G, ship, path)):
            found.append({**r, "leg_ids": [key for _, _, key in path]})
    return tag_pareto_frontier(sorted(found, key=lambda r: r["total_hours"])), log


def recommend(routes: list[dict], weights: dict):
    """The engine's own scoring (min-max normalised weighted sum over Pareto routes) with your weights."""
    pareto = [r for r in routes if r["pareto_status"] == "PARETO-OPTIMAL"]
    if not pareto:
        return None, None
    with _LOCK, patch.dict(STAKEHOLDER_PROFILES, {"custom": weights}, clear=True):
        _, corridor, score = recommend_by_stakeholder(pareto)[0]
    return next(r for r in pareto if r["corridor"] == corridor), score


def solve_milp(ship, net, origin, dest, speeds, allow_refuel, mode, max_hours=None):
    """Runs the existing MILP unchanged. Returns (result or None, reason if None)."""
    G, _ = feasible_graph(ship, net)
    if origin == dest or origin not in G or dest not in G:
        return None, "This vessel cannot reach the destination (draft, access ban or equipment mandate)."
    res = solve_maritime_milp(G, ship, origin, dest, speeds, allow_refuel, mode, max_hours)
    if res is None:
        return None, "The MILP is infeasible with these settings. Try refuelling on, a looser deadline or a wider speed range."
    legs = {d["name"]: (k, d["distance"]) for _, _, k, d in G.edges(keys=True, data=True)}
    names = [n for n, _ in res["leg_plan"]]
    return {**res, "corridor": " -> ".join(names),  # the engine's own label only knows two corridors
            "total_nm": round(sum(legs[n][1] for n in names), 1), "leg_ids": [legs[n][0] for n in names]}, None
