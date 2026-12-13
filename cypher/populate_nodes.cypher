// ==============================================================================
// PHASE 2 - STEP 8: POPULATE INITIAL NODES (31 NODES ACROSS 9 ENTITIES)
// ==============================================================================

// ------------------------------------------------------------------------------
// 1. SHIPS (3 Initial Vessels: Open-Ocean, Naval Seastone, Sea Train)
// ------------------------------------------------------------------------------
MERGE (s1:Ship {ship_id: "SHIP_SUNNY_01"})
SET s1.name = "Thousand Sunny",
    s1.ship_type = "brigantine_sloop",
    s1.navigation_mode = "open_ocean",
    s1.draft = 4.5,
    s1.max_speed = 28.0,
    s1.cruising_speed = 18.0,
    s1.fuel_capacity = 12000.0,
    s1.fuel_type = "cola",
    s1.fuel_consumption_rate = 140.0,
    s1.emission_factor = 12.5,
    s1.hull_strength = 9,
    s1.passenger_capacity = 50,
    s1.passenger_comfort_rating = 8.5,
    s1.data_origin = "mixed";

MERGE (s2:Ship {ship_id: "SHIP_MARINE_01"})
SET s2.name = "Marine Battleship",
    s2.ship_type = "battleship",
    s2.navigation_mode = "open_ocean",
    s2.draft = 7.2,
    s2.max_speed = 22.0,
    s2.cruising_speed = 15.0,
    s2.fuel_capacity = 45000.0,
    s2.fuel_type = "wind_hybrid",
    s2.fuel_consumption_rate = 320.0,
    s2.emission_factor = 28.0,
    s2.hull_strength = 8,
    s2.passenger_capacity = 800,
    s2.passenger_comfort_rating = 6.0,
    s2.data_origin = "mixed";

MERGE (s3:Ship {ship_id: "SHIP_PUFFINGTOM_01"})
SET s3.name = "Puffing Tom",
    s3.ship_type = "sea_train",
    s3.navigation_mode = "sea_rail",
    s3.draft = 3.0,
    s3.max_speed = 35.0,
    s3.cruising_speed = 30.0,
    s3.fuel_capacity = 18000.0,
    s3.fuel_type = "coal_steam",
    s3.fuel_consumption_rate = 260.0,
    s3.emission_factor = 42.0,
    s3.hull_strength = 7,
    s3.passenger_capacity = 300,
    s3.passenger_comfort_rating = 7.5,
    s3.data_origin = "mixed";

// ------------------------------------------------------------------------------
// 2. PORTS (4 Initial Ports of Call)
// ------------------------------------------------------------------------------
MERGE (p1:Port {port_id: "PORT_WATER7_01"})
SET p1.name = "Water 7",
    p1.region = "Paradise",
    p1.latitude = 14.25,
    p1.longitude = 112.80,
    p1.max_draft = 12.0,
    p1.docking_fee = 15000.0,
    p1.port_capacity = 25,
    p1.min_turnaround_hours = 6.0,
    p1.operating_window = "06:00-22:00",
    p1.data_origin = "mixed";

MERGE (p2:Port {port_id: "PORT_ALABASTA_01"})
SET p2.name = "Alabasta",
    p2.region = "Paradise",
    p2.latitude = 11.40,
    p2.longitude = 104.50,
    p2.max_draft = 6.5,
    p2.docking_fee = 8000.0,
    p2.port_capacity = 18,
    p2.min_turnaround_hours = 4.0,
    p2.operating_window = "00:00-24:00",
    p2.data_origin = "mixed";

MERGE (p3:Port {port_id: "PORT_SABAODY_01"})
SET p3.name = "Sabaody Archipelago",
    p3.region = "Paradise",
    p3.latitude = 16.80,
    p3.longitude = 120.10,
    p3.max_draft = 15.0,
    p3.docking_fee = 25000.0,
    p3.port_capacity = 40,
    p3.min_turnaround_hours = 8.0,
    p3.operating_window = "00:00-24:00",
    p3.data_origin = "mixed";

MERGE (p4:Port {port_id: "PORT_FISHMAN_01"})
SET p4.name = "Fish-Man Island",
    p4.region = "Red Line Subsea",
    p4.latitude = 16.85,
    p4.longitude = 120.15,
    p4.max_draft = 20.0,
    p4.docking_fee = 12000.0,
    p4.port_capacity = 20,
    p4.min_turnaround_hours = 6.0,
    p4.operating_window = "00:00-24:00",
    p4.data_origin = "mixed";

// ------------------------------------------------------------------------------
// 3. WEATHER ZONES (4 Initial Maritime Zones)
// ------------------------------------------------------------------------------
MERGE (z1:WeatherZone {zone_id: "ZONE_CALM_BELT_01"})
SET z1.name = "Calm Belt",
    z1.region = "Grand Line Border",
    z1.wave_height = 0.1,
    z1.wind_speed = 0.0,
    z1.visibility = 8.0,
    z1.sea_current_speed = 0.5,
    z1.sea_current_direction = "None",
    z1.navigation_difficulty = 9,
    z1.fuel_penalty_factor = 1.8,
    z1.comfort_penalty_factor = 1.4,
    z1.data_origin = "mixed";

MERGE (z2:WeatherZone {zone_id: "ZONE_FLORIAN_01"})
SET z2.name = "Florian Triangle",
    z2.region = "Paradise",
    z2.wave_height = 2.4,
    z2.wind_speed = 12.0,
    z2.visibility = 0.1,
    z2.sea_current_speed = 2.5,
    z2.sea_current_direction = "Variable",
    z2.navigation_difficulty = 8,
    z2.fuel_penalty_factor = 1.35,
    z2.comfort_penalty_factor = 1.7,
    z2.data_origin = "mixed";

MERGE (z3:WeatherZone {zone_id: "ZONE_ENIES_01"})
SET z3.name = "Enies Lobby Waters",
    z3.region = "Paradise",
    z3.wave_height = 3.2,
    z3.wind_speed = 24.0,
    z3.visibility = 6.0,
    z3.sea_current_speed = 6.5,
    z3.sea_current_direction = "NE",
    z3.navigation_difficulty = 7,
    z3.fuel_penalty_factor = 1.25,
    z3.comfort_penalty_factor = 1.5,
    z3.data_origin = "mixed";

MERGE (z4:WeatherZone {zone_id: "ZONE_PUNK_HAZARD_01"})
SET z4.name = "Punk Hazard Waters",
    z4.region = "New World",
    z4.wave_height = 4.8,
    z4.wind_speed = 34.0,
    z4.visibility = 2.5,
    z4.sea_current_speed = 5.0,
    z4.sea_current_direction = "N",
    z4.navigation_difficulty = 9,
    z4.fuel_penalty_factor = 1.65,
    z4.comfort_penalty_factor = 1.9,
    z4.data_origin = "mixed";

// ------------------------------------------------------------------------------
// 4. REGULATIONS (4 Initial Maritime Rules & Tariffs)
// ------------------------------------------------------------------------------
MERGE (r1:Regulation {regulation_id: "REG_COATING_FMI_01"})
SET r1.name = "Fish-Man Island Coating Mandate",
    r1.description = "Vessels descending to Fish-Man Island must possess active Yarukiman bubble coating.",
    r1.regulation_type = "equipment_mandate",
    r1.jurisdiction_scope = "Local Port Authority / Physical Law",
    r1.is_hard_constraint = true,
    r1.penalty_cost = 0.0,
    r1.banned_ship_types = [],
    r1.effective_condition = "always",
    r1.severity_level = "Critical",
    r1.data_origin = "mixed";

MERGE (r2:Regulation {regulation_id: "REG_CALM_SEASTONE_01"})
SET r2.name = "Calm Belt Seastone Hull Requirement",
    r2.description = "Crossing the Calm Belt requires Seastone hull plating to prevent Sea King detection.",
    r2.regulation_type = "equipment_mandate",
    r2.jurisdiction_scope = "Physical Law / Naval Doctrine",
    r2.is_hard_constraint = true,
    r2.penalty_cost = 0.0,
    r2.banned_ship_types = [],
    r2.effective_condition = "always",
    r2.severity_level = "Critical",
    r2.data_origin = "mixed";

MERGE (r3:Regulation {regulation_id: "REG_BUSTER_CALL_01"})
SET r3.name = "Buster Call Zone Restrictions",
    r3.description = "Non-naval vessels are strictly barred from entering active Buster Call exclusion waters.",
    r3.regulation_type = "access_ban",
    r3.jurisdiction_scope = "World Government",
    r3.is_hard_constraint = true,
    r3.penalty_cost = 0.0,
    r3.banned_ship_types = ["brigantine_sloop", "galleon", "cruise_liner"],
    r3.effective_condition = "active_buster_call",
    r3.severity_level = "Critical",
    r3.data_origin = "mixed";

MERGE (r4:Regulation {regulation_id: "REG_TENRYUUBITO_TAX_01"})
SET r4.name = "Tenryuubito Tribute Tax",
    r4.description = "Mandatory Celestial Dragon transit tariff levied on non-exempt vessels near Sabaody/Red Line.",
    r4.regulation_type = "fiscal_tariff",
    r4.jurisdiction_scope = "World Government",
    r4.is_hard_constraint = false,
    r4.penalty_cost = 100000.0,
    r4.banned_ship_types = [],
    r4.effective_condition = "always",
    r4.severity_level = "High",
    r4.data_origin = "mixed";

// ------------------------------------------------------------------------------
// 5. SUPPORTING ENABLER & NETWORK NODES (16 Nodes from Approved Ontology)
// ------------------------------------------------------------------------------
// Equipment (4)
MERGE (e1:Equipment {equipment_id: "EQ_COATING_01"})
SET e1.name = "Yarukiman Bubble Coating",
    e1.category = "hull_protection",
    e1.description = "Resin membrane enclosing a ship for underwater descent to Fish-Man Island.",
    e1.is_consumable = true,
    e1.data_origin = "canonical";

MERGE (e2:Equipment {equipment_id: "EQ_SEASTONE_01"})
SET e2.name = "Seastone Hull Plating",
    e2.category = "hull_protection",
    e2.description = "Kairoseki-lined keel that emits ocean energy, masking the vessel from Sea Kings.",
    e2.is_consumable = false,
    e2.data_origin = "canonical";

MERGE (e3:Equipment {equipment_id: "EQ_LOGPOSE_01"})
SET e3.name = "Grand Line Log Pose",
    e3.category = "navigation",
    e3.description = "Specialized compass calibrated to island magnetic fields.",
    e3.is_consumable = false,
    e3.data_origin = "canonical";

MERGE (e4:Equipment {equipment_id: "EQ_FOGBEACON_01"})
SET e4.name = "High-Intensity Fog Beacon",
    e4.category = "navigation",
    e4.description = "Long-range optical and acoustic beacon for dense fog navigation.",
    e4.is_consumable = false,
    e4.data_origin = "simulated";

// Services (3)
MERGE (sv1:Service {service_id: "SRV_COATING_01"})
SET sv1.name = "Ship Bubble Coating",
    sv1.category = "compliance_prep",
    sv1.description = "Application of Yarukiman mangrove resin coating by certified mechanics.",
    sv1.data_origin = "canonical";

MERGE (sv2:Service {service_id: "SRV_REPAIR_01"})
SET sv2.name = "Shipyard Hull Repair",
    sv2.category = "maintenance",
    sv2.description = "Full structural drydock inspection, timber replacement, and hull reinforcement.",
    sv2.data_origin = "canonical";

MERGE (sv3:Service {service_id: "SRV_LOGRESET_01"})
SET sv3.name = "Log Pose Magnetic Reset",
    sv3.category = "navigation_calibration",
    sv3.description = "Recording island magnetic signature to lock onto the next Grand Line island.",
    sv3.data_origin = "canonical";

// NavigationHazards (3)
MERGE (h1:NavigationHazard {hazard_id: "HAZ_SEAKING_01"})
SET h1.name = "Sea King Nest",
    h1.hazard_type = "biological",
    h1.base_risk_score = 10,
    h1.description = "Colossal marine beasts capable of destroying unshielded hulls instantly.",
    h1.data_origin = "mixed";

MERGE (h2:NavigationHazard {hazard_id: "HAZ_FOG_01"})
SET h2.name = "Supernatural Dense Fog",
    h2.hazard_type = "atmospheric",
    h2.base_risk_score = 7,
    h2.description = "Near-zero visibility conditions causing disorientation and collision risk.",
    h2.data_origin = "mixed";

MERGE (h3:NavigationHazard {hazard_id: "HAZ_THERMAL_01"})
SET h3.name = "Extreme Thermal & Current Shear",
    h3.hazard_type = "atmospheric",
    h3.base_risk_score = 8,
    h3.description = "Violent clash of freezing and blazing currents destabilizing hulls and passenger comfort.",
    h3.data_origin = "mixed";

// Legs (4)
MERGE (l1:Leg {leg_id: "LEG_ALA_W7_01"})
SET l1.name = "Alabasta -> Water 7",
    l1.distance = 620.0,
    l1.base_travel_hours = 41.3,
    l1.required_navigation_mode = "open_ocean",
    l1.min_depth = 15.0,
    l1.data_origin = "mixed";

MERGE (l2:Leg {leg_id: "LEG_W7_SAB_01"})
SET l2.name = "Water 7 -> Sabaody Archipelago",
    l2.distance = 840.0,
    l2.base_travel_hours = 56.0,
    l2.required_navigation_mode = "open_ocean",
    l2.min_depth = 20.0,
    l2.data_origin = "mixed";

MERGE (l3:Leg {leg_id: "LEG_SAB_FMI_01"})
SET l3.name = "Sabaody Archipelago -> Fish-Man Island",
    l3.distance = 55.0,
    l3.base_travel_hours = 3.7,
    l3.required_navigation_mode = "submersible_coated",
    l3.data_origin = "mixed";

MERGE (l4:Leg {leg_id: "LEG_W7_EL_RAIL_01"})
SET l4.name = "Water 7 -> Enies Lobby Sea Rail",
    l4.distance = 180.0,
    l4.base_travel_hours = 6.0,
    l4.required_navigation_mode = "sea_rail",
    l4.data_origin = "mixed";

// Routes (2)
MERGE (rt1:Route {route_id: "RTE_W7_FMI_STD"})
SET rt1.name = "Water 7 to Fish-Man Island via Sabaody",
    rt1.route_type = "standard_voyage",
    rt1.allowed_navigation_modes = ["open_ocean", "submersible_coated"],
    rt1.total_distance = 895.0,
    rt1.estimated_duration_hours = 67.7,
    rt1.status = "active",
    rt1.data_origin = "derived";

MERGE (rt2:Route {route_id: "RTE_ALA_FMI_FULL"})
SET rt2.name = "Alabasta to Fish-Man Island Multi-Stop Corridor",
    rt2.route_type = "standard_voyage",
    rt2.allowed_navigation_modes = ["open_ocean", "submersible_coated"],
    rt2.total_distance = 1515.0,
    rt2.estimated_duration_hours = 115.0,
    rt2.status = "active",
    rt2.data_origin = "derived";