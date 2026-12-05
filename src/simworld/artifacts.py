"""Legendary Artifacts & Object Biography: Forging, Inheritance, Sacking/Looting, Millennia-Long Burial & Cross-Race Rediscovery."""

from __future__ import annotations

import random
from typing import Callable

from simworld.models import Character, Faction, LegendaryArtifact, Settlement, World

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]

MAX_ARTIFACTS = 18

HEROIC_NAMES: dict[str, tuple[str, ...]] = {
    "Blade": ("Dawnbreaker", "Sunblade of Valor", "Wyrmbane", "Starlight Edge", "Oathkeeper"),
    "Crown": ("Crown of the First Dawn", "Diadem of Concord", "Wyrmlord's Circlet", "Sovereign Halo", "Starlit Coronet"),
    "Grimoire": ("Codex of the Weave", "Tome of Celestial Lore", "Chronicle of Netheril", "Grimoire of Starfire", "Annals of the Spire"),
    "Aegis": ("Aegis of Dawn", "Bulwark of Mount Celestia", "Shield of the Undying Sun", "Bastion Ward", "Radiant Rampart"),
    "Relic": ("Chalice of Renewal", "Lantern of the Ancients", "Heartstone of the Peaks", "Orb of Dragonkind", "Scepter of Harmony"),
}

CURSED_NAMES: dict[str, tuple[str, ...]] = {
    "Blade": ("Soulreaver", "Blackrazor", "Ashen Fang", "Gravedrinker", "Vileblade of the Abyss"),
    "Crown": ("Obsidian Crown of Undeath", "Iron Circlet of Hubris", "Crown of Karsus", "Dread Diadem"),
    "Grimoire": ("Book of Vile Darkness", "Netherese Grimoire of Ruin", "Tome of the Phylactery", "Codex of Forbidden Ash"),
    "Aegis": ("Aegis of Bone", "Brimstone Bulwark", "Ward of the Hollow King"),
    "Relic": ("Orb of Eternal Night", "Phylactery Shard", "Cinder Chalice of Ruin"),
}


def build_artifact_properties(archetype: str, is_cursed: bool) -> list[str]:
    """Return structured magical/functional properties for an artifact archetype (Phase 10.4)."""
    if archetype == "Blade":
        if is_cursed:
            return ["Blood-Forged Edge (+24% Military)", "Aura of Dread (-0.9/yr Diplomacy)", "Cursed Soul-Bind"]
        return ["Radiant Temper (+18% Military)", "Bane of Fiends & Undead (+28%)", "Oath-Bound Steel"]
    if archetype == "Crown":
        if is_cursed:
            return ["Dominion Mandate (+18% Military)", "Forbidden Insight (+8% Research)", "Hubris Curse (-1.1/yr Diplomacy)"]
        return ["Sovereign Concord (+1.2/yr Diplomacy)", "Royal Aegis (+0.5 Defense)", "Banner Inspiration (+10% Military)"]
    if archetype == "Grimoire":
        if is_cursed:
            return ["Unbound Weave Index (+42% Arcane Research)", "Whispering Pages (-0.6/yr Diplomacy)", "Cursed Marginalia"]
        return ["Harmonic Spell-Lattice (+32% Arcane Research)", "Scholarly Accord (+0.25/yr Diplomacy)", "Fireproof Parchment"]
    if archetype == "Aegis":
        if is_cursed:
            return ["Obsidian Bulwark (+2.2 Defense)", "Grim Resolve (+8% Military)", "Brimstone Taint (-0.7/yr Diplomacy)"]
        return ["Runic Bastion (+1.8 Defense)", "Planar Ward (+20% vs Fiends/Undead)", "Unbreakable Rim"]
    if is_cursed:
        return ["Volatile Focus (+22% Research)", "Warped Potency (+16% Military)", "Shadowed Aura (-0.8/yr Diplomacy)"]
    return ["Ancient Resonance (+16% Research)", "Citadel Ward (+0.8 Defense)", "Harmonic Presence (+12% Military)"]


def _build_artifact_stats(archetype: str, is_cursed: bool) -> tuple[float, float, float, float, float, str]:
    """Return (military, research, diplomacy, defense, anti_fiend, summary_text)."""
    if archetype == "Blade":
        if is_cursed:
            return 0.24, 0.0, -0.9, 0.0, 0.0, "+24% military, -0.9/yr diplomacy (Cursed)"
        return 0.18, 0.0, 0.0, 0.0, 0.28, "+18% military, +28% vs Fiends/Undead"
    if archetype == "Crown":
        if is_cursed:
            return 0.18, 0.08, -1.1, 0.4, 0.0, "+18% military, +8% research, -1.1/yr diplomacy (Cursed)"
        return 0.10, 0.0, 1.2, 0.5, 0.0, "+10% military, +1.2/yr diplomacy, +0.5 defense"
    if archetype == "Grimoire":
        if is_cursed:
            return 0.08, 0.42, -0.6, 0.0, 0.0, "+42% arcane research, -0.6/yr diplomacy (Cursed)"
        return 0.0, 0.32, 0.25, 0.0, 0.0, "+32% arcane research, +0.25/yr diplomacy"
    if archetype == "Aegis":
        if is_cursed:
            return 0.08, 0.0, -0.7, 2.2, 0.0, "+2.2 defense, +8% military, -0.7/yr diplomacy (Cursed)"
        return 0.06, 0.0, 0.2, 1.8, 0.20, "+1.8 defense, +20% vs Fiends/Undead"
    # Relic
    if is_cursed:
        return 0.16, 0.22, -0.8, 0.4, 0.0, "+16% military, +22% research, -0.8/yr diplomacy (Cursed)"
    return 0.12, 0.16, 0.4, 0.8, 0.12, "+12% military, +16% research, +0.8 defense"


def forge_legendary_artifact(
    world: World,
    settlement: Settlement,
    creator: Character | None,
    archetype: str,
    origin_deed: str,
    rng: random.Random,
    emit: EmitFn,
    is_cursed: bool = False,
) -> LegendaryArtifact | None:
    """Forge a unique named Legendary Artifact and initialize its Object Biography."""
    canon_reg = getattr(world, "canon_registry", None)
    max_artifacts = MAX_ARTIFACTS
    if canon_reg is not None:
        from simworld.canon import CanonRegistry

        if isinstance(canon_reg, CanonRegistry):
            max_artifacts = canon_reg.constraints.max_legendary_artifacts
    if len(world.artifacts) >= max_artifacts or not settlement.alive:
        return None
    if archetype not in HEROIC_NAMES:
        archetype = "Relic"

    used_names = {a.name for a in world.artifacts.values()}
    pool = CURSED_NAMES[archetype] if is_cursed else HEROIC_NAMES[archetype]
    base_name = next((n for n in rng.sample(pool, len(pool)) if n not in used_names), None)
    if base_name is None:
        base_name = f"{rng.choice(pool)} of {settlement.name}"
    if base_name in used_names:
        base_name = f"{base_name} #{len(world.artifacts) + 1}"

    if canon_reg is not None:
        from simworld.canon import CanonRegistry, CanonValidator

        if isinstance(canon_reg, CanonRegistry):
            res = CanonValidator(canon_reg).validate_artifact(
                name=base_name,
                archetype=archetype,
                existing_names=used_names,
                current_count=len(world.artifacts),
            )
            if not res.valid:
                return None

    mil, res, dip, dfn, af, summary = _build_artifact_stats(archetype, is_cursed)
    creator_name = f"{creator.name} of House {creator.house}" if creator else f"Artisans of {settlement.name}"
    creator_race = creator.race if creator else settlement.race

    aid = world.allocate_artifact_id()
    art = LegendaryArtifact(
        id=aid,
        name=base_name,
        archetype=archetype,
        is_cursed=is_cursed,
        origin_year=world.year,
        creator_name=creator_name,
        creator_race=creator_race,
        origin_deed=origin_deed,
        status="HELD",
        holder_settlement_id=settlement.id,
        holder_character_id=creator.id if creator else settlement.ruler_id,
        bonus_summary=summary,
        military_bonus=mil,
        research_bonus=res,
        diplomacy_bonus=dip,
        defense_bonus=dfn,
        anti_fiend_bonus=af,
        history=[
            {
                "year": world.year,
                "event": "FORGED",
                "race": creator_race,
                "detail": f"Forged in {settlement.name} by {creator_name} ({creator_race}) {origin_deed}.",
            }
        ],
        properties=build_artifact_properties(archetype, is_cursed),
        ownership_history=[
            {
                "year": world.year,
                "owner": creator_name,
                "settlement": settlement.name,
                "acquisition": "FORGED",
            }
        ],
        current_location=f"Vault of {settlement.name}",
    )
    world.artifacts[aid] = art
    _sync_settlement_artifact_defense(world, settlement)

    cursed_tag = "CURSED ARTIFACT FORGED" if is_cursed else "LEGENDARY ARTIFACT FORGED"
    emit(
        "ARTIFACT_FORGED",
        9,
        f"{cursed_tag}: '{art.name}' ({archetype}; {summary}) was forged in {settlement.name} by "
        f"{creator_name} ({creator_race}) {origin_deed}!",
        [creator.id] if creator else [],
        settlement.id,
    )
    return art


def transfer_artifacts_on_succession(
    world: World,
    settlement: Settlement,
    old_ruler: Character | None,
    new_ruler: Character,
) -> None:
    """Pass held Legendary Artifacts to the inheriting ruler and log major dynastic transfers."""
    if not world.artifacts:
        return
    new_dynasty = old_ruler is None or old_ruler.house != new_ruler.house
    for art in world.artifacts.values():
        if art.status == "HELD" and art.holder_settlement_id == settlement.id:
            art.holder_character_id = new_ruler.id
            last_inh_year = max(
                (int(h["year"]) for h in art.history if h.get("event") == "INHERITED"),
                default=-10_000,
            )
            if (new_dynasty and (world.year - last_inh_year) >= 450) or len(art.history) < 2:
                verb = "claimed by new dynasty" if new_dynasty else "inherited by"
                art.history.append(
                    {
                        "year": world.year,
                        "event": "INHERITED",
                        "race": new_ruler.race,
                        "detail": f"Passed in {settlement.name}: {verb} {new_ruler.name} of House {new_ruler.house} ({new_ruler.race}).",
                    }
                )
                art.ownership_history.append(
                    {
                        "year": world.year,
                        "owner": f"{new_ruler.name} of House {new_ruler.house}",
                        "settlement": settlement.name,
                        "acquisition": "INHERITED",
                    }
                )
            art.current_location = f"Vault of {settlement.name}"


def loot_artifacts_on_city_sack(
    world: World,
    sacked_city: Settlement,
    winner_faction: Faction,
    winner_town: Settlement,
    win_cmd: Character | None,
    emit: EmitFn,
) -> list[LegendaryArtifact]:
    """Transfer any Legendary Artifacts housed in a sacked city to the victorious conqueror's stronghold."""
    if not world.artifacts:
        return []
    looted: list[LegendaryArtifact] = []
    for art in sorted(world.artifacts.values(), key=lambda a: a.id):
        if art.status != "HELD" or art.holder_settlement_id != sacked_city.id:
            continue
        art.holder_settlement_id = winner_town.id
        art.holder_character_id = win_cmd.id if (win_cmd and win_cmd.alive) else winner_town.ruler_id
        art.times_looted += 1
        _sync_settlement_artifact_defense(world, sacked_city)
        _sync_settlement_artifact_defense(world, winner_town)
        art.history.append(
            {
                "year": world.year,
                "event": "LOOTED",
                "race": winner_faction.race,
                "detail": f"Looted during the sack of {sacked_city.name} by {winner_faction.name} ({winner_faction.race}) and carried to {winner_town.name}.",
            }
        )
        art.ownership_history.append(
            {
                "year": world.year,
                "owner": winner_faction.name,
                "settlement": winner_town.name,
                "acquisition": "LOOTED",
            }
        )
        art.current_location = f"Vault of {winner_town.name}"
        looted.append(art)
        emit(
            "ARTIFACT_LOOTED",
            8,
            f"ARTIFACT LOOTED: '{art.name}' was seized from the vault of {sacked_city.name} by "
            f"{winner_faction.name} ({winner_faction.race}) and borne away to {winner_town.name}!",
            [win_cmd.id] if (win_cmd and win_cmd.alive) else [],
            winner_town.id,
        )
    return looted


def bury_artifacts_on_city_razed(
    world: World,
    razed_city: Settlement,
    cause: str,
    emit: EmitFn,
) -> list[LegendaryArtifact]:
    """Bury Legendary Artifacts beneath the ruins when their city is destroyed."""
    if not world.artifacts:
        return []
    buried: list[LegendaryArtifact] = []
    for art in sorted(world.artifacts.values(), key=lambda a: a.id):
        if art.status != "HELD" or art.holder_settlement_id != razed_city.id:
            continue
        art.status = "BURIED"
        art.holder_settlement_id = None
        art.holder_character_id = None
        art.buried_region_id = razed_city.region_id
        art.buried_x = razed_city.x
        art.buried_y = razed_city.y
        art.buried_year = world.year
        art.times_buried += 1
        _sync_settlement_artifact_defense(world, razed_city)
        art.history.append(
            {
                "year": world.year,
                "event": "BURIED",
                "race": razed_city.race,
                "detail": f"Lost beneath the ruins of {razed_city.name} after destruction by {cause}.",
            }
        )
        art.current_location = f"Buried beneath Ruins of {razed_city.name} ({int(round(razed_city.x))}, {int(round(razed_city.y))})"
        buried.append(art)
        emit(
            "ARTIFACT_BURIED",
            8,
            f"ARTIFACT LOST TO RUINS: '{art.name}' was buried beneath the ashes of {razed_city.name} ({cause}), "
            f"vanishing from mortal hands!",
            [],
            razed_city.id,
        )
    return buried


def try_rediscover_buried_artifact(
    world: World,
    finder_settlement: Settlement,
    finder_label: str,
    finder_race: str,
    rng: random.Random,
    emit: EmitFn,
    region_id: int | None = None,
    actor_ids: list[int] | None = None,
    min_burial_years: int = 120,
    prob: float = 0.35,
) -> LegendaryArtifact | None:
    """
    Attempt to unearth a buried Legendary Artifact from ancient ruins (often centuries or millennia later
    and by a completely different race than its creator!).
    """
    if not world.artifacts or not finder_settlement.alive:
        return None

    buried = [
        a
        for a in world.artifacts.values()
        if a.status == "BURIED"
        and a.buried_year is not None
        and (world.year - a.buried_year) >= min_burial_years
        and (region_id is None or a.buried_region_id == region_id)
    ]
    if not buried or rng.random() > prob:
        return None

    # Prefer artifacts that have slumbered longest for epic multi-millennium rediscoveries
    buried.sort(key=lambda a: (a.buried_year or world.year, a.id))
    art = buried[0]
    slept = max(1, world.year - (art.buried_year or world.year))
    art.longest_burial_years = max(art.longest_burial_years, slept)
    art.times_rediscovered += 1
    art.status = "HELD"
    art.holder_settlement_id = finder_settlement.id
    art.holder_character_id = finder_settlement.ruler_id
    art.buried_region_id = None
    art.buried_year = None
    _sync_settlement_artifact_defense(world, finder_settlement)

    cross_race = f" (originally forged by {art.creator_race})" if finder_race != art.creator_race else ""
    art.history.append(
        {
            "year": world.year,
            "event": "REDISCOVERED",
            "race": finder_race,
            "detail": f"Unearthed after {slept:,} years buried in ruins by {finder_label} ({finder_race}) and brought to {finder_settlement.name}{cross_race}.",
        }
    )
    art.ownership_history.append(
        {
            "year": world.year,
            "owner": finder_label,
            "settlement": finder_settlement.name,
            "acquisition": "REDISCOVERED",
        }
    )
    art.current_location = f"Vault of {finder_settlement.name}"
    emit(
        "ARTIFACT_REDISCOVERED",
        9,
        f"LEGENDARY ARTIFACT UNEARTHED: After slumbering {slept:,} years beneath ancient ruins, '{art.name}' "
        f"({art.archetype}; forged by {art.creator_race}) was rediscovered by {finder_label} ({finder_race}) "
        f"and claimed by {finder_settlement.name}!",
        actor_ids or ([finder_settlement.ruler_id] if finder_settlement.ruler_id else []),
        finder_settlement.id,
    )
    return art


def step_artifacts_decadal(world: World, rng: random.Random, emit: EmitFn) -> None:
    """Every 10 years: rare organic rediscovery of long-slumbering buried artifacts by curious expeditions."""
    if world.year % 10 != 0 or not world.artifacts:
        return
    buried = [
        a
        for a in world.artifacts.values()
        if a.status == "BURIED" and a.buried_year is not None and (world.year - a.buried_year) >= 900
    ]
    if not buried:
        return
    living = world.living_settlements()
    if not living:
        return

    # Very low per-decade rate (~1.2%) so artifacts can authentically slumber 900-3,500+ years!
    if rng.random() > 0.012:
        return

    # Favor a settlement of a DIFFERENT race from the artifact's creator for rich cross-race history
    art = min(buried, key=lambda a: (a.buried_year or world.year, a.id))
    diff_race_towns = [s for s in living if s.race != art.creator_race]
    finder = rng.choice(diff_race_towns if diff_race_towns else living)
    ruler = world.characters.get(finder.ruler_id) if finder.ruler_id else None
    label = f"excavators of {finder.name}" if not ruler else f"{ruler.name}'s ruin-seekers from {finder.name}"
    try_rediscover_buried_artifact(
        world,
        finder_settlement=finder,
        finder_label=label,
        finder_race=finder.race,
        rng=rng,
        emit=emit,
        region_id=None,
        min_burial_years=900,
        prob=1.0,
    )


# ------------------------------------------------------------------
# Fast O(<=14) Active Artifact Bonus & Telemetry Helpers
# ------------------------------------------------------------------
def get_settlement_artifacts(world: World, settlement_id: int) -> list[LegendaryArtifact]:
    if not world.artifacts:
        return []
    return [
        a for a in world.artifacts.values()
        if a.status == "HELD" and a.holder_settlement_id == settlement_id
    ]


def serialize_settlement_artifacts(world: World, settlement_id: int) -> list[dict[str, object]]:
    arts = get_settlement_artifacts(world, settlement_id)
    if not arts:
        return []
    return [
        {
            "id": a.id,
            "name": a.name,
            "archetype": a.archetype,
            "isCursed": a.is_cursed,
            "bonusSummary": a.bonus_summary,
        }
        for a in arts
    ]


def _sync_settlement_artifact_defense(world: World, settlement: Settlement) -> None:
    """Keep Settlement.artifact_defense_bonus synced whenever artifacts change hands."""
    settlement.artifact_defense_bonus = get_settlement_artifact_defense_bonus(world, settlement.id)
    if settlement.alive:
        from simworld.knowledge import recompute_settlement_derived_stats

        recompute_settlement_derived_stats(settlement)


def get_settlement_artifact_defense_bonus(world: World, settlement_id: int) -> float:
    return round(sum(a.defense_bonus for a in get_settlement_artifacts(world, settlement_id)), 2)


def get_settlement_artifact_research_bonus(world: World, settlement_id: int) -> float:
    return round(sum(a.research_bonus for a in get_settlement_artifacts(world, settlement_id)), 3)


def get_faction_artifact_military_bonus(
    world: World,
    faction_id: int,
    vs_fiend_or_undead: bool = False,
) -> float:
    if not world.artifacts:
        return 0.0
    total = 0.0
    for a in world.artifacts.values():
        if a.status == "HELD" and a.holder_settlement_id is not None:
            st = world.settlements.get(a.holder_settlement_id)
            if st and st.alive and st.faction_id == faction_id:
                total += a.military_bonus + (a.anti_fiend_bonus if vs_fiend_or_undead else 0.0)
    return round(min(0.65, total), 3)


def get_faction_artifact_diplomacy_bonus(world: World, faction_id: int) -> float:
    if not world.artifacts:
        return 0.0
    total = 0.0
    for a in world.artifacts.values():
        if a.status == "HELD" and a.holder_settlement_id is not None:
            st = world.settlements.get(a.holder_settlement_id)
            if st and st.alive and st.faction_id == faction_id:
                total += a.diplomacy_bonus
    return round(total, 2)
