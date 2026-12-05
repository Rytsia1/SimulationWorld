"""Ancient Civilizations: Pre-Timeline Extinct Empires (Year < 0), Primordial Ruins, Forgotten Languages & Magical Secrets."""

from __future__ import annotations

import math
import random
from typing import Callable

from simworld.artifacts import _build_artifact_stats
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
    """Procedurally seed 4 extinct pre-timeline Ancient Civilizations (Year < 0) with Ruins, Artifacts & Forgotten Languages."""
    world.ancient_civilizations.clear()
    used_region_ids: set[int] = set()

    for tmpl in _ANCIENT_TEMPLATES:
        cid = str(tmpl["id"])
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

        # 1. Create permanent Year-0 Primordial Ruin (LivingDungeon)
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
        )
        world.dungeons[did] = dungeon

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
        )
        world.artifacts[aid] = artifact

        # 3. Register AncientCivilization dossier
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
        )
        world.ancient_civilizations[cid] = civ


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
