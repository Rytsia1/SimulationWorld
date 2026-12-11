"""Core data models for the headless history simulator (with Factions, Diplomacy, Wars & Archives)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Biome(str, Enum):
    OCEAN = "OCEAN"
    PLAINS = "PLAINS"
    FOREST = "FOREST"
    VOLCANIC = "VOLCANIC"
    TUNDRA = "TUNDRA"
    COASTAL = "COASTAL"
    UNDERGROUND = "UNDERGROUND"
    CORRUPTED_WASTELAND = "CORRUPTED_WASTELAND"


class DiplomacyStatus(str, Enum):
    NEUTRAL = "NEUTRAL"
    ALLIED = "ALLIED"
    AT_WAR = "AT_WAR"
    TRUCE = "TRUCE"
    VASSAL = "VASSAL"


class FactionTier(str, Enum):
    CITY_STATE = "City-State"
    TRIBAL_CONFEDERATION = "Tribal Confederation"
    MERCHANT_REPUBLIC = "Merchant Republic"
    KINGDOM = "Kingdom"
    EMPIRE = "Empire"


TRAIT_NAMES: tuple[str, ...] = (
    "courage",
    "cunning",
    "ambition",
    "caution",
    "empathy",
    "curiosity",
    "animal_affinity",
)


@dataclass(slots=True)
class Region:
    """A discoverable geographic site on the 100x100 fantasy continent."""

    id: int
    name: str
    biome: Biome
    x: float
    y: float
    is_danger_zone: bool
    fertility: float
    relic_richness: float
    carrying_capacity: int
    discovered: bool = False
    settled_by: int | None = None
    buried_techs: set[str] = field(default_factory=set)
    landform: str = "PLAIN"
    sub_biome: str = "Rolling Grasslands"
    elevation: float = 0.35
    temperature: float = 15.0
    rainfall: float = 0.5
    humidity: float = 0.5
    has_river: bool = False
    resources: dict[str, float] = field(default_factory=dict)
    canon_feature_id: str | None = None


@dataclass(slots=True)
class GlobalThreat:
    """Periodic continent-wide threat tracked on World."""

    name: str
    interval_years: int
    next_trigger_year: int
    severity: float
    description: str


@dataclass(slots=True)
class Character:
    """Tracked notable individual (founder, ruler, heir, explorer)."""

    id: int
    name: str
    house: str
    age: int
    parent_id: int | None
    alive: bool
    traits: dict[str, float]
    birth_year: int
    race: str = "Human"
    subrace_id: str = "human"
    settlement_id: int | None = None
    role: str = "RULER"
    dnd_class: str = "Fighter"
    level: int = 3
    death_year: int | None = None
    death_cause: str | None = None
    is_dragon_tamer: bool = False
    is_chosen: bool = False
    chosen_year: int | None = None
    chosen_generations: int = 0
    is_lich: bool = False
    lich_year: int | None = None
    phylactery_settlement_id: int | None = None
    reformed_count: int = 0
    children_count: int = 0
    # Phase 7: Full Character Profile, Family Tree & Hereditary Bloodline Traits
    personality: str = "Balanced"
    skills: dict[str, int] = field(default_factory=dict)
    occupation: str = "Noble"
    education: str = "Court Tutelage"
    goals: list[str] = field(default_factory=list)
    religion: str | None = None
    reputation: float = 0.0
    second_parent_id: int | None = None
    spouse_id: int | None = None
    children_ids: list[int] = field(default_factory=list)
    hereditary_traits: list[str] = field(default_factory=list)
    # D&D sheet (see abilities.py): base ability scores, skill proficiencies, subclass
    abilities: dict[str, int] = field(default_factory=dict)
    proficiencies: list[str] = field(default_factory=list)
    subclass: str | None = None
    # Personality Traits (36-trait catalog, up to 3 non-conflicting IDs)
    personality_traits: list[str] = field(default_factory=list)
    # Psychological Complexes & Deep Flaws (12-entry catalog, up to 2 non-conflicting IDs)
    flaws: list[str] = field(default_factory=list)
    # Dynamic Epithet & Multi-Stage Ambition Arc
    epithet: str | None = None
    ambition_id: str | None = None
    ambition_stage: int = 0
    ambition_progress: float = 0.0
    ambition_status: str = "NONE"  # NONE, ACTIVE, FULFILLED, FAILED, ABANDONED
    ambition_target_id: int | None = None
    ambition_history: list[str] = field(default_factory=list)
    completed_ambitions: list[str] = field(default_factory=list)
    personal_wealth: float = 0.0
    relics_collected: int = 0
    dragons_slain: int = 0
    ambition_cooldown_until: int = 0
    flaw_cooldown_until: int = 0
    # Planar Temptation, Soul Contracts & Angelic Blessings
    planar_mark: str | None = None  # SOUL_BOUND, ABYSSAL_CULTIST, ANGELIC_CHAMPION, FALLEN_ZEALOT, CAMBION
    planar_patron_id: int | None = None
    planar_patron_name: str | None = None
    # Supernatural Afflictions (Vampirism & Lycanthropy)
    affliction: str | None = None  # VAMPIRE, LYCANTHROPE
    affliction_variant: str | None = None  # Crimson Aristocrat, Werewolf, Werebear, Weretiger
    affliction_year: int | None = None
    affliction_sire_name: str | None = None
    affliction_hidden: bool = False
    coven_id: int | None = None

    def trait(self, key: str) -> float:
        return self.traits.get(key, 0.5)


@dataclass(slots=True)
class PlanarLord:
    """Named Immortal Archdevil, Demon Lord, or Archangel with psychology and hierarchy rank."""

    id: int
    name: str
    epithet: str
    plane: str  # "NINE_HELLS", "THE_ABYSS", "CELESTIAL_REALMS"
    lord_type: str  # "ARCHDEVIL", "DEMON_LORD", "ARCHANGEL"
    faction_aspect: str  # Nine Hells circle name, Abyssal domain, or "MERCY" / "PURGE"
    rank_order: int  # 1..9 for Nine Hells circles (9 = Supreme Overlord), 1..5 for Abyss/Celestials
    personality_traits: list[str] = field(default_factory=list)
    flaws: list[str] = field(default_factory=list)
    ambition: str = ""
    power: float = 65.0
    status: str = "RULING"  # "RULING", "DEPOSED", "FALLEN", "BANISHED", "SLAIN"
    contracts_brokered: int = 0
    souls_claimed: int = 0
    rifts_or_descents_led: int = 0
    origin_year: int = 1
    history: list[str] = field(default_factory=list)


@dataclass(slots=True)
class PersonalSoulContract:
    """Character-level Infernal Soul Contract between a mortal and a Named Archdevil."""

    id: int
    character_id: int
    character_name: str
    house: str
    settlement_id: int | None
    lord_id: int
    lord_name: str
    signed_year: int
    due_year: int
    boon_type: str  # "POWER_COUP", "IMMORTAL_LORE", "GOLD_MONOPOLY", "WAR_MIGHT"
    boon_summary: str
    curse_summary: str
    loophole_difficulty: float = 0.58
    status: str = "ACTIVE"  # "ACTIVE", "COLLECTED", "LOOPHOLE_BROKEN", "REDEEMED"
    resolved_year: int | None = None
    resolution_note: str | None = None


@dataclass(slots=True)
class PirateHaven:
    """Remote coastal/island Corsair stronghold raiding SEA trade routes and shipping lanes."""

    id: int
    name: str
    x: float
    y: float
    founded_year: int
    captain_name: str
    captain_race: str
    captain_traits: list[str] = field(default_factory=list)
    captain_flaws: list[str] = field(default_factory=list)
    captain_ambition: str = "HOARD_WEALTH"
    fleet_strength: float = 45.0
    plunder: float = 0.0
    raids_conducted: int = 0
    sponsor_faction_id: int | None = None
    sponsor_until_year: int = 0
    status: str = "ACTIVE"  # "ACTIVE", "PRIVATEER", "PIRATE_REPUBLIC", "PURGED"
    resolved_year: int | None = None
    republic_settlement_id: int | None = None
    history: list[str] = field(default_factory=list)


@dataclass(slots=True)
class MercenaryCompany:
    """Independent Free Mercenary Company hired during wars or rebelling if unpaid."""

    id: int
    name: str
    motto: str
    founded_year: int
    home_settlement_id: int | None
    captain_name: str
    captain_race: str
    captain_traits: list[str] = field(default_factory=list)
    captain_flaws: list[str] = field(default_factory=list)
    captain_ambition: str = "HOARD_WEALTH"
    strength: float = 55.0
    reputation: float = 50.0
    treasury: float = 120.0
    hired_by_faction_id: int | None = None
    hired_war_id: int | None = None
    contract_until_year: int = 0
    wars_fought: int = 0
    betrayals_count: int = 0
    status: str = "IDLE"  # "IDLE", "HIRED", "MUTINOUS", "PRINCIPALITY", "DISBANDED"
    principality_faction_id: int | None = None
    history: list[str] = field(default_factory=list)


@dataclass(slots=True)
class GreatWonder:
    """Multi-generation Megaproject / Great Wonder tracked across construction, prestige races, capture, damage & ruins."""

    id: int
    archetype_id: str  # e.g. "grand_cathedral", "arcane_spire", "necropolis_ziggurat"
    name: str
    category: str  # SACRED, ARCANE, MARITIME, NATURE, FORTRESS, KNOWLEDGE, MARTIAL, FORBIDDEN
    settlement_id: int
    settlement_name: str
    faction_id: int
    faction_name: str
    founder_faction_id: int
    founder_house: str
    x: float
    y: float
    status: str = "UNDER_CONSTRUCTION"  # UNDER_CONSTRUCTION, COMPLETED, DAMAGED, RUINED, ABANDONED
    stage: int = 1  # 1=Foundation (0-33), 2=Rising Structure (34-79), 3=Capstone (80-100)
    progress: float = 0.0  # 0.0..100.0
    repair_progress: float = 0.0  # 0.0..100.0 when DAMAGED
    started_year: int = 1
    completed_year: int | None = None
    ruined_year: int | None = None
    ruined_by: str | None = None
    generations_span: int = 1
    builders: list[str] = field(default_factory=list)
    times_captured: int = 0
    times_sabotaged: int = 0
    times_restored: int = 0
    prestige_value: float = 25.0
    bonus_summary: str = ""
    history: list[str] = field(default_factory=list)


@dataclass(slots=True)
class WorldCouncil:
    """Historic multilateral summit convened at a prestigious host city during global crises or post-war resets."""

    id: int
    council_type: str  # ANTI_LICH_COALITION, ARCANE_RESTRAINT, CONGRESS_OF_PARTITION, ANTI_FIEND_CRUSADE, MARITIME_LEAGUE, CONTINENTAL_TRADE_ACCORD
    name: str
    year: int
    host_settlement_id: int
    host_settlement_name: str
    host_x: float
    host_y: float
    convener_faction_id: int
    convener_faction_name: str
    trigger_reason: str
    target_faction_id: int | None = None
    target_faction_name: str | None = None
    ayes: list[str] = field(default_factory=list)
    nays: list[str] = field(default_factory=list)
    abstains: list[str] = field(default_factory=list)
    passed: bool = False
    treaty_id: int | None = None
    outcome_summary: str = ""


@dataclass(slots=True)
class MultilateralTreaty:
    """Binding multi-decade multilateral accord ratified by a World Council with Rogue State violation tracking."""

    id: int
    council_id: int
    treaty_type: str
    name: str
    signed_year: int
    expires_year: int
    host_settlement_id: int
    host_settlement_name: str
    target_faction_id: int | None = None
    target_faction_name: str | None = None
    signatory_faction_ids: list[int] = field(default_factory=list)
    signatory_names: list[str] = field(default_factory=list)
    violator_faction_ids: list[int] = field(default_factory=list)
    violator_names: list[str] = field(default_factory=list)
    effect_summary: str = ""
    active: bool = True
    enforcement_wars: int = 0
    history: list[str] = field(default_factory=list)


@dataclass(slots=True)
class VampireCoven:
    """Secret vampire bloodline / Night Court rooted in a noble house and host settlement."""

    id: int
    name: str
    bloodline_house: str
    lord_character_id: int
    lord_name: str
    settlement_id: int
    settlement_name: str
    x: float
    y: float
    founded_year: int
    exposed_year: int | None = None
    purged_year: int | None = None
    masquerade_suspicion: float = 12.0  # 0..100 (>=80 exposes Night Court)
    power: float = 42.0  # 0..100
    member_ids: list[int] = field(default_factory=list)
    member_names: list[str] = field(default_factory=list)
    feedings_count: int = 0
    status: str = "HIDDEN"  # HIDDEN, NIGHT_COURT, PURGED
    history: list[str] = field(default_factory=list)


@dataclass(slots=True)
class LycanPack:
    """Territorial Lycanthrope Pack (Werewolf / Werebear / Weretiger) led by a named Alpha."""

    id: int
    name: str
    variant: str  # Werewolf, Werebear, Weretiger
    biome: str
    x: float
    y: float
    founded_year: int
    purged_year: int | None = None
    alpha_name: str = ""
    alpha_race: str = "Human"
    strength: float = 48.0  # 0..100
    rampages_count: int = 0
    infected_count: int = 0
    hold_settlement_id: int | None = None
    hold_settlement_name: str | None = None
    status: str = "ROAMING"  # ROAMING, HOLD_RULED, PURGED
    history: list[str] = field(default_factory=list)


@dataclass(slots=True)
class HunterOrder:
    """Dedicated Witch & Vampire Hunter Order investigating Masquerades, curing early afflictions & slaying monsters."""

    id: int
    name: str
    headquarters_settlement_id: int
    headquarters_name: str
    founded_year: int
    grandmaster_name: str
    zeal: float = 65.0  # 0..100
    vampires_slain: int = 0
    lycans_slain: int = 0
    covens_purged: int = 0
    packs_purged: int = 0
    cures_performed: int = 0
    active: bool = True
    history: list[str] = field(default_factory=list)


@dataclass(slots=True)
class TerrainScar:
    """Physical terrain mutation carved into WorldMap tiles by an extreme battle or cataclysm."""

    id: int
    scar_type: str  # BONEFIELD, ARCANE_CRATER, DRAGONSCAR, HELLFIRE_CHASM, BLIGHTED_OSSUARY, SHATTERED_MONUMENT
    name: str
    x: float
    y: float
    radius: float
    created_year: int
    cause_summary: str
    mutated_biome: str | None = None
    tiles_mutated: int = 0
    casualties: int = 0
    healable: bool = True
    healed_fraction: float = 0.0  # 0.0..1.0 partial soil recovery (never deletes the Landmark)
    landmark_id: int | None = None


@dataclass(slots=True)
class MapLandmark:
    """Permanent named geographic or historical landmark etched onto the continent map."""

    id: int
    kind: str  # NATURAL_PEAK, ANCIENT_GROVE, SUNKEN_ABYSS, TITAN_COAST, FROST_CROWN, or scar_type
    origin: str  # "NATURAL" or "HISTORY"
    name: str
    x: float
    y: float
    created_year: int  # 0 for Natural Primordial Landmarks
    biome: str
    description: str
    local_bonus_summary: str
    ley_bonus: float = 0.0
    mineral_bonus: float = 0.0
    defense_bonus: float = 0.0
    prestige_bonus: float = 0.0
    scar_id: int | None = None
    related_settlement_name: str | None = None


@dataclass(slots=True)
class AbyssalRift:
    """Chaotic Evil planar tear opened by Demon forces on the 60x60 map."""

    id: int
    x: int
    y: int
    opened_year: int
    strength: float
    max_strength: float
    radius: int = 3
    casualties: int = 0
    active: bool = True
    closed_year: int | None = None
    closed_by: str | None = None
    lord_id: int | None = None
    lord_name: str | None = None


@dataclass(slots=True)
class InfernalPact:
    """Lawful Evil soul-contract between the Devil Dominion and a desperate/ambitious mortal Faction."""

    id: int
    faction_id: int
    devil_faction_id: int
    signed_year: int
    dark_tech_bonus: float = 0.65
    military_boost_until: int = 0
    soul_tax_active: bool = True
    active: bool = True
    broken_year: int | None = None
    lord_id: int | None = None
    lord_name: str | None = None


@dataclass(slots=True)
class NobleHouse:
    """First-class noble dynasty registry tracking prestige, marriage alliances, rivalries & claims."""

    name: str
    race: str
    founded_year: int
    extinct_year: int | None = None
    prestige: float = 25.0
    married_houses: set[str] = field(default_factory=set)
    rival_houses: set[str] = field(default_factory=set)
    marriages_count: int = 0
    assassinations_plotted: int = 0
    claims_pressed: int = 0
    # Phase 7: Enriched Dynasty Identity, Bloodline & Cadet Branches
    motto: str = "Honor Through Endurance"
    heraldry: str = "Argent Shield, Azure Chevron"
    founder_id: int | None = None
    head_id: int | None = None
    bloodline_traits: list[str] = field(default_factory=list)
    parent_house_name: str | None = None
    generation_count: int = 1


@dataclass(slots=True)
class InheritanceClaim:
    """Dynastic inheritance claim over a settlement/throne forged via marriage or succession dispute."""

    id: int
    claimant_house: str
    target_settlement_id: int
    target_faction_id: int
    origin_year: int
    expires_year: int
    strength: str = "STRONG"  # STRONG or WEAK
    reason: str = "royal marriage alliance"
    pressed: bool = False
    active: bool = True


@dataclass(slots=True)
class MigrationWave:
    """Recorded population migration or refugee exodus between settlements (War, Disaster, Discrimination, Economic)."""

    id: int
    year: int
    cause: str  # WAR, DISASTER, DISCRIMINATION, ECONOMIC
    cause_detail: str
    origin_settlement_id: int
    origin_name: str
    dest_settlement_id: int
    dest_name: str
    origin_x: float
    origin_y: float
    dest_x: float
    dest_y: float
    migrant_race: str
    migrants_count: int
    accepted: bool = True
    cultural_exchange: bool = False
    tech_shared: str | None = None
    overseas: bool = False


@dataclass(slots=True)
class Journey:
    """A party in transit (sea or land): explorers, colonists, migrants or an envoy carrying a proposal.

    Positions are interpolated along `waypoints` between depart_year and arrive_year. The payload is
    applied by maritime.update_maritime on arrival (or the party is lost at sea).
    """

    id: int
    kind: str  # EXPLORERS, COLONISTS, MIGRANTS, ENVOY
    mode: str  # "LAND" or "SEA"
    faction_id: int
    origin_settlement_id: int
    origin_x: float
    origin_y: float
    dest_x: float
    dest_y: float
    dest_continent: int
    depart_year: int
    arrive_year: int
    waypoints: list[tuple[float, float]] = field(default_factory=list)
    target_faction_id: int | None = None
    target_settlement_id: int | None = None
    status: str = "ACTIVE"  # ACTIVE, ARRIVED, LOST
    payload: dict[str, object] = field(default_factory=dict)


@dataclass(slots=True)
class AncientCivilization:
    """Extinct pre-timeline civilization (Year < 0) leaving Primordial Ruins, Artifacts, Forgotten Languages & Magical Secrets."""

    id: str
    name: str
    archetype: str  # ARCANE_SPIRES, DEEP_FORGE, WYRM_SPEAKERS, STAR_NAVIGATORS
    race_label: str
    rise_year: int
    fall_year: int
    fall_cause: str
    ruin_dungeon_id: int
    ruin_name: str
    artifact_id: int | None
    artifact_name: str | None
    language_name: str
    secret_id: str
    secret_name: str
    secret_effect: str
    decipher_progress: float = 0.0  # 0.0..100.0
    language_deciphered: bool = False
    deciphered_year: int | None = None
    deciphered_by_settlement_id: int | None = None
    deciphered_by_name: str | None = None
    secret_unlocked: bool = False
    secret_unlocked_year: int | None = None
    secret_holder_settlement_ids: set[int] = field(default_factory=set)
    backfires_count: int = 0
    # Phase 10: 7-pillar ancient civilization profile, ancient settlements, ruins & provenance
    profile: dict[str, object] = field(default_factory=dict)
    ancient_settlement_ids: list[int] = field(default_factory=list)
    ruin_ids: list[int] = field(default_factory=list)
    artifact_ids: list[int] = field(default_factory=list)
    canon_anchor_id: str | None = None


@dataclass(slots=True)
class Culture:
    """First-class independent Cultural Identity with 11 anthropological pillars, living Language & multi-century evolution."""

    id: str
    name: str
    ethos: str
    native_language: str
    language_family: str
    origin_race: str
    founded_year: int
    extinct_year: int | None = None
    parent_culture_ids: list[str] = field(default_factory=list)
    social_values: list[str] = field(default_factory=list)
    legal_system: str = "Common Charter Law"
    architecture_style: str = "Timber-Keep & Stone"
    marriage_custom: str = "Dynastic Alliance Unions"
    funeral_tradition: str = "Ancestral Barrow Crypts"
    cultural_traditions: list[str] = field(default_factory=list)
    # Phase 6: Expanded 11-pillar cultural attributes & living Language link
    language_id: str | None = None
    family_structure: str = "Nuclear Household"
    clothing_style: str = "Woven Wool & Cloak"
    cuisine_style: str = "Hearth-Bread & Roasted Meats"
    art_style: str = "Heraldic Tapestry & Carving"
    music_style: str = "Lute Ballads & Choirs"
    social_hierarchy: str = "Feudal Estate Orders"
    divergence_cause: str | None = None
    is_hybrid: bool = False
    shifts_count: int = 0
    history: list[str] = field(default_factory=list)


@dataclass(slots=True)
class GuildOrganization:
    """Independent supra-kingdom Guild, Order, or Institution with leader, chapters, rivalries & historical records."""

    id: int
    guild_type: str  # ADVENTURERS_GUILD, MERCHANT_GUILD, MAGES_GUILD, THIEVES_GUILD, KNIGHTLY_ORDER, ASSASSIN_BROTHERHOOD, DRUID_CIRCLE, RELIGIOUS_ORDER
    name: str
    founding_year: int
    dissolved_year: int | None = None
    leader_id: int | None = None
    leader_name: str = ""
    leader_race: str = "Human"
    leader_age: int = 32
    members_count: int = 45
    reputation: float = 15.0  # -100..+100
    resources: float = 120.0  # Wealth / institutional clout
    headquarters_settlement_id: int | None = None
    territory_settlement_ids: set[int] = field(default_factory=set)
    deity_id: str | None = None
    allied_guild_ids: set[int] = field(default_factory=set)
    rival_guild_ids: set[int] = field(default_factory=set)
    historical_records: list[dict[str, object]] = field(default_factory=list)
    actions_count: int = 0
    active: bool = True


@dataclass(slots=True)
class LeyLine:
    """Deterministic continent-spanning conduit of raw arcane energy across the 60x60 map."""

    id: int
    name: str
    points: list[tuple[float, float]]
    power: float = 1.0


@dataclass(slots=True)
class ArcaneOrder:
    """Cross-settlement organization of mages affiliated with Magical Academies."""

    id: str
    name: str
    school: str
    headquarters_settlement_id: int
    founded_year: int
    member_settlement_ids: set[int] = field(default_factory=set)
    power: float = 40.0
    experiments_run: int = 0
    active: bool = True


@dataclass(slots=True)
class WildMagicZone:
    """Chaotic arcane anomaly scarred onto the map after a Magical Catastrophe (magic works but surges wildly)."""

    id: int
    x: float
    y: float
    radius: float
    created_year: int
    expires_year: int
    origin_name: str
    surges_count: int = 0
    active: bool = True


@dataclass(slots=True)
class DeityState:
    """Dynamic runtime state for one of the 10 Forgotten Realms-inspired Pantheon domains."""

    id: str
    name: str
    epithet: str
    domain: str
    alignment: str  # GOOD, NEUTRAL, EVIL
    preferred_races: tuple[str, ...]
    orthodox_sect: str
    passive_modifiers: dict[str, float]
    worshiper_count: int = 0
    worshiper_share: float = 0.0
    divine_rank: str = "LESSER"  # GREATER, INTERMEDIATE, LESSER, DEMIGOD, FORGOTTEN
    peak_share: float = 0.0
    peak_rank: str = "LESSER"
    schism_sects: list[str] = field(default_factory=list)
    fallen_year: int | None = None
    ascended_from: str | None = None
    last_schism_year: int = -200


@dataclass(slots=True)
class LivingDungeon:
    """Permanent Ruin/Dungeon node formed when a settlement is destroyed, preserving techs, artifacts & ancient seals."""

    id: int
    name: str
    origin_settlement_id: int
    origin_settlement_name: str
    origin_race: str
    biome: Biome
    region_id: int
    x: float
    y: float
    created_year: int
    fall_cause: str
    buried_techs: set[str] = field(default_factory=set)
    relic_cache: int = 3
    sealed_threat: str | None = None  # ABYSSAL_SEAL, DORMANT_LICH, ARCANE_ANOMALY, WYRM_LAIR
    sealed_threat_label: str | None = None
    sealed_threat_awakened: bool = False
    danger_tier: int = 1
    layers_explored: int = 0
    max_layers: int = 3
    status: str = "INTACT"  # INTACT, PARTIAL, DEPLETED
    delves_count: int = 0
    last_delve_year: int = 0
    discoveries: list[str] = field(default_factory=list)
    is_primordial: bool = False
    ancient_civ_id: str | None = None
    # Phase 10: 5-category RuinType & Historical Provenance
    ruin_type: str = "ABANDONED_CITY"
    ancient_settlement_id: int | None = None
    canon_anchor_id: str | None = None
    origin_event_id: int | None = None
    provenance_summary: str = ""


@dataclass(slots=True)
class TradeRoute:
    """Persistent inter-settlement trade route linking ecology.py biome outputs & dependencies."""

    id: int
    exporter_settlement_id: int
    importer_settlement_id: int
    commodity: str
    commodity_label: str
    route_mode: str  # "LAND" or "SEA"
    established_year: int
    status: str = "ACTIVE"  # ACTIVE, DISRUPTED, COLLAPSED
    active_years: int = 0
    dependency: float = 0.0  # 0.0..1.0 (>= 0.45 triggers Supply Shock when severed)
    disrupted_year: int | None = None
    disrupted_until: int = 0
    disruption_cause: str | None = None
    disruptions_count: int = 0
    smuggled: bool = False
    overseas: bool = False
    distance: float = 0.0


@dataclass(slots=True)
class LegendaryArtifact:
    """One-of-a-kind mythic artifact with a full multi-millennium Object Biography."""

    id: int
    name: str
    archetype: str  # Blade, Crown, Grimoire, Aegis, Relic
    is_cursed: bool
    origin_year: int
    creator_name: str
    creator_race: str
    origin_deed: str
    status: str = "HELD"  # HELD or BURIED
    holder_settlement_id: int | None = None
    holder_character_id: int | None = None
    buried_region_id: int | None = None
    buried_x: float = 0.0
    buried_y: float = 0.0
    buried_year: int | None = None
    bonus_summary: str = ""
    military_bonus: float = 0.0
    research_bonus: float = 0.0
    diplomacy_bonus: float = 0.0
    defense_bonus: float = 0.0
    anti_fiend_bonus: float = 0.0
    times_looted: int = 0
    times_buried: int = 0
    times_rediscovered: int = 0
    longest_burial_years: int = 0
    history: list[dict[str, object]] = field(default_factory=list)
    # Phase 10: Structured properties, ownership chain, current location & Historical Provenance
    properties: list[str] = field(default_factory=list)
    ownership_history: list[dict[str, object]] = field(default_factory=list)
    current_location: str = ""
    origin_ancient_civ_id: str | None = None
    origin_ancient_settlement_id: int | None = None
    origin_ruin_id: int | None = None
    origin_event_id: int | None = None
    canon_anchor_id: str | None = None
    planar_origin: str | None = None  # "NINE_HELLS", "THE_ABYSS", "CELESTIAL_REALMS"


@dataclass(slots=True)
class Quest:
    """World-condition-driven contract posted to the global Quest Board for Adventuring Parties."""

    id: int
    quest_type: str
    title: str
    trigger_condition: str
    x: float
    y: float
    target_id: int | str | None = None
    sponsor_settlement_id: int | None = None
    min_tier: int = 1
    urgency: int = 5
    status: str = "OPEN"  # OPEN, CLAIMED, COMPLETED, EXPIRED
    posted_year: int = 1
    expires_year: int = 35
    claimed_by_party_id: int | None = None
    failed_attempts: int = 0
    completed_year: int | None = None


@dataclass(slots=True)
class AdventuringParty:
    """Micro-scale cross-race party of 3-5 D&D adventurers taking local & world-threat quests."""

    id: int
    name: str
    member_ids: list[int]
    home_settlement_id: int
    x: float
    y: float
    target_x: float
    target_y: float
    quest_type: str
    quest_label: str
    quest_id: int | None = None
    quest_target_id: int | str | None = None
    quest_tier: int = 1
    founded_year: int = 1
    quests_completed: int = 0
    active: bool = True
    disbanded_year: int | None = None
    outcome: str | None = None


@dataclass(slots=True)
class ShadowOrder:
    """Landless covert faction operating behind the scenes via Shadow Cells across mortal cities."""

    id: str
    name: str
    short_label: str
    agenda: str
    influence: float = 48.0  # 0..100
    cell_settlement_ids: set[int] = field(default_factory=set)
    ops_executed: int = 0
    cells_purged: int = 0
    last_major_op_year: int = -100


@dataclass(slots=True)
class DeadMagicZone:
    """Localized arcane void scarred onto the 60x60 map by a Spellplague / Forbidden Ritual backlash."""

    id: int
    x: float
    y: float
    radius: float
    created_year: int
    expires_year: int
    origin_name: str
    active: bool = True


@dataclass(slots=True)
class CelestialHost:
    """Temporary non-expanding Tier-2 Celestial Host (Solars, Planetars, Devas) combating fiendish corruption."""

    id: int
    x: float
    y: float
    descended_year: int
    expires_year: int
    strength: float
    rifts_closed: int = 0
    tiles_purified: int = 0
    vassals_liberated: int = 0
    saved_settlement_ids: set[int] = field(default_factory=set)
    active: bool = True
    lord_id: int | None = None
    lord_name: str | None = None
    aspect: str = "MERCY"  # "MERCY" or "PURGE"


@dataclass(slots=True)
class EcoZone:
    """Spatial Biome Eco-Zone (macro-sector cluster on the 60x60 grid) tracking flora, fauna, food webs & ecological evolution."""

    id: str
    sector_id: int
    biome: Biome
    center_x: float
    center_y: float
    tile_count: int
    resource_abundance: float = 75.0  # 0..100
    apex_populations: dict[str, float] = field(default_factory=dict)  # species -> 0..100
    fleshwart_bloom_until: int = 0
    trade_blocked_until: int = 0
    last_rampage_year: int = -100
    # Phase 4: Ecosystem distribution, habitat climate profile & ecological evolution state
    species_populations: dict[str, float] = field(default_factory=dict)  # all active species -> 0..100
    mean_temperature: float = 15.0
    mean_rainfall: float = 0.5
    mean_humidity: float = 0.5
    mean_elevation: float = 0.4
    dominant_landform: str = "PLAIN"
    has_water: bool = False
    has_aquifer: bool = False
    mean_ley_flux: float = 0.0
    resource_profile: dict[str, float] = field(default_factory=dict)
    canopy_cover: float = 85.0  # 0..100 deforestation tracker
    climate_temp_offset: float = 0.0  # deg C shift from Ash Winter / regional drift
    magical_contamination: float = 0.0  # 0..100 from Wild/Dead Magic Zones & Spellplague
    ecological_stress: float = 0.0  # 0..100 composite stress index driving migration
    last_eco_event_year: int = -100


@dataclass(slots=True)
class UrbanDistrict:
    """Generated urban quarter/district within a settlement synced with core buildings & tier growth."""

    id: str
    name: str
    district_type: str  # CORE, TRADE, HARBOR, MILITARY, RELIGIOUS, ARCANE, SPECIALIZATION, CITADEL, RESIDENTIAL
    buildings: list[str] = field(default_factory=list)
    linked_core_building: str | None = None
    population_share: float = 0.25
    architecture_style: str = "Timber-Keep & Stone"
    damaged: bool = False


@dataclass(slots=True)
class Faction:
    """External political state (City-State, Tribal Confederation, Merchant Republic, Kingdom, Empire, or Planar Fiend)."""

    id: int
    name: str
    ruling_house: str
    capital_settlement_id: int
    ruler_id: int | None
    ideology: str
    founded_year: int
    race: str = "Human"
    subrace_id: str = "human"
    tier: FactionTier = FactionTier.CITY_STATE
    government_type: str = "Free Civic Council"
    civilization_valid: bool = True
    political_profile: object | None = None  # Phase 8: PoliticalProfile
    is_planar: bool = False
    has_infernal_pact: bool = False
    pact_years: int = 0
    freed_from_pact: bool = False
    stigma_cleared: bool = False
    domesticated_fauna: set[str] = field(default_factory=set)
    alive: bool = True
    collapsed_year: int | None = None
    known_continents: list[int] = field(default_factory=list)  # continents this realm has reached or learned of


@dataclass(slots=True)
class DiplomacyRelation:
    """Bilateral diplomatic standing between two Factions (-100 to +100)."""

    faction_a: int
    faction_b: int
    score: float = 0.0
    status: DiplomacyStatus = DiplomacyStatus.NEUTRAL
    truce_until_year: int = 0
    grudge: float = 0.0
    last_common_threat_year: int = -100
    last_mediation_log_year: int = -100
    blood_war_bonus_until: int = 0
    blood_war_bonus_applied: bool = False
    embargo: bool = False
    trade_pact: bool = False
    has_embassy: bool = False
    first_contact_year: int | None = None
    last_envoy_year: int = -100


@dataclass(slots=True)
class War:
    """Multi-year armed conflict between two primary Factions and their coalition allies."""

    id: int
    attacker_faction_id: int
    defender_faction_id: int
    start_year: int
    casus_belli: str
    attacker_allies: set[int] = field(default_factory=set)
    defender_allies: set[int] = field(default_factory=set)
    casualties: int = 0
    battles_fought: int = 0
    active: bool = True
    end_year: int | None = None
    outcome: str | None = None


@dataclass(slots=True)
class Settlement:
    """Aggregate population hub belonging to a Faction and governed by a notable Character."""

    id: int
    name: str
    population: int
    food: float
    x: float
    y: float
    tech_level: float
    ruler_id: int | None
    is_danger_zone: bool
    biome: Biome
    region_id: int
    founded_year: int
    faction_id: int = 1
    race: str = "Human"
    subrace_id: str = "human"
    minority_race: str | None = None
    conflict_heat: int = 0
    has_infernal_pact: bool = False
    pact_years: int = 0
    freed_from_pact: bool = False
    alive: bool = True
    destroyed_year: int | None = None
    fortification: float = 0.0  # 0.0 to 1.0 fireproofing/walls
    defense_level: float = 1.0  # 0.0 to 10.0 city walls & siege resilience
    known_techs: set[str] = field(default_factory=set)
    has_archive: bool = False
    archive_level: int = 0  # 0=None, 1=Scribal Hall, 2=Great Library, 3=Grand Citadel Archive
    eco_defense_bonus: float = 0.0
    artifact_defense_bonus: float = 0.0
    trade_defense_bonus: float = 0.0
    trade_shock_years: int = 0
    trade_unrest: float = 0.0
    last_spore_outbreak_year: int = -100
    faith_level: float = 40.0
    zealotry: float = 0.0
    dominant_faith_id: str | None = None
    divine_tyranny_until: int = 0
    divine_tyranny_lord: str | None = None
    angelic_sanctuary_until: int = 0
    angelic_sanctuary_lord: str | None = None
    is_pirate_republic: bool = False
    is_mercenary_principality: bool = False
    pirate_raid_until: int = 0
    is_night_court: bool = False
    night_court_coven_id: int | None = None
    lycan_outbreak_until: int = 0
    is_lycan_hold: bool = False
    hunter_order_id: int | None = None
    faith_sect: str | None = None  # None = Orthodox, else Schism sect name
    faith_devotion: float = 0.65  # 0.0..1.0
    is_apocalyptic_cult: bool = False
    apocalyptic_cult_name: str | None = None
    cult_born_year: int | None = None
    faith_defense_bonus: float = 0.0
    celestial_saved_year: int | None = None
    chosen_bloodline_gens: int = 0
    magic_dependency: float = 0.0
    arcane_level: float = 0.0  # 0.0..10.0 separate from mundane tech_level
    ley_flux: float = 0.0  # 0.0..1.0 proximity to Ley Lines & Nexuses
    has_academy: bool = False
    academy_name: str | None = None
    arcane_order_id: str | None = None
    has_mythal: bool = False
    mythal_name: str | None = None
    mythal_defense_bonus: float = 0.0
    urban_tier: str = "Hamlet"  # Hamlet, Village, Town, City
    buildings: set[str] = field(default_factory=set)  # market, harbor, barracks, temple, academy
    urban_defense_bonus: float = 0.0
    wonder_defense_bonus: float = 0.0
    # Phase 5: Settlement Identity, Placement, Specialization & Dynamic Urban Layout
    specialization: str = "AGRICULTURE"
    economy_type: str = "Agrarian Breadbasket"
    government_type: str = "Free Civic Assembly"
    architecture_style: str = "Timber-Keep & Stone"
    placement_scores: dict[str, float] = field(default_factory=dict)
    urban_layout_pattern: str = "Crossroads Hearth"
    urban_districts: list[UrbanDistrict] = field(default_factory=list)
    specialization_defense_bonus: float = 0.0
    last_specialization_shift_year: int = -200
    regent_name: str | None = None
    regent_house: str | None = None
    regent_ambition: float = 0.0
    regency_until_age: int = 0
    diaspora: dict[str, int] = field(default_factory=dict)  # non-native resident race -> population
    cultural_diversity: float = 0.0  # 0.0..1.0
    refugee_strain_years: int = 0
    cultural_exchanges_count: int = 0
    last_migration_year: int = -100
    ancient_secrets: set[str] = field(default_factory=set)
    deciphered_languages: set[str] = field(default_factory=set)
    ancient_defense_bonus: float = 0.0
    civic_traditions: list[str] = field(default_factory=list)
    last_festival_name: str | None = None
    last_festival_year: int = -100
    culture_id: str | None = None
    cultural_drift_years: int = 0
    hybrid_exposure_years: int = 0
    arcane_golden_age_until: int = 0
    weave_defense_delta: float = 0.0
    undead_ratio: float = 0.0
    is_necropolis: bool = False
    relics: int = 0
    allies: set[int] = field(default_factory=set)
    rivals: set[int] = field(default_factory=set)
    last_action: str = "FOUNDED"


@dataclass(slots=True)
class EventLog:
    """Structured historical event emitted by the simulation with causal lineage."""

    year: int
    event_type: str
    impact_score: int  # 1 to 10
    actor_ids: list[int]
    settlement_id: int | None
    summary: str
    id: int = 0
    cause_event_id: int | None = None
    root_event_id: int | None = None
    cause_relation: str | None = None


@dataclass(slots=True)
class YearlySnapshot:
    """Periodic world-state telemetry for fast charting and analytics."""

    year: int
    total_population: int
    active_settlements: int
    avg_tech_level: float
    dragonbond_houses: int
    total_food: float
    dragon_population: int = 35
    active_rifts: int = 0
    weave_stability: float = 100.0
    spellplague_active: bool = False
    migration_year: bool = False
    active_parties: list[dict[str, object]] = field(default_factory=list)
    active_quests: list[dict[str, object]] = field(default_factory=list)
    active_trade_routes: list[dict[str, object]] = field(default_factory=list)
    living_dungeons: list[dict[str, object]] = field(default_factory=list)
    active_migrations: list[dict[str, object]] = field(default_factory=list)
    active_journeys: list[dict[str, object]] = field(default_factory=list)
    faction_relations: list[dict[str, object]] = field(default_factory=list)


@dataclass(slots=True)
class SettlementSnapshot:
    """Per-settlement snapshot captured at each telemetry interval for 2D map animation."""

    year: int
    settlement_id: int
    name: str
    x: float
    y: float
    population: int
    house: str
    ruler_name: str
    tech_level: float
    biome: str
    is_danger_zone: bool
    dragon_shielded: bool
    status: str  # "active" or "destroyed"
    faction_name: str = ""
    has_archive: bool = False
    known_techs_count: int = 0
    race: str = "Human"
    subrace_id: str = "human"
    is_lich_ruled: bool = False
    undead_ratio: float = 0.0
    shadow_cells: list[str] = field(default_factory=list)
    ruler_class: str = "Fighter"
    ruler_level: int = 3
    ruler_id: int | None = None
    artifacts: list[dict[str, object]] = field(default_factory=list)
    trade_imports: list[str] = field(default_factory=list)
    trade_exports: list[str] = field(default_factory=list)
    trade_shock_years: int = 0
    trade_unrest: float = 0.0
    dominant_faith_id: str | None = None
    faith_sect: str | None = None
    faith_devotion: float = 0.65
    is_apocalyptic_cult: bool = False
    apocalyptic_cult_name: str | None = None
    arcane_level: float = 0.0
    ley_flux: float = 0.0
    academy_name: str | None = None
    arcane_order_name: str | None = None
    has_mythal: bool = False
    mythal_name: str | None = None
    guilds: list[dict[str, object]] = field(default_factory=list)
    urban_tier: str = "Hamlet"
    buildings: list[str] = field(default_factory=list)
    regent_name: str | None = None
    regent_house: str | None = None
    married_houses: list[str] = field(default_factory=list)
    rival_houses: list[str] = field(default_factory=list)
    claims_count: int = 0
    diaspora: dict[str, int] = field(default_factory=dict)
    cultural_diversity: float = 0.0
    refugee_strain_years: int = 0
    ancient_secrets: list[str] = field(default_factory=list)
    deciphered_languages: list[str] = field(default_factory=list)
    civic_traditions: list[str] = field(default_factory=list)
    last_festival: str | None = None
    culture_id: str | None = None
    culture_name: str | None = None
    ruler_epithet: str | None = None
    ruler_personality_traits: list[str] = field(default_factory=list)
    ruler_ambition: str | None = None
    ruler_ambition_progress: float = 0.0
    ruler_flaws: list[str] = field(default_factory=list)
    has_infernal_pact: bool = False
    divine_tyranny: bool = False
    divine_tyranny_lord: str | None = None
    angelic_sanctuary: bool = False
    ruler_planar_mark: str | None = None
    ruler_planar_patron: str | None = None
    is_pirate_republic: bool = False
    is_mercenary_principality: bool = False
    pirate_threat: bool = False
    hired_mercenary_name: str | None = None
    wonder_name: str | None = None
    wonder_archetype: str | None = None
    wonder_status: str | None = None
    wonder_progress: float = 0.0
    active_treaties_count: int = 0
    is_rogue_state: bool = False
    hosted_council_name: str | None = None
    is_night_court: bool = False
    lycan_outbreak: bool = False
    is_lycan_hold: bool = False
    hunter_order_name: str | None = None
    ruler_affliction: str | None = None
    ruler_affliction_hidden: bool = False


@dataclass
class World:
    """Root simulation state container."""

    year: int
    seed: int
    settlements: dict[int, Settlement] = field(default_factory=dict)
    characters: dict[int, Character] = field(default_factory=dict)
    global_threats: list[GlobalThreat] = field(default_factory=list)
    regions: dict[int, Region] = field(default_factory=dict)
    factions: dict[int, Faction] = field(default_factory=dict)
    diplomacy: dict[tuple[int, int], DiplomacyRelation] = field(default_factory=dict)
    wars: dict[int, War] = field(default_factory=dict)
    abyssal_rifts: dict[int, AbyssalRift] = field(default_factory=dict)
    infernal_pacts: dict[int, InfernalPact] = field(default_factory=dict)
    corrupted_tiles: dict[tuple[int, int], tuple[Biome, int]] = field(default_factory=dict)
    eco_zones: dict[str, EcoZone] = field(default_factory=dict)
    eco_zone_index: dict[tuple[int, Biome], EcoZone] = field(default_factory=dict)
    extinct_species: set[str] = field(default_factory=set)
    fiend_threat: float = 0.0
    celestial_cooldown_until: int = 0
    celestial_hosts: dict[int, CelestialHost] = field(default_factory=dict)
    weave_stability: float = 100.0
    spellplague_until: int = 0
    spellplague_count: int = 0
    dead_magic_zones: dict[int, DeadMagicZone] = field(default_factory=dict)
    liches_ascended: int = 0
    liches_destroyed: int = 0
    shadow_orders: dict[str, ShadowOrder] = field(default_factory=dict)
    zhentarim_mercenaries: dict[int, int] = field(default_factory=dict)
    adventuring_parties: dict[int, AdventuringParty] = field(default_factory=dict)
    quests: dict[int, Quest] = field(default_factory=dict)
    artifacts: dict[int, LegendaryArtifact] = field(default_factory=dict)
    trade_routes: dict[int, TradeRoute] = field(default_factory=dict)
    dungeons: dict[int, LivingDungeon] = field(default_factory=dict)
    pantheon: dict[str, DeityState] = field(default_factory=dict)
    death_devotion_surge_until: int = 0
    ley_lines: list[LeyLine] = field(default_factory=list)
    ley_nexuses: list[tuple[float, float, str]] = field(default_factory=list)
    arcane_orders: dict[str, ArcaneOrder] = field(default_factory=dict)
    wild_magic_zones: dict[int, WildMagicZone] = field(default_factory=dict)
    guilds: dict[int, GuildOrganization] = field(default_factory=dict)
    noble_houses: dict[str, NobleHouse] = field(default_factory=dict)
    inheritance_claims: dict[int, InheritanceClaim] = field(default_factory=dict)
    migration_waves: dict[int, MigrationWave] = field(default_factory=dict)
    ancient_civilizations: dict[str, AncientCivilization] = field(default_factory=dict)
    ancient_settlements: dict[int, object] = field(default_factory=dict)  # as_id -> AncientSettlement
    cultures: dict[str, Culture] = field(default_factory=dict)
    languages: dict[str, object] = field(default_factory=dict)  # lang_id -> Language
    social_network: dict[int, object] = field(default_factory=dict)  # rel_id -> CharacterRelationship
    religious_institutions: dict[int, object] = field(default_factory=dict)  # inst_id -> ReligiousInstitution
    regional_practices: dict[str, object] = field(default_factory=dict)  # "region_id:deity_id" -> RegionalPractice
    doctrine_variations: dict[int, object] = field(default_factory=dict)  # doc_id -> DoctrineVariation
    arcane_institutions: dict[int, object] = field(default_factory=dict)  # inst_id -> ArcaneInstitution
    magical_discoveries: dict[int, object] = field(default_factory=dict)  # disc_id -> MagicalDiscovery
    historical_consequences: dict[int, object] = field(default_factory=dict)  # cons_id -> HistoricalConsequence
    historical_memories: dict[int, object] = field(default_factory=dict)  # mem_id -> HistoricalMemoryRecord
    devil_faction_id: int | None = None
    demon_faction_id: int | None = None
    blood_war_truce_until: int = 0
    lost_techs: set[str] = field(default_factory=set)
    discovered_techs_ever: set[str] = field(default_factory=set)
    emerged_races: set[str] = field(default_factory=set)
    human_elf_peace_years: dict[tuple[int, int], int] = field(default_factory=dict)
    dragonbond_houses: set[str] = field(default_factory=set)
    house_founding_years: dict[str, int] = field(default_factory=dict)
    house_extinction_years: dict[str, int] = field(default_factory=dict)
    ever_bonded_houses: set[str] = field(default_factory=set)
    danger_corridor_x: float = 34.0
    map_width: int = 60
    map_height: int = 60
    world_map: object | None = None
    canon_registry: object | None = None
    seed_manager: object | None = None
    provenance: object | None = None
    dragon_population: int = 35
    extinct: bool = False
    extinction_year: int | None = None
    next_settlement_id: int = 1
    next_character_id: int = 1
    next_region_id: int = 1
    next_faction_id: int = 1
    next_war_id: int = 1
    next_rift_id: int = 1
    next_pact_id: int = 1
    next_host_id: int = 1
    next_dmz_id: int = 1
    next_party_id: int = 1
    next_quest_id: int = 1
    next_artifact_id: int = 1
    next_trade_route_id: int = 1
    next_dungeon_id: int = 1
    next_wmz_id: int = 1
    next_guild_id: int = 1
    next_claim_id: int = 1
    next_migration_id: int = 1
    next_culture_id: int = 1
    next_language_id: int = 1
    next_relationship_id: int = 1
    next_religious_institution_id: int = 1
    next_doctrine_id: int = 1
    next_arcane_institution_id: int = 1
    next_discovery_id: int = 1
    next_ancient_settlement_id: int = 1
    next_consequence_id: int = 1
    next_memory_id: int = 1
    next_journey_id: int = 1
    journeys: dict[int, Journey] = field(default_factory=dict)
    thalassocracy_faction_id: int | None = None
    planar_lords: dict[int, PlanarLord] = field(default_factory=dict)
    soul_contracts: dict[int, PersonalSoulContract] = field(default_factory=dict)
    planar_coups_count: int = 0
    divine_tyrannies_count: int = 0
    cambions_born: int = 0
    next_planar_lord_id: int = 1
    next_soul_contract_id: int = 1
    pirate_havens: dict[int, PirateHaven] = field(default_factory=dict)
    mercenary_companies: dict[int, MercenaryCompany] = field(default_factory=dict)
    pirate_raids_total: int = 0
    mercenary_betrayals_total: int = 0
    next_pirate_haven_id: int = 1
    next_mercenary_id: int = 1
    great_wonders: dict[int, GreatWonder] = field(default_factory=dict)
    completed_wonder_archetypes: set[str] = field(default_factory=set)
    wonders_completed_total: int = 0
    wonders_razed_total: int = 0
    next_wonder_id: int = 1
    world_councils: dict[int, WorldCouncil] = field(default_factory=dict)
    multilateral_treaties: dict[int, MultilateralTreaty] = field(default_factory=dict)
    last_council_year: int = -100
    last_council_by_type: dict[str, int] = field(default_factory=dict)
    treaty_violations_total: int = 0
    next_council_id: int = 1
    next_treaty_id: int = 1
    vampire_covens: dict[int, VampireCoven] = field(default_factory=dict)
    lycan_packs: dict[int, LycanPack] = field(default_factory=dict)
    hunter_orders: dict[int, HunterOrder] = field(default_factory=dict)
    vampires_turned_total: int = 0
    lycans_cursed_total: int = 0
    afflictions_cured_total: int = 0
    next_coven_id: int = 1
    next_pack_id: int = 1
    next_hunter_order_id: int = 1
    terrain_scars: dict[int, TerrainScar] = field(default_factory=dict)
    map_landmarks: dict[int, MapLandmark] = field(default_factory=dict)
    terrain_mutations_total: int = 0
    next_scar_id: int = 1
    next_landmark_id: int = 1

    def living_settlements(self) -> list[Settlement]:
        st_dict = self.settlements
        cache: list[Settlement] | None = self.__dict__.get("_living_st_cache")
        seen: int = self.__dict__.get("_living_st_len", -1)
        if cache is None or seen != len(st_dict):
            alive = [s for s in st_dict.values() if s.alive]
            self.__dict__["_living_st_cache"] = alive
            self.__dict__["_living_st_len"] = len(st_dict)
            return list(alive)
        alive = [s for s in cache if s.alive]
        if len(alive) != len(cache):
            self.__dict__["_living_st_cache"] = alive
        return alive

    def living_factions(self) -> list[Faction]:
        f_dict = self.factions
        cache: list[Faction] | None = self.__dict__.get("_living_fac_cache")
        seen: int = self.__dict__.get("_living_fac_len", -1)
        if cache is None or seen != len(f_dict):
            alive = [f for f in f_dict.values() if f.alive and not f.is_planar]
            self.__dict__["_living_fac_cache"] = alive
            self.__dict__["_living_fac_len"] = len(f_dict)
            return list(alive)
        alive = [f for f in cache if f.alive and not f.is_planar]
        if len(alive) != len(cache):
            self.__dict__["_living_fac_cache"] = alive
        return alive

    def all_living_factions(self) -> list[Faction]:
        return [f for f in self.factions.values() if f.alive]

    def faction_settlements(self, faction_id: int) -> list[Settlement]:
        return [s for s in self.living_settlements() if s.faction_id == faction_id]

    def total_population(self) -> int:
        return sum(s.population for s in self.settlements.values() if s.alive)

    def settlement_is_dragon_shielded(self, settlement: Settlement) -> bool:
        if settlement.ruler_id is None:
            return False
        ruler = self.characters.get(settlement.ruler_id)
        if ruler and ruler.alive and ruler.house in self.dragonbond_houses:
            return True
        faction = self.factions.get(settlement.faction_id)
        return bool(faction and faction.alive and faction.ruling_house in self.dragonbond_houses)

    def allocate_journey_id(self) -> int:
        jid = self.next_journey_id
        self.next_journey_id += 1
        return jid

    def allocate_planar_lord_id(self) -> int:
        pid = self.next_planar_lord_id
        self.next_planar_lord_id += 1
        return pid

    def allocate_soul_contract_id(self) -> int:
        cid = self.next_soul_contract_id
        self.next_soul_contract_id += 1
        return cid

    def allocate_pirate_haven_id(self) -> int:
        pid = self.next_pirate_haven_id
        self.next_pirate_haven_id += 1
        return pid

    def allocate_mercenary_id(self) -> int:
        mid = self.next_mercenary_id
        self.next_mercenary_id += 1
        return mid

    def allocate_wonder_id(self) -> int:
        wid = self.next_wonder_id
        self.next_wonder_id += 1
        return wid

    def allocate_council_id(self) -> int:
        cid = self.next_council_id
        self.next_council_id += 1
        return cid

    def allocate_treaty_id(self) -> int:
        tid = self.next_treaty_id
        self.next_treaty_id += 1
        return tid

    def allocate_coven_id(self) -> int:
        cid = self.next_coven_id
        self.next_coven_id += 1
        return cid

    def allocate_pack_id(self) -> int:
        pid = self.next_pack_id
        self.next_pack_id += 1
        return pid

    def allocate_hunter_order_id(self) -> int:
        hid = self.next_hunter_order_id
        self.next_hunter_order_id += 1
        return hid

    def allocate_scar_id(self) -> int:
        sid = self.next_scar_id
        self.next_scar_id += 1
        return sid

    def allocate_landmark_id(self) -> int:
        lid = self.next_landmark_id
        self.next_landmark_id += 1
        return lid

    def allocate_settlement_id(self) -> int:
        sid = self.next_settlement_id
        self.next_settlement_id += 1
        return sid

    def allocate_character_id(self) -> int:
        cid = self.next_character_id
        self.next_character_id += 1
        return cid

    def allocate_region_id(self) -> int:
        rid = self.next_region_id
        self.next_region_id += 1
        return rid

    def allocate_faction_id(self) -> int:
        fid = self.next_faction_id
        self.next_faction_id += 1
        return fid

    def allocate_war_id(self) -> int:
        wid = self.next_war_id
        self.next_war_id += 1
        return wid

    def allocate_rift_id(self) -> int:
        rid = self.next_rift_id
        self.next_rift_id += 1
        return rid

    def allocate_pact_id(self) -> int:
        pid = self.next_pact_id
        self.next_pact_id += 1
        return pid

    def allocate_host_id(self) -> int:
        hid = self.next_host_id
        self.next_host_id += 1
        return hid

    def allocate_dmz_id(self) -> int:
        did = self.next_dmz_id
        self.next_dmz_id += 1
        return did

    def allocate_party_id(self) -> int:
        pid = self.next_party_id
        self.next_party_id += 1
        return pid

    def allocate_quest_id(self) -> int:
        qid = self.next_quest_id
        self.next_quest_id += 1
        return qid

    def allocate_artifact_id(self) -> int:
        aid = self.next_artifact_id
        self.next_artifact_id += 1
        return aid

    def allocate_trade_route_id(self) -> int:
        tid = self.next_trade_route_id
        self.next_trade_route_id += 1
        return tid

    def allocate_dungeon_id(self) -> int:
        did = self.next_dungeon_id
        self.next_dungeon_id += 1
        return did

    def allocate_wmz_id(self) -> int:
        wid = self.next_wmz_id
        self.next_wmz_id += 1
        return wid

    def allocate_guild_id(self) -> int:
        gid = self.next_guild_id
        self.next_guild_id += 1
        return gid

    def allocate_claim_id(self) -> int:
        cid = self.next_claim_id
        self.next_claim_id += 1
        return cid

    def allocate_migration_id(self) -> int:
        mid = self.next_migration_id
        self.next_migration_id += 1
        return mid

    def allocate_culture_id(self) -> str:
        cid = f"cul_{self.next_culture_id}"
        self.next_culture_id += 1
        return cid

    def allocate_language_id(self) -> str:
        lid = f"lang_{self.next_language_id}"
        self.next_language_id += 1
        return lid

    def allocate_relationship_id(self) -> int:
        rid = self.next_relationship_id
        self.next_relationship_id += 1
        return rid

    def allocate_religious_institution_id(self) -> int:
        rid = self.next_religious_institution_id
        self.next_religious_institution_id += 1
        return rid

    def allocate_doctrine_id(self) -> int:
        did = self.next_doctrine_id
        self.next_doctrine_id += 1
        return did

    def allocate_arcane_institution_id(self) -> int:
        aid = self.next_arcane_institution_id
        self.next_arcane_institution_id += 1
        return aid

    def allocate_discovery_id(self) -> int:
        did = self.next_discovery_id
        self.next_discovery_id += 1
        return did

    def allocate_ancient_settlement_id(self) -> int:
        asid = self.next_ancient_settlement_id
        self.next_ancient_settlement_id += 1
        return asid

    def allocate_consequence_id(self) -> int:
        cid = self.next_consequence_id
        self.next_consequence_id += 1
        return cid

    def allocate_memory_id(self) -> int:
        mid = self.next_memory_id
        self.next_memory_id += 1
        return mid
