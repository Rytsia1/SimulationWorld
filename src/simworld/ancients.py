"""Ancient Civilizations: Pre-Timeline Extinct Empires (Year < 0), Primordial Ruins, Forgotten Languages & Magical Secrets."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
import random
from typing import Any, Callable

from simworld.artifacts import _build_artifact_stats, build_artifact_properties
from simworld.knowledge import recompute_settlement_derived_stats
from simworld.models import (
    AncientCivilization,
    Biome,
    LegendaryArtifact,
    LivingDungeon,
    Region,
    Settlement,
    WildMagicZone,
    World,
)
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]


class RuinType(str, Enum):
    """Five canonical categories of ancient ruins (Phase 10.3)."""

    ABANDONED_CITY = "ABANDONED_CITY"
    BURIED_TEMPLE = "BURIED_TEMPLE"
    LOST_LABORATORY = "LOST_LABORATORY"
    ANCIENT_LIBRARY = "ANCIENT_LIBRARY"
    UNDERGROUND_COMPLEX = "UNDERGROUND_COMPLEX"


VALID_RUIN_TYPES: frozenset[str] = frozenset(rt.value for rt in RuinType)


@dataclass
class AncientCivilizationProfile:
    """Seven-pillar historical profile of an ancient pre-timeline civilization (Phase 10.2)."""

    culture: str
    technology: str
    religion: str
    political_system: str
    magical_knowledge: str
    economy: str
    historical_influence: str

    def to_dict(self) -> dict[str, str]:
        return {
            "culture": self.culture,
            "technology": self.technology,
            "religion": self.religion,
            "political_system": self.political_system,
            "magical_knowledge": self.magical_knowledge,
            "economy": self.economy,
            "historical_influence": self.historical_influence,
        }


@dataclass
class AncientSettlement:
    """A pre-timeline settlement (Year < 0) that thrived in the ancient era before falling into ruin (Phase 10.1)."""

    id: int
    name: str
    ancient_civ_id: str
    role: str  # CAPITAL, SANCTUARY, LABORATORY, ARCHIVE, DEEP_HOLD
    ruin_type: RuinType
    region_id: int
    biome: str
    x: float
    y: float
    founded_year: int
    abandoned_year: int
    peak_population: int
    specialization: str
    abandonment_cause: str
    ruin_dungeon_id: int | None = None
    canon_anchor_id: str | None = None
    historical_notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "ancient_civ_id": self.ancient_civ_id,
            "role": self.role,
            "ruin_type": self.ruin_type.value,
            "region_id": self.region_id,
            "biome": self.biome,
            "x": round(self.x, 1),
            "y": round(self.y, 1),
            "founded_year": self.founded_year,
            "abandoned_year": self.abandoned_year,
            "peak_population": self.peak_population,
            "specialization": self.specialization,
            "abandonment_cause": self.abandonment_cause,
            "ruin_dungeon_id": self.ruin_dungeon_id,
            "canon_anchor_id": self.canon_anchor_id,
            "historical_notes": self.historical_notes,
        }


_ANCIENT_CIV_PROFILES: dict[str, dict[str, Any]] = {
    "aether_spires": {
        "canon_anchor_id": "anchor:first_hubris",
        "capital_ruin_type": RuinType.ABANDONED_CITY,
        "profile": AncientCivilizationProfile(
            culture="Sky-spire meritocracy revering harmonic geometry, star-poetry, and crystalline architecture.",
            technology="Levitation mythallars, refined crystal optics, and precision ley-conduit stonework.",
            religion="Philosophical veneration of Vaelorin (KNOWLEDGE) and Solarius (LIGHT) as cosmic order.",
            political_system="Magocratic High Conclave of Spire-Archons elected by arcane mastery.",
            magical_knowledge="Mythallar Resonance, floating-city wards, and high-tier Transmutation & Evocation.",
            economy="Aether-crystal refinement, enchanted trade charters, and continent-wide ley-courier commerce.",
            historical_influence="Established the classical schools of arcana; their First Hubris warned all later academies against unchecked Weave tapping.",
        ),
        "secondary_sites": (
            ("Caelum Crucible", "LABORATORY", RuinType.LOST_LABORATORY, "Arcane Research", ("mythallar_core",)),
            ("Athenaeum of Aureth", "ARCHIVE", RuinType.ANCIENT_LIBRARY, "Scholarship", ("runic_metallurgy",)),
        ),
        "secondary_artifact": ("Crown", "Circlet of the Sky-Spire"),
    },
    "deep_forge": {
        "canon_anchor_id": "anchor:first_delving_breach",
        "capital_ruin_type": RuinType.UNDERGROUND_COMPLEX,
        "profile": AncientCivilizationProfile(
            culture="Clan-based subterranean stonecraft emphasizing oath-ledgers, ancestral halls, and masterwork smithing.",
            technology="Deep-shaft ventilation, runic metallurgy, vaulted basalt aqueducts, and clockwork automata.",
            religion="Devout temple-forges honoring Khorgrim (FORGE) and solemn subterranean rites of Nyxara (DARKNESS).",
            political_system="Federated Guild-Thaneship governed by the Hammer-Assembly of Deep Holds.",
            magical_knowledge="Runic Golemcraft, earth-shaping Abjuration, and permanent rune-forging.",
            economy="Orichalcum & iron extraction, masterwork arms, and deep-road subterranean trade.",
            historical_influence="Pioneered vaulted fortification engineering and runic smithing still emulated by Dwarven & Gnome holds.",
        ),
        "secondary_sites": (
            ("Sanctum of the First Anvil", "SANCTUARY", RuinType.BURIED_TEMPLE, "Sacred Craft", ("stone_vaults",)),
            ("Khaz-Vorn Foundry", "DEEP_HOLD", RuinType.ABANDONED_CITY, "Metallurgy", ("ironworking",)),
        ),
        "secondary_artifact": ("Relic", "Heart-Hammer of the Deepforge"),
    },
    "wyrm_speakers": {
        "canon_anchor_id": "anchor:wyrmfire_reckoning",
        "capital_ruin_type": RuinType.BURIED_TEMPLE,
        "profile": AncientCivilizationProfile(
            culture="Ritualistic draconic pact-culture built around basalt ziggurats, fire-oratory, and blood-oaths.",
            technology="Volcanic glasswork, thermal forge vents, and astronomical dragon-cycle calendars.",
            religion="Fiery warrior-priesthood invoking Valkor (WAR) and Khorgrim (FORGE) beneath elder wyrm auspices.",
            political_system="Theocratic Imperium of Scale-Speakers ruling tributary volcanic citadels.",
            magical_knowledge="Wyrm-Tongue Wards, fire-binding Evocation, and draconic resonance chants.",
            economy="Obsidian mining, geothermal metallurgy, and tribute from mountain passes.",
            historical_influence="Left behind the Dragon Migration calendar and anti-wyrm warding traditions across the eastern corridor.",
        ),
        "secondary_sites": (
            ("Ashen Citadel of Vyrn", "CAPITAL", RuinType.ABANDONED_CITY, "Fortress", ("dragon_calendar",)),
            ("Cinder-Catacombs of Drakkaris", "DEEP_HOLD", RuinType.UNDERGROUND_COMPLEX, "Metallurgy", ("wyrm_lore",)),
        ),
        "secondary_artifact": ("Aegis", "Scale-Bulwark of Ashvalon"),
    },
    "star_navigators": {
        "canon_anchor_id": "anchor:great_sinking",
        "capital_ruin_type": RuinType.ANCIENT_LIBRARY,
        "profile": AncientCivilizationProfile(
            culture="Cosmopolitan pelagic navigators celebrating celestial cartography, oral sea-chronicles, and tide-festivals.",
            technology="Deep-ocean astrolabes, double-hulled star-galleys, and alchemical lighthouse optics.",
            religion="Dual reverence of Thalassor (TEMPEST) and Vaelorin (KNOWLEDGE) along coastal observatories.",
            political_system="Maritime League of Observatory-Ports led by elected Navigator-Admirals.",
            magical_knowledge="Astral Ley-Weaving, navigational Divination, and storm-calming wards.",
            economy="Trans-oceanic spice & amber trade, celestial chartmaking, and coastal shipbuilding.",
            historical_influence="Charted the continental sea-lanes and ley-meridians later rediscovered by coastal republics.",
        ),
        "secondary_sites": (
            ("Tidal Crucible of Peloria", "LABORATORY", RuinType.LOST_LABORATORY, "Alchemy & Optics", ("alchemical_fire",)),
            ("Sunken Port of Meridia", "CAPITAL", RuinType.ABANDONED_CITY, "Maritime Trade", ("shipwrighting",)),
        ),
        "secondary_artifact": ("Grimoire", "Star-Charts of Peloria"),
    },
}


_ANCIENT_TEMPLATES: tuple[dict[str, object], ...] = (
    {
        "id": "aether_spires",
        "archetype": "ARCANE_SPIRES",
        "name_pool": (
            "The Aetherial Empire of Vaelor",
            "The Floating Conclave of Nether-Sol",
            "The Sky-Spire Dominion of Aureth",
        ),
        "ruin_pool": ("Sunken Spire of Vaelor", "Shattered Enclave of Nether-Sol", "Fallen Citadel of Aureth"),
        "race_label": "Primordial Aetherborn",
        "biomes": (Biome.PLAINS, Biome.FOREST),
        "fall_cause": "a pre-timeline Weave Collapse (the First Hubris)",
        "sealed_threat": "ARCANE_ANOMALY",
        "sealed_label": "Cracked Primordial Mythallar Core",
        "buried_techs": ("mythallar_core", "runic_metallurgy"),
        "artifact_archetype": "Grimoire",
        "artifact_names": ("Codex of the First Weave", "Astral Tablets of Vaelor", "Star-Spire Grimoire"),
        "language_name": "High Aether-Script",
        "secret_id": "mythallar_resonance",
        "secret_name": "Mythallar Resonance",
        "secret_effect": "+2.2 defense, accelerated Arcane growth & Ley harmony",
        "rise_range": (-5600, -4800),
        "fall_range": (-2900, -2100),
    },
    {
        "id": "deep_forge",
        "archetype": "DEEP_FORGE",
        "name_pool": (
            "The Deepforge Concord of Khaz-Barak",
            "The Adamant Hegemony of Thul-Kadar",
            "The Runesmith Kingdoms of Orichalcon",
        ),
        "ruin_pool": ("Vaults of Khaz-Barak", "Iron Depths of Thul-Kadar", "Foundry Crypts of Orichalcon"),
        "race_label": "First-Age Stoneborn",
        "biomes": (Biome.UNDERGROUND, Biome.VOLCANIC),
        "fall_cause": "an awakened subterranean Abyssal Breach",
        "sealed_threat": "ABYSSAL_SEAL",
        "sealed_label": "Obsidian Gate of the First Delving",
        "buried_techs": ("ironworking", "stone_vaults", "runic_metallurgy"),
        "artifact_archetype": "Aegis",
        "artifact_names": ("Aegis of Khaz-Barak", "Runic Bulwark of the First Forge", "Adamant Heart-Shield"),
        "language_name": "Runic Khazad-Glyph",
        "secret_id": "runic_golemcraft",
        "secret_name": "Runic Golemcraft",
        "secret_effect": "+2.4 defense & +16% siege/military might",
        "rise_range": (-6100, -5200),
        "fall_range": (-3400, -2400),
    },
    {
        "id": "wyrm_speakers",
        "archetype": "WYRM_SPEAKERS",
        "name_pool": (
            "The First Wyrm-Speakers of Drakkaris",
            "The Cinder-Throne Imperium of Ashvalon",
            "The Scale-Bound Covenant of Vyrn",
        ),
        "ruin_pool": ("Ashen Ziggurat of Drakkaris", "Cinder Sanctum of Ashvalon", "Dragonbone Vault of Vyrn"),
        "race_label": "Elder Dragonkin",
        "biomes": (Biome.VOLCANIC, Biome.TUNDRA),
        "fall_cause": "the First Great Wyrmfire Reckoning",
        "sealed_threat": "WYRM_LAIR",
        "sealed_label": "Slumbering Elder Wyrm Sepulcher",
        "buried_techs": ("dragon_calendar", "wyrm_lore"),
        "artifact_archetype": "Blade",
        "artifact_names": ("Firstfang of Drakkaris", "Ember-Sovereign Blade", "Scale-Render of Vyrn"),
        "language_name": "Old Wyrm-Tongue",
        "secret_id": "wyrm_tongue_wards",
        "secret_name": "Wyrm-Tongue Wards",
        "secret_effect": "+1.6 defense & +38% Dragon Migration warding",
        "rise_range": (-4700, -3900),
        "fall_range": (-1900, -1100),
    },
    {
        "id": "star_navigators",
        "archetype": "STAR_NAVIGATORS",
        "name_pool": (
            "The Sunken Star-Navigators of Thalassor",
            "The Pelagic Astrolabe League of Peloria",
            "The Tide-Seers of sunken Meridia",
        ),
        "ruin_pool": ("Drowned Observatory of Thalassor", "Sunken Archive of Peloria", "Tidal Obelisk of Meridia"),
        "race_label": "Star-Born Seafarers",
        "biomes": (Biome.COASTAL, Biome.PLAINS),
        "fall_cause": "the Great Sinking & Phylactery Tide",
        "sealed_threat": "DORMANT_LICH",
        "sealed_label": "Drowned Arch-Navigator's Crypt",
        "buried_techs": ("shipwrighting", "alchemical_fire"),
        "artifact_archetype": "Relic",
        "artifact_names": ("Astrolabe of Thalassor", "Starlight Compass of Peloria", "Tide-Seer's Orb"),
        "language_name": "Pelagic Star-Cant",
        "secret_id": "astral_ley_weaving",
        "secret_name": "Astral Ley-Weaving",
        "secret_effect": "+24% research speed & passive Weave stabilization",
        "rise_range": (-4200, -3300),
        "fall_range": (-1400, -650),
    },
)

SECRET_METADATA: dict[str, tuple[str, str]] = {
    str(t["secret_id"]): (str(t["secret_name"]), str(t["secret_effect"]))
    for t in _ANCIENT_TEMPLATES
}


def _pick_ruin_region(
    world: World,
    preferred_biomes: tuple[Biome, ...],
    used_region_ids: set[int],
    rng: random.Random,
) -> Region | None:
    unsettled = [
        r for r in world.regions.values()
        if r.settled_by is None and r.id not in used_region_ids
    ]
    matching = [r for r in unsettled if r.biome in preferred_biomes]
    pool = matching if matching else unsettled
    if pool:
        pool.sort(key=lambda r: r.id)
        return rng.choice(pool)

    # Prefer placing Primordial Ruins on genuine uninhabited map tiles rather than beneath living Year-0 capitals
    wm = world.world_map
    if wm is not None and hasattr(wm, "_habitable_by_biome"):
        from simworld.worldgen import create_region_for_tile

        occupied = [(r.x, r.y) for r in world.regions.values()]
        tile_candidates = []
        for b in preferred_biomes:
            tile_candidates.extend(wm._habitable_by_biome.get(b, ()))
        if not tile_candidates:
            for lst in wm._habitable_by_biome.values():
                tile_candidates.extend(lst)

        spaced = [
            t
            for t in tile_candidates
            if all((t.x - ox) ** 2 + (t.y - oy) ** 2 >= 20.25 for ox, oy in occupied)
        ]
        pick_pool = spaced if spaced else tile_candidates
        if pick_pool:
            pick_pool.sort(key=lambda t: (t.y, t.x))
            chosen_tile = rng.choice(pick_pool)
            used_names = {r.name for r in world.regions.values()}
            return create_region_for_tile(world, chosen_tile, rng, used_names)

    fallback = [r for r in world.regions.values() if r.id not in used_region_ids]
    if not fallback:
        return None
    fallback.sort(key=lambda r: r.id)
    return rng.choice(fallback)


def initialize_ancient_civilizations(world: World, rng: random.Random) -> None:
    """Procedurally seed 4 extinct pre-timeline Ancient Civilizations (Year < 0), 12 Ancient Settlements,
    5-category Ancient Ruins, Buried Ancient Artifacts & Historical Provenance."""
    world.ancient_civilizations.clear()
    world.ancient_settlements.clear()
    used_region_ids: set[int] = set()

    for tmpl in _ANCIENT_TEMPLATES:
        cid = str(tmpl["id"])
        civ_meta = _ANCIENT_CIV_PROFILES[cid]
        canon_anchor_id = str(civ_meta["canon_anchor_id"])
        cap_ruin_type: RuinType = civ_meta["capital_ruin_type"]
        profile_obj: AncientCivilizationProfile = civ_meta["profile"]

        civ_name = rng.choice(tmpl["name_pool"])  # type: ignore[arg-type]
        ruin_site_name = rng.choice(tmpl["ruin_pool"])  # type: ignore[arg-type]
        biomes = tmpl["biomes"]  # type: ignore[assignment]
        reg = _pick_ruin_region(world, biomes, used_region_ids, rng)  # type: ignore[arg-type]
        if reg is None:
            continue
        used_region_ids.add(reg.id)

        r_min, r_max = tmpl["rise_range"]  # type: ignore[misc]
        f_min, f_max = tmpl["fall_range"]  # type: ignore[misc]
        rise_year = rng.randint(int(r_min), int(r_max))
        fall_year = rng.randint(int(f_min), int(f_max))
        race_label = str(tmpl["race_label"])
        fall_cause = str(tmpl["fall_cause"])
        pinned_artifact_name: str | None = None

        # Honor any explicitly pinned canonical facts for this ancient civilization
        canon_reg = getattr(world, "canon_registry", None)
        if canon_reg is not None:
            from simworld.canon import CanonRegistry

            if isinstance(canon_reg, CanonRegistry):
                canon_ent = canon_reg.get_entity(f"ancient_civ:{cid}")
                if canon_ent is not None:
                    attrs = canon_ent.attributes
                    if attrs.get("pinned_name"):
                        civ_name = str(attrs["pinned_name"])
                    if attrs.get("pinned_ruin_name"):
                        ruin_site_name = str(attrs["pinned_ruin_name"])
                    if attrs.get("pinned_rise_year") is not None:
                        rise_year = int(attrs["pinned_rise_year"])
                    if attrs.get("pinned_fall_year") is not None:
                        fall_year = int(attrs["pinned_fall_year"])
                    if attrs.get("fall_cause"):
                        fall_cause = str(attrs["fall_cause"])
                    if attrs.get("pinned_artifact_name"):
                        pinned_artifact_name = str(attrs["pinned_artifact_name"])

        # 1a. Register primary AncientSettlement (capital of this pre-timeline civilization)
        cap_as_id = world.allocate_ancient_settlement_id()
        cap_as = AncientSettlement(
            id=cap_as_id,
            name=ruin_site_name,
            ancient_civ_id=cid,
            role="CAPITAL",
            ruin_type=cap_ruin_type,
            region_id=reg.id,
            biome=reg.biome.value,
            x=round(reg.x, 1),
            y=round(reg.y, 1),
            founded_year=rise_year,
            abandoned_year=fall_year,
            peak_population=rng.randint(1800, 4600),
            specialization=str(tmpl["archetype"]).replace("_", " ").title(),
            abandonment_cause=fall_cause,
            canon_anchor_id=canon_anchor_id,
            historical_notes=f"Primary seat of {civ_name} ({race_label}) from Year {rise_year} until {fall_cause}.",
        )

        # 1b. Create permanent Year-0 Primordial Ruin (LivingDungeon)
        did = world.allocate_dungeon_id()
        buried_techs = set(tmpl["buried_techs"])  # type: ignore[arg-type]
        dungeon = LivingDungeon(
            id=did,
            name=f"Primordial {ruin_site_name}",
            origin_settlement_id=0,
            origin_settlement_name=ruin_site_name,
            origin_race=race_label,
            biome=reg.biome,
            region_id=reg.id,
            x=round(reg.x, 1),
            y=round(reg.y, 1),
            created_year=fall_year,
            fall_cause=fall_cause,
            buried_techs=buried_techs,
            relic_cache=6,
            sealed_threat=str(tmpl["sealed_threat"]),
            sealed_threat_label=str(tmpl["sealed_label"]),
            sealed_threat_awakened=False,
            danger_tier=3,
            layers_explored=0,
            max_layers=3,
            status="INTACT",
            is_primordial=True,
            ancient_civ_id=cid,
            ruin_type=cap_ruin_type.value,
            ancient_settlement_id=cap_as_id,
            canon_anchor_id=canon_anchor_id,
            provenance_summary=(
                f"{cap_ruin_type.value} of {civ_name} ({ruin_site_name}), sealed in Year {fall_year} by {fall_cause}."
            ),
        )
        world.dungeons[did] = dungeon
        cap_as.ruin_dungeon_id = did
        world.ancient_settlements[cap_as_id] = cap_as

        # 2. Create buried Pre-Timeline Ancient Artifact slumbering inside the Primordial Ruin!
        art_arch = str(tmpl["artifact_archetype"])
        art_name = rng.choice(tmpl["artifact_names"])  # type: ignore[arg-type]
        if pinned_artifact_name:
            art_name = pinned_artifact_name
        mil, res, dip, dfn, af, summary = _build_artifact_stats(art_arch, is_cursed=False)
        aid = world.allocate_artifact_id()
        art_origin_year = rng.randint(rise_year + 250, fall_year - 200)
        artifact = LegendaryArtifact(
            id=aid,
            name=art_name,
            archetype=art_arch,
            is_cursed=False,
            origin_year=art_origin_year,
            creator_name=f"Arch-Artificers of {civ_name}",
            creator_race=race_label,
            origin_deed=f"during the golden age of {civ_name}",
            status="BURIED",
            holder_settlement_id=None,
            holder_character_id=None,
            buried_region_id=reg.id,
            buried_x=round(reg.x, 1),
            buried_y=round(reg.y, 1),
            buried_year=fall_year,
            bonus_summary=summary,
            military_bonus=mil,
            research_bonus=res,
            diplomacy_bonus=dip,
            defense_bonus=dfn,
            anti_fiend_bonus=af,
            times_buried=1,
            history=[
                {
                    "year": art_origin_year,
                    "event": "FORGED",
                    "race": race_label,
                    "detail": f"Forged by {civ_name} ({race_label}) in the pre-timeline era (Year {art_origin_year}).",
                },
                {
                    "year": fall_year,
                    "event": "BURIED",
                    "race": race_label,
                    "detail": f"Entombed beneath {ruin_site_name} when {civ_name} fell to {fall_cause}.",
                },
            ],
            properties=build_artifact_properties(art_arch, is_cursed=False),
            ownership_history=[
                {
                    "year": art_origin_year,
                    "owner": civ_name,
                    "settlement": ruin_site_name,
                    "acquisition": "FORGED",
                }
            ],
            current_location=f"Buried in {dungeon.name} ({cap_ruin_type.value})",
            origin_ancient_civ_id=cid,
            origin_ancient_settlement_id=cap_as_id,
            origin_ruin_id=did,
            canon_anchor_id=canon_anchor_id,
        )
        world.artifacts[aid] = artifact

        # 2b. Generate 2 secondary AncientSettlements + typed Ancient Ruins (Phase 10.1 & 10.3)
        civ_as_ids = [cap_as_id]
        civ_ruin_ids = [did]
        civ_art_ids = [aid]
        secondary_specs = civ_meta["secondary_sites"]
        for s_idx, (s_name, s_role, s_rtype, s_spec, s_techs) in enumerate(secondary_specs):
            sec_reg = _pick_ruin_region(world, biomes, used_region_ids, rng)  # type: ignore[arg-type]
            if sec_reg is None:
                sec_reg = reg
            else:
                used_region_ids.add(sec_reg.id)
            sec_founded = min(fall_year - 300, rise_year + rng.randint(180, 650))
            sec_abandoned = min(fall_year, fall_year - rng.randint(0, 180))
            sec_as_id = world.allocate_ancient_settlement_id()
            sec_did = world.allocate_dungeon_id()
            sec_as = AncientSettlement(
                id=sec_as_id,
                name=s_name,
                ancient_civ_id=cid,
                role=s_role,
                ruin_type=s_rtype,
                region_id=sec_reg.id,
                biome=sec_reg.biome.value,
                x=round(sec_reg.x, 1),
                y=round(sec_reg.y, 1),
                founded_year=sec_founded,
                abandoned_year=sec_abandoned,
                peak_population=rng.randint(650, 2200),
                specialization=s_spec,
                abandonment_cause=fall_cause,
                ruin_dungeon_id=sec_did,
                canon_anchor_id=canon_anchor_id,
                historical_notes=f"{s_role.title()} outpost of {civ_name}, abandoned in Year {sec_abandoned} amid {fall_cause}.",
            )
            world.ancient_settlements[sec_as_id] = sec_as

            sec_dungeon = LivingDungeon(
                id=sec_did,
                name=f"Ruins of {s_name}",
                origin_settlement_id=0,
                origin_settlement_name=s_name,
                origin_race=race_label,
                biome=sec_reg.biome,
                region_id=sec_reg.id,
                x=round(sec_reg.x, 1),
                y=round(sec_reg.y, 1),
                created_year=sec_abandoned,
                fall_cause=fall_cause,
                buried_techs=set(s_techs),
                relic_cache=4,
                sealed_threat=None,
                sealed_threat_label=None,
                sealed_threat_awakened=False,
                danger_tier=2,
                layers_explored=0,
                max_layers=3,
                status="INTACT",
                is_primordial=False,
                ancient_civ_id=cid,
                ruin_type=s_rtype.value,
                ancient_settlement_id=sec_as_id,
                canon_anchor_id=canon_anchor_id,
                provenance_summary=(
                    f"{s_rtype.value} of {civ_name} ({s_name}), abandoned in Year {sec_abandoned} due to {fall_cause}."
                ),
            )
            world.dungeons[sec_did] = sec_dungeon
            civ_as_ids.append(sec_as_id)
            civ_ruin_ids.append(sec_did)

            # Bury 1 secondary ancient artifact inside the first secondary ruin of each ancient civ (Phase 10.4)
            if s_idx == 0:
                sec_arch, sec_art_name = civ_meta["secondary_artifact"]
                used_art_names = {a.name for a in world.artifacts.values()}
                allow_sec = sec_art_name not in used_art_names
                if allow_sec and canon_reg is not None:
                    from simworld.canon import CanonRegistry, CanonValidator

                    if isinstance(canon_reg, CanonRegistry):
                        allow_sec = CanonValidator(canon_reg).validate_artifact(
                            name=sec_art_name,
                            archetype=sec_arch,
                            existing_names=used_art_names,
                            current_count=len(world.artifacts),
                        ).valid
                if allow_sec:
                    smil, sres, sdip, sdfn, saf, ssum = _build_artifact_stats(sec_arch, is_cursed=False)
                    sec_aid = world.allocate_artifact_id()
                    sec_origin_y = rng.randint(sec_founded + 50, max(sec_founded + 60, sec_abandoned - 50))
                    sec_art = LegendaryArtifact(
                        id=sec_aid,
                        name=sec_art_name,
                        archetype=sec_arch,
                        is_cursed=False,
                        origin_year=sec_origin_y,
                        creator_name=f"Masters of {s_name} ({civ_name})",
                        creator_race=race_label,
                        origin_deed=f"forged at {s_name} during the height of {civ_name}",
                        status="BURIED",
                        holder_settlement_id=None,
                        holder_character_id=None,
                        buried_region_id=sec_reg.id,
                        buried_x=round(sec_reg.x, 1),
                        buried_y=round(sec_reg.y, 1),
                        buried_year=sec_abandoned,
                        bonus_summary=ssum,
                        military_bonus=smil,
                        research_bonus=sres,
                        diplomacy_bonus=sdip,
                        defense_bonus=sdfn,
                        anti_fiend_bonus=saf,
                        times_buried=1,
                        history=[
                            {
                                "year": sec_origin_y,
                                "event": "FORGED",
                                "race": race_label,
                                "detail": f"Forged at {s_name} by {civ_name} ({race_label}) in Year {sec_origin_y}.",
                            },
                            {
                                "year": sec_abandoned,
                                "event": "BURIED",
                                "race": race_label,
                                "detail": f"Sealed inside {sec_dungeon.name} ({s_rtype.value}) during {fall_cause}.",
                            },
                        ],
                        properties=build_artifact_properties(sec_arch, is_cursed=False),
                        ownership_history=[
                            {
                                "year": sec_origin_y,
                                "owner": f"Masters of {s_name}",
                                "settlement": s_name,
                                "acquisition": "FORGED",
                            }
                        ],
                        current_location=f"Buried in {sec_dungeon.name} ({s_rtype.value})",
                        origin_ancient_civ_id=cid,
                        origin_ancient_settlement_id=sec_as_id,
                        origin_ruin_id=sec_did,
                        canon_anchor_id=canon_anchor_id,
                    )
                    world.artifacts[sec_aid] = sec_art
                    civ_art_ids.append(sec_aid)

        # 3. Register AncientCivilization dossier with 7-pillar profile & provenance links
        civ = AncientCivilization(
            id=cid,
            name=civ_name,
            archetype=str(tmpl["archetype"]),
            race_label=race_label,
            rise_year=rise_year,
            fall_year=fall_year,
            fall_cause=fall_cause,
            ruin_dungeon_id=did,
            ruin_name=dungeon.name,
            artifact_id=aid,
            artifact_name=art_name,
            language_name=str(tmpl["language_name"]),
            secret_id=str(tmpl["secret_id"]),
            secret_name=str(tmpl["secret_name"]),
            secret_effect=str(tmpl["secret_effect"]),
            profile=profile_obj.to_dict(),
            ancient_settlement_ids=civ_as_ids,
            ruin_ids=civ_ruin_ids,
            artifact_ids=civ_art_ids,
            canon_anchor_id=canon_anchor_id,
        )
        world.ancient_civilizations[cid] = civ


def validate_ancient_provenance(world: World) -> dict[str, Any]:
    """Audit Steps 10.1-10.5: verify 7-pillar profiles, ancient settlements, ruin types, and 0 orphan ruins/artifacts."""
    issues: list[str] = []
    required_pillars = (
        "culture",
        "technology",
        "religion",
        "political_system",
        "magical_knowledge",
        "economy",
        "historical_influence",
    )

    for cid, civ in sorted(world.ancient_civilizations.items()):
        prof = civ.profile or {}
        for p in required_pillars:
            if not prof.get(p):
                issues.append(f"AncientCivilization '{cid}' missing profile pillar '{p}'.")

    for asid, aset in sorted(world.ancient_settlements.items()):
        if aset.ancient_civ_id not in world.ancient_civilizations:  # type: ignore[attr-defined]
            issues.append(f"AncientSettlement #{asid} references unknown ancient_civ '{aset.ancient_civ_id}'.")  # type: ignore[attr-defined]
        if aset.ruin_dungeon_id not in world.dungeons:  # type: ignore[attr-defined]
            issues.append(f"AncientSettlement #{asid} missing linked ruin dungeon #{aset.ruin_dungeon_id}.")  # type: ignore[attr-defined]

    orphan_ruins = 0
    for did, d in sorted(world.dungeons.items()):
        if d.ruin_type not in VALID_RUIN_TYPES:
            issues.append(f"Ruin #{did} '{d.name}' has invalid ruin_type '{d.ruin_type}'.")
        has_link = bool(
            (d.ancient_civ_id and d.ancient_civ_id in world.ancient_civilizations)
            or (d.ancient_settlement_id is not None and d.ancient_settlement_id in world.ancient_settlements)
            or (d.origin_settlement_id > 0 and d.origin_settlement_id in world.settlements)
            or d.canon_anchor_id
            or d.origin_event_id is not None
        )
        if not has_link:
            orphan_ruins += 1
            issues.append(f"Orphan ruin #{did} '{d.name}' has no historical provenance link.")

    orphan_artifacts = 0
    for aid, art in sorted(world.artifacts.items()):
        if not art.creator_name or not art.origin_deed:
            issues.append(f"Artifact #{aid} '{art.name}' missing creator or origin_deed.")
        if not art.properties:
            issues.append(f"Artifact #{aid} '{art.name}' has empty properties.")
        if not art.ownership_history:
            issues.append(f"Artifact #{aid} '{art.name}' has empty ownership_history.")
        if not art.current_location:
            issues.append(f"Artifact #{aid} '{art.name}' missing current_location.")
        has_link = bool(
            (art.origin_ancient_civ_id and art.origin_ancient_civ_id in world.ancient_civilizations)
            or (art.origin_ruin_id is not None and art.origin_ruin_id in world.dungeons)
            or art.canon_anchor_id
            or art.origin_event_id is not None
            or len(art.history) > 0
        )
        if not has_link:
            orphan_artifacts += 1
            issues.append(f"Orphan artifact #{aid} '{art.name}' has no historical provenance link.")

    ruin_type_counts: dict[str, int] = {}
    for d in world.dungeons.values():
        ruin_type_counts[d.ruin_type] = ruin_type_counts.get(d.ruin_type, 0) + 1

    return {
        "valid": not issues,
        "issues": issues,
        "orphan_ruins": orphan_ruins,
        "orphan_artifacts": orphan_artifacts,
        "ancient_settlements_count": len(world.ancient_settlements),
        "ruins_count": len(world.dungeons),
        "artifacts_count": len(world.artifacts),
        "ruin_type_counts": ruin_type_counts,
    }


def _sync_settlement_ancient_defense(s: Settlement) -> None:
    bonus = 0.0
    if "mythallar_resonance" in s.ancient_secrets:
        bonus += 2.2
    if "runic_golemcraft" in s.ancient_secrets:
        bonus += 2.4
    if "wyrm_tongue_wards" in s.ancient_secrets:
        bonus += 1.6
    s.ancient_defense_bonus = round(bonus, 2)
    recompute_settlement_derived_stats(s)


def get_settlement_ancient_defense_bonus(s: Settlement) -> float:
    return s.ancient_defense_bonus if s.alive else 0.0


def get_settlement_ancient_research_bonus(s: Settlement) -> float:
    if not s.alive or not s.ancient_secrets:
        return 0.0
    bonus = 0.0
    if "astral_ley_weaving" in s.ancient_secrets:
        bonus += 0.24
    if "mythallar_resonance" in s.ancient_secrets:
        bonus += 0.14
    return round(bonus, 3)


def get_faction_ancient_military_bonus(world: World, faction_id: int) -> float:
    if not world.ancient_civilizations:
        return 0.0
    has_golems = any(
        "runic_golemcraft" in s.ancient_secrets
        for s in world.settlements.values()
        if s.alive and s.faction_id == faction_id
    )
    return 0.16 if has_golems else 0.0


def get_settlement_wyrm_ward_bonus(s: Settlement) -> float:
    return 0.38 if (s.alive and "wyrm_tongue_wards" in s.ancient_secrets) else 0.0


def trigger_premature_translation_backfire(
    world: World,
    civ: AncientCivilization,
    settlement: Settlement,
    scholar_label: str,
    rng: random.Random,
    emit: EmitFn,
) -> None:
    """Trying to invoke an undeciphered ancient tablet risks an Ancient Curse / Weave Backfire!"""
    if not settlement.alive:
        return
    civ.backfires_count += 1
    loss = max(12, int(settlement.population * rng.uniform(0.05, 0.12)))
    settlement.population = max(25, settlement.population - loss)
    world.weave_stability = round(clamp(world.weave_stability - rng.uniform(4.0, 9.0), 5.0, 100.0), 1)

    # Spawn a brief localized Wild Magic Zone if none active nearby
    if len(world.wild_magic_zones) < 200:
        wid = world.allocate_wmz_id()
        world.wild_magic_zones[wid] = WildMagicZone(
            id=wid,
            x=round(settlement.x, 1),
            y=round(settlement.y, 1),
            radius=round(rng.uniform(4.5, 6.5), 1),
            created_year=world.year,
            expires_year=world.year + rng.randint(40, 85),
            origin_name=f"{civ.language_name} Misreading at {settlement.name}",
            active=True,
        )

    emit(
        "ANCIENT_CURSE_BACKFIRE",
        8,
        f"ANCIENT CURSE BACKFIRE: Recklessly invoking undeciphered {civ.language_name} glyphs from {civ.name}, "
        f"{scholar_label} triggered a necrotic-arcane backlash in {settlement.name} ({loss:,} dead, Weave {world.weave_stability}%)!",
        [settlement.ruler_id] if settlement.ruler_id else [],
        settlement.id,
    )


def grant_ancient_secret_to_settlement(
    world: World,
    civ: AncientCivilization,
    settlement: Settlement,
    scholar_label: str,
    emit: EmitFn,
) -> bool:
    """Unlock or transmit an Ancient Civilization's Magical Secret to a living settlement."""
    if not settlement.alive or civ.secret_id in settlement.ancient_secrets:
        return False
    settlement.ancient_secrets.add(civ.secret_id)
    settlement.deciphered_languages.add(civ.language_name)
    civ.secret_holder_settlement_ids.add(settlement.id)
    _sync_settlement_ancient_defense(settlement)

    if civ.secret_id == "mythallar_resonance":
        settlement.arcane_level = round(min(10.0, settlement.arcane_level + 1.2), 2)
    elif civ.secret_id == "astral_ley_weaving":
        world.weave_stability = round(min(100.0, world.weave_stability + 10.0), 1)
        settlement.arcane_level = round(min(10.0, settlement.arcane_level + 0.8), 2)

    first_unlock = not civ.secret_unlocked
    if first_unlock:
        civ.secret_unlocked = True
        civ.secret_unlocked_year = world.year

    emit(
        "ANCIENT_SECRET_UNLOCKED",
        10 if first_unlock else 8,
        (
            f"ANCIENT MAGICAL SECRET UNLOCKED: Translating {civ.language_name} of {civ.name}, {scholar_label} "
            f"in {settlement.name} ({settlement.race}) mastered '{civ.secret_name}' ({civ.secret_effect})!"
        ),
        [settlement.ruler_id] if settlement.ruler_id else [],
        settlement.id,
    )
    return True


def advance_language_decipherment(
    world: World,
    civ: AncientCivilization,
    settlement: Settlement,
    scholar_label: str,
    amount: float,
    rng: random.Random,
    emit: EmitFn,
) -> bool:
    """Advance decipherment of a Forgotten Language (0%..100%); reaching 100% deciphers it & unlocks the Magical Secret!"""
    if not settlement.alive:
        return False
    if civ.language_deciphered:
        return grant_ancient_secret_to_settlement(world, civ, settlement, scholar_label, emit)

    prev = civ.decipher_progress
    civ.decipher_progress = round(min(100.0, civ.decipher_progress + amount), 1)

    if civ.decipher_progress < 100.0:
        if prev == 0.0 or (prev < 50.0 <= civ.decipher_progress):
            emit(
                "ANCIENT_INSCRIPTION_FOUND",
                6,
                f"ANCIENT INSCRIPTION: {scholar_label} in {settlement.name} recovered {civ.language_name} "
                f"tablets of {civ.name} (Decipherment {int(civ.decipher_progress)}%).",
                [settlement.ruler_id] if settlement.ruler_id else [],
                settlement.id,
            )
        return False

    civ.language_deciphered = True
    civ.deciphered_year = world.year
    civ.deciphered_by_settlement_id = settlement.id
    civ.deciphered_by_name = f"{settlement.name} ({settlement.race})"
    settlement.deciphered_languages.add(civ.language_name)

    emit(
        "LANGUAGE_DECIPHERED",
        9,
        f"FORGOTTEN LANGUAGE DECIPHERED: After millennia of silence since Year {civ.fall_year}, {scholar_label} "
        f"in {settlement.name} ({settlement.race}) cracked {civ.language_name} of {civ.name}!",
        [settlement.ruler_id] if settlement.ruler_id else [],
        settlement.id,
    )
    grant_ancient_secret_to_settlement(world, civ, settlement, scholar_label, emit)
    return True


def update_ancient_scholarship_5y(
    world: World,
    rng: random.Random,
    emit: EmitFn,
) -> None:
    """Every 5 years: Archives, Academies & Mages Guilds study Primordial Ruins, decipher languages & apply secret passives."""
    if world.year % 5 != 0 or not world.ancient_civilizations:
        return

    living = sorted(world.living_settlements(), key=lambda s: s.id)
    if not living:
        return

    # 1. Ongoing passive effects of unlocked Ancient Magical Secrets
    for s in living:
        if not s.ancient_secrets:
            continue
        if "mythallar_resonance" in s.ancient_secrets:
            s.arcane_level = round(min(10.0, s.arcane_level + 0.08), 2)
        if "astral_ley_weaving" in s.ancient_secrets and world.weave_stability < 96.0:
            world.weave_stability = round(min(100.0, world.weave_stability + 0.6), 1)

    # 2. Scholarly study of undeciphered Forgotten Languages (Archives / Academies / Mages Guilds)
    mages_cities: set[int] = set()
    for g in world.guilds.values():
        if g.active and g.guild_type == "MAGES_GUILD":
            mages_cities |= g.territory_settlement_ids

    scholar_hubs = [
        s for s in living
        if s.has_archive or s.has_academy or "academy" in s.buildings or s.id in mages_cities
    ]
    if not scholar_hubs:
        return

    undeciphered = [c for c in world.ancient_civilizations.values() if not c.language_deciphered]
    if undeciphered and rng.random() < 0.24:
        civ = rng.choice(undeciphered)
        dungeon = world.dungeons.get(civ.ruin_dungeon_id)
        # Prefer scholar hubs closest to the Primordial Ruin (or already explored layers)
        if dungeon is not None:
            hub = min(
                scholar_hubs,
                key=lambda s: math.hypot(s.x - dungeon.x, s.y - dungeon.y)
                - (8.0 if s.has_academy else 0.0)
                - (6.0 if s.id in mages_cities else 0.0),
            )
        else:
            hub = rng.choice(scholar_hubs)

        ruler = world.characters.get(hub.ruler_id) if hub.ruler_id else None
        curiosity = ruler.trait("curiosity") if (ruler and ruler.alive) else 0.5
        caution = ruler.trait("caution") if (ruler and ruler.alive) else 0.5
        scholar_label = (
            f"scholars of {hub.academy_name}"
            if hub.academy_name
            else f"archivists of {hub.name}"
        )

        # Reckless scholars attempting premature translation risk Ancient Curse Backfire!
        if civ.decipher_progress < 65.0 and caution < 0.36 and rng.random() < 0.18:
            trigger_premature_translation_backfire(world, civ, hub, scholar_label, rng, emit)
        else:
            gain = round(
                (6.0 + 4.0 * hub.archive_level + (5.0 if hub.has_academy else 0.0) + (4.0 if hub.id in mages_cities else 0.0))
                * (0.75 + 0.5 * curiosity),
                1,
            )
            advance_language_decipherment(world, civ, hub, scholar_label, gain, rng, emit)

    # 3. Slow scholarly spread of already-unlocked Ancient Secrets to other top Academies
    deciphered = [c for c in world.ancient_civilizations.values() if c.secret_unlocked]
    if deciphered and rng.random() < 0.07:
        civ = rng.choice(deciphered)
        recipients = [
            s for s in scholar_hubs
            if civ.secret_id not in s.ancient_secrets and (s.has_academy or s.archive_level >= 2)
        ]
        if recipients:
            target = rng.choice(recipients)
            grant_ancient_secret_to_settlement(
                world, civ, target, f"masters of {target.academy_name or target.name}", emit
            )
