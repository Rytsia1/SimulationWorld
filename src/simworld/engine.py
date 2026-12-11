"""Headless, deterministic, 4-phase yearly tick simulation engine."""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass, field

from simworld.adventurers import serialize_active_parties, update_adventuring_parties
from simworld.ai import choose_ruler_action
from simworld.ambitions import (
    AMBITION_CATALOG,
    FLAW_CATALOG,
    PERSONALITY_TRAIT_CATALOG,
    get_character_fertility_multiplier,
    get_character_psychology_lifespan_delta,
    get_dragonbond_psychology_multiplier,
    react_character_to_event,
    update_character_ambitions_5y,
)
from simworld.ancients import (
    get_settlement_wyrm_ward_bonus,
    initialize_ancient_civilizations,
    update_ancient_scholarship_5y,
    validate_ancient_provenance,
)
from simworld.artifacts import (
    bury_artifacts_on_city_razed,
    forge_legendary_artifact,
    serialize_settlement_artifacts,
    step_artifacts_decadal,
    transfer_artifacts_on_succession,
    try_rediscover_buried_artifact,
)
from simworld.canon import (
    AnchorMode,
    CanonRegistry,
    CanonValidator,
    load_canon_with_overlay,
)
from simworld.causality import CausalityTracker
from simworld.event_calibration import calibrate_impact_score
from simworld.characters import (
    ensure_ruler_consort,
    get_character_bloodline_lifespan_delta,
    get_siblings,
    min_reproductive_age_for_subrace,
    update_social_network_5y,
    validate_family_consistency,
)
from simworld.civilizations import (
    CivilizationValidator,
    assign_settlement_identity_and_specialization,
    generate_specialized_settlement_name,
    get_settlement_specialization_food_bonus,
    realign_degraded_specializations_5y,
)
from simworld.config import SimulationConfig
from simworld.generation import (
    DeterministicSeedManager,
    GenerationContext,
    ProvenanceStore,
    build_default_generator_registry,
    build_default_template_registry,
)
from simworld.celestials import initialize_settlement_faith, update_divine_balance
from simworld.cultures import (
    celebrate_royal_funeral,
    initialize_cultures,
    update_cultures_5y,
)
from simworld.diplomacy import (
    apply_common_threat_boost,
    create_faction_for_settlement,
    envoy_lost,
    get_or_create_relation,
    resolve_envoy_arrival,
    step_diplomacy_phase,
    step_internal_politics,
    sync_factions_and_tiers,
)
from simworld.abilities import class_bonus, ensure_subclass
from simworld.dungeons import (
    create_living_dungeon_from_ruin,
    serialize_living_dungeons,
    step_dungeons_decadal,
)
from simworld.ecology import (
    apply_climate_shift_to_ecosystems,
    apply_disaster_to_ecology,
    deplete_zone_flora_from_disaster,
    get_eco_zone,
    get_fleshwart_growth_multiplier,
    get_settlement_eco_food_bonus,
    has_bluecap_winter_immunity,
    initialize_eco_zones,
    is_coastal_trade_blocked,
    sync_settlement_eco_defense,
    update_ecology,
)
from simworld.species import SPECIES_REGISTRY
from simworld.fiends import ensure_fiendish_factions, step_fiends_year
from simworld.festivals import (
    FESTIVAL_EVENT_TYPES,
    celebrate_royal_coronation,
    register_memorial_tradition,
    update_festivals_5y,
)
from simworld.guilds import (
    get_settlement_guild_food_bonus,
    initialize_guilds,
    serialize_settlement_guilds,
    update_guilds_5y,
)
from simworld.knowledge import (
    burn_archive_and_check_loss,
    check_global_tech_extinction,
    diffuse_knowledge_yearly,
    excavate_lost_tech_from_region,
    recompute_settlement_defense_only,
    recompute_settlement_derived_stats,
    research_settlement_knowledge,
)
from simworld.lichdom import try_lichdom_ritual, update_lichdom_year
from simworld.magic import (
    has_active_mythal,
    initialize_magic_ecosystem,
    sync_settlement_ley_and_mythal,
    update_magic_ecosystem_5y,
)
from simworld.migrations import (
    resolve_migrant_arrival,
    serialize_recent_migrations,
    trigger_crisis_refugees,
    update_migrations_5y,
)
from simworld.nobility import (
    begin_regency_if_minor,
    check_foreign_inheritance_claim_on_extinction,
    create_cadet_branch_house,
    ensure_noble_house,
    get_settlement_court_snapshot_fields,
    handle_succession_dispute_among_heirs,
    initialize_noble_houses,
    update_court_intrigue_5y,
)
from simworld.pantheon import (
    assign_initial_faith_for_settlement,
    get_settlement_domain_modifier,
    handle_mass_casualty_faith_shock,
    initialize_pantheon,
    update_pantheon_5y,
)
from simworld.planar import (
    initialize_planar_lords,
    settle_soul_contract_on_death,
    update_planar_politics_and_temptations_5y,
)
from simworld.corsairs import (
    get_faction_hired_mercenary_name,
    initialize_mercenary_companies,
    update_pirates_and_mercenaries_5y,
)
from simworld.wonders import (
    get_settlement_wonder_food_bonus,
    get_settlement_wonder_for_snapshot,
    handle_wonder_on_city_destroyed,
    update_great_wonders_5y,
)
from simworld.councils import (
    get_faction_trade_accord_bonus,
    get_settlement_council_snapshot_fields,
    update_world_councils_5y,
)
from simworld.afflictions import (
    get_settlement_affliction_snapshot_fields,
    update_supernatural_afflictions_5y,
)
from simworld.politics import (
    GovernmentForm,
    PoliticalProfile,
    PoliticalValidator,
    get_settlement_political_economy_bonus,
    is_elective_succession,
    update_politics_5y,
)
from simworld.religion import (
    update_religion_10y,
    validate_world_religions,
)
from simworld.arcane_research import (
    update_arcane_research_10y,
    validate_world_magical_discoveries,
)
from simworld.history import (
    HistoricalConsistencyValidator,
    MemoryKind,
    update_historical_consequences_10y,
    update_historical_memory_20y,
)
from simworld.landmarks import (
    apply_extreme_terrain_mutation,
    initialize_natural_landmarks,
    update_terrain_scars_5y,
)
from simworld.quests import generate_world_quests, serialize_active_quests
from simworld.models import (
    Biome,
    Character,
    DiplomacyStatus,
    EventLog,
    FactionTier,
    Journey,
    Region,
    Settlement,
    SettlementSnapshot,
    World,
    YearlySnapshot,
)
from simworld.races import (
    compute_annual_mortality,
    get_race_spec,
    step_emergent_races_decadal,
)
from simworld.shadow_orders import (
    get_settlement_shadow_cells,
    initialize_shadow_orders,
    update_shadow_orders,
)
from simworld.trade import (
    get_settlement_trade_food_modifier,
    has_bluecap_import_protection,
    serialize_active_trade_routes,
    serialize_settlement_trade_io,
    update_trade_routes,
)
from simworld.urban import (
    get_settlement_urban_food_bonus,
    initialize_urban_state,
    update_urban_development_5y,
)
from simworld.warfare import declare_war, step_war_declarations, step_war_resolution
from simworld.weave import (
    get_weave_settlement_modifiers,
    is_in_dead_magic_zone,
    is_spellplague_active,
    update_weave_year,
)
from simworld.maritime import (
    EmitFn,
    JourneyHandler,
    can_reach,
    launch_journey,
    meet_neighbours,
    near_coast,
    reachable_overseas_continents,
    serialize_active_journeys,
    serialize_faction_relations,
    travel,
    update_maritime,
)
from simworld.worldgen import (
    clamp,
    create_initial_world,
    create_region_for_tile,
    generate_house_name,
    generate_person_name,
    inherit_traits,
    random_traits,
    spawn_character,
)


@dataclass(slots=True)
class TickResult:
    """Lightweight structured summary returned by each single-year step_year() call."""

    year: int
    events: list[EventLog]
    snapshot: YearlySnapshot | None
    settlement_snapshots: list[SettlementSnapshot]
    migration_year: bool
    extinct: bool
    total_population: int
    active_settlements: int


@dataclass
class SimulationResult:
    world: World
    events: list[EventLog]
    snapshots: list[YearlySnapshot]
    settlement_snapshots: list[SettlementSnapshot]
    elapsed_seconds: float
    years_simulated: int
    outcome: str  # "SURVIVED" or "EXTINCTION"
    stats: dict[str, int | float | str] = field(default_factory=dict)


class SimulationEngine:
    """Runs the 4-phase yearly tick pipeline deterministically without UI dependencies."""

    def __init__(self, config: SimulationConfig) -> None:
        self.config = config
        self.canon: CanonRegistry = load_canon_with_overlay(
            config.canon_path,
            strict=config.canon_strict,
        )
        self.canon_validator: CanonValidator = CanonValidator(self.canon)
        self.seed_manager: DeterministicSeedManager = DeterministicSeedManager(
            master_seed=config.seed,
            worldgen_version=config.worldgen_version,
        )
        self.provenance: ProvenanceStore = ProvenanceStore()
        self.template_registry = build_default_template_registry()
        self.generator_registry = build_default_generator_registry()

        # Isolated deterministic RNG stream for the yearly simulation tick loop
        _, self.rng = self.seed_manager.rng_for(
            domain="simulation",
            generator_name="yearly_tick",
            generator_version=config.worldgen_version,
            scope_key="main",
        )

        self.world = World(
            year=1,
            seed=config.seed,
            canon_registry=self.canon,
            seed_manager=self.seed_manager,
            provenance=self.provenance,
        )
        gen_ctx = GenerationContext(
            world=self.world,
            seed_manager=self.seed_manager,
            provenance=self.provenance,
            canon_registry=self.canon,
            canon_validator=self.canon_validator,
            templates=self.template_registry,
            simulation_year=0,
            parameters={
                "map_width": config.map_width,
                "map_height": config.map_height,
                "geography_profile": config.geography_profile,
            },
        )
        self.generator_registry.run_pipeline(gen_ctx)
        initialize_natural_landmarks(self.world)
        self.worldgen_fingerprint: str = self.seed_manager.compute_fingerprint(
            self.generator_registry.version_manifest()
        )
        self.events: list[EventLog] = []
        self.snapshots: list[YearlySnapshot] = []
        self.settlement_snapshots: list[SettlementSnapshot] = []
        self._existing_houses: set[str] = set(self.world.house_founding_years.keys())
        self._dragonbond_attempts: int = 0
        self._dragonbond_forged_count: int = 0
        self._dragonbond_lost_count: int = 0
        self._migrations_triggered: int = 0
        self._wars_fought: int = 0
        self._expeditions_launched: int = 0
        self._settlements_razed: int = 0
        self._peak_population: int = 100
        self._peak_population_year: int = 1
        # Fast O(living) indices so 10,000-year runs stay constant-time per tick
        self._living_char_ids: set[int] = {
            cid for cid, c in self.world.characters.items() if c.alive
        }
        self._active_houses: set[str] = set(self.world.house_founding_years.keys())
        # Per-settlement cooldowns (settlement_id -> next allowed year)
        self._expedition_cd: dict[int, int] = {}
        self._bond_cd: dict[int, int] = {}
        self._war_cd: dict[int, int] = {}
        self._causality = CausalityTracker()
        self._pending_timeline_anchor_years: set[int] = {
            a.year
            for a in self.canon.anchors.values()
            if a.anchor_mode == AnchorMode.TIMELINE_EVENT and not a.triggered
        }
        self._initialized: bool = False
        self._ticks_completed: int = 0

    def export_state(self, *, include_history: bool = True) -> dict[str, object]:
        """Export complete engine & world state (including RNG, cooldowns, counters, indexes, causality).

        When ``include_history=False``, returns a lean ``format_version=2`` state without the
        append-only ``events``, ``snapshots``, and ``settlement_snapshots`` lists (stored incrementally
        by ``SessionStore``), recording boundary markers for exact rollback restoration.
        """
        state: dict[str, object] = {
            "format_version": 1 if include_history else 2,
            "config": self.config,
            "rng_state": self.rng.getstate(),
            "world": self.world,
            "events": self.events if include_history else [],
            "snapshots": self.snapshots if include_history else [],
            "settlement_snapshots": self.settlement_snapshots if include_history else [],
            "existing_houses": self._existing_houses,
            "dragonbond_attempts": self._dragonbond_attempts,
            "dragonbond_forged_count": self._dragonbond_forged_count,
            "dragonbond_lost_count": self._dragonbond_lost_count,
            "migrations_triggered": self._migrations_triggered,
            "wars_fought": self._wars_fought,
            "expeditions_launched": self._expeditions_launched,
            "settlements_razed": self._settlements_razed,
            "peak_population": self._peak_population,
            "peak_population_year": self._peak_population_year,
            "living_char_ids": self._living_char_ids,
            "active_houses": self._active_houses,
            "expedition_cd": self._expedition_cd,
            "bond_cd": self._bond_cd,
            "war_cd": self._war_cd,
            "causality": self._causality.to_state_dict(),
            "initialized": self._initialized,
            "ticks_completed": self._ticks_completed,
        }
        if not include_history:
            state["max_event_id"] = self.events[-1].id if self.events else 0
            state["max_snapshot_year"] = self.snapshots[-1].year if self.snapshots else -1
        return state

    @classmethod
    def from_state(cls, state: dict[str, object]) -> SimulationEngine:
        """Restore a SimulationEngine directly from an exported checkpoint state without replaying history."""
        version = int(state.get("format_version", 0))  # type: ignore[arg-type]
        if version not in (1, 2):
            raise ValueError(f"Unsupported engine checkpoint format_version: {version}")

        engine = cls.__new__(cls)
        engine.config = state["config"]  # type: ignore[assignment]
        engine.rng = random.Random()
        engine.rng.setstate(state["rng_state"])  # type: ignore[arg-type]
        engine.world = state["world"]  # type: ignore[assignment]
        if engine.world.eco_zones and engine.world.eco_zone_index:
            engine.world.eco_zone_index = {
                k: engine.world.eco_zones.get(z.id, z)
                for k, z in engine.world.eco_zone_index.items()
            }
        engine.events = list(state["events"])  # type: ignore[arg-type]
        engine.snapshots = list(state["snapshots"])  # type: ignore[arg-type]
        engine.settlement_snapshots = list(state["settlement_snapshots"])  # type: ignore[arg-type]
        engine._existing_houses = set(state["existing_houses"])  # type: ignore[arg-type]
        engine._dragonbond_attempts = int(state["dragonbond_attempts"])  # type: ignore[arg-type]
        engine._dragonbond_forged_count = int(state["dragonbond_forged_count"])  # type: ignore[arg-type]
        engine._dragonbond_lost_count = int(state["dragonbond_lost_count"])  # type: ignore[arg-type]
        engine._migrations_triggered = int(state["migrations_triggered"])  # type: ignore[arg-type]
        engine._wars_fought = int(state["wars_fought"])  # type: ignore[arg-type]
        engine._expeditions_launched = int(state["expeditions_launched"])  # type: ignore[arg-type]
        engine._settlements_razed = int(state["settlements_razed"])  # type: ignore[arg-type]
        engine._peak_population = int(state["peak_population"])  # type: ignore[arg-type]
        engine._peak_population_year = int(state["peak_population_year"])  # type: ignore[arg-type]
        engine._living_char_ids = set(state["living_char_ids"])  # type: ignore[arg-type]
        engine._active_houses = set(state["active_houses"])  # type: ignore[arg-type]
        engine._expedition_cd = dict(state["expedition_cd"])  # type: ignore[arg-type]
        engine._bond_cd = dict(state["bond_cd"])  # type: ignore[arg-type]
        engine._war_cd = dict(state["war_cd"])  # type: ignore[arg-type]
        engine._causality = CausalityTracker.from_state_dict(state["causality"])  # type: ignore[arg-type]
        engine._initialized = bool(state["initialized"])
        engine._ticks_completed = int(state["ticks_completed"])  # type: ignore[arg-type]
        if isinstance(engine.world.canon_registry, CanonRegistry):
            engine.canon = engine.world.canon_registry
        else:
            engine.canon = load_canon_with_overlay(
                engine.config.canon_path,
                strict=engine.config.canon_strict,
            )
            engine.world.canon_registry = engine.canon
        engine.canon_validator = CanonValidator(engine.canon)
        if isinstance(engine.world.seed_manager, DeterministicSeedManager):
            engine.seed_manager = engine.world.seed_manager
        else:
            engine.seed_manager = DeterministicSeedManager(
                master_seed=engine.config.seed,
                worldgen_version=engine.config.worldgen_version,
            )
            engine.world.seed_manager = engine.seed_manager
        if isinstance(engine.world.provenance, ProvenanceStore):
            engine.provenance = engine.world.provenance
        else:
            engine.provenance = ProvenanceStore()
            engine.world.provenance = engine.provenance
        engine.template_registry = build_default_template_registry()
        engine.generator_registry = build_default_generator_registry()
        engine.worldgen_fingerprint = engine.seed_manager.compute_fingerprint(
            engine.generator_registry.version_manifest()
        )
        engine._pending_timeline_anchor_years = {
            a.year
            for a in engine.canon.anchors.values()
            if a.anchor_mode == AnchorMode.TIMELINE_EVENT and not a.triggered
        }
        return engine

    def _emit(
        self,
        event_type: str,
        impact_score: int,
        summary: str,
        actor_ids: list[int] | None = None,
        settlement_id: int | None = None,
        cause_event_id: int | None = None,
        cause_relation: str | None = None,
    ) -> EventLog:
        calibrated_impact = calibrate_impact_score(event_type, impact_score, summary)
        ev = EventLog(
            id=len(self.events) + 1,
            year=self.world.year,
            event_type=event_type,
            impact_score=calibrated_impact,
            actor_ids=actor_ids or [],
            settlement_id=settlement_id,
            summary=summary,
        )
        self._causality.link_event(ev, explicit_cause_id=cause_event_id, explicit_relation=cause_relation)
        self.events.append(ev)
        if event_type != "CHARACTER_CHANGED":
            react_character_to_event(self.world, event_type, actor_ids, settlement_id, self.rng, self._emit)
        return ev

    def initialize(self) -> None:
        """Perform idempotent Year-1 arrival bootstrap and initial snapshot."""
        if self._initialized:
            return
        self.world.year = 1
        initialize_planar_lords(self.world)
        initialize_mercenary_companies(self.world)
        first_settlement = self.world.settlements[1]
        founder = self.world.characters[first_settlement.ruler_id]
        native_summary = ", ".join(
            f"{s.name} ({get_race_spec(s.subrace_id).subrace})"
            for s in self.world.settlements.values()
            if s.id != 1
        )
        ev = self._emit(
            event_type="HUMAN_ARRIVAL",
            impact_score=9,
            actor_ids=[founder.id],
            settlement_id=first_settlement.id,
            summary=(
                f"100 Outsider Humans led by {founder.name} of House {founder.house} were cast into "
                f"this world at {first_settlement.name}, entering a continent already inhabited by "
                f"{native_summary}."
            ),
        )
        if self.config.enable_canon_anchors:
            for anchor in self.canon.anchors_for_year(1, mode=AnchorMode.YEAR_ZERO):
                if anchor.event_type == "HUMAN_ARRIVAL" and not anchor.triggered:
                    anchor.triggered = True
                    anchor.triggered_event_id = ev.id
        self._record_snapshot(migration_year=False)
        self._initialized = True

    def _trigger_historical_anchors_for_year(self) -> None:
        """Emit any untriggered canonical TIMELINE_EVENT anchors scheduled for the current year."""
        if not self.config.enable_canon_anchors:
            return
        if self.world.year not in self._pending_timeline_anchor_years:
            return
        for anchor in self.canon.anchors_for_year(self.world.year, mode=AnchorMode.TIMELINE_EVENT):
            if anchor.triggered:
                continue
            summary = anchor.summary or f"CANONICAL HISTORICAL ANCHOR: {anchor.name} (Year {anchor.year})."
            ev = self._emit(
                event_type=anchor.event_type,
                impact_score=anchor.impact_score,
                actor_ids=[],
                settlement_id=None,
                summary=summary,
            )
            anchor.triggered = True
            anchor.triggered_event_id = ev.id
        self._pending_timeline_anchor_years.discard(self.world.year)

    def step_year(self, capture_snapshot: bool | None = None) -> TickResult:
        """Advance the simulation by exactly one year (1 tick = 1 year).

        Auto-initializes Year-1 arrival state on the first call if ``initialize()``
        has not been invoked yet. Respects ``config.snapshot_interval`` by default,
        or forces/suppresses snapshot capture when ``capture_snapshot`` is explicitly
        passed (e.g. ``capture_snapshot=True`` for live per-year streaming buffers).
        """
        if self.world.extinct:
            return TickResult(
                year=self.world.year,
                events=[],
                snapshot=None,
                settlement_snapshots=[],
                migration_year=False,
                extinct=True,
                total_population=0,
                active_settlements=0,
            )

        event_start_idx = len(self.events)
        snap_start_idx = len(self.snapshots)
        ssnap_start_idx = len(self.settlement_snapshots)

        if not self._initialized:
            self.initialize()

        target_year = self._ticks_completed + 1
        self.world.year = target_year

        self._trigger_historical_anchors_for_year()
        migration_year = self._run_year_pipeline()

        living = self.world.living_settlements()
        total_pop = sum(s.population for s in living)
        if total_pop > self._peak_population:
            self._peak_population = total_pop
            self._peak_population_year = target_year

        if capture_snapshot is not None:
            should_snapshot = capture_snapshot
        else:
            should_snapshot = (
                target_year % self.config.snapshot_interval == 0
                or migration_year
                or self.world.extinct
                or target_year == self.config.years
            )

        if should_snapshot and (not self.snapshots or self.snapshots[-1].year != target_year):
            self._record_snapshot(migration_year=migration_year)

        self._ticks_completed = target_year

        tick_snapshot = self.snapshots[-1] if len(self.snapshots) > snap_start_idx else None
        tick_settlement_snapshots = (
            self.settlement_snapshots[ssnap_start_idx:]
            if len(self.settlement_snapshots) > ssnap_start_idx
            else []
        )

        return TickResult(
            year=target_year,
            events=self.events[event_start_idx:],
            snapshot=tick_snapshot,
            settlement_snapshots=tick_settlement_snapshots,
            migration_year=migration_year,
            extinct=self.world.extinct,
            total_population=total_pop,
            active_settlements=len(living),
        )

    def run(self) -> SimulationResult:
        """Execute the full simulation up to config.years or early continent extinction."""
        t0 = time.perf_counter()
        self.initialize()
        for _ in range(self.config.years):
            tick = self.step_year()
            if tick.extinct:
                break
        return self.finalize(elapsed_seconds=time.perf_counter() - t0)

    def finalize(self, elapsed_seconds: float = 0.0) -> SimulationResult:
        """Assemble aggregate stats and build a SimulationResult from current engine state."""
        elapsed = elapsed_seconds
        outcome = "EXTINCTION" if self.world.extinct else "SURVIVED"
        living = self.world.living_settlements()
        final_pop = self.world.total_population()
        avg_tech = round(sum(s.tech_level for s in living) / len(living), 2) if living else 0.0
        consistency_report = HistoricalConsistencyValidator.validate_timeline(self.world, self.events)

        stats: dict[str, int | float | str] = {
            "seed": self.config.seed,
            "outcome": outcome,
            "years_simulated": self.world.year,
            "final_population": final_pop,
            "peak_population": self._peak_population,
            "peak_population_year": self._peak_population_year,
            "active_settlements": len(living),
            "total_settlements_founded": len(self.world.settlements),
            "settlements_razed": self._settlements_razed,
            "discovered_regions": sum(1 for r in self.world.regions.values() if r.discovered),
            "avg_tech_level": avg_tech,
            "migrations_triggered": self._migrations_triggered,
            "dragonbond_attempts": self._dragonbond_attempts,
            "dragonbond_forged": self._dragonbond_forged_count,
            "dragonbond_lost": self._dragonbond_lost_count,
            "active_dragonbond_houses": len(self.world.dragonbond_houses),
            "total_houses": len(self.world.house_founding_years),
            "total_characters": len(self.world.characters),
            "expeditions_launched": self._expeditions_launched,
            "wars_fought": len(self.world.wars),
            "active_factions": len(self.world.living_factions()),
            "total_factions": len(self.world.factions),
            "archives_burned": sum(1 for e in self.events if e.event_type == "ARCHIVE_BURNED"),
            "techs_lost": sum(1 for e in self.events if e.event_type == "TECH_LOST"),
            "techs_rediscovered": sum(1 for e in self.events if e.event_type == "TECH_REDISCOVERED"),
            "currently_lost_techs": len(self.world.lost_techs),
            "emerged_races": ",".join(sorted(self.world.emerged_races)) or "none",
            "emergent_events": sum(
                1 for e in self.events if e.event_type in ("EMERGENT_RACE_BORN", "HYBRID_SETTLEMENT_FOUNDED")
            ),
            "abyssal_rifts_opened": len(self.world.abyssal_rifts),
            "infernal_pacts_signed": len(self.world.infernal_pacts),
            "blood_war_clashes": sum(1 for e in self.events if e.event_type == "BLOOD_WAR_CLASH"),
            "extinct_species": ",".join(sorted(self.world.extinct_species)) or "none",
            "extinct_species_count": len(self.world.extinct_species),
            "domestications": sum(1 for e in self.events if e.event_type == "FAUNA_DOMESTICATED"),
            "apex_rampages": sum(1 for e in self.events if e.event_type == "APEX_RAMPAGE"),
            "trade_blockades": sum(1 for e in self.events if e.event_type == "TRADE_ROUTE_BLOCKED"),
            "corpse_bomb_outbreaks": sum(1 for e in self.events if e.event_type == "CORPSE_BOMB_OUTBREAK"),
            "deforestation_crises": sum(1 for e in self.events if e.event_type == "DEFORESTATION_CRISIS"),
            "species_migrations": sum(1 for e in self.events if e.event_type == "SPECIES_MIGRATION"),
            "magical_mutations": sum(1 for e in self.events if e.event_type == "MAGICAL_MUTATION"),
            "ecological_cascades": sum(1 for e in self.events if e.event_type == "ECOLOGICAL_CASCADE"),
            "climate_shift_stresses": sum(1 for e in self.events if e.event_type == "CLIMATE_SHIFT_STRESS"),
            "species_catalog_count": len(SPECIES_REGISTRY.list_species()),
            "chosen_anointed": sum(1 for e in self.events if e.event_type == "DIVINE_CHOSEN_ANOINTED"),
            "celestial_descents": sum(1 for e in self.events if e.event_type == "CELESTIAL_HOST_DESCENDED"),
            "lands_purified": sum(1 for e in self.events if e.event_type == "LAND_PURIFIED"),
            "holy_wars": sum(1 for e in self.events if e.event_type == "HOLY_WAR_DECLARED"),
            "spellplagues": self.world.spellplague_count,
            "dead_magic_zones": len(self.world.dead_magic_zones),
            "forbidden_rituals_succeeded": sum(1 for e in self.events if e.event_type == "FORBIDDEN_RITUAL_SUCCEEDED"),
            "final_weave_stability": round(self.world.weave_stability, 1),
            "liches_ascended": self.world.liches_ascended,
            "liches_destroyed": self.world.liches_destroyed,
            "lich_reformations": sum(1 for e in self.events if e.event_type == "LICH_REFORMED"),
            "necropolises_risen": sum(1 for e in self.events if e.event_type == "NECROPOLIS_RISEN"),
            "longest_lich_reign": max(
                (
                    ((c.death_year if c.death_year is not None else self.world.year) - c.lich_year)
                    for c in self.world.characters.values()
                    if c.is_lich and c.lich_year is not None
                ),
                default=0,
            ),
            "shadow_ops": sum(o.ops_executed for o in self.world.shadow_orders.values()),
            "shadow_purges": sum(o.cells_purged for o in self.world.shadow_orders.values()),
            "harper_rescues": sum(1 for e in self.events if e.event_type == "HARPER_RESCUE"),
            "zhentarim_contracts": sum(1 for e in self.events if e.event_type == "ZHENTARIM_MERCENARIES"),
            "enclave_interventions": sum(1 for e in self.events if e.event_type == "ENCLAVE_INTERVENTION"),
            "cult_whispers": sum(1 for e in self.events if e.event_type == "CULT_WHISPER"),
            "parties_formed": len(self.world.adventuring_parties),
            "quests_completed": sum(1 for e in self.events if e.event_type == "QUEST_COMPLETED"),
            "party_tpks": sum(1 for e in self.events if e.event_type == "PARTY_TPK"),
            "heroes_retired": sum(1 for e in self.events if e.event_type == "HERO_RETIRED"),
            "quests_posted": len(self.world.quests),
            "quests_escalated": sum(1 for e in self.events if e.event_type == "QUEST_ESCALATED"),
            "quests_expired": sum(1 for q in self.world.quests.values() if q.status == "EXPIRED"),
            "artifacts_forged": len(self.world.artifacts),
            "artifacts_looted": sum(a.times_looted for a in self.world.artifacts.values()),
            "artifacts_buried": sum(a.times_buried for a in self.world.artifacts.values()),
            "artifacts_rediscovered": sum(a.times_rediscovered for a in self.world.artifacts.values()),
            "longest_artifact_burial": max(
                (
                    max(
                        a.longest_burial_years,
                        (self.world.year - a.buried_year) if (a.status == "BURIED" and a.buried_year is not None) else 0,
                    )
                    for a in self.world.artifacts.values()
                ),
                default=0,
            ),
            "trade_routes_total": len(self.world.trade_routes),
            "trade_routes_active": sum(1 for r in self.world.trade_routes.values() if r.status == "ACTIVE"),
            "trade_disruptions": sum(r.disruptions_count for r in self.world.trade_routes.values()),
            "trade_supply_shocks": sum(1 for e in self.events if e.event_type == "TRADE_SUPPLY_SHOCK"),
            "trade_wars": sum(1 for e in self.events if e.event_type == "TRADE_WAR_DECLARED"),
            "trade_smuggling": sum(1 for e in self.events if e.event_type == "ZHENTARIM_SMUGGLING"),
            "dungeons_created": len(self.world.dungeons),
            "dungeons_delved": sum(d.delves_count for d in self.world.dungeons.values()),
            "dungeons_depleted": sum(1 for d in self.world.dungeons.values() if d.status == "DEPLETED"),
            "dungeon_threats_awakened": sum(1 for d in self.world.dungeons.values() if d.sealed_threat_awakened),
            "deities_fallen": sum(1 for e in self.events if e.event_type == "DEITY_FALLEN"),
            "mortal_ascensions": sum(1 for e in self.events if e.event_type == "MORTAL_ASCENSION"),
            "faith_schisms": sum(1 for e in self.events if e.event_type == "FAITH_SCHISM"),
            "apocalyptic_cults_born": sum(1 for e in self.events if e.event_type == "APOCALYPTIC_CULT_BORN"),
            "faith_conversions": sum(1 for e in self.events if e.event_type == "FAITH_CONVERTED"),
            "greater_deities": sum(1 for d in self.world.pantheon.values() if d.divine_rank == "GREATER"),
            "academies_founded": sum(1 for e in self.events if e.event_type == "MAGICAL_ACADEMY_FOUNDED"),
            "arcane_orders_founded": len(self.world.arcane_orders),
            "mythals_woven": sum(1 for e in self.events if e.event_type == "MYTHAL_WOVEN"),
            "mythals_shattered": sum(1 for e in self.events if e.event_type == "MYTHAL_SHATTERED"),
            "wild_magic_zones": len(self.world.wild_magic_zones),
            "wild_surges": sum(z.surges_count for z in self.world.wild_magic_zones.values()),
            "mage_migrations": sum(1 for e in self.events if e.event_type == "MAGE_MIGRATION"),
            "avg_arcane_level": round(sum(s.arcane_level for s in living) / len(living), 2) if living else 0.0,
            "guilds_founded": len(self.world.guilds),
            "guilds_active": sum(1 for g in self.world.guilds.values() if g.active),
            "guild_assassinations": sum(1 for e in self.events if e.event_type == "GUILD_ASSASSINATION"),
            "guild_defiances": sum(1 for e in self.events if e.event_type == "GUILD_DEFIANCE"),
            "guild_leverages": sum(1 for e in self.events if e.event_type == "GUILD_LEVERAGE"),
            "guild_wars": sum(1 for e in self.events if e.event_type == "GUILD_WAR"),
            "guild_alliances": sum(1 for e in self.events if e.event_type == "GUILD_ALLIANCE"),
            "cities_count": sum(1 for s in living if s.urban_tier == "City"),
            "towns_count": sum(1 for s in living if s.urban_tier == "Town"),
            "villages_count": sum(1 for s in living if s.urban_tier == "Village"),
            "hamlets_count": sum(1 for s in living if s.urban_tier == "Hamlet"),
            "settlement_upgrades": sum(1 for e in self.events if e.event_type == "SETTLEMENT_UPGRADED"),
            "buildings_constructed": sum(1 for e in self.events if e.event_type == "BUILDING_CONSTRUCTED"),
            "wonders_completed": self.world.wonders_completed_total,
            "wonders_razed": self.world.wonders_razed_total,
            "councils_convened": len(self.world.world_councils),
            "treaties_ratified": len(self.world.multilateral_treaties),
            "treaty_violations": self.world.treaty_violations_total,
            "vampires_turned": self.world.vampires_turned_total,
            "lycans_cursed": self.world.lycans_cursed_total,
            "afflictions_cured": self.world.afflictions_cured_total,
            "terrain_scars_total": len(self.world.terrain_scars),
            "map_landmarks_total": len(self.world.map_landmarks),
            "noble_houses_total": len(self.world.noble_houses),
            "marriages_forged": sum(1 for e in self.events if e.event_type == "MARRIAGE_ALLIANCE"),
            "regencies_begun": sum(1 for e in self.events if e.event_type == "REGENCY_BEGUN"),
            "regent_usurpations": sum(1 for e in self.events if e.event_type == "REGENT_USURPATION"),
            "succession_disputes": sum(1 for e in self.events if e.event_type == "SUCCESSION_DISPUTE"),
            "inheritances_claimed": sum(1 for e in self.events if e.event_type == "INHERITANCE_CLAIMED"),
            "court_assassinations": sum(1 for e in self.events if e.event_type == "COURT_ASSASSINATION"),
            "house_rivalries": sum(1 for e in self.events if e.event_type == "HOUSE_RIVALRY"),
            "migration_waves_total": len(self.world.migration_waves),
            "refugees_war": sum(1 for w in self.world.migration_waves.values() if w.cause == "WAR" and w.accepted),
            "refugees_disaster": sum(1 for w in self.world.migration_waves.values() if w.cause == "DISASTER" and w.accepted),
            "persecution_exoduses": sum(1 for w in self.world.migration_waves.values() if w.cause == "DISCRIMINATION" and w.accepted),
            "economic_migrations": sum(1 for w in self.world.migration_waves.values() if w.cause == "ECONOMIC" and w.accepted),
            "cultural_exchanges": sum(1 for w in self.world.migration_waves.values() if w.cultural_exchange),
            "refugees_turned_away": sum(1 for w in self.world.migration_waves.values() if not w.accepted),
            "total_migrants_moved": sum(w.migrants_count for w in self.world.migration_waves.values() if w.accepted),
            "ancient_civs_total": len(self.world.ancient_civilizations),
            "languages_deciphered": sum(1 for c in self.world.ancient_civilizations.values() if c.language_deciphered),
            "ancient_secrets_unlocked": sum(1 for c in self.world.ancient_civilizations.values() if c.secret_unlocked),
            "ancient_backfires": sum(c.backfires_count for c in self.world.ancient_civilizations.values()),
            "festivals_total": sum(1 for e in self.events if e.event_type in FESTIVAL_EVENT_TYPES),
            "harvest_festivals": sum(1 for e in self.events if e.event_type == "HARVEST_FESTIVAL"),
            "religious_festivals": sum(1 for e in self.events if e.event_type == "RELIGIOUS_FESTIVAL"),
            "royal_weddings": sum(1 for e in self.events if e.event_type == "ROYAL_WEDDING"),
            "royal_coronations": sum(1 for e in self.events if e.event_type == "ROYAL_CORONATION"),
            "memorial_days": sum(1 for e in self.events if e.event_type == "MEMORIAL_DAY"),
            "civic_traditions_count": sum(len(s.civic_traditions) for s in living),
            "cultures_total": len(self.world.cultures),
            "cultures_living": sum(1 for c in self.world.cultures.values() if c.extinct_year is None),
            "cultures_hybridized": sum(1 for e in self.events if e.event_type == "CULTURE_HYBRIDIZED"),
            "cultures_diverged": sum(1 for e in self.events if e.event_type == "CULTURE_DIVERGED"),
            "cultural_shifts": sum(1 for e in self.events if e.event_type == "CULTURE_SHIFTED"),
            "royal_funerals": sum(1 for e in self.events if e.event_type == "ROYAL_FUNERAL"),
            "languages_total": len(self.world.languages),
            "languages_living": sum(
                1 for lg in self.world.languages.values() if getattr(lg, "extinct_year", None) is None
            ),
            "languages_creole": sum(
                1 for lg in self.world.languages.values() if getattr(lg, "is_creole", False)
            ),
            "language_evolutions": sum(1 for e in self.events if e.event_type == "LANGUAGE_EVOLVED"),
            "language_families_count": len(
                {getattr(lg, "family_name", "") for lg in self.world.languages.values() if getattr(lg, "family_name", "")}
            ),
            "causal_links_total": self._causality.linked_count,
            "causal_chains_count": len(self._causality.root_ids_with_children),
            "longest_causal_chain": self._causality.max_chain_depth,
            "canon_entities": len(self.canon.entities),
            "canon_anchors": len(self.canon.anchors),
            "canon_checks_passed": self.canon.checks_passed,
            "canon_violations_blocked": self.canon.violations_blocked,
            "worldgen_version": self.seed_manager.worldgen_version,
            "worldgen_fingerprint": self.worldgen_fingerprint,
            "provenance_records": len(self.provenance.records),
            "civilization_polity_counts": {
                t.value: sum(1 for f in self.world.factions.values() if f.alive and not f.is_planar and f.tier == t)
                for t in FactionTier
            },
            "civilization_specializations": {
                sp: sum(1 for s in living if s.specialization == sp)
                for sp in sorted({s.specialization for s in living})
            },
            "total_urban_districts": sum(len(s.urban_districts) for s in living),
            "civilization_validation_valid": CivilizationValidator.validate_world_civilizations(self.world).valid,
            "social_relationships_total": len(self.world.social_network),
            "social_relationships_active": sum(
                1 for r in self.world.social_network.values() if getattr(r, "active", False)
            ),
            "family_consistency_valid": len(validate_family_consistency(self.world)) == 0,
            "cadet_branches_count": sum(
                1 for nh in self.world.noble_houses.values() if nh.parent_house_name is not None
            ),
            "hereditary_traits_bearers": sum(
                1 for c in self.world.characters.values() if c.hereditary_traits
            ),
            "ambitions_fulfilled_total": sum(
                len(c.completed_ambitions) for c in self.world.characters.values()
            ),
            "epithets_earned_total": sum(
                1 for c in self.world.characters.values() if c.epithet
            ),
            "complexes_and_flaws_bearers": sum(
                1 for c in self.world.characters.values() if c.flaws
            ),
            "planar_lords_total": len(self.world.planar_lords),
            "soul_contracts_total": len(self.world.soul_contracts),
            "planar_coups_total": self.world.planar_coups_count,
            "divine_tyrannies_total": self.world.divine_tyrannies_count,
            "cambions_born": self.world.cambions_born,
            "pirate_havens_total": len(self.world.pirate_havens),
            "pirate_raids_total": self.world.pirate_raids_total,
            "mercenary_companies_total": len(self.world.mercenary_companies),
            "mercenary_betrayals_total": self.world.mercenary_betrayals_total,
            "government_form_counts": {
                gf.value: sum(
                    1
                    for f in self.world.living_factions()
                    if isinstance(f.political_profile, PoliticalProfile)
                    and f.political_profile.government_form == gf
                )
                for gf in GovernmentForm
            },
            "political_institutions_total": sum(
                len(f.political_profile.institutions)
                for f in self.world.living_factions()
                if isinstance(f.political_profile, PoliticalProfile)
            ),
            "political_validation_valid": PoliticalValidator.validate_world_politics(self.world).valid,
            "religious_institutions_total": len(self.world.religious_institutions),
            "regional_practices_total": len(self.world.regional_practices),
            "doctrine_variations_total": len(self.world.doctrine_variations),
            "arcane_institutions_total": len(self.world.arcane_institutions),
            "magical_discoveries_total": len(self.world.magical_discoveries),
            "forbidden_experiments_total": sum(
                1 for d in self.world.magical_discoveries.values() if getattr(d, "is_forbidden", False)
            ),
            "religion_canon_valid": validate_world_religions(self.world)["valid"],
            "magic_law_valid": validate_world_magical_discoveries(self.world)["valid"],
            "ancient_settlements_total": len(self.world.ancient_settlements),
            "ancient_provenance_valid": validate_ancient_provenance(self.world)["valid"],
            "historical_consequences_total": len(self.world.historical_consequences),
            "historical_memories_total": len(self.world.historical_memories),
            "historical_legends_total": sum(
                1 for m in self.world.historical_memories.values() if getattr(m, "kind", None) == MemoryKind.HERO_LEGEND
            ),
            "historical_misinterpretations_total": sum(
                1 for m in self.world.historical_memories.values() if getattr(m, "distorted", False)
            ),
            "historical_consistency_valid": consistency_report.valid,
            "historical_consistency_issues_count": len(consistency_report.issues),
            "total_events": len(self.events),
            "major_events": sum(1 for e in self.events if e.impact_score >= 7),
            "elapsed_seconds": round(elapsed, 4),
        }

        return SimulationResult(
            world=self.world,
            events=self.events,
            snapshots=self.snapshots,
            settlement_snapshots=self.settlement_snapshots,
            elapsed_seconds=elapsed,
            years_simulated=self.world.year,
            outcome=outcome,
            stats=stats,
        )

    def _record_snapshot(self, migration_year: bool) -> None:
        living = self.world.living_settlements()
        total_pop = sum(s.population for s in living)
        avg_tech = round(sum(s.tech_level for s in living) / len(living), 3) if living else 0.0
        total_food = round(sum(s.food for s in living), 1)
        self.snapshots.append(
            YearlySnapshot(
                year=self.world.year,
                total_population=total_pop,
                active_settlements=len(living),
                avg_tech_level=avg_tech,
                dragonbond_houses=len(self.world.dragonbond_houses),
                total_food=total_food,
                dragon_population=self.world.dragon_population,
                active_rifts=sum(1 for r in self.world.abyssal_rifts.values() if r.active),
                weave_stability=round(self.world.weave_stability, 1),
                spellplague_active=is_spellplague_active(self.world),
                migration_year=migration_year,
                active_parties=serialize_active_parties(self.world),
                active_quests=serialize_active_quests(self.world),
                active_trade_routes=serialize_active_trade_routes(self.world),
                living_dungeons=serialize_living_dungeons(self.world),
                active_migrations=serialize_recent_migrations(self.world),
                active_journeys=serialize_active_journeys(self.world),
                faction_relations=serialize_faction_relations(self.world),
            )
        )
        # Capture per-settlement states (active + recently razed within 80y so ruins fade naturally)
        yr = self.world.year
        for s in self.world.settlements.values():
            if not s.alive and (s.destroyed_year is None or yr - s.destroyed_year > 80):
                continue
            ruler = self.world.characters.get(s.ruler_id) if s.ruler_id else None
            house = ruler.house if ruler else "Unclaimed"
            ruler_name = ruler.name if ruler else "None"
            fac = self.world.factions.get(s.faction_id)
            t_imps, t_exps = serialize_settlement_trade_io(self.world, s.id) if s.alive else ([], [])
            married_h, rival_h, claims_cnt = (
                get_settlement_court_snapshot_fields(self.world, s, house)
                if s.alive
                else ([], [], 0)
            )
            self.settlement_snapshots.append(
                SettlementSnapshot(
                    year=yr,
                    settlement_id=s.id,
                    name=s.name,
                    x=s.x,
                    y=s.y,
                    population=s.population if s.alive else 0,
                    house=house,
                    ruler_name=ruler_name,
                    tech_level=round(s.tech_level, 2),
                    biome=s.biome.value,
                    is_danger_zone=s.is_danger_zone,
                    dragon_shielded=self.world.settlement_is_dragon_shielded(s) if s.alive else False,
                    status="active" if s.alive else "destroyed",
                    faction_name=fac.name if fac else "Independent",
                    has_archive=s.has_archive if s.alive else False,
                    known_techs_count=len(s.known_techs) if s.alive else 0,
                    race=s.race,
                    subrace_id=s.subrace_id,
                    is_lich_ruled=bool(s.alive and ruler and ruler.alive and ruler.is_lich),
                    undead_ratio=round(s.undead_ratio, 3) if s.alive else 0.0,
                    shadow_cells=get_settlement_shadow_cells(self.world, s.id) if s.alive else [],
                    ruler_id=ruler.id if ruler else None,
                    ruler_class=ruler.dnd_class if ruler else "Fighter",
                    ruler_level=ruler.level if ruler else 1,
                    artifacts=serialize_settlement_artifacts(self.world, s.id) if s.alive else [],
                    trade_imports=t_imps,
                    trade_exports=t_exps,
                    trade_shock_years=s.trade_shock_years if s.alive else 0,
                    trade_unrest=round(s.trade_unrest, 1) if s.alive else 0.0,
                    dominant_faith_id=s.dominant_faith_id if s.alive else None,
                    faith_sect=s.faith_sect if s.alive else None,
                    faith_devotion=round(s.faith_devotion, 2) if s.alive else 0.0,
                    is_apocalyptic_cult=s.is_apocalyptic_cult if s.alive else False,
                    apocalyptic_cult_name=s.apocalyptic_cult_name if s.alive else None,
                    arcane_level=round(s.arcane_level, 2) if s.alive else 0.0,
                    ley_flux=round(s.ley_flux, 2) if s.alive else 0.0,
                    academy_name=s.academy_name if (s.alive and s.has_academy) else None,
                    arcane_order_name=(
                        self.world.arcane_orders[s.arcane_order_id].name
                        if (s.alive and s.arcane_order_id and s.arcane_order_id in self.world.arcane_orders)
                        else None
                    ),
                    has_mythal=bool(s.alive and s.has_mythal),
                    mythal_name=s.mythal_name if (s.alive and s.has_mythal) else None,
                    guilds=serialize_settlement_guilds(self.world, s.id) if s.alive else [],
                    urban_tier=s.urban_tier if s.alive else "Ruins",
                    buildings=sorted(s.buildings) if s.alive else [],
                    regent_name=s.regent_name if s.alive else None,
                    regent_house=s.regent_house if s.alive else None,
                    married_houses=married_h,
                    rival_houses=rival_h,
                    claims_count=claims_cnt,
                    diaspora=dict(s.diaspora) if s.alive else {},
                    cultural_diversity=round(s.cultural_diversity, 3) if s.alive else 0.0,
                    refugee_strain_years=s.refugee_strain_years if s.alive else 0,
                    ancient_secrets=sorted(s.ancient_secrets) if s.alive else [],
                    deciphered_languages=sorted(s.deciphered_languages) if s.alive else [],
                    civic_traditions=list(s.civic_traditions) if s.alive else [],
                    last_festival=(
                        f"{s.last_festival_name} (Y{s.last_festival_year})"
                        if (s.alive and s.last_festival_name)
                        else None
                    ),
                    culture_id=s.culture_id if s.alive else None,
                    culture_name=(
                        self.world.cultures[s.culture_id].name
                        if (s.alive and s.culture_id and s.culture_id in self.world.cultures)
                        else None
                    ),
                    ruler_epithet=ruler.epithet if (s.alive and ruler) else None,
                    ruler_personality_traits=(
                        [
                            PERSONALITY_TRAIT_CATALOG[t].label
                            for t in ruler.personality_traits
                            if t in PERSONALITY_TRAIT_CATALOG
                        ]
                        if (s.alive and ruler)
                        else []
                    ),
                    ruler_ambition=(
                        AMBITION_CATALOG[ruler.ambition_id].label
                        if (s.alive and ruler and ruler.ambition_id and ruler.ambition_id in AMBITION_CATALOG and ruler.ambition_status == "ACTIVE")
                        else None
                    ),
                    ruler_ambition_progress=(
                        round(ruler.ambition_progress, 1)
                        if (s.alive and ruler and ruler.ambition_id and ruler.ambition_status == "ACTIVE")
                        else 0.0
                    ),
                    ruler_flaws=(
                        [
                            FLAW_CATALOG[f].label
                            for f in ruler.flaws
                            if f in FLAW_CATALOG
                        ]
                        if (s.alive and ruler)
                        else []
                    ),
                    has_infernal_pact=bool(s.alive and s.has_infernal_pact),
                    divine_tyranny=bool(s.alive and s.divine_tyranny_until >= yr),
                    divine_tyranny_lord=s.divine_tyranny_lord if (s.alive and s.divine_tyranny_until >= yr) else None,
                    angelic_sanctuary=bool(s.alive and s.angelic_sanctuary_until >= yr),
                    ruler_planar_mark=ruler.planar_mark if (s.alive and ruler) else None,
                    ruler_planar_patron=ruler.planar_patron_name if (s.alive and ruler) else None,
                    is_pirate_republic=bool(s.alive and s.is_pirate_republic),
                    is_mercenary_principality=bool(s.alive and s.is_mercenary_principality),
                    pirate_threat=bool(s.alive and s.pirate_raid_until >= yr),
                    hired_mercenary_name=(
                        get_faction_hired_mercenary_name(self.world, s.faction_id)
                        if s.alive
                        else None
                    ),
                    **dict(
                        zip(
                            ("wonder_name", "wonder_archetype", "wonder_status", "wonder_progress"),
                            get_settlement_wonder_for_snapshot(self.world, s.id)
                            if (s.alive and self.world.great_wonders)
                            else (None, None, None, 0.0),
                        )
                    ),
                    **dict(
                        zip(
                            ("active_treaties_count", "is_rogue_state", "hosted_council_name"),
                            get_settlement_council_snapshot_fields(self.world, s.id, s.faction_id)
                            if (s.alive and (self.world.world_councils or self.world.multilateral_treaties))
                            else (0, False, None),
                        )
                    ),
                    **dict(
                        zip(
                            (
                                "is_night_court",
                                "lycan_outbreak",
                                "is_lycan_hold",
                                "hunter_order_name",
                                "ruler_affliction",
                                "ruler_affliction_hidden",
                            ),
                            get_settlement_affliction_snapshot_fields(self.world, s, ruler)
                            if s.alive
                            else (False, False, False, None, None, False),
                        )
                    ),
                )
            )

    def _register_character(self, c: Character) -> None:
        self._living_char_ids.add(c.id)
        self._active_houses.add(c.house)
        self._existing_houses.add(c.house)
        self.world.house_founding_years.setdefault(c.house, self.world.year)
        ensure_noble_house(
            self.world,
            c.house,
            race=c.race,
            founded_year=self.world.house_founding_years.get(c.house, self.world.year),
        )

    def _journey_handlers(self) -> dict[str, JourneyHandler]:
        return {
            "COLONISTS": self._on_colonists_arrive,
            "MIGRANTS": resolve_migrant_arrival,
            "ENVOY": resolve_envoy_arrival,
            "ENVOY:LOST": envoy_lost,
        }

    def _on_colonists_arrive(self, world: World, j: Journey, rng: random.Random, emit: EmitFn) -> None:
        origin = world.settlements.get(j.origin_settlement_id)
        ruler = world.characters.get(int(j.payload.get("ruler_id", -1)))  # type: ignore[call-overload]
        region = world.regions.get(int(j.payload.get("region_id", -1)))  # type: ignore[call-overload]
        if (
            origin is None
            or ruler is None
            or region is None
            or region.settled_by is not None
            or len(world.living_settlements()) >= self.config.max_active_settlements
        ):
            emit(
                "COLONY_SHIP_LOST",
                4,
                "Colony ships reached their shore only to find it claimed or the venture abandoned; the settlers scattered.",
                [],
                j.origin_settlement_id,
            )
            return
        self._found_colony(
            origin,
            ruler,
            region,
            int(j.payload.get("settlers", 55)),  # type: ignore[call-overload]
            float(j.payload.get("food", 120.0)),  # type: ignore[arg-type]
            overseas=True,
        )

    def _run_year_pipeline(self) -> bool:
        """Internal single-year tick pipeline: economy, threats, diplomacy, warfare, AI, succession."""
        # Phase 1: Population, food, economy & inter-settlement knowledge diffusion
        self._phase_economy_and_population()
        diffuse_knowledge_yearly(self.world, self.rng)

        # Phase 2: Global rules / periodic threats (Dragon Migration, Elder Wyrm Surge & Biome Disasters)
        migration_year = self._phase_global_threats()
        self._phase_biome_disasters()
        if self._check_continent_extinction():
            return migration_year

        # Phase 2.5: Fiendish Factions (Abyssal Rifts, Infernal Pacts, Blood War & Tiefling Emergence)
        step_fiends_year(
            world=self.world,
            rng=self.rng,
            emit=self._emit,
            kill_char_fn=self._kill_character,
            destroy_settlement_fn=self._destroy_settlement,
            spawn_char_fn=self._spawn_and_register_char,
            create_faction_fn=create_faction_for_settlement,
            max_active_settlements=self.config.max_active_settlements,
            fiend_intensity=self.config.fiend_intensity,
        )
        if self._check_continent_extinction():
            return migration_year

        # Phase 2.6: Biome-Level Ecology (Flora, Apex Fauna, Overhunting, Extinction, Domestication & Blight)
        update_ecology(
            world=self.world,
            rng=self.rng,
            emit=self._emit,
            destroy_settlement_fn=self._destroy_settlement,
            recompute_stats_fn=recompute_settlement_derived_stats,
        )
        if self._check_continent_extinction():
            return migration_year

        # Phase 2.65: 10-Domain Pantheon, Faith = Power Ranks, Schisms, Conversions & Apocalyptic Cults (5-year tick)
        update_pantheon_5y(self.world, self.rng, self._emit)

        # Phase 2.7: Celestial & Divine Balance (Ao's Decree, Chosen, Celestial Host, Zealotry & Aasimar)
        update_divine_balance(
            world=self.world,
            rng=self.rng,
            emit=self._emit,
            declare_war_fn=declare_war,
            spawn_char_fn=self._spawn_and_register_char,
            create_faction_fn=create_faction_for_settlement,
            max_active_settlements=self.config.max_active_settlements,
        )
        if self._check_continent_extinction():
            return migration_year

        # Phase 2.8: The Weave Fluctuation, Forbidden Rituals (Karsus's Folly), Spellplague & Dead Magic Zones
        update_weave_year(
            world=self.world,
            rng=self.rng,
            emit=self._emit,
            kill_char_fn=self._kill_character,
            destroy_settlement_fn=self._destroy_settlement,
        )
        if self._check_continent_extinction():
            return migration_year

        # Phase 2.85: Arcane Magic Ecosystem (Ley Lines, Mage Migrations, Academies, Arcane Orders, Mythals & Wild Magic)
        update_magic_ecosystem_5y(self.world, self.rng, self._emit)

        # Phase 2.9: Lichdom, Gradual Necropolis Transformation & Anti-Lich Hunts
        update_lichdom_year(
            world=self.world,
            rng=self.rng,
            emit=self._emit,
            kill_char_fn=self._kill_character,
            declare_war_fn=declare_war,
        )
        if self._check_continent_extinction():
            return migration_year

        # Phase 2.10: Landless Shadow Factions (Harpers, Black Network, Emerald Enclave, Cult of the Wyrm)
        update_shadow_orders(
            world=self.world,
            rng=self.rng,
            emit=self._emit,
            recompute_stats_fn=recompute_settlement_derived_stats,
        )

        # Phase 2.10a2: Sea travel, journeys in transit, exploration & first contact between continents
        update_maritime(self.world, self.rng, self._emit, self._journey_handlers())

        # Phase 2.10b: Inter-Settlement Trade Routes, Biome Dependencies & Supply Shock Dominoes
        update_trade_routes(
            world=self.world,
            rng=self.rng,
            emit=self._emit,
            declare_war_fn=declare_war,
        )

        # Phase 2.10c: Independent Supra-Kingdom Guilds, Orders & Institutions (5-year tick)
        update_guilds_5y(self.world, self.rng, self._emit, self._kill_character)

        # Phase 2.10d: Urban Development (Hamlet -> Village -> Town -> City & 5 Civic Buildings, 5-year tick)
        update_urban_development_5y(self.world, self.rng, self._emit)

        # Phase 2.10e: Noble Houses & Court Intrigue (Marriages, Claims, Regencies, Usurpations & Regicide, 5-year tick)
        update_court_intrigue_5y(
            self.world,
            self.rng,
            self._emit,
            self._kill_character,
            self._spawn_and_register_char,
            declare_war,
        )

        # Phase 2.10f: Migration & Refugees (Persecution Exoduses, Economic Pull, Diaspora & Cultural Exchange, 5-year tick)
        update_migrations_5y(self.world, self.rng, self._emit)

        # Phase 2.10g: Ancient Civilizations Scholarship (Forgotten Language Decipherment & Magical Secrets, 5-year tick)
        update_ancient_scholarship_5y(self.world, self.rng, self._emit)

        # Phase 2.10h: Seasonal Events, Festivals & Civic Traditions (Low-Impact Slice-of-Life, 5-year tick)
        update_festivals_5y(self.world, self.rng, self._emit)

        # Phase 2.10i: True Cultural Identity (Independent Cultures, Divergence, Hybridization & Reforms, 5-year tick)
        update_cultures_5y(self.world, self.rng, self._emit)

        # Phase 2.10j: Civilization Specialization Realignment (5-year tick, Step 5.6)
        realign_degraded_specializations_5y(self.world, self.rng, self._emit)

        # Phase 2.10k: Interpersonal Social Network & Mentorship (5-year tick, Step 7.4)
        update_social_network_5y(self.world, self.rng, self._emit)

        # Phase 2.10k2: Character Ambition Arcs, 36 Personality Traits, Complexes & Flaw Crises (5-year tick)
        update_character_ambitions_5y(
            self.world,
            self._living_char_ids,
            self.rng,
            self._emit,
            self._kill_character,
            declare_war,
        )

        # Phase 2.10k3: Named Planar Lords, 9 Circles Politics, Abyssal Chaos, Celestial Schism & Soul Contracts (5y)
        update_planar_politics_and_temptations_5y(
            self.world,
            self._living_char_ids,
            self.rng,
            self._emit,
            self._kill_character,
            self._spawn_and_register_char,
        )

        # Phase 2.10k4: Pirates, Corsairs, Pirate Havens & Free Mercenary Companies (5y)
        update_pirates_and_mercenaries_5y(
            self.world,
            self.rng,
            self._emit,
            self._spawn_and_register_char,
            create_faction_for_settlement,
            self.config.max_active_settlements,
        )

        # Phase 2.10k5: Great Wonders & Multi-Generation Megaprojects (5y)
        if self.world.year % 5 == 0:
            update_great_wonders_5y(self.world, self.rng, self._emit)

        # Phase 2.10k6: World Councils, Multilateral Summits & Rogue State Enforcement (5y)
        if self.world.year % 5 == 0:
            update_world_councils_5y(
                self.world,
                self.rng,
                self._emit,
                declare_war_fn=declare_war,
                spawn_char_fn=self._spawn_and_register_char,
                create_faction_fn=create_faction_for_settlement,
                max_active_settlements=self.config.max_active_settlements,
            )

        # Phase 2.10k7: Supernatural Afflictions (Vampire Covens, Lycanthrope Packs & Witch Hunters, 5y)
        if self.world.year % 5 == 0:
            update_supernatural_afflictions_5y(self.world, self.rng, self._emit, self._kill_character)

        # Phase 2.10k8: Terrain Scars partial soil recovery (landmarks remain permanent, 5y)
        if self.world.year % 5 == 0:
            update_terrain_scars_5y(self.world, self.rng, self._emit)

        # Phase 2.10l: Political, Legal, Military & Economic Institutional Sync (5-year tick, Phase 8)
        update_politics_5y(self.world, self._emit)

        # Phase 2.10m: Religious Institutions, Regional Practices, Doctrines & Arcane Research (10-year tick, Phase 9)
        update_religion_10y(self.world, self.rng, self._emit)
        update_arcane_research_10y(self.world, self.rng, self._emit)

        # Phase 2.10n: Emergent Historical Consequences (10y) & Living Historical Memory (20y, Phase 11)
        update_historical_consequences_10y(self.world, self.events, self.rng, self._emit)
        update_historical_memory_20y(self.world, self.events, self.rng, self._emit)

        # Phase 2.11: World-Driven Quest Board Generation & Micro-Scale Cross-Race Adventuring Parties
        generate_world_quests(self.world, self.rng, self._emit)
        update_adventuring_parties(
            world=self.world,
            rng=self.rng,
            emit=self._emit,
            kill_char_fn=self._kill_character,
        )

        # Phase 3: Faction Diplomacy Matrix, Alliances, Internal House Politics & Multi-Year Warfare
        step_diplomacy_phase(self.world, self.rng, self._emit)
        step_internal_politics(self.world, self.rng, self._emit, declare_war)
        step_war_declarations(self.world, self.rng, self._emit)
        step_war_resolution(
            self.world,
            self.rng,
            self._emit,
            self._kill_character,
            self._register_character,
            self._destroy_settlement,
        )
        if self._check_continent_extinction():
            return migration_year

        # Phase 4: Trait-based ruler AI (Utility Scoring)
        self._phase_ruler_ai()
        if self._check_continent_extinction():
            return migration_year

        # Phase 5: Aging, death, succession, lineage & faction tier sync
        self._phase_aging_and_succession()

        # Phase 6 (Decadal): Check Emergent Hybrid Races (Half-Elf & Half-Orc) & buried Legendary Artifacts every 10 years
        if self.world.year % 10 == 0:
            step_emergent_races_decadal(
                world=self.world,
                rng=self.rng,
                emit=self._emit,
                create_faction_fn=create_faction_for_settlement,
                spawn_char_fn=self._spawn_and_register_char,
                recompute_stats_fn=recompute_settlement_derived_stats,
                get_rel_fn=get_or_create_relation,
                max_active_settlements=self.config.max_active_settlements,
            )
            step_artifacts_decadal(self.world, self.rng, self._emit)
            step_dungeons_decadal(self.world, self.rng, self._emit)

        sync_factions_and_tiers(self.world, self._emit)
        self._check_continent_extinction()
        return migration_year

    def _spawn_and_register_char(
        self,
        world: World,
        house: str,
        subrace_id: str,
        age: int,
        parent_id: int | None,
        settlement_id: int,
        role: str,
        rng: random.Random,
    ) -> Character:
        c = spawn_character(
            world,
            house=house,
            subrace_id=subrace_id,
            age=age,
            parent_id=parent_id,
            settlement_id=settlement_id,
            role=role,
            rng=rng,
            existing_houses=self._existing_houses,
        )
        self._register_character(c)
        return c

    # ------------------------------------------------------------------
    # PHASE 1: Population, Food, and Economy
    # ------------------------------------------------------------------
    def _phase_economy_and_population(self) -> None:
        year = self.world.year
        # Ash Winter Blight lasts 4 harsh years every 210 years
        blight_phase = year % 210
        blight_active = (year >= 210) and (0 <= blight_phase <= 3)
        harvest_mod = 0.48 if blight_active else 1.0

        if year >= 210 and blight_phase == 0 and self.world.living_settlements():
            self._emit(
                event_type="ASH_WINTER_BLIGHT",
                impact_score=7,
                summary=(
                    f"Volcanic ash clouds darkened the sky in year {year}, triggering a 4-year Ash Winter "
                    f"that devastated harvests across the continent."
                ),
            )
            apply_climate_shift_to_ecosystems(self.world, -6.0, cause="Ash Winter Blight", emit=self._emit)

        # Periodic Continental Plague every 135 years striking dense cities (resisted by Stout Halfling / Hill Dwarf)
        plague_active = (year >= 135) and (year % 135 == 0)
        plague_hit_factions: set[int] = set()
        if plague_active and self.world.living_settlements():
            self._emit(
                event_type="CONTINENTAL_PLAGUE",
                impact_score=7,
                summary=(
                    f"A virulent plague swept across dense cities in year {year}, testing each people's resilience."
                ),
            )

        for s in self.world.living_settlements():
            region = self.world.regions[s.region_id]
            ruler = self.world.characters.get(s.ruler_id) if s.ruler_id else None
            spec = get_race_spec(s.subrace_id)

            # Plague impact on dense settlements (heavily mitigated by LIFE domain, plague_resistance & Necropolis)
            if plague_active and s.population >= 380 and s.undead_ratio < 0.85:
                plague_hit_factions.add(s.faction_id)
                p_res = spec.resistance("plague") + get_settlement_domain_modifier(self.world, s, "plague_resistance")
                plague_frac = clamp((0.26 - 0.22 * p_res) * (1.0 - 0.90 * s.undead_ratio) * self.rng.uniform(0.8, 1.2), 0.01, 0.34)
                plague_dead = max(5, int(s.population * plague_frac))
                s.population = max(25, s.population - plague_dead)
                apply_disaster_to_ecology(self.world, s, "plague", severity=14.0)
                if plague_dead >= 120:
                    self._emit(
                        event_type="PLAGUE_OUTBREAK",
                        impact_score=7 if plague_dead >= 400 else 5,
                        actor_ids=[s.ruler_id] if s.ruler_id else [],
                        settlement_id=s.id,
                        summary=(
                            f"Plague struck {s.name} ({spec.subrace}), claiming {plague_dead:,} lives."
                        ),
                    )

            empathy_bonus = 0.05 * ruler.trait("empathy") if (ruler and ruler.alive) else 0.0
            class_food_bonus = class_bonus(ruler, "food") if (ruler and ruler.alive) else 0.0
            ally_bonus = min(0.12, 0.03 * sum(1 for aid in s.allies if self.world.settlements[aid].alive))

            crop_bonus = 0.12 if "crop_rotation" in s.known_techs else 0.0
            eco_zone = get_eco_zone(self.world, s.x, s.y, s.biome)
            trade_blocked = is_coastal_trade_blocked(self.world, s, eco_zone)
            ship_bonus = 0.0 if trade_blocked else (0.04 if "shipwrighting" in s.known_techs else 0.0)
            trade_bonus = 0.06 if spec.has_trait("trade_bonus") else 0.0
            coastal_trade = 0.0 if trade_blocked else (
                (0.07 if (s.biome == Biome.COASTAL and spec.has_trait("coastal_trade")) else 0.0)
                + (get_settlement_domain_modifier(self.world, s, "coastal_trade_bonus") * 0.40 if s.biome == Biome.COASTAL else 0.0)
            )
            eco_food_bonus = get_settlement_eco_food_bonus(self.world, s, eco_zone) + get_settlement_domain_modifier(self.world, s, "food_yield_bonus") * 0.45
            weave_food_mod, weave_cap_mult, _ = get_weave_settlement_modifiers(self.world, s)

            # Habitat Fitness from 60x60 WorldMap links race/sub-race synergy directly to terrain!
            tile = self.world.world_map.tile_at(s.x, s.y) if self.world.world_map is not None else None
            fitness = (
                self.world.world_map.compute_habitat_fitness(s.subrace_id, tile)
                if (self.world.world_map is not None and tile is not None)
                else 1.0
            )
            base_food = tile.base_food_yield if tile is not None else region.fertility

            # Blight resistance & Underground Bluecap sporebread (native or imported!) resist Ash Winters
            if blight_active:
                bluecap_immune = (
                    s.biome == Biome.UNDERGROUND and eco_zone is not None and eco_zone.resource_abundance >= 20.0
                )
                bluecap_import = False if bluecap_immune else has_bluecap_import_protection(self.world, s)
                blight_res = (
                    1.0
                    if bluecap_immune
                    else max(
                        spec.resistance("blight"),
                        0.85 if s.biome == Biome.UNDERGROUND else 0.0,
                        0.65 if bluecap_import else 0.0,
                    )
                )
                eff_harvest = 1.0 - (1.0 - harvest_mod) * (1.0 - blight_res)
            else:
                eff_harvest = 1.0
            trade_food_mod = (
                get_settlement_trade_food_modifier(self.world, s)
                + get_settlement_guild_food_bonus(self.world, s.id)
                + get_settlement_urban_food_bonus(s)
                + (get_settlement_wonder_food_bonus(self.world, s.id) if self.world.great_wonders else 0.0)
                + (get_faction_trade_accord_bonus(self.world, s.faction_id) if self.world.multilateral_treaties else 0.0)
                + get_settlement_specialization_food_bonus(s)
                + get_settlement_political_economy_bonus(self.world, s)
            )

            # Food production & consumption driven by tile base_food_yield, Habitat Fitness & Ecology flora/livestock
            yield_per_capita = (
                0.78
                + 0.24 * base_food * fitness
                + 0.025 * min(s.tech_level, 8.0)
                + crop_bonus
                + empathy_bonus
                + ally_bonus
                + trade_food_mod
                + ship_bonus
                + trade_bonus
                + coastal_trade
                + eco_food_bonus
                + class_food_bonus
                + weave_food_mod
            ) * eff_harvest * self.rng.uniform(0.90, 1.10)

            produced = s.population * yield_per_capita
            consumed = s.population * max(0.12, 1.0 - 0.85 * s.undead_ratio)
            s.food = max(0.0, s.food + produced - consumed)

            # Cap grain storage to realistic reserves (up to 3 years of supply)
            max_food = max(350.0, s.population * 3.0)
            if s.food > max_food:
                s.food = max_food

            # Carrying capacity scales with biome, Habitat Fitness, arcane tech & The Weave
            cap = max(
                180,
                int(region.carrying_capacity * (0.80 + 0.25 * fitness) * (1.0 + 0.30 * s.tech_level) * weave_cap_mult),
            )
            food_ratio = s.food / max(s.population, 1)

            if food_ratio >= 0.45:
                # Logistic growth scaled by race pop_growth_modifier, Habitat Fitness & Devil Soul Tax
                headroom = max(0.0, 1.0 - (s.population / max(cap, 1)))
                rebound_boost = 1.30 if (spec.has_trait("rapid_reconstruction") and s.population < cap * 0.45) else 1.0
                fleshwart_boost = get_fleshwart_growth_multiplier(self.world, s, eco_zone)
                soul_tax_mult = 0.72 if s.has_infernal_pact else 1.0
                life_growth = 1.0 + get_settlement_domain_modifier(self.world, s, "pop_growth_bonus")
                growth_rate = (
                    (0.010 + 0.020 * headroom + 0.004 * empathy_bonus)
                    * spec.pop_growth_modifier
                    * fitness
                    * rebound_boost
                    * fleshwart_boost
                    * soul_tax_mult
                    * life_growth
                    * self.rng.uniform(0.85, 1.15)
                )
                delta = max(1, int(s.population * growth_rate)) if headroom > 0.02 else 0
                s.population = min(cap, s.population + delta)
            else:
                # Famine mortality & arcane knowledge erosion during dark times
                severity = 0.18 + 0.24 * (1.0 - food_ratio / 0.45)
                losses = max(5, int(s.population * severity * self.rng.uniform(0.8, 1.25)))
                s.population = max(0, s.population - losses)
                s.tech_level = round(max(1.0, s.tech_level - 0.12), 3)
                if losses >= 60 or s.population < 25:
                    self._emit(
                        event_type="FAMINE",
                        impact_score=7 if s.population < 40 or losses >= 400 else 5,
                        actor_ids=[s.ruler_id] if s.ruler_id else [],
                        settlement_id=s.id,
                        summary=(
                            f"Severe famine struck {s.name}, claiming {losses:,} lives "
                            f"(population fell to {s.population:,})."
                        ),
                    )
                if s.population < 20:
                    self._destroy_settlement(s, "starvation and abandonment", impact_score=8)
                    continue

            # Gentle wear on fortification & derived defense_level sync
            if s.fortification > 0.0:
                s.fortification = max(0.0, round(s.fortification - 0.011, 4))
                recompute_settlement_defense_only(s)

        if plague_hit_factions:
            apply_common_threat_boost(self.world, plague_hit_factions, "the Continental Plague", self._emit)
        if year >= 210 and blight_phase == 0:
            surface_factions = {
                s.faction_id for s in self.world.living_settlements() if s.biome != Biome.UNDERGROUND
            }
            apply_common_threat_boost(self.world, surface_factions, "the Ash Winter Blight", self._emit)

    # ------------------------------------------------------------------
    # PHASE 2: Global Rules & Periodic Threats
    # ------------------------------------------------------------------
    def _phase_global_threats(self) -> bool:
        year = self.world.year
        # Update GlobalThreat timers & wild dragon brood population
        for threat in self.world.global_threats:
            if year >= threat.next_trigger_year:
                threat.next_trigger_year += threat.interval_years

        # Unified Dragon Ecology: if Volcanic True Dragons are extinct, migrations cease permanently
        if "True Dragons" in self.world.extinct_species:
            self.world.dragon_population = 0
            return False

        bonded_count = len(self.world.dragonbond_houses)
        cycle_pos = year % 60
        if bonded_count > 0:
            # Dragonbound riders actively patrol and cull wild wyrm broods
            drift = -self.rng.randint(0, 2) if self.world.dragon_population > 16 else self.rng.randint(0, 1)
            target_cap = 48
        else:
            # Unchecked broods multiply leading toward each 60-year migration & 300-year surge
            surge_pressure = 2 if (cycle_pos >= 45 or (year % 300 >= 270)) else 1
            drift = self.rng.randint(-1, surge_pressure)
            target_cap = 135
        self.world.dragon_population = max(12, min(target_cap, self.world.dragon_population + drift))

        if year % 60 != 0:
            return False

        # Migration year spikes wild dragon presence across the corridor
        self.world.dragon_population = min(160, self.world.dragon_population + (8 if bonded_count > 0 else 22))

        self._migrations_triggered += 1
        # Every 300 years, if NO Dragonbond House exists, an Elder Wyrm Surge sweeps all surface towns!
        # UNDERGROUND cities remain naturally sheltered beneath the earth.
        elder_surge = (year % 300 == 0) and (len(self.world.dragonbond_houses) == 0)
        targets = (
            [s for s in self.world.living_settlements() if s.biome != Biome.UNDERGROUND]
            if elder_surge
            else [s for s in self.world.living_settlements() if s.is_danger_zone and s.biome != Biome.UNDERGROUND]
        )

        if elder_surge and targets:
            self._emit(
                event_type="ELDER_WYRM_SURGE",
                impact_score=9,
                summary=(
                    f"With no Dragonbound bloodline guarding the eastern peaks in year {year}, "
                    f"an Elder Wyrm Surge spilled across the entire continent!"
                ),
            )

        if not targets:
            self._emit(
                event_type="DRAGON_MIGRATION",
                impact_score=5,
                summary=(
                    f"The Great Dragon Migration swept across the eastern Ash Corridor in year {year}, "
                    f"finding no settled towns in its fiery path."
                ),
            )
            return True

        warded = 0
        scorched = 0
        razed = 0
        migration_hit_factions: set[int] = set()
        for s in targets:
            migration_hit_factions.add(s.faction_id)
            ruler = self.world.characters.get(s.ruler_id) if s.ruler_id else None
            magic_disrupted = is_spellplague_active(self.world) or is_in_dead_magic_zone(self.world, s.x, s.y)
            ward_holds = (not magic_disrupted) or (self.rng.random() >= 0.50)
            if self.world.settlement_is_dragon_shielded(s) and ruler and ward_holds:
                warded += 1
                s.tech_level = round(min(10.0, s.tech_level + 0.05), 3)
                self._emit(
                    event_type="DRAGON_MIGRATION_WARDED",
                    impact_score=8,
                    actor_ids=[ruler.id],
                    settlement_id=s.id,
                    summary=(
                        f"House {ruler.house} called upon its Dragonbond under {ruler.name}, "
                        f"turning the Great Dragon Migration away from {s.name} unscathed."
                    ),
                )
                continue

            # Unshielded settlement takes severe dragonfire damage (mitigated by fire-aligned Dragonborn!)
            in_corridor = s.is_danger_zone
            dragon_eco_scale = clamp(self.world.dragon_population / 52.0, 0.55, 1.15)
            base_intensity = (0.78 if in_corridor else 0.46) * dragon_eco_scale
            vault_bonus = 0.12 if "stone_vaults" in s.known_techs else 0.0
            mythal_bonus = 0.36 if has_active_mythal(self.world, s) else 0.0
            wyrm_ward_bonus = get_settlement_wyrm_ward_bonus(s)
            fire_res = get_race_spec(s.subrace_id).resistance("dragonfire")
            protection = clamp(
                s.fortification * 0.56 + vault_bonus + mythal_bonus + wyrm_ward_bonus + fire_res * 0.45 + min(s.tech_level, 8.0) * 0.022,
                0.0,
                0.92,
            )
            burn_fraction = clamp((base_intensity - 0.55 * protection) * self.rng.uniform(0.85, 1.25), 0.14, 0.95)
            casualties = max(12, int(s.population * burn_fraction))
            s.population = max(0, s.population - casualties)
            s.food = round(s.food * (0.25 + 0.40 * protection), 1)
            s.fortification = round(max(0.0, s.fortification - 0.45), 3)
            deplete_zone_flora_from_disaster(self.world, s, amount=18.0)
            sync_settlement_eco_defense(self.world, s)
            recompute_settlement_derived_stats(s)

            raze_prob = (0.55 * (1.0 - protection)) if in_corridor else (0.18 * (1.0 - protection))
            cause_label = "the Elder Wyrm Surge" if elder_surge and not in_corridor else "the Great Dragon Migration"
            if s.population < 45 or (s.fortification < 0.25 and self.rng.random() < raze_prob):
                razed += 1
                burn_archive_and_check_loss(
                    self.world,
                    s,
                    cause=cause_label,
                    rng=self.rng,
                    emit=self._emit,
                    severity=0.88,
                )
                self._destroy_settlement(s, cause_label, impact_score=9)
                if casualties >= 250 or elder_surge:
                    apply_extreme_terrain_mutation(
                        self.world,
                        "DRAGONSCAR",
                        s.x,
                        s.y,
                        f"Dragonfire from {cause_label} reduced {s.name} to ash ({casualties:,} casualties) and scorched the land.",
                        self.rng,
                        self._emit,
                        settlement_name=s.name,
                        casualties=casualties,
                        actor_ids=[ruler.id] if ruler else [],
                        settlement_id=s.id,
                    )
            else:
                scorched += 1
                ruler_died = False
                if ruler and ruler.alive and self.rng.random() < (0.45 * (1.0 - protection)):
                    self._kill_character(ruler, "scorched during the Great Dragon Migration")
                    ruler_died = True
                self._emit(
                    event_type="DRAGON_MIGRATION_BURN",
                    impact_score=8 if ruler_died or casualties >= 350 else 7,
                    actor_ids=[ruler.id] if ruler else [],
                    settlement_id=s.id,
                    summary=(
                        f"Migrating dragons scorched {s.name}, killing {casualties:,} people"
                        + (f" including ruler {ruler.name} of House {ruler.house}." if ruler_died and ruler else ".")
                    ),
                )
                if casualties >= 300 or elder_surge:
                    apply_extreme_terrain_mutation(
                        self.world,
                        "DRAGONSCAR",
                        s.x,
                        s.y,
                        f"Catastrophic dragonfire from {cause_label} scorched the countryside around {s.name} ({casualties:,} casualties).",
                        self.rng,
                        self._emit,
                        settlement_name=s.name,
                        casualties=casualties,
                        actor_ids=[ruler.id] if ruler else [],
                        settlement_id=s.id,
                    )
                # Dragonfire can burn local archives even when the city survives (and >40% casualties can birth a Cult!)
                burn_archive_and_check_loss(
                    self.world,
                    s,
                    cause=cause_label,
                    rng=self.rng,
                    emit=self._emit,
                    severity=clamp(0.65 - 0.40 * protection, 0.22, 0.78),
                )
                if burn_fraction >= 0.40:
                    handle_mass_casualty_faith_shock(
                        self.world, s, burn_fraction, cause_label, self.rng, self._emit
                    )
                if burn_fraction >= 0.30 and s.alive:
                    register_memorial_tradition(self.world, s, cause_label)
                    trigger_crisis_refugees(
                        self.world, s, "DISASTER", cause_label, 0.18, self.rng, self._emit
                    )

        self._emit(
            event_type="DRAGON_MIGRATION",
            impact_score=8 if razed > 0 or elder_surge else 6,
            summary=(
                f"Year {year} Great Dragon Migration ended: {warded} shielded by Dragonbonds, "
                f"{scorched} burned, {razed} razed to ashes."
            ),
        )
        if migration_hit_factions:
            apply_common_threat_boost(
                self.world,
                migration_hit_factions,
                "the Elder Wyrm Surge" if elder_surge else "the Great Dragon Migration",
                self._emit,
            )
        return True

    def _phase_biome_disasters(self) -> None:
        """
        Evaluate biome-specific local disasters on the 60x60 grid:
          - VOLCANIC: volcanic eruption (Red/Gold/Brass Dragonborn immune to heat!)
          - TUNDRA: lethal blizzard (White/Silver Dragonborn immune to cold!)
          - COASTAL: coastal typhoon or trade-ship port plague
        """
        if self.world.world_map is None:
            return
        for s in list(self.world.living_settlements()):
            if not s.alive or s.biome in (Biome.UNDERGROUND, Biome.PLAINS, Biome.FOREST):
                continue
            tile = self.world.world_map.tile_at(s.x, s.y)
            # Keep biome disasters dramatic & sporadic (~0.5%–1.5% per exposed city/year)
            if self.rng.random() > (tile.disaster_risk * 0.095):
                continue

            spec = get_race_spec(s.subrace_id)
            if s.biome == Biome.VOLCANIC:
                res = spec.resistance("volcanic")
                if res >= 0.85:
                    # Fire-aligned Dragonborn shrug off the eruption!
                    self._emit(
                        event_type="VOLCANIC_ERUPTION",
                        impact_score=7,
                        actor_ids=[s.ruler_id] if s.ruler_id else [],
                        settlement_id=s.id,
                        summary=(
                            f"A volcanic eruption shook {s.name}, yet its {spec.subrace} inhabitants "
                            f"weathered the lava and ash unscathed thanks to their fire affinity."
                        ),
                    )
                    continue
                loss_frac = clamp((0.36 - 0.25 * res - 0.14 * s.fortification) * self.rng.uniform(0.8, 1.25), 0.06, 0.55)
                dead = max(10, int(s.population * loss_frac))
                s.population = max(0, s.population - dead)
                s.food = round(s.food * 0.55, 1)
                deplete_zone_flora_from_disaster(self.world, s, amount=16.0)
                self._emit(
                    event_type="VOLCANIC_ERUPTION",
                    impact_score=8 if dead >= 150 or s.population < 40 else 7,
                    actor_ids=[s.ruler_id] if s.ruler_id else [],
                    settlement_id=s.id,
                    summary=(
                        f"A volcanic eruption devastated {s.name} ({spec.subrace}), killing {dead:,} "
                        f"inhabitants and scorching its stores."
                    ),
                )
                burn_archive_and_check_loss(
                    self.world, s, cause="a volcanic eruption", rng=self.rng, emit=self._emit, severity=0.58
                )
                if s.population < 25:
                    self._destroy_settlement(s, "a volcanic eruption", impact_score=9)

            elif s.biome == Biome.TUNDRA:
                res = spec.resistance("blizzard")
                if res >= 0.85:
                    self._emit(
                        event_type="TUNDRA_BLIZZARD",
                        impact_score=7,
                        actor_ids=[s.ruler_id] if s.ruler_id else [],
                        settlement_id=s.id,
                        summary=(
                            f"A ferocious blizzard buried {s.name}, but its cold-adapted {spec.subrace} "
                            f"clans endured the whiteout without loss."
                        ),
                    )
                    continue
                loss_frac = clamp((0.28 - 0.20 * res) * self.rng.uniform(0.8, 1.25), 0.05, 0.42)
                dead = max(8, int(s.population * loss_frac))
                s.population = max(18, s.population - dead)
                s.food = round(s.food * 0.48, 1)
                self._emit(
                    event_type="TUNDRA_BLIZZARD",
                    impact_score=8 if dead >= 150 else 7,
                    actor_ids=[s.ruler_id] if s.ruler_id else [],
                    settlement_id=s.id,
                    summary=(
                        f"A killing blizzard struck {s.name} ({spec.subrace}) in the frozen tundra, "
                        f"claiming {dead:,} lives and halving grain reserves."
                    ),
                )
                if dead >= 100 and s.alive:
                    register_memorial_tradition(self.world, s, "the Great Blizzard")
                    trigger_crisis_refugees(
                        self.world, s, "DISASTER", "a killing tundra blizzard", 0.16, self.rng, self._emit
                    )

            elif s.biome == Biome.COASTAL:
                if self.rng.random() < 0.50:
                    res = spec.resistance("plague")
                    loss_frac = clamp((0.24 - 0.20 * res) * self.rng.uniform(0.8, 1.2), 0.03, 0.34)
                    dead = max(8, int(s.population * loss_frac))
                    s.population = max(20, s.population - dead)
                    if dead >= 80:
                        self._emit(
                            event_type="PORT_PLAGUE",
                            impact_score=8 if dead >= 260 else 7,
                            actor_ids=[s.ruler_id] if s.ruler_id else [],
                            settlement_id=s.id,
                            summary=(
                                f"Merchant vessels brought a port plague to {s.name} ({spec.subrace}), "
                                f"claiming {dead:,} lives along the docks."
                            ),
                        )
                        if dead >= 100 and s.alive:
                            register_memorial_tradition(self.world, s, "the Port Plague")
                            trigger_crisis_refugees(
                                self.world, s, "DISASTER", "a deadly port plague", 0.16, self.rng, self._emit
                            )
                else:
                    res = spec.resistance("storm")
                    loss_frac = clamp((0.20 - 0.16 * res) * self.rng.uniform(0.8, 1.2), 0.03, 0.28)
                    dead = max(6, int(s.population * loss_frac))
                    s.population = max(20, s.population - dead)
                    s.food = round(s.food * 0.72, 1)
                    if dead >= 75:
                        self._emit(
                            event_type="COASTAL_STORM",
                            impact_score=7,
                            actor_ids=[s.ruler_id] if s.ruler_id else [],
                            settlement_id=s.id,
                            summary=(
                                f"A fierce coastal typhoon battered the harbor of {s.name} ({spec.subrace}), "
                                f"claiming {dead:,} lives and sinking supply fleets."
                            ),
                        )

    # ------------------------------------------------------------------
    # PHASE 3: Trait-Based Ruler AI (Utility Scoring)
    # ------------------------------------------------------------------
    def _phase_ruler_ai(self) -> None:
        # Iterate over snapshot list since new settlements may be founded during this phase
        living_now = self.world.living_settlements()
        for s in list(living_now):
            if not s.alive:
                continue
            ruler = self.world.characters.get(s.ruler_id) if s.ruler_id else None
            if not ruler or not ruler.alive:
                continue

            action, _ = choose_ruler_action(
                self.world,
                s,
                ruler,
                self.rng,
                max_active_settlements=self.config.max_active_settlements,
                living_settlements=living_now,
            )
            s.last_action = action

            if action == "FARM_STOCKPILE":
                self._act_farm_stockpile(s, ruler)
            elif action == "RESEARCH_ARCANE":
                self._act_research_arcane(s, ruler)
            elif action == "FORTIFY_SHELTER":
                self._act_fortify(s, ruler)
            elif action == "EVACUATE_RELOCATE":
                self._act_evacuate(s, ruler)
            elif action == "LAUNCH_EXPEDITION":
                self._act_expedition(s, ruler)
            elif action == "ATTEMPT_DRAGON_BOND":
                self._act_attempt_dragon_bond(s, ruler)
            elif action == "DIPLOMACY_TRADE":
                self._act_diplomacy(s, ruler)
            elif action == "RAID_CONQUER":
                self._act_raid_conquer(s, ruler)

    def _act_farm_stockpile(self, s: Settlement, ruler: Character) -> None:
        region = self.world.regions[s.region_id]
        bonus_food = s.population * (0.28 + 0.20 * region.fertility + 0.15 * ruler.trait("caution"))
        s.food = min(max(400.0, s.population * 4.0), s.food + bonus_food)

    def _act_research_arcane(self, s: Settlement, ruler: Character) -> None:
        research_settlement_knowledge(self.world, s, ruler, self.rng, self._emit)

    def _act_fortify(self, s: Settlement, ruler: Character) -> None:
        prev = s.fortification
        gain = 0.10 + 0.08 * ruler.trait("caution") + 0.012 * s.tech_level
        s.fortification = round(min(1.0, s.fortification + gain), 3)
        recompute_settlement_derived_stats(s)
        if prev < 0.75 <= s.fortification:
            self._emit(
                event_type="FORTRESS_COMPLETED",
                impact_score=6,
                actor_ids=[ruler.id],
                settlement_id=s.id,
                summary=(
                    f"{ruler.name} of House {ruler.house} completed dragon-fire vaults in {s.name} "
                    f"(Defense {s.defense_level:.1f}), fortifying the town against migrations and sieges."
                ),
            )

    def _act_evacuate(self, s: Settlement, ruler: Character) -> None:
        dest: Region | None = None
        if self.world.world_map is not None:
            occupied = [(st.x, st.y) for st in self.world.living_settlements() if st.id != s.id]
            tile = self.world.world_map.find_best_expansion_tile(
                origin_x=s.x,
                origin_y=s.y,
                subrace_id=s.subrace_id,
                occupied_coords=occupied,
                rng=self.rng,
                min_dist=5.5,
                prefer_safe=True,
                maritime_range=(s.biome == Biome.COASTAL),
            )
            if tile is not None:
                used = {r.name for r in self.world.regions.values()}
                dest = create_region_for_tile(self.world, tile, self.rng, used)
        else:
            safe_targets = [r for r in self.world.regions.values() if r.settled_by is None and not r.is_danger_zone]
            if safe_targets:
                dest = min(safe_targets, key=lambda r: math.hypot(r.x - s.x, r.y - s.y))

        if dest is None:
            self._act_fortify(s, ruler)
            return

        old_region = self.world.regions[s.region_id]
        old_region.settled_by = None

        dest.discovered = True
        dest.settled_by = s.id
        old_name = s.name
        s.region_id = dest.id
        s.name = dest.name
        s.x = dest.x
        s.y = dest.y
        s.biome = dest.biome
        s.is_danger_zone = dest.is_danger_zone
        s.fortification = round(s.fortification * 0.25, 3)
        retain = 0.96 if get_race_spec(s.subrace_id).has_trait("fast_relocation") else 0.86
        s.population = max(25, int(s.population * retain))
        recompute_settlement_derived_stats(s)

        self._emit(
            event_type="SETTLEMENT_EVACUATED",
            impact_score=7,
            actor_ids=[ruler.id],
            settlement_id=s.id,
            summary=(
                f"Fearing the imminent Dragon Migration, cautious ruler {ruler.name} (House {ruler.house}) "
                f"evacuated {old_name} and resettled {s.population} survivors at {dest.name} ({dest.biome.value})."
            ),
        )

    def _act_expedition(self, s: Settlement, ruler: Character) -> None:
        if self.world.year < self._expedition_cd.get(s.id, 0):
            self._act_research_arcane(s, ruler)
            return
        self._expedition_cd[s.id] = self.world.year + 8

        target: Region | None = None
        spec = get_race_spec(s.subrace_id)
        overseas_c: int | None = None
        if self.world.world_map is not None:
            wm = self.world.world_map
            occupied = [(st.x, st.y) for st in self.world.living_settlements()]
            occupied += [(jn.dest_x, jn.dest_y) for jn in self.world.journeys.values() if jn.kind == "COLONISTS"]
            home_c = wm.continent_of(s.x, s.y)
            opts = (
                reachable_overseas_continents(self.world, s.faction_id)
                if (near_coast(wm, s.x, s.y) and s.population >= 150)
                else []
            )
            prefer_overseas = bool(opts) and self.rng.random() < 0.45

            def _pick(allowed: set[int] | None, coastal: bool):  # type: ignore[no-untyped-def]
                t = wm.find_best_expansion_tile(
                    origin_x=s.x,
                    origin_y=s.y,
                    subrace_id=s.subrace_id,
                    occupied_coords=occupied,
                    rng=self.rng,
                    min_dist=5.5,
                    prefer_safe=(ruler.trait("caution") > 0.72 and "VOLCANIC" not in spec.preferred_biomes),
                    maritime_range=(s.biome == Biome.COASTAL),
                    prefer_ruins=spec.has_trait("rapid_reconstruction") or bool(self.world.lost_techs),
                    allowed_continents=allowed,
                    require_coastal=coastal,
                )
                if t is not None and CivilizationValidator.validate_settlement_placement(wm, t, s.subrace_id):
                    return None
                return t

            tile = None
            if prefer_overseas:
                cc = self.rng.choice(opts[:3])[1]
                tile = _pick({cc}, True)
                if tile is not None:
                    overseas_c = cc
            if tile is None:
                tile = _pick({home_c} if home_c else None, False)
            if tile is None and opts and not prefer_overseas:  # home continent is full: look across the sea
                cc = self.rng.choice(opts[:3])[1]
                tile = _pick({cc}, True)
                if tile is not None:
                    overseas_c = cc
            if tile is not None:
                # Reuse an existing unsettled region on that exact tile if one exists (e.g. ruins!), else create one
                existing_reg = next(
                    (
                        r for r in self.world.regions.values()
                        if r.settled_by is None and int(round(r.x)) == tile.x and int(round(r.y)) == tile.y
                    ),
                    None,
                )
                if existing_reg is not None:
                    target = existing_reg
                    target.buried_techs.update(tile.buried_techs)
                else:
                    used = {r.name for r in self.world.regions.values()}
                    target = create_region_for_tile(self.world, tile, self.rng, used)
        else:
            unsettled = [r for r in self.world.regions.values() if r.settled_by is None]
            if unsettled:
                target = self.rng.choice(unsettled)

        if target is None:
            self._act_research_arcane(s, ruler)
            return

        target.discovered = True
        self._expeditions_launched += 1

        # Expedition risk
        hazard = 0.24 if target.is_danger_zone else 0.07
        if s.biome == Biome.COASTAL and "shipwrighting" in s.known_techs:
            hazard *= 0.72
        hazard *= clamp(1.15 - 0.45 * ruler.trait("cunning") - 0.04 * s.tech_level, 0.30, 1.2)
        if self.rng.random() < hazard:
            lost = max(10, int(s.population * 0.08))
            s.population = max(20, s.population - lost)
            self._emit(
                event_type="EXPEDITION_LOST",
                impact_score=5 if not target.is_danger_zone else 6,
                actor_ids=[ruler.id],
                settlement_id=s.id,
                summary=(
                    f"An expedition from {s.name} into {target.name} ({target.biome.value}) "
                    f"met disaster, losing {lost} explorers."
                ),
            )
            return

        # Decide whether to colonize or return with relics
        active_count = len(self.world.living_settlements())
        if active_count < self.config.max_active_settlements and s.population >= 150:
            settlers = max(55, min(140, int(s.population * 0.28)))
            s.population -= settlers
            food_share = min(s.food * 0.30, settlers * 2.2)
            s.food = max(0.0, s.food - food_share)

            if overseas_c is not None:
                voyage = launch_journey(
                    self.world,
                    "COLONISTS",
                    s,
                    target.x,
                    target.y,
                    payload={"region_id": target.id, "settlers": settlers, "food": food_share, "ruler_id": ruler.id},
                )
                if voyage is not None:
                    self._emit(
                        event_type="COLONY_SHIP_DEPARTED",
                        impact_score=4,
                        actor_ids=[ruler.id],
                        settlement_id=s.id,
                        summary=(
                            f"{settlers} colonists sailed from {s.name} for {target.name} across the sea "
                            f"({voyage.arrive_year - voyage.depart_year} years' passage)."
                        ),
                    )
                    return
                s.population += settlers  # route turned out unreachable: settlers stay home
                s.food += food_share
                self._act_research_arcane(s, ruler)
                return
            self._found_colony(s, ruler, target, settlers, food_share)
        else:
            excavated = excavate_lost_tech_from_region(self.world, s, ruler, target, self.rng, self._emit)
            found_art = try_rediscover_buried_artifact(
                self.world,
                finder_settlement=s,
                finder_label=f"expedition of {ruler.name}",
                finder_race=ruler.race,
                rng=self.rng,
                emit=self._emit,
                region_id=target.id,
                actor_ids=[ruler.id],
                min_burial_years=600,
                prob=0.08,
            )
            if not excavated and found_art is None:
                s.relics += 1
                recompute_settlement_derived_stats(s)
                self._emit(
                    event_type="RELIC_DISCOVERED",
                    impact_score=6 if target.relic_richness >= 1.8 else 4,
                    actor_ids=[ruler.id],
                    settlement_id=s.id,
                    summary=(
                        f"Explorers from {s.name} charted {target.name} ({target.biome.value}) "
                        f"and returned with ancient relics (Tech {s.tech_level:.2f})."
                    ),
                )

    def _found_colony(
        self,
        s: Settlement,
        ruler: Character,
        target: Region,
        settlers: int,
        food_share: float,
        *,
        overseas: bool = False,
    ) -> None:
        """Found a colony of `s` at `target` (instantly for same-continent expeditions, on arrival for overseas ones)."""
        new_sid = self.world.allocate_settlement_id()
        col_spec = get_race_spec(s.subrace_id)
        col_age = max(20, int(col_spec.lifespan_min * self.rng.uniform(0.25, 0.40)))
        min_rep = min_reproductive_age_for_subrace(ruler.subrace_id)
        can_be_child = ruler.age >= (col_age + min_rep)
        scion_of_house = False
        if self.rng.random() < 0.65:
            scion_of_house = True
            sp_parent_id = None
            if can_be_child and ruler.spouse_id is not None and ruler.spouse_id in self.world.characters:
                sp = self.world.characters[ruler.spouse_id]
                if sp.age >= (col_age + min_reproductive_age_for_subrace(sp.subrace_id)):
                    sp_parent_id = sp.id
            founder = spawn_character(
                self.world,
                house=ruler.house,
                subrace_id=s.subrace_id,
                age=col_age,
                parent_id=ruler.id if can_be_child else None,
                second_parent_id=sp_parent_id,
                settlement_id=new_sid,
                role="FOUNDER",
                rng=self.rng,
                parent_traits=ruler.traits,
                existing_houses=self._existing_houses,
            )
            if can_be_child:
                ruler.children_count += 1
        else:
            founder = spawn_character(
                self.world,
                house="",
                subrace_id=s.subrace_id,
                age=col_age,
                parent_id=None,
                settlement_id=new_sid,
                role="FOUNDER",
                rng=self.rng,
                existing_houses=self._existing_houses,
            )
        col_house = founder.house
        self._register_character(founder)

        inherited_techs = {t for t in sorted(s.known_techs) if self.rng.random() < 0.78}
        colony = Settlement(
            id=new_sid,
            name=target.name,
            population=settlers,
            food=max(120.0, food_share),
            x=target.x,
            y=target.y,
            tech_level=1.0,
            ruler_id=founder.id,
            is_danger_zone=target.is_danger_zone,
            biome=target.biome,
            region_id=target.id,
            founded_year=self.world.year,
            faction_id=s.faction_id,
            race=col_spec.race,
            subrace_id=col_spec.id,
            fortification=0.12 if target.is_danger_zone else 0.05,
            known_techs=inherited_techs,
            allies={s.id},
        )
        recompute_settlement_derived_stats(colony)
        initialize_settlement_faith(self.world, colony)
        parent_fac = self.world.factions.get(s.faction_id)
        parent_size = len(self.world.faction_settlements(s.faction_id)) if parent_fac else 1
        if col_house != ruler.house or (parent_size >= 3 and self.rng.random() < 0.65) or self.rng.random() < 0.42:
            # Phase 7 (Step 7.5): Independent scion may establish a named Cadet Branch house
            if scion_of_house and founder.house == ruler.house and self.rng.random() < 0.35:
                cadet_nh = create_cadet_branch_house(self.world, ruler.house, founder, self.rng)
                self._active_houses.add(cadet_nh.name)
                self._existing_houses.add(cadet_nh.name)
            new_fac = create_faction_for_settlement(self.world, colony, founder, self.rng)
            if parent_fac:
                if parent_fac.race == "Tiefling" and parent_fac.stigma_cleared:
                    new_fac.stigma_cleared = True
                if parent_fac.domesticated_fauna:
                    new_fac.domesticated_fauna.update(parent_fac.domesticated_fauna)
            if parent_fac:
                new_fac.known_continents = list(parent_fac.known_continents)
            rel = get_or_create_relation(self.world, s.faction_id, new_fac.id)
            rel.score = 18.0
            fac_note = f" as the independent {new_fac.name}"
        else:
            fac_note = f" under the banner of {parent_fac.name}" if parent_fac else ""

        s.allies.add(colony.id)
        self.world.settlements[colony.id] = colony
        target.settled_by = colony.id
        assign_initial_faith_for_settlement(self.world, colony, self.rng)
        sync_settlement_ley_and_mythal(self.world, colony)
        # Phase 5: Assign 6-factor placement scores, 9-pillar identity, specialization, thematic name & urban layout
        col_tile = self.world.world_map.tile_at(colony.x, colony.y) if self.world.world_map is not None else None
        assign_settlement_identity_and_specialization(
            self.world,
            colony,
            col_tile,
            existing_coords=[(st.x, st.y) for st in self.world.living_settlements() if st.id != colony.id],
            sync_defense=True,
        )
        if target.canon_feature_id is None and not target.buried_techs:
            used_col_names = {r.name for r in self.world.regions.values()} | {st.name for st in self.world.settlements.values()}
            src_lang = None
            if s.culture_id and s.culture_id in self.world.cultures:
                lid = self.world.cultures[s.culture_id].language_id
                if lid and lid in self.world.languages:
                    from simworld.languages import Language

                    cand_lg = self.world.languages[lid]
                    if isinstance(cand_lg, Language):
                        src_lang = cand_lg
            if src_lang is not None and self.rng.random() < 0.55:
                from simworld.languages import generate_settlement_name as _gen_lang_settlement

                themed = _gen_lang_settlement(
                    src_lang, self.rng, specialization=colony.specialization, existing=used_col_names
                )
            else:
                themed = generate_specialized_settlement_name(colony.specialization, colony.biome, self.rng, used_col_names)
            colony.name = themed
            target.name = themed
            if colony.faction_id != s.faction_id and colony.faction_id in self.world.factions:
                cfac = self.world.factions[colony.faction_id]
                cfac.name = f"Free City of {themed}"
        from simworld.urban import generate_or_sync_urban_layout

        generate_or_sync_urban_layout(self.world, colony)

        impact = 8 if target.biome == Biome.VOLCANIC else (7 if target.is_danger_zone else 6)
        self._emit(
            event_type="OVERSEAS_COLONY_FOUNDED" if overseas else "COLONY_FOUNDED",
            impact_score=impact,
            actor_ids=[ruler.id, founder.id],
            settlement_id=colony.id,
            summary=(
                f"{'Colony ships' if overseas else 'Expedition'} from {s.name} ({col_spec.subrace}) founded {colony.name} in {colony.biome.value}{fac_note}, "
                f"led by {founder.name} of House {founder.house} with {settlers} settlers."
            ),
        )
        excavate_lost_tech_from_region(self.world, colony, founder, target, self.rng, self._emit)
        try_rediscover_buried_artifact(
            self.world,
            finder_settlement=colony,
            finder_label=f"settlers led by {founder.name}",
            finder_race=colony.race,
            rng=self.rng,
            emit=self._emit,
            region_id=target.id,
            actor_ids=[founder.id],
            min_burial_years=600,
            prob=0.08,
        )
        if overseas and self.world.world_map is not None:
            cid = self.world.world_map.continent_of(colony.x, colony.y)
            cfac = self.world.factions.get(colony.faction_id)
            if cfac is not None and cid and cid not in cfac.known_continents:
                cfac.known_continents.append(cid)
            meet_neighbours(self.world, colony.faction_id, colony.x, colony.y, self._emit, " as the first colonists landed")

    def _act_attempt_dragon_bond(self, s: Settlement, ruler: Character) -> None:
        if self.world.year < self._bond_cd.get(s.id, 0):
            self._act_research_arcane(s, ruler)
            return
        self._bond_cd[s.id] = self.world.year + 45
        self._dragonbond_attempts += 1

        skill = (
            0.35 * ruler.trait("courage")
            + 0.40 * ruler.trait("cunning")
            + 0.25 * ruler.trait("curiosity")
        )
        peak_bonus = 0.015 if s.biome == Biome.VOLCANIC else 0.0
        tech_bonus = min(0.015, max(0.0, (s.tech_level - 1.8) * 0.003))
        wyrm_lore_mult = 1.45 if "wyrm_lore" in s.known_techs else 1.0
        dragonborn_mult = 1.45 if get_race_spec(ruler.subrace_id).has_trait("dragonbond_affinity") else 1.0
        psych_dragon_mult = get_dragonbond_psychology_multiplier(ruler)
        success_prob = clamp(
            (0.004 + 0.024 * skill + peak_bonus + tech_bonus) * wyrm_lore_mult * dragonborn_mult * psych_dragon_mult,
            0.005,
            0.135,
        )

        if self.rng.random() < success_prob:
            self.world.dragonbond_houses.add(ruler.house)
            self.world.ever_bonded_houses.add(ruler.house)
            ruler.is_dragon_tamer = True
            self._dragonbond_forged_count += 1
            s.tech_level = round(min(10.0, s.tech_level + 0.40), 3)
            self._emit(
                event_type="DRAGONBOND_FORGED",
                impact_score=10,
                actor_ids=[ruler.id],
                settlement_id=s.id,
                summary=(
                    f"TURNING POINT: {ruler.name} of House {ruler.house} ventured into the wyrm lairs "
                    f"near {s.name} and forged a bloodline Dragonbond! House {ruler.house} now commands the flame."
                ),
            )
            if self.rng.random() < 0.28:
                forge_legendary_artifact(
                    self.world,
                    settlement=s,
                    creator=ruler,
                    archetype=self.rng.choice(("Crown", "Relic")),
                    origin_deed="upon forging a bloodline Dragonbond",
                    rng=self.rng,
                    emit=self._emit,
                    is_cursed=False,
                )
        else:
            # High risk of death on failed taming
            casualties = max(8, int(s.population * 0.07))
            s.population = max(15, s.population - casualties)
            if self.rng.random() < 0.62:
                self._kill_character(ruler, "incinerated attempting a Dragonbond")
                self._emit(
                    event_type="DRAGONBOND_FAILED",
                    impact_score=8,
                    actor_ids=[ruler.id],
                    settlement_id=s.id,
                    summary=(
                        f"{ruler.name} of House {ruler.house} died in dragonfire attempting to forge a "
                        f"Dragonbond outside {s.name}."
                    ),
                )
            else:
                self._emit(
                    event_type="DRAGONBOND_FAILED",
                    impact_score=5,
                    actor_ids=[ruler.id],
                    settlement_id=s.id,
                    summary=(
                        f"{ruler.name} of House {ruler.house} survived a failed Dragonbond ritual near {s.name}, "
                        f"losing {casualties} retainers."
                    ),
                )

    def _reach_cost(self, a: Settlement, b: Settlement) -> float | None:
        """Travel cost a->b if the factions are in contact and a route (land, or sea within naval reach) exists."""
        r = travel(self.world, a.x, a.y, b.x, b.y)
        if r is None or (r.overseas and not can_reach(self.world, a.faction_id, b.faction_id)):
            return None
        return r.cost

    def _act_diplomacy(self, s: Settlement, ruler: Character) -> None:
        living_others = [o for o in self.world.living_settlements() if o.id != s.id]
        if not living_others:
            return
        foreign = [o for o in living_others if o.faction_id != s.faction_id and self._reach_cost(s, o) is not None]
        if foreign:
            partner = min(foreign, key=lambda o: self._reach_cost(s, o))
            rel = get_or_create_relation(self.world, s.faction_id, partner.faction_id)
            if rel.status != DiplomacyStatus.AT_WAR:
                rel.score = round(clamp(rel.score + 4.5 + 4.0 * ruler.trait("empathy"), -100.0, 100.0), 2)
                s.allies.add(partner.id)
                partner.allies.add(s.id)
        # Aid a hungry ally or same-faction town if any
        friends = [
            o for o in living_others
            if o.faction_id == s.faction_id or o.id in s.allies
        ]
        if friends:
            target = min(friends, key=lambda o: o.food / max(o.population, 1))
            if s.food > s.population * 1.6 and target.food < target.population * 1.1:
                gift = min(s.food * 0.15, target.population * 0.5)
                s.food -= gift
                target.food += gift

    def _act_raid_conquer(self, s: Settlement, ruler: Character) -> None:
        if self.world.year < self._war_cd.get(s.id, 0):
            return
        targets = [
            o for o in self.world.living_settlements()
            if o.id != s.id and o.faction_id != s.faction_id and self._reach_cost(s, o) is not None
        ]
        if not targets:
            return
        defender = min(targets, key=lambda o: self._reach_cost(s, o))
        rel = get_or_create_relation(self.world, s.faction_id, defender.faction_id)
        if rel.status in (DiplomacyStatus.ALLIED, DiplomacyStatus.TRUCE):
            return

        self._war_cd[s.id] = self.world.year + 14
        # Border skirmish stokes diplomatic hostility & conflict_heat (feeds Half-Orc emergence!)
        rel.score = round(clamp(rel.score - 14.0, -100.0, 100.0), 2)
        rel.grudge += 10.0
        defender.conflict_heat += 1
        s.allies.discard(defender.id)
        defender.allies.discard(s.id)
        s.rivals.add(defender.id)
        defender.rivals.add(s.id)

        atk_loss = max(5, int(s.population * 0.04))
        def_loss = max(6, int(defender.population * 0.06))
        s.population = max(20, s.population - atk_loss)
        defender.population = max(20, defender.population - def_loss)
        loot = defender.food * 0.14
        defender.food = max(0.0, defender.food - loot)
        s.food += loot
        self._emit(
            event_type="WAR_RAID",
            impact_score=6,
            actor_ids=[aid for aid in (ruler.id, defender.ruler_id) if aid is not None],
            settlement_id=defender.id,
            summary=(
                f"Border raiders from {s.name} (House {ruler.house}) struck {defender.name}, "
                f"seizing {int(loot)} food and driving relations down to {rel.score:.0f}."
            ),
        )

    # ------------------------------------------------------------------
    # PHASE 4: Aging, Death, Succession & Dynasty Lifecycle
    # ------------------------------------------------------------------
    def _phase_aging_and_succession(self) -> None:
        living_towns = self.world.living_settlements()
        chars = self.world.characters
        # Ensure any retired legendary adventurer who ascended to a throne is tracked in living_char_ids
        for st in living_towns:
            if st.ruler_id is not None and st.ruler_id not in self._living_char_ids:
                rc = chars.get(st.ruler_id)
                if rc and rc.alive:
                    self._register_character(rc)

        living_chars = [chars[cid] for cid in sorted(self._living_char_ids)]

        # 1. Age characters & evaluate race-specific lifespan mortality (Liches are immortal!)
        for c in living_chars:
            c.age += 1
            # Seasoned rulers slowly gain levels (no RNG: spread by id so they don't all level in one year)
            if c.role in ("RULER", "FOUNDER") and c.level < 12 and (self.world.year + c.id) % 15 == 0:
                c.level += 1
                ensure_subclass(self.world, c)
            if c.is_lich or c.affliction == "VAMPIRE":
                continue
            s = self.world.settlements.get(c.settlement_id) if c.settlement_id else None
            if s and s.alive and s.ruler_id == c.id:
                if try_lichdom_ritual(self.world, s, c, self.rng, self._emit, self._kill_character):
                    continue
                if not c.alive:
                    continue
            tech = s.tech_level if (s and s.alive) else 1.0
            spec = get_race_spec(c.subrace_id)
            death_prob = compute_annual_mortality(
                c.age,
                c.subrace_id,
                tech,
                extra_lifespan=(
                    (50 if c.is_chosen else 0)
                    + get_character_bloodline_lifespan_delta(c)
                    + get_character_psychology_lifespan_delta(c)
                ),
            )

            if self.rng.random() < death_prob:
                if "MORTAL_ASCENSION" in c.completed_ambitions:
                    cause = "ascended beyond the mortal veil"
                elif "SEEK_IMMORTALITY" in c.completed_ambitions:
                    cause = "faded when their Ageless Elixir waned"
                else:
                    cause = "old age" if c.age >= int(spec.lifespan_min * 0.78) else "illness"
                self._kill_character(c, cause)

        # 2. Heirs born to living rulers (reproductive window & cadence scaled by race lifespan!)
        living_by_house: dict[str, list[Character]] = {}
        for cid in self._living_char_ids:
            c = self.world.characters[cid]
            living_by_house.setdefault(c.house, []).append(c)

        for s in living_towns:
            ruler = chars.get(s.ruler_id) if s.ruler_id else None
            if not ruler or not ruler.alive or ruler.is_lich:
                continue
            r_spec = get_race_spec(ruler.subrace_id)
            house_members = living_by_house.get(ruler.house, [])
            unlanded_heirs = [
                m for m in house_members
                if m.id != ruler.id and m.role == "HEIR" and m.settlement_id == s.id
            ]
            is_bonded = ruler.house in self.world.dragonbond_houses
            heir_cap = 3 if is_bonded else 2
            min_parent_age = max(18, int(r_spec.lifespan_min * 0.25))
            max_parent_age = max(46, int(r_spec.lifespan_min * 0.68))
            window_scale = 28.0 / max(28.0, float(max_parent_age - min_parent_age))
            birth_base = (
                (0.125 if is_bonded else 0.095)
                * max(0.20, window_scale)
                * get_character_fertility_multiplier(ruler)
            )

            if min_parent_age <= ruler.age <= max_parent_age and len(unlanded_heirs) < heir_cap and ruler.children_count < 5:
                famine_penalty = 0.45 if (s.food / max(s.population, 1)) < 0.7 else 1.0
                if self.rng.random() < (birth_base * famine_penalty):
                    # Phase 7 (Step 7.2): Ensure adult ruler has a biologically validated consort so child has 2 parents
                    consort = ensure_ruler_consort(
                        self.world, ruler, self.rng, existing_houses=self._existing_houses
                    )
                    if consort is not None and consort.id not in self._living_char_ids:
                        self._register_character(consort)
                        living_by_house.setdefault(consort.house, []).append(consort)
                    child = spawn_character(
                        self.world,
                        house=ruler.house,
                        subrace_id=ruler.subrace_id,
                        age=0,
                        parent_id=ruler.id,
                        second_parent_id=consort.id if consort is not None else None,
                        settlement_id=s.id,
                        role="HEIR",
                        rng=self.rng,
                        parent_traits=ruler.traits,
                        existing_houses=self._existing_houses,
                    )
                    if ruler.is_chosen or ruler.chosen_generations > 0:
                        child.chosen_generations = max(1, ruler.chosen_generations) + 1
                    ruler.children_count += 1
                    if consort is not None:
                        consort.children_count += 1
                    self._living_char_ids.add(child.id)
                    living_by_house.setdefault(child.house, []).append(child)

        # 3. Resolve succession for any living settlement whose ruler died
        for s in living_towns:
            ruler = chars.get(s.ruler_id) if s.ruler_id else None
            if ruler and ruler.alive:
                continue
            self._resolve_succession(s, ruler)

        # 4. Check for any Dragonbond houses whose last living member has perished
        self._audit_extinct_houses()

    def _resolve_succession(self, s: Settlement, old_ruler: Character | None) -> None:
        if old_ruler is not None and not old_ruler.alive and self.rng.random() < 0.25:
            celebrate_royal_funeral(self.world, s, old_ruler, self._emit)
        old_house = old_ruler.house if old_ruler else None
        active_ruler_ids = {
            st.ruler_id for st in self.world.living_settlements() if st.ruler_id is not None
        }

        heir: Character | None = None
        candidates: list[Character] = []
        if old_house:
            # Phase 7 (Step 7.5): Family-tree-first succession (direct children -> siblings -> same-house kin)
            candidates = [
                self.world.characters[cid] for cid in self._living_char_ids
                if self.world.characters[cid].house == old_house
                and cid not in active_ruler_ids
                and self.world.characters[cid].role != "CONSORT"
            ]
            if candidates:
                direct = [
                    c for c in candidates
                    if old_ruler and (c.parent_id == old_ruler.id or c.second_parent_id == old_ruler.id or c.id in old_ruler.children_ids)
                ]
                sibs = (
                    [sb for sb in get_siblings(self.world, old_ruler.id) if sb.alive and sb.id not in active_ruler_ids and sb.house == old_house]
                    if old_ruler is not None
                    else []
                )
                pool = direct if direct else (sibs if sibs else candidates)
                if is_elective_succession(self.world, s.faction_id):
                    # Elective Republic / Merchant Republic / Theocracy / Oligarchy picks highest-skill candidate
                    heir = max(candidates, key=lambda c: (sum(c.skills.values()) if c.skills else 0, c.age, -c.id))
                else:
                    heir = max(pool, key=lambda c: (c.age, -c.id))

        if heir is not None:
            heir.role = "RULER"
            heir.settlement_id = s.id
            s.ruler_id = heir.id
            nh = ensure_noble_house(self.world, heir.house, race=heir.race)
            nh.head_id = heir.id
            if old_ruler and (heir.parent_id == old_ruler.id or heir.second_parent_id == old_ruler.id):
                nh.generation_count += 1
            transfer_artifacts_on_succession(self.world, s, old_ruler, heir)
            if heir.chosen_generations > 0:
                s.chosen_bloodline_gens = max(s.chosen_bloodline_gens, heir.chosen_generations)
            is_bonded = heir.house in self.world.dragonbond_houses
            self._emit(
                event_type="SUCCESSION",
                impact_score=6 if is_bonded else 3,
                actor_ids=[aid for aid in (old_ruler.id if old_ruler else None, heir.id) if aid],
                settlement_id=s.id,
                summary=(
                    f"{heir.name} (age {heir.age}) inherited rule of {s.name}, continuing House {heir.house}"
                    + (" and its Dragonbond." if is_bonded else ".")
                ),
            )
            in_regency = begin_regency_if_minor(self.world, s, heir, self.rng, self._emit)
            if not in_regency and self.rng.random() < 0.35:
                celebrate_royal_coronation(self.world, s, heir, self._emit)
            other_heirs = [c for c in candidates if c.id != heir.id]
            handle_succession_dispute_among_heirs(self.world, s, heir, other_heirs, self.rng, self._emit)
            for oh in other_heirs:
                if oh.house != heir.house:
                    self._active_houses.add(oh.house)
                    self._existing_houses.add(oh.house)
            return

        # Check if a foreign Noble House holds an active Inheritance Claim -> Personal Union or War of Succession
        s.regent_name = None
        s.regent_house = None
        s.regent_ambition = 0.0
        s.regency_until_age = 0
        claimant_fac = check_foreign_inheritance_claim_on_extinction(
            self.world, s, old_house, self.rng, self._emit, declare_war
        )
        if claimant_fac is not None:
            c_spec = get_race_spec(claimant_fac.subrace_id)
            gov_age = max(20, int(c_spec.lifespan_min * self.rng.uniform(0.28, 0.42)))
            cl_ruler = self.world.characters.get(claimant_fac.ruler_id) if claimant_fac.ruler_id else None
            gov_parent_id = (
                cl_ruler.id
                if (cl_ruler is not None and cl_ruler.age >= gov_age + min_reproductive_age_for_subrace(cl_ruler.subrace_id))
                else None
            )
            governor = self._spawn_and_register_char(
                self.world,
                house=claimant_fac.ruling_house,
                subrace_id=claimant_fac.subrace_id,
                age=gov_age,
                parent_id=gov_parent_id,
                settlement_id=s.id,
                role="RULER",
                rng=self.rng,
            )
            s.ruler_id = governor.id
            transfer_artifacts_on_succession(self.world, s, old_ruler, governor)
            return

        # No heir of old house available -> new noble house rises from the settlement's race
        s_spec = get_race_spec(s.subrace_id)
        age = max(20, int(s_spec.lifespan_min * self.rng.uniform(0.28, 0.42)))
        new_ruler = spawn_character(
            self.world,
            house="",
            subrace_id=s.subrace_id,
            age=age,
            parent_id=None,
            settlement_id=s.id,
            role="RULER",
            rng=self.rng,
            existing_houses=self._existing_houses,
        )
        new_house = new_ruler.house
        self._register_character(new_ruler)
        s.ruler_id = new_ruler.id
        transfer_artifacts_on_succession(self.world, s, old_ruler, new_ruler)

        self._emit(
            event_type="NEW_DYNASTY_RISEN",
            impact_score=6 if (old_house in self.world.dragonbond_houses) else 5,
            actor_ids=[new_ruler.id],
            settlement_id=s.id,
            summary=(
                f"With no surviving heir of House {old_house or 'Unknown'} in {s.name} ({s_spec.subrace}), "
                f"{new_ruler.name} founded House {new_house} and claimed leadership."
            ),
        )

    def _audit_extinct_houses(self) -> None:
        living_houses = {self.world.characters[cid].house for cid in self._living_char_ids}
        extinct_now = [h for h in self._active_houses if h not in living_houses]
        for house in sorted(extinct_now):
            self._active_houses.discard(house)
            founded = self.world.house_founding_years[house]
            self.world.house_extinction_years[house] = self.world.year
            lifespan = self.world.year - founded
            if house in self.world.dragonbond_houses:
                self.world.dragonbond_houses.discard(house)
                self._dragonbond_lost_count += 1
                self._emit(
                    event_type="DRAGONBOND_LOST",
                    impact_score=10,
                    summary=(
                        f"END OF AN ERA: House {house} went extinct after {lifespan} years. "
                        f"Their bloodline Dragonbond died with them, leaving the eastern corridor vulnerable once more."
                    ),
                )
            elif lifespan >= 120:
                self._emit(
                    event_type="DYNASTY_EXTINCT",
                    impact_score=6,
                    summary=f"Noble House {house} went extinct after enduring for {lifespan} years.",
                )

    def _kill_character(self, c: Character, cause: str) -> None:
        if not c.alive:
            return
        c.alive = False
        c.death_year = self.world.year
        c.death_cause = cause
        self._living_char_ids.discard(c.id)
        if c.planar_mark == "SOUL_BOUND":
            settle_soul_contract_on_death(self.world, c, self._emit)

    def _destroy_settlement(self, s: Settlement, cause: str, impact_score: int) -> None:
        if not s.alive:
            return
        if s.population >= 40:
            lc = cause.lower()
            mig_cause = "WAR" if any(k in lc for k in ("sack", "siege", "war", "conquest")) else "DISASTER"
            trigger_crisis_refugees(
                self.world, s, mig_cause, cause, 0.30, self.rng, self._emit, deduct_origin=False
            )
        s.alive = False
        s.destroyed_year = self.world.year
        s.population = 0
        self._settlements_razed += 1
        if self.world.great_wonders:
            handle_wonder_on_city_destroyed(self.world, s, cause, self._emit)

        region = self.world.regions[s.region_id]
        if region.settled_by == s.id:
            region.settled_by = None

        # Any remaining techs in the destroyed settlement are buried in ruins & on the MapTile
        remaining_techs = sorted(s.known_techs)
        for tid in remaining_techs:
            region.buried_techs.add(tid)
        if self.world.world_map is not None:
            tile = self.world.world_map.tile_at(s.x, s.y)
            tile.buried_techs.update(remaining_techs)
        s.has_archive = False
        s.archive_level = 0

        # Any tracked characters residing in the destroyed settlement perish
        dead_actors: list[int] = []
        for cid in sorted(self._living_char_ids):
            c = self.world.characters[cid]
            if c.settlement_id == s.id:
                self._kill_character(c, f"perished in the fall of {s.name} ({cause})")
                dead_actors.append(c.id)

        self._emit(
            event_type="SETTLEMENT_RAZED",
            impact_score=impact_score,
            actor_ids=dead_actors,
            settlement_id=s.id,
            summary=f"{s.name} ({s.biome.value}) fell to {cause} and was reduced to ruins.",
        )
        bury_artifacts_on_city_razed(self.world, s, cause, self._emit)
        create_living_dungeon_from_ruin(self.world, s, cause, self._emit)
        check_global_tech_extinction(self.world, remaining_techs, s, cause, self._emit)

    def _check_continent_extinction(self) -> bool:
        if self.world.extinct:
            return True
        if not self.world.living_settlements():
            self.world.extinct = True
            self.world.extinction_year = self.world.year
            self._audit_extinct_houses()
            self._emit(
                event_type="CONTINENT_EXTINCTION",
                impact_score=10,
                summary=(
                    f"EXTINCTION: The last surviving settlement perished in year {self.world.year}. "
                    f"Humanity vanished from the dragon continent."
                ),
            )
            return True
        return False
