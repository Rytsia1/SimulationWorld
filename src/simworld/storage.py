"""SQLite primary storage and automatic JSONL event log exporter."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from simworld.engine import SimulationResult

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS run_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS regions (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    biome TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    is_danger_zone INTEGER NOT NULL,
    fertility REAL NOT NULL,
    relic_richness REAL NOT NULL,
    carrying_capacity INTEGER NOT NULL,
    discovered INTEGER NOT NULL,
    settled_by INTEGER,
    landform TEXT NOT NULL DEFAULT 'PLAIN',
    sub_biome TEXT NOT NULL DEFAULT 'Rolling Grasslands',
    elevation REAL NOT NULL DEFAULT 0.35,
    temperature REAL NOT NULL DEFAULT 15.0,
    rainfall REAL NOT NULL DEFAULT 0.5,
    humidity REAL NOT NULL DEFAULT 0.5,
    has_river INTEGER NOT NULL DEFAULT 0,
    resources_json TEXT NOT NULL DEFAULT '{}',
    canon_feature_id TEXT
);

CREATE TABLE IF NOT EXISTS settlements (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    population INTEGER NOT NULL,
    food REAL NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    tech_level REAL NOT NULL,
    ruler_id INTEGER,
    is_danger_zone INTEGER NOT NULL,
    biome TEXT NOT NULL,
    region_id INTEGER NOT NULL,
    faction_id INTEGER NOT NULL DEFAULT 1,
    race TEXT NOT NULL DEFAULT 'Human',
    subrace_id TEXT NOT NULL DEFAULT 'human',
    founded_year INTEGER NOT NULL,
    destroyed_year INTEGER,
    alive INTEGER NOT NULL,
    fortification REAL NOT NULL,
    defense_level REAL NOT NULL DEFAULT 1.0,
    has_archive INTEGER NOT NULL DEFAULT 0,
    archive_level INTEGER NOT NULL DEFAULT 0,
    known_techs_json TEXT NOT NULL DEFAULT '[]',
    relics INTEGER NOT NULL,
    dominant_faith_id TEXT,
    faith_sect TEXT,
    is_apocalyptic_cult INTEGER NOT NULL DEFAULT 0,
    apocalyptic_cult_name TEXT,
    arcane_level REAL NOT NULL DEFAULT 0.0,
    ley_flux REAL NOT NULL DEFAULT 0.0,
    academy_name TEXT,
    has_mythal INTEGER NOT NULL DEFAULT 0,
    urban_tier TEXT NOT NULL DEFAULT 'Hamlet',
    buildings_json TEXT NOT NULL DEFAULT '[]',
    diaspora_json TEXT NOT NULL DEFAULT '{}',
    cultural_diversity REAL NOT NULL DEFAULT 0.0,
    civic_traditions_json TEXT NOT NULL DEFAULT '[]',
    culture_id TEXT,
    specialization TEXT NOT NULL DEFAULT 'AGRICULTURE',
    economy_type TEXT NOT NULL DEFAULT 'Agrarian Breadbasket',
    government_type TEXT NOT NULL DEFAULT 'Free Civic Assembly',
    architecture_style TEXT NOT NULL DEFAULT 'Timber-Keep & Stone',
    placement_scores_json TEXT NOT NULL DEFAULT '{}',
    urban_layout_pattern TEXT NOT NULL DEFAULT 'Crossroads Hearth'
);

CREATE TABLE IF NOT EXISTS factions (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    tier TEXT NOT NULL,
    government_type TEXT NOT NULL DEFAULT 'Free Civic Council',
    civilization_valid INTEGER NOT NULL DEFAULT 1,
    ruling_house TEXT NOT NULL,
    capital_settlement_id INTEGER NOT NULL,
    ruler_id INTEGER,
    ideology TEXT NOT NULL,
    race TEXT NOT NULL DEFAULT 'Human',
    subrace_id TEXT NOT NULL DEFAULT 'human',
    founded_year INTEGER NOT NULL,
    collapsed_year INTEGER,
    alive INTEGER NOT NULL,
    known_continents_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS diplomacy_relations (
    faction_a INTEGER NOT NULL,
    faction_b INTEGER NOT NULL,
    score REAL NOT NULL,
    status TEXT NOT NULL,
    truce_until_year INTEGER NOT NULL,
    grudge REAL NOT NULL,
    embargo INTEGER NOT NULL DEFAULT 0,
    trade_pact INTEGER NOT NULL DEFAULT 0,
    has_embassy INTEGER NOT NULL DEFAULT 0,
    first_contact_year INTEGER,
    PRIMARY KEY (faction_a, faction_b)
);

CREATE TABLE IF NOT EXISTS wars (
    id INTEGER PRIMARY KEY,
    attacker_faction_id INTEGER NOT NULL,
    defender_faction_id INTEGER NOT NULL,
    attacker_allies_json TEXT NOT NULL,
    defender_allies_json TEXT NOT NULL,
    start_year INTEGER NOT NULL,
    end_year INTEGER,
    casualties INTEGER NOT NULL,
    battles_fought INTEGER NOT NULL,
    casus_belli TEXT NOT NULL,
    active INTEGER NOT NULL,
    outcome TEXT
);

CREATE TABLE IF NOT EXISTS abyssal_rifts (
    id INTEGER PRIMARY KEY,
    x INTEGER NOT NULL,
    y INTEGER NOT NULL,
    opened_year INTEGER NOT NULL,
    closed_year INTEGER,
    strength REAL NOT NULL,
    max_strength REAL NOT NULL,
    casualties INTEGER NOT NULL,
    active INTEGER NOT NULL,
    closed_by TEXT
);

CREATE TABLE IF NOT EXISTS infernal_pacts (
    id INTEGER PRIMARY KEY,
    faction_id INTEGER NOT NULL,
    devil_faction_id INTEGER NOT NULL,
    signed_year INTEGER NOT NULL,
    broken_year INTEGER,
    active INTEGER NOT NULL,
    lord_name TEXT
);

CREATE TABLE IF NOT EXISTS planar_lords (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    epithet TEXT NOT NULL,
    plane TEXT NOT NULL,
    lord_type TEXT NOT NULL,
    faction_aspect TEXT NOT NULL,
    rank_order INTEGER NOT NULL,
    personality_traits_json TEXT NOT NULL DEFAULT '[]',
    flaws_json TEXT NOT NULL DEFAULT '[]',
    ambition TEXT NOT NULL DEFAULT '',
    power REAL NOT NULL DEFAULT 65.0,
    status TEXT NOT NULL DEFAULT 'RULING',
    contracts_brokered INTEGER NOT NULL DEFAULT 0,
    souls_claimed INTEGER NOT NULL DEFAULT 0,
    rifts_or_descents_led INTEGER NOT NULL DEFAULT 0,
    history_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS soul_contracts (
    id INTEGER PRIMARY KEY,
    character_id INTEGER NOT NULL,
    character_name TEXT NOT NULL,
    house TEXT NOT NULL,
    settlement_id INTEGER,
    lord_id INTEGER NOT NULL,
    lord_name TEXT NOT NULL,
    signed_year INTEGER NOT NULL,
    due_year INTEGER NOT NULL,
    boon_type TEXT NOT NULL,
    boon_summary TEXT NOT NULL,
    curse_summary TEXT NOT NULL,
    loophole_difficulty REAL NOT NULL DEFAULT 0.58,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    resolved_year INTEGER,
    resolution_note TEXT
);

CREATE TABLE IF NOT EXISTS pirate_havens (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    founded_year INTEGER NOT NULL,
    captain_name TEXT NOT NULL,
    captain_race TEXT NOT NULL,
    captain_traits_json TEXT NOT NULL DEFAULT '[]',
    captain_flaws_json TEXT NOT NULL DEFAULT '[]',
    captain_ambition TEXT NOT NULL DEFAULT '',
    fleet_strength REAL NOT NULL DEFAULT 45.0,
    plunder REAL NOT NULL DEFAULT 0.0,
    raids_conducted INTEGER NOT NULL DEFAULT 0,
    sponsor_faction_id INTEGER,
    sponsor_until_year INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'ACTIVE',
    resolved_year INTEGER,
    republic_settlement_id INTEGER,
    history_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS mercenary_companies (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    motto TEXT NOT NULL,
    founded_year INTEGER NOT NULL,
    home_settlement_id INTEGER,
    captain_name TEXT NOT NULL,
    captain_race TEXT NOT NULL,
    captain_traits_json TEXT NOT NULL DEFAULT '[]',
    captain_flaws_json TEXT NOT NULL DEFAULT '[]',
    captain_ambition TEXT NOT NULL DEFAULT '',
    strength REAL NOT NULL DEFAULT 55.0,
    reputation REAL NOT NULL DEFAULT 50.0,
    treasury REAL NOT NULL DEFAULT 120.0,
    hired_by_faction_id INTEGER,
    hired_war_id INTEGER,
    contract_until_year INTEGER NOT NULL DEFAULT 0,
    wars_fought INTEGER NOT NULL DEFAULT 0,
    betrayals_count INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'IDLE',
    principality_faction_id INTEGER,
    history_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS great_wonders (
    id INTEGER PRIMARY KEY,
    archetype_id TEXT NOT NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    settlement_id INTEGER NOT NULL,
    settlement_name TEXT NOT NULL,
    faction_id INTEGER NOT NULL,
    faction_name TEXT NOT NULL,
    founder_faction_id INTEGER NOT NULL,
    founder_house TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    status TEXT NOT NULL,
    stage INTEGER NOT NULL,
    progress REAL NOT NULL,
    repair_progress REAL NOT NULL,
    started_year INTEGER NOT NULL,
    completed_year INTEGER,
    ruined_year INTEGER,
    ruined_by TEXT,
    generations_span INTEGER NOT NULL,
    builders_json TEXT NOT NULL,
    times_captured INTEGER NOT NULL,
    times_sabotaged INTEGER NOT NULL,
    times_restored INTEGER NOT NULL,
    prestige_value REAL NOT NULL,
    bonus_summary TEXT NOT NULL,
    history_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS world_councils (
    id INTEGER PRIMARY KEY,
    council_type TEXT NOT NULL,
    name TEXT NOT NULL,
    year INTEGER NOT NULL,
    host_settlement_id INTEGER NOT NULL,
    host_settlement_name TEXT NOT NULL,
    host_x REAL NOT NULL,
    host_y REAL NOT NULL,
    convener_faction_id INTEGER NOT NULL,
    convener_faction_name TEXT NOT NULL,
    trigger_reason TEXT NOT NULL,
    target_faction_id INTEGER,
    target_faction_name TEXT,
    ayes_json TEXT NOT NULL,
    nays_json TEXT NOT NULL,
    abstains_json TEXT NOT NULL,
    passed INTEGER NOT NULL,
    treaty_id INTEGER,
    outcome_summary TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS multilateral_treaties (
    id INTEGER PRIMARY KEY,
    council_id INTEGER NOT NULL,
    treaty_type TEXT NOT NULL,
    name TEXT NOT NULL,
    signed_year INTEGER NOT NULL,
    expires_year INTEGER NOT NULL,
    host_settlement_id INTEGER NOT NULL,
    host_settlement_name TEXT NOT NULL,
    target_faction_id INTEGER,
    target_faction_name TEXT,
    signatory_faction_ids_json TEXT NOT NULL,
    signatory_names_json TEXT NOT NULL,
    violator_faction_ids_json TEXT NOT NULL,
    violator_names_json TEXT NOT NULL,
    effect_summary TEXT NOT NULL,
    active INTEGER NOT NULL,
    enforcement_wars INTEGER NOT NULL,
    history_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS vampire_covens (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    bloodline_house TEXT NOT NULL,
    lord_character_id INTEGER NOT NULL,
    lord_name TEXT NOT NULL,
    settlement_id INTEGER NOT NULL,
    settlement_name TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    founded_year INTEGER NOT NULL,
    exposed_year INTEGER,
    purged_year INTEGER,
    masquerade_suspicion REAL NOT NULL,
    power REAL NOT NULL,
    member_names_json TEXT NOT NULL,
    feedings_count INTEGER NOT NULL,
    status TEXT NOT NULL,
    history_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lycan_packs (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    variant TEXT NOT NULL,
    biome TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    founded_year INTEGER NOT NULL,
    purged_year INTEGER,
    alpha_name TEXT NOT NULL,
    alpha_race TEXT NOT NULL,
    strength REAL NOT NULL,
    rampages_count INTEGER NOT NULL,
    infected_count INTEGER NOT NULL,
    hold_settlement_id INTEGER,
    hold_settlement_name TEXT,
    status TEXT NOT NULL,
    history_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS hunter_orders (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    headquarters_settlement_id INTEGER NOT NULL,
    headquarters_name TEXT NOT NULL,
    founded_year INTEGER NOT NULL,
    grandmaster_name TEXT NOT NULL,
    zeal REAL NOT NULL,
    vampires_slain INTEGER NOT NULL,
    lycans_slain INTEGER NOT NULL,
    covens_purged INTEGER NOT NULL,
    packs_purged INTEGER NOT NULL,
    cures_performed INTEGER NOT NULL,
    active INTEGER NOT NULL,
    history_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS terrain_scars (
    id INTEGER PRIMARY KEY,
    scar_type TEXT NOT NULL,
    name TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    radius REAL NOT NULL,
    created_year INTEGER NOT NULL,
    cause_summary TEXT NOT NULL,
    mutated_biome TEXT,
    tiles_mutated INTEGER NOT NULL,
    casualties INTEGER NOT NULL,
    healable INTEGER NOT NULL,
    healed_fraction REAL NOT NULL,
    landmark_id INTEGER
);

CREATE TABLE IF NOT EXISTS map_landmarks (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,
    origin TEXT NOT NULL,
    name TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    created_year INTEGER NOT NULL,
    biome TEXT NOT NULL,
    description TEXT NOT NULL,
    local_bonus_summary TEXT NOT NULL,
    ley_bonus REAL NOT NULL,
    mineral_bonus REAL NOT NULL,
    defense_bonus REAL NOT NULL,
    prestige_bonus REAL NOT NULL,
    scar_id INTEGER,
    related_settlement_name TEXT
);

CREATE TABLE IF NOT EXISTS artifacts (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    archetype TEXT NOT NULL,
    is_cursed INTEGER NOT NULL,
    origin_year INTEGER NOT NULL,
    creator_name TEXT NOT NULL,
    creator_race TEXT NOT NULL,
    origin_deed TEXT NOT NULL,
    status TEXT NOT NULL,
    holder_settlement_id INTEGER,
    buried_year INTEGER,
    bonus_summary TEXT NOT NULL,
    times_looted INTEGER NOT NULL,
    times_buried INTEGER NOT NULL,
    times_rediscovered INTEGER NOT NULL,
    longest_burial_years INTEGER NOT NULL,
    history_json TEXT NOT NULL,
    properties_json TEXT NOT NULL DEFAULT '[]',
    ownership_history_json TEXT NOT NULL DEFAULT '[]',
    current_location TEXT NOT NULL DEFAULT '',
    origin_ancient_civ_id TEXT,
    origin_ancient_settlement_id INTEGER,
    origin_ruin_id INTEGER,
    canon_anchor_id TEXT,
    planar_origin TEXT
);

CREATE TABLE IF NOT EXISTS trade_routes (
    id INTEGER PRIMARY KEY,
    exporter_settlement_id INTEGER NOT NULL,
    importer_settlement_id INTEGER NOT NULL,
    commodity TEXT NOT NULL,
    commodity_label TEXT NOT NULL,
    route_mode TEXT NOT NULL,
    established_year INTEGER NOT NULL,
    status TEXT NOT NULL,
    active_years INTEGER NOT NULL,
    dependency REAL NOT NULL,
    disrupted_year INTEGER,
    disruption_cause TEXT,
    disruptions_count INTEGER NOT NULL,
    smuggled INTEGER NOT NULL,
    overseas INTEGER NOT NULL DEFAULT 0,
    distance REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS dungeons (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    origin_settlement_id INTEGER NOT NULL,
    origin_settlement_name TEXT NOT NULL,
    origin_race TEXT NOT NULL,
    biome TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    created_year INTEGER NOT NULL,
    fall_cause TEXT NOT NULL,
    buried_techs_json TEXT NOT NULL,
    relic_cache INTEGER NOT NULL,
    sealed_threat TEXT,
    sealed_threat_label TEXT,
    sealed_threat_awakened INTEGER NOT NULL,
    danger_tier INTEGER NOT NULL,
    layers_explored INTEGER NOT NULL,
    max_layers INTEGER NOT NULL,
    status TEXT NOT NULL,
    delves_count INTEGER NOT NULL,
    discoveries_json TEXT NOT NULL,
    ruin_type TEXT NOT NULL DEFAULT 'ABANDONED_CITY',
    ancient_civ_id TEXT,
    ancient_settlement_id INTEGER,
    canon_anchor_id TEXT,
    provenance_summary TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS pantheon (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    epithet TEXT NOT NULL,
    domain TEXT NOT NULL,
    alignment TEXT NOT NULL,
    orthodox_sect TEXT NOT NULL,
    worshiper_count INTEGER NOT NULL,
    worshiper_share REAL NOT NULL,
    divine_rank TEXT NOT NULL,
    peak_share REAL NOT NULL,
    peak_rank TEXT NOT NULL,
    schism_sects_json TEXT NOT NULL,
    fallen_year INTEGER,
    ascended_from TEXT
);

CREATE TABLE IF NOT EXISTS ley_lines (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    points_json TEXT NOT NULL,
    power REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS arcane_orders (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    school TEXT NOT NULL,
    headquarters_settlement_id INTEGER NOT NULL,
    founded_year INTEGER NOT NULL,
    member_settlement_ids_json TEXT NOT NULL,
    power REAL NOT NULL,
    experiments_run INTEGER NOT NULL,
    active INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS wild_magic_zones (
    id INTEGER PRIMARY KEY,
    x REAL NOT NULL,
    y REAL NOT NULL,
    radius REAL NOT NULL,
    created_year INTEGER NOT NULL,
    expires_year INTEGER NOT NULL,
    origin_name TEXT NOT NULL,
    surges_count INTEGER NOT NULL,
    active INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS guilds (
    id INTEGER PRIMARY KEY,
    guild_type TEXT NOT NULL,
    name TEXT NOT NULL,
    founding_year INTEGER NOT NULL,
    dissolved_year INTEGER,
    leader_name TEXT NOT NULL,
    leader_race TEXT NOT NULL,
    members_count INTEGER NOT NULL,
    reputation REAL NOT NULL,
    resources REAL NOT NULL,
    headquarters_settlement_id INTEGER,
    territory_settlement_ids_json TEXT NOT NULL,
    deity_id TEXT,
    allied_guild_ids_json TEXT NOT NULL,
    rival_guild_ids_json TEXT NOT NULL,
    historical_records_json TEXT NOT NULL,
    actions_count INTEGER NOT NULL,
    active INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS noble_houses (
    name TEXT PRIMARY KEY,
    race TEXT NOT NULL,
    founded_year INTEGER NOT NULL,
    extinct_year INTEGER,
    prestige REAL NOT NULL,
    married_houses_json TEXT NOT NULL,
    rival_houses_json TEXT NOT NULL,
    marriages_count INTEGER NOT NULL,
    assassinations_plotted INTEGER NOT NULL,
    claims_pressed INTEGER NOT NULL,
    motto TEXT NOT NULL DEFAULT 'Honor Through Endurance',
    heraldry TEXT NOT NULL DEFAULT 'Argent Shield, Azure Chevron',
    founder_id INTEGER,
    head_id INTEGER,
    bloodline_traits_json TEXT NOT NULL DEFAULT '[]',
    parent_house_name TEXT,
    generation_count INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS inheritance_claims (
    id INTEGER PRIMARY KEY,
    claimant_house TEXT NOT NULL,
    target_settlement_id INTEGER NOT NULL,
    target_faction_id INTEGER NOT NULL,
    origin_year INTEGER NOT NULL,
    expires_year INTEGER NOT NULL,
    strength TEXT NOT NULL,
    reason TEXT NOT NULL,
    pressed INTEGER NOT NULL,
    active INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS migration_waves (
    id INTEGER PRIMARY KEY,
    year INTEGER NOT NULL,
    cause TEXT NOT NULL,
    cause_detail TEXT NOT NULL,
    origin_settlement_id INTEGER NOT NULL,
    origin_name TEXT NOT NULL,
    dest_settlement_id INTEGER NOT NULL,
    dest_name TEXT NOT NULL,
    origin_x REAL NOT NULL,
    origin_y REAL NOT NULL,
    dest_x REAL NOT NULL,
    dest_y REAL NOT NULL,
    migrant_race TEXT NOT NULL,
    migrants_count INTEGER NOT NULL,
    accepted INTEGER NOT NULL,
    cultural_exchange INTEGER NOT NULL,
    tech_shared TEXT,
    overseas INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS ancient_civilizations (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    archetype TEXT NOT NULL,
    race_label TEXT NOT NULL,
    rise_year INTEGER NOT NULL,
    fall_year INTEGER NOT NULL,
    fall_cause TEXT NOT NULL,
    ruin_dungeon_id INTEGER NOT NULL,
    ruin_name TEXT NOT NULL,
    artifact_id INTEGER,
    artifact_name TEXT,
    language_name TEXT NOT NULL,
    secret_id TEXT NOT NULL,
    secret_name TEXT NOT NULL,
    secret_effect TEXT NOT NULL,
    decipher_progress REAL NOT NULL,
    language_deciphered INTEGER NOT NULL,
    deciphered_year INTEGER,
    deciphered_by_name TEXT,
    secret_unlocked INTEGER NOT NULL,
    secret_unlocked_year INTEGER,
    secret_holder_settlement_ids_json TEXT NOT NULL,
    backfires_count INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS cultures (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    ethos TEXT NOT NULL,
    native_language TEXT NOT NULL,
    language_family TEXT NOT NULL,
    origin_race TEXT NOT NULL,
    founded_year INTEGER NOT NULL,
    extinct_year INTEGER,
    parent_culture_ids_json TEXT NOT NULL,
    social_values_json TEXT NOT NULL,
    legal_system TEXT NOT NULL,
    architecture_style TEXT NOT NULL,
    marriage_custom TEXT NOT NULL,
    funeral_tradition TEXT NOT NULL,
    cultural_traditions_json TEXT NOT NULL,
    language_id TEXT,
    family_structure TEXT NOT NULL DEFAULT 'Nuclear Household',
    clothing_style TEXT NOT NULL DEFAULT 'Woven Wool & Cloak',
    cuisine_style TEXT NOT NULL DEFAULT 'Hearth-Bread & Roasted Meats',
    art_style TEXT NOT NULL DEFAULT 'Heraldic Tapestry & Carving',
    music_style TEXT NOT NULL DEFAULT 'Lute Ballads & Choirs',
    social_hierarchy TEXT NOT NULL DEFAULT 'Feudal Estate Orders',
    divergence_cause TEXT,
    is_hybrid INTEGER NOT NULL,
    shifts_count INTEGER NOT NULL,
    history_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS languages (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    family_name TEXT NOT NULL,
    parent_language_id TEXT,
    secondary_parent_id TEXT,
    founded_year INTEGER NOT NULL,
    extinct_year INTEGER,
    evolution_stage TEXT NOT NULL,
    evolution_generation INTEGER NOT NULL,
    is_creole INTEGER NOT NULL,
    phonology_json TEXT NOT NULL,
    grammar_json TEXT NOT NULL,
    naming_json TEXT NOT NULL,
    lexicon_json TEXT NOT NULL,
    sound_shifts_json TEXT NOT NULL,
    loanwords_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS quests (
    id INTEGER PRIMARY KEY,
    quest_type TEXT NOT NULL,
    title TEXT NOT NULL,
    trigger_condition TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    target_id TEXT,
    sponsor_settlement_id INTEGER,
    min_tier INTEGER NOT NULL,
    urgency INTEGER NOT NULL,
    status TEXT NOT NULL,
    posted_year INTEGER NOT NULL,
    expires_year INTEGER NOT NULL,
    claimed_by_party_id INTEGER,
    failed_attempts INTEGER NOT NULL,
    completed_year INTEGER
);

CREATE TABLE IF NOT EXISTS adventuring_parties (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    member_ids_json TEXT NOT NULL,
    home_settlement_id INTEGER NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    target_x REAL NOT NULL,
    target_y REAL NOT NULL,
    quest_type TEXT NOT NULL,
    quest_label TEXT NOT NULL,
    quest_id INTEGER,
    quest_target_id TEXT,
    quest_tier INTEGER NOT NULL,
    founded_year INTEGER NOT NULL,
    quests_completed INTEGER NOT NULL,
    active INTEGER NOT NULL,
    disbanded_year INTEGER,
    outcome TEXT
);

CREATE TABLE IF NOT EXISTS dead_magic_zones (
    id INTEGER PRIMARY KEY,
    x REAL NOT NULL,
    y REAL NOT NULL,
    radius REAL NOT NULL,
    created_year INTEGER NOT NULL,
    expires_year INTEGER NOT NULL,
    origin_name TEXT NOT NULL,
    active INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS characters (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    house TEXT NOT NULL,
    race TEXT NOT NULL DEFAULT 'Human',
    subrace_id TEXT NOT NULL DEFAULT 'human',
    age INTEGER NOT NULL,
    parent_id INTEGER,
    second_parent_id INTEGER,
    spouse_id INTEGER,
    children_ids_json TEXT NOT NULL DEFAULT '[]',
    alive INTEGER NOT NULL,
    birth_year INTEGER NOT NULL,
    death_year INTEGER,
    death_cause TEXT,
    settlement_id INTEGER,
    role TEXT NOT NULL,
    is_dragon_tamer INTEGER NOT NULL,
    traits_json TEXT NOT NULL,
    personality TEXT NOT NULL DEFAULT 'Balanced',
    skills_json TEXT NOT NULL DEFAULT '{}',
    occupation TEXT NOT NULL DEFAULT 'Noble',
    education TEXT NOT NULL DEFAULT 'Court Tutelage',
    goals_json TEXT NOT NULL DEFAULT '[]',
    religion TEXT,
    reputation REAL NOT NULL DEFAULT 0.0,
    hereditary_traits_json TEXT NOT NULL DEFAULT '[]',
    epithet TEXT,
    personality_traits_json TEXT NOT NULL DEFAULT '[]',
    flaws_json TEXT NOT NULL DEFAULT '[]',
    ambition_id TEXT,
    ambition_stage INTEGER NOT NULL DEFAULT 0,
    ambition_progress REAL NOT NULL DEFAULT 0.0,
    ambition_status TEXT NOT NULL DEFAULT 'NONE',
    ambition_history_json TEXT NOT NULL DEFAULT '[]',
    completed_ambitions_json TEXT NOT NULL DEFAULT '[]',
    planar_mark TEXT,
    planar_patron_name TEXT
);

CREATE TABLE IF NOT EXISTS notables (
    id INTEGER PRIMARY KEY,
    renown REAL NOT NULL,
    payload_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS character_relationships (
    id INTEGER PRIMARY KEY,
    char_a_id INTEGER NOT NULL,
    char_b_id INTEGER NOT NULL,
    rel_type TEXT NOT NULL,
    strength REAL NOT NULL,
    formed_year INTEGER NOT NULL,
    reason TEXT NOT NULL,
    active INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    year INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    impact_score INTEGER NOT NULL,
    actor_ids_json TEXT NOT NULL,
    settlement_id INTEGER,
    summary TEXT NOT NULL,
    cause_event_id INTEGER,
    root_event_id INTEGER,
    cause_relation TEXT
);

CREATE TABLE IF NOT EXISTS snapshots (
    year INTEGER PRIMARY KEY,
    total_population INTEGER NOT NULL,
    active_settlements INTEGER NOT NULL,
    avg_tech_level REAL NOT NULL,
    dragonbond_houses INTEGER NOT NULL,
    total_food REAL NOT NULL,
    dragon_population INTEGER NOT NULL DEFAULT 35,
    migration_year INTEGER NOT NULL,
    weave_stability REAL NOT NULL DEFAULT 100.0,
    spellplague_active INTEGER NOT NULL DEFAULT 0,
    active_parties_json TEXT NOT NULL DEFAULT '[]',
    active_quests_json TEXT NOT NULL DEFAULT '[]',
    active_trade_routes_json TEXT NOT NULL DEFAULT '[]',
    living_dungeons_json TEXT NOT NULL DEFAULT '[]',
    active_migrations_json TEXT NOT NULL DEFAULT '[]',
    active_journeys_json TEXT NOT NULL DEFAULT '[]',
    faction_relations_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS settlement_snapshots (
    year INTEGER NOT NULL,
    settlement_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    population INTEGER NOT NULL,
    house TEXT NOT NULL,
    ruler_name TEXT NOT NULL,
    tech_level REAL NOT NULL,
    biome TEXT NOT NULL,
    is_danger_zone INTEGER NOT NULL,
    dragon_shielded INTEGER NOT NULL,
    status TEXT NOT NULL,
    faction_name TEXT NOT NULL DEFAULT '',
    has_archive INTEGER NOT NULL DEFAULT 0,
    known_techs_count INTEGER NOT NULL DEFAULT 0,
    race TEXT NOT NULL DEFAULT 'Human',
    subrace_id TEXT NOT NULL DEFAULT 'human',
    urban_tier TEXT NOT NULL DEFAULT 'Hamlet',
    dominant_faith_id TEXT,
    arcane_level REAL NOT NULL DEFAULT 0.0,
    culture_id TEXT,
    culture_name TEXT,
    extra_json TEXT NOT NULL DEFAULT '{}',
    PRIMARY KEY (year, settlement_id)
);

CREATE TABLE IF NOT EXISTS canon_entities (
    id TEXT PRIMARY KEY,
    entity_type TEXT NOT NULL,
    name TEXT NOT NULL,
    immutable INTEGER NOT NULL,
    summary TEXT NOT NULL,
    immutable_fields_json TEXT NOT NULL,
    attributes_json TEXT NOT NULL,
    tags_json TEXT NOT NULL,
    era TEXT,
    source TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS historical_anchors (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    year INTEGER NOT NULL,
    end_year INTEGER,
    era TEXT NOT NULL,
    anchor_mode TEXT NOT NULL,
    event_type TEXT NOT NULL,
    impact_score INTEGER NOT NULL,
    summary TEXT NOT NULL,
    immutable_facts_json TEXT NOT NULL,
    locked_entity_ids_json TEXT NOT NULL,
    allow_procedural_context INTEGER NOT NULL,
    triggered INTEGER NOT NULL,
    triggered_event_id INTEGER
);

CREATE TABLE IF NOT EXISTS generation_provenance (
    record_key TEXT PRIMARY KEY,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    seed INTEGER NOT NULL,
    master_seed INTEGER NOT NULL,
    generator_name TEXT NOT NULL,
    generator_version TEXT NOT NULL,
    worldgen_version TEXT NOT NULL,
    template_id TEXT,
    canon_refs_json TEXT NOT NULL,
    parent_entities_json TEXT NOT NULL,
    simulation_year INTEGER NOT NULL,
    sequence INTEGER NOT NULL,
    created_at_utc TEXT,
    metadata_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS geography_features (
    feature_key TEXT PRIMARY KEY,
    feature_type TEXT NOT NULL,
    feature_id TEXT NOT NULL,
    name TEXT NOT NULL,
    summary_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS species_catalog (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    trophic_role TEXT NOT NULL,
    canonical INTEGER NOT NULL,
    mobile INTEGER NOT NULL,
    habitat_json TEXT NOT NULL,
    food_web_json TEXT NOT NULL,
    extinct INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS eco_zones (
    id TEXT PRIMARY KEY,
    sector_id INTEGER NOT NULL,
    biome TEXT NOT NULL,
    center_x REAL NOT NULL,
    center_y REAL NOT NULL,
    tile_count INTEGER NOT NULL,
    resource_abundance REAL NOT NULL,
    canopy_cover REAL NOT NULL,
    climate_temp_offset REAL NOT NULL,
    magical_contamination REAL NOT NULL,
    ecological_stress REAL NOT NULL,
    mean_temperature REAL NOT NULL,
    mean_rainfall REAL NOT NULL,
    mean_humidity REAL NOT NULL,
    species_populations_json TEXT NOT NULL,
    apex_populations_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS urban_districts (
    settlement_id INTEGER NOT NULL,
    district_id TEXT NOT NULL,
    name TEXT NOT NULL,
    district_type TEXT NOT NULL,
    buildings_json TEXT NOT NULL,
    linked_core_building TEXT,
    population_share REAL NOT NULL,
    architecture_style TEXT NOT NULL,
    damaged INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (settlement_id, district_id)
);

CREATE TABLE IF NOT EXISTS civilization_validations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    severity TEXT NOT NULL,
    code TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    message TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS political_profiles (
    faction_id INTEGER PRIMARY KEY,
    faction_name TEXT NOT NULL,
    government_form TEXT NOT NULL,
    executive_title TEXT NOT NULL,
    legislative_body TEXT NOT NULL,
    centralization REAL NOT NULL,
    law_code_json TEXT NOT NULL,
    military_json TEXT NOT NULL,
    economy_json TEXT NOT NULL,
    valid INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS political_institutions (
    faction_id INTEGER NOT NULL,
    institution_id TEXT NOT NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    influence REAL NOT NULL,
    loyalty REAL NOT NULL,
    linked_entity_id TEXT,
    summary TEXT NOT NULL,
    PRIMARY KEY (faction_id, institution_id)
);

CREATE TABLE IF NOT EXISTS political_validations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    severity TEXT NOT NULL,
    code TEXT NOT NULL,
    faction_id INTEGER NOT NULL,
    message TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS religious_institutions (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    institution_type TEXT NOT NULL,
    deity_id TEXT NOT NULL,
    settlement_id INTEGER NOT NULL,
    region_id INTEGER NOT NULL,
    founded_year INTEGER NOT NULL,
    leader_id INTEGER,
    leader_title TEXT NOT NULL,
    sect_name TEXT,
    prestige REAL NOT NULL,
    pilgrims_annual INTEGER NOT NULL,
    linked_guild_id INTEGER,
    active INTEGER NOT NULL,
    notes TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS regional_practices (
    id TEXT PRIMARY KEY,
    deity_id TEXT NOT NULL,
    region_id INTEGER NOT NULL,
    biome TEXT NOT NULL,
    culture_id TEXT,
    tradition_name TEXT NOT NULL,
    liturgy_style TEXT NOT NULL,
    sacred_festival TEXT NOT NULL,
    offering_custom TEXT NOT NULL,
    taboo TEXT NOT NULL,
    clergy_attire TEXT NOT NULL,
    founded_year INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS doctrine_variations (
    id INTEGER PRIMARY KEY,
    deity_id TEXT NOT NULL,
    region_id INTEGER,
    sect_name TEXT,
    name TEXT NOT NULL,
    stance TEXT NOT NULL,
    core_tenet TEXT NOT NULL,
    interpretation_summary TEXT NOT NULL,
    canon_validated INTEGER NOT NULL,
    founded_year INTEGER NOT NULL,
    adherent_settlement_ids_json TEXT NOT NULL,
    active INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS arcane_institutions (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    institution_type TEXT NOT NULL,
    settlement_id INTEGER NOT NULL,
    region_id INTEGER NOT NULL,
    school TEXT NOT NULL,
    founded_year INTEGER NOT NULL,
    headmaster_id INTEGER,
    headmaster_title TEXT NOT NULL,
    prestige REAL NOT NULL,
    research_capacity REAL NOT NULL,
    linked_arcane_order_id TEXT,
    linked_guild_id INTEGER,
    discoveries_count INTEGER NOT NULL,
    active INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS magical_discoveries (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    school TEXT NOT NULL,
    tier INTEGER NOT NULL,
    institution_id INTEGER NOT NULL,
    settlement_id INTEGER NOT NULL,
    researcher_id INTEGER,
    researcher_name TEXT NOT NULL,
    discovered_year INTEGER NOT NULL,
    weave_cost REAL NOT NULL,
    effect_summary TEXT NOT NULL,
    effect_type TEXT NOT NULL,
    effect_magnitude REAL NOT NULL,
    is_forbidden INTEGER NOT NULL,
    canon_validated INTEGER NOT NULL,
    backlash_triggered INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS ancient_settlements (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    ancient_civ_id TEXT NOT NULL,
    role TEXT NOT NULL,
    ruin_type TEXT NOT NULL,
    region_id INTEGER NOT NULL,
    biome TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    founded_year INTEGER NOT NULL,
    abandoned_year INTEGER NOT NULL,
    peak_population INTEGER NOT NULL,
    specialization TEXT NOT NULL,
    abandonment_cause TEXT NOT NULL,
    ruin_dungeon_id INTEGER,
    canon_anchor_id TEXT,
    historical_notes TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ancient_civilization_profiles (
    ancient_civ_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    canon_anchor_id TEXT,
    culture TEXT NOT NULL,
    technology TEXT NOT NULL,
    religion TEXT NOT NULL,
    political_system TEXT NOT NULL,
    magical_knowledge TEXT NOT NULL,
    economy TEXT NOT NULL,
    historical_influence TEXT NOT NULL,
    ancient_settlement_ids_json TEXT NOT NULL,
    ruin_ids_json TEXT NOT NULL,
    artifact_ids_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS historical_consequences (
    id INTEGER PRIMARY KEY,
    year INTEGER NOT NULL,
    trigger_event_id INTEGER,
    trigger_event_type TEXT NOT NULL,
    category TEXT NOT NULL,
    settlement_id INTEGER,
    faction_id INTEGER,
    dependency_snapshot_json TEXT NOT NULL,
    summary TEXT NOT NULL,
    long_term_effect TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS historical_memories (
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,
    subject_type TEXT NOT NULL,
    subject_id TEXT NOT NULL,
    subject_name TEXT NOT NULL,
    holder_settlement_id INTEGER,
    holder_culture_id TEXT,
    origin_year INTEGER NOT NULL,
    recorded_year INTEGER NOT NULL,
    accuracy REAL NOT NULL,
    distorted INTEGER NOT NULL,
    narrative TEXT NOT NULL,
    misinterpreted_version TEXT,
    linked_event_id INTEGER
);

CREATE TABLE IF NOT EXISTS historical_validations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    severity TEXT NOT NULL,
    code TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    message TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_events_impact ON events(impact_score, year);
CREATE INDEX IF NOT EXISTS idx_events_year ON events(year);
CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type);
CREATE INDEX IF NOT EXISTS idx_characters_house ON characters(house);
CREATE INDEX IF NOT EXISTS idx_characters_parent ON characters(parent_id);
CREATE INDEX IF NOT EXISTS idx_ssnap_year ON settlement_snapshots(year);
CREATE INDEX IF NOT EXISTS idx_ssnap_house ON settlement_snapshots(house);
"""


def _serialize_settlement_snapshot_extra(ss: Any) -> dict[str, Any]:
    """Encode extended SettlementSnapshot fields compactly (omitting empty/default values) for SQLite extra_json."""
    extra: dict[str, Any] = {}
    if ss.is_lich_ruled:
        extra["isLichRuled"] = True
    if ss.undead_ratio:
        extra["undeadRatio"] = ss.undead_ratio
    if ss.shadow_cells:
        extra["shadowCells"] = ss.shadow_cells
    if ss.ruler_id is not None:
        extra["rulerId"] = ss.ruler_id
    if ss.ruler_class and ss.ruler_class != "Fighter":
        extra["rulerClass"] = ss.ruler_class
    if ss.ruler_level and ss.ruler_level != 3:
        extra["rulerLevel"] = ss.ruler_level
    if ss.artifacts:
        extra["artifacts"] = ss.artifacts
    if ss.trade_imports:
        extra["tradeImports"] = ss.trade_imports
    if ss.trade_exports:
        extra["tradeExports"] = ss.trade_exports
    if ss.trade_shock_years:
        extra["tradeShockYears"] = ss.trade_shock_years
    if ss.trade_unrest:
        extra["tradeUnrest"] = ss.trade_unrest
    if ss.faith_sect is not None:
        extra["faithSect"] = ss.faith_sect
    if ss.faith_devotion != 0.65:
        extra["faithDevotion"] = ss.faith_devotion
    if ss.is_apocalyptic_cult:
        extra["isApocalypticCult"] = True
    if ss.apocalyptic_cult_name is not None:
        extra["apocalypticCultName"] = ss.apocalyptic_cult_name
    if ss.ley_flux:
        extra["leyFlux"] = ss.ley_flux
    if ss.academy_name is not None:
        extra["academyName"] = ss.academy_name
    if ss.arcane_order_name is not None:
        extra["arcaneOrderName"] = ss.arcane_order_name
    if ss.has_mythal:
        extra["hasMythal"] = True
    if ss.mythal_name is not None:
        extra["mythalName"] = ss.mythal_name
    if ss.guilds:
        extra["guilds"] = ss.guilds
    if ss.buildings:
        extra["buildings"] = ss.buildings
    if ss.regent_name is not None:
        extra["regentName"] = ss.regent_name
    if ss.regent_house is not None:
        extra["regentHouse"] = ss.regent_house
    if ss.married_houses:
        extra["marriedHouses"] = ss.married_houses
    if ss.rival_houses:
        extra["rivalHouses"] = ss.rival_houses
    if ss.claims_count:
        extra["claimsCount"] = ss.claims_count
    if ss.diaspora:
        extra["diaspora"] = ss.diaspora
    if ss.cultural_diversity:
        extra["culturalDiversity"] = ss.cultural_diversity
    if ss.refugee_strain_years:
        extra["refugeeStrainYears"] = ss.refugee_strain_years
    if ss.ancient_secrets:
        extra["ancientSecrets"] = ss.ancient_secrets
    if ss.deciphered_languages:
        extra["decipheredLanguages"] = ss.deciphered_languages
    if ss.civic_traditions:
        extra["civicTraditions"] = ss.civic_traditions
    if ss.last_festival is not None:
        extra["lastFestival"] = ss.last_festival
    if ss.wonder_name is not None:
        extra["wonderName"] = ss.wonder_name
        extra["wonderArchetype"] = ss.wonder_archetype
        extra["wonderStatus"] = ss.wonder_status
        extra["wonderProgress"] = ss.wonder_progress
    if ss.active_treaties_count:
        extra["activeTreatiesCount"] = ss.active_treaties_count
    if ss.is_rogue_state:
        extra["isRogueState"] = True
    if ss.hosted_council_name is not None:
        extra["hostedCouncilName"] = ss.hosted_council_name
    if ss.is_night_court:
        extra["isNightCourt"] = True
    if ss.lycan_outbreak:
        extra["lycanOutbreak"] = True
    if ss.is_lycan_hold:
        extra["isLycanHold"] = True
    if ss.hunter_order_name is not None:
        extra["hunterOrderName"] = ss.hunter_order_name
    if ss.ruler_affliction is not None:
        extra["rulerAffliction"] = ss.ruler_affliction
        if ss.ruler_affliction_hidden:
            extra["rulerAfflictionHidden"] = True
    return extra


def save_simulation(
    result: SimulationResult,
    db_path: str | Path,
    jsonl_path: str | Path | None = None,
    export_jsonl: bool = True,
) -> tuple[Path, Path | None]:
    """Persist full simulation state & logs to SQLite and auto-export EventLog to JSONL."""
    from simworld.extractor import extract_dynamic_ages_from_events
    from simworld.notables import build_notables

    db_file = Path(db_path)
    db_file.parent.mkdir(parents=True, exist_ok=True)
    if db_file.exists():
        db_file.unlink()

    world = result.world
    dynamic_ages = extract_dynamic_ages_from_events(result.events, result.years_simulated)
    conn = sqlite3.connect(db_file)
    try:
        conn.executescript(SCHEMA_SQL)
        with conn:
            meta_rows = [(k, json.dumps(v)) for k, v in result.stats.items()]
            meta_rows.extend(
                [
                    ("danger_corridor_x", json.dumps(world.danger_corridor_x)),
                    ("map_width", json.dumps(world.map_width)),
                    ("map_height", json.dumps(world.map_height)),
                    (
                        "biome_grid",
                        json.dumps(world.world_map.to_compact_dict()) if world.world_map is not None else "null",
                    ),
                    ("dragonbond_houses", json.dumps(sorted(world.dragonbond_houses))),
                    ("ever_bonded_houses", json.dumps(sorted(world.ever_bonded_houses))),
                    ("house_founding_years", json.dumps(world.house_founding_years)),
                    ("house_extinction_years", json.dumps(world.house_extinction_years)),
                    (
                        "ley_nexuses",
                        json.dumps(
                            [{"x": nx, "y": ny, "name": nname} for nx, ny, nname in world.ley_nexuses],
                            separators=(",", ":"),
                        ),
                    ),
                    ("dynamic_ages", json.dumps(dynamic_ages, separators=(",", ":"))),
                ]
            )
            canon_reg = getattr(world, "canon_registry", None)
            if canon_reg is not None:
                from simworld.canon import CanonRegistry

                if isinstance(canon_reg, CanonRegistry):
                    meta_rows.append(
                        ("canon_constraints", json.dumps(canon_reg.constraints.to_dict(), separators=(",", ":")))
                    )
            seed_mgr = getattr(world, "seed_manager", None)
            if seed_mgr is not None:
                from simworld.generation.seeds import DeterministicSeedManager

                if isinstance(seed_mgr, DeterministicSeedManager):
                    meta_rows.append(
                        (
                            "generator_versions",
                            json.dumps(dict(sorted(seed_mgr.generator_versions.items())), separators=(",", ":")),
                        )
                    )
            conn.executemany("INSERT INTO run_meta (key, value) VALUES (?, ?)", meta_rows)

            conn.executemany(
                """
                INSERT INTO regions (
                    id, name, biome, x, y, is_danger_zone, fertility,
                    relic_richness, carrying_capacity, discovered, settled_by,
                    landform, sub_biome, elevation, temperature, rainfall,
                    humidity, has_river, resources_json, canon_feature_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        r.id,
                        r.name,
                        r.biome.value,
                        r.x,
                        r.y,
                        int(r.is_danger_zone),
                        r.fertility,
                        r.relic_richness,
                        r.carrying_capacity,
                        int(r.discovered),
                        r.settled_by,
                        r.landform,
                        r.sub_biome,
                        r.elevation,
                        r.temperature,
                        r.rainfall,
                        r.humidity,
                        int(r.has_river),
                        json.dumps(r.resources),
                        r.canon_feature_id,
                    )
                    for r in world.regions.values()
                ],
            )

            wm = world.world_map
            if wm is not None and hasattr(wm, "rivers"):
                geo_rows: list[tuple[str, str, str, str, str]] = []
                for r in wm.rivers:
                    geo_rows.append(
                        (
                            f"river:{r.id}",
                            "RIVER",
                            str(r.id),
                            r.name,
                            json.dumps(
                                {
                                    "source": list(r.source),
                                    "mouth": list(r.mouth),
                                    "length": r.length,
                                    "discharge": round(r.discharge, 2),
                                    "watershed_id": r.watershed_id,
                                    "has_delta": r.has_delta,
                                }
                            ),
                        )
                    )
                for lk in wm.lakes:
                    geo_rows.append(
                        (
                            f"lake:{lk.id}",
                            "LAKE",
                            str(lk.id),
                            lk.name,
                            json.dumps(
                                {
                                    "center": list(lk.center),
                                    "tile_count": len(lk.tiles),
                                    "elevation": round(lk.elevation, 3),
                                    "is_basin_lake": lk.is_basin_lake,
                                }
                            ),
                        )
                    )
                for ws in wm.watersheds:
                    geo_rows.append(
                        (
                            f"watershed:{ws.id}",
                            "WATERSHED",
                            str(ws.id),
                            ws.name,
                            json.dumps(
                                {
                                    "outlet": list(ws.outlet),
                                    "tile_count": ws.tile_count,
                                    "river_ids": list(ws.river_ids),
                                    "mean_elevation": round(ws.mean_elevation, 3),
                                }
                            ),
                        )
                    )
                for dt in wm.deltas:
                    geo_rows.append(
                        (
                            f"delta:{dt.id}",
                            "RIVER_DELTA",
                            str(dt.id),
                            dt.name,
                            json.dumps(
                                {
                                    "river_id": dt.river_id,
                                    "mouth": list(dt.mouth),
                                    "tile_count": len(dt.tiles),
                                    "fertility_bonus": dt.fertility_bonus,
                                }
                            ),
                        )
                    )
                for aq in wm.underground_waters:
                    geo_rows.append(
                        (
                            f"aquifer:{aq.id}",
                            "UNDERGROUND_WATER",
                            str(aq.id),
                            aq.name,
                            json.dumps(
                                {
                                    "tile_count": len(aq.tiles),
                                    "spring_tiles": [list(s) for s in aq.spring_tiles],
                                    "depth_tier": aq.depth_tier,
                                    "connected_caverns": aq.connected_caverns,
                                }
                            ),
                        )
                    )
                for pin in wm.canon_pins:
                    geo_rows.append(
                        (
                            f"canon_pin:{pin.id}",
                            "CANON_PIN",
                            pin.id,
                            pin.name,
                            json.dumps(
                                {
                                    "x": pin.x,
                                    "y": pin.y,
                                    "radius": pin.radius,
                                    "biome": pin.biome,
                                    "landform": pin.landform,
                                    "ensure_resources": pin.ensure_resources,
                                }
                            ),
                        )
                    )
                if geo_rows:
                    conn.executemany(
                        """
                        INSERT INTO geography_features (
                            feature_key, feature_type, feature_id, name, summary_json
                        ) VALUES (?, ?, ?, ?, ?)
                        """,
                        geo_rows,
                    )

            from simworld.species import SPECIES_REGISTRY

            conn.executemany(
                """
                INSERT INTO species_catalog (
                    id, name, category, trophic_role, canonical, mobile,
                    habitat_json, food_web_json, extinct
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        sp.id,
                        sp.name,
                        sp.category.value,
                        sp.trophic_role.value,
                        int(sp.canonical),
                        int(sp.mobile),
                        json.dumps(sp.habitat.to_dict()),
                        json.dumps(
                            {
                                "grazes_on": list(sp.grazes_on),
                                "preys_on": list(sp.preys_on),
                                "competes_with": list(sp.competes_with),
                                "depends_on_resources": list(sp.depends_on_resources),
                            }
                        ),
                        int(sp.name in world.extinct_species),
                    )
                    for sp in SPECIES_REGISTRY.list_species()
                ],
            )
            if world.eco_zones:
                conn.executemany(
                    """
                    INSERT INTO eco_zones (
                        id, sector_id, biome, center_x, center_y, tile_count,
                        resource_abundance, canopy_cover, climate_temp_offset,
                        magical_contamination, ecological_stress, mean_temperature,
                        mean_rainfall, mean_humidity, species_populations_json, apex_populations_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            ez.id,
                            ez.sector_id,
                            ez.biome.value,
                            ez.center_x,
                            ez.center_y,
                            ez.tile_count,
                            ez.resource_abundance,
                            ez.canopy_cover,
                            ez.climate_temp_offset,
                            ez.magical_contamination,
                            ez.ecological_stress,
                            ez.mean_temperature,
                            ez.mean_rainfall,
                            ez.mean_humidity,
                            json.dumps(ez.species_populations),
                            json.dumps(ez.apex_populations),
                        )
                        for ez in sorted(world.eco_zones.values(), key=lambda z: z.id)
                    ],
                )

            conn.executemany(
                """
                INSERT INTO settlements (
                    id, name, population, food, x, y, tech_level, ruler_id,
                    is_danger_zone, biome, region_id, faction_id, race, subrace_id,
                    founded_year, destroyed_year, alive, fortification, defense_level,
                    has_archive, archive_level, known_techs_json, relics,
                    dominant_faith_id, faith_sect, is_apocalyptic_cult, apocalyptic_cult_name,
                    arcane_level, ley_flux, academy_name, has_mythal, urban_tier, buildings_json,
                    diaspora_json, cultural_diversity, civic_traditions_json, culture_id,
                    specialization, economy_type, government_type, architecture_style,
                    placement_scores_json, urban_layout_pattern
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        s.id,
                        s.name,
                        s.population,
                        round(s.food, 2),
                        s.x,
                        s.y,
                        s.tech_level,
                        s.ruler_id,
                        int(s.is_danger_zone),
                        s.biome.value,
                        s.region_id,
                        s.faction_id,
                        s.race,
                        s.subrace_id,
                        s.founded_year,
                        s.destroyed_year,
                        int(s.alive),
                        s.fortification,
                        s.defense_level,
                        int(s.has_archive),
                        s.archive_level,
                        json.dumps(sorted(s.known_techs)),
                        s.relics,
                        s.dominant_faith_id,
                        s.faith_sect,
                        int(s.is_apocalyptic_cult),
                        s.apocalyptic_cult_name,
                        round(s.arcane_level, 2),
                        round(s.ley_flux, 3),
                        s.academy_name,
                        int(s.has_mythal),
                        s.urban_tier,
                        json.dumps(sorted(s.buildings)),
                        json.dumps(s.diaspora),
                        round(s.cultural_diversity, 3),
                        json.dumps(s.civic_traditions),
                        s.culture_id,
                        s.specialization,
                        s.economy_type,
                        s.government_type,
                        s.architecture_style,
                        json.dumps(s.placement_scores),
                        s.urban_layout_pattern,
                    )
                    for s in world.settlements.values()
                ],
            )

            district_rows = [
                (
                    s.id,
                    d.id,
                    d.name,
                    d.district_type,
                    json.dumps(d.buildings),
                    d.linked_core_building,
                    d.population_share,
                    d.architecture_style,
                    int(d.damaged),
                )
                for s in sorted(world.settlements.values(), key=lambda st: st.id)
                for d in s.urban_districts
            ]
            if district_rows:
                conn.executemany(
                    """
                    INSERT INTO urban_districts (
                        settlement_id, district_id, name, district_type, buildings_json,
                        linked_core_building, population_share, architecture_style, damaged
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    district_rows,
                )

            from simworld.civilizations import CivilizationValidator

            civ_val_report = CivilizationValidator.validate_world_civilizations(world)
            if civ_val_report.issues:
                conn.executemany(
                    """
                    INSERT INTO civilization_validations (
                        severity, code, entity_type, entity_id, message
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    [
                        (iss.severity, iss.code, iss.entity_type, iss.entity_id, iss.message)
                        for iss in civ_val_report.issues
                    ],
                )

            conn.executemany(
                """
                INSERT INTO factions (
                    id, name, tier, government_type, civilization_valid, ruling_house, capital_settlement_id, ruler_id,
                    ideology, race, subrace_id, founded_year, collapsed_year, alive, known_continents_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        f.id,
                        f.name,
                        f.tier.value,
                        f.government_type,
                        int(f.civilization_valid),
                        f.ruling_house,
                        f.capital_settlement_id,
                        f.ruler_id,
                        f.ideology,
                        f.race,
                        f.subrace_id,
                        f.founded_year,
                        f.collapsed_year,
                        int(f.alive),
                        json.dumps(sorted(f.known_continents)),
                    )
                    for f in world.factions.values()
                ],
            )

            from simworld.politics import PoliticalProfile, PoliticalValidator

            pol_report = PoliticalValidator.validate_world_politics(world)
            pol_rows = []
            inst_rows = []
            for f in sorted(world.factions.values(), key=lambda x: x.id):
                prof = f.political_profile
                if not isinstance(prof, PoliticalProfile):
                    continue
                pol_rows.append(
                    (
                        f.id,
                        f.name,
                        prof.government_form.value,
                        prof.executive_title,
                        prof.legislative_body,
                        prof.centralization,
                        json.dumps(prof.law_code.to_dict()),
                        json.dumps(prof.military.to_dict()),
                        json.dumps(prof.economy.to_dict()),
                        int(prof.valid),
                    )
                )
                for inst in prof.institutions:
                    inst_rows.append(
                        (
                            f.id,
                            inst.id,
                            inst.name,
                            inst.category.value,
                            inst.influence,
                            inst.loyalty,
                            inst.linked_entity_id,
                            inst.summary,
                        )
                    )
            if pol_rows:
                conn.executemany(
                    """
                    INSERT INTO political_profiles (
                        faction_id, faction_name, government_form, executive_title,
                        legislative_body, centralization, law_code_json, military_json,
                        economy_json, valid
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    pol_rows,
                )
            if inst_rows:
                conn.executemany(
                    """
                    INSERT INTO political_institutions (
                        faction_id, institution_id, name, category, influence,
                        loyalty, linked_entity_id, summary
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    inst_rows,
                )
            if pol_report.issues:
                conn.executemany(
                    """
                    INSERT INTO political_validations (
                        severity, code, faction_id, message
                    ) VALUES (?, ?, ?, ?)
                    """,
                    [(i.severity, i.code, i.faction_id, i.message) for i in pol_report.issues],
                )

            if getattr(world, "religious_institutions", None):
                conn.executemany(
                    """
                    INSERT INTO religious_institutions (
                        id, name, institution_type, deity_id, settlement_id, region_id,
                        founded_year, leader_id, leader_title, sect_name, prestige,
                        pilgrims_annual, linked_guild_id, active, notes
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            ri.id,
                            ri.name,
                            ri.institution_type.value,
                            ri.deity_id,
                            ri.settlement_id,
                            ri.region_id,
                            ri.founded_year,
                            ri.leader_id,
                            ri.leader_title,
                            ri.sect_name,
                            ri.prestige,
                            ri.pilgrims_annual,
                            ri.linked_guild_id,
                            int(ri.active),
                            ri.notes,
                        )
                        for ri in sorted(world.religious_institutions.values(), key=lambda x: x.id)
                    ],
                )
            if getattr(world, "regional_practices", None):
                conn.executemany(
                    """
                    INSERT INTO regional_practices (
                        id, deity_id, region_id, biome, culture_id, tradition_name,
                        liturgy_style, sacred_festival, offering_custom, taboo,
                        clergy_attire, founded_year
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            rp.id,
                            rp.deity_id,
                            rp.region_id,
                            rp.biome,
                            rp.culture_id,
                            rp.tradition_name,
                            rp.liturgy_style,
                            rp.sacred_festival,
                            rp.offering_custom,
                            rp.taboo,
                            rp.clergy_attire,
                            rp.founded_year,
                        )
                        for rp in sorted(world.regional_practices.values(), key=lambda x: x.id)
                    ],
                )
            if getattr(world, "doctrine_variations", None):
                conn.executemany(
                    """
                    INSERT INTO doctrine_variations (
                        id, deity_id, region_id, sect_name, name, stance, core_tenet,
                        interpretation_summary, canon_validated, founded_year,
                        adherent_settlement_ids_json, active
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            dv.id,
                            dv.deity_id,
                            dv.region_id,
                            dv.sect_name,
                            dv.name,
                            dv.stance.value,
                            dv.core_tenet,
                            dv.interpretation_summary,
                            int(dv.canon_validated),
                            dv.founded_year,
                            json.dumps(sorted(dv.adherent_settlement_ids)),
                            int(dv.active),
                        )
                        for dv in sorted(world.doctrine_variations.values(), key=lambda x: x.id)
                    ],
                )
            if getattr(world, "arcane_institutions", None):
                conn.executemany(
                    """
                    INSERT INTO arcane_institutions (
                        id, name, institution_type, settlement_id, region_id, school,
                        founded_year, headmaster_id, headmaster_title, prestige,
                        research_capacity, linked_arcane_order_id, linked_guild_id,
                        discoveries_count, active
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            ai.id,
                            ai.name,
                            ai.institution_type.value,
                            ai.settlement_id,
                            ai.region_id,
                            ai.school,
                            ai.founded_year,
                            ai.headmaster_id,
                            ai.headmaster_title,
                            ai.prestige,
                            ai.research_capacity,
                            ai.linked_arcane_order_id,
                            ai.linked_guild_id,
                            ai.discoveries_count,
                            int(ai.active),
                        )
                        for ai in sorted(world.arcane_institutions.values(), key=lambda x: x.id)
                    ],
                )
            if getattr(world, "magical_discoveries", None):
                conn.executemany(
                    """
                    INSERT INTO magical_discoveries (
                        id, name, category, school, tier, institution_id, settlement_id,
                        researcher_id, researcher_name, discovered_year, weave_cost,
                        effect_summary, effect_type, effect_magnitude, is_forbidden,
                        canon_validated, backlash_triggered
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            md.id,
                            md.name,
                            md.category.value,
                            md.school,
                            md.tier,
                            md.institution_id,
                            md.settlement_id,
                            md.researcher_id,
                            md.researcher_name,
                            md.discovered_year,
                            md.weave_cost,
                            md.effect_summary,
                            md.effect_type,
                            md.effect_magnitude,
                            int(md.is_forbidden),
                            int(md.canon_validated),
                            int(md.backlash_triggered),
                        )
                        for md in sorted(world.magical_discoveries.values(), key=lambda x: x.id)
                    ],
                )

            if getattr(world, "ancient_settlements", None):
                conn.executemany(
                    """
                    INSERT INTO ancient_settlements (
                        id, name, ancient_civ_id, role, ruin_type, region_id, biome, x, y,
                        founded_year, abandoned_year, peak_population, specialization,
                        abandonment_cause, ruin_dungeon_id, canon_anchor_id, historical_notes
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            aset.id,
                            aset.name,
                            aset.ancient_civ_id,
                            aset.role,
                            aset.ruin_type.value,
                            aset.region_id,
                            aset.biome,
                            aset.x,
                            aset.y,
                            aset.founded_year,
                            aset.abandoned_year,
                            aset.peak_population,
                            aset.specialization,
                            aset.abandonment_cause,
                            aset.ruin_dungeon_id,
                            aset.canon_anchor_id,
                            aset.historical_notes,
                        )
                        for aset in sorted(world.ancient_settlements.values(), key=lambda x: x.id)
                    ],
                )
            if getattr(world, "ancient_civilizations", None):
                prof_rows = []
                for civ in sorted(world.ancient_civilizations.values(), key=lambda x: x.id):
                    prof = civ.profile or {}
                    if prof:
                        prof_rows.append(
                            (
                                civ.id,
                                civ.name,
                                civ.canon_anchor_id,
                                str(prof.get("culture", "")),
                                str(prof.get("technology", "")),
                                str(prof.get("religion", "")),
                                str(prof.get("political_system", "")),
                                str(prof.get("magical_knowledge", "")),
                                str(prof.get("economy", "")),
                                str(prof.get("historical_influence", "")),
                                json.dumps(civ.ancient_settlement_ids),
                                json.dumps(civ.ruin_ids),
                                json.dumps(civ.artifact_ids),
                            )
                        )
                if prof_rows:
                    conn.executemany(
                        """
                        INSERT INTO ancient_civilization_profiles (
                            ancient_civ_id, name, canon_anchor_id, culture, technology, religion,
                            political_system, magical_knowledge, economy, historical_influence,
                            ancient_settlement_ids_json, ruin_ids_json, artifact_ids_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        prof_rows,
                    )

            if getattr(world, "historical_consequences", None):
                conn.executemany(
                    """
                    INSERT INTO historical_consequences (
                        id, year, trigger_event_id, trigger_event_type, category,
                        settlement_id, faction_id, dependency_snapshot_json, summary, long_term_effect
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            hc.id,
                            hc.year,
                            hc.trigger_event_id,
                            hc.trigger_event_type,
                            hc.category.value,
                            hc.settlement_id,
                            hc.faction_id,
                            json.dumps(hc.dependency_snapshot),
                            hc.summary,
                            hc.long_term_effect,
                        )
                        for hc in sorted(world.historical_consequences.values(), key=lambda x: x.id)
                    ],
                )
            if getattr(world, "historical_memories", None):
                conn.executemany(
                    """
                    INSERT INTO historical_memories (
                        id, kind, subject_type, subject_id, subject_name,
                        holder_settlement_id, holder_culture_id, origin_year, recorded_year,
                        accuracy, distorted, narrative, misinterpreted_version, linked_event_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            hm.id,
                            hm.kind.value,
                            hm.subject_type,
                            hm.subject_id,
                            hm.subject_name,
                            hm.holder_settlement_id,
                            hm.holder_culture_id,
                            hm.origin_year,
                            hm.recorded_year,
                            hm.accuracy,
                            int(hm.distorted),
                            hm.narrative,
                            hm.misinterpreted_version,
                            hm.linked_event_id,
                        )
                        for hm in sorted(world.historical_memories.values(), key=lambda x: x.id)
                    ],
                )

            from simworld.history import HistoricalConsistencyValidator

            hc_report = HistoricalConsistencyValidator.validate_timeline(world, result.events)
            if hc_report.issues:
                conn.executemany(
                    """
                    INSERT INTO historical_validations (
                        severity, code, entity_type, entity_id, message
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    [(i.severity, i.code, i.entity_type, i.entity_id, i.message) for i in hc_report.issues],
                )

            conn.executemany(
                """
                INSERT INTO diplomacy_relations (
                    faction_a, faction_b, score, status, truce_until_year, grudge,
                    embargo, trade_pact, has_embassy, first_contact_year
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        rel.faction_a,
                        rel.faction_b,
                        rel.score,
                        rel.status.value,
                        rel.truce_until_year,
                        round(rel.grudge, 2),
                        int(rel.embargo),
                        int(rel.trade_pact),
                        int(rel.has_embassy),
                        rel.first_contact_year,
                    )
                    for rel in world.diplomacy.values()
                ],
            )

            conn.executemany(
                """
                INSERT INTO wars (
                    id, attacker_faction_id, defender_faction_id, attacker_allies_json,
                    defender_allies_json, start_year, end_year, casualties, battles_fought,
                    casus_belli, active, outcome
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        w.id,
                        w.attacker_faction_id,
                        w.defender_faction_id,
                        json.dumps(sorted(w.attacker_allies)),
                        json.dumps(sorted(w.defender_allies)),
                        w.start_year,
                        w.end_year,
                        w.casualties,
                        w.battles_fought,
                        w.casus_belli,
                        int(w.active),
                        w.outcome,
                    )
                    for w in world.wars.values()
                ],
            )

            conn.executemany(
                """
                INSERT INTO abyssal_rifts (
                    id, x, y, opened_year, closed_year, strength, max_strength,
                    casualties, active, closed_by
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        r.id,
                        r.x,
                        r.y,
                        r.opened_year,
                        r.closed_year,
                        round(r.strength, 1),
                        round(r.max_strength, 1),
                        r.casualties,
                        int(r.active),
                        r.closed_by,
                    )
                    for r in world.abyssal_rifts.values()
                ],
            )

            conn.executemany(
                """
                INSERT INTO infernal_pacts (
                    id, faction_id, devil_faction_id, signed_year, broken_year, active, lord_name
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        p.id,
                        p.faction_id,
                        p.devil_faction_id,
                        p.signed_year,
                        p.broken_year,
                        int(p.active),
                        getattr(p, "lord_name", None),
                    )
                    for p in world.infernal_pacts.values()
                ],
            )

            if world.planar_lords:
                conn.executemany(
                    """
                    INSERT INTO planar_lords (
                        id, name, epithet, plane, lord_type, faction_aspect, rank_order,
                        personality_traits_json, flaws_json, ambition, power, status,
                        contracts_brokered, souls_claimed, rifts_or_descents_led, history_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            l.id,
                            l.name,
                            l.epithet,
                            l.plane,
                            l.lord_type,
                            l.faction_aspect,
                            l.rank_order,
                            json.dumps(l.personality_traits),
                            json.dumps(l.flaws),
                            l.ambition,
                            round(l.power, 1),
                            l.status,
                            l.contracts_brokered,
                            l.souls_claimed,
                            l.rifts_or_descents_led,
                            json.dumps(l.history),
                        )
                        for l in sorted(world.planar_lords.values(), key=lambda x: x.id)
                    ],
                )

            if world.soul_contracts:
                conn.executemany(
                    """
                    INSERT INTO soul_contracts (
                        id, character_id, character_name, house, settlement_id, lord_id, lord_name,
                        signed_year, due_year, boon_type, boon_summary, curse_summary,
                        loophole_difficulty, status, resolved_year, resolution_note
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            sc.id,
                            sc.character_id,
                            sc.character_name,
                            sc.house,
                            sc.settlement_id,
                            sc.lord_id,
                            sc.lord_name,
                            sc.signed_year,
                            sc.due_year,
                            sc.boon_type,
                            sc.boon_summary,
                            sc.curse_summary,
                            round(sc.loophole_difficulty, 2),
                            sc.status,
                            sc.resolved_year,
                            sc.resolution_note,
                        )
                        for sc in sorted(world.soul_contracts.values(), key=lambda x: x.id)
                    ],
                )

            if world.pirate_havens:
                conn.executemany(
                    """
                    INSERT INTO pirate_havens (
                        id, name, x, y, founded_year, captain_name, captain_race,
                        captain_traits_json, captain_flaws_json, captain_ambition,
                        fleet_strength, plunder, raids_conducted, sponsor_faction_id,
                        sponsor_until_year, status, resolved_year, republic_settlement_id, history_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            h.id,
                            h.name,
                            h.x,
                            h.y,
                            h.founded_year,
                            h.captain_name,
                            h.captain_race,
                            json.dumps(h.captain_traits),
                            json.dumps(h.captain_flaws),
                            h.captain_ambition,
                            round(h.fleet_strength, 1),
                            round(h.plunder, 1),
                            h.raids_conducted,
                            h.sponsor_faction_id,
                            h.sponsor_until_year,
                            h.status,
                            h.resolved_year,
                            h.republic_settlement_id,
                            json.dumps(h.history),
                        )
                        for h in sorted(world.pirate_havens.values(), key=lambda x: x.id)
                    ],
                )

            if world.mercenary_companies:
                conn.executemany(
                    """
                    INSERT INTO mercenary_companies (
                        id, name, motto, founded_year, home_settlement_id, captain_name, captain_race,
                        captain_traits_json, captain_flaws_json, captain_ambition,
                        strength, reputation, treasury, hired_by_faction_id, hired_war_id,
                        contract_until_year, wars_fought, betrayals_count, status,
                        principality_faction_id, history_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            mc.id,
                            mc.name,
                            mc.motto,
                            mc.founded_year,
                            mc.home_settlement_id,
                            mc.captain_name,
                            mc.captain_race,
                            json.dumps(mc.captain_traits),
                            json.dumps(mc.captain_flaws),
                            mc.captain_ambition,
                            round(mc.strength, 1),
                            round(mc.reputation, 1),
                            round(mc.treasury, 1),
                            mc.hired_by_faction_id,
                            mc.hired_war_id,
                            mc.contract_until_year,
                            mc.wars_fought,
                            mc.betrayals_count,
                            mc.status,
                            mc.principality_faction_id,
                            json.dumps(mc.history),
                        )
                        for mc in sorted(world.mercenary_companies.values(), key=lambda x: x.id)
                    ],
                )

            if world.great_wonders:
                conn.executemany(
                    """
                    INSERT INTO great_wonders (
                        id, archetype_id, name, category, settlement_id, settlement_name,
                        faction_id, faction_name, founder_faction_id, founder_house,
                        x, y, status, stage, progress, repair_progress,
                        started_year, completed_year, ruined_year, ruined_by,
                        generations_span, builders_json, times_captured, times_sabotaged,
                        times_restored, prestige_value, bonus_summary, history_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            w.id,
                            w.archetype_id,
                            w.name,
                            w.category,
                            w.settlement_id,
                            w.settlement_name,
                            w.faction_id,
                            w.faction_name,
                            w.founder_faction_id,
                            w.founder_house,
                            w.x,
                            w.y,
                            w.status,
                            w.stage,
                            round(w.progress, 1),
                            round(w.repair_progress, 1),
                            w.started_year,
                            w.completed_year,
                            w.ruined_year,
                            w.ruined_by,
                            w.generations_span,
                            json.dumps(w.builders),
                            w.times_captured,
                            w.times_sabotaged,
                            w.times_restored,
                            round(w.prestige_value, 1),
                            w.bonus_summary,
                            json.dumps(w.history),
                        )
                        for w in sorted(world.great_wonders.values(), key=lambda x: x.id)
                    ],
                )

            if world.world_councils:
                conn.executemany(
                    """
                    INSERT INTO world_councils (
                        id, council_type, name, year, host_settlement_id, host_settlement_name,
                        host_x, host_y, convener_faction_id, convener_faction_name, trigger_reason,
                        target_faction_id, target_faction_name, ayes_json, nays_json, abstains_json,
                        passed, treaty_id, outcome_summary
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            c.id,
                            c.council_type,
                            c.name,
                            c.year,
                            c.host_settlement_id,
                            c.host_settlement_name,
                            c.host_x,
                            c.host_y,
                            c.convener_faction_id,
                            c.convener_faction_name,
                            c.trigger_reason,
                            c.target_faction_id,
                            c.target_faction_name,
                            json.dumps(c.ayes),
                            json.dumps(c.nays),
                            json.dumps(c.abstains),
                            int(c.passed),
                            c.treaty_id,
                            c.outcome_summary,
                        )
                        for c in sorted(world.world_councils.values(), key=lambda x: x.id)
                    ],
                )

            if world.multilateral_treaties:
                conn.executemany(
                    """
                    INSERT INTO multilateral_treaties (
                        id, council_id, treaty_type, name, signed_year, expires_year,
                        host_settlement_id, host_settlement_name, target_faction_id, target_faction_name,
                        signatory_faction_ids_json, signatory_names_json, violator_faction_ids_json,
                        violator_names_json, effect_summary, active, enforcement_wars, history_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            tr.id,
                            tr.council_id,
                            tr.treaty_type,
                            tr.name,
                            tr.signed_year,
                            tr.expires_year,
                            tr.host_settlement_id,
                            tr.host_settlement_name,
                            tr.target_faction_id,
                            tr.target_faction_name,
                            json.dumps(tr.signatory_faction_ids),
                            json.dumps(tr.signatory_names),
                            json.dumps(tr.violator_faction_ids),
                            json.dumps(tr.violator_names),
                            tr.effect_summary,
                            int(tr.active),
                            tr.enforcement_wars,
                            json.dumps(tr.history),
                        )
                        for tr in sorted(world.multilateral_treaties.values(), key=lambda x: x.id)
                    ],
                )

            if world.vampire_covens:
                conn.executemany(
                    """
                    INSERT INTO vampire_covens (
                        id, name, bloodline_house, lord_character_id, lord_name, settlement_id,
                        settlement_name, x, y, founded_year, exposed_year, purged_year,
                        masquerade_suspicion, power, member_names_json, feedings_count, status, history_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            cv.id,
                            cv.name,
                            cv.bloodline_house,
                            cv.lord_character_id,
                            cv.lord_name,
                            cv.settlement_id,
                            cv.settlement_name,
                            cv.x,
                            cv.y,
                            cv.founded_year,
                            cv.exposed_year,
                            cv.purged_year,
                            round(cv.masquerade_suspicion, 1),
                            round(cv.power, 1),
                            json.dumps(cv.member_names),
                            cv.feedings_count,
                            cv.status,
                            json.dumps(cv.history),
                        )
                        for cv in sorted(world.vampire_covens.values(), key=lambda x: x.id)
                    ],
                )

            if world.lycan_packs:
                conn.executemany(
                    """
                    INSERT INTO lycan_packs (
                        id, name, variant, biome, x, y, founded_year, purged_year,
                        alpha_name, alpha_race, strength, rampages_count, infected_count,
                        hold_settlement_id, hold_settlement_name, status, history_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            pk.id,
                            pk.name,
                            pk.variant,
                            pk.biome,
                            pk.x,
                            pk.y,
                            pk.founded_year,
                            pk.purged_year,
                            pk.alpha_name,
                            pk.alpha_race,
                            round(pk.strength, 1),
                            pk.rampages_count,
                            pk.infected_count,
                            pk.hold_settlement_id,
                            pk.hold_settlement_name,
                            pk.status,
                            json.dumps(pk.history),
                        )
                        for pk in sorted(world.lycan_packs.values(), key=lambda x: x.id)
                    ],
                )

            if world.hunter_orders:
                conn.executemany(
                    """
                    INSERT INTO hunter_orders (
                        id, name, headquarters_settlement_id, headquarters_name, founded_year,
                        grandmaster_name, zeal, vampires_slain, lycans_slain, covens_purged,
                        packs_purged, cures_performed, active, history_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            ho.id,
                            ho.name,
                            ho.headquarters_settlement_id,
                            ho.headquarters_name,
                            ho.founded_year,
                            ho.grandmaster_name,
                            round(ho.zeal, 1),
                            ho.vampires_slain,
                            ho.lycans_slain,
                            ho.covens_purged,
                            ho.packs_purged,
                            ho.cures_performed,
                            int(ho.active),
                            json.dumps(ho.history),
                        )
                        for ho in sorted(world.hunter_orders.values(), key=lambda x: x.id)
                    ],
                )

            if world.terrain_scars:
                conn.executemany(
                    """
                    INSERT INTO terrain_scars (
                        id, scar_type, name, x, y, radius, created_year, cause_summary,
                        mutated_biome, tiles_mutated, casualties, healable, healed_fraction, landmark_id
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            sc.id,
                            sc.scar_type,
                            sc.name,
                            round(sc.x, 2),
                            round(sc.y, 2),
                            round(sc.radius, 2),
                            sc.created_year,
                            sc.cause_summary,
                            sc.mutated_biome,
                            sc.tiles_mutated,
                            sc.casualties,
                            int(sc.healable),
                            round(sc.healed_fraction, 3),
                            sc.landmark_id,
                        )
                        for sc in sorted(world.terrain_scars.values(), key=lambda x: x.id)
                    ],
                )

            if world.map_landmarks:
                conn.executemany(
                    """
                    INSERT INTO map_landmarks (
                        id, kind, origin, name, x, y, created_year, biome, description,
                        local_bonus_summary, ley_bonus, mineral_bonus, defense_bonus,
                        prestige_bonus, scar_id, related_settlement_name
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            lm.id,
                            lm.kind,
                            lm.origin,
                            lm.name,
                            round(lm.x, 2),
                            round(lm.y, 2),
                            lm.created_year,
                            lm.biome,
                            lm.description,
                            lm.local_bonus_summary,
                            round(lm.ley_bonus, 3),
                            round(lm.mineral_bonus, 3),
                            round(lm.defense_bonus, 3),
                            round(lm.prestige_bonus, 3),
                            lm.scar_id,
                            lm.related_settlement_name,
                        )
                        for lm in sorted(world.map_landmarks.values(), key=lambda x: x.id)
                    ],
                )

            conn.executemany(
                """
                INSERT INTO artifacts (
                    id, name, archetype, is_cursed, origin_year, creator_name, creator_race,
                    origin_deed, status, holder_settlement_id, buried_year, bonus_summary,
                    times_looted, times_buried, times_rediscovered, longest_burial_years, history_json,
                    properties_json, ownership_history_json, current_location,
                    origin_ancient_civ_id, origin_ancient_settlement_id, origin_ruin_id, canon_anchor_id, planar_origin
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        a.id,
                        a.name,
                        a.archetype,
                        int(a.is_cursed),
                        a.origin_year,
                        a.creator_name,
                        a.creator_race,
                        a.origin_deed,
                        a.status,
                        a.holder_settlement_id,
                        a.buried_year,
                        a.bonus_summary,
                        a.times_looted,
                        a.times_buried,
                        a.times_rediscovered,
                        a.longest_burial_years,
                        json.dumps(a.history),
                        json.dumps(a.properties),
                        json.dumps(a.ownership_history),
                        a.current_location,
                        a.origin_ancient_civ_id,
                        a.origin_ancient_settlement_id,
                        a.origin_ruin_id,
                        a.canon_anchor_id,
                        getattr(a, "planar_origin", None),
                    )
                    for a in sorted(world.artifacts.values(), key=lambda x: x.id)
                ],
            )

            conn.executemany(
                """
                INSERT INTO trade_routes (
                    id, exporter_settlement_id, importer_settlement_id, commodity, commodity_label,
                    route_mode, established_year, status, active_years, dependency,
                    disrupted_year, disruption_cause, disruptions_count, smuggled, overseas, distance
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        r.id,
                        r.exporter_settlement_id,
                        r.importer_settlement_id,
                        r.commodity,
                        r.commodity_label,
                        r.route_mode,
                        r.established_year,
                        r.status,
                        r.active_years,
                        round(r.dependency, 3),
                        r.disrupted_year,
                        r.disruption_cause,
                        r.disruptions_count,
                        int(r.smuggled),
                        int(r.overseas),
                        r.distance,
                    )
                    for r in sorted(world.trade_routes.values(), key=lambda x: x.id)
                ],
            )

            conn.executemany(
                """
                INSERT INTO dungeons (
                    id, name, origin_settlement_id, origin_settlement_name, origin_race,
                    biome, x, y, created_year, fall_cause, buried_techs_json, relic_cache,
                    sealed_threat, sealed_threat_label, sealed_threat_awakened, danger_tier,
                    layers_explored, max_layers, status, delves_count, discoveries_json,
                    ruin_type, ancient_civ_id, ancient_settlement_id, canon_anchor_id, provenance_summary
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        d.id,
                        d.name,
                        d.origin_settlement_id,
                        d.origin_settlement_name,
                        d.origin_race,
                        d.biome.value,
                        d.x,
                        d.y,
                        d.created_year,
                        d.fall_cause,
                        json.dumps(sorted(d.buried_techs)),
                        d.relic_cache,
                        d.sealed_threat,
                        d.sealed_threat_label,
                        int(d.sealed_threat_awakened),
                        d.danger_tier,
                        d.layers_explored,
                        d.max_layers,
                        d.status,
                        d.delves_count,
                        json.dumps(d.discoveries),
                        d.ruin_type,
                        d.ancient_civ_id,
                        d.ancient_settlement_id,
                        d.canon_anchor_id,
                        d.provenance_summary,
                    )
                    for d in sorted(world.dungeons.values(), key=lambda x: x.id)
                ],
            )

            conn.executemany(
                """
                INSERT INTO pantheon (
                    id, name, epithet, domain, alignment, orthodox_sect,
                    worshiper_count, worshiper_share, divine_rank, peak_share, peak_rank,
                    schism_sects_json, fallen_year, ascended_from
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        deity.id,
                        deity.name,
                        deity.epithet,
                        deity.domain,
                        deity.alignment,
                        deity.orthodox_sect,
                        deity.worshiper_count,
                        round(deity.worshiper_share, 4),
                        deity.divine_rank,
                        round(deity.peak_share, 4),
                        deity.peak_rank,
                        json.dumps(deity.schism_sects),
                        deity.fallen_year,
                        deity.ascended_from,
                    )
                    for deity in world.pantheon.values()
                ],
            )

            conn.executemany(
                "INSERT INTO ley_lines (id, name, points_json, power) VALUES (?, ?, ?, ?)",
                [
                    (ll.id, ll.name, json.dumps(ll.points), ll.power)
                    for ll in world.ley_lines
                ],
            )

            conn.executemany(
                """
                INSERT INTO arcane_orders (
                    id, name, school, headquarters_settlement_id, founded_year,
                    member_settlement_ids_json, power, experiments_run, active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        o.id,
                        o.name,
                        o.school,
                        o.headquarters_settlement_id,
                        o.founded_year,
                        json.dumps(sorted(o.member_settlement_ids)),
                        o.power,
                        o.experiments_run,
                        int(o.active),
                    )
                    for o in world.arcane_orders.values()
                ],
            )

            conn.executemany(
                """
                INSERT INTO wild_magic_zones (
                    id, x, y, radius, created_year, expires_year, origin_name, surges_count, active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        z.id,
                        z.x,
                        z.y,
                        z.radius,
                        z.created_year,
                        z.expires_year,
                        z.origin_name,
                        z.surges_count,
                        int(z.active),
                    )
                    for z in sorted(world.wild_magic_zones.values(), key=lambda x: x.id)
                ],
            )

            conn.executemany(
                """
                INSERT INTO guilds (
                    id, guild_type, name, founding_year, dissolved_year, leader_name, leader_race,
                    members_count, reputation, resources, headquarters_settlement_id,
                    territory_settlement_ids_json, deity_id, allied_guild_ids_json,
                    rival_guild_ids_json, historical_records_json, actions_count, active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        g.id,
                        g.guild_type,
                        g.name,
                        g.founding_year,
                        g.dissolved_year,
                        g.leader_name,
                        g.leader_race,
                        g.members_count,
                        round(g.reputation, 1),
                        round(g.resources, 1),
                        g.headquarters_settlement_id,
                        json.dumps(sorted(g.territory_settlement_ids)),
                        g.deity_id,
                        json.dumps(sorted(g.allied_guild_ids)),
                        json.dumps(sorted(g.rival_guild_ids)),
                        json.dumps(g.historical_records),
                        g.actions_count,
                        int(g.active),
                    )
                    for g in sorted(world.guilds.values(), key=lambda x: x.id)
                ],
            )

            conn.executemany(
                """
                INSERT INTO noble_houses (
                    name, race, founded_year, extinct_year, prestige,
                    married_houses_json, rival_houses_json, marriages_count,
                    assassinations_plotted, claims_pressed, motto, heraldry,
                    founder_id, head_id, bloodline_traits_json, parent_house_name, generation_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        nh.name,
                        nh.race,
                        nh.founded_year,
                        nh.extinct_year,
                        round(nh.prestige, 1),
                        json.dumps(sorted(nh.married_houses)),
                        json.dumps(sorted(nh.rival_houses)),
                        nh.marriages_count,
                        nh.assassinations_plotted,
                        nh.claims_pressed,
                        nh.motto,
                        nh.heraldry,
                        nh.founder_id,
                        nh.head_id,
                        json.dumps(nh.bloodline_traits),
                        nh.parent_house_name,
                        nh.generation_count,
                    )
                    for nh in sorted(world.noble_houses.values(), key=lambda x: x.name)
                ],
            )

            conn.executemany(
                """
                INSERT INTO inheritance_claims (
                    id, claimant_house, target_settlement_id, target_faction_id,
                    origin_year, expires_year, strength, reason, pressed, active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        c.id,
                        c.claimant_house,
                        c.target_settlement_id,
                        c.target_faction_id,
                        c.origin_year,
                        c.expires_year,
                        c.strength,
                        c.reason,
                        int(c.pressed),
                        int(c.active),
                    )
                    for c in sorted(world.inheritance_claims.values(), key=lambda x: x.id)
                ],
            )

            conn.executemany(
                """
                INSERT INTO migration_waves (
                    id, year, cause, cause_detail, origin_settlement_id, origin_name,
                    dest_settlement_id, dest_name, origin_x, origin_y, dest_x, dest_y,
                    migrant_race, migrants_count, accepted, cultural_exchange, tech_shared, overseas
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        w.id,
                        w.year,
                        w.cause,
                        w.cause_detail,
                        w.origin_settlement_id,
                        w.origin_name,
                        w.dest_settlement_id,
                        w.dest_name,
                        w.origin_x,
                        w.origin_y,
                        w.dest_x,
                        w.dest_y,
                        w.migrant_race,
                        w.migrants_count,
                        int(w.accepted),
                        int(w.cultural_exchange),
                        w.tech_shared,
                        int(w.overseas),
                    )
                    for w in sorted(world.migration_waves.values(), key=lambda x: x.id)
                ],
            )

            conn.executemany(
                """
                INSERT INTO ancient_civilizations (
                    id, name, archetype, race_label, rise_year, fall_year, fall_cause,
                    ruin_dungeon_id, ruin_name, artifact_id, artifact_name, language_name,
                    secret_id, secret_name, secret_effect, decipher_progress,
                    language_deciphered, deciphered_year, deciphered_by_name,
                    secret_unlocked, secret_unlocked_year, secret_holder_settlement_ids_json,
                    backfires_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        c.id,
                        c.name,
                        c.archetype,
                        c.race_label,
                        c.rise_year,
                        c.fall_year,
                        c.fall_cause,
                        c.ruin_dungeon_id,
                        c.ruin_name,
                        c.artifact_id,
                        c.artifact_name,
                        c.language_name,
                        c.secret_id,
                        c.secret_name,
                        c.secret_effect,
                        round(c.decipher_progress, 1),
                        int(c.language_deciphered),
                        c.deciphered_year,
                        c.deciphered_by_name,
                        int(c.secret_unlocked),
                        c.secret_unlocked_year,
                        json.dumps(sorted(c.secret_holder_settlement_ids)),
                        c.backfires_count,
                    )
                    for c in world.ancient_civilizations.values()
                ],
            )

            conn.executemany(
                """
                INSERT INTO cultures (
                    id, name, ethos, native_language, language_family, origin_race,
                    founded_year, extinct_year, parent_culture_ids_json, social_values_json,
                    legal_system, architecture_style, marriage_custom, funeral_tradition,
                    cultural_traditions_json, language_id, family_structure, clothing_style,
                    cuisine_style, art_style, music_style, social_hierarchy, divergence_cause,
                    is_hybrid, shifts_count, history_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        cu.id,
                        cu.name,
                        cu.ethos,
                        cu.native_language,
                        cu.language_family,
                        cu.origin_race,
                        cu.founded_year,
                        cu.extinct_year,
                        json.dumps(cu.parent_culture_ids),
                        json.dumps(cu.social_values),
                        cu.legal_system,
                        cu.architecture_style,
                        cu.marriage_custom,
                        cu.funeral_tradition,
                        json.dumps(cu.cultural_traditions),
                        cu.language_id,
                        cu.family_structure,
                        cu.clothing_style,
                        cu.cuisine_style,
                        cu.art_style,
                        cu.music_style,
                        cu.social_hierarchy,
                        cu.divergence_cause,
                        int(cu.is_hybrid),
                        cu.shifts_count,
                        json.dumps(cu.history),
                    )
                    for cu in world.cultures.values()
                ],
            )

            if world.languages:
                from simworld.languages import Language

                conn.executemany(
                    """
                    INSERT INTO languages (
                        id, name, family_name, parent_language_id, secondary_parent_id,
                        founded_year, extinct_year, evolution_stage, evolution_generation,
                        is_creole, phonology_json, grammar_json, naming_json,
                        lexicon_json, sound_shifts_json, loanwords_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            lg.id,
                            lg.name,
                            lg.family_name,
                            lg.parent_language_id,
                            lg.secondary_parent_id,
                            lg.founded_year,
                            lg.extinct_year,
                            lg.evolution_stage,
                            lg.evolution_generation,
                            int(lg.is_creole),
                            json.dumps(lg.phonology.to_dict()),
                            json.dumps(lg.grammar.to_dict()),
                            json.dumps(lg.naming.to_dict()),
                            json.dumps(lg.lexicon),
                            json.dumps(lg.sound_shifts),
                            json.dumps(lg.loanwords),
                        )
                        for lg in sorted(world.languages.values(), key=lambda x: getattr(x, "id", ""))
                        if isinstance(lg, Language)
                    ],
                )

            if canon_reg is not None:
                from simworld.canon import CanonRegistry

                if isinstance(canon_reg, CanonRegistry):
                    conn.executemany(
                        """
                        INSERT INTO canon_entities (
                            id, entity_type, name, immutable, summary, immutable_fields_json,
                            attributes_json, tags_json, era, source
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [
                            (
                                ent.id,
                                ent.entity_type.value,
                                ent.name,
                                int(ent.immutable),
                                ent.summary,
                                json.dumps(list(ent.immutable_fields)),
                                json.dumps(ent.attributes),
                                json.dumps(list(ent.tags)),
                                ent.era,
                                ent.source,
                            )
                            for ent in canon_reg.list_entities()
                        ],
                    )
                    conn.executemany(
                        """
                        INSERT INTO historical_anchors (
                            id, name, year, end_year, era, anchor_mode, event_type,
                            impact_score, summary, immutable_facts_json, locked_entity_ids_json,
                            allow_procedural_context, triggered, triggered_event_id
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [
                            (
                                anc.id,
                                anc.name,
                                anc.year,
                                anc.end_year,
                                anc.era,
                                anc.anchor_mode.value,
                                anc.event_type,
                                anc.impact_score,
                                anc.summary,
                                json.dumps(anc.immutable_facts),
                                json.dumps(list(anc.locked_entity_ids)),
                                int(anc.allow_procedural_context),
                                int(anc.triggered),
                                anc.triggered_event_id,
                            )
                            for anc in canon_reg.list_anchors()
                        ],
                    )

            prov_store = getattr(world, "provenance", None)
            if prov_store is not None:
                from simworld.generation.provenance import ProvenanceStore

                if isinstance(prov_store, ProvenanceStore):
                    conn.executemany(
                        """
                        INSERT INTO generation_provenance (
                            record_key, entity_type, entity_id, seed, master_seed,
                            generator_name, generator_version, worldgen_version,
                            template_id, canon_refs_json, parent_entities_json,
                            simulation_year, sequence, created_at_utc, metadata_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [
                            (
                                rec.record_key,
                                rec.entity_type,
                                rec.entity_id,
                                rec.seed,
                                rec.master_seed,
                                rec.generator_name,
                                rec.generator_version,
                                rec.worldgen_version,
                                rec.template_id,
                                json.dumps(list(rec.canon_refs)),
                                json.dumps(list(rec.parent_entities)),
                                rec.simulation_year,
                                rec.sequence,
                                rec.created_at_utc,
                                json.dumps(rec.metadata),
                            )
                            for rec in prov_store.all_records()
                        ],
                    )

            conn.executemany(
                """
                INSERT INTO quests (
                    id, quest_type, title, trigger_condition, x, y, target_id,
                    sponsor_settlement_id, min_tier, urgency, status, posted_year,
                    expires_year, claimed_by_party_id, failed_attempts, completed_year
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        q.id,
                        q.quest_type,
                        q.title,
                        q.trigger_condition,
                        q.x,
                        q.y,
                        str(q.target_id) if q.target_id is not None else None,
                        q.sponsor_settlement_id,
                        q.min_tier,
                        q.urgency,
                        q.status,
                        q.posted_year,
                        q.expires_year,
                        q.claimed_by_party_id,
                        q.failed_attempts,
                        q.completed_year,
                    )
                    for q in sorted(world.quests.values(), key=lambda x: x.id)
                ],
            )

            conn.executemany(
                """
                INSERT INTO adventuring_parties (
                    id, name, member_ids_json, home_settlement_id, x, y, target_x, target_y,
                    quest_type, quest_label, quest_id, quest_target_id, quest_tier,
                    founded_year, quests_completed, active, disbanded_year, outcome
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        p.id,
                        p.name,
                        json.dumps(p.member_ids),
                        p.home_settlement_id,
                        p.x,
                        p.y,
                        p.target_x,
                        p.target_y,
                        p.quest_type,
                        p.quest_label,
                        p.quest_id,
                        str(p.quest_target_id) if p.quest_target_id is not None else None,
                        p.quest_tier,
                        p.founded_year,
                        p.quests_completed,
                        int(p.active),
                        p.disbanded_year,
                        p.outcome,
                    )
                    for p in sorted(world.adventuring_parties.values(), key=lambda x: x.id)
                ],
            )

            conn.executemany(
                """
                INSERT INTO dead_magic_zones (
                    id, x, y, radius, created_year, expires_year, origin_name, active
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        d.id,
                        d.x,
                        d.y,
                        d.radius,
                        d.created_year,
                        d.expires_year,
                        d.origin_name,
                        int(d.active),
                    )
                    for d in sorted(world.dead_magic_zones.values(), key=lambda x: x.id)
                ],
            )

            conn.executemany(
                """
                INSERT INTO characters (
                    id, name, house, race, subrace_id, age, parent_id, second_parent_id,
                    spouse_id, children_ids_json, alive, birth_year,
                    death_year, death_cause, settlement_id, role,
                    is_dragon_tamer, traits_json, personality, skills_json,
                    occupation, education, goals_json, religion, reputation, hereditary_traits_json,
                    epithet, personality_traits_json, flaws_json, ambition_id, ambition_stage,
                    ambition_progress, ambition_status, ambition_history_json, completed_ambitions_json,
                    planar_mark, planar_patron_name
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        c.id,
                        c.name,
                        c.house,
                        c.race,
                        c.subrace_id,
                        c.age,
                        c.parent_id,
                        c.second_parent_id,
                        c.spouse_id,
                        json.dumps(c.children_ids),
                        int(c.alive),
                        c.birth_year,
                        c.death_year,
                        c.death_cause,
                        c.settlement_id,
                        c.role,
                        int(c.is_dragon_tamer),
                        json.dumps(c.traits),
                        c.personality,
                        json.dumps(c.skills),
                        c.occupation,
                        c.education,
                        json.dumps(c.goals),
                        c.religion,
                        round(c.reputation, 1),
                        json.dumps(c.hereditary_traits),
                        c.epithet,
                        json.dumps(c.personality_traits),
                        json.dumps(c.flaws),
                        c.ambition_id,
                        c.ambition_stage,
                        round(c.ambition_progress, 1),
                        c.ambition_status,
                        json.dumps(c.ambition_history),
                        json.dumps(c.completed_ambitions),
                        c.planar_mark,
                        c.planar_patron_name,
                    )
                    for c in world.characters.values()
                ],
            )

            conn.executemany(
                "INSERT INTO notables (id, renown, payload_json) VALUES (?, ?, ?)",
                [(n["id"], n["renown"], json.dumps(n)) for n in build_notables(world, result.events)],
            )

            if world.social_network:
                from simworld.characters import CharacterRelationship

                conn.executemany(
                    """
                    INSERT INTO character_relationships (
                        id, char_a_id, char_b_id, rel_type, strength, formed_year, reason, active
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            rel.id,
                            rel.char_a_id,
                            rel.char_b_id,
                            rel.rel_type.value,
                            rel.strength,
                            rel.formed_year,
                            rel.reason,
                            int(rel.active),
                        )
                        for rel in sorted(world.social_network.values(), key=lambda x: getattr(x, "id", 0))
                        if isinstance(rel, CharacterRelationship)
                    ],
                )

            conn.executemany(
                """
                INSERT INTO events (
                    id, year, event_type, impact_score, actor_ids_json, settlement_id,
                    summary, cause_event_id, root_event_id, cause_relation
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        e.id if e.id > 0 else idx,
                        e.year,
                        e.event_type,
                        e.impact_score,
                        json.dumps(e.actor_ids),
                        e.settlement_id,
                        e.summary,
                        e.cause_event_id,
                        e.root_event_id,
                        e.cause_relation,
                    )
                    for idx, e in enumerate(result.events, start=1)
                ],
            )

            conn.executemany(
                """
                INSERT INTO snapshots (
                    year, total_population, active_settlements, avg_tech_level,
                    dragonbond_houses, total_food, dragon_population, migration_year,
                    weave_stability, spellplague_active, active_parties_json,
                    active_quests_json, active_trade_routes_json, living_dungeons_json,
                    active_migrations_json, active_journeys_json, faction_relations_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        sn.year,
                        sn.total_population,
                        sn.active_settlements,
                        sn.avg_tech_level,
                        sn.dragonbond_houses,
                        sn.total_food,
                        sn.dragon_population,
                        int(sn.migration_year),
                        sn.weave_stability,
                        int(sn.spellplague_active),
                        json.dumps(sn.active_parties, separators=(",", ":")),
                        json.dumps(sn.active_quests, separators=(",", ":")),
                        json.dumps(sn.active_trade_routes, separators=(",", ":")),
                        json.dumps(sn.living_dungeons, separators=(",", ":")),
                        json.dumps(sn.active_migrations, separators=(",", ":")),
                        json.dumps(sn.active_journeys, separators=(",", ":")),
                        json.dumps(sn.faction_relations, separators=(",", ":")),
                    )
                    for sn in result.snapshots
                ],
            )

            conn.executemany(
                """
                INSERT INTO settlement_snapshots (
                    year, settlement_id, name, x, y, population, house, ruler_name,
                    tech_level, biome, is_danger_zone, dragon_shielded, status,
                    faction_name, has_archive, known_techs_count, race, subrace_id,
                    urban_tier, dominant_faith_id, arcane_level, culture_id, culture_name,
                    extra_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        ss.year,
                        ss.settlement_id,
                        ss.name,
                        ss.x,
                        ss.y,
                        ss.population,
                        ss.house,
                        ss.ruler_name,
                        ss.tech_level,
                        ss.biome,
                        int(ss.is_danger_zone),
                        int(ss.dragon_shielded),
                        ss.status,
                        ss.faction_name,
                        int(ss.has_archive),
                        ss.known_techs_count,
                        ss.race,
                        ss.subrace_id,
                        ss.urban_tier,
                        ss.dominant_faith_id,
                        ss.arcane_level,
                        ss.culture_id,
                        ss.culture_name,
                        json.dumps(_serialize_settlement_snapshot_extra(ss), separators=(",", ":")),
                    )
                    for ss in result.settlement_snapshots
                ],
            )
    finally:
        conn.close()

    exported_jsonl: Path | None = None
    if export_jsonl:
        exported_jsonl = (
            Path(jsonl_path)
            if jsonl_path is not None
            else db_file.with_name(f"{db_file.stem}_events.jsonl")
        )
        exported_jsonl.parent.mkdir(parents=True, exist_ok=True)
        with exported_jsonl.open("w", encoding="utf-8") as fh:
            for idx, e in enumerate(result.events, start=1):
                rec: dict[str, Any] = {
                    "id": e.id if e.id > 0 else idx,
                    "year": e.year,
                    "event_type": e.event_type,
                    "impact_score": e.impact_score,
                    "actor_ids": e.actor_ids,
                    "settlement_id": e.settlement_id,
                    "summary": e.summary,
                }
                if e.cause_event_id is not None:
                    rec["cause_event_id"] = e.cause_event_id
                    rec["root_event_id"] = e.root_event_id
                    rec["cause_relation"] = e.cause_relation
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

    return db_file, exported_jsonl


def load_run_meta(db_path: str | Path) -> dict[str, Any]:
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute("SELECT key, value FROM run_meta").fetchall()
        return {k: json.loads(v) for k, v in rows}
    finally:
        conn.close()


def load_events(
    db_path: str | Path,
    min_impact: int = 1,
    min_year: int | None = None,
    max_year: int | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        clauses = ["impact_score >= ?"]
        params: list[Any] = [min_impact]
        if min_year is not None:
            clauses.append("year >= ?")
            params.append(min_year)
        if max_year is not None:
            clauses.append("year <= ?")
            params.append(max_year)
        sql = f"SELECT * FROM events WHERE {' AND '.join(clauses)} ORDER BY year ASC, id ASC"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        rows = conn.execute(sql, params).fetchall()
        return [
            {
                "id": r["id"],
                "year": r["year"],
                "event_type": r["event_type"],
                "impact_score": r["impact_score"],
                "actor_ids": json.loads(r["actor_ids_json"]),
                "settlement_id": r["settlement_id"],
                "summary": r["summary"],
                "cause_event_id": r["cause_event_id"] if "cause_event_id" in r.keys() else None,
                "root_event_id": r["root_event_id"] if "root_event_id" in r.keys() else None,
                "cause_relation": r["cause_relation"] if "cause_relation" in r.keys() else None,
            }
            for r in rows
        ]
    finally:
        conn.close()


def load_snapshots(db_path: str | Path) -> list[dict[str, Any]]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT * FROM snapshots ORDER BY year ASC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def load_map_data(db_path: str | Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        regions = [dict(r) for r in conn.execute("SELECT * FROM regions ORDER BY id ASC").fetchall()]
        settlements = [
            dict(s)
            for s in conn.execute(
                """
                SELECT s.*, c.name AS ruler_name, c.house AS ruler_house
                FROM settlements s
                LEFT JOIN characters c ON s.ruler_id = c.id
                ORDER BY s.id ASC
                """
            ).fetchall()
        ]
        return regions, settlements
    finally:
        conn.close()


def load_artifacts(db_path: str | Path) -> list[dict[str, Any]]:
    """Load all Legendary Artifacts and their chronological Object Biographies from a simulation DB."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT a.*, s.name AS holder_settlement_name
            FROM artifacts a
            LEFT JOIN settlements s ON s.id = a.holder_settlement_id
            ORDER BY a.origin_year ASC, a.id ASC
            """
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["is_cursed"] = bool(d["is_cursed"])
            d["history"] = json.loads(d.pop("history_json"))
            d["properties"] = json.loads(d.pop("properties_json", "[]") or "[]")
            d["ownership_history"] = json.loads(d.pop("ownership_history_json", "[]") or "[]")
            out.append(d)
        return out
    finally:
        conn.close()


def load_languages(
    db_path: str | Path,
    *,
    family: str | None = None,
) -> list[dict[str, Any]]:
    """Load persisted living and extinct Languages (returns [] for older DBs)."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        has_tbl = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='languages'"
        ).fetchone()
        if not has_tbl:
            return []
        if family is not None:
            rows = conn.execute(
                """
                SELECT * FROM languages
                WHERE LOWER(family_name) = LOWER(?)
                ORDER BY (extinct_year IS NULL) DESC, evolution_generation DESC, founded_year ASC
                """,
                (family,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM languages
                ORDER BY (extinct_year IS NULL) DESC, is_creole DESC, evolution_generation DESC, founded_year ASC
                """
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["is_creole"] = bool(d["is_creole"])
            d["phonology"] = json.loads(d.pop("phonology_json"))
            d["grammar"] = json.loads(d.pop("grammar_json"))
            d["naming"] = json.loads(d.pop("naming_json"))
            d["lexicon"] = json.loads(d.pop("lexicon_json"))
            d["sound_shifts"] = json.loads(d.pop("sound_shifts_json"))
            d["loanwords"] = json.loads(d.pop("loanwords_json"))
            out.append(d)
        return out
    finally:
        conn.close()


def load_trade_routes(db_path: str | Path) -> list[dict[str, Any]]:
    """Load all Trade Routes with exporter/importer settlement names from a simulation DB."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT tr.*, e.name AS exporter_name, i.name AS importer_name
            FROM trade_routes tr
            LEFT JOIN settlements e ON e.id = tr.exporter_settlement_id
            LEFT JOIN settlements i ON i.id = tr.importer_settlement_id
            ORDER BY tr.established_year ASC, tr.id ASC
            """
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["smuggled"] = bool(d["smuggled"])
            out.append(d)
        return out
    finally:
        conn.close()


def load_dungeons(db_path: str | Path) -> list[dict[str, Any]]:
    """Load all persistent Living Dungeons and their excavation histories from a simulation DB."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT * FROM dungeons ORDER BY created_year ASC, id ASC"
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["sealed_threat_awakened"] = bool(d["sealed_threat_awakened"])
            d["buried_techs"] = json.loads(d.pop("buried_techs_json"))
            d["discoveries"] = json.loads(d.pop("discoveries_json"))
            out.append(d)
        return out
    finally:
        conn.close()


def load_pantheon(db_path: str | Path) -> list[dict[str, Any]]:
    """Load the 10-Domain Pantheon summary table from a simulation DB."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT * FROM pantheon ORDER BY worshiper_share DESC, id ASC"
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["schism_sects"] = json.loads(d.pop("schism_sects_json"))
            out.append(d)
        return out
    finally:
        conn.close()


def load_magic_ecosystem(db_path: str | Path) -> dict[str, list[dict[str, Any]]]:
    """Load Ley Lines, Arcane Orders, and Wild Magic Zones from a simulation DB."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        ley_lines = []
        for r in conn.execute("SELECT * FROM ley_lines ORDER BY id ASC").fetchall():
            d = dict(r)
            d["points"] = json.loads(d.pop("points_json"))
            ley_lines.append(d)
        orders = []
        for r in conn.execute("SELECT * FROM arcane_orders ORDER BY founded_year ASC").fetchall():
            d = dict(r)
            d["active"] = bool(d["active"])
            d["member_settlement_ids"] = json.loads(d.pop("member_settlement_ids_json"))
            orders.append(d)
        wmz = []
        for r in conn.execute("SELECT * FROM wild_magic_zones ORDER BY created_year ASC, id ASC").fetchall():
            d = dict(r)
            d["active"] = bool(d["active"])
            wmz.append(d)
        return {"ley_lines": ley_lines, "arcane_orders": orders, "wild_magic_zones": wmz}
    finally:
        conn.close()


def load_guilds(db_path: str | Path) -> list[dict[str, Any]]:
    """Load all independent Guilds, Organizations & Institutions with resolved chapter city names."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        city_names = {
            int(r["id"]): str(r["name"])
            for r in conn.execute("SELECT id, name FROM settlements").fetchall()
        }
        out: list[dict[str, Any]] = []
        for r in conn.execute("SELECT * FROM guilds ORDER BY active DESC, resources DESC, id ASC").fetchall():
            d = dict(r)
            d["active"] = bool(d["active"])
            t_ids = json.loads(d.pop("territory_settlement_ids_json"))
            d["territory_settlement_ids"] = t_ids
            d["territory_names"] = [city_names.get(int(sid), f"#{sid}") for sid in t_ids]
            d["allied_guild_ids"] = json.loads(d.pop("allied_guild_ids_json"))
            d["rival_guild_ids"] = json.loads(d.pop("rival_guild_ids_json"))
            d["historical_records"] = json.loads(d.pop("historical_records_json"))
            out.append(d)
        return out
    finally:
        conn.close()


def load_noble_houses(db_path: str | Path) -> list[dict[str, Any]]:
    """Load persisted Noble Houses sorted by prestige and marriage alliances."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT * FROM noble_houses
            ORDER BY prestige DESC, marriages_count DESC, founded_year ASC
            """
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["married_houses"] = json.loads(d.pop("married_houses_json"))
            d["rival_houses"] = json.loads(d.pop("rival_houses_json"))
            d["bloodline_traits"] = json.loads(d.pop("bloodline_traits_json", "[]") or "[]")
            out.append(d)
        return out
    finally:
        conn.close()


def load_character_relationships(
    db_path: str | Path,
    *,
    char_id: int | None = None,
    rel_type: str | None = None,
) -> list[dict[str, Any]]:
    """Load persisted interpersonal character relationships (returns [] for older DBs)."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        has_tbl = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='character_relationships'"
        ).fetchone()
        if not has_tbl:
            return []
        clauses: list[str] = []
        params: list[Any] = []
        if char_id is not None:
            clauses.append("(char_a_id = ? OR char_b_id = ?)")
            params.extend([char_id, char_id])
        if rel_type is not None:
            clauses.append("UPPER(rel_type) = UPPER(?)")
            params.append(rel_type)
        where_sql = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        rows = conn.execute(
            f"SELECT * FROM character_relationships{where_sql} ORDER BY active DESC, strength DESC, id ASC",
            params,
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["active"] = bool(d["active"])
            out.append(d)
        return out
    finally:
        conn.close()


def load_migration_waves(db_path: str | Path) -> list[dict[str, Any]]:
    """Load persisted Migration & Refugee waves sorted by migrants_count DESC, year DESC."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT * FROM migration_waves
            ORDER BY migrants_count DESC, year DESC
            """
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["accepted"] = bool(d["accepted"])
            d["cultural_exchange"] = bool(d["cultural_exchange"])
            out.append(d)
        return out
    finally:
        conn.close()


def load_ancient_civilizations(db_path: str | Path) -> list[dict[str, Any]]:
    """Load persisted pre-timeline Ancient Civilizations ordered by fall_year ASC."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT * FROM ancient_civilizations ORDER BY fall_year ASC, id ASC"
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["language_deciphered"] = bool(d["language_deciphered"])
            d["secret_unlocked"] = bool(d["secret_unlocked"])
            d["secret_holder_settlement_ids"] = json.loads(d.pop("secret_holder_settlement_ids_json"))
            out.append(d)
        return out
    finally:
        conn.close()


def load_cultures(db_path: str | Path) -> list[dict[str, Any]]:
    """Load persisted independent & hybridized Cultures (living first, hybrids highlighted)."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT * FROM cultures
            ORDER BY (extinct_year IS NULL) DESC, is_hybrid DESC, shifts_count DESC, founded_year ASC
            """
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["is_hybrid"] = bool(d["is_hybrid"])
            d["parent_culture_ids"] = json.loads(d.pop("parent_culture_ids_json"))
            d["social_values"] = json.loads(d.pop("social_values_json"))
            d["cultural_traditions"] = json.loads(d.pop("cultural_traditions_json"))
            d["history"] = json.loads(d.pop("history_json"))
            out.append(d)
        return out
    finally:
        conn.close()


def load_languages(
    db_path: str | Path,
    *,
    family: str | None = None,
) -> list[dict[str, Any]]:
    """Load persisted living and extinct Languages (returns [] for older DBs)."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        has_tbl = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='languages'"
        ).fetchone()
        if not has_tbl:
            return []
        if family is not None:
            rows = conn.execute(
                """
                SELECT * FROM languages
                WHERE LOWER(family_name) = LOWER(?)
                ORDER BY (extinct_year IS NULL) DESC, evolution_generation DESC, founded_year ASC
                """,
                (family,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM languages
                ORDER BY (extinct_year IS NULL) DESC, is_creole DESC, evolution_generation DESC, founded_year ASC
                """
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["is_creole"] = bool(d["is_creole"])
            d["phonology"] = json.loads(d.pop("phonology_json"))
            d["grammar"] = json.loads(d.pop("grammar_json"))
            d["naming"] = json.loads(d.pop("naming_json"))
            d["lexicon"] = json.loads(d.pop("lexicon_json"))
            d["sound_shifts"] = json.loads(d.pop("sound_shifts_json"))
            d["loanwords"] = json.loads(d.pop("loanwords_json"))
            out.append(d)
        return out
    finally:
        conn.close()


def load_quests(db_path: str | Path) -> list[dict[str, Any]]:
    """Load persisted Quest Board records ordered by posted_year DESC, id DESC."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT * FROM quests ORDER BY posted_year DESC, id DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def load_adventuring_parties(db_path: str | Path) -> list[dict[str, Any]]:
    """Load persisted Adventuring Parties ordered by quests_completed DESC, id ASC."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT * FROM adventuring_parties ORDER BY quests_completed DESC, id ASC"
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["active"] = bool(d["active"])
            d["member_ids"] = json.loads(d.pop("member_ids_json"))
            out.append(d)
        return out
    finally:
        conn.close()


def load_canon_entities(db_path: str | Path) -> list[dict[str, Any]]:
    """Load persisted Canon Entities ordered by entity_type, id (returns [] for older DBs)."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        has_tbl = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='canon_entities'"
        ).fetchone()
        if not has_tbl:
            return []
        rows = conn.execute(
            "SELECT * FROM canon_entities ORDER BY entity_type ASC, id ASC"
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["immutable"] = bool(d["immutable"])
            d["immutable_fields"] = json.loads(d.pop("immutable_fields_json"))
            d["attributes"] = json.loads(d.pop("attributes_json"))
            d["tags"] = json.loads(d.pop("tags_json"))
            out.append(d)
        return out
    finally:
        conn.close()


def load_historical_anchors(db_path: str | Path) -> list[dict[str, Any]]:
    """Load persisted Historical Anchors ordered by year, id (returns [] for older DBs)."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        has_tbl = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='historical_anchors'"
        ).fetchone()
        if not has_tbl:
            return []
        rows = conn.execute(
            "SELECT * FROM historical_anchors ORDER BY year ASC, id ASC"
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["allow_procedural_context"] = bool(d["allow_procedural_context"])
            d["triggered"] = bool(d["triggered"])
            d["immutable_facts"] = json.loads(d.pop("immutable_facts_json"))
            d["locked_entity_ids"] = json.loads(d.pop("locked_entity_ids_json"))
            out.append(d)
        return out
    finally:
        conn.close()


def load_canon_constraints(db_path: str | Path) -> dict[str, Any]:
    """Load persisted Canon Constraints dict from run_meta (returns {} for older DBs)."""
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(
            "SELECT value FROM run_meta WHERE key = 'canon_constraints'"
        ).fetchone()
        if not row:
            return {}
        return dict(json.loads(row[0]))
    finally:
        conn.close()


def load_provenance(
    db_path: str | Path,
    *,
    entity_type: str | None = None,
    generator_name: str | None = None,
) -> list[dict[str, Any]]:
    """Load persisted generation provenance records ordered by sequence ASC (safe on older DBs)."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        has_tbl = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='generation_provenance'"
        ).fetchone()
        if not has_tbl:
            return []
        clauses: list[str] = []
        params: list[Any] = []
        if entity_type is not None:
            clauses.append("entity_type = ?")
            params.append(entity_type)
        if generator_name is not None:
            clauses.append("generator_name = ?")
            params.append(generator_name)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = conn.execute(
            f"SELECT * FROM generation_provenance {where} ORDER BY sequence ASC, record_key ASC",
            params,
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["canon_refs"] = json.loads(d.pop("canon_refs_json"))
            d["parent_entities"] = json.loads(d.pop("parent_entities_json"))
            d["metadata"] = json.loads(d.pop("metadata_json"))
            out.append(d)
        return out
    finally:
        conn.close()


def load_worldgen_meta(db_path: str | Path) -> dict[str, Any]:
    """Load worldgen_version, worldgen_fingerprint, and generator_versions from run_meta."""
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            "SELECT key, value FROM run_meta WHERE key IN ('worldgen_version', 'worldgen_fingerprint', 'generator_versions', 'provenance_records')"
        ).fetchall()
        return {k: json.loads(v) for k, v in rows}
    finally:
        conn.close()


def load_geography_features(
    db_path: str | Path,
    *,
    feature_type: str | None = None,
) -> list[dict[str, Any]]:
    """Load persisted hydrology & canon geography features (returns [] for older DBs)."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        has_tbl = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='geography_features'"
        ).fetchone()
        if not has_tbl:
            return []
        if feature_type is not None:
            rows = conn.execute(
                "SELECT * FROM geography_features WHERE feature_type = ? ORDER BY feature_key ASC",
                (feature_type.upper(),),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM geography_features ORDER BY feature_type ASC, feature_key ASC"
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["summary"] = json.loads(d.pop("summary_json"))
            out.append(d)
        return out
    finally:
        conn.close()


def load_geography_summary(db_path: str | Path) -> dict[str, Any]:
    """Load enriched biome_grid geography metadata from run_meta."""
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute("SELECT value FROM run_meta WHERE key = 'biome_grid'").fetchone()
        if not row:
            return {}
        data = json.loads(row[0])
        return dict(data) if isinstance(data, dict) else {}
    finally:
        conn.close()


def load_species_catalog(
    db_path: str | Path,
    *,
    category: str | None = None,
    trophic_role: str | None = None,
) -> list[dict[str, Any]]:
    """Load persisted species_catalog rows (returns [] for older DBs)."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        has_tbl = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='species_catalog'"
        ).fetchone()
        if not has_tbl:
            return []
        clauses: list[str] = []
        params: list[Any] = []
        if category is not None:
            clauses.append("category = ?")
            params.append(category.upper())
        if trophic_role is not None:
            clauses.append("trophic_role = ?")
            params.append(trophic_role.upper())
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = conn.execute(
            f"SELECT * FROM species_catalog {where} ORDER BY category ASC, trophic_role ASC, name ASC",
            params,
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["canonical"] = bool(d["canonical"])
            d["mobile"] = bool(d["mobile"])
            d["extinct"] = bool(d["extinct"])
            d["habitat"] = json.loads(d.pop("habitat_json"))
            d["food_web"] = json.loads(d.pop("food_web_json"))
            out.append(d)
        return out
    finally:
        conn.close()


def load_eco_zones(
    db_path: str | Path,
    *,
    biome: str | None = None,
) -> list[dict[str, Any]]:
    """Load persisted EcoZone ecological states (returns [] for older DBs)."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        has_tbl = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='eco_zones'"
        ).fetchone()
        if not has_tbl:
            return []
        if biome is not None:
            rows = conn.execute(
                "SELECT * FROM eco_zones WHERE biome = ? ORDER BY id ASC",
                (biome.upper(),),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM eco_zones ORDER BY biome ASC, id ASC").fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["species_populations"] = json.loads(d.pop("species_populations_json"))
            d["apex_populations"] = json.loads(d.pop("apex_populations_json"))
            out.append(d)
        return out
    finally:
        conn.close()


def load_urban_districts(
    db_path: str | Path,
    *,
    settlement_id: int | None = None,
) -> list[dict[str, Any]]:
    """Load persisted UrbanDistrict rows from a simulation DB (returns [] for older DBs)."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        has_tbl = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='urban_districts'"
        ).fetchone()
        if not has_tbl:
            return []
        if settlement_id is not None:
            rows = conn.execute(
                "SELECT * FROM urban_districts WHERE settlement_id = ? ORDER BY population_share DESC, district_id ASC",
                (settlement_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM urban_districts ORDER BY settlement_id ASC, population_share DESC, district_id ASC"
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["buildings"] = json.loads(d.pop("buildings_json"))
            d["damaged"] = bool(d["damaged"])
            out.append(d)
        return out
    finally:
        conn.close()


def load_civilization_validations(db_path: str | Path) -> list[dict[str, Any]]:
    """Load persisted CivilizationValidator issues from a simulation DB."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        has_tbl = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='civilization_validations'"
        ).fetchone()
        if not has_tbl:
            return []
        rows = conn.execute("SELECT * FROM civilization_validations ORDER BY id ASC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def load_civilizations_summary(
    db_path: str | Path,
    *,
    tier: str | None = None,
    specialization: str | None = None,
) -> dict[str, Any]:
    """Load living & historical polities, settlement identities, urban districts, and validation issues."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        fac_rows = conn.execute("SELECT * FROM factions ORDER BY alive DESC, id ASC").fetchall()
        factions: list[dict[str, Any]] = []
        for r in fac_rows:
            d = dict(r)
            d["alive"] = bool(d["alive"])
            d["civilization_valid"] = bool(d.get("civilization_valid", 1))
            if tier is not None and d["tier"].lower() != tier.lower():
                continue
            factions.append(d)

        st_rows = conn.execute("SELECT * FROM settlements ORDER BY alive DESC, population DESC, id ASC").fetchall()
        settlements: list[dict[str, Any]] = []
        for r in st_rows:
            d = dict(r)
            d["alive"] = bool(d["alive"])
            d["buildings"] = json.loads(d.pop("buildings_json"))
            d["placement_scores"] = json.loads(d.pop("placement_scores_json", "{}") or "{}")
            if specialization is not None and str(d.get("specialization", "")).upper() != specialization.upper():
                continue
            settlements.append(d)

        districts = load_urban_districts(db_path)
        validations = load_civilization_validations(db_path)
        return {
            "factions": factions,
            "settlements": settlements,
            "urban_districts": districts,
            "validations": validations,
        }
    finally:
        conn.close()


def load_political_profiles(
    db_path: str | Path,
    *,
    gov_form: str | None = None,
) -> list[dict[str, Any]]:
    """Load persisted Phase 8 PoliticalProfile rows (returns [] for older DBs)."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        has_tbl = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='political_profiles'"
        ).fetchone()
        if not has_tbl:
            return []
        if gov_form is not None:
            rows = conn.execute(
                "SELECT * FROM political_profiles WHERE UPPER(government_form) = UPPER(?) ORDER BY faction_id ASC",
                (gov_form,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM political_profiles ORDER BY faction_id ASC").fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["valid"] = bool(d["valid"])
            d["law_code"] = json.loads(d.pop("law_code_json"))
            d["military"] = json.loads(d.pop("military_json"))
            d["economy"] = json.loads(d.pop("economy_json"))
            out.append(d)
        return out
    finally:
        conn.close()


def load_political_institutions(
    db_path: str | Path,
    *,
    faction_id: int | None = None,
) -> list[dict[str, Any]]:
    """Load persisted Phase 8 PoliticalInstitution rows."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        has_tbl = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='political_institutions'"
        ).fetchone()
        if not has_tbl:
            return []
        if faction_id is not None:
            rows = conn.execute(
                "SELECT * FROM political_institutions WHERE faction_id = ? ORDER BY influence DESC, institution_id ASC",
                (faction_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM political_institutions ORDER BY faction_id ASC, influence DESC"
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def load_political_validations(db_path: str | Path) -> list[dict[str, Any]]:
    """Load persisted Phase 8 PoliticalValidator issues."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        has_tbl = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='political_validations'"
        ).fetchone()
        if not has_tbl:
            return []
        rows = conn.execute("SELECT * FROM political_validations ORDER BY id ASC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def load_religious_institutions(
    db_path: str | Path,
    *,
    deity_id: str | None = None,
) -> list[dict[str, Any]]:
    """Load persisted Phase 9 ReligiousInstitution rows."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='religious_institutions'").fetchone():
            return []
        if deity_id is not None:
            rows = conn.execute(
                "SELECT * FROM religious_institutions WHERE UPPER(deity_id) = UPPER(?) ORDER BY active DESC, prestige DESC, id ASC",
                (deity_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM religious_institutions ORDER BY active DESC, prestige DESC, id ASC"
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["active"] = bool(d["active"])
            out.append(d)
        return out
    finally:
        conn.close()


def load_regional_practices(
    db_path: str | Path,
    *,
    deity_id: str | None = None,
) -> list[dict[str, Any]]:
    """Load persisted Phase 9 RegionalPractice rows."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='regional_practices'").fetchone():
            return []
        if deity_id is not None:
            rows = conn.execute(
                "SELECT * FROM regional_practices WHERE UPPER(deity_id) = UPPER(?) ORDER BY region_id ASC, deity_id ASC",
                (deity_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM regional_practices ORDER BY deity_id ASC, region_id ASC"
            ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def load_doctrine_variations(
    db_path: str | Path,
    *,
    deity_id: str | None = None,
) -> list[dict[str, Any]]:
    """Load persisted Phase 9 DoctrineVariation rows."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='doctrine_variations'").fetchone():
            return []
        if deity_id is not None:
            rows = conn.execute(
                "SELECT * FROM doctrine_variations WHERE UPPER(deity_id) = UPPER(?) ORDER BY id ASC",
                (deity_id,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM doctrine_variations ORDER BY deity_id ASC, id ASC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["adherent_settlement_ids"] = json.loads(d.pop("adherent_settlement_ids_json"))
            d["canon_validated"] = bool(d["canon_validated"])
            d["active"] = bool(d["active"])
            out.append(d)
        return out
    finally:
        conn.close()


def load_arcane_institutions(
    db_path: str | Path,
    *,
    school: str | None = None,
) -> list[dict[str, Any]]:
    """Load persisted Phase 9 ArcaneInstitution rows."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='arcane_institutions'").fetchone():
            return []
        if school is not None:
            rows = conn.execute(
                "SELECT * FROM arcane_institutions WHERE LOWER(school) = LOWER(?) ORDER BY active DESC, prestige DESC, id ASC",
                (school,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM arcane_institutions ORDER BY active DESC, prestige DESC, id ASC"
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["active"] = bool(d["active"])
            out.append(d)
        return out
    finally:
        conn.close()


def load_magical_discoveries(
    db_path: str | Path,
    *,
    school: str | None = None,
    category: str | None = None,
) -> list[dict[str, Any]]:
    """Load persisted Phase 9 MagicalDiscovery rows."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='magical_discoveries'").fetchone():
            return []
        clauses = []
        params: list[Any] = []
        if school is not None:
            clauses.append("LOWER(school) = LOWER(?)")
            params.append(school)
        if category is not None:
            clauses.append("UPPER(category) = UPPER(?)")
            params.append(category)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = conn.execute(
            f"SELECT * FROM magical_discoveries{where} ORDER BY discovered_year ASC, id ASC",
            params,
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["is_forbidden"] = bool(d["is_forbidden"])
            d["canon_validated"] = bool(d["canon_validated"])
            d["backlash_triggered"] = bool(d["backlash_triggered"])
            out.append(d)
        return out
    finally:
        conn.close()


def load_ancient_settlements(
    db_path: str | Path,
    *,
    ancient_civ_id: str | None = None,
) -> list[dict[str, Any]]:
    """Load persisted Phase 10 AncientSettlement rows."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ancient_settlements'").fetchone():
            return []
        if ancient_civ_id is not None:
            rows = conn.execute(
                "SELECT * FROM ancient_settlements WHERE ancient_civ_id = ? ORDER BY founded_year ASC, id ASC",
                (ancient_civ_id,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM ancient_settlements ORDER BY ancient_civ_id ASC, id ASC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def load_ancient_civilization_profiles(db_path: str | Path) -> list[dict[str, Any]]:
    """Load persisted Phase 10 7-pillar AncientCivilization profiles."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ancient_civilization_profiles'").fetchone():
            return []
        rows = conn.execute("SELECT * FROM ancient_civilization_profiles ORDER BY ancient_civ_id ASC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["ancient_settlement_ids"] = json.loads(d.pop("ancient_settlement_ids_json"))
            d["ruin_ids"] = json.loads(d.pop("ruin_ids_json"))
            d["artifact_ids"] = json.loads(d.pop("artifact_ids_json"))
            out.append(d)
        return out
    finally:
        conn.close()


def load_historical_consequences(
    db_path: str | Path,
    *,
    category: str | None = None,
) -> list[dict[str, Any]]:
    """Load persisted Phase 11 HistoricalConsequence rows."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='historical_consequences'").fetchone():
            return []
        if category is not None:
            rows = conn.execute(
                "SELECT * FROM historical_consequences WHERE UPPER(category) = UPPER(?) ORDER BY year ASC, id ASC",
                (category,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM historical_consequences ORDER BY year ASC, id ASC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["dependency_snapshot"] = json.loads(d.pop("dependency_snapshot_json"))
            out.append(d)
        return out
    finally:
        conn.close()


def load_historical_memories(
    db_path: str | Path,
    *,
    kind: str | None = None,
) -> list[dict[str, Any]]:
    """Load persisted Phase 11 HistoricalMemoryRecord rows."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='historical_memories'").fetchone():
            return []
        if kind is not None:
            rows = conn.execute(
                "SELECT * FROM historical_memories WHERE UPPER(kind) = UPPER(?) ORDER BY recorded_year ASC, id ASC",
                (kind,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM historical_memories ORDER BY recorded_year ASC, id ASC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["distorted"] = bool(d["distorted"])
            out.append(d)
        return out
    finally:
        conn.close()


def load_historical_validations(db_path: str | Path) -> list[dict[str, Any]]:
    """Load persisted Phase 11 HistoricalConsistencyValidator issues."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='historical_validations'").fetchone():
            return []
        rows = conn.execute("SELECT * FROM historical_validations ORDER BY id ASC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def export_web_json(result: SimulationResult, json_path: str | Path) -> Path:
    """Export a unified JSON bundle directly consumable by the web History Visualizer."""
    from simworld.extractor import extract_dynamic_ages_from_events
    from simworld.notables import build_notables
    from simworld.overview import (
        serialize_ancient_civilizations,
        serialize_ancient_settlements,
        serialize_arcane_orders,
        serialize_artifacts,
        serialize_cultures,
        serialize_factions,
        serialize_guilds,
        serialize_historical_consequences,
        serialize_historical_memories,
        serialize_hunter_orders,
        serialize_institutions,
        serialize_languages,
        serialize_lycan_packs,
        serialize_magical_discoveries,
        serialize_map_landmarks,
        serialize_noble_houses,
        serialize_pantheon,
        serialize_celestial_hosts,
        serialize_great_wonders,
        serialize_infernal_pacts,
        serialize_mercenary_companies,
        serialize_multilateral_treaties,
        serialize_pirate_havens,
        serialize_planar_lords,
        serialize_soul_contracts,
        serialize_terrain_scars,
        serialize_urban_districts,
        serialize_vampire_covens,
        serialize_wars,
        serialize_world_councils,
    )

    out = Path(json_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    world = result.world
    dynamic_ages = extract_dynamic_ages_from_events(result.events, result.years_simulated)

    by_year: dict[int, list[dict[str, Any]]] = {}
    for ss in result.settlement_snapshots:
        by_year.setdefault(ss.year, []).append(
            {
                "id": ss.settlement_id,
                "name": ss.name,
                "x": ss.x,
                "y": ss.y,
                "population": ss.population,
                "house": ss.house,
                "ruler": ss.ruler_name,
                "rulerId": ss.ruler_id,
                "tech": ss.tech_level,
                "biome": ss.biome,
                "danger": ss.is_danger_zone,
                "shielded": ss.dragon_shielded,
                "status": ss.status,
                "faction": ss.faction_name,
                "hasArchive": ss.has_archive,
                "knownTechsCount": ss.known_techs_count,
                "race": ss.race,
                "subrace": ss.subrace_id,
                "isLichRuled": ss.is_lich_ruled,
                "undeadRatio": ss.undead_ratio,
                "shadowCells": ss.shadow_cells,
                "rulerClass": ss.ruler_class,
                "rulerLevel": ss.ruler_level,
                "artifacts": ss.artifacts,
                "tradeImports": ss.trade_imports,
                "tradeExports": ss.trade_exports,
                "tradeShockYears": ss.trade_shock_years,
                "tradeUnrest": ss.trade_unrest,
                "dominantFaithId": ss.dominant_faith_id,
                "faithSect": ss.faith_sect,
                "faithDevotion": ss.faith_devotion,
                "isApocalypticCult": ss.is_apocalyptic_cult,
                "apocalypticCultName": ss.apocalyptic_cult_name,
                "arcaneLevel": ss.arcane_level,
                "leyFlux": ss.ley_flux,
                "academyName": ss.academy_name,
                "arcaneOrderName": ss.arcane_order_name,
                "hasMythal": ss.has_mythal,
                "mythalName": ss.mythal_name,
                "guilds": ss.guilds,
                "urbanTier": ss.urban_tier,
                "buildings": ss.buildings,
                "regentName": ss.regent_name,
                "regentHouse": ss.regent_house,
                "marriedHouses": ss.married_houses,
                "rivalHouses": ss.rival_houses,
                "claimsCount": ss.claims_count,
                "diaspora": ss.diaspora,
                "culturalDiversity": ss.cultural_diversity,
                "refugeeStrainYears": ss.refugee_strain_years,
                "ancientSecrets": ss.ancient_secrets,
                "decipheredLanguages": ss.deciphered_languages,
                "civicTraditions": ss.civic_traditions,
                "lastFestival": ss.last_festival,
                "cultureId": ss.culture_id,
                "cultureName": ss.culture_name,
                "rulerEpithet": ss.ruler_epithet,
                "rulerPersonalityTraits": list(ss.ruler_personality_traits),
                "rulerAmbition": ss.ruler_ambition,
                "rulerAmbitionProgress": ss.ruler_ambition_progress,
                "rulerFlaws": list(ss.ruler_flaws),
                "hasInfernalPact": ss.has_infernal_pact,
                "divineTyranny": ss.divine_tyranny,
                "divineTyrannyLord": ss.divine_tyranny_lord,
                "angelicSanctuary": ss.angelic_sanctuary,
                "rulerPlanarMark": ss.ruler_planar_mark,
                "rulerPlanarPatron": ss.ruler_planar_patron,
                "isPirateRepublic": ss.is_pirate_republic,
                "isMercenaryPrincipality": ss.is_mercenary_principality,
                "pirateThreat": ss.pirate_threat,
                "hiredMercenaryName": ss.hired_mercenary_name,
                "wonderName": ss.wonder_name,
                "wonderArchetype": ss.wonder_archetype,
                "wonderStatus": ss.wonder_status,
                "wonderProgress": ss.wonder_progress,
                "activeTreatiesCount": ss.active_treaties_count,
                "isRogueState": ss.is_rogue_state,
                "hostedCouncilName": ss.hosted_council_name,
                "isNightCourt": ss.is_night_court,
                "lycanOutbreak": ss.lycan_outbreak,
                "isLycanHold": ss.is_lycan_hold,
                "hunterOrderName": ss.hunter_order_name,
                "rulerAffliction": ss.ruler_affliction,
                "rulerAfflictionHidden": ss.ruler_affliction_hidden,
            }
        )

    payload = {
        "metadata": {
            "width": world.map_width,
            "height": world.map_height,
            "seed": world.seed,
            "years": result.years_simulated,
            "outcome": result.outcome,
            "dangerCorridorX": world.danger_corridor_x,
            "everBondedHouses": sorted(world.ever_bonded_houses),
            "biomeGrid": world.world_map.to_compact_dict() if world.world_map is not None else None,
            "rifts": [
                {
                    "id": r.id,
                    "x": r.x,
                    "y": r.y,
                    "openedYear": r.opened_year,
                    "closedYear": r.closed_year,
                    "lordName": getattr(r, "lord_name", None),
                }
                for r in world.abyssal_rifts.values()
            ],
            "deadMagicZones": [
                {
                    "id": d.id,
                    "x": d.x,
                    "y": d.y,
                    "radius": d.radius,
                    "createdYear": d.created_year,
                    "expiresYear": d.expires_year,
                    "originName": d.origin_name,
                }
                for d in world.dead_magic_zones.values()
            ],
            "artifacts": serialize_artifacts(world),
            "pantheon": serialize_pantheon(world),
            "leyLines": [
                {
                    "id": ll.id,
                    "name": ll.name,
                    "points": ll.points,
                    "power": ll.power,
                }
                for ll in world.ley_lines
            ],
            "leyNexuses": [
                {"x": nx, "y": ny, "name": nname}
                for nx, ny, nname in world.ley_nexuses
            ],
            "wildMagicZones": [
                {
                    "id": z.id,
                    "x": z.x,
                    "y": z.y,
                    "radius": z.radius,
                    "createdYear": z.created_year,
                    "expiresYear": z.expires_year,
                    "originName": z.origin_name,
                    "surgesCount": z.surges_count,
                }
                for z in sorted(world.wild_magic_zones.values(), key=lambda x: x.id)
            ],
            "arcaneOrders": serialize_arcane_orders(world),
            "guilds": serialize_guilds(world),
            "notables": build_notables(world, result.events),
            "factions": serialize_factions(world),
            "wars": serialize_wars(world),
            "nobleHouses": serialize_noble_houses(world),
            "ancientCivilizations": serialize_ancient_civilizations(world),
            "ancientSettlements": serialize_ancient_settlements(world),
            "institutions": serialize_institutions(world),
            "discoveries": serialize_magical_discoveries(world),
            "memories": serialize_historical_memories(world),
            "consequences": serialize_historical_consequences(world),
            "urbanDistricts": serialize_urban_districts(world),
            "planarLords": serialize_planar_lords(world),
            "soulContracts": serialize_soul_contracts(world),
            "celestialHosts": serialize_celestial_hosts(world),
            "infernalPacts": serialize_infernal_pacts(world),
            "pirateHavens": serialize_pirate_havens(world),
            "mercenaryCompanies": serialize_mercenary_companies(world),
            "greatWonders": serialize_great_wonders(world),
            "worldCouncils": serialize_world_councils(world),
            "multilateralTreaties": serialize_multilateral_treaties(world),
            "vampireCovens": serialize_vampire_covens(world),
            "lycanPacks": serialize_lycan_packs(world),
            "hunterOrders": serialize_hunter_orders(world),
            "terrainScars": serialize_terrain_scars(world),
            "mapLandmarks": serialize_map_landmarks(world),
            "cultures": serialize_cultures(world),
            "languages": serialize_languages(world),
            "socialNetwork": {
                "totalRelationships": len(world.social_network),
                "activeRelationships": sum(
                    1 for r in world.social_network.values() if getattr(r, "active", False)
                ),
                "familyConsistencyValid": bool(result.stats.get("family_consistency_valid", True)),
                "cadetBranchesCount": int(result.stats.get("cadet_branches_count", 0)),
                "relationships": [
                    rel.to_dict()
                    for rel in sorted(world.social_network.values(), key=lambda x: getattr(x, "id", 0))
                    if hasattr(rel, "to_dict") and getattr(rel, "active", False)
                ][:120],
            },
            "politics": {
                "governmentFormCounts": result.stats.get("government_form_counts", {}),
                "institutionsTotal": int(result.stats.get("political_institutions_total", 0)),
                "validationValid": bool(result.stats.get("political_validation_valid", True)),
                "livingProfiles": [
                    f.political_profile.to_dict()
                    for f in sorted(world.living_factions(), key=lambda fc: fc.id)
                    if hasattr(f.political_profile, "to_dict")
                ],
            },
            "ages": dynamic_ages,
            "canon": (
                {
                    "entitiesCount": len(world.canon_registry.entities),
                    "constraints": world.canon_registry.constraints.to_dict(),
                    "anchors": [a.to_dict() for a in world.canon_registry.list_anchors()],
                }
                if getattr(world, "canon_registry", None) is not None
                and hasattr(world.canon_registry, "list_anchors")
                else None
            ),
            "provenance": (
                {
                    "recordsCount": len(world.provenance.records),
                    "worldgenVersion": result.stats.get("worldgen_version"),
                    "worldgenFingerprint": result.stats.get("worldgen_fingerprint"),
                    "generatorVersions": (
                        dict(sorted(world.seed_manager.generator_versions.items()))
                        if getattr(world, "seed_manager", None) is not None
                        and hasattr(world.seed_manager, "generator_versions")
                        else {}
                    ),
                }
                if getattr(world, "provenance", None) is not None
                and hasattr(world.provenance, "records")
                else None
            ),
            "ecology": {
                "ecoZonesCount": len(world.eco_zones),
                "extinctSpecies": sorted(world.extinct_species),
                "avgCanopyCover": (
                    round(sum(z.canopy_cover for z in world.eco_zones.values()) / len(world.eco_zones), 1)
                    if world.eco_zones
                    else 0.0
                ),
                "avgEcologicalStress": (
                    round(sum(z.ecological_stress for z in world.eco_zones.values()) / len(world.eco_zones), 1)
                    if world.eco_zones
                    else 0.0
                ),
                "speciesCatalogCount": int(result.stats.get("species_catalog_count", 0)),
            },
            "civilizations": {
                "polityCounts": result.stats.get("civilization_polity_counts", {}),
                "specializations": result.stats.get("civilization_specializations", {}),
                "totalUrbanDistricts": int(result.stats.get("total_urban_districts", 0)),
                "validationValid": bool(result.stats.get("civilization_validation_valid", True)),
                "livingSettlementIdentities": [
                    {
                        "id": s.id,
                        "name": s.name,
                        "population": s.population,
                        "urbanTier": s.urban_tier,
                        "specialization": s.specialization,
                        "economyType": s.economy_type,
                        "governmentType": s.government_type,
                        "architectureStyle": s.architecture_style,
                        "layoutPattern": s.urban_layout_pattern,
                        "placementScores": s.placement_scores,
                        "districts": [
                            {
                                "id": d.id,
                                "name": d.name,
                                "type": d.district_type,
                                "buildings": d.buildings,
                                "share": d.population_share,
                                "damaged": d.damaged,
                            }
                            for d in s.urban_districts
                        ],
                    }
                    for s in sorted(world.living_settlements(), key=lambda st: st.id)
                ],
                "livingPolities": [
                    {
                        "id": f.id,
                        "name": f.name,
                        "tier": f.tier.value,
                        "governmentType": f.government_type,
                        "race": f.race,
                        "valid": f.civilization_valid,
                    }
                    for f in sorted(world.factions.values(), key=lambda fc: fc.id)
                    if f.alive and not f.is_planar
                ],
            },
            "religion": {
                "institutions": [
                    ri.to_dict() for ri in sorted(world.religious_institutions.values(), key=lambda x: x.id)
                ],
                "regionalPractices": [
                    rp.to_dict() for rp in sorted(world.regional_practices.values(), key=lambda x: x.id)
                ],
                "doctrines": [
                    dv.to_dict() for dv in sorted(world.doctrine_variations.values(), key=lambda x: x.id)
                ],
                "canonValid": bool(result.stats.get("religion_canon_valid", True)),
            },
            "arcane": {
                "institutions": [
                    ai.to_dict() for ai in sorted(world.arcane_institutions.values(), key=lambda x: x.id)
                ],
                "discoveries": [
                    md.to_dict() for md in sorted(world.magical_discoveries.values(), key=lambda x: x.id)
                ],
                "magicLawValid": bool(result.stats.get("magic_law_valid", True)),
            },
            "ancientHistory": {
                "civilizations": [
                    {
                        "id": c.id,
                        "name": c.name,
                        "canonAnchorId": c.canon_anchor_id,
                        "profile": c.profile,
                        "ancientSettlementIds": c.ancient_settlement_ids,
                        "ruinIds": c.ruin_ids,
                        "artifactIds": c.artifact_ids,
                    }
                    for c in sorted(world.ancient_civilizations.values(), key=lambda x: x.id)
                ],
                "ancientSettlements": [
                    aset.to_dict() for aset in sorted(world.ancient_settlements.values(), key=lambda x: x.id)
                ],
                "ruinTypeCounts": {
                    rt: sum(1 for d in world.dungeons.values() if d.ruin_type == rt)
                    for rt in sorted({d.ruin_type for d in world.dungeons.values()})
                },
                "provenanceValid": bool(result.stats.get("ancient_provenance_valid", True)),
            },
            "emergentHistory": {
                "consequences": [
                    hc.to_dict() for hc in sorted(world.historical_consequences.values(), key=lambda x: x.id)
                ],
                "memories": [
                    hm.to_dict() for hm in sorted(world.historical_memories.values(), key=lambda x: x.id)
                ],
                "consistencyValid": bool(result.stats.get("historical_consistency_valid", True)),
                "consistencyIssuesCount": int(result.stats.get("historical_consistency_issues_count", 0)),
            },
            "stats": result.stats,
        },
        "regions": [
            {
                "id": r.id,
                "name": r.name,
                "biome": r.biome.value,
                "x": r.x,
                "y": r.y,
                "isDangerZone": r.is_danger_zone,
            }
            for r in world.regions.values()
        ],
        "snapshots": [
            {
                "year": sn.year,
                "totalPopulation": sn.total_population,
                "activeSettlements": sn.active_settlements,
                "avgTechLevel": sn.avg_tech_level,
                "dragonbondHouses": sn.dragonbond_houses,
                "dragonPopulation": sn.dragon_population,
                "weaveStability": sn.weave_stability,
                "spellplagueActive": sn.spellplague_active,
                "migrationYear": sn.migration_year,
                "activeParties": sn.active_parties,
                "activeQuests": sn.active_quests,
                "activeTradeRoutes": sn.active_trade_routes,
                "livingDungeons": sn.living_dungeons,
                "activeMigrations": sn.active_migrations,
                "activeJourneys": sn.active_journeys,
                "factionRelations": sn.faction_relations,
                "settlements": by_year.get(sn.year, []),
            }
            for sn in result.snapshots
        ],
        "events": [
            {
                "id": e.id if e.id > 0 else idx,
                "year": e.year,
                "event_type": e.event_type,
                "impact_score": e.impact_score,
                "actor_ids": e.actor_ids,
                "settlement_id": e.settlement_id,
                "summary": e.summary,
                **(
                    {
                        "causeEventId": e.cause_event_id,
                        "rootEventId": e.root_event_id,
                        "causeRelation": e.cause_relation,
                    }
                    if e.cause_event_id is not None
                    else {}
                ),
            }
            for idx, e in enumerate(result.events, start=1)
        ],
    }
    out.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    return out

