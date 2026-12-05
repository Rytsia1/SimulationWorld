"""Migration & Refugees: War/Disaster Exoduses, Persecution, Economic Pull, Diaspora & Cultural Exchange."""

from __future__ import annotations

import math
import random
from typing import Callable

from simworld.diplomacy import get_or_create_relation
from simworld.knowledge import recompute_settlement_derived_stats
from simworld.maritime import establish_contact, in_contact, launch_journey, naval_reach, travel
from simworld.models import (
    DiplomacyStatus,
    Journey,
    MigrationWave,
    Settlement,
    World,
)
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]


def recompute_cultural_diversity(s: Settlement) -> float:
    """Compute normalized cultural diversity (0.0..1.0) and sync minority_race from settlement diaspora."""
    if not s.alive or s.population <= 0:
        s.diaspora.clear()
        s.cultural_diversity = 0.0
        return 0.0

    # Prune negligible or self-race diaspora entries and cap total diaspora <= 65% of pop
    cleaned: dict[str, int] = {}
    for race, cnt in s.diaspora.items():
        if race and race != s.race and cnt >= 8:
            cleaned[race] = int(cnt)
    total_diaspora = sum(cleaned.values())
    max_diaspora = int(s.population * 0.65)
    if total_diaspora > max_diaspora and total_diaspora > 0:
        scale = max_diaspora / float(total_diaspora)
        cleaned = {r: max(8, int(c * scale)) for r, c in cleaned.items() if int(c * scale) >= 8}
        total_diaspora = sum(cleaned.values())
    s.diaspora = cleaned

    if not cleaned:
        s.cultural_diversity = 0.0
        return 0.0

    native_pop = max(1, s.population - total_diaspora)
    total = float(native_pop + total_diaspora)
    # Simpson diversity index D = 1 - sum(p_i^2), scaled gently to [0, 1] (50/50 split -> ~0.85, 3-way -> ~1.0)
    sum_sq = (native_pop / total) ** 2 + sum((c / total) ** 2 for c in cleaned.values())
    simpson = max(0.0, 1.0 - sum_sq)
    s.cultural_diversity = round(clamp(simpson * 1.55, 0.0, 1.0), 3)

    top_race = max(cleaned.items(), key=lambda kv: (kv[1], kv[0]))
    if top_race[1] >= 20 or (top_race[1] / total) >= 0.05:
        s.minority_race = top_race[0]
    return s.cultural_diversity


def get_settlement_cultural_research_bonus(s: Settlement) -> float:
    """Cosmopolitan diaspora boosts research & innovation; acute refugee strain slightly drags it."""
    if not s.alive:
        return 0.0
    bonus = s.cultural_diversity * 0.16
    if s.refugee_strain_years > 0:
        bonus -= 0.04
    return round(bonus, 3)


def _rank_destination_havens(
    world: World,
    origin: Settlement,
    cause: str,
    migrant_race: str,
) -> list[Settlement]:
    """Score and rank candidate living host settlements for a migration or refugee wave."""
    candidates: list[tuple[float, int, Settlement]] = []
    for dest in world.living_settlements():
        if dest.id == origin.id or dest.population < 35:
            continue
        if dest.is_apocalyptic_cult and cause != "DISASTER":
            continue
        route = travel(world, origin.x, origin.y, dest.x, dest.y)
        if route is None:
            continue  # no way across the water
        if route.overseas and (
            (origin.faction_id != dest.faction_id and not in_contact(world, origin.faction_id, dest.faction_id))
            or (route.lane is not None and naval_reach(world, origin.faction_id) < route.lane.distance)
        ):
            continue  # unknown shores, or beyond the origin realm's ships
        rel = (
            get_or_create_relation(world, origin.faction_id, dest.faction_id)
            if origin.faction_id != dest.faction_id
            else None
        )
        if rel is not None and rel.status == DiplomacyStatus.AT_WAR:
            continue

        score = 45.0 - route.cost * 0.95 - (6.0 if route.overseas else 0.0)
        if dest.faction_id == origin.faction_id:
            score += 18.0
        elif rel is not None:
            score += rel.score * 0.32
            if rel.status == DiplomacyStatus.ALLIED:
                score += 14.0

        if dest.race == migrant_race or migrant_race in dest.diaspora:
            score += 18.0 if cause in ("WAR", "DISCRIMINATION") else 8.0

        ruler = world.characters.get(dest.ruler_id) if dest.ruler_id else None
        if ruler and ruler.alive:
            score += (ruler.trait("empathy") - 0.45) * 24.0
        if dest.zealotry >= 55.0 and dest.race != migrant_race:
            score -= 22.0
        if dest.is_danger_zone:
            score -= 12.0
        if dest.refugee_strain_years > 0:
            score -= 10.0

        if cause == "ECONOMIC":
            tier_bonus = {"Hamlet": -12.0, "Village": 0.0, "Town": 14.0, "City": 24.0}.get(dest.urban_tier, 0.0)
            bldg_bonus = (
                (10.0 if "market" in dest.buildings else 0.0)
                + (8.0 if "harbor" in dest.buildings else 0.0)
                + (7.0 if "academy" in dest.buildings else 0.0)
            )
            food_ratio = dest.food / max(dest.population, 1)
            score += tier_bonus + bldg_bonus + clamp((food_ratio - 1.0) * 14.0, -15.0, 18.0)

        candidates.append((score, -dest.id, dest))

    candidates.sort(key=lambda t: (t[0], t[1]), reverse=True)
    return [c[2] for c in candidates[:3]]


def _host_turns_away_refugees(
    world: World,
    origin: Settlement,
    dest: Settlement,
    cause: str,
    migrant_race: str,
    rng: random.Random,
) -> bool:
    """Evaluate host border reception policy: xenophobic, overstrained, or hostile courts may reject refugees."""
    if dest.faction_id == origin.faction_id or dest.race == migrant_race:
        return False
    ruler = world.characters.get(dest.ruler_id) if dest.ruler_id else None
    emp = ruler.trait("empathy") if (ruler and ruler.alive) else 0.5
    rel = get_or_create_relation(world, origin.faction_id, dest.faction_id)
    reject_prob = 0.0
    if emp < 0.34:
        reject_prob += (0.38 - emp) * 0.95
    if dest.zealotry >= 55.0:
        reject_prob += 0.28
    if dest.refugee_strain_years >= 8:
        reject_prob += 0.25
    if rel.score <= -35.0:
        reject_prob += 0.30
    if cause == "ECONOMIC":
        reject_prob *= 0.45
    return reject_prob > 0.08 and rng.random() < clamp(reject_prob, 0.0, 0.72)


def _apply_cultural_exchange(
    world: World,
    origin: Settlement,
    dest: Settlement,
    migrant_race: str,
    cause: str,
    rng: random.Random,
    emit: EmitFn,
    *,
    allow_tech_transfer: bool = True,
) -> tuple[bool, str | None]:
    """Cross-race arrivals can spark Cultural Exchange (tech sharing, craft/arcane synergy, diplomatic thaw)."""
    if migrant_race == dest.race:
        return False, None
    chance = 0.42 if cause == "ECONOMIC" else 0.32
    if "market" in dest.buildings or "academy" in dest.buildings:
        chance += 0.12
    if rng.random() > clamp(chance, 0.15, 0.72):
        return False, None

    shared_tech: str | None = None
    unseen_techs = sorted(origin.known_techs - dest.known_techs) if allow_tech_transfer else []
    if unseen_techs:
        shared_tech = rng.choice(unseen_techs)
        dest.known_techs.add(shared_tech)
        world.discovered_techs_ever.add(shared_tech)
        world.lost_techs.discard(shared_tech)
        recompute_settlement_derived_stats(dest)
    else:
        dest.tech_level = round(min(10.0, dest.tech_level + 0.15), 2)
        if origin.arcane_level > dest.arcane_level + 0.5:
            dest.arcane_level = round(min(10.0, dest.arcane_level + 0.25), 2)

    dest.cultural_exchanges_count += 1
    if origin.faction_id != dest.faction_id:
        rel = get_or_create_relation(world, origin.faction_id, dest.faction_id)
        if rel.status != DiplomacyStatus.AT_WAR:
            rel.score = round(clamp(rel.score + 8.0, -100.0, 100.0), 2)

    if shared_tech:
        detail = f"shared the foreign craft of {shared_tech.replace('_', ' ').title()}"
    else:
        detail = "blended crafts, songs, and scholarship into a flourishing quarter"
    emit(
        "CULTURAL_EXCHANGE",
        7 if shared_tech else 6,
        f"CULTURAL EXCHANGE: {migrant_race} newcomers from {origin.name} settling in {dest.name} ({dest.race}) "
        f"{detail} (Diversity {int(dest.cultural_diversity * 100)}%).",
        [dest.ruler_id] if dest.ruler_id else [],
        dest.id,
    )
    return True, shared_tech


def _land_migrants(
    world: World,
    origin: Settlement,
    dest: Settlement,
    remaining: int,
    race: str,
    cause: str,
    cause_detail: str,
    rng: random.Random,
    emit: EmitFn,
    *,
    allow_tech: bool,
    overseas: bool = False,
    record_wave: bool = True,
) -> tuple[MigrationWave, bool]:
    """Host decision + integration for arriving migrants. Returns (wave record, accepted)."""
    if _host_turns_away_refugees(world, origin, dest, cause, race, rng):
        wid = world.allocate_migration_id()
        rej = MigrationWave(
            id=wid,
            year=world.year,
            cause=cause,
            cause_detail=cause_detail,
            origin_settlement_id=origin.id,
            origin_name=origin.name,
            dest_settlement_id=dest.id,
            dest_name=dest.name,
            origin_x=origin.x,
            origin_y=origin.y,
            dest_x=dest.x,
            dest_y=dest.y,
            migrant_race=race,
            migrants_count=remaining,
            accepted=False,
            overseas=overseas,
        )
        world.migration_waves[wid] = rej
        emit(
            "REFUGEES_TURNED_AWAY",
            6,
            f"BORDERS CLOSED: {dest.name} ({dest.race}) turned away {remaining:,} {race} "
            f"refugees fleeing {cause_detail} in {origin.name}!",
            [dest.ruler_id] if dest.ruler_id else [],
            dest.id,
        )
        return rej, False

    # Accepted! Integrate migrants into host settlement
    prev_pop = max(1, dest.population)
    dest.population += remaining
    if race != dest.race:
        dest.diaspora[race] = dest.diaspora.get(race, 0) + remaining
    recompute_cultural_diversity(dest)

    # Refugee Strain check on large crisis inflows or tense courts
    inflow_ratio = remaining / float(prev_pop)
    if cause in ("WAR", "DISASTER", "DISCRIMINATION") and (inflow_ratio >= 0.14 or dest.zealotry >= 45.0):
        strain_add = int(clamp(6 + inflow_ratio * 22, 6, 15))
        dest.refugee_strain_years = min(25, dest.refugee_strain_years + strain_add)
        dest.trade_unrest = round(min(100.0, dest.trade_unrest + clamp(8.0 + inflow_ratio * 38.0, 8.0, 24.0)), 1)
        if inflow_ratio >= 0.18:
            emit(
                "REFUGEE_STRAIN",
                6,
                f"REFUGEE STRAIN: The sudden arrival of {remaining:,} {race} refugees from {origin.name} "
                f"strained food and housing in {dest.name} (+unrest, {dest.refugee_strain_years}y strain).",
                [dest.ruler_id] if dest.ruler_id else [],
                dest.id,
            )

    exchanged, shared_tech = _apply_cultural_exchange(
        world, origin, dest, race, cause, rng, emit, allow_tech_transfer=allow_tech
    )

    wid = world.allocate_migration_id() if record_wave else 0
    wave = MigrationWave(
        id=wid,
        year=world.year,
        cause=cause,
        cause_detail=cause_detail,
        origin_settlement_id=origin.id,
        origin_name=origin.name,
        dest_settlement_id=dest.id,
        dest_name=dest.name,
        origin_x=origin.x,
        origin_y=origin.y,
        dest_x=dest.x,
        dest_y=dest.y,
        migrant_race=race,
        migrants_count=remaining,
        accepted=True,
        cultural_exchange=exchanged,
        tech_shared=shared_tech,
        overseas=overseas,
    )
    if record_wave:
        world.migration_waves[wid] = wave

    if cause == "ECONOMIC":
        ev_type = "ECONOMIC_MIGRATION"
        impact = 6 if remaining >= 120 else 5
        msg = (
            f"ECONOMIC MIGRATION: {remaining:,} {race} settlers departed {origin.name} seeking prosperity "
            f"in {dest.name} ({dest.urban_tier}) due to {cause_detail}."
        )
    elif cause == "DISCRIMINATION":
        ev_type = "PERSECUTION_EXODUS"
        impact = 7
        msg = (
            f"PERSECUTION EXODUS: Facing {cause_detail} in {origin.name}, {remaining:,} {race} exiles "
            f"fled to sanctuary in {dest.name}."
        )
    else:
        ev_type = "REFUGEE_EXODUS"
        impact = 7 if remaining >= 150 else 6
        msg = (
            f"REFUGEE EXODUS: Fleeing {cause_detail} in {origin.name}, {remaining:,} {race} refugees "
            f"found shelter in {dest.name} ({dest.race})."
        )
    emit(
        ev_type,
        impact,
        msg,
        [dest.ruler_id] if dest.ruler_id else [],
        dest.id,
    )
    return wave, True


def execute_migration_wave(
    world: World,
    origin: Settlement,
    cause: str,
    cause_detail: str,
    migrants_count: int,
    rng: random.Random,
    emit: EmitFn,
    migrant_race: str | None = None,
    deduct_origin: bool = True,
) -> MigrationWave | None:
    """Move a refugee or migrant wave from origin to the best accepting host settlement."""
    if migrants_count < 15:
        return None
    race = migrant_race or origin.race
    havens = _rank_destination_havens(world, origin, cause, race)
    if not havens:
        return None

    remaining = migrants_count
    if deduct_origin and origin.alive:
        actual = min(remaining, max(0, origin.population - 30))
        if actual < 15:
            return None
        origin.population -= actual
        if race != origin.race and race in origin.diaspora:
            origin.diaspora[race] = max(0, origin.diaspora[race] - actual)
            recompute_cultural_diversity(origin)
        remaining = actual

    origin.last_migration_year = world.year
    last_wave: MigrationWave | None = None

    for idx, dest in enumerate(havens):
        if remaining < 12:
            break
        route = travel(world, origin.x, origin.y, dest.x, dest.y)
        if route is not None and route.overseas:
            sail = launch_journey(
                world,
                "MIGRANTS",
                origin,
                dest.x,
                dest.y,
                target_faction_id=dest.faction_id,
                target_settlement_id=dest.id,
                payload={"count": remaining, "race": race, "cause": cause, "cause_detail": cause_detail, "tech": deduct_origin},
            )
            if sail is not None:
                wid = world.allocate_migration_id()
                dep = MigrationWave(
                    id=wid,
                    year=world.year,
                    cause=cause,
                    cause_detail=cause_detail,
                    origin_settlement_id=origin.id,
                    origin_name=origin.name,
                    dest_settlement_id=dest.id,
                    dest_name=dest.name,
                    origin_x=origin.x,
                    origin_y=origin.y,
                    dest_x=dest.x,
                    dest_y=dest.y,
                    migrant_race=race,
                    migrants_count=remaining,
                    accepted=True,
                    overseas=True,
                )
                world.migration_waves[wid] = dep
                emit(
                    "OVERSEAS_MIGRATION_DEPARTED",
                    6,
                    f"{remaining:,} {race} migrants put to sea from {origin.name} bound for {dest.name} "
                    f"({sail.arrive_year - sail.depart_year} years' voyage), driven by {cause_detail}.",
                    [origin.ruler_id] if origin.ruler_id else [],
                    origin.id,
                )
                return dep
        wave, accepted = _land_migrants(
            world, origin, dest, remaining, race, cause, cause_detail, rng, emit, allow_tech=deduct_origin
        )
        last_wave = wave
        if accepted:
            return wave
        remaining = int(remaining * 0.65)  # attrition on the road before trying the fallback haven

    return last_wave


def trigger_crisis_refugees(
    world: World,
    origin: Settlement,
    cause: str,
    cause_detail: str,
    migrants_ratio: float,
    rng: random.Random,
    emit: EmitFn,
    deduct_origin: bool = True,
) -> MigrationWave | None:
    """Immediate refugee flight triggered by War (sack/raze) or Disaster (rift/plague/catastrophe/famine)."""
    if origin.population < 40:
        return None
    if deduct_origin and (world.year - origin.last_migration_year) < 4:
        return None
    count = int(clamp(origin.population * migrants_ratio, 20, max(20, int(origin.population * 0.45))))
    return execute_migration_wave(
        world=world,
        origin=origin,
        cause=cause,
        cause_detail=cause_detail,
        migrants_count=count,
        rng=rng,
        emit=emit,
        migrant_race=origin.race,
        deduct_origin=deduct_origin,
    )


def update_migrations_5y(
    world: World,
    rng: random.Random,
    emit: EmitFn,
) -> None:
    """Every 5 years: decay refugee strain, run Persecution/Discrimination exoduses & Economic pull flows."""
    if world.year % 5 != 0:
        return

    living = sorted(world.living_settlements(), key=lambda s: s.id)
    if len(living) < 2:
        return

    # 1. Decay refugee strain & keep diaspora proportional to living population
    for s in living:
        if s.refugee_strain_years > 0:
            s.refugee_strain_years = max(0, s.refugee_strain_years - 5)
        if s.diaspora:
            recompute_cultural_diversity(s)

    # 2. Persecution / Discrimination & Xenophobic Backlash Exoduses
    if rng.random() < 0.28:
        persecution_sources: list[tuple[Settlement, str, str]] = []
        for s in living:
            if s.population < 120 or (world.year - s.last_migration_year) < 12:
                continue
            ruler = world.characters.get(s.ruler_id) if s.ruler_id else None
            emp = ruler.trait("empathy") if (ruler and ruler.alive) else 0.5
            # Case A: Xenophobic backlash against an existing minority diaspora
            if s.diaspora and (
                s.zealotry >= 52.0
                or (s.refugee_strain_years > 0 and s.trade_unrest >= 55.0)
                or emp < 0.28
            ):
                minor_race = max(s.diaspora.items(), key=lambda kv: kv[1])[0]
                if s.diaspora[minor_race] >= 25:
                    reason = (
                        "zealous purges"
                        if s.zealotry >= 52.0
                        else ("xenophobic unrest" if s.refugee_strain_years > 0 else "court discrimination")
                    )
                    persecution_sources.append((s, minor_race, reason))
            # Case B: Apocalyptic Cult or extreme Zealotry driving out local dissenters
            elif s.is_apocalyptic_cult or s.zealotry >= 72.0:
                reason = (
                    f"the fanaticism of {s.apocalyptic_cult_name or 'the Doomsday Cult'}"
                    if s.is_apocalyptic_cult
                    else "inquisitorial zealotry"
                )
                persecution_sources.append((s, s.race, reason))

        if persecution_sources:
            src, m_race, reason = rng.choice(persecution_sources)
            if m_race != src.race and m_race in src.diaspora:
                cnt = max(20, int(src.diaspora[m_race] * rng.uniform(0.45, 0.80)))
            else:
                cnt = max(25, int(src.population * rng.uniform(0.08, 0.16)))
            execute_migration_wave(
                world=world,
                origin=src,
                cause="DISCRIMINATION",
                cause_detail=reason,
                migrants_count=cnt,
                rng=rng,
                emit=emit,
                migrant_race=m_race,
                deduct_origin=True,
            )

    # 3. Economic Opportunity Flows (from stagnant/food-stressed towns to prosperous Market/Harbor/Academy hubs)
    if rng.random() < 0.34:
        prosperous = [
            s
            for s in living
            if s.urban_tier in ("Town", "City")
            and (s.food / max(s.population, 1)) >= 1.15
            and ("market" in s.buildings or "harbor" in s.buildings or "academy" in s.buildings)
            and not s.is_apocalyptic_cult
            and s.refugee_strain_years == 0
        ]
        stagnant = [
            s
            for s in living
            if s.population >= 150
            and (world.year - s.last_migration_year) >= 15
            and (
                (s.food / max(s.population, 1)) < 1.05
                or s.trade_shock_years > 0
                or s.trade_unrest >= 30.0
                or s.urban_tier in ("Hamlet", "Village")
            )
        ]
        if prosperous and stagnant:
            src = rng.choice(stagnant)
            cnt = int(clamp(src.population * rng.uniform(0.06, 0.13), 25, 320))
            reason = (
                "trade shock and market opportunity"
                if src.trade_shock_years > 0
                else "booming guilds, markets, and civic opportunity"
            )
            execute_migration_wave(
                world=world,
                origin=src,
                cause="ECONOMIC",
                cause_detail=reason,
                migrants_count=cnt,
                rng=rng,
                emit=emit,
                migrant_race=src.race,
                deduct_origin=True,
            )


def resolve_migrant_arrival(world: World, j: Journey, rng: random.Random, emit: EmitFn) -> None:
    """A MIGRANTS journey made landfall: the host decides (it may turn the ships away), else integrates them."""
    origin = world.settlements.get(j.origin_settlement_id)
    dest = world.settlements.get(j.target_settlement_id) if j.target_settlement_id is not None else None
    count = int(j.payload.get("count", 0))  # type: ignore[call-overload]
    race = str(j.payload.get("race", "Human"))
    if origin is None or count < 1:
        return
    if dest is None or not dest.alive:
        emit(
            "OVERSEAS_MIGRATION_LOST_AT_SEA",
            5,
            f"The {count:,} {race} migrants from {origin.name} found their destination in ruins and scattered along the coast.",
            [],
            origin.id,
        )
        return
    _, accepted = _land_migrants(
        world,
        origin,
        dest,
        count,
        race,
        str(j.payload.get("cause", "ECONOMIC")),
        str(j.payload.get("cause_detail", "hardship at home")),
        rng,
        emit,
        allow_tech=bool(j.payload.get("tech", True)),
        overseas=True,
        record_wave=False,
    )
    if accepted:
        establish_contact(world, origin.faction_id, dest.faction_id, emit, " as migrant ships made landfall")


def serialize_recent_migrations(world: World, window_years: int = 30) -> list[dict[str, object]]:
    """Serialize recent migration & refugee waves for YearlySnapshot map arcs."""
    if not world.migration_waves:
        return []
    min_yr = world.year - window_years
    recent = [
        w
        for w in world.migration_waves.values()
        if w.year >= min_yr and w.year <= world.year
    ]
    recent.sort(key=lambda w: (w.year, w.migrants_count), reverse=True)
    return [
        {
            "id": w.id,
            "year": w.year,
            "cause": w.cause,
            "causeDetail": w.cause_detail,
            "originName": w.origin_name,
            "destName": w.dest_name,
            "x1": round(w.origin_x, 1),
            "y1": round(w.origin_y, 1),
            "x2": round(w.dest_x, 1),
            "y2": round(w.dest_y, 1),
            "race": w.migrant_race,
            "count": w.migrants_count,
            "accepted": w.accepted,
            "culturalExchange": w.cultural_exchange,
            "overseas": w.overseas,
        }
        for w in recent[:12]
    ]
