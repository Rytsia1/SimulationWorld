"""Inter-Settlement Trade Routes, Biome Resource Dependencies, Disruptions & Political/Economic Domino Shocks."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Callable

from simworld.diplomacy import get_or_create_relation
from simworld.ecology import get_eco_zone, is_coastal_trade_blocked
from simworld.maritime import Route, in_contact, naval_reach, travel
from simworld.models import (
    Biome,
    DiplomacyStatus,
    Faction,
    Settlement,
    TradeRoute,
    World,
)
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]
DeclareWarFn = Callable[[World, Faction, Faction, str, random.Random, EmitFn], object]

MAX_ACTIVE_TRADE_ROUTES = 18  # base; +4 per extra continent (see _route_cap)
MAX_IMPORTS_PER_CITY = 2
MAX_EXPORTS_PER_CITY = 3


@dataclass(frozen=True, slots=True)
class CommoditySpec:
    id: str
    biome: Biome
    label: str
    defense_bonus: float
    food_bonus: float
    military_bonus: float
    research_bonus: float
    diplomacy_bonus: float


COMMODITY_BY_BIOME: dict[Biome, CommoditySpec] = {
    Biome.FOREST: CommoditySpec(
        id="duskwood",
        biome=Biome.FOREST,
        label="Duskwood Timber",
        defense_bonus=1.4,
        food_bonus=0.0,
        military_bonus=0.04,
        research_bonus=0.0,
        diplomacy_bonus=0.25,
    ),
    Biome.UNDERGROUND: CommoditySpec(
        id="deep_steel",
        biome=Biome.UNDERGROUND,
        label="Deep Steel & Bluecap",
        defense_bonus=0.6,
        food_bonus=0.04,
        military_bonus=0.14,
        research_bonus=0.05,
        diplomacy_bonus=0.15,
    ),
    Biome.TUNDRA: CommoditySpec(
        id="knucklehead_ivory",
        biome=Biome.TUNDRA,
        label="Knucklehead Ivory",
        defense_bonus=0.0,
        food_bonus=0.10,
        military_bonus=0.0,
        research_bonus=0.0,
        diplomacy_bonus=0.55,
    ),
    Biome.VOLCANIC: CommoditySpec(
        id="firelichen_ore",
        biome=Biome.VOLCANIC,
        label="Firelichen & Forge-Ore",
        defense_bonus=0.3,
        food_bonus=0.0,
        military_bonus=0.10,
        research_bonus=0.22,
        diplomacy_bonus=0.10,
    ),
    Biome.COASTAL: CommoditySpec(
        id="maritime_salt",
        biome=Biome.COASTAL,
        label="Maritime Salt & Spices",
        defense_bonus=0.0,
        food_bonus=0.14,
        military_bonus=0.0,
        research_bonus=0.0,
        diplomacy_bonus=0.30,
    ),
    Biome.PLAINS: CommoditySpec(
        id="wild_grain",
        biome=Biome.PLAINS,
        label="Wild Grain & Horses",
        defense_bonus=0.0,
        food_bonus=0.16,
        military_bonus=0.04,
        research_bonus=0.0,
        diplomacy_bonus=0.20,
    ),
}

COMMODITY_BY_ID: dict[str, CommoditySpec] = {spec.id: spec for spec in COMMODITY_BY_BIOME.values()}


def _route_between(world: World, exp: Settlement, imp: Settlement) -> Route | None:
    """Geographic route for a trade link, or None if unreachable. Coastal shipping on one continent is SEA."""
    r = travel(world, exp.x, exp.y, imp.x, imp.y)
    if r is None:
        return None
    if r.mode == "LAND" and (exp.biome == Biome.COASTAL or imp.biome == Biome.COASTAL):
        r = r._replace(mode="SEA")
    return r


def _route_cap(world: World) -> int:
    wm = world.world_map
    n = len([c for c in wm.continents if not c.is_islet]) if wm is not None else 1
    return MAX_ACTIVE_TRADE_ROUTES + 4 * max(0, n - 1)


def _overseas_allowed(world: World, exp: Settlement, imp: Settlement, route: Route) -> bool:
    """Overseas trade needs contact and a fleet that can sail the lane (either side's)."""
    if not in_contact(world, exp.faction_id, imp.faction_id):
        return False
    need = route.lane.distance if route.lane else 0.0
    return max(naval_reach(world, exp.faction_id), naval_reach(world, imp.faction_id)) >= need


def _is_exotic(world: World, exp: Settlement, imp: Settlement) -> bool:
    """True if the commodity's biome has no settlement on the importer's continent."""
    wm = world.world_map
    if wm is None:
        return False
    c = wm.continent_of(imp.x, imp.y)
    return not any(
        s.alive and s.biome == exp.biome and wm.continent_of(s.x, s.y) == c for s in world.settlements.values()
    )


def establish_trade_route(
    world: World,
    exporter: Settlement,
    importer: Settlement,
    emit: EmitFn,
) -> TradeRoute | None:
    """Create a persistent TradeRoute exporting exporter's signature biome commodity to importer."""
    if not exporter.alive or not importer.alive or exporter.id == importer.id:
        return None
    spec = COMMODITY_BY_BIOME.get(exporter.biome)
    if spec is None or importer.biome == exporter.biome:
        return None

    # Prevent duplicate active/disrupted route for the same exporter->importer or same commodity into importer
    for r in world.trade_routes.values():
        if r.status == "COLLAPSED":
            continue
        if r.exporter_settlement_id == exporter.id and r.importer_settlement_id == importer.id:
            return None
        if r.importer_settlement_id == importer.id and r.commodity == spec.id:
            return None

    geo = _route_between(world, exporter, importer)
    if geo is None or (geo.overseas and not _overseas_allowed(world, exporter, importer, geo)):
        return None
    mode = geo.mode
    rid = world.allocate_trade_route_id()
    route = TradeRoute(
        id=rid,
        exporter_settlement_id=exporter.id,
        importer_settlement_id=importer.id,
        commodity=spec.id,
        commodity_label=spec.label,
        route_mode=mode,
        established_year=world.year,
        status="ACTIVE",
        active_years=1,
        dependency=0.22 if (geo.overseas and _is_exotic(world, exporter, importer)) else 0.12,
        overseas=geo.overseas,
        distance=round(geo.cost, 1),
    )
    world.trade_routes[rid] = route
    sync_settlement_trade_defense(world, importer)

    cross_race = exporter.race != importer.race
    impact = 6 if cross_race else 5
    lane = "overseas sea lane" if geo.overseas else ("sea lane" if mode == "SEA" else "caravan road")
    emit(
        "TRADE_ROUTE_ESTABLISHED",
        impact,
        f"TRADE ROUTE OPENED: {exporter.name} ({exporter.race}) began exporting {spec.label} via {lane} "
        f"to {importer.name} ({importer.race}).",
        [cid for cid in (exporter.ruler_id, importer.ruler_id) if cid],
        importer.id,
    )
    return route


def _apply_supply_shock(
    world: World,
    route: TradeRoute,
    importer: Settlement,
    exporter: Settlement | None,
    cause: str,
    rng: random.Random,
    emit: EmitFn,
    declare_war_fn: DeclareWarFn | None = None,
    blamed_faction_id: int | None = None,
) -> None:
    """Trigger economic + political domino effects when a dependent TradeRoute is severed."""
    dep = route.dependency
    if dep < 0.45 or not importer.alive:
        return

    already_in_shock = importer.trade_shock_years > 4
    shock_len = int(round(8 + 8 * dep))
    unrest_add = round(24.0 + 28.0 * dep, 1)
    importer.trade_shock_years = max(importer.trade_shock_years, shock_len)
    importer.trade_unrest = round(min(100.0, importer.trade_unrest + (unrest_add * 0.45 if already_in_shock else unrest_add)), 1)
    importer.food = round(max(10.0, importer.food * (1.0 - (0.06 if already_in_shock else 0.14) * dep)), 1)
    sync_settlement_trade_defense(world, importer)

    if already_in_shock:
        return

    exp_name = exporter.name if exporter else "its supplier"
    emit(
        "TRADE_SUPPLY_SHOCK",
        8,
        f"SUPPLY SHOCK: Cut off from {route.commodity_label} ({exp_name}) by {cause}, "
        f"{importer.name} ({importer.race}) suffered economic contraction and political unrest "
        f"(Unrest {int(importer.trade_unrest)}/100, Shock {importer.trade_shock_years}y)!",
        [importer.ruler_id] if importer.ruler_id else [],
        importer.id,
    )

    # Domino 1: Trade War (resource_embargo casus belli) against an embargoing rival faction
    if (
        declare_war_fn is not None
        and blamed_faction_id is not None
        and blamed_faction_id != importer.faction_id
    ):
        imp_fac = world.factions.get(importer.faction_id)
        blamed_fac = world.factions.get(blamed_faction_id)
        if (
            imp_fac
            and blamed_fac
            and imp_fac.alive
            and blamed_fac.alive
            and not blamed_fac.is_planar
        ):
            rel = get_or_create_relation(world, imp_fac.id, blamed_fac.id)
            rel.score = round(clamp(rel.score - 18.0, -100.0, 100.0), 2)
            rel.grudge = round(rel.grudge + 14.0, 2)
            already_at_war = rel.status == DiplomacyStatus.AT_WAR
            if not already_at_war and rel.status != DiplomacyStatus.TRUCE and rng.random() < 0.42:
                declare_war_fn(world, imp_fac, blamed_fac, "trade_embargo", rng, emit)
                emit(
                    "TRADE_WAR_DECLARED",
                    8,
                    f"TRADE WAR: Desperate to restore {route.commodity_label} imports to {importer.name}, "
                    f"{imp_fac.name} declared a Trade War against {blamed_fac.name}!",
                    [cid for cid in (imp_fac.ruler_id, blamed_fac.ruler_id) if cid],
                    importer.id,
                )

    # Domino 2: Black Network (Zhentarim) black-market smuggling deal softens shock in exchange for a Shadow Cell!
    zhent = world.shadow_orders.get("black_network")
    if zhent is not None and not route.smuggled and rng.random() < 0.20:
        route.smuggled = True
        importer.trade_shock_years = max(2, importer.trade_shock_years // 2)
        importer.trade_unrest = round(max(0.0, importer.trade_unrest - 14.0), 1)
        zhent.cell_settlement_ids.add(importer.id)
        zhent.ops_executed += 1
        zhent.influence = round(min(100.0, zhent.influence + 6.0), 1)
        emit(
            "ZHENTARIM_SMUGGLING",
            7,
            f"BLACK-MARKET SMUGGLING: Exploiting the {route.commodity_label} shortage in {importer.name}, "
            f"The Black Network ran contraband convoys through the blockade in exchange for a covert cell!",
            [importer.ruler_id] if importer.ruler_id else [],
            importer.id,
        )


def disrupt_trade_route(
    world: World,
    route: TradeRoute,
    cause: str,
    duration_years: int,
    rng: random.Random,
    emit: EmitFn,
    declare_war_fn: DeclareWarFn | None = None,
    blamed_faction_id: int | None = None,
) -> None:
    """Sever an active TradeRoute and unleash domino shocks if the importer depends on it."""
    if route.status != "ACTIVE":
        return
    route.status = "DISRUPTED"
    route.disrupted_year = world.year
    route.disrupted_until = world.year + max(4, duration_years)
    route.disruption_cause = cause
    route.disruptions_count += 1
    route.smuggled = False

    exp = world.settlements.get(route.exporter_settlement_id)
    imp = world.settlements.get(route.importer_settlement_id)
    if imp and imp.alive:
        sync_settlement_trade_defense(world, imp)

    impact = 8 if route.dependency >= 0.45 else 6
    emit(
        "TRADE_ROUTE_DISRUPTED",
        impact,
        f"TRADE DISRUPTED: {route.commodity_label} shipments from {exp.name if exp else 'supplier'} to "
        f"{imp.name if imp else 'importer'} ({route.route_mode}) were severed by {cause}!",
        [imp.ruler_id] if (imp and imp.ruler_id) else [],
        imp.id if imp else None,
    )
    if imp and imp.alive:
        _apply_supply_shock(
            world,
            route,
            imp,
            exp,
            cause,
            rng,
            emit,
            declare_war_fn=declare_war_fn,
            blamed_faction_id=blamed_faction_id,
        )


def reopen_trade_route_by_heroes(
    world: World,
    route_id: int,
    hero_label: str,
    emit: EmitFn,
) -> bool:
    """Reopen a disrupted TradeRoute immediately when an Adventuring Party clears the threat."""
    route = world.trade_routes.get(route_id)
    if route is None or route.status != "DISRUPTED":
        return False
    exp = world.settlements.get(route.exporter_settlement_id)
    imp = world.settlements.get(route.importer_settlement_id)
    if not exp or not imp or not exp.alive or not imp.alive:
        return False

    route.status = "ACTIVE"
    route.disrupted_year = None
    route.disrupted_until = 0
    route.disruption_cause = None
    route.smuggled = False
    imp.trade_shock_years = 0
    imp.trade_unrest = round(max(0.0, imp.trade_unrest - 25.0), 1)
    imp.food = round(min(max(450.0, imp.population * 3.2), imp.food + imp.population * 0.25), 1)
    sync_settlement_trade_defense(world, imp)

    # Also clear coastal blockade if it was a sea route
    if route.route_mode == "SEA":
        for st in (exp, imp):
            ez = get_eco_zone(world, st.x, st.y, st.biome)
            if ez is not None and ez.biome == Biome.COASTAL and ez.trade_blocked_until >= world.year:
                ez.trade_blocked_until = 0

    emit(
        "TRADE_ROUTE_RESTORED",
        7,
        f"TRADE LANE SECURED: {hero_label} broke the blockade and restored {route.commodity_label} shipments "
        f"from {exp.name} to {imp.name}!",
        [imp.ruler_id] if imp.ruler_id else [],
        imp.id,
    )
    return True


def _check_blocking_condition(
    world: World,
    route: TradeRoute,
    exp: Settlement,
    imp: Settlement,
    rng: random.Random,
) -> tuple[str | None, int, int | None]:
    """Return (cause, min_duration, blamed_faction_id) if this route is currently blocked, else (None, 0, None)."""
    # 1. War / severe diplomatic embargo between exporter & importer factions
    if exp.faction_id != imp.faction_id:
        rel = get_or_create_relation(world, exp.faction_id, imp.faction_id)
        if rel.status == DiplomacyStatus.AT_WAR:
            return ("wartime trade embargo", 10, exp.faction_id)
        if rel.embargo:
            return ("hostile diplomatic embargo", 8, exp.faction_id)

    # 2. Coastal Kraken / Sea Serpent blockade on SEA lanes
    if route.route_mode == "SEA":
        for st in (exp, imp):
            ez = get_eco_zone(world, st.x, st.y, st.biome)
            if is_coastal_trade_blocked(world, st, ez):
                rem = max(5, (ez.trade_blocked_until - world.year) if ez else 8)
                return ("Kraken & Sea Serpent maritime blockade", rem, None)

    # 2b. Piracy on overseas lanes nobody patrols
    if route.overseas and route.status == "ACTIVE":
        lane_d = route.distance / 1.3
        if max(naval_reach(world, exp.faction_id), naval_reach(world, imp.faction_id)) < lane_d * 1.3 and rng.random() < 0.05:
            return ("pirate raids on the open sea lane", 6, None)

    # 3. Ecological collapse at the exporter's EcoZone (barren/blighted < 8.0)
    exp_zone = get_eco_zone(world, exp.x, exp.y, exp.biome)
    if exp_zone is not None and exp_zone.resource_abundance < 8.0:
        return (f"ecological collapse of {route.commodity_label}", 10, None)

    # 4. Active Abyssal Rift astride the trade corridor (O(1) when no rift active)
    rifts = world.abyssal_rifts
    if rifts:
        wd = world.__dict__
        cached_r = wd.get("_trade_active_rifts")
        if cached_r is not None and wd.get("_trade_active_rifts_len", -1) == len(rifts):
            live_rifts = [r for r in cached_r if r.active] if cached_r else cached_r
            if len(live_rifts) != len(cached_r):
                wd["_trade_active_rifts"] = live_rifts
        else:
            live_rifts = [r for r in rifts.values() if r.active]
            wd["_trade_active_rifts"] = live_rifts
            wd["_trade_active_rifts_len"] = len(rifts)
        if live_rifts:
            mx = 0.5 * (exp.x + imp.x)
            my = 0.5 * (exp.y + imp.y)
            for rift in live_rifts:
                if ((rift.x - mx) ** 2 + (rift.y - my) ** 2) <= 169.0:
                    return ("Abyssal Rift demons along the trade corridor", 10, None)

    # 5. Rare land caravan raids by surging Apex Beasts or Zhentarim extortion (only on active routes)
    if route.status == "ACTIVE" and route.route_mode == "LAND":
        if exp_zone is not None:
            for sp, pop in exp_zone.apex_populations.items():
                if sp not in world.extinct_species and pop >= 78.0 and rng.random() < 0.035:
                    return (f"{sp} caravan raids", 6, None)
        zhent = world.shadow_orders.get("black_network")
        if zhent and (exp.id in zhent.cell_settlement_ids or imp.id in zhent.cell_settlement_ids) and rng.random() < 0.018:
            return ("Black Network cartel banditry", 6, None)

    return (None, 0, None)


def _try_establish_new_routes(world: World, rng: random.Random, emit: EmitFn) -> None:
    """Every 5 years, open high-synergy inter-biome trade routes up to MAX_ACTIVE_TRADE_ROUTES."""
    live_routes = [r for r in world.trade_routes.values() if r.status != "COLLAPSED"]
    cap = _route_cap(world)
    if len(live_routes) >= cap:
        return

    living = world.living_settlements()
    if len(living) < 2:
        return

    imports_by_city: dict[int, set[str]] = {}
    exports_by_city: dict[int, int] = {}
    for r in live_routes:
        imports_by_city.setdefault(r.importer_settlement_id, set()).add(r.commodity)
        exports_by_city[r.exporter_settlement_id] = exports_by_city.get(r.exporter_settlement_id, 0) + 1

    # Candidate pairs scored by cross-biome synergy & proximity
    candidates: list[tuple[float, Settlement, Settlement]] = []
    for imp in sorted(living, key=lambda s: s.id):
        cur_imps = imports_by_city.get(imp.id, set())
        if len(cur_imps) >= MAX_IMPORTS_PER_CITY or imp.population < 120:
            continue
        for exp in sorted(living, key=lambda s: s.id):
            if exp.id == imp.id or exp.biome == imp.biome or exp.population < 100:
                continue
            spec = COMMODITY_BY_BIOME.get(exp.biome)
            if spec is None or spec.id in cur_imps:
                continue
            if exports_by_city.get(exp.id, 0) >= MAX_EXPORTS_PER_CITY:
                continue

            # Must not be ecologically barren (< 10.0) to open new exports
            ez = get_eco_zone(world, exp.x, exp.y, exp.biome)
            if ez is not None and ez.resource_abundance < 10.0:
                continue

            geo = _route_between(world, exp, imp)
            if geo is None:
                continue
            mode = geo.mode
            has_harbor = "harbor" in exp.buildings or "harbor" in imp.buildings
            if geo.overseas:
                if not _overseas_allowed(world, exp, imp, geo):
                    continue
                max_dist = 130.0
            else:
                max_dist = (48.0 if has_harbor else 42.0) if mode == "SEA" else 30.0
            dist = geo.cost
            if dist > max_dist:
                continue

            # Check diplomatic feasibility (cannot open fresh trade during war or deep hatred)
            rel_score = 30.0
            if exp.faction_id != imp.faction_id:
                rel = get_or_create_relation(world, exp.faction_id, imp.faction_id)
                if rel.status == DiplomacyStatus.AT_WAR or rel.score < -25.0:
                    continue
                rel_score = rel.score

            # High synergy bonuses (Coastal importing Duskwood/Deep Steel, Underground/Tundra importing Wild Grain)
            synergy = 0.0
            if imp.biome == Biome.COASTAL and spec.id in ("duskwood", "deep_steel"):
                synergy += 22.0
            elif imp.biome in (Biome.UNDERGROUND, Biome.TUNDRA, Biome.VOLCANIC) and spec.id in ("wild_grain", "maritime_salt"):
                synergy += 20.0
            elif imp.biome == Biome.PLAINS and spec.id in ("deep_steel", "duskwood", "firelichen_ore"):
                synergy += 16.0
            if exp.race != imp.race:
                synergy += 8.0
            if "market" in exp.buildings or "market" in imp.buildings:
                synergy += 10.0
            if has_harbor and mode == "SEA":
                synergy += 12.0
            if geo.overseas and _is_exotic(world, exp, imp):
                synergy += 14.0

            score = synergy + (rel_score * 0.25) + max(0.0, max_dist - dist) * 0.5 + rng.uniform(0.0, 8.0)
            candidates.append((score, exp, imp))

    if not candidates:
        return
    candidates.sort(key=lambda item: item[0], reverse=True)

    slots = min(2, cap - len(live_routes))
    opened = 0
    for _, exp, imp in candidates:
        if opened >= slots:
            break
        cur_imps = imports_by_city.get(imp.id, set())
        spec = COMMODITY_BY_BIOME[exp.biome]
        if len(cur_imps) >= MAX_IMPORTS_PER_CITY or spec.id in cur_imps:
            continue
        if exports_by_city.get(exp.id, 0) >= MAX_EXPORTS_PER_CITY:
            continue
        route = establish_trade_route(world, exp, imp, emit)
        if route is not None:
            imports_by_city.setdefault(imp.id, set()).add(spec.id)
            exports_by_city[exp.id] = exports_by_city.get(exp.id, 0) + 1
            opened += 1


def _update_embargoes(world: World, emit: EmitFn) -> None:
    """Faction-level embargoes: declared below -40 (or by war), lifted above -10."""
    living_facs = sorted(world.living_factions(), key=lambda f: f.id)
    if len(living_facs) < 2:
        return
    trading: set[tuple[int, int]] = set()
    for r in world.trade_routes.values():
        if r.status != "COLLAPSED":
            e, i = world.settlements.get(r.exporter_settlement_id), world.settlements.get(r.importer_settlement_id)
            if e and i and e.faction_id != i.faction_id:
                trading.add((min(e.faction_id, i.faction_id), max(e.faction_id, i.faction_id)))
    dipl = world.diplomacy
    n = len(living_facs)
    for idx_a in range(n):
        fa = living_facs[idx_a]
        fa_id = fa.id
        for idx_b in range(idx_a + 1, n):
            fb = living_facs[idx_b]
            rel = dipl.get((fa_id, fb.id))
            if rel is None:
                continue
            if not rel.embargo and rel.score < -40.0:
                rel.embargo = True
                if (rel.faction_a, rel.faction_b) not in trading:
                    continue
                emit("TRADE_EMBARGO", 6, f"TRADE EMBARGO: {fa.name} and {fb.name} cut off all commerce.", None, None)
            elif rel.embargo and rel.score > -10.0 and rel.status != DiplomacyStatus.AT_WAR:
                rel.embargo = False
                if (rel.faction_a, rel.faction_b) not in trading:
                    continue
                emit("EMBARGO_LIFTED", 5, f"EMBARGO LIFTED: trade between {fa.name} and {fb.name} may resume.", None, None)


def update_trade_routes(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    declare_war_fn: DeclareWarFn,
) -> None:
    """Yearly decay of Supply Shocks + biennial trade-route health, disruption, domino & recovery tick."""
    # 1. Tick down active Supply Shocks & Trade Unrest each year
    for s in world.living_settlements():
        changed = False
        if s.trade_shock_years > 0:
            s.trade_shock_years -= 1
            if s.trade_shock_years == 0:
                changed = True
        if s.trade_unrest > 0.0:
            decay = 1.8 if s.trade_shock_years > 0 else 4.5
            s.trade_unrest = round(max(0.0, s.trade_unrest - decay), 1)
        if changed:
            sync_settlement_trade_defense(world, s)

    # 2. Evaluate active & disrupted routes every 2 years (fast & responsive)
    if world.year % 2 == 0:
        _update_embargoes(world, emit)
        for route in sorted(world.trade_routes.values(), key=lambda r: r.id):
            if route.status == "COLLAPSED":
                continue
            exp = world.settlements.get(route.exporter_settlement_id)
            imp = world.settlements.get(route.importer_settlement_id)
            if not exp or not imp or not exp.alive or not imp.alive:
                was_active = route.status == "ACTIVE"
                route.status = "COLLAPSED"
                if imp and imp.alive:
                    sync_settlement_trade_defense(world, imp)
                    if was_active and route.dependency >= 0.45:
                        _apply_supply_shock(
                            world,
                            route,
                            imp,
                            exp,
                            f"the fall of supplier {exp.name if exp else 'city'}",
                            rng,
                            emit,
                            declare_war_fn=None,
                        )
                continue

            cause, min_dur, blamed_fid = _check_blocking_condition(world, route, exp, imp, rng)
            if route.status == "ACTIVE":
                if cause is not None:
                    disrupt_trade_route(
                        world,
                        route,
                        cause=cause,
                        duration_years=min_dur,
                        rng=rng,
                        emit=emit,
                        declare_war_fn=declare_war_fn,
                        blamed_faction_id=blamed_fid,
                    )
                else:
                    route.active_years += 2
                    route.dependency = round(min(1.0, route.dependency + 0.065), 3)
            elif route.status == "DISRUPTED":
                if cause is None and world.year >= route.disrupted_until:
                    route.status = "ACTIVE"
                    route.disrupted_year = None
                    route.disrupted_until = 0
                    route.disruption_cause = None
                    route.smuggled = False
                    sync_settlement_trade_defense(world, imp)
                    emit(
                        "TRADE_ROUTE_RESTORED",
                        6,
                        f"TRADE RESTORED: {route.commodity_label} caravans resumed between {exp.name} and {imp.name}.",
                        [imp.ruler_id] if imp.ruler_id else [],
                        imp.id,
                    )
                elif route.disrupted_year is not None and (world.year - route.disrupted_year) >= 45:
                    # Abandon permanently severed trade lanes after 45 years so fresh routes can form
                    route.status = "COLLAPSED"
                    sync_settlement_trade_defense(world, imp)

    # 3. Every 5 years, open new cross-biome trade routes
    if world.year % 5 == 0:
        _try_establish_new_routes(world, rng, emit)


# ------------------------------------------------------------------
# Fast O(<=18) Mechanical Bonus & Serialization Helpers
# ------------------------------------------------------------------
def _active_imports_for(world: World, settlement_id: int) -> list[TradeRoute]:
    routes = world.trade_routes
    if not routes:
        return []
    cache_len: int = world.__dict__.get("_tr_live_len", -1)
    cache_year: int = world.__dict__.get("_tr_live_year", -1)
    by_imp: dict[int, list[TradeRoute]] | None = world.__dict__.get("_tr_by_imp")
    if by_imp is None or cache_len != len(routes) or cache_year != world.year:
        by_imp = {}
        for r in routes.values():
            if r.status != "COLLAPSED":
                by_imp.setdefault(r.importer_settlement_id, []).append(r)
        world.__dict__["_tr_by_imp"] = by_imp
        world.__dict__["_tr_live_len"] = len(routes)
        world.__dict__["_tr_live_year"] = world.year
    cand = by_imp.get(settlement_id)
    if not cand:
        return []
    return [r for r in cand if r.status == "ACTIVE" or r.smuggled]


def sync_settlement_trade_defense(world: World, s: Settlement) -> None:
    """Keep Settlement.trade_defense_bonus synced with active imports & Supply Shock penalty."""
    bonus = 0.0
    for r in _active_imports_for(world, s.id):
        spec = COMMODITY_BY_ID.get(r.commodity)
        if spec:
            mult = 0.55 if r.smuggled else 1.0
            bonus += spec.defense_bonus * mult
    if s.trade_shock_years > 0:
        bonus -= 0.85
    s.trade_defense_bonus = round(bonus, 2)
    if s.alive:
        from simworld.knowledge import recompute_settlement_derived_stats

        recompute_settlement_derived_stats(s)


def get_settlement_trade_food_modifier(world: World, s: Settlement) -> float:
    """Return net per-capita food modifier from active trade imports (and Supply Shock drag)."""
    mod = 0.0
    for r in _active_imports_for(world, s.id):
        spec = COMMODITY_BY_ID.get(r.commodity)
        if spec:
            mult = 0.55 if r.smuggled else 1.0
            mod += spec.food_bonus * mult
    if s.trade_shock_years > 0:
        mod -= 0.16
    return round(mod, 3)


def has_bluecap_import_protection(world: World, s: Settlement) -> bool:
    """Surface settlements importing Underground Deep Steel & Bluecap gain partial Ash Winter resistance."""
    return any(r.commodity == "deep_steel" for r in _active_imports_for(world, s.id))


def get_settlement_trade_research_bonus(world: World, settlement_id: int) -> float:
    total = 0.0
    for r in _active_imports_for(world, settlement_id):
        spec = COMMODITY_BY_ID.get(r.commodity)
        if spec:
            mult = 0.55 if r.smuggled else 1.0
            total += spec.research_bonus * mult
    return round(total, 3)


def get_faction_trade_military_bonus(world: World, faction_id: int) -> float:
    if not world.trade_routes:
        return 0.0
    total = 0.0
    for r in world.trade_routes.values():
        if r.status != "ACTIVE" and not r.smuggled:
            continue
        imp = world.settlements.get(r.importer_settlement_id)
        if imp and imp.alive and imp.faction_id == faction_id:
            spec = COMMODITY_BY_ID.get(r.commodity)
            if spec:
                mult = 0.55 if r.smuggled else 1.0
                total += spec.military_bonus * mult
    return round(min(0.35, total), 3)


def get_faction_pair_trade_diplomacy_map(world: World) -> dict[tuple[int, int], float]:
    """Precompute active bilateral trade diplomacy bonuses once per year for O(1) lookup in diplomacy.py."""
    bonuses: dict[tuple[int, int], float] = {}
    for r in world.trade_routes.values():
        if r.status != "ACTIVE":
            continue
        exp = world.settlements.get(r.exporter_settlement_id)
        imp = world.settlements.get(r.importer_settlement_id)
        if not exp or not imp or not exp.alive or not imp.alive or exp.faction_id == imp.faction_id:
            continue
        spec = COMMODITY_BY_ID.get(r.commodity)
        if not spec:
            continue
        key = (exp.faction_id, imp.faction_id) if exp.faction_id < imp.faction_id else (imp.faction_id, exp.faction_id)
        bonuses[key] = round(min(2.2, bonuses.get(key, 0.0) + spec.diplomacy_bonus + 0.35), 2)
    for key, rel in world.diplomacy.items():
        if rel.trade_pact and not rel.embargo:
            bonuses[key] = round(min(2.2, bonuses.get(key, 0.0) + 0.5), 2)
    return bonuses


def serialize_active_trade_routes(world: World) -> list[dict[str, object]]:
    """Serialize live (ACTIVE & DISRUPTED) trade routes for snapshot visualization."""
    out: list[dict[str, object]] = []
    for r in sorted(world.trade_routes.values(), key=lambda tr: tr.id):
        if r.status == "COLLAPSED":
            continue
        exp = world.settlements.get(r.exporter_settlement_id)
        imp = world.settlements.get(r.importer_settlement_id)
        if not exp or not imp or not exp.alive or not imp.alive:
            continue
        out.append(
            {
                "id": r.id,
                "exporterId": exp.id,
                "exporterName": exp.name,
                "importerId": imp.id,
                "importerName": imp.name,
                "x1": round(exp.x, 1),
                "y1": round(exp.y, 1),
                "x2": round(imp.x, 1),
                "y2": round(imp.y, 1),
                "commodity": r.commodity_label,
                "mode": r.route_mode,
                "status": r.status,
                "dependency": round(r.dependency, 2),
                "cause": r.disruption_cause,
                "smuggled": r.smuggled,
                "overseas": r.overseas,
            }
        )
    return out


def serialize_settlement_trade_io(world: World, settlement_id: int) -> tuple[list[str], list[str]]:
    """Return (imports_labels, exports_labels) for a settlement snapshot."""
    imports: list[str] = []
    exports: list[str] = []
    for r in sorted(world.trade_routes.values(), key=lambda tr: tr.id):
        if r.status == "COLLAPSED":
            continue
        exp = world.settlements.get(r.exporter_settlement_id)
        imp = world.settlements.get(r.importer_settlement_id)
        if not exp or not imp or not exp.alive or not imp.alive:
            continue
        if r.importer_settlement_id == settlement_id:
            tag = ""
            if r.status == "DISRUPTED":
                tag = " [SMUGGLED]" if r.smuggled else " [SEVERED]"
            elif r.dependency >= 0.45:
                tag = " [DEPENDENT]"
            imports.append(f"{r.commodity_label} ← {exp.name}{tag}")
        elif r.exporter_settlement_id == settlement_id:
            tag = " [SEVERED]" if r.status == "DISRUPTED" else ""
            exports.append(f"{r.commodity_label} → {imp.name}{tag}")
    return imports, exports
