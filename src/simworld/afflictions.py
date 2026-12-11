"""Supernatural Afflictions: Vampirism (Secret Masquerade & Night Courts), Lycanthropy (Alpha Packs) & Witch Hunters.

Pure-Python, deterministic 5-year tick subsystem wiring into:
  - engine.py (Vampire ageless immortality, 5-year tick, settlement snapshot telemetry)
  - warfare.py (+16% Night Court levy bonus, +22% Lycanthrope commander ferocity)
  - quests.py & adventurers.py (HUNT_VAMPIRE_COVEN & HUNT_LYCAN_ALPHA quests)
  - ambitions.py & nobility (turning ambitious/immortality-seeking nobles, embracing consorts/heirs into bloodlines)
"""

from __future__ import annotations

import math
import random
from typing import Callable

from simworld.diplomacy import get_or_create_relation
from simworld.models import (
    Biome,
    Character,
    HunterOrder,
    LycanPack,
    Settlement,
    VampireCoven,
    World,
)
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]
KillCharFn = Callable[[Character, str], None]

MAX_ACTIVE_COVENS = 3
MAX_ACTIVE_PACKS = 3
MAX_ACTIVE_HUNTER_ORDERS = 2

_COVEN_NAMES: tuple[str, ...] = (
    "Court of the Crimson Chalice",
    "Order of the Velvet Fang",
    "Sanguine Nocturne",
    "Coven of the Pale Rose",
    "House of the Undying Dusk",
    "Scarlet Masquerade",
    "Gilded Shroud Coven",
    "Nocturnal Aristocracy",
)

_PACK_PREFIXES: dict[str, tuple[str, ...]] = {
    "Werewolf": ("Bloodmoon", "Ironfang", "Silverclaw", "Ashpelt", "Dreadhowl", "Thornback"),
    "Werebear": ("Frostmaw", "Glacierclaw", "Stonehide", "Winterfang", "Tundrabane"),
    "Weretiger": ("Sunstalker", "Amberfang", "Duskstripe", "Savannaclaw", "Gildedmane"),
}

_ALPHA_NAMES: tuple[str, ...] = (
    "Fenrir", "Skoll", "Varg", "Kael", "Ulfrik", "Sora", "Bryn", "Ragnar",
    "Morg", "Talia", "Grom", "Lyra", "Bane", "Korin", "Sable", "Drak",
)

_HUNTER_ORDER_TEMPLATES: tuple[tuple[str, str], ...] = (
    ("Order of the Silver Stake", "Inquisitor Vaelen"),
    ("Dawnward Inquisitors", "Grandmaster Isolde"),
    ("Moonbane Watch", "Warden Garrick"),
    ("Lantern of the Sun-Cross", "Marshal Cassian"),
)


def _append_hist(lst: list[str], entry: str) -> None:
    lst.append(entry)
    if len(lst) > 8:
        del lst[:-8]


def variant_for_biome(biome: Biome) -> str:
    if biome == Biome.TUNDRA:
        return "Werebear"
    if biome in (Biome.PLAINS, Biome.COASTAL):
        return "Weretiger"
    return "Werewolf"


# ------------------------------------------------------------------
# 1. Fast O(1) Cache Layer
# ------------------------------------------------------------------
def invalidate_afflictions_cache(world: World) -> None:
    world.__dict__["_afflictions_cache_dirty"] = True


def _ensure_cache(world: World) -> dict[str, object]:
    d = world.__dict__
    if not d.get("_afflictions_cache_dirty", True) and "_afflictions_cache" in d:
        return d["_afflictions_cache"]  # type: ignore[return-value]

    active_covens: list[VampireCoven] = []
    night_court_fids: set[int] = set()
    active_packs: list[LycanPack] = []
    active_hunters: list[HunterOrder] = []
    hunter_by_sid: dict[int, str] = {}

    for cv in world.vampire_covens.values():
        if cv.status in ("HIDDEN", "NIGHT_COURT"):
            active_covens.append(cv)
            if cv.status == "NIGHT_COURT":
                st = world.settlements.get(cv.settlement_id)
                if st and st.alive:
                    night_court_fids.add(st.faction_id)

    for pk in world.lycan_packs.values():
        if pk.status in ("ROAMING", "HOLD_RULED"):
            active_packs.append(pk)

    for ho in world.hunter_orders.values():
        if ho.active:
            active_hunters.append(ho)
            hunter_by_sid[ho.headquarters_settlement_id] = ho.name

    cache: dict[str, object] = {
        "active_covens": active_covens,
        "night_court_fids": night_court_fids,
        "active_packs": active_packs,
        "active_hunters": active_hunters,
        "hunter_by_sid": hunter_by_sid,
    }
    d["_afflictions_cache"] = cache
    d["_afflictions_cache_dirty"] = False
    return cache


def get_faction_affliction_military_bonus(world: World, faction_id: int) -> float:
    """Return bounded combat strength bonus from an exposed Night Court (+16%) or Lycanthrope commander (+22%)."""
    if not world.vampire_covens and not world.lycan_packs and world.lycans_cursed_total == 0:
        return 0.0
    bonus = 0.0
    cache = _ensure_cache(world)
    if faction_id in cache["night_court_fids"]:  # type: ignore[operator]
        bonus += 0.16
    fac = world.factions.get(faction_id)
    if fac and fac.ruler_id:
        ruler = world.characters.get(fac.ruler_id)
        if ruler and ruler.alive and ruler.affliction == "LYCANTHROPE":
            bonus += 0.22
    return min(0.28, bonus)


def get_settlement_affliction_snapshot_fields(
    world: World,
    s: Settlement,
    ruler: Character | None,
) -> tuple[bool, bool, bool, str | None, str | None, bool]:
    """Return (is_night_court, lycan_outbreak, is_lycan_hold, hunter_order_name, ruler_affliction, ruler_affliction_hidden)."""
    hunter_name: str | None = None
    if world.hunter_orders:
        hbs: dict[int, str] = _ensure_cache(world)["hunter_by_sid"]  # type: ignore[assignment]
        hunter_name = hbs.get(s.id)
    r_aff = ruler.affliction if (ruler and ruler.alive) else None
    r_hid = bool(ruler.affliction_hidden) if (ruler and ruler.alive and r_aff) else False
    return (
        bool(s.is_night_court),
        bool(s.lycan_outbreak_until >= world.year and s.lycan_outbreak_until > 0),
        bool(s.is_lycan_hold),
        hunter_name,
        r_aff,
        r_hid,
    )


# ------------------------------------------------------------------
# 2. Core Turning, Night Court, Pack & Cure Primitives
# ------------------------------------------------------------------
def turn_character_vampire(
    world: World,
    char: Character,
    s: Settlement,
    rng: random.Random,
    emit: EmitFn | None = None,
    *,
    sire_name: str | None = None,
    coven: VampireCoven | None = None,
) -> VampireCoven | None:
    """Turn a mortal noble/ruler into an ageless Vampire, founding a HIDDEN Coven or joining their Sire's Coven."""
    if not char.alive or char.is_lich or char.is_chosen or char.affliction is not None:
        return None

    char.affliction = "VAMPIRE"
    char.affliction_variant = "Crimson Aristocrat"
    char.affliction_year = world.year
    char.affliction_sire_name = sire_name or "Ancient Nocturnal Bloodline"
    char.affliction_hidden = True
    world.vampires_turned_total += 1

    if char.level < 12:
        char.level = max(char.level, 5)
        from simworld.abilities import ensure_subclass

        ensure_subclass(world, char)

    if coven is not None:
        char.coven_id = coven.id
        char.affliction_hidden = coven.status == "HIDDEN"
        if char.id not in coven.member_ids:
            coven.member_ids.append(char.id)
            coven.member_names.append(f"{char.name} of House {char.house}")
            if len(coven.member_names) > 8:
                del coven.member_names[:-8]
        coven.power = round(min(100.0, coven.power + 8.0), 1)
        _append_hist(coven.history, f"Y{world.year}: {sire_name or coven.lord_name} embraced {char.name} into the bloodline")
        invalidate_afflictions_cache(world)
        if emit is not None:
            emit(
                "VAMPIRE_EMBRACED",
                5,
                f"DARK EMBRACE: {sire_name or coven.lord_name} secretly bestowed the Crimson Kiss upon "
                f"{char.name} of House {char.house} in {s.name}, strengthening the {coven.name}.",
                [char.id],
                s.id,
            )
        return coven

    cid = world.allocate_coven_id()
    used = {cv.name for cv in world.vampire_covens.values()}
    avail = [nm for nm in _COVEN_NAMES if nm not in used]
    cname = rng.choice(avail) if avail else f"Crimson Coven of {char.house}"
    new_coven = VampireCoven(
        id=cid,
        name=cname,
        bloodline_house=char.house,
        lord_character_id=char.id,
        lord_name=f"{char.name} of House {char.house}",
        settlement_id=s.id,
        settlement_name=s.name,
        x=s.x,
        y=s.y,
        founded_year=world.year,
        masquerade_suspicion=14.0,
        power=42.0,
        member_ids=[char.id],
        member_names=[f"{char.name} of House {char.house}"],
        status="HIDDEN",
        history=[f"Y{world.year}: {char.name} of House {char.house} secretly turned in {s.name}"],
    )
    char.coven_id = cid
    world.vampire_covens[cid] = new_coven
    invalidate_afflictions_cache(world)

    if emit is not None:
        emit(
            "VAMPIRE_TURNED",
            6,
            f"WHISPERS IN THE SHADOWS: Seeking timeless dominion, {char.name} of House {char.house} in {s.name} "
            f"drank of forbidden blood, secretly founding the {cname}.",
            [char.id],
            s.id,
        )
    return new_coven


def proclaim_night_court(
    world: World,
    coven: VampireCoven,
    reason: str,
    emit: EmitFn | None = None,
    *,
    exposed_by_hunters: bool = False,
) -> None:
    """Break the Masquerade and transform the Coven's host city into an open Night Court."""
    if coven.status == "NIGHT_COURT" or coven.status == "PURGED":
        return
    coven.status = "NIGHT_COURT"
    coven.exposed_year = world.year
    coven.masquerade_suspicion = 100.0
    for mid in coven.member_ids:
        mc = world.characters.get(mid)
        if mc is not None:
            mc.affliction_hidden = False

    s = world.settlements.get(coven.settlement_id)
    if s and s.alive:
        s.is_night_court = True
        s.night_court_coven_id = coven.id
        # Diplomatic dread among living righteous neighbors
        for other in world.living_factions():
            if other.id == s.faction_id or other.has_infernal_pact:
                continue
            rel = get_or_create_relation(world, s.faction_id, other.id)
            rel.score = clamp(rel.score - 24.0, -100.0, 100.0)
            rel.grudge += 10.0

    _append_hist(coven.history, f"Y{world.year}: Masquerade shattered ({reason}); Night Court proclaimed in {coven.settlement_name}")
    invalidate_afflictions_cache(world)

    if emit is not None:
        ev_type = "VAMPIRE_EXPOSED" if exposed_by_hunters else "NIGHT_COURT_PROCLAIMED"
        emit(
            ev_type,
            8,
            f"NIGHT COURT REVEALED: {reason.capitalize()}, {coven.lord_name} cast off the Masquerade and "
            f"proclaimed {coven.settlement_name} an open Night Court of the {coven.name}!",
            [coven.lord_character_id],
            coven.settlement_id,
        )


def spawn_lycan_pack(
    world: World,
    near_settlement: Settlement,
    rng: random.Random,
    emit: EmitFn | None = None,
) -> LycanPack:
    """Spawn a biome-variant territorial Lycanthrope Pack (Werewolf / Werebear / Weretiger) near a frontier settlement."""
    variant = variant_for_biome(near_settlement.biome)
    pid = world.allocate_pack_id()
    prefixes = _PACK_PREFIXES.get(variant, _PACK_PREFIXES["Werewolf"])
    used = {p.name for p in world.lycan_packs.values()}
    avail = [f"The {pre} Pack" for pre in prefixes if f"The {pre} Pack" not in used]
    pname = rng.choice(avail) if avail else f"{variant} Pack of {near_settlement.name}"
    alpha = f"Alpha {rng.choice(_ALPHA_NAMES)}"

    ox = clamp(near_settlement.x + rng.uniform(-3.0, 3.0), 1.0, float(world.map_width - 2))
    oy = clamp(near_settlement.y + rng.uniform(-3.0, 3.0), 1.0, float(world.map_height - 2))

    pk = LycanPack(
        id=pid,
        name=pname,
        variant=variant,
        biome=near_settlement.biome.value,
        x=round(ox, 1),
        y=round(oy, 1),
        founded_year=world.year,
        alpha_name=alpha,
        alpha_race=near_settlement.race,
        strength=round(46.0 + rng.uniform(0.0, 16.0), 1),
        status="ROAMING",
        history=[f"Y{world.year}: {alpha} rallied the {pname} ({variant}s) near {near_settlement.name}"],
    )
    world.lycan_packs[pid] = pk
    near_settlement.lycan_outbreak_until = max(near_settlement.lycan_outbreak_until, world.year + 15)
    invalidate_afflictions_cache(world)

    if emit is not None:
        emit(
            "LYCANTHROPE_OUTBREAK",
            6,
            f"HOWLS IN THE WILDS: {alpha} gathered {pname} ({variant}s) in the {near_settlement.biome.value.lower()} "
            f"wilds near {near_settlement.name}, spreading the Curse of the Moon!",
            [near_settlement.ruler_id] if near_settlement.ruler_id else [],
            near_settlement.id,
        )
    return pk


def curse_character_lycanthrope(
    world: World,
    char: Character,
    variant: str,
    source_label: str,
    emit: EmitFn | None = None,
) -> bool:
    """Afflict a living mortal character with Lycanthropy (+22% combat ferocity, BLOODLUST risk)."""
    if not char.alive or char.is_lich or char.is_chosen or char.affliction is not None:
        return False
    char.affliction = "LYCANTHROPE"
    char.affliction_variant = variant
    char.affliction_year = world.year
    char.affliction_sire_name = source_label
    char.affliction_hidden = False
    if "BLOODLUST" not in char.flaws and len(char.flaws) < 2:
        char.flaws.append("BLOODLUST")
    world.lycans_cursed_total += 1
    invalidate_afflictions_cache(world)

    if emit is not None:
        emit(
            "LYCANTHROPE_CURSED",
            6,
            f"CURSE OF THE MOON: Mauled by {source_label}, {char.name} of House {char.house} was afflicted "
            f"with {variant} Lycanthropy!",
            [char.id],
            char.settlement_id,
        )
    return True


def cure_character_affliction(
    world: World,
    char: Character,
    healer_label: str,
    emit: EmitFn | None = None,
) -> bool:
    """Cure an early-stage Lycanthrope or non-Lord Vampire thrall via silver/sacred rituals."""
    if not char.alive or char.affliction is None:
        return False
    prev = char.affliction_variant or char.affliction
    if char.coven_id and char.coven_id in world.vampire_covens:
        cv = world.vampire_covens[char.coven_id]
        if cv.lord_character_id == char.id:
            return False  # Ancient Vampire Lords cannot be casually cured
        if char.id in cv.member_ids:
            cv.member_ids.remove(char.id)
    char.affliction = None
    char.affliction_variant = None
    char.affliction_year = None
    char.affliction_sire_name = None
    char.affliction_hidden = False
    char.coven_id = None
    world.afflictions_cured_total += 1
    invalidate_afflictions_cache(world)

    if emit is not None:
        emit(
            "AFFLICTION_CURED",
            6,
            f"CURSE LIFTED: Through silver rites and sacred wards, {healer_label} purged {prev} from "
            f"{char.name} of House {char.house}!",
            [char.id],
            char.settlement_id,
        )
    return True


def found_hunter_order(
    world: World,
    hq: Settlement,
    rng: random.Random,
    emit: EmitFn | None = None,
) -> HunterOrder:
    hid = world.allocate_hunter_order_id()
    used = {ho.name for ho in world.hunter_orders.values()}
    avail = [tpl for tpl in _HUNTER_ORDER_TEMPLATES if tpl[0] not in used]
    oname, gm = rng.choice(avail) if avail else (f"Silver Wardens of {hq.name}", f"Inquisitor {rng.choice(_ALPHA_NAMES)}")
    ho = HunterOrder(
        id=hid,
        name=oname,
        headquarters_settlement_id=hq.id,
        headquarters_name=hq.name,
        founded_year=world.year,
        grandmaster_name=gm,
        zeal=round(62.0 + rng.uniform(0.0, 18.0), 1),
        active=True,
        history=[f"Y{world.year}: Founded in {hq.name} under {gm} to hunt the creatures of night"],
    )
    world.hunter_orders[hid] = ho
    hq.hunter_order_id = hid
    invalidate_afflictions_cache(world)

    if emit is not None:
        emit(
            "HUNTER_ORDER_FOUNDED",
            6,
            f"WITCH HUNTERS MOBILIZED: {gm} established the {oname} in {hq.name} to root out Vampires and Lycanthropes!",
            [hq.ruler_id] if hq.ruler_id else [],
            hq.id,
        )
    return ho


def purge_coven_by_heroes(
    world: World,
    coven_id: int,
    slayer_label: str,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
) -> bool:
    """Stake a Vampire Lord and dismantle their Night Court (called by Hunter Orders or Adventuring Parties)."""
    cv = world.vampire_covens.get(coven_id)
    if cv is None or cv.status == "PURGED":
        return False
    lord = world.characters.get(cv.lord_character_id)
    if lord and lord.alive:
        kill_char_fn(lord, f"staked through the heart by {slayer_label}")
    cv.status = "PURGED"
    cv.purged_year = world.year
    _append_hist(cv.history, f"Y{world.year}: Purged and {cv.lord_name} staked by {slayer_label}")
    s = world.settlements.get(cv.settlement_id)
    if s and s.night_court_coven_id == cv.id:
        s.is_night_court = False
        s.night_court_coven_id = None
    invalidate_afflictions_cache(world)
    emit(
        "VAMPIRE_SLAIN",
        8,
        f"NIGHT COURT PURGED: {slayer_label} stormed the crypts of {cv.settlement_name}, staking "
        f"Vampire Lord {cv.lord_name} and breaking the {cv.name}!",
        [cv.lord_character_id],
        cv.settlement_id,
    )
    return True


def purge_pack_by_heroes(
    world: World,
    pack_id: int,
    slayer_label: str,
    emit: EmitFn,
) -> bool:
    """Slay a Lycanthrope Alpha and scatter their Pack (called by Hunter Orders or Adventuring Parties)."""
    pk = world.lycan_packs.get(pack_id)
    if pk is None or pk.status == "PURGED":
        return False
    pk.status = "PURGED"
    pk.purged_year = world.year
    _append_hist(pk.history, f"Y{world.year}: {pk.alpha_name} slain by {slayer_label}; pack scattered")
    if pk.hold_settlement_id:
        hs = world.settlements.get(pk.hold_settlement_id)
        if hs:
            hs.is_lycan_hold = False
    invalidate_afflictions_cache(world)
    emit(
        "LYCAN_PACK_PURGED",
        7,
        f"ALPHA SLAIN: Armed with silver blades, {slayer_label} hunted down {pk.alpha_name} and "
        f"broke the {pk.name} ({pk.variant}s)!",
        [],
        pk.hold_settlement_id,
    )
    return True


# ------------------------------------------------------------------
# 3. 5-Year Simulation Tick
# ------------------------------------------------------------------
def update_supernatural_afflictions_5y(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
) -> None:
    """Advance Vampire Covens, Lycanthrope Packs, Witch Hunter Orders, Cures & Supernatural Clashes every 5 years."""
    if world.year < 30:
        return
    living = world.living_settlements()
    if not living:
        return

    cache = _ensure_cache(world)
    active_covens: list[VampireCoven] = list(cache["active_covens"])  # type: ignore[arg-type]
    active_packs: list[LycanPack] = list(cache["active_packs"])  # type: ignore[arg-type]
    active_hunters: list[HunterOrder] = list(cache["active_hunters"])  # type: ignore[arg-type]

    # --------------------------------------------------------------
    # A. Advance Active Vampire Covens (Masquerade -> Night Court)
    # --------------------------------------------------------------
    for cv in sorted(active_covens, key=lambda x: x.id):
        if cv.status == "PURGED":
            continue
        s = world.settlements.get(cv.settlement_id)
        if s is None or not s.alive:
            cv.status = "PURGED"
            cv.purged_year = world.year
            _append_hist(cv.history, f"Y{world.year}: Destroyed with the fall of {cv.settlement_name}")
            invalidate_afflictions_cache(world)
            continue

        lord = world.characters.get(cv.lord_character_id)
        if lord is None or not lord.alive:
            # Check if an embraced bloodline member inherits the Coven
            heir_vamp = next(
                (world.characters[mid] for mid in cv.member_ids if mid in world.characters and world.characters[mid].alive),
                None,
            )
            if heir_vamp is not None:
                cv.lord_character_id = heir_vamp.id
                cv.lord_name = f"{heir_vamp.name} of House {heir_vamp.house}"
                _append_hist(cv.history, f"Y{world.year}: {cv.lord_name} inherited leadership of the Coven")
                lord = heir_vamp
            else:
                cv.status = "PURGED"
                cv.purged_year = world.year
                if s.night_court_coven_id == cv.id:
                    s.is_night_court = False
                    s.night_court_coven_id = None
                _append_hist(cv.history, f"Y{world.year}: Bloodline went extinct")
                invalidate_afflictions_cache(world)
                continue

        l_traits = set(lord.personality_traits)
        l_flaws = set(lord.flaws)

        # Secretly embrace consort or adult heir to grow the Bloodline
        if len(cv.member_ids) < 5 and rng.random() < 0.24:
            cand_ids = [cid for cid in ([lord.spouse_id] + list(lord.children_ids)) if cid is not None]
            for cid in cand_ids:
                kin = world.characters.get(cid)
                if kin and kin.alive and kin.age >= 18 and kin.affliction is None and not kin.is_lich and not kin.is_chosen:
                    turn_character_vampire(world, kin, s, rng, emit, sire_name=cv.lord_name, coven=cv)
                    break

        # Nocturnal Feeding & Masquerade Suspicion
        cv.feedings_count += 1
        cv.power = round(min(100.0, cv.power + rng.uniform(3.0, 7.0)), 1)
        if s.population > 120:
            s.population = max(80, s.population - rng.randint(4, 14))

        if cv.status == "HIDDEN":
            susp_delta = rng.uniform(7.0, 14.0)
            if "deceitful" in l_traits or "patient" in l_traits or lord.trait("cunning") >= 0.72:
                susp_delta *= 0.65
            if "gluttonous" in l_traits or "sadistic" in l_traits or "BLOODLUST" in l_flaws:
                susp_delta *= 1.45
            cv.masquerade_suspicion = round(min(100.0, cv.masquerade_suspicion + susp_delta), 1)
            bold_proclaim = (
                cv.power >= 72.0
                and ("arrogant" in l_traits or "GOD_COMPLEX" in l_flaws or "SUPERIORITY_COMPLEX" in l_flaws)
                and rng.random() < 0.35
            )
            if cv.masquerade_suspicion >= 80.0 or bold_proclaim:
                reason = (
                    "emboldened by unchallenged nocturnal power"
                    if bold_proclaim
                    else "as drained corpses shattered the Masquerade"
                )
                proclaim_night_court(world, cv, reason, emit, exposed_by_hunters=False)

    # Spawn a new Hidden Vampire Coven if below global cap
    active_covens_now = [c for c in world.vampire_covens.values() if c.status in ("HIDDEN", "NIGHT_COURT")]
    if len(active_covens_now) < MAX_ACTIVE_COVENS and rng.random() < 0.14:
        cands = []
        for s in living:
            if s.is_night_court or s.is_necropolis or s.ruler_id is None:
                continue
            r = world.characters.get(s.ruler_id)
            if not r or not r.alive or r.is_lich or r.is_chosen or r.affliction is not None:
                continue
            rt = set(r.personality_traits)
            rf = set(r.flaws)
            if (
                r.ambition_id in ("SEEK_IMMORTALITY", "SHADOW_MASTERMIND", "USURP_POWER")
                or "DEATH_OBSESSED" in rf
                or "DECADENT" in rf
                or "lustful" in rt
                or "deceitful" in rt
                or "callous" in rt
            ):
                cands.append((s, r))
        if cands:
            chosen_s, chosen_r = rng.choice(cands)
            turn_character_vampire(world, chosen_r, chosen_s, rng, emit)

    # --------------------------------------------------------------
    # B. Advance Active Lycanthrope Packs & Cursed Rulers
    # --------------------------------------------------------------
    for pk in sorted(active_packs, key=lambda x: x.id):
        if pk.status == "PURGED":
            continue
        pk.strength = round(min(100.0, pk.strength + rng.uniform(2.5, 6.0)), 1)
        # Find nearest living settlement within 14 tiles
        nearest = min(living, key=lambda st: (st.x - pk.x) ** 2 + (st.y - pk.y) ** 2)
        d2 = (nearest.x - pk.x) ** 2 + (nearest.y - pk.y) ** 2
        if d2 <= 196.0 and rng.random() < 0.34:
            pk.rampages_count += 1
            nearest.lycan_outbreak_until = max(nearest.lycan_outbreak_until, world.year + 10)
            loss = max(5, int(nearest.population * rng.uniform(0.02, 0.05)))
            nearest.population = max(40, nearest.population - loss)
            # Chance to infect frontier ruler/commander during lunar raid
            nr = world.characters.get(nearest.ruler_id) if nearest.ruler_id else None
            if nr and nr.alive and nr.affliction is None and not nr.is_lich and not nr.is_chosen and rng.random() < 0.24:
                if curse_character_lycanthrope(world, nr, pk.variant, f"{pk.alpha_name} of {pk.name}", emit):
                    pk.infected_count += 1
            # Overrun weakened small frontier village into a Lycan Hold
            if (
                pk.status == "ROAMING"
                and pk.strength >= 78.0
                and nearest.population < 420
                and not nearest.is_night_court
                and not nearest.is_lycan_hold
                and rng.random() < 0.30
            ):
                pk.status = "HOLD_RULED"
                pk.hold_settlement_id = nearest.id
                pk.hold_settlement_name = nearest.name
                nearest.is_lycan_hold = True
                _append_hist(pk.history, f"Y{world.year}: Overran {nearest.name} as a {pk.variant} Hold!")
                invalidate_afflictions_cache(world)
                emit(
                    "LYCAN_HOLD_CLAIMED",
                    7,
                    f"LYCAN HOLD CLAIMED: Under a crimson full moon, {pk.alpha_name} and {pk.name} "
                    f"seized frontier {nearest.name} as a savage {pk.variant} stronghold!",
                    [nearest.ruler_id] if nearest.ruler_id else [],
                    nearest.id,
                )

    # Full-Moon Rampage check for Lycanthrope-afflicted rulers
    for s in living:
        r = world.characters.get(s.ruler_id) if s.ruler_id else None
        if r and r.alive and r.affliction == "LYCANTHROPE" and rng.random() < 0.16:
            loss = max(4, int(s.population * 0.025))
            s.population = max(35, s.population - loss)
            emit(
                "LUNAR_RAMPAGE",
                5,
                f"FULL-MOON RAMPAGE: Consumed by {r.affliction_variant or 'Lycanthrope'} fury, "
                f"{r.name} of House {r.house} ravaged the outskirts of {s.name} (-{loss} lives).",
                [r.id],
                s.id,
            )

    # Spawn a new Lycanthrope Pack in wild FOREST/TUNDRA/PLAINS if below global cap
    active_packs_now = [p for p in world.lycan_packs.values() if p.status in ("ROAMING", "HOLD_RULED")]
    if len(active_packs_now) < MAX_ACTIVE_PACKS and rng.random() < 0.15:
        wild_towns = [s for s in living if s.biome in (Biome.FOREST, Biome.TUNDRA, Biome.PLAINS) and not s.is_lycan_hold]
        if wild_towns:
            spawn_lycan_pack(world, rng.choice(wild_towns), rng, emit)

    # --------------------------------------------------------------
    # C. Vampire vs Lycanthrope Blood Feud (SUPERNATURAL_CLASH)
    # --------------------------------------------------------------
    night_courts = [c for c in world.vampire_covens.values() if c.status == "NIGHT_COURT"]
    active_packs_now = [p for p in world.lycan_packs.values() if p.status in ("ROAMING", "HOLD_RULED")]
    if night_courts and active_packs_now:
        for cv in night_courts:
            for pk in active_packs_now:
                if pk.status == "PURGED" or cv.status == "PURGED":
                    continue
                if (cv.x - pk.x) ** 2 + (cv.y - pk.y) ** 2 <= 324.0 and rng.random() < 0.28:
                    v_roll = cv.power + rng.uniform(-15.0, 15.0)
                    l_roll = pk.strength + rng.uniform(-15.0, 15.0)
                    if v_roll >= l_roll:
                        pk.strength = round(max(10.0, pk.strength - rng.uniform(22.0, 36.0)), 1)
                        cv.power = round(max(15.0, cv.power - rng.uniform(6.0, 14.0)), 1)
                        winner_str = f"{cv.name} ({cv.lord_name})"
                        loser_str = f"{pk.name} ({pk.alpha_name})"
                    else:
                        cv.power = round(max(10.0, cv.power - rng.uniform(22.0, 36.0)), 1)
                        pk.strength = round(max(15.0, pk.strength - rng.uniform(6.0, 14.0)), 1)
                        winner_str = f"{pk.name} ({pk.alpha_name})"
                        loser_str = f"{cv.name} ({cv.lord_name})"
                    _append_hist(cv.history, f"Y{world.year}: Blood-feud clash against {pk.name}")
                    _append_hist(pk.history, f"Y{world.year}: Blood-feud clash against {cv.name}")
                    emit(
                        "SUPERNATURAL_CLASH",
                        7,
                        f"BLOOD-MOON FEUD: {cv.name} clashed violently with {pk.name} outside {cv.settlement_name}; "
                        f"{winner_str} drove back {loser_str}!",
                        [cv.lord_character_id],
                        cv.settlement_id,
                    )
                    if pk.strength <= 14.0:
                        purge_pack_by_heroes(world, pk.id, cv.name, emit)
                        from simworld.landmarks import apply_extreme_terrain_mutation

                        apply_extreme_terrain_mutation(
                            world,
                            "SHATTERED_MONUMENT",
                            cv.x,
                            cv.y,
                            f"A cataclysmic blood-moon clash between {cv.name} and {pk.name} shattered the grounds near {cv.settlement_name}.",
                            rng,
                            emit,
                            settlement_name=cv.settlement_name,
                            actor_ids=[cv.lord_character_id],
                            settlement_id=cv.settlement_id,
                        )
                    elif cv.power <= 14.0:
                        purge_coven_by_heroes(world, cv.id, pk.name, emit, kill_char_fn)
                        from simworld.landmarks import apply_extreme_terrain_mutation

                        apply_extreme_terrain_mutation(
                            world,
                            "SHATTERED_MONUMENT",
                            cv.x,
                            cv.y,
                            f"A cataclysmic blood-moon clash between {pk.name} and {cv.name} left scarred ruins outside {cv.settlement_name}.",
                            rng,
                            emit,
                            settlement_name=cv.settlement_name,
                            actor_ids=[cv.lord_character_id],
                            settlement_id=cv.settlement_id,
                        )
                    break

    # --------------------------------------------------------------
    # D. Witch & Vampire Hunter Orders + Cures
    # --------------------------------------------------------------
    has_threat = bool(
        [c for c in world.vampire_covens.values() if c.status == "NIGHT_COURT" or (c.status == "HIDDEN" and c.masquerade_suspicion >= 45.0)]
        or [p for p in world.lycan_packs.values() if p.status in ("ROAMING", "HOLD_RULED")]
    )
    active_hunters_now = [h for h in world.hunter_orders.values() if h.active]
    if has_threat and len(active_hunters_now) < MAX_ACTIVE_HUNTER_ORDERS and rng.random() < 0.35:
        hq_cands = [
            s
            for s in living
            if not s.is_night_court
            and not s.is_lycan_hold
            and not s.is_necropolis
            and not s.is_apocalyptic_cult
            and s.hunter_order_id is None
            and ("temple" in s.buildings or "barracks" in s.buildings)
        ]
        if hq_cands:
            hq = max(hq_cands, key=lambda st: (st.faith_level + st.population / 100.0, -st.id))
            active_hunters_now.append(found_hunter_order(world, hq, rng, emit))

    for ho in active_hunters_now:
        hq = world.settlements.get(ho.headquarters_settlement_id)
        if hq is None or not hq.alive:
            ho.active = False
            invalidate_afflictions_cache(world)
            continue

        # 1. Investigate suspicious HIDDEN Covens -> expose Masquerade!
        suspicious = [c for c in world.vampire_covens.values() if c.status == "HIDDEN" and c.masquerade_suspicion >= 45.0]
        if suspicious and rng.random() < 0.30:
            cv = max(suspicious, key=lambda c: c.masquerade_suspicion)
            proclaim_night_court(world, cv, f"unmasked by {ho.name}", emit, exposed_by_hunters=True)
            _append_hist(ho.history, f"Y{world.year}: Unmasked {cv.name} in {cv.settlement_name}")

        # 2. Hunt exposed Night Courts
        exposed = [c for c in world.vampire_covens.values() if c.status == "NIGHT_COURT"]
        if exposed and rng.random() < 0.22:
            cv = rng.choice(exposed)
            if ho.zeal + rng.uniform(-15.0, 25.0) >= cv.power:
                if purge_coven_by_heroes(world, cv.id, ho.name, emit, kill_char_fn):
                    ho.vampires_slain += max(1, len(cv.member_ids))
                    ho.covens_purged += 1
                    _append_hist(ho.history, f"Y{world.year}: Purged {cv.name} in {cv.settlement_name}")
            else:
                cv.power = round(max(15.0, cv.power - 12.0), 1)

        # 3. Hunt active Lycanthrope Packs
        packs_live = [p for p in world.lycan_packs.values() if p.status in ("ROAMING", "HOLD_RULED")]
        if packs_live and rng.random() < 0.25:
            pk = rng.choice(packs_live)
            if ho.zeal + rng.uniform(-12.0, 25.0) >= pk.strength:
                if purge_pack_by_heroes(world, pk.id, ho.name, emit):
                    ho.lycans_slain += 4
                    ho.packs_purged += 1
                    _append_hist(ho.history, f"Y{world.year}: Purged {pk.name} ({pk.variant}s)")
            else:
                pk.strength = round(max(15.0, pk.strength - 14.0), 1)

    # 4. Silver / Sacred Cures for early-stage Lycanthropes & non-Lord thralls at high-faith Temples / Angelic Sanctuaries
    for s in living:
        has_sacred_ward = ("temple" in s.buildings and s.faith_level >= 62.0) or s.angelic_sanctuary_until >= world.year or s.hunter_order_id is not None
        if not has_sacred_ward or s.ruler_id is None:
            continue
        r = world.characters.get(s.ruler_id)
        if not r or not r.alive or r.affliction != "LYCANTHROPE":
            continue
        if rng.random() < 0.22:
            healer = (
                world.hunter_orders[s.hunter_order_id].name
                if (s.hunter_order_id and s.hunter_order_id in world.hunter_orders)
                else f"Silver Healers of {s.name}"
            )
            if cure_character_affliction(world, r, healer, emit):
                if s.hunter_order_id and s.hunter_order_id in world.hunter_orders:
                    world.hunter_orders[s.hunter_order_id].cures_performed += 1
