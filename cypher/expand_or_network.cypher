// ==============================================================================
// PHASE 4 - STEP 13: MULTI-OBJECTIVE ROUTING NETWORK EXPANSION
// Adds 7 Nodes (1 Port, 1 WeatherZone, 1 Hazard, 4 Legs) & 15 Relationships
// ==============================================================================

// ------------------------------------------------------------------------------
// 1. NEW NODES (7)
// ------------------------------------------------------------------------------
// Port: Enies Lobby (closes V1a dangling Sea Train leg & enables judicial corridor)
MERGE (p:Port {port_id: "PORT_ENIES_01"})
SET p.name = "Enies Lobby",
    p.region = "Paradise",
    p.latitude = 15.10,
    p.longitude = 115.60,
    p.max_draft = 14.0,
    p.docking_fee = 10000.0,
    p.port_capacity = 20,
    p.min_turnaround_hours = 5.0,
    p.operating_window = "00:00-24:00",
    p.data_origin = "mixed";

// WeatherZone: Calm southern trade-wind corridor (enables comfort/fuel Pareto trade-off)
MERGE (z:WeatherZone {zone_id: "ZONE_PARADISE_CALM_01"})
SET z.name = "Paradise Trade-Wind Corridor",
    z.region = "Paradise",
    z.wave_height = 0.8,
    z.wind_speed = 14.0,
    z.visibility = 10.0,
    z.sea_current_speed = 1.5,
    z.sea_current_direction = "E",
    z.navigation_difficulty = 2,
    z.fuel_penalty_factor = 1.05,
    z.comfort_penalty_factor = 1.05,
    z.data_origin = "simulated";

// NavigationHazard: Tarai Current Whirlpools for Enies Lobby Waters
MERGE (h:NavigationHazard {hazard_id: "HAZ_WHIRLPOOL_01"})
SET h.name = "Tarai Current Whirlpools",
    h.hazard_type = "hydrodynamic",
    h.base_risk_score = 8,
    h.description = "High-velocity vortex currents surrounding the Judicial Island gates.",
    h.data_origin = "mixed";

// Competing Open-Ocean Legs (4)
MERGE (l1:Leg {leg_id: "LEG_W7_EL_OCEAN_01"})
SET l1.name = "Water 7 -> Enies Lobby (Open Ocean)",
    l1.distance = 210.0,
    l1.base_travel_hours = 14.0,
    l1.required_navigation_mode = "open_ocean",
    l1.min_depth = 18.0,
    l1.data_origin = "simulated";

MERGE (l2:Leg {leg_id: "LEG_EL_SAB_01"})
SET l2.name = "Enies Lobby -> Sabaody Archipelago",
    l2.distance = 540.0,
    l2.base_travel_hours = 36.0,
    l2.required_navigation_mode = "open_ocean",
    l2.min_depth = 20.0,
    l2.data_origin = "simulated";

MERGE (l3:Leg {leg_id: "LEG_W7_SAB_SOUTH_01"})
SET l3.name = "Water 7 -> Sabaody (Trade-Wind Detour)",
    l3.distance = 910.0,
    l3.base_travel_hours = 60.7,
    l3.required_navigation_mode = "open_ocean",
    l3.min_depth = 25.0,
    l3.data_origin = "simulated";

MERGE (l4:Leg {leg_id: "LEG_W7_SAB_CALM_01"})
SET l4.name = "Water 7 -> Sabaody (Calm Belt Express)",
    l4.distance = 610.0,
    l4.base_travel_hours = 40.7,
    l4.required_navigation_mode = "open_ocean",
    l4.min_depth = 30.0,
    l4.data_origin = "simulated";

// ------------------------------------------------------------------------------
// 2. GAP-CLOSING RELATIONSHIPS (3)
// ------------------------------------------------------------------------------
// Close V1a: Connect Puffing Tom Sea Rail leg to Enies Lobby
MATCH (l:Leg {leg_id: "LEG_W7_EL_RAIL_01"})
MATCH (p:Port {port_id: "PORT_ENIES_01"})
MERGE (l)-[:ARRIVES_AT]->(p);

// Link Tarai Current Whirlpools to Enies Lobby Waters
MATCH (z:WeatherZone {zone_id: "ZONE_ENIES_01"})
MATCH (h:NavigationHazard {hazard_id: "HAZ_WHIRLPOOL_01"})
MERGE (z)-[r:HAS_HAZARD]->(h)
SET r.local_severity = "High",
    r.risk_multiplier = 1.9;

// Map Alabasta -> Water 7 leg to the calm Paradise Trade-Wind Corridor
MATCH (l:Leg {leg_id: "LEG_ALA_W7_01"})
MATCH (z:WeatherZone {zone_id: "ZONE_PARADISE_CALM_01"})
MERGE (l)-[r:CROSSES]->(z)
SET r.exposure_ratio = 0.60;

// ------------------------------------------------------------------------------
// 3. COMPETING CORRIDOR RELATIONSHIPS (12)
// ------------------------------------------------------------------------------
// Leg A1: Water 7 -> Enies Lobby (Open Ocean)
MATCH (l:Leg {leg_id: "LEG_W7_EL_OCEAN_01"})
MATCH (p:Port {port_id: "PORT_WATER7_01"})
MERGE (l)-[:DEPARTS_FROM]->(p);

MATCH (l:Leg {leg_id: "LEG_W7_EL_OCEAN_01"})
MATCH (p:Port {port_id: "PORT_ENIES_01"})
MERGE (l)-[:ARRIVES_AT]->(p);

MATCH (l:Leg {leg_id: "LEG_W7_EL_OCEAN_01"})
MATCH (z:WeatherZone {zone_id: "ZONE_ENIES_01"})
MERGE (l)-[r:CROSSES]->(z)
SET r.exposure_ratio = 0.50;

// Leg A2: Enies Lobby -> Sabaody Archipelago
MATCH (l:Leg {leg_id: "LEG_EL_SAB_01"})
MATCH (p:Port {port_id: "PORT_ENIES_01"})
MERGE (l)-[:DEPARTS_FROM]->(p);

MATCH (l:Leg {leg_id: "LEG_EL_SAB_01"})
MATCH (p:Port {port_id: "PORT_SABAODY_01"})
MERGE (l)-[:ARRIVES_AT]->(p);

MATCH (l:Leg {leg_id: "LEG_EL_SAB_01"})
MATCH (z:WeatherZone {zone_id: "ZONE_ENIES_01"})
MERGE (l)-[r:CROSSES]->(z)
SET r.exposure_ratio = 0.30;

// Leg B: Water 7 -> Sabaody (Trade-Wind Detour)
MATCH (l:Leg {leg_id: "LEG_W7_SAB_SOUTH_01"})
MATCH (p:Port {port_id: "PORT_WATER7_01"})
MERGE (l)-[:DEPARTS_FROM]->(p);

MATCH (l:Leg {leg_id: "LEG_W7_SAB_SOUTH_01"})
MATCH (p:Port {port_id: "PORT_SABAODY_01"})
MERGE (l)-[:ARRIVES_AT]->(p);

MATCH (l:Leg {leg_id: "LEG_W7_SAB_SOUTH_01"})
MATCH (z:WeatherZone {zone_id: "ZONE_PARADISE_CALM_01"})
MERGE (l)-[r:CROSSES]->(z)
SET r.exposure_ratio = 0.85;

// Leg C: Water 7 -> Sabaody (Calm Belt Express)
MATCH (l:Leg {leg_id: "LEG_W7_SAB_CALM_01"})
MATCH (p:Port {port_id: "PORT_WATER7_01"})
MERGE (l)-[:DEPARTS_FROM]->(p);

MATCH (l:Leg {leg_id: "LEG_W7_SAB_CALM_01"})
MATCH (p:Port {port_id: "PORT_SABAODY_01"})
MERGE (l)-[:ARRIVES_AT]->(p);

MATCH (l:Leg {leg_id: "LEG_W7_SAB_CALM_01"})
MATCH (z:WeatherZone {zone_id: "ZONE_CALM_BELT_01"})
MERGE (l)-[r:CROSSES]->(z)
SET r.exposure_ratio = 0.70;