"""The Weave Fluctuation, Forbidden Rituals (Karsus's Folly), Spellplague, and Dead Magic Zones."""

from __future__ import annotations

import random
from typing import Callable

from simworld.artifacts import forge_legendary_artifact
from simworld.knowledge import (
    APEX_ARCANE_TECH_IDS,
    burn_archive_and_check_loss,
    check_global_tech_extinction,
    recompute_settlement_derived_stats,
)
from simworld.models import Character, DeadMagicZone, Settlement, World
from simworld.pantheon import handle_mass_casualty_faith_shock
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]
KillCharFn = Callable[[Character, str], None]
DestroySettlementFn = Callable[[Settlement, str, int], None]


def compute_magic_dependency(s: Settlement) -> float:
    """
    Compute a settlement's dependency on The Weave (0.0 to 1.0).
    Mundane iron/gunpowder towns sit near 0.0-0.15; Mythallar/Netherese arcane capitals reach 0.75-1.0.
    """
    dep = 0.0
    kt = s.known_techs
    if "alchemical_fire" in kt:
        dep += 0.12
    if "wyrm_lore" in kt:
        dep += 0.16
    if "runic_metallurgy" in kt:
        dep += 0.16
    if "mythallar_core" in kt:
        dep += 0.28
    if "netherese_arcana" in kt:
        dep += 0.22
    if s.relics > 0:
        dep += min(0.14, s.relics * 0.015)
    if s.archive_level >= 2:
        dep += 0.06
    if s.subrace_id in ("high_elf", "aasimar"):
        dep += 0.08
    if s.arcane_level >= 2.0:
        dep += min(0.35, (s.arcane_level - 1.5) * 0.045)
    if s.has_academy:
        dep += 0.10
    if s.has_mythal:
        dep += 0.14
    val = round(clamp(dep, 0.0, 1.0), 3)
    s.magic_dependency = val
    return val


def is_spellplague_active(world: World) -> bool:
    return world.year <= world.spellplague_until and world.spellplague_until > 0


def is_in_dead_magic_zone(world: World, x: float, y: float) -> bool:
    dmzs = world.dead_magic_zones
    if not dmzs:
        return False
    wd = world.__dict__
    cached: list[DeadMagicZone] | None = wd.get("_active_dmz_list")
    if cached is not None and wd.get("_active_dmz_len", -1) == len(dmzs):
        if not cached:
            return False
        live = [d for d in cached if d.active]
        if len(live) != len(cached):
            wd["_active_dmz_list"] = live
    else:
        live = [d for d in dmzs.values() if d.active]
        wd["_active_dmz_list"] = live
        wd["_active_dmz_len"] = len(dmzs)
    if not live:
        return False
    for dmz in live:
        dx = x - dmz.x
        dy = y - dmz.y
        if dx * dx + dy * dy <= dmz.radius * dmz.radius:
            return True
    return False


def get_weave_settlement_modifiers(
    world: World,
    s: Settlement,
    in_dmz: bool | None = None,
) -> tuple[float, float, float]:
    """
    Return (food_yield_delta, capacity_multiplier, defense_delta) driven by The Weave & magic_dependency.
      - Stable Weave (>= 60): high-magic cities boom (+food, +capacity, +arcane wards).
      - Spellplague OR Dead Magic Zone: high-magic cities collapse into famine & shattered defenses,
        while mundane settlements remain insulated.
    """
    mdep = s.magic_dependency
    if mdep <= 0.02:
        return 0.0, 1.0, 0.0

    plague = is_spellplague_active(world)
    dmz = is_in_dead_magic_zone(world, s.x, s.y) if in_dmz is None else in_dmz

    if plague or dmz:
        food_delta = -0.52 * mdep
        cap_mult = max(0.45, 1.0 - 0.50 * mdep)
        def_delta = round(-2.8 * mdep, 2)
        return round(food_delta, 4), round(cap_mult, 3), def_delta

    if world.weave_stability >= 60.0:
        golden = 0.10 if world.year <= s.arcane_golden_age_until else 0.0
        food_delta = 0.14 * mdep + golden
        cap_mult = 1.0 + 0.30 * mdep + (0.12 if golden > 0.0 else 0.0)
        def_delta = round(1.8 * mdep + (0.8 if golden > 0.0 else 0.0), 2)
        return round(food_delta, 4), round(cap_mult, 3), def_delta

    # Unstable/flickering Weave (20..60)
    return round(-0.08 * mdep, 4), 1.0, 0.0


def trigger_spellplague(
    world: World,
    epicenter: Settlement,
    caster: Character | None,
    cause_label: str,
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
    destroy_settlement_fn: DestroySettlementFn,
) -> DeadMagicZone:
    """
    Shatter The Weave (ala Karsus's Folly):
      - Drops weave_stability to 5 and initiates a 25-45 year global Spellplague blackout.
      - Scars a long-lived Dead Magic Zone (160-290y) at the epicenter.
      - Cripples high-magic cities across the continent & wipes apex arcane techs into world.lost_techs.
    """
    duration = rng.randint(25, 45)
    world.weave_stability = 5.0
    world.spellplague_until = world.year + duration
    world.spellplague_count += 1

    # Spawn persistent Dead Magic Zone at epicenter
    did = world.allocate_dmz_id()
    dmz_duration = rng.randint(160, 290)
    dmz_radius = round(rng.uniform(8.5, 13.0), 1)
    dmz = DeadMagicZone(
        id=did,
        x=epicenter.x,
        y=epicenter.y,
        radius=dmz_radius,
        created_year=world.year,
        expires_year=world.year + dmz_duration,
        origin_name=epicenter.name,
        active=True,
    )
    world.dead_magic_zones[did] = dmz

    caster_label = (
        f"{caster.name} of House {caster.house} in {epicenter.name}"
        if caster is not None
        else f"arcane hubris in {epicenter.name}"
    )
    emit(
        "SPELLPLAGUE_TRIGGERED",
        10,
        f"SPELLPLAGUE — KARSUS'S FOLLY: {cause_label} by {caster_label} tore The Weave apart! "
        f"Blue arcane fire swept the continent for {duration} years, crippling every magic-dependent empire "
        f"and ushering in a new Dark Age!",
        [caster.id] if caster else [],
        epicenter.id,
    )
    emit(
        "DEAD_MAGIC_ZONE_FORMED",
        9,
        f"DEAD MAGIC ZONE: A {dmz_radius:.0f}-league arcane void scarred the land around {epicenter.name} "
        f"({int(round(epicenter.x))}, {int(round(epicenter.y))}) for {dmz_duration} years, silencing all spells and wards!",
        [caster.id] if caster else [],
        epicenter.id,
    )
    from simworld.landmarks import apply_extreme_terrain_mutation

    apply_extreme_terrain_mutation(
        world,
        "ARCANE_CRATER",
        epicenter.x,
        epicenter.y,
        f"The Spellplague unleashed by {cause_label} at {epicenter.name} vitrified the ground into an arcane glass crater.",
        rng,
        emit,
        settlement_name=epicenter.name,
        radius=2.6,
        actor_ids=[caster.id] if caster else [],
        settlement_id=epicenter.id,
    )

    # Catastrophic backlash on the caster and epicenter city (floating spires crash!)
    if caster and caster.alive:
        kill_char_fn(caster, "unmade in the arcane backlash of a Forbidden Ritual")

    if epicenter.alive:
        epicenter.arcane_golden_age_until = 0
        backlash_frac = rng.uniform(0.45, 0.68)
        lost_pop = max(30, int(epicenter.population * backlash_frac))
        epicenter.population = max(0, epicenter.population - lost_pop)
        epicenter.food = round(epicenter.food * 0.25, 1)
        epicenter.fortification = round(epicenter.fortification * 0.25, 3)
        burn_archive_and_check_loss(
            world, epicenter, cause="the Spellplague backlash", rng=rng, emit=emit, severity=0.92
        )
        if epicenter.population < 120:
            destroy_settlement_fn(epicenter, "the shattering of The Weave (Spellplague)", 10)
        elif backlash_frac >= 0.40:
            handle_mass_casualty_faith_shock(
                world, epicenter, backlash_frac, "the Spellplague cataclysm", rng, emit
            )

    # Continent-wide collapse of high-magic infrastructure & organic Dark Age tech regression
    stripped_any: set[str] = set()
    for s in list(world.living_settlements()):
        mdep = compute_magic_dependency(s)
        s.arcane_golden_age_until = 0

        # Apex arcane technologies always collapse continent-wide when The Weave shatters
        apex_drop = [t for t in APEX_ARCANE_TECH_IDS if t in s.known_techs]
        if apex_drop:
            reg = world.regions.get(s.region_id)
            for t in apex_drop:
                s.known_techs.discard(t)
                stripped_any.add(t)
                if reg is not None:
                    reg.buried_techs.add(t)
            if world.world_map is not None:
                tile = world.world_map.tile_at(s.x, s.y)
                tile.buried_techs.update(apex_drop)

        if mdep < 0.38:
            if apex_drop:
                recompute_settlement_derived_stats(s)
            continue

        # Immediate supply & population shock proportional to magic dependency
        shock_frac = clamp(0.12 + 0.34 * mdep, 0.12, 0.46)
        shock_dead = max(10, int(s.population * shock_frac * rng.uniform(0.75, 1.15)))
        s.population = max(25, s.population - shock_dead)
        s.food = round(s.food * max(0.30, 1.0 - 0.55 * mdep), 1)

        # Secondary high-magic technologies may also be lost in heavily magic-dependent hubs
        to_drop: list[str] = []
        for t in ("wyrm_lore", "runic_metallurgy"):
            if t in s.known_techs and rng.random() < (0.55 * mdep):
                to_drop.append(t)
        if to_drop:
            reg = world.regions.get(s.region_id)
            for t in to_drop:
                s.known_techs.discard(t)
                stripped_any.add(t)
                if reg is not None:
                    reg.buried_techs.add(t)
            if world.world_map is not None:
                tile = world.world_map.tile_at(s.x, s.y)
                tile.buried_techs.update(to_drop)

        if mdep >= 0.60:
            burn_archive_and_check_loss(
                world, s, cause="blue arcane fires of the Spellplague", rng=rng, emit=emit, severity=0.55
            )

        compute_magic_dependency(s)
        _, _, def_delta = get_weave_settlement_modifiers(world, s)
        s.weave_defense_delta = def_delta
        recompute_settlement_derived_stats(s)

    if stripped_any:
        check_global_tech_extinction(world, sorted(stripped_any), epicenter, "the Spellplague", emit)

    from simworld.magic import shatter_mythals_on_spellplague

    shatter_mythals_on_spellplague(world, rng, emit)
    return dmz


def attempt_forbidden_ritual(
    world: World,
    s: Settlement,
    ruler: Character,
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
    destroy_settlement_fn: DestroySettlementFn,
) -> str | None:
    """
    High-risk / high-reward Karsus-style Forbidden Ritual by an ambitious high-magic ruler.
      - Success: 40-year Arcane Golden Age at the cost of -25 global weave_stability (which can still snap The Weave!).
      - Failure: immediate SPELLPLAGUE_TRIGGERED + Dead Magic Zone.
    """
    if is_spellplague_active(world) or is_in_dead_magic_zone(world, s.x, s.y):
        return None

    fail_prob = clamp(0.45 + (100.0 - world.weave_stability) * 0.008, 0.45, 0.92)
    if rng.random() < fail_prob:
        trigger_spellplague(
            world,
            epicenter=s,
            caster=ruler,
            cause_label="A failed Forbidden Ascension Ritual",
            rng=rng,
            emit=emit,
            kill_char_fn=kill_char_fn,
            destroy_settlement_fn=destroy_settlement_fn,
        )
        return "SPELLPLAGUE"

    # Rare Success: Arcane Golden Age at severe cosmic cost to The Weave!
    world.weave_stability = round(max(0.0, world.weave_stability - 25.0), 1)
    s.arcane_golden_age_until = world.year + 40
    s.relics += 8
    s.food = min(max(450.0, s.population * 3.5), s.food + s.population * 0.8)
    compute_magic_dependency(s)
    _, _, def_delta = get_weave_settlement_modifiers(world, s)
    s.weave_defense_delta = def_delta
    recompute_settlement_derived_stats(s)

    fac = world.factions.get(s.faction_id)
    fac_name = fac.name if fac else s.name
    emit(
        "FORBIDDEN_RITUAL_SUCCEEDED",
        9,
        f"ARCANE GOLDEN AGE: {ruler.name} of House {ruler.house} ({fac_name}, {s.name}) succeeded in a "
        f"Forbidden Ascension Ritual, forging a 40-year Netherese Golden Age while straining The Weave "
        f"(stability dropped to {int(world.weave_stability)}/100)!",
        [ruler.id],
        s.id,
    )

    # If the drained stability snapped below the breaking point (<= 20), trigger Spellplague immediately!
    if world.weave_stability <= 20.0:
        trigger_spellplague(
            world,
            epicenter=s,
            caster=ruler,
            cause_label="Unchecked strain from a Forbidden Ascension Ritual",
            rng=rng,
            emit=emit,
            kill_char_fn=kill_char_fn,
            destroy_settlement_fn=destroy_settlement_fn,
        )
        return "SPELLPLAGUE"

    if rng.random() < 0.30:
        forge_legendary_artifact(
            world,
            settlement=s,
            creator=ruler,
            archetype=rng.choice(("Grimoire", "Crown")),
            origin_deed="during a Forbidden Ascension Ritual",
            rng=rng,
            emit=emit,
            is_cursed=(rng.random() < 0.50),
        )

    return "SUCCEEDED"


def update_weave_year(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
    destroy_settlement_fn: DestroySettlementFn,
) -> None:
    """Yearly Weave Stability fluctuation, Dead Magic Zone lifecycle, and Forbidden Ritual checks."""
    # 1. Expire healed Dead Magic Zones
    for dmz in world.dead_magic_zones.values():
        if dmz.active and world.year >= dmz.expires_year:
            dmz.active = False
            emit(
                "DEAD_MAGIC_ZONE_HEALED",
                6,
                f"WEAVE MENDED: After {world.year - dmz.created_year} years, the Dead Magic Zone around "
                f"{dmz.origin_name} slowly reconnected to The Weave.",
                [],
                None,
            )

    # 2. Announce end of global Spellplague blackout
    if world.spellplague_until > 0 and world.year == world.spellplague_until + 1:
        world.weave_stability = max(world.weave_stability, 68.0)
        emit(
            "SPELLPLAGUE_ENDED",
            8,
            f"THE WEAVE RESTORED: After decades of arcane darkness, the Spellplague subsided "
            f"(Weave Stability {int(world.weave_stability)}/100), though scars and lost lore remain.",
            [],
            None,
        )

    living = world.living_settlements()
    total_arcane_load = 0.0
    plague_now = is_spellplague_active(world)

    for s in living:
        mdep = compute_magic_dependency(s)
        total_arcane_load += mdep
        _, _, new_def = get_weave_settlement_modifiers(world, s)
        if new_def != s.weave_defense_delta:
            s.weave_defense_delta = new_def
            recompute_settlement_derived_stats(s)

    # 3. Update global Weave Stability (0-100)
    active_rifts = sum(1 for r in world.abyssal_rifts.values() if r.active)
    if plague_now:
        world.weave_stability = round(clamp(world.weave_stability + 1.1, 0.0, 45.0), 2)
        return

    overload_drain = min(0.55, max(0.0, (total_arcane_load - 6.0) * 0.055))
    rift_drain = active_rifts * 0.35
    regen = 0.72
    if world.multilateral_treaties:
        from simworld.councils import get_council_weave_regen_bonus

        regen += get_council_weave_regen_bonus(world)
    world.weave_stability = round(
        clamp(world.weave_stability + regen - overload_drain - rift_drain + rng.uniform(-0.35, 0.35), 0.0, 100.0),
        2,
    )

    # 4. Spontaneous Spellplague collapse if global Weave Stability falls <= 20
    if world.weave_stability <= 20.0 and living:
        epicenter = max(living, key=lambda st: (st.magic_dependency, st.tech_level, -st.id))
        ruler = world.characters.get(epicenter.ruler_id) if epicenter.ruler_id else None
        trigger_spellplague(
            world,
            epicenter=epicenter,
            caster=ruler,
            cause_label="Runaway planar and arcane overload",
            rng=rng,
            emit=emit,
            kill_char_fn=kill_char_fn,
            destroy_settlement_fn=destroy_settlement_fn,
        )
        return

    # 5. Evaluate Karsus's Folly Forbidden Ritual attempts (only every 5 years for speed & dramatic pacing)
    if world.year % 5 != 0 or world.year < 180:
        return
    # Keep Spellplagues mythic & rare (~once per 500-1200 years) rather than constant spam
    if world.spellplague_until > 0 and (world.year - world.spellplague_until) < 450:
        return

    for s in sorted(living, key=lambda st: st.id):
        if s.ruler_id is None or s.magic_dependency < 0.50:
            continue
        has_apex = ("netherese_arcana" in s.known_techs) or ("mythallar_core" in s.known_techs and s.tech_level >= 8.0)
        if not has_apex:
            continue
        if is_in_dead_magic_zone(world, s.x, s.y):
            continue
        ruler = world.characters.get(s.ruler_id)
        if not ruler or not ruler.alive:
            continue
        amb = ruler.trait("ambition")
        cur = ruler.trait("curiosity")
        if amb <= 0.74 and cur <= 0.78:
            continue

        # High Elf / ambitious Human arcane empires are most tempted by Karsus-like hubris
        race_mult = 1.35 if s.subrace_id in ("high_elf", "human") else 1.0
        apex_mult = 1.45 if "netherese_arcana" in s.known_techs else 0.75
        chance = clamp(0.014 * race_mult * apex_mult * (0.6 + 0.8 * max(amb, cur)), 0.005, 0.045)
        bound_restraint = False
        if world.multilateral_treaties:
            from simworld.councils import is_faction_bound_by_arcane_restraint

            if is_faction_bound_by_arcane_restraint(world, s.faction_id):
                bound_restraint = True
                r_traits = set(ruler.personality_traits)
                r_flaws = set(ruler.flaws)
                defiant = (
                    "deceitful" in r_traits
                    or "arrogant" in r_traits
                    or "GOD_COMPLEX" in r_flaws
                    or ruler.ambition_id == "ARCANE_SUPREMACY"
                )
                if not defiant:
                    continue
                chance *= 0.20
        if rng.random() < chance:
            if bound_restraint:
                from simworld.councils import record_treaty_violation

                record_treaty_violation(
                    world,
                    s.faction_id,
                    "ARCANE_RESTRAINT",
                    f"conducting a forbidden Karsus-style ritual in {s.name}",
                    emit,
                )
            outcome = attempt_forbidden_ritual(
                world, s, ruler, rng, emit, kill_char_fn, destroy_settlement_fn
            )
            if outcome is not None:
                break
