"""Alert rules. Levels come only from graph data: hazard severity, access bans, equipment mandates."""
RANK = {"critical": 2, "high": 1}
ORDER = {"Critical": 0, "Warning": 1, "Info": 2}


def as_list(value) -> list:
    return value if isinstance(value, list) else ([value] if value else [])


def zone_severity(zone: dict) -> int:
    return max((RANK.get(str(h["severity"]).lower(), 0) for h in zone["hazards"]), default=0)


def is_exempt(reg: dict) -> bool:
    return bool(reg.get("exempt")) and str(reg["exempt"]).lower() != "false"


def status_of(reg: dict, ship: dict, equipment: set) -> tuple[str, list]:
    """How a regulation affects one vessel, and which required equipment it lacks."""
    exempt = is_exempt(reg)
    banned = ship.get("ship_type") in as_list(reg.get("banned_ship_types"))
    missing = [e for e in reg["requires"] if e not in equipment]
    if banned and not exempt:
        return "Prohibited", missing
    if missing and not exempt:
        return "Equipment missing", missing
    return ("Exempt" if exempt else "Applies"), missing


def build_alerts(zones: list, regulations: list, ship: dict, equipment: set) -> list[dict]:
    alerts = []
    for z in zones:
        for h in z["hazards"]:
            level = {2: "Critical", 1: "Warning"}.get(RANK.get(str(h["severity"]).lower(), 0), "Info")
            alerts.append(dict(level=level, source="Weather", title=f"{z['name']}: {h['hazard']}",
                               detail=f"Severity {h['severity']}, base risk {h['base_risk']}, "
                                      f"local multiplier {h['risk_multiplier']}"))
        if not z["hazards"]:
            alerts.append(dict(level="Info", source="Weather", title=z["name"], detail="No hazard recorded"))
    for r in regulations:
        status, missing = status_of(r, ship, equipment)
        scope = ", ".join(t["name"] for t in r["applies_to"]) or "the whole network"
        cond = f" Condition: {r['effective_condition']}." if r.get("effective_condition") else ""
        if status == "Prohibited":
            alerts.append(dict(level="Critical", source="Regulation", title=f"{r['name']}: {ship['name']} is prohibited",
                               detail=f"{ship.get('ship_type')} vessels are banned in {scope}.{cond}"))
        elif status == "Equipment missing":
            alerts.append(dict(level="Warning", source="Regulation", title=f"{r['name']}: equipment required",
                               detail=f"{ship['name']} lacks {', '.join(missing)} for {scope}.{cond}"))
        else:
            alerts.append(dict(level="Info", source="Regulation", title=r["name"],
                               detail=f"{r.get('regulation_type')} rule for {scope}" + (" (vessel exempt)" if status == "Exempt" else "") + "." + cond))
    return sorted(alerts, key=lambda a: ORDER[a["level"]])


def simulate_alerts(zones: list, k: float) -> list[dict]:
    """Storm what-if: scale each hazard score (base risk x local multiplier) by k and flag hazards that cross
    the severity bands of the graph's own ratings (lowest score rated High, lowest rated Critical)."""
    if k <= 1.0:
        return []
    scored = [(z, h, h["base_risk"] * h["risk_multiplier"], RANK.get(str(h["severity"]).lower(), 0))
              for z in zones for h in z["hazards"] if h["base_risk"] is not None and h["risk_multiplier"] is not None]
    band = {r: min((s for _, _, s, rank in scored if rank >= r), default=None) for r in (1, 2)}
    alerts = []
    for z, h, s, rank in scored:
        new = 2 if band[2] is not None and s * k >= band[2] else 1 if band[1] is not None and s * k >= band[1] else 0
        if new > rank:
            level = {2: "Critical", 1: "Warning"}[new]
            alerts.append(dict(level=level, source="Simulation", title=f"{z['name']}: {h['hazard']} (SIMULATED)",
                               detail=f"At x{k:.1f} storm intensity the hazard score rises from {s:.1f} to {s * k:.1f}, "
                                      f"entering the {level} band."))
    return alerts