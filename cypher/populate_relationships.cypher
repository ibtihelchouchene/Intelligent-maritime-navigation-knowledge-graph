// ==============================================================================
// PHASE 2 - STEP 9: CREATE RELATIONSHIPS (55 EDGES ACROSS 16 ONTOLOGY PATTERNS)
// ==============================================================================

// ------------------------------------------------------------------------------
// 1. ROUTE -> PORT (DEPARTS_FROM, ARRIVES_AT) [4 relationships]
// ------------------------------------------------------------------------------
MATCH (rt:Route {route_id: "RTE_W7_FMI_STD"})
MATCH (p:Port {port_id: "PORT_WATER7_01"})
MERGE (rt)-[:DEPARTS_FROM]->(p);

MATCH (rt:Route {route_id: "RTE_W7_FMI_STD"})
MATCH (p:Port {port_id: "PORT_FISHMAN_01"})
MERGE (rt)-[:ARRIVES_AT]->(p);

MATCH (rt:Route {route_id: "RTE_ALA_FMI_FULL"})
MATCH (p:Port {port_id: "PORT_ALABASTA_01"})
MERGE (rt)-[:DEPARTS_FROM]->(p);

MATCH (rt:Route {route_id: "RTE_ALA_FMI_FULL"})
MATCH (p:Port {port_id: "PORT_FISHMAN_01"})
MERGE (rt)-[:ARRIVES_AT]->(p);

// ------------------------------------------------------------------------------
// 2. ROUTE -> LEG (CONTAINS_LEG {sequence_order}) [5 relationships]
// ------------------------------------------------------------------------------
// Route 1: Water 7 -> Sabaody -> Fish-Man Island
MATCH (rt:Route {route_id: "RTE_W7_FMI_STD"})
MATCH (l:Leg {leg_id: "LEG_W7_SAB_01"})
MERGE (rt)-[r:CONTAINS_LEG]->(l)
SET r.sequence_order = 1;

MATCH (rt:Route {route_id: "RTE_W7_FMI_STD"})
MATCH (l:Leg {leg_id: "LEG_SAB_FMI_01"})
MERGE (rt)-[r:CONTAINS_LEG]->(l)
SET r.sequence_order = 2;

// Route 2: Alabasta -> Water 7 -> Sabaody -> Fish-Man Island (reuses Legs 2 & 3)
MATCH (rt:Route {route_id: "RTE_ALA_FMI_FULL"})
MATCH (l:Leg {leg_id: "LEG_ALA_W7_01"})
MERGE (rt)-[r:CONTAINS_LEG]->(l)
SET r.sequence_order = 1;

MATCH (rt:Route {route_id: "RTE_ALA_FMI_FULL"})
MATCH (l:Leg {leg_id: "LEG_W7_SAB_01"})
MERGE (rt)-[r:CONTAINS_LEG]->(l)
SET r.sequence_order = 2;

MATCH (rt:Route {route_id: "RTE_ALA_FMI_FULL"})
MATCH (l:Leg {leg_id: "LEG_SAB_FMI_01"})
MERGE (rt)-[r:CONTAINS_LEG]->(l)
SET r.sequence_order = 3;

// ------------------------------------------------------------------------------
// 3. LEG -> PORT (DEPARTS_FROM, ARRIVES_AT) [7 relationships]
//    Note: LEG_W7_EL_RAIL_01 intentionally omits ARRIVES_AT (Enies Lobby port
//    not yet in 4-port starter set) to test missing-link detection in Step 12.
// ------------------------------------------------------------------------------
MATCH (l:Leg {leg_id: "LEG_ALA_W7_01"})
MATCH (p:Port {port_id: "PORT_ALABASTA_01"})
MERGE (l)-[:DEPARTS_FROM]->(p);

MATCH (l:Leg {leg_id: "LEG_ALA_W7_01"})
MATCH (p:Port {port_id: "PORT_WATER7_01"})
MERGE (l)-[:ARRIVES_AT]->(p);

MATCH (l:Leg {leg_id: "LEG_W7_SAB_01"})
MATCH (p:Port {port_id: "PORT_WATER7_01"})
MERGE (l)-[:DEPARTS_FROM]->(p);

MATCH (l:Leg {leg_id: "LEG_W7_SAB_01"})
MATCH (p:Port {port_id: "PORT_SABAODY_01"})
MERGE (l)-[:ARRIVES_AT]->(p);

MATCH (l:Leg {leg_id: "LEG_SAB_FMI_01"})
MATCH (p:Port {port_id: "PORT_SABAODY_01"})
MERGE (l)-[:DEPARTS_FROM]->(p);

MATCH (l:Leg {leg_id: "LEG_SAB_FMI_01"})
MATCH (p:Port {port_id: "PORT_FISHMAN_01"})
MERGE (l)-[:ARRIVES_AT]->(p);

MATCH (l:Leg {leg_id: "LEG_W7_EL_RAIL_01"})
MATCH (p:Port {port_id: "PORT_WATER7_01"})
MERGE (l)-[:DEPARTS_FROM]->(p);

// ------------------------------------------------------------------------------
// 4. LEG -> WEATHERZONE (CROSSES {exposure_ratio}) [2 relationships]
// ------------------------------------------------------------------------------
MATCH (l:Leg {leg_id: "LEG_W7_SAB_01"})
MATCH (z:WeatherZone {zone_id: "ZONE_FLORIAN_01"})
MERGE (l)-[r:CROSSES]->(z)
SET r.exposure_ratio = 0.45;

MATCH (l:Leg {leg_id: "LEG_W7_EL_RAIL_01"})
MATCH (z:WeatherZone {zone_id: "ZONE_ENIES_01"})
MERGE (l)-[r:CROSSES]->(z)
SET r.exposure_ratio = 0.35;

// ------------------------------------------------------------------------------
// 5. WEATHERZONE -> NAVIGATIONHAZARD (HAS_HAZARD) [3 relationships]
// ------------------------------------------------------------------------------
MATCH (z:WeatherZone {zone_id: "ZONE_CALM_BELT_01"})
MATCH (h:NavigationHazard {hazard_id: "HAZ_SEAKING_01"})
MERGE (z)-[r:HAS_HAZARD]->(h)
SET r.local_severity = "Critical",
    r.risk_multiplier = 2.5;

MATCH (z:WeatherZone {zone_id: "ZONE_FLORIAN_01"})
MATCH (h:NavigationHazard {hazard_id: "HAZ_FOG_01"})
MERGE (z)-[r:HAS_HAZARD]->(h)
SET r.local_severity = "High",
    r.risk_multiplier = 1.8;

MATCH (z:WeatherZone {zone_id: "ZONE_PUNK_HAZARD_01"})
MATCH (h:NavigationHazard {hazard_id: "HAZ_THERMAL_01"})
MERGE (z)-[r:HAS_HAZARD]->(h)
SET r.local_severity = "Critical",
    r.risk_multiplier = 2.2;

// ------------------------------------------------------------------------------
// 6. REGULATION -> WEATHERZONE | PORT (APPLIES_TO) [4 relationships]
// ------------------------------------------------------------------------------
MATCH (reg:Regulation {regulation_id: "REG_CALM_SEASTONE_01"})
MATCH (z:WeatherZone {zone_id: "ZONE_CALM_BELT_01"})
MERGE (reg)-[:APPLIES_TO]->(z);

MATCH (reg:Regulation {regulation_id: "REG_BUSTER_CALL_01"})
MATCH (z:WeatherZone {zone_id: "ZONE_ENIES_01"})
MERGE (reg)-[:APPLIES_TO]->(z);

MATCH (reg:Regulation {regulation_id: "REG_COATING_FMI_01"})
MATCH (p:Port {port_id: "PORT_FISHMAN_01"})
MERGE (reg)-[:APPLIES_TO]->(p);

MATCH (reg:Regulation {regulation_id: "REG_TENRYUUBITO_TAX_01"})
MATCH (p:Port {port_id: "PORT_SABAODY_01"})
MERGE (reg)-[:APPLIES_TO]->(p);

// ------------------------------------------------------------------------------
// 7. SHIP -> REGULATION (SUBJECT_TO {exemption_status}) [10 relationships]
// ------------------------------------------------------------------------------
// Thousand Sunny (non-exempt from all 4 regulations)
MATCH (s:Ship {ship_id: "SHIP_SUNNY_01"})
MATCH (reg:Regulation {regulation_id: "REG_COATING_FMI_01"})
MERGE (s)-[r:SUBJECT_TO]->(reg)
SET r.exemption_status = false;

MATCH (s:Ship {ship_id: "SHIP_SUNNY_01"})
MATCH (reg:Regulation {regulation_id: "REG_CALM_SEASTONE_01"})
MERGE (s)-[r:SUBJECT_TO]->(reg)
SET r.exemption_status = false;

MATCH (s:Ship {ship_id: "SHIP_SUNNY_01"})
MATCH (reg:Regulation {regulation_id: "REG_BUSTER_CALL_01"})
MERGE (s)-[r:SUBJECT_TO]->(reg)
SET r.exemption_status = false;

MATCH (s:Ship {ship_id: "SHIP_SUNNY_01"})
MATCH (reg:Regulation {regulation_id: "REG_TENRYUUBITO_TAX_01"})
MERGE (s)-[r:SUBJECT_TO]->(reg)
SET r.exemption_status = false;

// Marine Battleship (subject to physical laws, exempt from WG bans & taxes)
MATCH (s:Ship {ship_id: "SHIP_MARINE_01"})
MATCH (reg:Regulation {regulation_id: "REG_COATING_FMI_01"})
MERGE (s)-[r:SUBJECT_TO]->(reg)
SET r.exemption_status = false;

MATCH (s:Ship {ship_id: "SHIP_MARINE_01"})
MATCH (reg:Regulation {regulation_id: "REG_CALM_SEASTONE_01"})
MERGE (s)-[r:SUBJECT_TO]->(reg)
SET r.exemption_status = false;

MATCH (s:Ship {ship_id: "SHIP_MARINE_01"})
MATCH (reg:Regulation {regulation_id: "REG_BUSTER_CALL_01"})
MERGE (s)-[r:SUBJECT_TO]->(reg)
SET r.exemption_status = true;

MATCH (s:Ship {ship_id: "SHIP_MARINE_01"})
MATCH (reg:Regulation {regulation_id: "REG_TENRYUUBITO_TAX_01"})
MERGE (s)-[r:SUBJECT_TO]->(reg)
SET r.exemption_status = true;

// Puffing Tom (civilian Sea Train operating in Paradise / Enies Lobby waters)
MATCH (s:Ship {ship_id: "SHIP_PUFFINGTOM_01"})
MATCH (reg:Regulation {regulation_id: "REG_BUSTER_CALL_01"})
MERGE (s)-[r:SUBJECT_TO]->(reg)
SET r.exemption_status = false;

MATCH (s:Ship {ship_id: "SHIP_PUFFINGTOM_01"})
MATCH (reg:Regulation {regulation_id: "REG_TENRYUUBITO_TAX_01"})
MERGE (s)-[r:SUBJECT_TO]->(reg)
SET r.exemption_status = false;

// ------------------------------------------------------------------------------
// 8. REGULATION -> EQUIPMENT (REQUIRES) [2 relationships]
// ------------------------------------------------------------------------------
MATCH (reg:Regulation {regulation_id: "REG_COATING_FMI_01"})
MATCH (eq:Equipment {equipment_id: "EQ_COATING_01"})
MERGE (reg)-[:REQUIRES]->(eq);

MATCH (reg:Regulation {regulation_id: "REG_CALM_SEASTONE_01"})
MATCH (eq:Equipment {equipment_id: "EQ_SEASTONE_01"})
MERGE (reg)-[:REQUIRES]->(eq);

// ------------------------------------------------------------------------------
// 9. SHIP -> EQUIPMENT (HAS_EQUIPMENT {operational_status}) [4 relationships]
// ------------------------------------------------------------------------------
// Thousand Sunny carries Log Pose + Fog Beacon (intentionally lacks Coating & Seastone)
MATCH (s:Ship {ship_id: "SHIP_SUNNY_01"})
MATCH (eq:Equipment {equipment_id: "EQ_LOGPOSE_01"})
MERGE (s)-[r:HAS_EQUIPMENT]->(eq)
SET r.operational_status = "active";

MATCH (s:Ship {ship_id: "SHIP_SUNNY_01"})
MATCH (eq:Equipment {equipment_id: "EQ_FOGBEACON_01"})
MERGE (s)-[r:HAS_EQUIPMENT]->(eq)
SET r.operational_status = "active";

// Marine Battleship carries Seastone Hull Plating + Log Pose
MATCH (s:Ship {ship_id: "SHIP_MARINE_01"})
MATCH (eq:Equipment {equipment_id: "EQ_SEASTONE_01"})
MERGE (s)-[r:HAS_EQUIPMENT]->(eq)
SET r.operational_status = "active";

MATCH (s:Ship {ship_id: "SHIP_MARINE_01"})
MATCH (eq:Equipment {equipment_id: "EQ_LOGPOSE_01"})
MERGE (s)-[r:HAS_EQUIPMENT]->(eq)
SET r.operational_status = "active";

// ------------------------------------------------------------------------------
// 10. EQUIPMENT -> NAVIGATIONHAZARD (MITIGATES) [2 relationships]
// ------------------------------------------------------------------------------
MATCH (eq:Equipment {equipment_id: "EQ_SEASTONE_01"})
MATCH (h:NavigationHazard {hazard_id: "HAZ_SEAKING_01"})
MERGE (eq)-[r:MITIGATES]->(h)
SET r.mitigation_level = "High";

MATCH (eq:Equipment {equipment_id: "EQ_FOGBEACON_01"})
MATCH (h:NavigationHazard {hazard_id: "HAZ_FOG_01"})
MERGE (eq)-[r:MITIGATES]->(h)
SET r.mitigation_level = "Partial";

// ------------------------------------------------------------------------------
// 11. PORT -> SERVICE (PROVIDES {service_fee, duration_hours, is_available}) [7]
// ------------------------------------------------------------------------------
MATCH (p:Port {port_id: "PORT_WATER7_01"})
MATCH (sv:Service {service_id: "SRV_REPAIR_01"})
MERGE (p)-[r:PROVIDES]->(sv)
SET r.service_fee = 30000.0,
    r.duration_hours = 24.0,
    r.is_available = true;

MATCH (p:Port {port_id: "PORT_WATER7_01"})
MATCH (sv:Service {service_id: "SRV_LOGRESET_01"})
MERGE (p)-[r:PROVIDES]->(sv)
SET r.service_fee = 0.0,
    r.duration_hours = 168.0,
    r.is_available = true;

MATCH (p:Port {port_id: "PORT_ALABASTA_01"})
MATCH (sv:Service {service_id: "SRV_LOGRESET_01"})
MERGE (p)-[r:PROVIDES]->(sv)
SET r.service_fee = 0.0,
    r.duration_hours = 24.0,
    r.is_available = true;

MATCH (p:Port {port_id: "PORT_SABAODY_01"})
MATCH (sv:Service {service_id: "SRV_COATING_01"})
MERGE (p)-[r:PROVIDES]->(sv)
SET r.service_fee = 50000.0,
    r.duration_hours = 72.0,
    r.is_available = true;

MATCH (p:Port {port_id: "PORT_SABAODY_01"})
MATCH (sv:Service {service_id: "SRV_REPAIR_01"})
MERGE (p)-[r:PROVIDES]->(sv)
SET r.service_fee = 40000.0,
    r.duration_hours = 36.0,
    r.is_available = true;

MATCH (p:Port {port_id: "PORT_SABAODY_01"})
MATCH (sv:Service {service_id: "SRV_LOGRESET_01"})
MERGE (p)-[r:PROVIDES]->(sv)
SET r.service_fee = 0.0,
    r.duration_hours = 12.0,
    r.is_available = true;

MATCH (p:Port {port_id: "PORT_FISHMAN_01"})
MATCH (sv:Service {service_id: "SRV_LOGRESET_01"})
MERGE (p)-[r:PROVIDES]->(sv)
SET r.service_fee = 0.0,
    r.duration_hours = 12.0,
    r.is_available = true;

// ------------------------------------------------------------------------------
// 12. SERVICE -> EQUIPMENT (ENABLES) [2 relationships]
// ------------------------------------------------------------------------------
MATCH (sv:Service {service_id: "SRV_COATING_01"})
MATCH (eq:Equipment {equipment_id: "EQ_COATING_01"})
MERGE (sv)-[:ENABLES]->(eq);

MATCH (sv:Service {service_id: "SRV_LOGRESET_01"})
MATCH (eq:Equipment {equipment_id: "EQ_LOGPOSE_01"})
MERGE (sv)-[:ENABLES]->(eq);

// ------------------------------------------------------------------------------
// 13. SHIP -> SERVICE (REQUIRES {priority}) [3 relationships]
// ------------------------------------------------------------------------------
MATCH (s:Ship {ship_id: "SHIP_SUNNY_01"})
MATCH (sv:Service {service_id: "SRV_COATING_01"})
MERGE (s)-[r:REQUIRES]->(sv)
SET r.priority = "Mandatory";

MATCH (s:Ship {ship_id: "SHIP_SUNNY_01"})
MATCH (sv:Service {service_id: "SRV_REPAIR_01"})
MERGE (s)-[r:REQUIRES]->(sv)
SET r.priority = "Routine";

MATCH (s:Ship {ship_id: "SHIP_PUFFINGTOM_01"})
MATCH (sv:Service {service_id: "SRV_REPAIR_01"})
MERGE (s)-[r:REQUIRES]->(sv)
SET r.priority = "Recommended";