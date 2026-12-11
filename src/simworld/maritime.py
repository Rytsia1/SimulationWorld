"""Sea travel, contact and journeys for the multi-continent world.

One shared geography layer for trade, migration, expansion and diplomacy:

* ``travel``      - cost/mode of getting between two points (same-continent LAND, cross-sea SEA, or None)
* ``naval_reach`` - how far (in sea-lane tiles) a faction's ships can sail
* ``in_contact``  - whether two factions know of each other (same continent, or discovered by sea)
* ``Journey``     - the single moving entity (explorers, colonists, migrants, envoys) advanced yearly by
                    ``update_maritime``; arrivals are dispatched to per-kind handlers supplied by the engine.
"""

from __future__ import annotations

import math
import random
from typing import Callable, NamedTuple

from simworld.models import Biome, Journey, Settlement, World
from simworld.world_map import SeaLane, WorldMap

EmitFn = Callable[..., None]
JourneyHandler = Callable[[World, Journey, random.Random, EmitFn], None]

SEA_SPEED = 6.0  # tiles per year under sail
LAND_SPEED = 8.5  # matches adventurers.py party movement
ENVOY_SPEED_MULT = 1.4
COAST_WINDOW = 2  # a point is "coastal" if ocean lies within this many tiles
SEA_LANE_COST_MULT = 1.3  # winds, currents and detours versus the straight lane length
THALASSOCRACY_REACH = 38.0

LOST_EVENT: dict[str, str] = {
    "EXPLORERS": "EXPEDITION_LOST_AT_SEA",
    "COLONISTS": "COLONY_SHIP_LOST",
    "MIGRANTS": "OVERSEAS_MIGRATION_LOST_AT_SEA",
    "ENVOY": "ENVOY_LOST",
}


class Route(NamedTuple):
    cost: float  # land-tile-equivalent travel distance
    mode: str  # "LAND" or "SEA"
    overseas: bool
    lane: SeaLane | None
    ca: int  # origin continent id
    cb: int  # destination continent id


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------

def near_coast(wm: WorldMap, x: float, y: float, r: int = COAST_WINDOW) -> bool:
    cx, cy = int(round(x)), int(round(y))
    if not (0 <= cx < wm.width and 0 <= cy < wm.height):
        return False
    if r == COAST_WINDOW:
        mask: bytearray | None = wm.__dict__.get("_near_coast_r2")
        if mask is None:
            w, h = wm.width, wm.height
            tiles = wm.tiles
            ocean = Biome.OCEAN
            mask = bytearray(w * h)
            for ty in range(h):
                y0 = max(0, ty - 2)
                y1 = min(h - 1, ty + 2)
                trow = ty * w
                for tx in range(w):
                    x0 = max(0, tx - 2)
                    x1 = min(w - 1, tx + 2)
                    found = 0
                    for ny in range(y0, y1 + 1):
                        nrow = ny * w
                        for nx in range(x0, x1 + 1):
                            if tiles[nrow + nx].biome == ocean:
                                found = 1
                                break
                        if found:
                            break
                    mask[trow + tx] = found
            wm.__dict__["_near_coast_r2"] = mask
        return bool(mask[cy * wm.width + cx])
    for dy in range(-r, r + 1):
        ny = cy + dy
        if not 0 <= ny < wm.height:
            continue
        row = ny * wm.width
        for dx in range(-r, r + 1):
            nx = cx + dx
            if 0 <= nx < wm.width and wm.tiles[row + nx].biome == Biome.OCEAN:
                return True
    return False


def travel(world: World, ax: float, ay: float, bx: float, by: float) -> Route | None:
    """Same continent -> straight LAND route. Across the sea -> SEA route via the continents' sea lane
    (both ends must be near a coast). No lane / inland endpoint -> None (unreachable)."""
    wm = world.world_map
    if wm is None or not wm.continents:
        return Route(math.hypot(ax - bx, ay - by), "LAND", False, None, 0, 0)
    cache: dict[tuple[float, float, float, float], Route | None] | None = wm.__dict__.get("_travel_cache")
    if cache is None:
        cache = {}
        wm.__dict__["_travel_cache"] = cache
    key = (ax, ay, bx, by)
    if key in cache:
        return cache[key]
    straight = math.hypot(ax - bx, ay - by)
    ca, cb = wm.continent_of(ax, ay), wm.continent_of(bx, by)
    if ca == cb or ca == 0 or cb == 0:
        res: Route | None = Route(straight, "LAND", False, None, ca, cb)
    else:
        lane = wm.lane_between(ca, cb)
        if lane is None or not near_coast(wm, ax, ay) or not near_coast(wm, bx, by):
            res = None
        else:
            pa, pb = (lane.port_a, lane.port_b) if lane.a == ca else (lane.port_b, lane.port_a)
            legs = math.hypot(ax - pa[0], ay - pa[1]) + math.hypot(bx - pb[0], by - pb[1])
            # ponytail: direct pairwise lanes only (no island-hopping), coastal legs at half cost; add multi-hop if needed
            res = Route(lane.distance * SEA_LANE_COST_MULT + 0.5 * legs, "SEA", True, lane, ca, cb)
    if len(cache) < 8192:
        cache[key] = res
    return res


def route_waypoints(route: Route, ax: float, ay: float, bx: float, by: float) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = [(float(ax), float(ay))]
    if route.lane is not None:
        wps = route.lane.waypoints if route.lane.a == route.ca else list(reversed(route.lane.waypoints))
        pts.extend((float(x), float(y)) for x, y in wps)
    pts.append((float(bx), float(by)))
    return pts


def journey_position(j: Journey, year: int) -> tuple[float, float]:
    """Interpolated (x, y) of a journey at `year` along its waypoints (for the web visualizer)."""
    pts = j.waypoints or [(j.origin_x, j.origin_y), (j.dest_x, j.dest_y)]
    span = max(1, j.arrive_year - j.depart_year)
    t = max(0.0, min(1.0, (year - j.depart_year) / span))
    seg_len = [math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1)]
    total = sum(seg_len)
    if total <= 0.0:
        return pts[0]
    target = t * total
    for i, ln in enumerate(seg_len):
        if target <= ln or i == len(seg_len) - 1:
            f = 0.0 if ln <= 0 else min(1.0, target / ln)
            return (pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f)
        target -= ln
    return pts[-1]


# ---------------------------------------------------------------------------
# Factions: continents, reach, contact
# ---------------------------------------------------------------------------

def _homes(world: World) -> dict[int, set[int]]:
    """faction_id -> continents with a living settlement (cached per year and settlement count)."""
    key = (world.year, len(world.settlements))
    cache = world.__dict__.get("_homes_cache")
    if cache is None or cache[0] != key:
        wm = world.world_map
        homes: dict[int, set[int]] = {}
        for s in world.settlements.values():
            if s.alive:
                homes.setdefault(s.faction_id, set()).add(wm.continent_of(s.x, s.y) if wm else 0)
        cache = (key, homes)
        world.__dict__["_homes_cache"] = cache
    return cache[1]


def faction_continents(world: World, fid: int) -> set[int]:
    return set(_homes(world).get(fid, ()))


def in_contact(world: World, fa: int, fb: int) -> bool:
    """True if the factions share a continent, or one has discovered the other's continent by sea."""
    homes = _homes(world)
    ha, hb = homes.get(fa, set()), homes.get(fb, set())
    if not ha or not hb or ha & hb:  # no known home (e.g. landless faction) -> legacy behaviour: assume contact
        return True
    a, b = world.factions.get(fa), world.factions.get(fb)
    return bool((a and hb & set(a.known_continents)) or (b and ha & set(b.known_continents)))


def can_reach(world: World, fa: int, fb: int) -> bool:
    """Contact, and (if across the sea) a fleet able to sail the lane. Gate for war, marriage and raids."""
    if not in_contact(world, fa, fb):
        return False
    ca, cb = faction_continents(world, fa), faction_continents(world, fb)
    if ca & cb or world.world_map is None:
        return True
    lanes = [world.world_map.lane_between(a, b) for a in ca for b in cb]
    d = min((ln.distance for ln in lanes if ln is not None), default=None)
    return d is not None and naval_reach(world, fa) >= d


def _coastal_towns(world: World, fid: int) -> list[Settlement]:
    wm = world.world_map
    return [
        s for s in world.faction_settlements(fid)
        if s.biome == Biome.COASTAL or (wm is not None and near_coast(wm, s.x, s.y))
    ]


def naval_reach(world: World, fid: int) -> float:
    """Longest sea-lane (tiles) the faction's fleets can sail. 0 if it has no coastal settlement."""
    wd = world.__dict__
    yr = world.year
    if wd.get("_naval_reach_yr") != yr:
        wd["_naval_reach_yr"] = yr
        cache: dict[int, float] = {}
        wd["_naval_reach_cache"] = cache
    else:
        cache = wd["_naval_reach_cache"]
        hit = cache.get(fid)
        if hit is not None:
            return hit

    towns = _coastal_towns(world, fid)
    if not towns:
        cache[fid] = 0.0
        return 0.0
    reach = 14.0
    reach += 7.0 * min(3, sum(1 for s in towns if "harbor" in s.buildings))
    if any("shipwrighting" in s.known_techs for s in towns):
        reach += 16.0
    if any(s.specialization == "MARITIME_TRADE" for s in towns):
        reach += 8.0
    fac = world.factions.get(fid)
    prof = getattr(fac, "political_profile", None)
    mil = getattr(prof, "military", None)
    reach += 40.0 * float(getattr(mil, "naval_forces", 0.0) or 0.0)
    # Scale proportionally on maps larger than canonical 60x60 so fleets can cross wider oceans
    map_scale = max(1.0, ((world.map_width + world.map_height) * 0.5) / 60.0)
    val = round(reach * map_scale, 1)
    cache[fid] = val
    return val


def establish_contact(world: World, fa: int, fb: int, emit: EmitFn, via: str = "") -> bool:
    """Mutual discovery. Returns True if this was their first contact (a FIRST_CONTACT event is emitted)."""
    from simworld.diplomacy import get_or_create_relation  # lazy: diplomacy imports maritime

    a, b = world.factions.get(fa), world.factions.get(fb)
    if a is None or b is None or fa == fb:
        return False
    homes = _homes(world)
    for x, y in ((a, b), (b, a)):
        for c in sorted(homes.get(y.id, ())):
            if c and c not in x.known_continents:
                x.known_continents.append(c)
    rel = get_or_create_relation(world, fa, fb)
    if rel.first_contact_year is not None:
        return False
    rel.first_contact_year = world.year
    emit(
        "FIRST_CONTACT",
        7,
        f"FIRST CONTACT: {a.name} and {b.name} met for the first time{via}.",
        [cid for cid in (a.ruler_id, b.ruler_id) if cid is not None],
        a.capital_settlement_id,
    )
    return True


def reachable_overseas_continents(world: World, fid: int) -> list[tuple[float, int]]:
    """Known continents (other than the faction's own) its fleets can reach: [(lane distance, continent id)]."""
    wm = world.world_map
    fac = world.factions.get(fid)
    if wm is None or fac is None:
        return []
    reach = naval_reach(world, fid)
    if reach <= 0.0:
        return []
    homes = _homes(world).get(fid, set())
    out: dict[int, float] = {}
    for c in fac.known_continents:
        if c in homes:
            continue
        for h in homes:
            lane = wm.lane_between(h, c)
            if lane is not None and lane.distance <= reach:
                out[c] = min(out.get(c, 1e9), lane.distance)
    return sorted((d, c) for c, d in out.items())


# ---------------------------------------------------------------------------
# Journeys
# ---------------------------------------------------------------------------

def launch_journey(
    world: World,
    kind: str,
    origin: Settlement,
    dest_x: float,
    dest_y: float,
    *,
    target_faction_id: int | None = None,
    target_settlement_id: int | None = None,
    payload: dict[str, object] | None = None,
) -> Journey | None:
    """Send a party from `origin` to (dest_x, dest_y). None if the destination is unreachable."""
    route = travel(world, origin.x, origin.y, dest_x, dest_y)
    if route is None:
        return None
    speed = SEA_SPEED if route.mode == "SEA" else LAND_SPEED
    if kind == "ENVOY":
        speed *= ENVOY_SPEED_MULT
    years = max(1, int(math.ceil(route.cost / speed)))
    wm = world.world_map
    jid = world.allocate_journey_id()
    j = Journey(
        id=jid,
        kind=kind,
        mode=route.mode,
        faction_id=origin.faction_id,
        origin_settlement_id=origin.id,
        origin_x=origin.x,
        origin_y=origin.y,
        dest_x=dest_x,
        dest_y=dest_y,
        dest_continent=wm.continent_of(dest_x, dest_y) if wm else 0,
        depart_year=world.year,
        arrive_year=world.year + years,
        waypoints=route_waypoints(route, origin.x, origin.y, dest_x, dest_y),
        target_faction_id=target_faction_id,
        target_settlement_id=target_settlement_id,
        payload=dict(payload or {}),
    )
    world.journeys[jid] = j
    return j


def _loss_chance(world: World, j: Journey) -> float:
    if j.mode != "SEA":
        return 0.0
    from simworld.ecology import is_coastal_trade_blocked

    p = 0.012
    origin = world.settlements.get(j.origin_settlement_id)
    if origin is not None and is_coastal_trade_blocked(world, origin):
        p *= 2.5  # kraken / sea-serpent waters
    if any("shipwrighting" in s.known_techs for s in world.faction_settlements(j.faction_id)):
        p *= 0.6
    if world.pirate_havens:
        from simworld.corsairs import get_pirate_sea_risk_bonus

        p += get_pirate_sea_risk_bonus(world, j.origin_x, j.origin_y)
    return p


def _resolve_exploration(world: World, j: Journey, rng: random.Random, emit: EmitFn) -> None:
    wm = world.world_map
    fac = world.factions.get(j.faction_id)
    cont = wm.continent_by_id(j.dest_continent) if wm else None
    if fac is None or not fac.alive or cont is None:
        return
    if cont.id not in fac.known_continents:
        fac.known_continents.append(cont.id)
    emit(
        "CONTINENT_DISCOVERED",
        7,
        f"DISCOVERY: ships of {fac.name} reached {cont.name}, a land beyond the sea.",
        [fac.ruler_id] if fac.ruler_id is not None else [],
        j.origin_settlement_id,
    )
    meet_neighbours(world, fac.id, j.dest_x, j.dest_y, emit, f" on the shores of {cont.name}")


def meet_neighbours(world: World, fid: int, x: float, y: float, emit: EmitFn, via: str = "") -> None:
    """First contact with the (up to two) other realms nearest a landing site, within 45 tiles, same continent."""
    wm = world.world_map
    if wm is None:
        return
    cid = wm.continent_of(x, y)
    best: dict[int, float] = {}
    for s in world.settlements.values():
        if not s.alive or s.faction_id == fid or wm.continent_of(s.x, s.y) != cid:
            continue
        d = math.hypot(s.x - x, s.y - y)
        if d <= 45.0 and d < best.get(s.faction_id, 1e9):
            best[s.faction_id] = d
    for other, _ in sorted(best.items(), key=lambda kv: (kv[1], kv[0]))[:2]:
        establish_contact(world, fid, other, emit, via=via)


def update_maritime(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    handlers: dict[str, JourneyHandler] | None = None,
) -> None:
    """Advance every journey one year, resolve arrivals/losses, and (every 5y) launch exploration."""
    handlers = handlers or {}
    for jid in sorted(world.journeys):
        j = world.journeys[jid]
        if j.status != "ACTIVE":
            del world.journeys[jid]
            continue
        p = _loss_chance(world, j)
        if p > 0.0 and rng.random() < p:
            j.status = "LOST"
            fac = world.factions.get(j.faction_id)
            name = fac.name if fac else "a realm"
            emit(
                LOST_EVENT.get(j.kind, "EXPEDITION_LOST_AT_SEA"),
                5,
                f"LOST AT SEA: a {j.kind.lower()} party of {name} never reached its destination.",
                [fac.ruler_id] if fac and fac.ruler_id is not None else [],
                j.origin_settlement_id,
            )
            handler = handlers.get(j.kind + ":LOST")
            if handler is not None:
                handler(world, j, rng, emit)
            del world.journeys[jid]
        elif world.year >= j.arrive_year:
            j.status = "ARRIVED"
            if j.kind == "EXPLORERS":
                _resolve_exploration(world, j, rng, emit)
            else:
                handler = handlers.get(j.kind)
                if handler is not None:
                    handler(world, j, rng, emit)
            del world.journeys[jid]

    if world.year % 5 == 0:
        _launch_explorers(world, rng, emit)
        _update_thalassocracy(world, emit)


def _launch_explorers(world: World, rng: random.Random, emit: EmitFn) -> None:
    wm = world.world_map
    if wm is None or len(wm.continents) < 2:
        return
    homes_map = _homes(world)
    busy = {j.faction_id for j in world.journeys.values() if j.kind == "EXPLORERS"}
    for fac in sorted(world.living_factions(), key=lambda f: f.id):
        if fac.id in busy:
            continue
        reach = naval_reach(world, fac.id)
        if reach <= 0.0:
            continue
        homes = homes_map.get(fac.id, set())
        known = set(fac.known_continents) | homes
        best: tuple[float, int, int] | None = None
        for c in wm.continents:
            if c.id in known or c.is_islet:
                continue
            for h in sorted(homes):
                lane = wm.lane_between(h, c.id)
                if lane is not None and lane.distance <= reach and (best is None or lane.distance < best[0]):
                    best = (lane.distance, h, c.id)
        if best is None or rng.random() > 0.08 + 0.002 * reach:
            continue
        _, home_c, target_c = best
        lane = wm.lane_between(home_c, target_c)
        assert lane is not None
        port_here, port_there = (lane.port_a, lane.port_b) if lane.a == home_c else (lane.port_b, lane.port_a)
        origins = [s for s in _coastal_towns(world, fac.id) if wm.continent_of(s.x, s.y) == home_c]
        if not origins:
            continue
        origin = min(origins, key=lambda s: (math.hypot(s.x - port_here[0], s.y - port_here[1]), s.id))
        launch_journey(world, "EXPLORERS", origin, float(port_there[0]), float(port_there[1]))


def _update_thalassocracy(world: World, emit: EmitFn) -> None:
    reach = {f.id: naval_reach(world, f.id) for f in world.living_factions()}
    if not reach:
        return
    leader = max(sorted(reach), key=lambda fid: reach[fid])
    if reach[leader] >= THALASSOCRACY_REACH and world.thalassocracy_faction_id != leader:
        world.thalassocracy_faction_id = leader
        fac = world.factions[leader]
        emit(
            "THALASSOCRACY_RISES",
            6,
            f"{fac.name} commands the greatest fleets of the age, ruling the sea lanes as a thalassocracy.",
            [fac.ruler_id] if fac.ruler_id is not None else [],
            fac.capital_settlement_id,
        )


# ---------------------------------------------------------------------------
# Snapshot serialization
# ---------------------------------------------------------------------------

def serialize_active_journeys(world: World) -> list[dict[str, object]]:
    """Journeys in flight, with their waypoint polylines so the web can interpolate positions by year."""
    out: list[dict[str, object]] = []
    for j in sorted(world.journeys.values(), key=lambda x: x.id):
        if j.status != "ACTIVE":
            continue
        out.append(
            {
                "id": j.id,
                "kind": j.kind,
                "mode": j.mode,
                "factionId": j.faction_id,
                "departYear": j.depart_year,
                "arriveYear": j.arrive_year,
                "destContinent": j.dest_continent,
                "waypoints": [[round(x, 1), round(y, 1)] for x, y in j.waypoints],
                "proposal": j.payload.get("proposal"),
            }
        )
    return out


def serialize_faction_relations(world: World) -> list[dict[str, object]]:
    """Capital-to-capital diplomacy lines: every non-neutral pair, plus first contacts, pacts, embassies, embargoes."""
    out: list[dict[str, object]] = []
    for key in sorted(world.diplomacy):
        rel = world.diplomacy[key]
        interesting = (
            rel.status.value != "NEUTRAL" or rel.embargo or rel.trade_pact or rel.has_embassy or rel.first_contact_year is not None
        )
        if not interesting:
            continue
        fa, fb = world.factions.get(rel.faction_a), world.factions.get(rel.faction_b)
        if not fa or not fb or not fa.alive or not fb.alive:
            continue
        ca, cb = world.settlements.get(fa.capital_settlement_id), world.settlements.get(fb.capital_settlement_id)
        if not ca or not cb or not ca.alive or not cb.alive:
            continue
        out.append(
            {
                "a": fa.id,
                "b": fb.id,
                "status": rel.status.value,
                "score": round(rel.score, 1),
                "embargo": rel.embargo,
                "tradePact": rel.trade_pact,
                "embassy": rel.has_embassy,
                "x1": round(ca.x, 1),
                "y1": round(ca.y, 1),
                "x2": round(cb.x, 1),
                "y2": round(cb.y, 1),
            }
        )
    return out
