"""Pirates, Corsairs, Pirate Havens, Privateer Letters of Marque & Free Mercenary Companies.

Pure-Python, deterministic 5-year tick subsystem wiring into:
  - maritime.py & trade.py (sea-lane piracy, remote island Pirate Havens, Privateers, Pirate Republics)
  - warfare.py (wartime mercenary contracts, combat strength surge, bankruptcy betrayals & Mercenary Principalities)
  - ambitions.py (Named Corsair & Mercenary Captains with 36 Personality Traits, Complexes/Flaws & Ambitions)
"""

from __future__ import annotations

import math
import random
from typing import Callable

from simworld.models import (
    Biome,
    Character,
    Faction,
    FactionTier,
    MercenaryCompany,
    PirateHaven,
    Settlement,
    World,
)
from simworld.worldgen import clamp, create_region_for_tile

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]
SpawnCharFn = Callable[..., Character]
CreateFactionFn = Callable[..., Faction]

# ------------------------------------------------------------------
# 1. Deterministic Naming & Catalogs
# ------------------------------------------------------------------
_MERCENARY_TEMPLATES: tuple[tuple[str, str, str], ...] = (
    ("The Iron Vultures", "Coin Buys Steel, Nothing Else", "HOARD_WEALTH"),
    ("Golden Lances", "First to the Breach, First to the Spoils", "GRAND_CONQUEROR"),
    ("Ashborn Free Company", "No Crown Above Our Banner", "USURP_POWER"),
    ("Silver Halberds", "Oath Kept While the Purse Holds", "DYNASTIC_ARCHITECT"),
    ("Crimson Pikes", "Paid in Gold or Paid in Ash", "DRAGON_SLAYER"),
    ("Blacktide Reavers", "From Harbor to Hinterland", "RELIC_COLLECTOR"),
)

_HAVEN_NAMES: tuple[str, ...] = (
    "Cutthroat Cay",
    "Blackwater Atoll",
    "Skullreef Cove",
    "Saltfang Reach",
    "Siren's Anchorage",
    "Dreadshoal Key",
    "Galebreaker Isle",
    "Redtide Shoals",
    "Smuggler's Spire",
    "Barnacle Bastion",
)

_CAPTAIN_FIRST_NAMES: tuple[str, ...] = (
    "Vane", "Kaelen", "Maris", "Draven", "Sable", "Corvus", "Talia", "Roric",
    "Nyx", "Garrick", "Vesper", "Bram", "Isolde", "Caspian", "Mirella", "Torin",
    "Zara", "Jorik", "Calista", "Fenris",
)
_CAPTAIN_SURNAMES: tuple[str, ...] = (
    "Saltblade", "Redwake", "Ironhook", "Stormcrow", "Ashhand", "Blackfin",
    "Goldfang", "Wavecutter", "Grimward", "Crosswind", "Duskhelm", "Coinbreaker",
)
_CAPTAIN_RACES: tuple[str, ...] = ("Human", "Half-Elf", "Half-Orc", "Tiefling", "Dragonborn", "Dwarf", "Elf")
_CAPTAIN_SUBRACE_BY_RACE: dict[str, str] = {
    "Human": "human",
    "Half-Elf": "half_elf",
    "Half-Orc": "half_orc",
    "Tiefling": "tiefling",
    "Dragonborn": "dragonborn_brass",
    "Dwarf": "dwarf_hill",
    "Elf": "elf_high",
}


def _append_hist(lst: list[str], entry: str) -> None:
    lst.append(entry)
    if len(lst) > 6:
        del lst[:-6]


def _gen_captain_profile(rng: random.Random, *, is_pirate: bool) -> tuple[str, str, list[str], list[str], str]:
    name = f"{rng.choice(_CAPTAIN_FIRST_NAMES)} {rng.choice(_CAPTAIN_SURNAMES)}"
    race = rng.choice(_CAPTAIN_RACES)
    if is_pirate:
        t_pool = ("brave", "greedy", "deceitful", "ambitious", "wrathful", "impatient", "cynical", "gregarious", "eccentric", "callous")
        f_pool = ("RECKLESS", "HUBRIS", "BLOODLUST", "INFERIORITY_COMPLEX", "SUPERIORITY_COMPLEX")
        amb = rng.choice(("HOARD_WEALTH", "RELIC_COLLECTOR", "WORLD_EXPLORER", "GRAND_CONQUEROR", "USURP_POWER"))
    else:
        t_pool = ("brave", "greedy", "honest", "just", "deceitful", "ambitious", "stubborn", "wrathful", "diligent", "cynical", "callous", "patient")
        f_pool = ("HUBRIS", "BLOODLUST", "INFERIORITY_COMPLEX", "SUPERIORITY_COMPLEX", "HERO_COMPLEX", "RECKLESS")
        amb = rng.choice(("HOARD_WEALTH", "GRAND_CONQUEROR", "USURP_POWER", "DRAGON_SLAYER", "RELIC_COLLECTOR"))
    traits = list(rng.sample(t_pool, 3))
    # Prevent direct opposite pairs inside our quick pool
    opposites = {("honest", "deceitful"), ("brave", "craven"), ("patient", "impatient")}
    for a, b in opposites:
        if a in traits and b in traits:
            traits.remove(b)
    flaws = [rng.choice(f_pool)] if rng.random() < 0.72 else []
    if "honest" in traits and "HUBRIS" in flaws and rng.random() < 0.5:
        flaws = []
    return name, race, traits, flaws, amb


def initialize_mercenary_companies(world: World) -> None:
    """Deterministically seed 5 Free Mercenary Companies using an isolated sub-RNG (zero Year-0 RNG shift)."""
    if world.mercenary_companies:
        return
    sub_seed = ((world.seed * 0x517CC1B727220A95) ^ 0x94D049BB133111EB) & 0xFFFFFFFFFFFFFFFF
    rng = random.Random(sub_seed)
    living = sorted(world.living_settlements(), key=lambda s: s.id)

    for idx in range(5):
        cname, motto, default_amb = _MERCENARY_TEMPLATES[idx]
        cap_name, cap_race, traits, flaws, _ = _gen_captain_profile(rng, is_pirate=False)
        mid = world.allocate_mercenary_id()
        home_id = living[idx % len(living)].id if living else None
        rep = round(clamp(55.0 + (12.0 if "honest" in traits or "just" in traits else -8.0 if "deceitful" in traits else 0.0) + rng.uniform(-6, 6), 25.0, 85.0), 1)
        mc = MercenaryCompany(
            id=mid,
            name=cname,
            motto=motto,
            founded_year=1,
            home_settlement_id=home_id,
            captain_name=cap_name,
            captain_race=cap_race,
            captain_traits=traits,
            captain_flaws=flaws,
            captain_ambition=default_amb,
            strength=round(48.0 + rng.uniform(0.0, 22.0), 1),
            reputation=rep,
            treasury=round(100.0 + rng.uniform(0.0, 80.0), 1),
            status="IDLE",
            history=[f"Y1: Founded under Captain {cap_name} ({cap_race})"],
        )
        world.mercenary_companies[mid] = mc


# ------------------------------------------------------------------
# 2. External Combat & Maritime Risk Modifiers
# ------------------------------------------------------------------
def get_faction_mercenary_military_bonus(world: World, faction_id: int) -> float:
    """Return additive military strength bonus (+0.18..+0.30) from hired Free Mercenary Companies."""
    bonus = 0.0
    for mc in world.mercenary_companies.values():
        if mc.status == "HIRED" and mc.hired_by_faction_id == faction_id:
            bonus += clamp(0.18 + (mc.strength - 40.0) * 0.002, 0.16, 0.30)
    return min(0.45, bonus)


def get_faction_hired_mercenary_name(world: World, faction_id: int) -> str | None:
    for mc in world.mercenary_companies.values():
        if mc.status == "HIRED" and mc.hired_by_faction_id == faction_id:
            return mc.name
    return None


def _active_pirate_havens(world: World) -> list[PirateHaven]:
    hdict = world.pirate_havens
    if not hdict:
        return []
    cached: list[PirateHaven] | None = world.__dict__.get("_active_havens_list")
    seen: int = world.__dict__.get("_active_havens_len", -1)
    if cached is None or seen != len(hdict):
        live = [h for h in hdict.values() if h.status in ("ACTIVE", "PRIVATEER")]
        world.__dict__["_active_havens_list"] = live
        world.__dict__["_active_havens_len"] = len(hdict)
        return live
    live = [h for h in cached if h.status in ("ACTIVE", "PRIVATEER")]
    if len(live) != len(cached):
        world.__dict__["_active_havens_list"] = live
    return live


def get_pirate_sea_risk_bonus(world: World, x: float, y: float) -> float:
    """Bounded extra sea-journey loss risk (0.0..0.04) when active Pirate Havens patrol nearby waters."""
    active = _active_pirate_havens(world)
    if not active:
        return 0.0
    risk = 0.0
    for h in active:
        dx = h.x - x
        dy = h.y - y
        if dx * dx + dy * dy <= 676.0:
            risk += 0.015 + 0.012 * (h.fleet_strength / 100.0)
    if risk > 0.0 and world.great_wonders:
        from simworld.wonders import get_wonder_pirate_reduction

        risk *= 1.0 - get_wonder_pirate_reduction(world, x, y)
    if risk > 0.0 and world.multilateral_treaties:
        from simworld.councils import get_maritime_league_pirate_reduction

        risk *= 1.0 - get_maritime_league_pirate_reduction(world)
    return min(0.04, risk)


# ------------------------------------------------------------------
# 3. Pirate Havens, Corsair Raids, Privateers & Pirate Republics
# ------------------------------------------------------------------
def _get_coastal_land_tiles(world: World) -> list[tuple[int, int]]:
    """Memoize coastal land tile coordinates once per WorldMap for O(1) pirate haven placement."""
    wm = world.world_map
    if wm is None:
        return []
    cached: list[tuple[int, int]] | None = wm.__dict__.get("_coastal_land_tiles")
    if cached is not None:
        return cached
    out: list[tuple[int, int]] = []
    w, h = wm.width, wm.height
    tiles = wm.tiles
    step = 2 if w >= 100 else 1
    for y in range(2, h - 2, step):
        row = y * w
        for x in range(2, w - 2, step):
            tile = tiles[row + x]
            if tile.biome in (Biome.OCEAN, Biome.CORRUPTED_WASTELAND, Biome.UNDERGROUND):
                continue
            if (
                tiles[row + x - 1].biome == Biome.OCEAN
                or tiles[row + x + 1].biome == Biome.OCEAN
                or tiles[(y - 1) * w + x].biome == Biome.OCEAN
                or tiles[(y + 1) * w + x].biome == Biome.OCEAN
            ):
                out.append((x, y))
    wm.__dict__["_coastal_land_tiles"] = out
    return out


def _find_remote_coastal_tile(world: World, rng: random.Random) -> tuple[float, float] | None:
    coastal = _get_coastal_land_tiles(world)
    if not coastal:
        return None
    living = world.living_settlements()
    existing_havens = [h for h in world.pirate_havens.values() if h.status in ("ACTIVE", "PRIVATEER")]
    # Sample up to 36 coastal tiles in O(1) instead of scanning the full map every 5 years
    n = len(coastal)
    sample_count = min(36, n)
    for _ in range(sample_count):
        tx, ty = coastal[rng.randrange(n)]
        if any((tx - s.x) ** 2 + (ty - s.y) ** 2 < 49.0 for s in living):
            continue
        if any((tx - h.x) ** 2 + (ty - h.y) ** 2 < 100.0 for h in existing_havens):
            continue
        return float(tx), float(ty)
    return None


def _step_pirate_havens(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    spawn_char_fn: SpawnCharFn | None,
    create_faction_fn: CreateFactionFn | None,
    max_active_settlements: int,
) -> None:
    sea_routes = [
        tr for tr in world.trade_routes.values()
        if tr.status == "ACTIVE" and tr.route_mode == "SEA"
    ]
    active_havens = [h for h in world.pirate_havens.values() if h.status in ("ACTIVE", "PRIVATEER")]

    # 1. Spawn a new Pirate Haven on a remote coastal/island tile when sea trade thrives
    if len(active_havens) < 4 and (len(sea_routes) >= 2 or world.year >= 30) and rng.random() < (0.14 if sea_routes else 0.04):
        loc = _find_remote_coastal_tile(world, rng)
        if loc is not None:
            used_names = {h.name for h in world.pirate_havens.values()}
            h_name = next((n for n in rng.sample(_HAVEN_NAMES, len(_HAVEN_NAMES)) if n not in used_names), None)
            if h_name is None:
                h_name = f"Corsair Reach #{world.next_pirate_haven_id}"
            cap_name, cap_race, traits, flaws, amb = _gen_captain_profile(rng, is_pirate=True)
            hid = world.allocate_pirate_haven_id()
            haven = PirateHaven(
                id=hid,
                name=h_name,
                x=loc[0],
                y=loc[1],
                founded_year=world.year,
                captain_name=cap_name,
                captain_race=cap_race,
                captain_traits=traits,
                captain_flaws=flaws,
                captain_ambition=amb,
                fleet_strength=round(38.0 + rng.uniform(0.0, 22.0), 1),
                status="ACTIVE",
                history=[f"Y{world.year}: Founded by Corsair Captain {cap_name} ({cap_race})"],
            )
            world.pirate_havens[hid] = haven
            active_havens.append(haven)
            emit(
                "PIRATE_HAVEN_FOUNDED",
                5,
                f"PIRATE HAVEN: Corsair Captain {cap_name} ({cap_race}) established {h_name} at ({int(loc[0])}, {int(loc[1])}), "
                f"threatening nearby sea trade lanes!",
                [],
                None,
            )

    if not active_havens:
        return

    active_wars = [w for w in world.wars.values() if w.active]
    living = world.living_settlements()

    for h in list(active_havens):
        # Expire old Letter of Marque
        if h.status == "PRIVATEER" and (world.year >= h.sponsor_until_year or h.sponsor_faction_id not in world.factions or not world.factions[h.sponsor_faction_id].alive):
            h.sponsor_faction_id = None
            h.sponsor_until_year = 0
            h.status = "ACTIVE"

        # 2. Privateer Letter of Marque commissioning during wars
        if h.status == "ACTIVE" and active_wars and rng.random() < 0.14:
            war = rng.choice(active_wars)
            sponsor_id = rng.choice((war.attacker_faction_id, war.defender_faction_id))
            sponsor = world.factions.get(sponsor_id)
            if sponsor and sponsor.alive and not sponsor.is_planar:
                allow_marque = True
                violated_league = False
                if world.multilateral_treaties:
                    from simworld.councils import is_faction_bound_by_maritime_league, record_treaty_violation

                    if is_faction_bound_by_maritime_league(world, sponsor.id):
                        sp_ruler = world.characters.get(sponsor.ruler_id) if sponsor.ruler_id else None
                        sp_tr = set(sp_ruler.personality_traits) if (sp_ruler and sp_ruler.alive) else set()
                        if "deceitful" in sp_tr or "greedy" in sp_tr:
                            violated_league = True
                        else:
                            allow_marque = False
                if allow_marque:
                    h.status = "PRIVATEER"
                    h.sponsor_faction_id = sponsor.id
                    h.sponsor_until_year = world.year + rng.randint(15, 25)
                    h.plunder = round(h.plunder + 35.0, 1)
                    _append_hist(h.history, f"Y{world.year}: Commissioned as Privateer by {sponsor.name}")
                    emit(
                        "PRIVATEER_COMMISSIONED",
                        5,
                        f"LETTER OF MARQUE: {sponsor.name} commissioned Corsair Captain {h.captain_name} of {h.name} "
                        f"as licensed Privateers to raid enemy sea commerce!",
                        [sponsor.ruler_id] if sponsor.ruler_id else [],
                        sponsor.capital_settlement_id,
                    )
                    if violated_league:
                        record_treaty_violation(
                            world,
                            sponsor.id,
                            "MARITIME_LEAGUE",
                            f"secretly issuing a Privateer Letter of Marque to {h.name}",
                            emit,
                        )

        # 3. Sea-Route Piracy & Coastal Port Raids
        if sea_routes and rng.random() < 0.24:
            valid_routes = []
            for tr in sea_routes:
                exp = world.settlements.get(tr.exporter_settlement_id)
                imp = world.settlements.get(tr.importer_settlement_id)
                if not exp or not imp:
                    continue
                if h.status == "PRIVATEER" and h.sponsor_faction_id in (exp.faction_id, imp.faction_id):
                    continue  # Never raid their Letter of Marque sponsor!
                valid_routes.append((tr, exp, imp))
            if valid_routes:
                tr, exp, imp = rng.choice(valid_routes)
                loot = round(rng.uniform(22.0, 58.0) * (h.fleet_strength / 50.0), 1)
                h.plunder = round(h.plunder + loot, 1)
                h.raids_conducted += 1
                h.fleet_strength = round(min(100.0, h.fleet_strength + 3.5), 1)
                world.pirate_raids_total += 1
                imp.pirate_raid_until = world.year + 10
                imp.trade_unrest = round(min(100.0, imp.trade_unrest + 8.0), 1)
                # Strong fleets can sever the sea route entirely!
                severed = False
                if h.fleet_strength >= 55.0 and rng.random() < 0.40:
                    from simworld.trade import disrupt_trade_route

                    disrupt_trade_route(world, tr, f"Corsair raids from {h.name}", rng.randint(8, 14), rng, emit)
                    severed = True
                role_lbl = "Privateer" if h.status == "PRIVATEER" else "Corsair"
                _append_hist(h.history, f"Y{world.year}: Raided {exp.name}-{imp.name} sea route (+{int(loot)} plunder)")
                emit(
                    "PIRATE_RAID",
                    5 if severed else 4,
                    f"{role_lbl.upper()} RAID: Captain {h.captain_name} of {h.name} plundered {tr.commodity_label} "
                    f"convoys sailing between {exp.name} and {imp.name} ({int(loot)} bullion seized)!",
                    [imp.ruler_id] if imp.ruler_id else [],
                    imp.id,
                )

        # 4. Pirate Republic Evolution (unchecked wealthy haven becomes a real Free Port Settlement + Faction!)
        age = world.year - h.founded_year
        if (
            h.status in ("ACTIVE", "PRIVATEER")
            and age >= 45
            and h.plunder >= 180.0
            and len(living) < max_active_settlements
            and world.world_map is not None
            and spawn_char_fn is not None
            and create_faction_fn is not None
            and rng.random() < 0.22
        ):
            tile = world.world_map.tile_at(int(round(h.x)), int(round(h.y)))
            used_rnames = {r.name for r in world.regions.values()}
            reg = create_region_for_tile(world, tile, rng, used_rnames)
            reg.name = h.name
            reg.discovered = True
            sid = world.allocate_settlement_id()
            sub_id = _CAPTAIN_SUBRACE_BY_RACE.get(h.captain_race, "human")
            house = h.captain_name.split()[-1]
            cap_char = spawn_char_fn(
                world,
                house=house,
                subrace_id=sub_id,
                age=rng.randint(28, 42),
                parent_id=None,
                settlement_id=sid,
                role="FOUNDER",
                rng=rng,
            )
            cap_char.name = h.captain_name.split()[0]
            cap_char.epithet = "the Pirate Sovereign"
            cap_char.level = max(cap_char.level, 8)
            from simworld.abilities import ensure_subclass

            ensure_subclass(world, cap_char)
            st = Settlement(
                id=sid,
                name=h.name,
                population=rng.randint(260, 480),
                food=420.0,
                x=h.x,
                y=h.y,
                tech_level=round(clamp(4.0 + h.fleet_strength * 0.03, 3.5, 7.5), 2),
                ruler_id=cap_char.id,
                is_danger_zone=tile.is_danger_zone,
                biome=Biome.COASTAL,
                region_id=reg.id,
                founded_year=world.year,
                race=h.captain_race,
                subrace_id=sub_id,
                fortification=0.45,
                is_pirate_republic=True,
            )
            reg.settled_by = sid
            world.settlements[sid] = st
            fac = create_faction_fn(world, st, cap_char, rng)
            fac.name = f"Free Republic of {h.name}"
            fac.ideology = "Corsair Republic"
            st.faction_id = fac.id
            h.status = "PIRATE_REPUBLIC"
            h.resolved_year = world.year
            h.republic_settlement_id = sid
            _append_hist(h.history, f"Y{world.year}: Proclaimed Free Republic of {h.name}!")
            emit(
                "PIRATE_REPUBLIC_FOUNDED",
                8,
                f"PIRATE REPUBLIC RISES: Growing too rich and mighty to remain a shadow cove, Captain {h.captain_name} "
                f"proclaimed the independent Free Republic of {h.name} (Pop {st.population})!",
                [cap_char.id],
                sid,
            )
            continue

        # 5. Naval Anti-Pirate Purge by strong coastal realms
        coastal_powers = [
            s for s in living
            if s.biome == Biome.COASTAL
            and s.tech_level >= 3.5
            and s.population >= 220
            and (h.status != "PRIVATEER" or s.faction_id != h.sponsor_faction_id)
        ]
        if coastal_powers and age >= 15 and rng.random() < 0.085:
            hunter = max(coastal_powers, key=lambda s: s.tech_level + s.population / 600.0)
            hunter_fac = world.factions.get(hunter.faction_id)
            win_prob = clamp(0.42 + (hunter.tech_level * 6.0 - h.fleet_strength * 0.5) * 0.012, 0.25, 0.78)
            if rng.random() < win_prob:
                h.status = "PURGED"
                h.resolved_year = world.year
                h.sponsor_faction_id = None
                hunter.food = min(max(500.0, hunter.population * 4.0), hunter.food + h.plunder * 0.8)
                hunter_name = hunter_fac.name if hunter_fac else hunter.name
                _append_hist(h.history, f"Y{world.year}: Purged by naval expedition from {hunter_name}")
                emit(
                    "PIRATE_HAVEN_PURGED",
                    6,
                    f"NAVAL PURGE: Warships from {hunter.name} ({hunter_name}) stormed {h.name}, scattering "
                    f"Captain {h.captain_name}'s fleet and seizing {int(h.plunder)} in stolen treasure!",
                    [hunter.ruler_id] if hunter.ruler_id else [],
                    hunter.id,
                )


# ------------------------------------------------------------------
# 4. Free Mercenary Companies: Hiring, Betrayal & Principalities
# ------------------------------------------------------------------
def _company_loyalty_score(mc: MercenaryCompany) -> float:
    score = mc.reputation / 100.0
    tset = set(mc.captain_traits)
    fset = set(mc.captain_flaws)
    if "honest" in tset:
        score += 0.25
    if "just" in tset:
        score += 0.20
    if "stubborn" in tset:
        score += 0.10
    if "greedy" in tset:
        score -= 0.22
    if "deceitful" in tset:
        score -= 0.25
    if "ambitious" in tset:
        score -= 0.14
    if "arbitrary" in tset:
        score -= 0.12
    if mc.captain_ambition == "USURP_POWER":
        score -= 0.20
    if "INFERIORITY_COMPLEX" in fset or "SUPERIORITY_COMPLEX" in fset:
        score -= 0.10
    return clamp(score, 0.05, 0.98)


def _step_mercenary_companies(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    spawn_char_fn: SpawnCharFn | None,
    create_faction_fn: CreateFactionFn | None,
) -> None:
    initialize_mercenary_companies(world)
    active_wars = [w for w in world.wars.values() if w.active]
    war_by_id = {w.id: w for w in active_wars}

    for mc in sorted(world.mercenary_companies.values(), key=lambda x: x.id):
        if mc.status in ("DISBANDED", "PRINCIPALITY"):
            continue

        # 1. Release contract when war concludes or term expires
        if mc.status == "HIRED":
            emp = world.factions.get(mc.hired_by_faction_id) if mc.hired_by_faction_id else None
            war_still_active = mc.hired_war_id in war_by_id
            if emp is None or not emp.alive or (not war_still_active and world.year >= mc.contract_until_year):
                mc.status = "IDLE"
                mc.hired_by_faction_id = None
                mc.hired_war_id = None
                mc.contract_until_year = 0
                mc.reputation = round(min(100.0, mc.reputation + 3.0), 1)
                mc.strength = round(min(100.0, mc.strength + 2.0), 1)
                continue

            # 2. Bankruptcy / Unpaid-Wage Betrayal Check!
            emp_towns = world.faction_settlements(emp.id)
            distressed = False
            if emp_towns:
                avg_food_ratio = sum(s.food / max(1, s.population) for s in emp_towns) / len(emp_towns)
                max_unrest = max(s.trade_unrest for s in emp_towns)
                any_shock = any(s.trade_shock_years > 0 for s in emp_towns)
                distressed = avg_food_ratio < 0.78 or max_unrest >= 35.0 or any_shock
            if distressed and world.great_wonders:
                from simworld.wonders import has_faction_bankruptcy_shield

                if has_faction_bankruptcy_shield(world, emp.id):
                    distressed = False
            loyalty = _company_loyalty_score(mc)
            betray_chance = (0.34 if distressed else 0.04) * (1.0 - loyalty)
            if distressed and rng.random() < betray_chance:
                mc.betrayals_count += 1
                world.mercenary_betrayals_total += 1
                mc.reputation = round(max(5.0, mc.reputation - 20.0), 1)
                war = war_by_id.get(mc.hired_war_id) if mc.hired_war_id else None

                # Escalation A: Mercenary Principality Takeover (seize weakened city!)
                can_seize = (
                    len(emp_towns) >= 2
                    and spawn_char_fn is not None
                    and create_faction_fn is not None
                    and (mc.captain_ambition in ("USURP_POWER", "GRAND_CONQUEROR") or "ambitious" in mc.captain_traits)
                    and rng.random() < 0.32
                )
                if can_seize:
                    target_city = min(emp_towns, key=lambda s: (s.fortification, s.population))
                    sub_id = _CAPTAIN_SUBRACE_BY_RACE.get(mc.captain_race, "human")
                    house = mc.captain_name.split()[-1]
                    cap_char = spawn_char_fn(
                        world,
                        house=house,
                        subrace_id=sub_id,
                        age=rng.randint(30, 44),
                        parent_id=None,
                        settlement_id=target_city.id,
                        role="RULER",
                        rng=rng,
                    )
                    cap_char.name = mc.captain_name.split()[0]
                    cap_char.epithet = "the Sell-Sword Prince"
                    cap_char.level = max(cap_char.level, 9)
                    from simworld.abilities import ensure_subclass

                    ensure_subclass(world, cap_char)
                    old_ruler = world.characters.get(target_city.ruler_id) if target_city.ruler_id else None
                    if old_ruler and old_ruler.alive:
                        old_ruler.role = "HEIR"
                    target_city.ruler_id = cap_char.id
                    target_city.is_mercenary_principality = True
                    new_fac = create_faction_fn(world, target_city, cap_char, rng)
                    new_fac.name = f"Principality of {mc.name}"
                    new_fac.ideology = "Mercenary Stratocracy"
                    target_city.faction_id = new_fac.id
                    mc.status = "PRINCIPALITY"
                    mc.principality_faction_id = new_fac.id
                    mc.hired_by_faction_id = None
                    mc.hired_war_id = None
                    _append_hist(mc.history, f"Y{world.year}: Seized {target_city.name} from bankrupt {emp.name}!")
                    emit(
                        "MERCENARY_CITY_SEIZED",
                        8,
                        f"MERCENARY PRINCIPALITY: Unpaid by struggling {emp.name}, Captain {mc.captain_name} of {mc.name} "
                        f"seized {target_city.name} outright and proclaimed the independent Principality of {mc.name}!",
                        [cap_char.id],
                        target_city.id,
                    )
                    continue

                # Escalation B: Mid-War Defection to the Enemy!
                if war is not None and rng.random() < 0.55:
                    enemy_id = war.defender_faction_id if war.attacker_faction_id == emp.id else war.attacker_faction_id
                    enemy_fac = world.factions.get(enemy_id)
                    if enemy_fac and enemy_fac.alive and not enemy_fac.is_planar:
                        mc.hired_by_faction_id = enemy_fac.id
                        mc.contract_until_year = world.year + 10
                        _append_hist(mc.history, f"Y{world.year}: Defected from {emp.name} to {enemy_fac.name} mid-war!")
                        emit(
                            "MERCENARY_BETRAYAL",
                            7,
                            f"MERCENARY DEFECTION: When {emp.name} faltered on wages, Captain {mc.captain_name} of {mc.name} "
                            f"switched sides mid-war to fight for {enemy_fac.name}!",
                            [emp.ruler_id] if emp.ruler_id else [],
                            emp.capital_settlement_id,
                        )
                        continue

                # Escalation C: Wage-Revolt Sack of employer's town & walkout
                if emp_towns:
                    victim = min(emp_towns, key=lambda s: s.fortification)
                    victim.food = max(25.0, victim.food * 0.72)
                    victim.fortification = round(max(0.0, victim.fortification - 0.10), 3)
                    victim.trade_unrest = round(min(100.0, victim.trade_unrest + 18.0), 1)
                    mc.treasury = round(mc.treasury + 85.0, 1)
                    mc.status = "IDLE"
                    mc.hired_by_faction_id = None
                    mc.hired_war_id = None
                    _append_hist(mc.history, f"Y{world.year}: Sacked {victim.name} over unpaid wages from {emp.name}")
                    emit(
                        "MERCENARY_BETRAYAL",
                        7,
                        f"WAGE REVOLT: Furious over unpaid contracts from {emp.name}, {mc.name} under Captain {mc.captain_name} "
                        f"plundered {victim.name} and marched off the battlefield!",
                        [victim.ruler_id] if victim.ruler_id else [],
                        victim.id,
                    )
                continue

        # 3. Hire IDLE Mercenary Company during active wars
        if mc.status == "IDLE" and active_wars and rng.random() < 0.28:
            war = rng.choice(active_wars)
            hirer_id = rng.choice((war.attacker_faction_id, war.defender_faction_id))
            hirer = world.factions.get(hirer_id)
            if hirer and hirer.alive and not hirer.is_planar:
                # Avoid hiring a company already hired by this faction
                if get_faction_hired_mercenary_name(world, hirer.id) is None:
                    mc.status = "HIRED"
                    mc.hired_by_faction_id = hirer.id
                    mc.hired_war_id = war.id
                    mc.contract_until_year = world.year + rng.randint(10, 15)
                    mc.wars_fought += 1
                    mc.treasury = round(mc.treasury + 65.0, 1)
                    _append_hist(mc.history, f"Y{world.year}: Hired by {hirer.name} in War #{war.id}")
                    emit(
                        "MERCENARY_HIRED",
                        4,
                        f"FREE COMPANY HIRED: {hirer.name} contracted {mc.name} under Captain {mc.captain_name} "
                        f"(Strength {int(mc.strength)}, Rep {int(mc.reputation)}) to bolster their war effort!",
                        [hirer.ruler_id] if hirer.ruler_id else [],
                        hirer.capital_settlement_id,
                    )
                    continue

        # 4. Periodic Captain Succession (~every 45y on average so captains feel mortal & dynamic)
        if rng.random() < 0.11:
            new_name, new_race, new_traits, new_flaws, new_amb = _gen_captain_profile(rng, is_pirate=False)
            mc.captain_name = new_name
            mc.captain_race = new_race
            mc.captain_traits = new_traits
            mc.captain_flaws = new_flaws
            mc.captain_ambition = new_amb
            _append_hist(mc.history, f"Y{world.year}: Captain {new_name} ({new_race}) assumed command")


def update_pirates_and_mercenaries_5y(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    spawn_char_fn: SpawnCharFn | None = None,
    create_faction_fn: CreateFactionFn | None = None,
    max_active_settlements: int = 20,
) -> None:
    """5-year bounded tick for Pirate Havens, Privateers, Pirate Republics & Free Mercenary Companies."""
    if world.year % 5 != 0:
        return
    initialize_mercenary_companies(world)
    _step_pirate_havens(world, rng, emit, spawn_char_fn, create_faction_fn, max_active_settlements)
    _step_mercenary_companies(world, rng, emit, spawn_char_fn, create_faction_fn)
