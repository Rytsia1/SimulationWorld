"""Command-line interface for running simulations and extracting histories."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from simworld.engine import SimulationConfig, SimulationEngine
from simworld.extractor import (
    format_ages_report,
    format_ancients_report,
    format_causes_report,
    format_character_bio_report,
    format_chronicle,
    format_cultures_report,
    format_festivals_report,
    format_guilds_report,
    format_houses_report,
    format_languages_report,
    format_magic_report,
    format_migrations_report,
    format_pantheon_chronicle,
    list_notable_houses,
    run_batch_test,
    trace_lineage,
)
from simworld.storage import (
    export_web_json,
    load_ancient_civilization_profiles,
    load_ancient_settlements,
    load_arcane_institutions,
    load_artifacts,
    load_canon_constraints,
    load_canon_entities,
    load_civilizations_summary,
    load_doctrine_variations,
    load_dungeons,
    load_eco_zones,
    load_geography_features,
    load_geography_summary,
    load_historical_anchors,
    load_historical_consequences,
    load_historical_memories,
    load_historical_validations,
    load_magical_discoveries,
    load_political_institutions,
    load_political_profiles,
    load_political_validations,
    load_provenance,
    load_regional_practices,
    load_religious_institutions,
    load_species_catalog,
    load_worldgen_meta,
    save_simulation,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="simworld",
        description="Headless deterministic autonomous fantasy history simulator & story extractor.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # 1. run
    p_run = sub.add_parser("run", help="Run a single deterministic simulation and save to SQLite + JSONL.")
    p_run.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed (default: 42)")
    p_run.add_argument("--years", type=int, default=10_000, help="Target years to simulate (default: 10000)")
    p_run.add_argument(
        "--snapshot-interval",
        type=int,
        default=10,
        help="Years between telemetry snapshots (default: 10)",
    )
    p_run.add_argument("--width", type=int, default=60, help="Map width in tiles (48..240, default: 60)")
    p_run.add_argument("--height", type=int, default=60, help="Map height in tiles (48..240, default: 60)")
    p_run.add_argument(
        "--profile",
        type=str,
        default="BALANCED",
        choices=["BALANCED", "SUPERCONTINENT", "ARCHIPELAGO", "HIGHLAND", "VERDANT", "ARID_VOLCANIC"],
        help="Macro-geography profile (default: BALANCED)",
    )
    p_run.add_argument(
        "--out",
        type=str,
        default=None,
        help="Output SQLite DB path (default: output/sim_seed<seed>_<years>y.db)",
    )
    p_run.add_argument(
        "--no-jsonl",
        action="store_true",
        help="Skip automatic events.jsonl export alongside the SQLite DB.",
    )
    p_run.add_argument(
        "--web-json",
        action="store_true",
        help="Also export a unified JSON bundle for the interactive web History Visualizer.",
    )
    p_run.add_argument(
        "--ascii-map",
        action="store_true",
        help="Print a mini ASCII terrain map and biome distribution summary after the run.",
    )
    p_run.add_argument(
        "--fiend-intensity",
        type=float,
        default=1.0,
        help="Multiplier for Abyssal Rift and Infernal Pact frequency (default: 1.0).",
    )
    p_run.add_argument(
        "--canon",
        type=str,
        default=None,
        help="Optional path to a custom canon JSON overlay file.",
    )
    p_run.add_argument(
        "--canon-strict",
        action="store_true",
        help="Enforce CanonValidator in STRICT mode (raise on any canon violation).",
    )

    # 2. chronicle
    p_chron = sub.add_parser("chronicle", help="Display major history events (default impact_score >= 7).")
    p_chron.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_chron.add_argument("--min-impact", type=int, default=7, help="Minimum impact score 1..10 (default: 7)")
    p_chron.add_argument("--min-year", type=int, default=None, help="Start year filter")
    p_chron.add_argument("--max-year", type=int, default=None, help="End year filter")
    p_chron.add_argument("--limit", type=int, default=80, help="Max events to print (default: 80; 0=all)")

    # 3. lineage
    p_lin = sub.add_parser("lineage", help="Trace a dynasty (house) or character parent_id tree.")
    p_lin.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_lin.add_argument("--house", type=str, default=None, help="House name to trace (default: most notable house)")
    p_lin.add_argument("--char-id", type=int, default=None, help="Root character ID to trace via parent_id")
    p_lin.add_argument("--list-houses", action="store_true", help="List top notable houses in the simulation")
    p_lin.add_argument("--max-nodes", type=int, default=120, help="Maximum genealogy tree nodes to print")

    # 4. batch
    p_batch = sub.add_parser("batch", help="Run multi-seed batch benchmark and print comparative stats.")
    p_batch.add_argument("--seeds", type=int, default=20, help="Number of seeds to run (default: 20)")
    p_batch.add_argument("--start-seed", type=int, default=1, help="Starting seed value (default: 1)")
    p_batch.add_argument("--years", type=int, default=10_000, help="Years per seed (default: 10000)")
    p_batch.add_argument("--save-json", type=str, default=None, help="Optional path to save raw batch JSON")

    # 5. artifacts
    p_art = sub.add_parser("artifacts", help="Inspect Legendary Artifacts, Properties, Ownership Chains & Provenance.")
    p_art.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_art.add_argument("--limit", type=int, default=20, help="Max artifacts to print (default: 20; 0=all)")
    p_art.add_argument("--json", action="store_true", help="Emit JSON output")

    # 6. dungeons
    p_dng = sub.add_parser("dungeons", help="Inspect permanent Living Dungeons, buried techs, seals & excavations.")
    p_dng.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_dng.add_argument("--limit", type=int, default=20, help="Max dungeons to print (default: 20; 0=all)")

    # 7. pantheon
    p_pan = sub.add_parser("pantheon", help="Inspect the 10-Domain Pantheon ranks, schisms, falls & Apocalyptic Cults.")
    p_pan.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_pan.add_argument("--limit", type=int, default=25, help="Max key divine events to print (default: 25)")

    # 8. ages
    p_age = sub.add_parser("ages", help="Segment the simulation timeline into automatically named Dynamic Ages.")
    p_age.add_argument("db", type=str, help="Path to simulation SQLite .db file")

    # 9. magic
    p_mag = sub.add_parser("magic", help="Inspect Ley Lines, Arcane Orders, Mythals & Wild Magic Zones.")
    p_mag.add_argument("db", type=str, help="Path to simulation SQLite .db file")

    # 10. guilds
    p_gld = sub.add_parser("guilds", help="Inspect independent Guilds, Orders, Institutions & Historical Records.")
    p_gld.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_gld.add_argument("--limit", type=int, default=12, help="Max guilds to print (default: 12; 0=all)")

    # 11. houses
    p_hs = sub.add_parser("houses", help="Inspect Noble Houses, Marriage Alliances, Rivalries & Court Intrigue.")
    p_hs.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_hs.add_argument("--limit", type=int, default=15, help="Max noble houses to print (default: 15; 0=all)")

    # 12. migrations
    p_mig = sub.add_parser("migrations", help="Inspect Migration Waves, Refugee Exoduses & Cultural Exchanges.")
    p_mig.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_mig.add_argument("--limit", type=int, default=20, help="Max migration waves to print (default: 20; 0=all)")

    # 13. ancients
    p_anc = sub.add_parser("ancients", help="Inspect Pre-Timeline Ancient Civilizations, 7-Pillar Profiles, Ancient Settlements, Ruins & Provenance.")
    p_anc.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_anc.add_argument("--json", action="store_true", help="Emit JSON output")

    # 14. festivals
    p_fest = sub.add_parser("festivals", help="Inspect Seasonal Events, Festivals, Weddings, Coronations & Memorial Days.")
    p_fest.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_fest.add_argument("--limit", type=int, default=20, help="Max festivals to print (default: 20; 0=all)")

    # 15. cultures
    p_cul = sub.add_parser("cultures", help="Inspect True Cultural Identities, Languages, Legal Systems & Hybridizations.")
    p_cul.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_cul.add_argument("--limit", type=int, default=15, help="Max cultures to print (default: 15; 0=all)")

    # 16. causes
    p_cau = sub.add_parser("causes", help="Inspect Historical Causality domino chains or explain why Event #N happened.")
    p_cau.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_cau.add_argument("--top", type=int, default=5, help="Top multi-step domino chains to print (default: 5)")
    p_cau.add_argument("--event-id", type=int, default=None, help="Explain why a specific Event #ID happened & its cascade")

    # 17. canon
    p_can = sub.add_parser("canon", help="Inspect registered Canon Entities, Constraints, and Historical Anchors.")
    p_can.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_can.add_argument("--type", dest="entity_type", type=str, default=None, help="Filter canon entities by type (e.g. DEITY, RACE, MAGICAL_LAW)")

    # 18. provenance
    p_prv = sub.add_parser("provenance", help="Inspect procedural generation seeds, generator versions, and entity provenance.")
    p_prv.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_prv.add_argument("--type", dest="entity_type", type=str, default=None, help="Filter records by entity_type (e.g. settlement, culture, deity)")
    p_prv.add_argument("--generator", dest="generator_name", type=str, default=None, help="Filter records by generator name (e.g. geography, cultures)")
    p_prv.add_argument("--limit", type=int, default=30, help="Max provenance records to print (default: 30; 0=all)")

    # 19. geography
    p_geo = sub.add_parser("geography", help="Inspect landforms, hydrology (rivers, lakes, watersheds, deltas, aquifers), climate, resources & canon pins.")
    p_geo.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_geo.add_argument("--type", dest="feature_type", type=str, default=None, help="Filter features by type (RIVER, LAKE, WATERSHED, RIVER_DELTA, UNDERGROUND_WATER, CANON_PIN)")

    # 20. ecology
    p_eco = sub.add_parser("ecology", help="Inspect Species Database, Food Webs, EcoZone populations, canopy cover, climate shifts & contamination.")
    p_eco.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_eco.add_argument("--biome", type=str, default=None, help="Filter EcoZones by biome (e.g. FOREST, VOLCANIC, TUNDRA)")
    p_eco.add_argument("--category", type=str, default=None, help="Filter Species Catalog by category (FLORA, FAUNA, MAGICAL_CREATURE)")

    # 21. civilizations
    p_civ = sub.add_parser("civilizations", help="Inspect 5-polity Civilizations, 9-pillar Settlement Identities, Specializations, Urban Districts & Validation.")
    p_civ.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_civ.add_argument("--tier", type=str, default=None, help="Filter polities by tier (City-State, Tribal Confederation, Merchant Republic, Kingdom, Empire)")
    p_civ.add_argument("--specialization", type=str, default=None, help="Filter settlements by specialization (e.g. TIMBER, METALLURGY, MARITIME_TRADE, AGRICULTURE, MAGICAL_RESEARCH)")

    # 22. languages
    p_lang = sub.add_parser("languages", help="Inspect Language Families, Phonology, Grammar, Naming Conventions, Core Lexicons, Sound Shifts & Loanwords.")
    p_lang.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_lang.add_argument("--family", type=str, default=None, help="Filter languages by family (e.g. Commonic, Elvish, Dwarvic, Draconic, Syncretic-Creole)")
    p_lang.add_argument("--limit", type=int, default=20, help="Max languages to print (default: 20; 0=all)")

    # 23. bio
    p_bio = sub.add_parser("bio", help="Generate a strictly event-grounded Historical Biography for a tracked character.")
    p_bio.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_bio.add_argument("--char-id", type=int, default=None, help="Character ID to inspect (defaults to highest-reputation figure)")
    p_bio.add_argument("--house", type=str, default=None, help="Pick the highest-reputation figure of a specific Noble House")

    # 24. politics
    p_pol = sub.add_parser("politics", help="Inspect 6 Government Forms, 6-Domain Law Codes, 6-Pillar Militaries, 5-Factor Economies & Political Institutions.")
    p_pol.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_pol.add_argument("--gov", dest="gov_form", type=str, default=None, help="Filter by government form (MONARCHY, REPUBLIC, OLIGARCHY, THEOCRACY, TRIBAL_CONFEDERATION, MERCHANT_REPUBLIC)")

    # 25. religion
    p_rel = sub.add_parser("religion", help="Inspect Phase 9 Religious Institutions, Regional Practices & Canon-Validated Doctrine Variations.")
    p_rel.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_rel.add_argument("--deity", type=str, default=None, help="Filter by canonical deity ID (e.g. LIGHT, NATURE, FORGE, KNOWLEDGE)")
    p_rel.add_argument("--json", action="store_true", help="Emit JSON output")

    # 26. arcane
    p_arc = sub.add_parser("arcane", help="Inspect Phase 9 Arcane Institutions, Magical Discoveries & MAGICAL_LAW compliance.")
    p_arc.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_arc.add_argument("--school", type=str, default=None, help="Filter by arcane school (e.g. Evocation, Abjuration, Divination)")
    p_arc.add_argument("--category", type=str, default=None, help="Filter discoveries by category (NEW_SPELL, NEW_ENCHANTMENT, MAGICAL_APPLICATION, FORBIDDEN_EXPERIMENT)")
    p_arc.add_argument("--json", action="store_true", help="Emit JSON output")

    # 27. history
    p_hist = sub.add_parser("history", help="Inspect Phase 11 Emergent Historical Consequences, Historical Memory & Consistency Validation.")
    p_hist.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_hist.add_argument("--kind", type=str, default=None, help="Filter memories by kind (FALLEN_KINGDOM, MISINTERPRETATION, FORGOTTEN_LANGUAGE, HERO_LEGEND, LEGACY_TRADITION)")
    p_hist.add_argument("--json", action="store_true", help="Emit JSON output")

    # 28. generate (Phase 12: World Generation Interface & Quality Control)
    p_gen = sub.add_parser("generate", help="Configure, Preview, Validate (6-category QC) & Save a new initial World State.")
    p_gen.add_argument("--seed", type=int, default=42, help="World seed (default: 42)")
    p_gen.add_argument(
        "--world-size",
        type=str,
        default="STANDARD",
        choices=["COMPACT", "STANDARD", "LARGE", "HUGE", "CONTINENTAL", "COLOSSAL", "CUSTOM"],
        help="Map size preset (COMPACT 48, STANDARD 60, LARGE 80, HUGE 120, CONTINENTAL 180, COLOSSAL 240, CUSTOM)",
    )
    p_gen.add_argument("--width", type=int, default=None, help="Custom map width (48..240, used with --world-size CUSTOM)")
    p_gen.add_argument("--height", type=int, default=None, help="Custom map height (48..240, used with --world-size CUSTOM)")
    p_gen.add_argument(
        "--geography-profile",
        type=str,
        default="BALANCED",
        choices=["BALANCED", "SUPERCONTINENT", "ARCHIPELAGO", "HIGHLAND", "VERDANT", "ARID_VOLCANIC"],
        help="Geography profile bias",
    )
    p_gen.add_argument("--civ-density", type=float, default=1.0, help="Civilization density (0.5..2.0)")
    p_gen.add_argument("--pop-density", type=float, default=1.0, help="Population density (0.5..2.0)")
    p_gen.add_argument("--magic-prevalence", type=float, default=1.0, help="Magical prevalence (0.25..2.0)")
    p_gen.add_argument("--ancient-density", type=float, default=1.0, help="Ancient civilization density (0.25..1.5)")
    p_gen.add_argument("--cultural-diversity", type=float, default=1.0, help="Cultural diversity (0.5..2.0)")
    p_gen.add_argument("--name", type=str, default=None, help="Optional display name for saved world")
    p_gen.add_argument("--save-db", type=str, default=None, help="Optional SessionStore SQLite DB path to save validated initial world state")
    p_gen.add_argument("--json", action="store_true", help="Emit JSON preview + validation report")

    # 29. planar (Named Planar Lords, Personal Soul Contracts, Nine Hells, Abyss & Celestial Realms)
    p_pln = sub.add_parser("planar", help="Inspect Named Planar Lords (Archdevils, Demon Lords, Archangels), Soul Contracts & Planar Artifacts.")
    p_pln.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_pln.add_argument("--plane", type=str, default=None, choices=["NINE_HELLS", "THE_ABYSS", "CELESTIAL_REALMS"], help="Filter Planar Lords by plane")
    p_pln.add_argument("--json", action="store_true", help="Emit JSON output")

    # 30. corsairs (Pirate Havens, Corsairs, Privateers & Free Mercenary Companies)
    p_cor = sub.add_parser("corsairs", help="Inspect Pirate Havens, Corsair Captains, Privateers & Free Mercenary Companies.")
    p_cor.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_cor.add_argument("--json", action="store_true", help="Emit JSON output")

    # 31. wonders (Great Wonders & Multi-Generation Megaprojects)
    p_wnd = sub.add_parser("wonders", help="Inspect Great Wonders, active Megaproject Races, Builder Lineages & Wonder Ruins.")
    p_wnd.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_wnd.add_argument(
        "--status",
        type=str,
        default=None,
        choices=["COMPLETED", "UNDER_CONSTRUCTION", "DAMAGED", "RUINED", "ABANDONED"],
        help="Filter Wonders by status",
    )
    p_wnd.add_argument("--json", action="store_true", help="Emit JSON output")

    # 32. councils (World Councils, Multilateral Summits, Binding Treaties & Rogue States)
    p_cnc = sub.add_parser("councils", help="Inspect World Councils, Multilateral Summits, Treaties & Rogue States.")
    p_cnc.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_cnc.add_argument("--active", action="store_true", help="Show only currently active treaties")
    p_cnc.add_argument("--json", action="store_true", help="Emit JSON output")

    # 33. afflictions (Vampire Covens, Night Courts, Lycanthrope Packs & Witch Hunter Orders)
    p_aff = sub.add_parser("afflictions", help="Inspect Vampire Covens, Night Courts, Lycanthrope Packs & Witch Hunter Orders.")
    p_aff.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_aff.add_argument("--json", action="store_true", help="Emit JSON output")

    # 34. landmarks (Natural Primordial Landmarks & Extreme Terrain Scars)
    p_lm = sub.add_parser("landmarks", help="Inspect Permanent Map Landmarks & Extreme Terrain Mutation Scars.")
    p_lm.add_argument("db", type=str, help="Path to simulation SQLite .db file")
    p_lm.add_argument("--origin", choices=["NATURAL", "HISTORY"], default=None, help="Filter landmarks by origin")
    p_lm.add_argument("--json", action="store_true", help="Emit JSON output")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "run":
        from simworld.config import clamp_map_dim, recommended_max_settlements

        out_path = Path(args.out) if args.out else Path("output") / f"sim_seed{args.seed}_{args.years}y.db"
        mw = clamp_map_dim(args.width)
        mh = clamp_map_dim(args.height)
        engine = SimulationEngine(
            SimulationConfig(
                seed=args.seed,
                years=args.years,
                snapshot_interval=args.snapshot_interval,
                map_width=mw,
                map_height=mh,
                geography_profile=args.profile,
                max_active_settlements=recommended_max_settlements(mw, mh),
                fiend_intensity=args.fiend_intensity,
                canon_path=args.canon,
                canon_strict=args.canon_strict,
            )
        )
        result = engine.run()
        db_file, jsonl_file = save_simulation(result, out_path, export_jsonl=not args.no_jsonl)
        st = result.stats
        print(f"Simulation complete in {result.elapsed_seconds:.3f}s")
        print(
            f"  Seed: {st['seed']} | Outcome: {st['outcome']} | Years: {st['years_simulated']:,} | "
            f"Final Pop: {st['final_population']:,} | Peak Pop: {st['peak_population']:,} (Year {st['peak_population_year']})"
        )
        print(
            f"  Active Settlements: {st['active_settlements']} | Total Founded: {st['total_settlements_founded']} | "
            f"Razed: {st['settlements_razed']} | Avg Tech: {st['avg_tech_level']}"
        )
        print(
            f"  Dragonbonds Forged: {st['dragonbond_forged']} | Lost: {st['dragonbond_lost']} | "
            f"Active Bonded Houses: {st['active_dragonbond_houses']}"
        )
        print(
            f"  Factions Active: {st.get('active_factions', 0)}/{st.get('total_factions', 0)} | "
            f"Wars: {st['wars_fought']} | Archives Burned: {st.get('archives_burned', 0)} | "
            f"Tech Lost/Rediscovered: {st.get('techs_lost', 0)}/{st.get('techs_rediscovered', 0)}"
        )
        print(
            f"  Emergent Races: {st.get('emerged_races', 'none')} "
            f"(Events: {st.get('emergent_events', 0)}) | "
            f"Rifts: {st.get('abyssal_rifts_opened', 0)} | Pacts: {st.get('infernal_pacts_signed', 0)} | "
            f"Blood War Clashes: {st.get('blood_war_clashes', 0)}"
        )
        print(
            f"  Ecology -> Domestications: {st.get('domestications', 0)} | "
            f"Extinct Species: {st.get('extinct_species', 'none')} | "
            f"Rampages/Blockades: {st.get('apex_rampages', 0)}/{st.get('trade_blockades', 0)} | "
            f"Spore Outbreaks: {st.get('corpse_bomb_outbreaks', 0)}"
        )
        print(
            f"  Celestials -> Chosen: {st.get('chosen_anointed', 0)} | "
            f"Celestial Hosts: {st.get('celestial_descents', 0)} | "
            f"Lands Purified: {st.get('lands_purified', 0)} | "
            f"Holy Wars: {st.get('holy_wars', 0)}"
        )
        print(
            f"  The Weave -> Final Stability: {st.get('final_weave_stability', 100.0)}/100 | "
            f"Spellplagues: {st.get('spellplagues', 0)} | "
            f"Dead Magic Zones: {st.get('dead_magic_zones', 0)} | "
            f"Arcane Golden Ages: {st.get('forbidden_rituals_succeeded', 0)}"
        )
        print(
            f"  Lichdom -> Ascended: {st.get('liches_ascended', 0)} | "
            f"Destroyed: {st.get('liches_destroyed', 0)} | "
            f"Reformations: {st.get('lich_reformations', 0)} | "
            f"Necropolises: {st.get('necropolises_risen', 0)} | "
            f"Longest Reign: {st.get('longest_lich_reign', 0):,}y"
        )
        print(
            f"  Shadow Orders -> Ops: {st.get('shadow_ops', 0)} | Purged Cells: {st.get('shadow_purges', 0)} | "
            f"Harper Rescues: {st.get('harper_rescues', 0)} | Zhentarim Mercs: {st.get('zhentarim_contracts', 0)} | "
            f"Enclave Saves: {st.get('enclave_interventions', 0)} | Cult Whispers: {st.get('cult_whispers', 0)}"
        )
        print(
            f"  Adventurers -> Parties: {st.get('parties_formed', 0)} | Quests Posted/Done/Escalated: "
            f"{st.get('quests_posted', 0)}/{st.get('quests_completed', 0)}/{st.get('quests_escalated', 0)} | "
            f"TPKs: {st.get('party_tpks', 0)} | Legends Retired: {st.get('heroes_retired', 0)}"
        )
        print(
            f"  Artifacts -> Forged: {st.get('artifacts_forged', 0)} | Looted: {st.get('artifacts_looted', 0)} | "
            f"Buried/Rediscovered: {st.get('artifacts_buried', 0)}/{st.get('artifacts_rediscovered', 0)} | "
            f"Longest Burial: {st.get('longest_artifact_burial', 0):,}y"
        )
        print(
            f"  Trade -> Active/Total Routes: {st.get('trade_routes_active', 0)}/{st.get('trade_routes_total', 0)} | "
            f"Disruptions: {st.get('trade_disruptions', 0)} | Supply Shocks: {st.get('trade_supply_shocks', 0)} | "
            f"Trade Wars: {st.get('trade_wars', 0)} | Zhentarim Smuggling: {st.get('trade_smuggling', 0)}"
        )
        print(
            f"  Dungeons -> Created: {st.get('dungeons_created', 0)} | Delves: {st.get('dungeons_delved', 0)} | "
            f"Depleted: {st.get('dungeons_depleted', 0)} | Ancient Threats Awakened: {st.get('dungeon_threats_awakened', 0)}"
        )
        print(
            f"  Pantheon -> Greater Deities: {st.get('greater_deities', 0)} | Fallen: {st.get('deities_fallen', 0)} | "
            f"Ascensions: {st.get('mortal_ascensions', 0)} | Schisms: {st.get('faith_schisms', 0)} | "
            f"Apocalyptic Cults: {st.get('apocalyptic_cults_born', 0)} | Conversions: {st.get('faith_conversions', 0)}"
        )
        print(
            f"  Magic -> Avg Arcane: {st.get('avg_arcane_level', 0.0)} | Academies: {st.get('academies_founded', 0)} | "
            f"Orders: {st.get('arcane_orders_founded', 0)} | Mythals Woven/Shattered: "
            f"{st.get('mythals_woven', 0)}/{st.get('mythals_shattered', 0)} | "
            f"Wild Magic Zones/Surges: {st.get('wild_magic_zones', 0)}/{st.get('wild_surges', 0)}"
        )
        print(
            f"  Guilds -> Active/Total: {st.get('guilds_active', 0)}/{st.get('guilds_founded', 0)} | "
            f"Regicides: {st.get('guild_assassinations', 0)} | Royal Defiances: {st.get('guild_defiances', 0)} | "
            f"Economic Leverages: {st.get('guild_leverages', 0)} | Guild Wars/Alliances: "
            f"{st.get('guild_wars', 0)}/{st.get('guild_alliances', 0)}"
        )
        print(
            f"  Urban -> Cities/Towns/Villages/Hamlets: "
            f"{st.get('cities_count', 0)}/{st.get('towns_count', 0)}/{st.get('villages_count', 0)}/{st.get('hamlets_count', 0)} | "
            f"Tier Upgrades: {st.get('settlement_upgrades', 0)} | Buildings Built: {st.get('buildings_constructed', 0)}"
        )
        print(
            f"  Court -> Marriages: {st.get('marriages_forged', 0)} | "
            f"Regencies/Usurpations: {st.get('regencies_begun', 0)}/{st.get('regent_usurpations', 0)} | "
            f"Disputes/Unions: {st.get('succession_disputes', 0)}/{st.get('inheritances_claimed', 0)} | "
            f"Court Assassinations: {st.get('court_assassinations', 0)} | Rivalries: {st.get('house_rivalries', 0)}"
        )
        print(
            f"  Migration -> Waves: {st.get('migration_waves_total', 0)} ({st.get('total_migrants_moved', 0):,} moved) | "
            f"War/Disaster: {st.get('refugees_war', 0)}/{st.get('refugees_disaster', 0)} | "
            f"Persecution: {st.get('persecution_exoduses', 0)} | Economic: {st.get('economic_migrations', 0)} | "
            f"Cultural Exchanges: {st.get('cultural_exchanges', 0)} | Turned Away: {st.get('refugees_turned_away', 0)}"
        )
        print(
            f"  Ancients -> Pre-Timeline Civs: {st.get('ancient_civs_total', 0)} | "
            f"Languages Deciphered: {st.get('languages_deciphered', 0)}/{st.get('ancient_civs_total', 0)} | "
            f"Secrets Unlocked: {st.get('ancient_secrets_unlocked', 0)}/{st.get('ancient_civs_total', 0)} | "
            f"Curse Backfires: {st.get('ancient_backfires', 0)}"
        )
        print(
            f"  Festivals -> Total: {st.get('festivals_total', 0)} | "
            f"Harvest: {st.get('harvest_festivals', 0)} | Religious: {st.get('religious_festivals', 0)} | "
            f"Weddings/Coronations: {st.get('royal_weddings', 0)}/{st.get('royal_coronations', 0)} | "
            f"Memorials: {st.get('memorial_days', 0)}"
        )
        print(
            f"  Cultures -> Living/Total: {st.get('cultures_living', 0)}/{st.get('cultures_total', 0)} | "
            f"Hybridized: {st.get('cultures_hybridized', 0)} | Diverged: {st.get('cultures_diverged', 0)} | "
            f"Reforms: {st.get('cultural_shifts', 0)} | Royal Funerals: {st.get('royal_funerals', 0)}"
        )
        total_ev = max(1, int(st.get("total_events", 1)))
        linked_ev = int(st.get("causal_links_total", 0))
        print(
            f"  Causality -> Linked Events: {linked_ev:,}/{total_ev:,} ({100.0 * linked_ev / total_ev:.1f}%) | "
            f"Causal Trees: {st.get('causal_chains_count', 0):,} | "
            f"Longest Domino Chain: {st.get('longest_causal_chain', 1)} steps"
        )
        print(f"  Events Logged: {st['total_events']:,} (Major >=7: {st['major_events']:,})")
        print(f"  SQLite DB : {db_file}")
        if jsonl_file:
            print(f"  JSONL Log : {jsonl_file}")
        if args.web_json:
            web_json_path = export_web_json(result, db_file.with_name(f"{db_file.stem}_web.json"))
            print(f"  Web JSON  : {web_json_path}")
        if args.ascii_map and result.world.world_map is not None:
            wm = result.world.world_map
            dist = wm.biome_distribution()
            total_tiles = wm.width * wm.height
            print("\n=== 60x60 BIOME DISTRIBUTION & MINI ASCII MAP ===")
            print("  " + " | ".join(f"{b}: {c} ({100.0 * c / total_tiles:.1f}%)" for b, c in dist.items()))
            print("  Legend: ~ OCEAN | . PLAINS | F FOREST | V VOLCANIC | T TUNDRA | C COASTAL | U UNDERGROUND | * City")
            coords = [(s.x, s.y) for s in result.world.living_settlements()]
            print(wm.render_ascii(settlement_coords=coords, step_x=1, step_y=2))
        return 0

    if args.command == "chronicle":
        limit = None if args.limit == 0 else args.limit
        print(
            format_chronicle(
                args.db,
                min_impact=args.min_impact,
                min_year=args.min_year,
                max_year=args.max_year,
                limit=limit,
            )
        )
        return 0

    if args.command == "lineage":
        if args.list_houses:
            houses = list_notable_houses(args.db, top_n=15)
            print(f"{'House':<18} | {'Founded':>7} | {'Extinct':>7} | {'Span':>5} | {'Members':>7} | {'Dragonbond':<10}")
            print("-" * 70)
            for h in houses:
                ext = str(h["extinction_year"]) if h["extinction_year"] is not None else "Living"
                bond = "YES" if h["dragonbound"] else "No"
                print(
                    f"{h['house']:<18} | {h['founded_year']:>7} | {ext:>7} | "
                    f"{h['lifespan']:>5} | {h['members']:>7} | {bond:<10}"
                )
            return 0
        print(
            trace_lineage(
                args.db,
                house=args.house,
                root_char_id=args.char_id,
                max_nodes=args.max_nodes,
            )
        )
        return 0

    if args.command == "batch":
        rows, report = run_batch_test(
            num_seeds=args.seeds,
            years=args.years,
            start_seed=args.start_seed,
        )
        print(report)
        if args.save_json:
            p = Path(args.save_json)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(rows, indent=2), encoding="utf-8")
            print(f"Saved batch stats JSON to {p}")
        return 0

    if args.command == "artifacts":
        arts = load_artifacts(args.db)
        if args.json:
            print(json.dumps({"artifacts": arts}, indent=2))
            return 0
        if not arts:
            print("No Legendary Artifacts recorded in this simulation.")
            return 0
        shown = arts if args.limit == 0 else arts[: args.limit]
        print(f"=== LEGENDARY ARTIFACTS ({len(shown)}/{len(arts)}) ===")
        for a in shown:
            cursed = " [CURSED]" if a["is_cursed"] else ""
            holder = a["holder_settlement_name"] if a["status"] == "HELD" and a["holder_settlement_name"] else a["status"]
            burial_note = f" | Longest Burial: {a['longest_burial_years']:,}y" if a["longest_burial_years"] > 0 else ""
            loc = a.get("current_location") or holder
            props = ", ".join(a.get("properties") or [])
            prov = a.get("origin_ancient_civ_id") or a.get("canon_anchor_id") or "Modern Era"
            print(
                f"\n#{a['id']} {a['name']} ({a['archetype']}{cursed}) — {a['bonus_summary']}\n"
                f"   Origin: Year {a['origin_year']:,} by {a['creator_name']} ({a['creator_race']}) | Provenance: {prov}\n"
                f"   Location: {loc} | Status: {holder} | Looted: {a['times_looted']}x | Buried: {a['times_buried']}x | "
                f"Rediscovered: {a['times_rediscovered']}x{burial_note}"
            )
            if props:
                print(f"   Properties: {props}")
            for entry in a["history"]:
                print(f"     Y{int(entry['year']):>5} [{entry['event']:<12}] {entry['detail']}")
        return 0

    if args.command == "dungeons":
        dungeons = load_dungeons(args.db)
        if not dungeons:
            print("No Living Dungeons recorded in this simulation.")
            return 0
        shown = dungeons if args.limit == 0 else dungeons[: args.limit]
        print(f"=== LIVING DUNGEONS ({len(shown)}/{len(dungeons)}) ===")
        for d in shown:
            seal = "None"
            if d["sealed_threat"]:
                state = "AWAKENED!" if d["sealed_threat_awakened"] else "SEALED"
                seal = f"{d['sealed_threat']} ({state})"
            techs = ", ".join(d["buried_techs"]) if d["buried_techs"] else "none remaining"
            print(
                f"\n#{d['id']} {d['name']} ({d['origin_race']} · {d['biome']}) — Fallen Year {d['created_year']:,} ({d['fall_cause']})\n"
                f"   Status: {d['status']} | Layers: {d['layers_explored']}/{d['max_layers']} | Tier {d['danger_tier']} | "
                f"Seal: {seal} | Buried Techs: {techs}"
            )
            for disc in d["discoveries"]:
                print(f"     - {disc}")
        return 0

    if args.command == "pantheon":
        print(format_pantheon_chronicle(args.db, max_events=args.limit))
        return 0

    if args.command == "ages":
        print(format_ages_report(args.db))
        return 0

    if args.command == "magic":
        print(format_magic_report(args.db))
        return 0

    if args.command == "guilds":
        print(format_guilds_report(args.db, limit=args.limit))
        return 0

    if args.command == "houses":
        print(format_houses_report(args.db, limit=args.limit))
        return 0

    if args.command == "migrations":
        print(format_migrations_report(args.db, limit=args.limit))
        return 0

    if args.command == "ancients":
        profiles = load_ancient_civilization_profiles(args.db)
        asetts = load_ancient_settlements(args.db)
        if args.json:
            print(json.dumps({"profiles": profiles, "ancient_settlements": asetts}, indent=2))
            return 0
        print(format_ancients_report(args.db))
        if profiles:
            print(f"\n=== 7-PILLAR ANCIENT CIVILIZATION PROFILES ({len(profiles)}) ===")
            for p in profiles:
                print(
                    f"\n[{p['ancient_civ_id']}] {p['name']} (Anchor: {p['canon_anchor_id']})\n"
                    f"   Culture   : {p['culture']}\n"
                    f"   Tech      : {p['technology']}\n"
                    f"   Religion  : {p['religion']}\n"
                    f"   Politics  : {p['political_system']}\n"
                    f"   Magic     : {p['magical_knowledge']}\n"
                    f"   Economy   : {p['economy']}\n"
                    f"   Influence : {p['historical_influence']}"
                )
        if asetts:
            print(f"\n=== ANCIENT SETTLEMENTS & TYPED RUINS ({len(asetts)}) ===")
            for a in asetts:
                print(
                    f"  [#{a['id']}] {a['name']} ({a['ancient_civ_id']} | {a['role']} -> {a['ruin_type']}) "
                    f"Y{a['founded_year']}..Y{a['abandoned_year']} | Peak Pop {a['peak_population']:,} | {a['biome']}"
                )
        return 0

    if args.command == "festivals":
        print(format_festivals_report(args.db, limit=args.limit))
        return 0

    if args.command == "cultures":
        print(format_cultures_report(args.db, limit=args.limit))
        return 0

    if args.command == "causes":
        print(format_causes_report(args.db, top_n=args.top, event_id=args.event_id))
        return 0

    if args.command == "canon":
        entities = load_canon_entities(args.db)
        anchors = load_historical_anchors(args.db)
        constraints = load_canon_constraints(args.db)
        if args.entity_type:
            needle = args.entity_type.strip().upper()
            entities = [e for e in entities if e["entity_type"].upper() == needle]
        print(f"=== CANON REGISTRY ({len(entities)} entities, {len(anchors)} historical anchors) ===")
        if constraints:
            print("\nConstraints:")
            for k, v in sorted(constraints.items()):
                if k == "custom_rules" and not v:
                    continue
                print(f"  - {k}: {v}")
        if entities:
            print("\nCanon Entities:")
            for e in entities:
                lock = "IMMUTABLE" if e["immutable"] else "MUTABLE"
                print(f"  [{e['entity_type']:<20}] {e['id']:<32} | {e['name']} ({lock}; src={e['source']})")
        if anchors:
            print("\nHistorical Anchors:")
            for a in anchors:
                status = f"TRIGGERED (Event #{a['triggered_event_id']})" if a["triggered"] else a["anchor_mode"]
                print(f"  Y{int(a['year']):>6} | {a['id']:<30} | {a['name']} [{status}]")
        return 0

    if args.command == "provenance":
        meta = load_worldgen_meta(args.db)
        records = load_provenance(
            args.db,
            entity_type=args.entity_type,
            generator_name=args.generator_name,
        )
        shown = records if args.limit == 0 else records[: args.limit]
        print(
            f"=== GENERATION PROVENANCE ({len(shown)}/{len(records)} records | "
            f"worldgen v{meta.get('worldgen_version', '?')} | fp={meta.get('worldgen_fingerprint', '?')}) ==="
        )
        gen_vers = meta.get("generator_versions") or {}
        if gen_vers:
            print("\nGenerator Versions:")
            for gname, gver in sorted(gen_vers.items()):
                print(f"  - {gname:<20} v{gver}")
        if shown:
            print("\nProvenance Records:")
            for r in shown:
                tmpl = f" tmpl={r['template_id']}" if r.get("template_id") else ""
                parents = f" parents={','.join(r['parent_entities'])}" if r["parent_entities"] else ""
                canon = f" canon={','.join(r['canon_refs'])}" if r["canon_refs"] else ""
                print(
                    f"  #{r['sequence']:>3} [{r['record_key']:<28}] gen={r['generator_name']}@{r['generator_version']} "
                    f"Y{r['simulation_year']} seed={r['seed']}{tmpl}{parents}{canon}"
                )
        return 0

    if args.command == "geography":
        summary = load_geography_summary(args.db)
        features = load_geography_features(args.db, feature_type=args.feature_type)
        print(
            f"=== WORLD GEOGRAPHY ({summary.get('width', '?')}x{summary.get('height', '?')} | "
            f"{len(features)} features) ==="
        )
        lf_dist = summary.get("landformDistribution") or {}
        if lf_dist:
            print("\nLandforms:")
            print("  " + ", ".join(f"{k}: {v}" for k, v in lf_dist.items()))
        clim = summary.get("climateSummary") or {}
        if clim:
            print(
                f"\nClimate Summary: Avg Temp {clim.get('avgTemperature')}C "
                f"(min {clim.get('minTemperature')}C, max {clim.get('maxTemperature')}C) | "
                f"Avg Rain {clim.get('avgRainfall')} | Avg Humidity {clim.get('avgHumidity')} | "
                f"Avg Seasonality {clim.get('avgSeasonalVariation')}"
            )
        res_sum = summary.get("resourceSummary") or {}
        if res_sum:
            print("\nNatural Resources (9 types):")
            for rname, rstat in res_sum.items():
                print(
                    f"  - {rname:<18} tiles={rstat.get('tiles', 0):>4} | "
                    f"avg={rstat.get('avgRichness', 0.0):.3f} | max={rstat.get('maxRichness', 0.0):.3f}"
                )
        if features:
            print("\nGeography Features:")
            for f in features:
                print(f"  [{f['feature_type']:<17}] {f['name']:<28} {json.dumps(f['summary'])}")
        return 0

    if args.command == "ecology":
        species = load_species_catalog(args.db, category=args.category)
        zones = load_eco_zones(args.db, biome=args.biome)
        extinct = [sp["name"] for sp in species if sp["extinct"]]
        print(
            f"=== ECOLOGY & SPECIES DATABASE ({len(species)} species | {len(zones)} EcoZones | "
            f"{len(extinct)} extinct) ==="
        )
        if extinct:
            print(f"Extinct Species: {', '.join(extinct)}")
        if species:
            by_role: dict[str, int] = {}
            for sp in species:
                by_role[sp["trophic_role"]] = by_role.get(sp["trophic_role"], 0) + 1
            print("Trophic Roles: " + ", ".join(f"{k}: {v}" for k, v in sorted(by_role.items())))
        if zones:
            print("\nEcoZones:")
            for z in zones:
                top_sp = sorted(z["species_populations"].items(), key=lambda kv: (-kv[1], kv[0]))[:4]
                top_str = ", ".join(f"{k}:{v:.0f}" for k, v in top_sp)
                print(
                    f"  {z['id']:<18} | Flora:{z['resource_abundance']:>5.1f} | Canopy:{z['canopy_cover']:>5.1f} | "
                    f"dTemp:{z['climate_temp_offset']:>+5.1f}C | Magic:{z['magical_contamination']:>4.1f} | "
                    f"Stress:{z['ecological_stress']:>4.1f} | Top: {top_str}"
                )
        return 0

    if args.command == "civilizations":
        data = load_civilizations_summary(
            args.db,
            tier=args.tier,
            specialization=args.specialization,
        )
        factions = data["factions"]
        settlements = data["settlements"]
        districts = data["urban_districts"]
        validations = data["validations"]
        by_sid: dict[int, list[dict[str, object]]] = {}
        for d in districts:
            by_sid.setdefault(int(d["settlement_id"]), []).append(d)

        living_facs = [f for f in factions if f["alive"]]
        living_sts = [s for s in settlements if s["alive"]]
        err_cnt = sum(1 for v in validations if v["severity"] == "ERROR")
        val_status = "VALID" if err_cnt == 0 else f"INVALID ({err_cnt} errors)"
        print(
            f"=== CIVILIZATIONS & SETTLEMENTS ({len(living_facs)}/{len(factions)} polities | "
            f"{len(living_sts)}/{len(settlements)} settlements | {len(districts)} districts | Validation: {val_status}) ==="
        )
        if living_facs:
            by_tier: dict[str, int] = {}
            for f in living_facs:
                by_tier[str(f["tier"])] = by_tier.get(str(f["tier"]), 0) + 1
            print("Polity Tiers: " + ", ".join(f"{k}: {v}" for k, v in sorted(by_tier.items())))
            print("\nActive Polities:")
            for f in living_facs:
                print(
                    f"  [{f['tier']:<20}] {f['name']:<34} | Gov: {f.get('government_type', 'N/A'):<26} | "
                    f"Race: {f['race']:<10} | Valid: {'yes' if f['civilization_valid'] else 'NO'}"
                )
        if living_sts:
            print("\nLiving Settlements:")
            for s in living_sts:
                ps = s.get("placement_scores") or {}
                d_list = by_sid.get(int(s["id"]), [])
                d_names = ", ".join(str(d["name"]) for d in d_list[:4])
                print(
                    f"  {s['name']:<16} ({s['urban_tier']:<7}, pop {s['population']:>5,}) | "
                    f"Spec: {s.get('specialization', 'N/A'):<16} | Gov: {s.get('government_type', 'N/A'):<20} | "
                    f"Arch: {s.get('architecture_style', 'N/A'):<24} | Place:{ps.get('total', 0.0):.2f} | "
                    f"Pattern: {s.get('urban_layout_pattern', 'N/A')} ({len(d_list)} districts: {d_names})"
                )
        if validations:
            print(f"\nValidation Diagnostics ({len(validations)}):")
            for v in validations[:15]:
                print(f"  [{v['severity']}] {v['code']} ({v['entity_type']}:{v['entity_id']}): {v['message']}")
        return 0

    if args.command == "languages":
        print(format_languages_report(args.db, family=args.family, limit=args.limit))
        return 0

    if args.command == "bio":
        print(format_character_bio_report(args.db, char_id=args.char_id, house=args.house))
        return 0

    if args.command == "politics":
        profiles = load_political_profiles(args.db, gov_form=args.gov_form)
        insts = load_political_institutions(args.db)
        vals = load_political_validations(args.db)
        by_fid: dict[int, list[dict[str, object]]] = {}
        for ins in insts:
            by_fid.setdefault(int(ins["faction_id"]), []).append(ins)
        err_cnt = sum(1 for v in vals if v["severity"] == "ERROR")
        v_status = "VALID" if err_cnt == 0 else f"INVALID ({err_cnt} errors)"
        print(
            f"=== POLITICAL & ECONOMIC PROFILES ({len(profiles)} realms | {len(insts)} institutions | Validation: {v_status}) ==="
        )
        by_gov: dict[str, int] = {}
        for p in profiles:
            by_gov[str(p["government_form"])] = by_gov.get(str(p["government_form"]), 0) + 1
        if by_gov:
            print("Governments: " + ", ".join(f"{k}: {v}" for k, v in sorted(by_gov.items())))
        for p in profiles:
            law = p["law_code"]
            mil = p["military"]
            eco = p["economy"]
            f_insts = by_fid.get(int(p["faction_id"]), [])
            inst_str = ", ".join(f"{i['category']}:{i['name']}({i['influence']:.0f})" for i in f_insts[:4])
            print(
                f"\n[#{p['faction_id']}] {p['faction_name']} | {p['government_form']} "
                f"({p['executive_title']} / {p['legislative_body']} · Cent {p['centralization']:.2f} · Valid: {'yes' if p['valid'] else 'NO'})\n"
                f"   Laws     : Inherit={law['inheritance']} | Prop={law['property_law']} | Tax={law['taxation']} | "
                f"Crime={law['crime']} | Mil={law['military_obligation']} | Cit={law['citizenship']}\n"
                f"   Military : Primary={mil['primary_pillar']} (Prof:{mil['professional_army']:.0%} Feud:{mil['feudal_levies']:.0%} "
                f"Merc:{mil['mercenary_forces']:.0%} Mil:{mil['militia']:.0%} Nav:{mil['naval_forces']:.0%} Spec:{mil['specialized_units_share']:.0%}) | "
                f"Units: {', '.join(mil['specialized_units'])}\n"
                f"   Economy  : {eco['primary_sector']} + {eco['secondary_sector']} (Geo:{eco['geography_driver']}, Res:{eco['resource_driver']}, "
                f"Pop:{eco['population_scale']:,}, Infra:{eco['infrastructure_score']:.2f}, Trade:{eco['trade_connections_count']}, Fiscal:{eco['fiscal_capacity']:.0f})\n"
                f"   Insts ({len(f_insts)}): {inst_str}"
            )
        return 0

    if args.command == "religion":
        insts = load_religious_institutions(args.db, deity_id=args.deity)
        pracs = load_regional_practices(args.db, deity_id=args.deity)
        docs = load_doctrine_variations(args.db, deity_id=args.deity)
        if args.json:
            print(json.dumps({"institutions": insts, "regional_practices": pracs, "doctrines": docs}, indent=2))
            return 0
        print(
            f"=== RELIGIOUS INSTITUTIONS, PRACTICES & DOCTRINES "
            f"({len(insts)} institutions | {len(pracs)} regional practices | {len(docs)} doctrines) ==="
        )
        by_type: dict[str, int] = {}
        for i in insts:
            by_type[str(i["institution_type"])] = by_type.get(str(i["institution_type"]), 0) + 1
        if by_type:
            print("Institution Types: " + ", ".join(f"{k}: {v}" for k, v in sorted(by_type.items())))
        if insts:
            print("\nTop Religious Institutions:")
            for i in insts[:12]:
                status = "ACTIVE" if i["active"] else "INACTIVE"
                print(
                    f"  [#{i['id']}] {i['name']} ({i['institution_type']} | {i['deity_id']} | {status}) "
                    f"— {i['leader_title']} | Prestige {i['prestige']:.1f} | Pilgrims/y {i['pilgrims_annual']}"
                )
        if pracs:
            print("\nRegional Religious Practices:")
            for p in pracs[:10]:
                print(
                    f"  [{p['deity_id']} @ Region {p['region_id']} ({p['biome']})] {p['tradition_name']} "
                    f"— Festival: {p['sacred_festival']} | Taboo: {p['taboo']}"
                )
        if docs:
            print("\nDoctrine Variations:")
            for d in docs[:10]:
                print(
                    f"  [#{d['id']}] {d['name']} ({d['deity_id']} | {d['stance']} | Canon: {'OK' if d['canon_validated'] else 'FAIL'}) "
                    f"— {d['core_tenet']}"
                )
        return 0

    if args.command == "arcane":
        insts = load_arcane_institutions(args.db, school=args.school)
        discs = load_magical_discoveries(args.db, school=args.school, category=args.category)
        if args.json:
            print(json.dumps({"institutions": insts, "discoveries": discs}, indent=2))
            return 0
        forb = sum(1 for d in discs if d["is_forbidden"])
        all_valid = all(d["canon_validated"] for d in discs)
        print(
            f"=== ARCANE INSTITUTIONS & MAGICAL RESEARCH "
            f"({len(insts)} institutions | {len(discs)} discoveries | {forb} forbidden | Magic Laws: {'VALID' if all_valid else 'VIOLATION'}) ==="
        )
        by_type: dict[str, int] = {}
        for i in insts:
            by_type[str(i["institution_type"])] = by_type.get(str(i["institution_type"]), 0) + 1
        if by_type:
            print("Institution Types: " + ", ".join(f"{k}: {v}" for k, v in sorted(by_type.items())))
        if insts:
            print("\nArcane Institutions:")
            for i in insts[:12]:
                status = "ACTIVE" if i["active"] else "INACTIVE"
                print(
                    f"  [#{i['id']}] {i['name']} ({i['institution_type']} | {i['school']} | {status}) "
                    f"— {i['headmaster_title']} | Cap {i['research_capacity']:.1f} | Discoveries {i['discoveries_count']}"
                )
        if discs:
            print("\nMagical Discoveries:")
            for d in discs[:14]:
                tag = "FORBIDDEN" if d["is_forbidden"] else d["category"]
                print(
                    f"  [Y{d['discovered_year']}] {d['name']} ({tag} / {d['school']} / T{d['tier']} | Weave -{d['weave_cost']:.1f}) "
                    f"by {d['researcher_name']} — {d['effect_summary']}"
                )
        return 0

    if args.command == "history":
        conseqs = load_historical_consequences(args.db)
        mems = load_historical_memories(args.db, kind=args.kind)
        vals = load_historical_validations(args.db)
        if args.json:
            print(
                json.dumps(
                    {
                        "consequences": conseqs,
                        "memories": mems,
                        "consistency_issues": vals,
                        "consistency_valid": not any(v["severity"] == "ERROR" for v in vals),
                    },
                    indent=2,
                )
            )
            return 0
        err_cnt = sum(1 for v in vals if v["severity"] == "ERROR")
        v_status = "VALID" if err_cnt == 0 else f"INVALID ({err_cnt} errors)"
        print(
            f"=== EMERGENT HISTORICAL GENERATION "
            f"({len(conseqs)} consequences | {len(mems)} memories | Consistency: {v_status}) ==="
        )
        if conseqs:
            print("\nLong-Term Historical Consequences:")
            for c in conseqs[:10]:
                dep = c.get("dependency_snapshot") or {}
                print(
                    f"  [Y{c['year']}] ({c['category']} <- {c['trigger_event_type']} #{c['trigger_event_id']} | "
                    f"Driver: {dep.get('dominant_driver', 'n/a')}) {c['summary']}"
                )
        if mems:
            print("\nLiving Historical Memory:")
            for m in mems[:12]:
                dist_tag = " [DISTORTED]" if m["distorted"] else ""
                print(
                    f"  [Y{m['recorded_year']}] ({m['kind']}{dist_tag} | Acc {m['accuracy']:.2f}) "
                    f"{m['subject_name']}: {m['narrative']}"
                )
        if vals:
            print(f"\nConsistency Issues ({len(vals)}):")
            for v in vals[:10]:
                print(f"  [{v['severity']}] {v['code']} ({v['entity_type']}:{v['entity_id']}): {v['message']}")
        return 0

    if args.command == "generate":
        from simworld.config import GeographyProfile, WorldGenerationConfig, WorldSizePreset
        from simworld.persistence import SessionStore
        from simworld.world_creator import generate_preview_and_validate, save_validated_world

        gcfg = WorldGenerationConfig(
            world_seed=args.seed,
            world_size=WorldSizePreset(args.world_size),
            custom_width=args.width,
            custom_height=args.height,
            geography_profile=GeographyProfile(args.geography_profile),
            civilization_density=args.civ_density,
            population_density=args.pop_density,
            magical_prevalence=args.magic_prevalence,
            ancient_civ_density=args.ancient_density,
            cultural_diversity=args.cultural_diversity,
        )
        engine, preview, report = generate_preview_and_validate(gcfg)
        saved_meta = None
        if args.save_db:
            if not report.valid:
                if args.json:
                    print(json.dumps({"preview": preview, "validation": report.to_dict(), "saved": None}, indent=2))
                else:
                    print(f"QUALITY CONTROL FAILED ({report.error_count} errors) — save aborted.")
                return 1
            store = SessionStore(args.save_db)
            saved_meta = save_validated_world(store, engine, gcfg, name=args.name)

        if args.json:
            print(
                json.dumps(
                    {
                        "preview": preview,
                        "validation": report.to_dict(),
                        "saved": (
                            {"world_id": saved_meta["world_id"], "name": saved_meta["name"]}
                            if saved_meta is not None
                            else None
                        ),
                    },
                    indent=2,
                )
            )
            return 0 if report.valid else 1

        sc = preview["summaryCounts"]
        print(
            f"=== WORLD GENERATION PREVIEW (Seed {gcfg.world_seed} | {gcfg.world_size.value} "
            f"{preview['map']['width']}x{preview['map']['height']} | Profile: {gcfg.geography_profile.value}) ==="
        )
        print(
            f"Settlements: {sc['settlements']} | Civilizations: {sc['civilizations']} | "
            f"Cultures: {sc['cultures']} | Languages: {sc['languages']} | "
            f"Ancient Ruins: {sc['ancientRuins']} | Artifacts: {sc['artifacts']}"
        )
        biomes_str = ", ".join(f"{k}:{v}" for k, v in sorted(preview["map"]["biomeCounts"].items()))
        print(f"Biomes: {biomes_str}")
        gf = preview["geographicalFeatures"]
        print(
            f"Geo Features: {len(gf['rivers'])} rivers, {len(gf['lakes'])} lakes, "
            f"{len(gf['deltas'])} deltas, {len(gf['watersheds'])} watersheds, {len(gf['aquifers'])} aquifers"
        )
        v_status = "VALID" if report.valid else f"INVALID ({report.error_count} errors)"
        print(
            f"\nQuality Control Report: {v_status} "
            f"(Errors: {report.error_count} | Warnings: {report.warning_count})"
        )
        for cat, cnt in sorted(report.category_counts.items()):
            print(f"  - {cat}: {cnt}")
        if saved_meta is not None:
            print(f"\nSaved Initial World State: {saved_meta['world_id']} ('{saved_meta['name']}') -> {args.save_db}")
        return 0 if report.valid else 1

    if args.command == "planar":
        import sqlite3

        conn = sqlite3.connect(args.db)
        conn.row_factory = sqlite3.Row
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            lords: list[dict[str, object]] = []
            if "planar_lords" in tables:
                q = "SELECT * FROM planar_lords ORDER BY plane ASC, rank_order DESC, id ASC"
                for row in conn.execute(q).fetchall():
                    d = dict(row)
                    if args.plane and d["plane"] != args.plane:
                        continue
                    d["personality_traits"] = json.loads(d.pop("personality_traits_json", "[]") or "[]")
                    d["flaws"] = json.loads(d.pop("flaws_json", "[]") or "[]")
                    d["history"] = json.loads(d.pop("history_json", "[]") or "[]")
                    lords.append(d)
            contracts: list[dict[str, object]] = []
            if "soul_contracts" in tables:
                contracts = [dict(r) for r in conn.execute("SELECT * FROM soul_contracts ORDER BY signed_year DESC, id ASC").fetchall()]
            pacts = [dict(r) for r in conn.execute("SELECT * FROM infernal_pacts ORDER BY signed_year DESC").fetchall()] if "infernal_pacts" in tables else []
            planar_arts: list[dict[str, object]] = []
            if "artifacts" in tables:
                cols = {r[1] for r in conn.execute("PRAGMA table_info(artifacts)").fetchall()}
                if "planar_origin" in cols:
                    planar_arts = [
                        dict(r)
                        for r in conn.execute("SELECT id, name, archetype, planar_origin, creator_name, status FROM artifacts WHERE planar_origin IS NOT NULL").fetchall()
                    ]
        finally:
            conn.close()

        if args.json:
            print(json.dumps({"planarLords": lords, "soulContracts": contracts, "infernalPacts": pacts, "planarArtifacts": planar_arts}, indent=2))
            return 0

        print(f"=== PLANAR REALMS ({len(lords)} Lords | {len(contracts)} Personal Soul Contracts | {len(pacts)} Faction Pacts | {len(planar_arts)} Planar Artifacts) ===")
        for plane_key, title in (("NINE_HELLS", "NINE HELLS (Archdevils)"), ("THE_ABYSS", "THE ABYSS (Demon Lords)"), ("CELESTIAL_REALMS", "CELESTIAL REALMS (Archangels)")):
            sub_lords = [l for l in lords if l["plane"] == plane_key]
            if not sub_lords:
                continue
            print(f"\n[{title}]")
            for l in sub_lords:
                fl_s = ", ".join(str(x) for x in l["flaws"]) if l["flaws"] else "None"
                print(
                    f"  #{l['id']} {l['name']} ({l['epithet']}) | {l['faction_aspect']} | Power {l['power']} | {l['status']} | "
                    f"Contracts:{l['contracts_brokered']} Souls:{l['souls_claimed']} Rifts/Descents:{l['rifts_or_descents_led']} | Flaws: {fl_s}"
                )
        if contracts:
            print(f"\n[PERSONAL SOUL CONTRACTS ({len(contracts)})]")
            for sc in contracts[:15]:
                print(
                    f"  #{sc['id']} {sc['character_name']} (House {sc['house']}) <-> {sc['lord_name']} | "
                    f"Y{sc['signed_year']}..Y{sc['due_year']} | {sc['status']} | {sc['boon_summary']}"
                )
        if planar_arts:
            print(f"\n[PLANAR ARTIFACTS ({len(planar_arts)})]")
            for pa in planar_arts:
                print(f"  #{pa['id']} {pa['name']} ({pa['archetype']} | {pa['planar_origin']} | {pa['status']}) — {pa['creator_name']}")
        return 0

    if args.command == "corsairs":
        import sqlite3

        conn = sqlite3.connect(args.db)
        conn.row_factory = sqlite3.Row
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            fac_names = {
                int(r["id"]): str(r["name"])
                for r in conn.execute("SELECT id, name FROM factions").fetchall()
            } if "factions" in tables else {}
            havens: list[dict[str, object]] = []
            if "pirate_havens" in tables:
                for row in conn.execute("SELECT * FROM pirate_havens ORDER BY id ASC").fetchall():
                    d = dict(row)
                    d["captain_traits"] = json.loads(d.pop("captain_traits_json", "[]") or "[]")
                    d["captain_flaws"] = json.loads(d.pop("captain_flaws_json", "[]") or "[]")
                    d["history"] = json.loads(d.pop("history_json", "[]") or "[]")
                    d["sponsor_faction_name"] = fac_names.get(int(d["sponsor_faction_id"])) if d.get("sponsor_faction_id") else None
                    havens.append(d)
            mercs: list[dict[str, object]] = []
            if "mercenary_companies" in tables:
                for row in conn.execute("SELECT * FROM mercenary_companies ORDER BY id ASC").fetchall():
                    d = dict(row)
                    d["captain_traits"] = json.loads(d.pop("captain_traits_json", "[]") or "[]")
                    d["captain_flaws"] = json.loads(d.pop("captain_flaws_json", "[]") or "[]")
                    d["history"] = json.loads(d.pop("history_json", "[]") or "[]")
                    d["hired_by_faction_name"] = fac_names.get(int(d["hired_by_faction_id"])) if d.get("hired_by_faction_id") else None
                    mercs.append(d)
        finally:
            conn.close()

        if args.json:
            print(json.dumps({"pirateHavens": havens, "mercenaryCompanies": mercs}, indent=2))
            return 0

        print(f"=== CORSAIRS & FREE MERCENARY COMPANIES ({len(havens)} Pirate Havens | {len(mercs)} Free Companies) ===")
        if havens:
            print("\n[PIRATE HAVENS & CORSAIR FLEETS]")
            for h in havens:
                sp = f" | Sponsor: {h['sponsor_faction_name']}" if h["sponsor_faction_name"] else ""
                print(
                    f"  #{h['id']} {h['name']} ({int(float(h['x']))},{int(float(h['y']))}) | {h['status']} | "
                    f"Captain {h['captain_name']} ({h['captain_race']}) | Fleet {h['fleet_strength']} | "
                    f"Plunder {h['plunder']} | Raids {h['raids_conducted']}{sp}"
                )
        if mercs:
            print("\n[FREE MERCENARY COMPANIES]")
            for m in mercs:
                emp = f" | Hired by: {m['hired_by_faction_name']}" if m["hired_by_faction_name"] else ""
                print(
                    f"  #{m['id']} {m['name']} ('{m['motto']}') | {m['status']} | "
                    f"Captain {m['captain_name']} ({m['captain_race']}) | Str {m['strength']} | "
                    f"Rep {m['reputation']} | Wars {m['wars_fought']} | Betrayals {m['betrayals_count']}{emp}"
                )
        return 0

    if args.command == "wonders":
        import sqlite3

        conn = sqlite3.connect(args.db)
        conn.row_factory = sqlite3.Row
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            wonders: list[dict[str, object]] = []
            if "great_wonders" in tables:
                for row in conn.execute("SELECT * FROM great_wonders ORDER BY id ASC").fetchall():
                    d = dict(row)
                    if args.status and d["status"] != args.status:
                        continue
                    d["builders"] = json.loads(d.pop("builders_json", "[]") or "[]")
                    d["history"] = json.loads(d.pop("history_json", "[]") or "[]")
                    wonders.append(d)
        finally:
            conn.close()

        if args.json:
            print(json.dumps({"greatWonders": wonders}, indent=2))
            return 0

        stage_map = {1: "Foundation", 2: "Rising Structure", 3: "Capstone"}
        print(f"=== GREAT WONDERS & MEGAPROJECTS ({len(wonders)} total) ===")
        if not wonders:
            print("  (No Great Wonders recorded in this database.)")
            return 0
        for w in wonders:
            status = str(w["status"])
            prog_note = (
                f"Stage {w['stage']} ({stage_map.get(int(w['stage']), '?')}) {w['progress']}%"
                if status == "UNDER_CONSTRUCTION"
                else (
                    f"Repair {w['repair_progress']}%"
                    if status == "DAMAGED"
                    else (f"Completed Y{w['completed_year']}" if w.get("completed_year") else f"Started Y{w['started_year']}")
                )
            )
            ruin_note = f" | Ruined Y{w['ruined_year']} by {w['ruined_by']}" if w.get("ruined_year") else ""
            cap_note = f" | Captured {w['times_captured']}x" if int(w.get("times_captured") or 0) > 0 else ""
            sab_note = f" | Sabotaged {w['times_sabotaged']}x" if int(w.get("times_sabotaged") or 0) > 0 else ""
            print(
                f"  #{w['id']} {w['name']} [{w['category']}] — {status} ({prog_note}) | "
                f"{w['faction_name']} @ {w['settlement_name']} ({int(float(w['x']))},{int(float(w['y']))}) | "
                f"{w['generations_span']} gen(s){cap_note}{sab_note}{ruin_note}"
            )
            print(f"      Bonus: {w['bonus_summary']}")
            builders = w.get("builders") or []
            if builders:
                print(f"      Builders: {' -> '.join(str(b) for b in builders)}")
        return 0

    if args.command == "councils":
        import sqlite3

        conn = sqlite3.connect(args.db)
        conn.row_factory = sqlite3.Row
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            councils: list[dict[str, object]] = []
            if "world_councils" in tables:
                for row in conn.execute("SELECT * FROM world_councils ORDER BY year DESC, id DESC").fetchall():
                    d = dict(row)
                    d["ayes"] = json.loads(d.pop("ayes_json", "[]") or "[]")
                    d["nays"] = json.loads(d.pop("nays_json", "[]") or "[]")
                    d["abstains"] = json.loads(d.pop("abstains_json", "[]") or "[]")
                    d["passed"] = bool(d["passed"])
                    councils.append(d)
            treaties: list[dict[str, object]] = []
            if "multilateral_treaties" in tables:
                for row in conn.execute("SELECT * FROM multilateral_treaties ORDER BY active DESC, id DESC").fetchall():
                    d = dict(row)
                    d["active"] = bool(d["active"])
                    if args.active and not d["active"]:
                        continue
                    d["signatory_faction_ids"] = json.loads(d.pop("signatory_faction_ids_json", "[]") or "[]")
                    d["signatory_names"] = json.loads(d.pop("signatory_names_json", "[]") or "[]")
                    d["violator_faction_ids"] = json.loads(d.pop("violator_faction_ids_json", "[]") or "[]")
                    d["violator_names"] = json.loads(d.pop("violator_names_json", "[]") or "[]")
                    d["history"] = json.loads(d.pop("history_json", "[]") or "[]")
                    treaties.append(d)
        finally:
            conn.close()

        if args.json:
            print(json.dumps({"worldCouncils": councils, "multilateralTreaties": treaties}, indent=2))
            return 0

        active_cnt = sum(1 for t in treaties if t["active"])
        print(f"=== WORLD COUNCILS & MULTILATERAL TREATIES ({len(councils)} Summits | {active_cnt}/{len(treaties)} Active Treaties) ===")
        if treaties:
            print("\n[MULTILATERAL TREATIES]")
            for tr in treaties:
                st = "ACTIVE" if tr["active"] else "EXPIRED"
                rogues = tr.get("violator_names") or []
                r_note = f" | ROGUE VIOLATORS: {', '.join(str(x) for x in rogues)}" if rogues else ""
                print(
                    f"  #{tr['id']} {tr['name']} [{tr['treaty_type']}] — {st} (Y{tr['signed_year']}..Y{tr['expires_year']}) | "
                    f"{len(tr['signatory_names'])} signatories{r_note}"
                )
                print(f"      Effect: {tr['effect_summary']}")
        if councils and not args.active:
            print("\n[HISTORIC GRAND COUNCILS]")
            for c in councils:
                res_lbl = "RATIFIED" if c["passed"] else "DEADLOCKED"
                print(
                    f"  Y{c['year']} #{c['id']} {c['name']} [{res_lbl}] | Host: {c['host_settlement_name']} | "
                    f"Convener: {c['convener_faction_name']} | Vote: {len(c['ayes'])} AYE / {len(c['nays'])} NAY / {len(c['abstains'])} ABSTAIN"
                )
                print(f"      Trigger: {c['trigger_reason']} -> {c['outcome_summary']}")
        return 0

    if args.command == "afflictions":
        import sqlite3

        conn = sqlite3.connect(args.db)
        conn.row_factory = sqlite3.Row
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            covens: list[dict[str, object]] = []
            if "vampire_covens" in tables:
                for row in conn.execute("SELECT * FROM vampire_covens ORDER BY id ASC").fetchall():
                    d = dict(row)
                    d["member_names"] = json.loads(d.pop("member_names_json", "[]") or "[]")
                    d["history"] = json.loads(d.pop("history_json", "[]") or "[]")
                    covens.append(d)
            packs: list[dict[str, object]] = []
            if "lycan_packs" in tables:
                for row in conn.execute("SELECT * FROM lycan_packs ORDER BY id ASC").fetchall():
                    d = dict(row)
                    d["history"] = json.loads(d.pop("history_json", "[]") or "[]")
                    packs.append(d)
            hunters: list[dict[str, object]] = []
            if "hunter_orders" in tables:
                for row in conn.execute("SELECT * FROM hunter_orders ORDER BY id ASC").fetchall():
                    d = dict(row)
                    d["active"] = bool(d["active"])
                    d["history"] = json.loads(d.pop("history_json", "[]") or "[]")
                    hunters.append(d)
        finally:
            conn.close()

        if args.json:
            print(json.dumps({"vampireCovens": covens, "lycanPacks": packs, "hunterOrders": hunters}, indent=2))
            return 0

        print(f"=== SUPERNATURAL AFFLICTIONS ({len(covens)} Vampire Covens | {len(packs)} Lycan Packs | {len(hunters)} Hunter Orders) ===")
        if covens:
            print("\n[VAMPIRE COVENS & NIGHT COURTS]")
            for cv in covens:
                print(
                    f"  #{cv['id']} {cv['name']} (House {cv['bloodline_house']}) — {cv['status']} @ {cv['settlement_name']} | "
                    f"Lord: {cv['lord_name']} | Power {cv['power']} | Suspicion {cv['masquerade_suspicion']}% | "
                    f"Kin: {len(cv['member_names'])} | Feedings: {cv['feedings_count']}"
                )
        if packs:
            print("\n[LYCANTHROPE PACKS]")
            for pk in packs:
                hold = f" | Hold: {pk['hold_settlement_name']}" if pk.get("hold_settlement_name") else ""
                print(
                    f"  #{pk['id']} {pk['name']} [{pk['variant']}/{pk['biome']}] — {pk['status']} | "
                    f"{pk['alpha_name']} | Str {pk['strength']} | Rampages {pk['rampages_count']} | Infected {pk['infected_count']}{hold}"
                )
        if hunters:
            print("\n[WITCH & VAMPIRE HUNTER ORDERS]")
            for ho in hunters:
                st = "ACTIVE" if ho["active"] else "FALLEN"
                print(
                    f"  #{ho['id']} {ho['name']} ({st}) @ {ho['headquarters_name']} | {ho['grandmaster_name']} | "
                    f"Zeal {ho['zeal']} | Vampires Slain: {ho['vampires_slain']} | Lycans Slain: {ho['lycans_slain']} | Cures: {ho['cures_performed']}"
                )
        return 0

    if args.command == "landmarks":
        import sqlite3

        conn = sqlite3.connect(args.db)
        conn.row_factory = sqlite3.Row
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            scars: list[dict[str, object]] = []
            if "terrain_scars" in tables:
                for row in conn.execute("SELECT * FROM terrain_scars ORDER BY created_year ASC, id ASC").fetchall():
                    d = dict(row)
                    d["healable"] = bool(d["healable"])
                    scars.append(d)
            landmarks: list[dict[str, object]] = []
            if "map_landmarks" in tables:
                sql = "SELECT * FROM map_landmarks"
                params: tuple[object, ...] = ()
                if args.origin:
                    sql += " WHERE origin = ?"
                    params = (args.origin,)
                sql += " ORDER BY origin DESC, created_year ASC, id ASC"
                for row in conn.execute(sql, params).fetchall():
                    landmarks.append(dict(row))
        finally:
            conn.close()

        if args.json:
            print(json.dumps({"terrainScars": scars, "mapLandmarks": landmarks}, indent=2))
            return 0

        nat_count = sum(1 for lm in landmarks if lm["origin"] == "NATURAL")
        hist_count = sum(1 for lm in landmarks if lm["origin"] == "HISTORY")
        print(f"=== PERMANENT LANDMARKS & TERRAIN SCARS ({nat_count} Natural | {hist_count} History | {len(scars)} Scars) ===")
        if landmarks:
            print("\n[MAP LANDMARKS]")
            for lm in landmarks:
                yr_str = "Year 0 (Primordial)" if int(lm["created_year"]) == 0 else f"Year {lm['created_year']}"
                print(
                    f"  #{lm['id']} {lm['name']} [{lm['origin']} / {lm['kind']}] @ ({lm['x']}, {lm['y']}) — {yr_str} | "
                    f"Biome: {lm['biome']} | {lm['local_bonus_summary']}"
                )
        if scars and args.origin != "NATURAL":
            print("\n[TERRAIN MUTATION SCARS]")
            for sc in scars:
                heal_pct = int(round(float(sc["healed_fraction"]) * 100))
                heal_str = f"Soil Healed {heal_pct}%" if sc["healable"] else "Permanent Scar"
                biome_str = f" -> {sc['mutated_biome']}" if sc.get("mutated_biome") else ""
                print(
                    f"  #{sc['id']} {sc['name']} [{sc['scar_type']}{biome_str}] @ ({sc['x']}, {sc['y']}) Y{sc['created_year']} | "
                    f"Radius {sc['radius']} ({sc['tiles_mutated']} tiles) | {heal_str}"
                )
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
