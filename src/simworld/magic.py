"""Arcane Magic Ecosystem: Ley Lines, Ley Nexuses, Magical Academies, Arcane Orders, Mythals & Wild Magic Zones."""

from __future__ import annotations

import math
import random
from typing import Callable

from simworld.artifacts import forge_legendary_artifact
from simworld.models import (
    ArcaneOrder,
    Character,
    LeyLine,
    Settlement,
    WildMagicZone,
    World,
)
from simworld.weave import is_in_dead_magic_zone, is_spellplague_active
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]
KillCharFn = Callable[[Character, str], None]
DestroySettlementFn = Callable[[Settlement, str, int], None]

LEY_LINE_NAMES: tuple[str, ...] = (
    "The Starweave Meridian",
    "The Emerald Ley",
    "The Cinder Vein",
    "The Astral Current",
)

ARCANE_ORDER_TEMPLATES: tuple[tuple[str, str, str], ...] = (
    ("silver_spire", "Order of the Silver Spire", "Evocation"),
    ("high_abjuration", "Circle of High Abjuration", "Abjuration"),
    ("astral_loom", "Conclave of the Astral Loom", "Divination"),
    ("ember_sigil", "Syndicate of the Ember Sigil", "Transmutation"),
)

ACADEMY_PREFIXES: tuple[str, ...] = (
    "Arcanum of",
    "High Spire of",
    "Collegium of",
    "Astral Academy of",
    "Citadel of the Weave at",
)

MYTHAL_EPITHETS: tuple[str, ...] = (
    "Mythal of the Unbroken Star",
    "Mythal of Eternal Dawn",
    "Aegis Mythal of the Spire",
    "Silver Weave Mythal",
    "Crown Mythal of the Ancients",
)


def _point_to_segment_dist(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx = x2 - x1
    dy = y2 - y1
    seg_sq = dx * dx + dy * dy
    if seg_sq <= 1e-6:
        return math.hypot(px - x1, py - y1)
    t = clamp(((px - x1) * dx + (py - y1) * dy) / seg_sq, 0.0, 1.0)
    proj_x = x1 + t * dx
    proj_y = y1 + t * dy
    return math.hypot(px - proj_x, py - proj_y)


def _segment_intersection(
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    p4: tuple[float, float],
) -> tuple[float, float] | None:
    x1, y1 = p1
    x2, y2 = p2
    x3, y3 = p3
    x4, y4 = p4
    denom = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(denom) < 1e-6:
        return None
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / denom
    u = -((x1 - x2) * (y1 - y3) - (y1 - y2) * (x1 - x3)) / denom
    if 0.0 <= t <= 1.0 and 0.0 <= u <= 1.0:
        return (round(x1 + t * (x2 - x1), 1), round(y1 + t * (y2 - y1), 1))
    return None


def compute_ley_flux(world: World, x: float, y: float) -> float:
    """Compute local Ley Line energy intensity (0.0..1.0) at map coordinates (x, y)."""
    if not world.ley_lines:
        return 0.0
    best = 0.0
    for ll in world.ley_lines:
        pts = ll.points
        for i in range(len(pts) - 1):
            d = _point_to_segment_dist(x, y, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])
            if d <= 8.5:
                flux = (1.0 - d / 8.5) * 0.78 * ll.power
                if flux > best:
                    best = flux
    for nx, ny, _ in world.ley_nexuses:
        d = math.hypot(x - nx, y - ny)
        if d <= 7.0:
            n_flux = 0.45 + 0.55 * (1.0 - d / 7.0)
            if n_flux > best:
                best = n_flux
    return round(clamp(best, 0.0, 1.0), 3)


def is_in_wild_magic_zone(world: World, x: float, y: float) -> WildMagicZone | None:
    if not world.wild_magic_zones:
        return None
    for wmz in world.wild_magic_zones.values():
        if wmz.active and ((x - wmz.x) ** 2 + (y - wmz.y) ** 2) <= wmz.radius * wmz.radius:
            return wmz
    return None


def initialize_magic_ecosystem(world: World, rng: random.Random) -> None:
    """Generate 4 deterministic continent-spanning Ley Lines & Ley Nexuses on the 60x60 map."""
    world.ley_lines.clear()
    world.ley_nexuses.clear()
    world.arcane_orders.clear()
    world.wild_magic_zones.clear()

    w = float(world.map_width)
    h = float(world.map_height)

    # 4 sweeping veins (2 W->E, 2 N->S/diagonal) guaranteeing organic intersections (Ley Nexuses)
    raw_paths: list[list[tuple[float, float]]] = [
        [
            (3.0, rng.uniform(h * 0.16, h * 0.34)),
            (w * 0.33, rng.uniform(h * 0.24, h * 0.46)),
            (w * 0.66, rng.uniform(h * 0.28, h * 0.56)),
            (w - 3.0, rng.uniform(h * 0.20, h * 0.44)),
        ],
        [
            (3.0, rng.uniform(h * 0.62, h * 0.82)),
            (w * 0.35, rng.uniform(h * 0.52, h * 0.74)),
            (w * 0.68, rng.uniform(h * 0.48, h * 0.72)),
            (w - 3.0, rng.uniform(h * 0.58, h * 0.82)),
        ],
        [
            (rng.uniform(w * 0.20, w * 0.36), 3.0),
            (rng.uniform(w * 0.26, w * 0.44), h * 0.36),
            (rng.uniform(w * 0.30, w * 0.48), h * 0.68),
            (rng.uniform(w * 0.22, w * 0.42), h - 3.0),
        ],
        [
            (rng.uniform(w * 0.62, w * 0.80), 3.0),
            (rng.uniform(w * 0.56, w * 0.74), h * 0.35),
            (rng.uniform(w * 0.58, w * 0.78), h * 0.66),
            (rng.uniform(w * 0.60, w * 0.82), h - 3.0),
        ],
    ]

    for idx, pts in enumerate(raw_paths):
        rounded = [(round(px, 1), round(py, 1)) for px, py in pts]
        world.ley_lines.append(
            LeyLine(
                id=idx + 1,
                name=LEY_LINE_NAMES[idx % len(LEY_LINE_NAMES)],
                points=rounded,
                power=round(rng.uniform(0.92, 1.12), 2),
            )
        )

    # Detect Ley Line intersections -> Ley Nexuses
    nexus_idx = 1
    for i in range(len(world.ley_lines)):
        p_a = world.ley_lines[i].points
        for j in range(i + 1, len(world.ley_lines)):
            p_b = world.ley_lines[j].points
            for sa in range(len(p_a) - 1):
                for sb in range(len(p_b) - 1):
                    hit = _segment_intersection(p_a[sa], p_a[sa + 1], p_b[sb], p_b[sb + 1])
                    if hit is not None:
                        if all(math.hypot(hit[0] - nx, hit[1] - ny) >= 6.0 for nx, ny, _ in world.ley_nexuses):
                            world.ley_nexuses.append((hit[0], hit[1], f"Ley Nexus #{nexus_idx}"))
                            nexus_idx += 1

    # Seed initial ley_flux & starting arcane_level on Year-0 settlements
    for s in world.living_settlements():
        sync_settlement_ley_and_mythal(world, s)
        base_arc = s.ley_flux * 1.4
        if s.subrace_id in ("elf_high", "aasimar"):
            base_arc += 0.9
        elif s.subrace_id in ("elf_dark", "dragonborn_metallic", "dragonborn_chromatic"):
            base_arc += 0.45
        s.arcane_level = round(clamp(base_arc, 0.0, 10.0), 2)


def sync_settlement_ley_and_mythal(world: World, s: Settlement) -> None:
    """Update a settlement's Ley Flux and active Mythal defense shield (+3.0 unless suppressed by Spellplague/DMZ)."""
    s.ley_flux = compute_ley_flux(world, s.x, s.y)
    magic_dead = is_spellplague_active(world) or is_in_dead_magic_zone(world, s.x, s.y)
    if s.has_mythal and not magic_dead:
        s.mythal_defense_bonus = 3.0
    else:
        s.mythal_defense_bonus = 0.0
    if s.alive:
        from simworld.knowledge import recompute_settlement_derived_stats

        recompute_settlement_derived_stats(s)


def has_active_mythal(world: World, s: Settlement) -> bool:
    """Return True if settlement is shielded by an intact, unsuppressed Mythal."""
    if not s.alive or not s.has_mythal:
        return False
    return not (is_spellplague_active(world) or is_in_dead_magic_zone(world, s.x, s.y))


def trigger_magical_catastrophe(
    world: World,
    epicenter: Settlement,
    cause: str,
    rng: random.Random,
    emit: EmitFn,
) -> WildMagicZone:
    """
    A failed grand arcane experiment tears reality locally:
      - Damages the city & drains The Weave slightly (-8 stability).
      - Transforms the surrounding area into a chaotic Wild Magic Zone (140-260 years).
    """
    wid = world.allocate_wmz_id()
    dur = rng.randint(140, 260)
    wmz = WildMagicZone(
        id=wid,
        x=round(epicenter.x, 1),
        y=round(epicenter.y, 1),
        radius=round(rng.uniform(7.5, 11.5), 1),
        created_year=world.year,
        expires_year=world.year + dur,
        origin_name=epicenter.name,
        active=True,
    )
    world.wild_magic_zones[wid] = wmz
    world.weave_stability = round(max(18.0, world.weave_stability - 8.0), 1)

    if epicenter.alive:
        loss = max(15, int(epicenter.population * rng.uniform(0.08, 0.20)))
        epicenter.population = max(30, epicenter.population - loss)
        epicenter.arcane_level = round(max(0.5, epicenter.arcane_level - 0.8), 2)
        if epicenter.has_mythal and rng.random() < 0.35:
            epicenter.has_mythal = False
            epicenter.mythal_name = None
            sync_settlement_ley_and_mythal(world, epicenter)

    emit(
        "MAGICAL_CATASTROPHE",
        9,
        f"MAGICAL CATASTROPHE: {cause} in {epicenter.name} ruptured the local Ley currents, "
        f"warping a {wmz.radius:.0f}-league region into Wild Magic Zone #{wid} for {dur} years!",
        [epicenter.ruler_id] if epicenter.ruler_id else [],
        epicenter.id,
    )
    emit(
        "WILD_MAGIC_ZONE_FORMED",
        8,
        f"WILD MAGIC ZONE: Chaotic ley-storms now crackle around {epicenter.name} ({wmz.x:.0f}, {wmz.y:.0f}), "
        f"twisting all spells into unpredictable Wild Surges.",
        [],
        epicenter.id,
    )
    if epicenter.alive and epicenter.population >= 60:
        from simworld.migrations import trigger_crisis_refugees

        trigger_crisis_refugees(
            world, epicenter, "DISASTER", f"the magical catastrophe ({cause})", 0.16, rng, emit
        )
    return wmz


def shatter_mythals_on_spellplague(world: World, rng: random.Random, emit: EmitFn) -> int:
    """During a global Spellplague, Mythals strain violently and some shatter permanently."""
    shattered = 0
    for s in world.living_settlements():
        if not s.has_mythal:
            continue
        if rng.random() < 0.45:
            old_name = s.mythal_name or "Mythal"
            s.has_mythal = False
            s.mythal_name = None
            sync_settlement_ley_and_mythal(world, s)
            shattered += 1
            emit(
                "MYTHAL_SHATTERED",
                9,
                f"MYTHAL SHATTERED: Blue flames of the Spellplague cracked the {old_name} above {s.name}, "
                f"collapsing its ancient magical dome!",
                [s.ruler_id] if s.ruler_id else [],
                s.id,
            )
            from simworld.landmarks import apply_extreme_terrain_mutation

            apply_extreme_terrain_mutation(
                world,
                "ARCANE_CRATER",
                s.x,
                s.y,
                f"The shattering of the {old_name} over {s.name} blasted a vitrified arcane basin into the earth.",
                rng,
                emit,
                settlement_name=s.name,
                radius=2.2,
                actor_ids=[s.ruler_id] if s.ruler_id else [],
                settlement_id=s.id,
            )
        else:
            sync_settlement_ley_and_mythal(world, s)
    return shattered


def _step_wild_magic_surges(world: World, rng: random.Random, emit: EmitFn) -> None:
    """Every 5 years: settlements inside active Wild Magic Zones face chaotic wondrous or destructive surges."""
    active_wmz = [z for z in world.wild_magic_zones.values() if z.active]
    if not active_wmz:
        return

    for s in world.living_settlements():
        wmz = is_in_wild_magic_zone(world, s.x, s.y)
        if wmz is None or rng.random() > 0.12:
            continue
        wmz.surges_count += 1
        roll = rng.random()
        if roll < 0.48:
            # Wondrous chaotic boon: spontaneous harvest bloom OR arcane leap!
            if rng.random() < 0.55:
                s.food = min(max(450.0, s.population * 3.5), s.food + s.population * 0.9)
                effect = f"miraculously blooming golden orchards across {s.name} (+harvest)"
            else:
                s.arcane_level = round(min(10.0, s.arcane_level + 0.65), 2)
                s.relics += 1
                effect = f"crystallizing raw ley-shards in {s.name} (Arcane {s.arcane_level:.1f})"
            emit(
                "WILD_MAGIC_SURGE",
                6,
                f"WILD MAGIC BOON: A shimmering surge from Wild Magic Zone #{wmz.id} swept {s.name}, {effect}!",
                [s.ruler_id] if s.ruler_id else [],
                s.id,
            )
        else:
            # Chaotic mishap: arcane tremors & population/wall damage
            loss = max(10, int(s.population * rng.uniform(0.03, 0.09)))
            s.population = max(25, s.population - loss)
            s.fortification = round(max(0.0, s.fortification - 0.14), 3)
            sync_settlement_ley_and_mythal(world, s)
            emit(
                "WILD_MAGIC_SURGE",
                7,
                f"WILD MAGIC SURGE: Chaotic rift-lightning from Wild Magic Zone #{wmz.id} struck {s.name}, "
                f"twisting stone and claiming {loss:,} lives!",
                [s.ruler_id] if s.ruler_id else [],
                s.id,
            )


def update_magic_ecosystem_5y(
    world: World,
    rng: random.Random,
    emit: EmitFn,
) -> None:
    """
    Core 5-year Magic Ecosystem pipeline:
      1. Expire calmed Wild Magic Zones & resolve chaotic Wild Surges.
      2. Advance separate arcane_level on Ley Lines / Academies & trigger Mage Migrations.
      3. Found Magical Academies, form/expand Arcane Orders, and weave protective Mythals.
      4. Roll high-ambition Academy experiments -> Artifacts OR Magical Catastrophes (Wild Magic Zones!).
    """
    if world.year % 5 != 0 or not world.ley_lines:
        return

    # 1. Calm expired Wild Magic Zones
    for wmz in world.wild_magic_zones.values():
        if wmz.active and world.year >= wmz.expires_year:
            wmz.active = False
            emit(
                "WILD_MAGIC_ZONE_CALMED",
                6,
                f"LEY CURRENTS CALMED: After {world.year - wmz.created_year} years, Wild Magic Zone #{wmz.id} "
                f"around {wmz.origin_name} finally stabilized.",
                [],
                None,
            )

    plague_now = is_spellplague_active(world)
    living = world.living_settlements()
    if not living:
        return

    # Sync Arcane Order member lists
    living_ids = {s.id for s in living}
    for order in world.arcane_orders.values():
        order.member_settlement_ids &= living_ids
        order.active = len(order.member_settlement_ids) > 0

    for s in sorted(living, key=lambda st: st.id):
        sync_settlement_ley_and_mythal(world, s)
        magic_dead = plague_now or is_in_dead_magic_zone(world, s.x, s.y)
        if magic_dead:
            continue

        ruler = world.characters.get(s.ruler_id) if s.ruler_id else None
        curiosity = ruler.trait("curiosity") if (ruler and ruler.alive) else 0.5
        ambition = ruler.trait("ambition") if (ruler and ruler.alive) else 0.5
        is_caster = bool(ruler and ruler.alive and ruler.dnd_class in ("Wizard", "Sorcerer", "Warlock", "Druid", "Bard"))

        # 2. Separate Arcane Mastery growth driven by Ley Flux, Academies, Orders & Weave Stability
        if world.weave_stability >= 40.0:
            from simworld.civilizations import get_settlement_specialization_arcane_bonus

            gain = (
                s.ley_flux * 0.22
                + (0.18 if s.has_academy else 0.0)
                + (0.10 if s.arcane_order_id else 0.0)
                + (0.08 if is_caster else 0.0)
                + (0.06 if s.subrace_id in ("elf_high", "aasimar") else 0.0)
                + get_settlement_specialization_arcane_bonus(s)
            ) * (0.75 + 0.5 * curiosity)
            if gain > 0.01:
                s.arcane_level = round(min(10.0, s.arcane_level + gain), 2)

        # 3. Emergent Mage Migration to Ley Line hubs!
        if s.ley_flux >= 0.45 and s.arcane_level >= 1.6 and not s.has_academy and rng.random() < 0.055:
            migrants = rng.randint(45, 140)
            s.population += migrants
            s.arcane_level = round(min(10.0, s.arcane_level + 0.45), 2)
            emit(
                "MAGE_MIGRATION",
                6,
                f"MAGE MIGRATION: Drawn by rich Ley currents (Flux {int(s.ley_flux * 100)}%), {migrants} wizards "
                f"and hedge-mages migrated to {s.name}, turning it into a rising center of arcana (Arcane {s.arcane_level:.1f}).",
                [s.ruler_id] if s.ruler_id else [],
                s.id,
            )

        # 4. Found a Magical Academy at arcane centers!
        if (
            not s.has_academy
            and s.population >= 200
            and ((s.ley_flux >= 0.38 and s.arcane_level >= 2.0) or s.arcane_level >= 3.2)
            and rng.random() < (0.06 + 0.06 * curiosity)
        ):
            acad = f"{rng.choice(ACADEMY_PREFIXES)} {s.name}"
            s.has_academy = True
            s.academy_name = acad
            s.buildings.add("academy")
            s.arcane_level = round(min(10.0, s.arcane_level + 0.65), 2)
            emit(
                "MAGICAL_ACADEMY_FOUNDED",
                7,
                f"MAGICAL ACADEMY FOUNDED: Mages in {s.name} ({s.race}) established the {acad} atop "
                f"Ley Flux {int(s.ley_flux * 100)}% (Arcane {s.arcane_level:.1f})!",
                [s.ruler_id] if s.ruler_id else [],
                s.id,
            )

        # 5. Found or join a specialized Arcane Order!
        if s.has_academy and s.arcane_order_id is None and s.arcane_level >= 3.4 and rng.random() < 0.08:
            unfounded = [tpl for tpl in ARCANE_ORDER_TEMPLATES if tpl[0] not in world.arcane_orders]
            if unfounded:
                oid, oname, school = rng.choice(unfounded)
                order = ArcaneOrder(
                    id=oid,
                    name=oname,
                    school=school,
                    headquarters_settlement_id=s.id,
                    founded_year=world.year,
                    member_settlement_ids={s.id},
                    power=50.0,
                    active=True,
                )
                world.arcane_orders[oid] = order
                s.arcane_order_id = oid
                emit(
                    "ARCANE_ORDER_FOUNDED",
                    8,
                    f"ARCANE ORDER FORMED: Archmages of {s.academy_name} founded the {oname} "
                    f"(School of {school}) in {s.name}!",
                    [s.ruler_id] if s.ruler_id else [],
                    s.id,
                )
            elif world.arcane_orders:
                order = rng.choice(list(world.arcane_orders.values()))
                order.member_settlement_ids.add(s.id)
                order.active = True
                order.power = round(min(100.0, order.power + 10.0), 1)
                s.arcane_order_id = order.id

        # 6. Weave a protective Mythal (grand magical dome!)
        if (
            s.has_academy
            and not s.has_mythal
            and s.arcane_level >= 6.0
            and s.ley_flux >= 0.30
            and world.weave_stability >= 65.0
            and rng.random() < 0.032
        ):
            m_name = f"{rng.choice(MYTHAL_EPITHETS)} of {s.name}"
            s.has_mythal = True
            s.mythal_name = m_name
            sync_settlement_ley_and_mythal(world, s)
            emit(
                "MYTHAL_WOVEN",
                9,
                f"MYTHAL WOVEN: High Mages of {s.academy_name} wove the {m_name}, enveloping {s.name} "
                f"in a shimmering arcane dome (+3.0 defense, wyrm & fiend ward)!",
                [s.ruler_id] if s.ruler_id else [],
                s.id,
            )

        # 7. High-risk Academy Experiment -> Breakthrough (Artifact/Arcane leap) OR Magical Catastrophe (Wild Magic Zone!)
        if s.has_academy and s.arcane_level >= 4.2 and rng.random() < (0.008 + 0.008 * ambition):
            if s.arcane_order_id and s.arcane_order_id in world.arcane_orders:
                world.arcane_orders[s.arcane_order_id].experiments_run += 1
            active_wmz_count = sum(1 for z in world.wild_magic_zones.values() if z.active)
            fail_prob = clamp(0.28 + (100.0 - world.weave_stability) * 0.006, 0.25, 0.72)
            if active_wmz_count < 6 and rng.random() < fail_prob:
                trigger_magical_catastrophe(
                    world,
                    epicenter=s,
                    cause=f"A catastrophic Ley-line experiment at {s.academy_name}",
                    rng=rng,
                    emit=emit,
                )
            else:
                s.arcane_level = round(min(10.0, s.arcane_level + 0.7), 2)
                if rng.random() < 0.25:
                    forge_legendary_artifact(
                        world,
                        settlement=s,
                        creator=ruler,
                        archetype=rng.choice(("Grimoire", "Relic")),
                        origin_deed=f"in a masterwork experiment at {s.academy_name}",
                        rng=rng,
                        emit=emit,
                        is_cursed=False,
                    )

    # 8. Resolve chaotic Wild Magic Surges
    _step_wild_magic_surges(world, rng, emit)


def get_faction_arcane_military_bonus(world: World, faction_id: int) -> float:
    """Arcane mastery & Evocation Arcane Order grant tactical battle magic when The Weave is intact."""
    if is_spellplague_active(world):
        return 0.0
    towns = world.faction_settlements(faction_id)
    if not towns:
        return 0.0
    max_arc = max(
        (0.0 if is_in_dead_magic_zone(world, s.x, s.y) else s.arcane_level)
        for s in towns
    )
    bonus = max_arc * 0.022  # up to +22% at Arcane 10.0
    if any(s.arcane_order_id == "silver_spire" for s in towns):
        bonus += 0.10
    return round(min(0.32, bonus), 3)
