// ==============================================================================
// 0. CLEANUP: DROP 15 LEGACY CONSTRAINTS FROM EARLIER DATABASE SNAPSHOT
// ==============================================================================
DROP CONSTRAINT ship_fuelprice_exists IF EXISTS;
DROP CONSTRAINT ship_fuelprice_type IF EXISTS;
DROP CONSTRAINT leg_fuelcost_exists IF EXISTS;
DROP CONSTRAINT leg_fuelcost_type IF EXISTS;
DROP CONSTRAINT reg_effectivefrom_exists IF EXISTS;
DROP CONSTRAINT reg_effectivefrom_type IF EXISTS;
DROP CONSTRAINT reg_penaltytype_exists IF EXISTS;
DROP CONSTRAINT reg_penaltytype_type IF EXISTS;
DROP CONSTRAINT observation_id_unique IF EXISTS;
DROP CONSTRAINT obs_origin_exists IF EXISTS;
DROP CONSTRAINT obs_timestamp_exists IF EXISTS;
DROP CONSTRAINT obs_currentspeed_type IF EXISTS;
DROP CONSTRAINT obs_visibility_type IF EXISTS;
DROP CONSTRAINT obs_waveheight_type IF EXISTS;
DROP CONSTRAINT obs_windspeed_type IF EXISTS;

// ==============================================================================
// 1. UNIQUENESS CONSTRAINTS (9 Entities)
// ==============================================================================
CREATE CONSTRAINT ship_id_unique IF NOT EXISTS FOR (n:Ship) REQUIRE n.ship_id IS UNIQUE;
CREATE CONSTRAINT port_id_unique IF NOT EXISTS FOR (n:Port) REQUIRE n.port_id IS UNIQUE;
CREATE CONSTRAINT zone_id_unique IF NOT EXISTS FOR (n:WeatherZone) REQUIRE n.zone_id IS UNIQUE;
CREATE CONSTRAINT regulation_id_unique IF NOT EXISTS FOR (n:Regulation) REQUIRE n.regulation_id IS UNIQUE;
CREATE CONSTRAINT route_id_unique IF NOT EXISTS FOR (n:Route) REQUIRE n.route_id IS UNIQUE;
CREATE CONSTRAINT leg_id_unique IF NOT EXISTS FOR (n:Leg) REQUIRE n.leg_id IS UNIQUE;
CREATE CONSTRAINT equipment_id_unique IF NOT EXISTS FOR (n:Equipment) REQUIRE n.equipment_id IS UNIQUE;
CREATE CONSTRAINT service_id_unique IF NOT EXISTS FOR (n:Service) REQUIRE n.service_id IS UNIQUE;
CREATE CONSTRAINT hazard_id_unique IF NOT EXISTS FOR (n:NavigationHazard) REQUIRE n.hazard_id IS UNIQUE;

// ==============================================================================
// 2. PROPERTY EXISTENCE CONSTRAINTS (18 Mandatory Attributes)
// ==============================================================================
CREATE CONSTRAINT ship_name_exists IF NOT EXISTS FOR (n:Ship) REQUIRE n.name IS NOT NULL;
CREATE CONSTRAINT ship_origin_exists IF NOT EXISTS FOR (n:Ship) REQUIRE n.data_origin IS NOT NULL;
CREATE CONSTRAINT ship_draft_exists IF NOT EXISTS FOR (n:Ship) REQUIRE n.draft IS NOT NULL;
CREATE CONSTRAINT ship_navmode_exists IF NOT EXISTS FOR (n:Ship) REQUIRE n.navigation_mode IS NOT NULL;

CREATE CONSTRAINT port_name_exists IF NOT EXISTS FOR (n:Port) REQUIRE n.name IS NOT NULL;
CREATE CONSTRAINT port_origin_exists IF NOT EXISTS FOR (n:Port) REQUIRE n.data_origin IS NOT NULL;
CREATE CONSTRAINT port_maxdraft_exists IF NOT EXISTS FOR (n:Port) REQUIRE n.max_draft IS NOT NULL;

CREATE CONSTRAINT zone_name_exists IF NOT EXISTS FOR (n:WeatherZone) REQUIRE n.name IS NOT NULL;
CREATE CONSTRAINT zone_origin_exists IF NOT EXISTS FOR (n:WeatherZone) REQUIRE n.data_origin IS NOT NULL;

CREATE CONSTRAINT reg_name_exists IF NOT EXISTS FOR (n:Regulation) REQUIRE n.name IS NOT NULL;
CREATE CONSTRAINT reg_origin_exists IF NOT EXISTS FOR (n:Regulation) REQUIRE n.data_origin IS NOT NULL;
CREATE CONSTRAINT reg_hard_exists IF NOT EXISTS FOR (n:Regulation) REQUIRE n.is_hard_constraint IS NOT NULL;

CREATE CONSTRAINT route_name_exists IF NOT EXISTS FOR (n:Route) REQUIRE n.name IS NOT NULL;
CREATE CONSTRAINT leg_name_exists IF NOT EXISTS FOR (n:Leg) REQUIRE n.name IS NOT NULL;
CREATE CONSTRAINT leg_distance_exists IF NOT EXISTS FOR (n:Leg) REQUIRE n.distance IS NOT NULL;
CREATE CONSTRAINT equip_name_exists IF NOT EXISTS FOR (n:Equipment) REQUIRE n.name IS NOT NULL;
CREATE CONSTRAINT service_name_exists IF NOT EXISTS FOR (n:Service) REQUIRE n.name IS NOT NULL;
CREATE CONSTRAINT hazard_name_exists IF NOT EXISTS FOR (n:NavigationHazard) REQUIRE n.name IS NOT NULL;

// ==============================================================================
// 3. PROPERTY TYPE CONSTRAINTS (15 Typed Attributes)
// ==============================================================================
CREATE CONSTRAINT ship_draft_type IF NOT EXISTS FOR (n:Ship) REQUIRE n.draft IS :: FLOAT;
CREATE CONSTRAINT ship_maxspeed_type IF NOT EXISTS FOR (n:Ship) REQUIRE n.max_speed IS :: FLOAT;
CREATE CONSTRAINT ship_fuelrate_type IF NOT EXISTS FOR (n:Ship) REQUIRE n.fuel_consumption_rate IS :: FLOAT;
CREATE CONSTRAINT ship_emission_type IF NOT EXISTS FOR (n:Ship) REQUIRE n.emission_factor IS :: FLOAT;
CREATE CONSTRAINT ship_hull_type IF NOT EXISTS FOR (n:Ship) REQUIRE n.hull_strength IS :: INTEGER;

CREATE CONSTRAINT port_maxdraft_type IF NOT EXISTS FOR (n:Port) REQUIRE n.max_draft IS :: FLOAT;
CREATE CONSTRAINT port_fee_type IF NOT EXISTS FOR (n:Port) REQUIRE n.docking_fee IS :: FLOAT;
CREATE CONSTRAINT port_turnaround_type IF NOT EXISTS FOR (n:Port) REQUIRE n.min_turnaround_hours IS :: FLOAT;

CREATE CONSTRAINT zone_fuelpenalty_type IF NOT EXISTS FOR (n:WeatherZone) REQUIRE n.fuel_penalty_factor IS :: FLOAT;
CREATE CONSTRAINT zone_comfortpenalty_type IF NOT EXISTS FOR (n:WeatherZone) REQUIRE n.comfort_penalty_factor IS :: FLOAT;

CREATE CONSTRAINT reg_hard_type IF NOT EXISTS FOR (n:Regulation) REQUIRE n.is_hard_constraint IS :: BOOLEAN;
CREATE CONSTRAINT reg_penalty_type IF NOT EXISTS FOR (n:Regulation) REQUIRE n.penalty_cost IS :: FLOAT;
CREATE CONSTRAINT reg_banned_type IF NOT EXISTS FOR (n:Regulation) REQUIRE n.banned_ship_types IS :: LIST<STRING NOT NULL>;

CREATE CONSTRAINT leg_distance_type IF NOT EXISTS FOR (n:Leg) REQUIRE n.distance IS :: FLOAT;
CREATE CONSTRAINT leg_hours_type IF NOT EXISTS FOR (n:Leg) REQUIRE n.base_travel_hours IS :: FLOAT;

// ==============================================================================
// 4. RANGE INDEXES (6 Lookup Indexes)
// ==============================================================================
CREATE INDEX ship_name_idx IF NOT EXISTS FOR (n:Ship) ON (n.name);
CREATE INDEX ship_type_idx IF NOT EXISTS FOR (n:Ship) ON (n.ship_type);
CREATE INDEX port_name_idx IF NOT EXISTS FOR (n:Port) ON (n.name);
CREATE INDEX zone_name_idx IF NOT EXISTS FOR (n:WeatherZone) ON (n.name);
CREATE INDEX reg_name_idx IF NOT EXISTS FOR (n:Regulation) ON (n.name);
CREATE INDEX reg_type_idx IF NOT EXISTS FOR (n:Regulation) ON (n.regulation_type);