"""Named Planar Lords, Personal Soul Contracts, Planar Hierarchies & Civil Wars, Divine Tyranny & Planar Artifacts.

Pure-Python, deterministic cosmic subsystem connecting:
  - Nine Hells (9 Named Archdevils, Circles I-IX, Infernal Coups & Legal Loopholes)
  - The Abyss (5 Rival Demon Lords, Named Rift Invasions, Turf Wars, Rift Mutations & Cambion Warlords)
  - Celestial Realms (4 Named Archangels split into Mercy/Redemption vs Purge/Vengeance, Divine Tyranny & Fallen Archangels)
  - Mortal Character Ambitions, 36 Personality Traits & 12 Complexes/Flaws (Personal Temptation, Soul Contracts & Blessings)
"""

from __future__ import annotations

import random
from typing import Callable

from simworld.ambitions import (
    AMBITION_CATALOG,
    FLAW_CATALOG,
    PERSONALITY_TRAIT_CATALOG,
    can_add_flaw,
    synthesize_personality_label,
)
from simworld.artifacts import forge_legendary_artifact
from simworld.models import (
    Character,
    LegendaryArtifact,
    PersonalSoulContract,
    PlanarLord,
    Settlement,
    World,
)
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]
KillCharFn = Callable[[Character, str], None]
SpawnCharFn = Callable[..., Character]

# ------------------------------------------------------------------
# 1. Deterministic Named Planar Lord Catalog Templates (18 Lords)
# ------------------------------------------------------------------
NINE_CIRCLES: tuple[tuple[int, str, str], ...] = (
    (1, "Circle I: Ashen Bastion", "Frontline of the Blood War"),
    (2, "Circle II: Iron Citadel", "Forge of Infernal Legions"),
    (3, "Circle III: Mire of Oaths", "Vault of Broken Covenants"),
    (4, "Circle IV: Brimstone Exchange", "Bourse of Mortal Souls"),
    (5, "Circle V: Frozen Abyssal Sea", "Prison of Scheming Dukes"),
    (6, "Circle VI: Basalt Labyrinth", "Court of Infernal Jurisprudents"),
    (7, "Circle VII: Cinder Ruins", "Ashes of Fallen Empires"),
    (8, "Circle VIII: Glacial Spire", "Throne of Cold Ambition"),
    (9, "Circle IX: Obsidian Throne", "Supreme Seat of the Nine Hells"),
)

_ARCHDEVIL_NAMES: tuple[str, ...] = (
    "Malakor", "Belzariel", "Vexis", "Mephiston", "Zarieth", "Mammonyx",
    "Asmorath", "Dispateris", "Baalzevon", "Levistar", "Glasyael", "Fiernox",
)
_ARCHDEVIL_EPITHETS: tuple[str, ...] = (
    "Lord of Contracts", "The Iron Usurper", "Broker of Crowns", "Arch-Advocate of Chains",
    "The Gilded Serpent", "Marshal of Ash", "Keeper of Fine Print", "Sovereign of Cinders",
    "Prince of the Ninth", "The Cold Creditor", "Warden of Oaths", "The Velvet Tyrant",
)
_ARCHDEVIL_AMBITIONS: tuple[str, ...] = (
    "Usurp the Higher Circle", "Harvest Mortal Crowns", "Weaponize the Blood War",
    "Monopolize Soul Ledgers", "Corrupt a Righteous Realm", "Bind an Immortal Sovereign",
)

_DEMON_NAMES: tuple[str, ...] = (
    "Khorvath", "Grazzoth", "Yeenoghar", "Orcusyn", "Demogorath", "Baphomex",
    "Zuggtmyr", "Pazuzel", "Malcanthet", "Jubilexar",
)
_DEMON_EPITHETS: tuple[str, ...] = (
    "Maw of the Rift", "Lord of Bloodied Ash", "The Endless Hunger", "Prince of Ruin",
    "Scourge of Flesh", "The Shattered Crown", "Beast of the Abyss", "Whisperer of Madness",
)
_ABYSSAL_DOMAINS: tuple[str, ...] = (
    "Layer of Shattered Skulls", "The Festering Maw", "Spire of Screaming Winds",
    "The Bloodied Labyrinth", "Chasm of Unbound Fury",
)
_DEMON_AMBITIONS: tuple[str, ...] = (
    "Tear Open a Continental Rift", "Devour Rival Abyssal Layers", "Sire a Cambion Warlord",
    "Drown the Mortal Realm in Chaos", "Shatter the Nine Circles",
)

_ARCHANGEL_MERCY_NAMES: tuple[str, ...] = ("Seraphiel", "Aurelia", "Cassiel", "Luminara", "Ophiel", "Raelia")
_ARCHANGEL_PURGE_NAMES: tuple[str, ...] = ("Zaphkiel", "Vaelorim", "Razielis", "Solaris-Vex", "Urikel", "Camaelon")
_MERCY_EPITHETS: tuple[str, ...] = ("Shield of the Penitent", "Voice of Silver Grace", "Warden of Dawn", "The Redeemer")
_PURGE_EPITHETS: tuple[str, ...] = ("Blade of Unyielding Light", "Scourge of Heresy", "The Burning Judge", "Hand of Wrath")
_MERCY_AMBITIONS: tuple[str, ...] = ("Redeem Soul-Bound Mortals", "Heal Corrupted Realms", "Restrain Purge Extremism")
_PURGE_AMBITIONS: tuple[str, ...] = ("Eradicate All Fiendish Taint", "Enforce Absolute Sacred Law", "Purify Mortal Sin")

PLANAR_ARTIFACT_CATALOG: dict[str, tuple[tuple[str, str, bool], ...]] = {
    "NINE_HELLS": (
        ("Ledger of the Ninth Circle", "Grimoire", True),
        ("Chains of Avernus", "Aegis", True),
        ("Hellfire Scepter of Contracts", "Relic", True),
        ("Brimstone Crown of Oaths", "Crown", True),
        ("Soulbinder's Blade", "Blade", True),
    ),
    "THE_ABYSS": (
        ("Gorehowl of the Rift", "Blade", True),
        ("Crown of Screaming Ash", "Crown", True),
        ("Codex of Abyssal Rot", "Grimoire", True),
        ("Maw-Forged Bulwark", "Aegis", True),
        ("Heart of the Endless Chasm", "Relic", True),
    ),
    "CELESTIAL_REALMS": (
        ("Solaris Glaive of Purge", "Blade", False),
        ("Chalice of Silver Mercy", "Relic", False),
        ("Aegis of the Seventh Choir", "Aegis", False),
        ("Diadem of Radiant Law", "Crown", False),
        ("Psalter of Redemption", "Grimoire", False),
    ),
}


def _append_lord_history(lord: PlanarLord, entry: str) -> None:
    lord.history.append(entry)
    if len(lord.history) > 6:
        del lord.history[:-6]


def initialize_planar_lords(world: World) -> None:
    """Deterministically seed 18 Named Planar Lords (9 Archdevils, 5 Demon Lords, 4 Archangels).

    Uses an isolated sub-RNG seeded from world.seed so Year-0 worldgen RNG streams are untouched.
    """
    if world.planar_lords:
        return
    sub_seed = ((world.seed * 0x9E3779B97F4A7C15) ^ 0xBF58476D1CE4E5B9) & 0xFFFFFFFFFFFFFFFF
    rng = random.Random(sub_seed)

    # 1. Nine Hells: 9 Archdevils (Circles I..IX)
    dev_names = list(_ARCHDEVIL_NAMES)
    rng.shuffle(dev_names)
    dev_epithets = list(_ARCHDEVIL_EPITHETS)
    rng.shuffle(dev_epithets)
    dev_trait_pool = ("deceitful", "ambitious", "arrogant", "patient", "callous", "greedy", "cynical", "stubborn", "vengeful")
    dev_flaw_pool = ("GOD_COMPLEX", "SUPERIORITY_COMPLEX", "HUBRIS", "PERSECUTION_COMPLEX", "DECADENT")

    for rank, circle_name, _desc in NINE_CIRCLES:
        lid = world.allocate_planar_lord_id()
        traits = list(rng.sample(dev_trait_pool, 3))
        flaws = [rng.choice(dev_flaw_pool)]
        if rank == 9 and "GOD_COMPLEX" not in flaws:
            flaws = ["GOD_COMPLEX", "SUPERIORITY_COMPLEX"]
        amb = "Maintain Supreme Dominion over the Nine Circles" if rank == 9 else rng.choice(_ARCHDEVIL_AMBITIONS)
        lord = PlanarLord(
            id=lid,
            name=dev_names[rank - 1],
            epithet=dev_epithets[rank - 1],
            plane="NINE_HELLS",
            lord_type="ARCHDEVIL",
            faction_aspect=circle_name,
            rank_order=rank,
            personality_traits=traits,
            flaws=flaws,
            ambition=amb,
            power=round(46.0 + rank * 5.2 + rng.uniform(-3.0, 3.0), 1),
            status="RULING",
            origin_year=1,
            history=[f"Y1: Enthroned over {circle_name}"],
        )
        world.planar_lords[lid] = lord

    # 2. The Abyss: 5 Rival Demon Lords
    dem_names = list(_DEMON_NAMES)
    rng.shuffle(dem_names)
    dem_epithets = list(_DEMON_EPITHETS)
    rng.shuffle(dem_epithets)
    dem_trait_pool = ("wrathful", "sadistic", "gluttonous", "impatient", "fickle", "eccentric", "vengeful", "brave", "arbitrary")
    dem_flaw_pool = ("BLOODLUST", "RECKLESS", "HUBRIS", "GOD_COMPLEX")

    for idx in range(5):
        lid = world.allocate_planar_lord_id()
        lord = PlanarLord(
            id=lid,
            name=dem_names[idx],
            epithet=dem_epithets[idx],
            plane="THE_ABYSS",
            lord_type="DEMON_LORD",
            faction_aspect=_ABYSSAL_DOMAINS[idx],
            rank_order=5 - idx,
            personality_traits=list(rng.sample(dem_trait_pool, 3)),
            flaws=[rng.choice(dem_flaw_pool)],
            ambition=_DEMON_AMBITIONS[idx],
            power=round(62.0 + rng.uniform(-8.0, 18.0), 1),
            status="RULING",
            origin_year=1,
            history=[f"Y1: Claimed dominion in {_ABYSSAL_DOMAINS[idx]}"],
        )
        world.planar_lords[lid] = lord

    # 3. Celestial Realms: 4 Archangels (2 MERCY, 2 PURGE)
    mercy_names = rng.sample(_ARCHANGEL_MERCY_NAMES, 2)
    purge_names = rng.sample(_ARCHANGEL_PURGE_NAMES, 2)
    for i in range(2):
        lid = world.allocate_planar_lord_id()
        lord = PlanarLord(
            id=lid,
            name=mercy_names[i],
            epithet=_MERCY_EPITHETS[i],
            plane="CELESTIAL_REALMS",
            lord_type="ARCHANGEL",
            faction_aspect="MERCY",
            rank_order=4 - i,
            personality_traits=["compassionate", "forgiving", "just" if i == 0 else "patient"],
            flaws=["MARTYR_COMPLEX"] if i == 0 else ["MESSIAH_COMPLEX"],
            ambition=_MERCY_AMBITIONS[i],
            power=round(74.0 + rng.uniform(-4.0, 10.0), 1),
            status="RULING",
            origin_year=1,
            history=["Y1: Sworn to the Choir of Mercy & Redemption"],
        )
        world.planar_lords[lid] = lord

    for i in range(2):
        lid = world.allocate_planar_lord_id()
        lord = PlanarLord(
            id=lid,
            name=purge_names[i],
            epithet=_PURGE_EPITHETS[i],
            plane="CELESTIAL_REALMS",
            lord_type="ARCHANGEL",
            faction_aspect="PURGE",
            rank_order=4 - i,
            personality_traits=["zealous", "wrathful" if i == 0 else "stubborn", "brave"],
            flaws=["MESSIAH_COMPLEX", "HUBRIS"] if i == 0 else ["SUPERIORITY_COMPLEX", "HUBRIS"],
            ambition=_PURGE_AMBITIONS[i],
            power=round(76.0 + rng.uniform(-4.0, 10.0), 1),
            status="RULING",
            origin_year=1,
            history=["Y1: Sworn to the Choir of Purge & Vengeance"],
        )
        world.planar_lords[lid] = lord


# ------------------------------------------------------------------
# 2. Selector Helpers for fiends.py & celestials.py
# ------------------------------------------------------------------
def pick_archdevil(world: World, rng: random.Random) -> PlanarLord | None:
    initialize_planar_lords(world)
    pool = [l for l in world.planar_lords.values() if l.plane == "NINE_HELLS" and l.status == "RULING"]
    if not pool:
        return None
    pool.sort(key=lambda x: (-x.rank_order, x.id))
    return rng.choice(pool[: min(6, len(pool))])


def pick_demon_lord(world: World, rng: random.Random) -> PlanarLord | None:
    initialize_planar_lords(world)
    pool = [l for l in world.planar_lords.values() if l.plane == "THE_ABYSS" and l.status == "RULING"]
    if not pool:
        return None
    pool.sort(key=lambda x: (-x.power, x.id))
    return rng.choice(pool)


def pick_archangel(world: World, rng: random.Random, *, prefer_aspect: str | None = None) -> PlanarLord | None:
    initialize_planar_lords(world)
    pool = [l for l in world.planar_lords.values() if l.plane == "CELESTIAL_REALMS" and l.status == "RULING"]
    if prefer_aspect:
        sub = [l for l in pool if l.faction_aspect == prefer_aspect]
        if sub:
            return rng.choice(sub)
    if not pool:
        return None
    return rng.choice(pool)


# ------------------------------------------------------------------
# 3. Planar Artifacts (Blood War & Celestial Descent)
# ------------------------------------------------------------------
def forge_planar_artifact(
    world: World,
    settlement: Settlement,
    plane: str,
    lord: PlanarLord | None,
    origin_deed: str,
    rng: random.Random,
    emit: EmitFn,
) -> LegendaryArtifact | None:
    """Forge a signature Planar Artifact tagged with planar_origin (NINE_HELLS / THE_ABYSS / CELESTIAL_REALMS)."""
    if not settlement.alive or plane not in PLANAR_ARTIFACT_CATALOG:
        return None
    entries = list(PLANAR_ARTIFACT_CATALOG[plane])
    rng.shuffle(entries)
    used_names = {a.name for a in world.artifacts.values()}
    chosen = next((e for e in entries if e[0] not in used_names), None)
    if chosen is None:
        return None
    art_name, archetype, is_cursed = chosen
    art = forge_legendary_artifact(
        world,
        settlement=settlement,
        creator=None,
        archetype=archetype,
        origin_deed=origin_deed,
        rng=rng,
        emit=emit,
        is_cursed=is_cursed,
    )
    if art is None:
        return None
    art.name = art_name
    art.planar_origin = plane
    if lord is not None:
        art.creator_name = f"{lord.name}, {lord.epithet}"
        art.creator_race = lord.lord_type.replace("_", " ").title()
        if art.history:
            art.history[0]["detail"] = (
                f"Planar relic forged by {lord.name} ({plane.replace('_', ' ').title()}) {origin_deed} at {settlement.name}."
            )
    if plane == "CELESTIAL_REALMS":
        art.anti_fiend_bonus = max(art.anti_fiend_bonus, 0.35)
        art.properties = list(art.properties) + ["Celestial Consecration (+35% vs Fiends)"]
    elif plane == "NINE_HELLS":
        art.properties = list(art.properties) + ["Infernal Clause-Bound"]
    elif plane == "THE_ABYSS":
        art.military_bonus = max(art.military_bonus, 0.26)
        art.properties = list(art.properties) + ["Abyssal Blood-Fury"]
    emit(
        "PLANAR_ARTIFACT_FORGED",
        8,
        f"PLANAR RELIC MANIFESTED: {art.name} ({plane.replace('_', ' ').title()}, {archetype}) entered the mortal realm "
        f"at {settlement.name} {origin_deed}!",
        [settlement.ruler_id] if settlement.ruler_id else [],
        settlement.id,
    )
    return art


# ------------------------------------------------------------------
# 4. Nine Hells Politics, Abyssal Chaos & Celestial Schisms
# ------------------------------------------------------------------
def _step_nine_hells_politics(world: World, rng: random.Random, emit: EmitFn) -> None:
    """Every 5 years, lower-circle Archdevils may launch an Infernal Coup, shaking contracts & loopholes."""
    if rng.random() > 0.032:
        return
    devils = [l for l in world.planar_lords.values() if l.plane == "NINE_HELLS" and l.status == "RULING"]
    if len(devils) < 2:
        return
    devils.sort(key=lambda d: d.rank_order)
    challenger = rng.choice(devils[:-1])
    target = next((d for d in devils if d.rank_order == challenger.rank_order + 1), None)
    if target is None:
        return

    win_prob = clamp(0.38 + (challenger.power - target.power) * 0.012, 0.22, 0.68)
    if rng.random() < win_prob:
        c_rank, c_circle = challenger.rank_order, challenger.faction_aspect
        t_rank, t_circle = target.rank_order, target.faction_aspect
        challenger.rank_order, challenger.faction_aspect = t_rank, t_circle
        target.rank_order, target.faction_aspect = c_rank, c_circle
        challenger.power = round(min(100.0, challenger.power + 6.5), 1)
        target.power = round(max(25.0, target.power - 7.0), 1)
        world.planar_coups_count += 1
        _append_lord_history(challenger, f"Y{world.year}: Usurped {t_circle} from {target.name}")
        _append_lord_history(target, f"Y{world.year}: Deposed to {c_circle} by {challenger.name}")

        # Contract chaos: active soul contracts under the deposed Archdevil gain a Legal Loophole window!
        loosened = 0
        for sc in world.soul_contracts.values():
            if sc.status == "ACTIVE" and sc.lord_id == target.id:
                sc.loophole_difficulty = round(max(0.22, sc.loophole_difficulty - 0.22), 2)
                loosened += 1

        loophole_note = f" ({loosened} active mortal soul contracts developed exploitable loopholes!)" if loosened else ""
        emit(
            "ARCHDEVIL_COUP",
            7,
            f"INFERNAL COUP: Archdevil {challenger.name} ({challenger.epithet}) overthrew {target.name} in the Nine Hells, "
            f"seizing {t_circle}!{loophole_note}",
            [],
            None,
        )
        living = world.living_settlements()
        if living and rng.random() < 0.22:
            forge_planar_artifact(
                world, rng.choice(living), "NINE_HELLS", challenger,
                f"cast down during {challenger.name}'s coup in {t_circle}", rng, emit,
            )


def _step_abyssal_chaos(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    spawn_char_fn: SpawnCharFn | None,
) -> None:
    """Active Abyssal Rifts provoke Demon Lord turf wars, fauna mutations, and rare Cambion Warlords."""
    active_rifts = [r for r in world.abyssal_rifts.values() if r.active]
    if not active_rifts:
        return

    demons = [l for l in world.planar_lords.values() if l.plane == "THE_ABYSS" and l.status == "RULING"]
    rift = rng.choice(active_rifts)

    # 1. Rival Demon Lord Turf War over an active rift
    if len(demons) >= 2 and rng.random() < 0.08:
        holder = world.planar_lords.get(rift.lord_id) if rift.lord_id else rng.choice(demons)
        rivals = [d for d in demons if holder is None or d.id != holder.id]
        if holder and rivals:
            invader = rng.choice(rivals)
            if invader.power + rng.uniform(-10, 10) > holder.power:
                rift.lord_id = invader.id
                rift.lord_name = invader.name
                invader.rifts_or_descents_led += 1
                invader.power = round(min(100.0, invader.power + 4.0), 1)
                holder.power = round(max(25.0, holder.power - 4.0), 1)
                rift.strength = round(max(12.0, rift.strength * 0.88), 1)
                _append_lord_history(invader, f"Y{world.year}: Seized Rift #{rift.id} from {holder.name}")
                emit(
                    "ABYSSAL_CIVIL_WAR",
                    7,
                    f"ABYSSAL TURF WAR: Demon Lord {invader.name} ({invader.epithet}) clashed with {holder.name} "
                    f"at Abyssal Rift #{rift.id}, seizing command of the demonic horde in brutal infighting!",
                    [],
                    None,
                )

    # 2. Rift-adjacent Monster Mutation
    if rng.random() < 0.075:
        nearest = None
        best_d = 9999.0
        for s in world.living_settlements():
            d = ((s.x - rift.x) ** 2 + (s.y - rift.y) ** 2) ** 0.5
            if d < best_d:
                best_d = d
                nearest = s
        if nearest and best_d <= 22.0:
            nearest.fortification = round(max(0.0, nearest.fortification - 0.05), 3)
            nearest.trade_unrest = round(min(100.0, nearest.trade_unrest + 8.0), 1)
            lord_lbl = rift.lord_name or "the Abyss"
            emit(
                "ABYSSAL_MUTATION",
                5,
                f"ABYSSAL MUTATION: Ichor from {lord_lbl}'s Rift #{rift.id} warped frontier beasts near {nearest.name} "
                f"into fiend-touched horrors, straining local defenses!",
                [nearest.ruler_id] if nearest.ruler_id else [],
                nearest.id,
            )

    # 3. Rare Half-Fiend / Cambion Warlord emergence near an active rift
    if spawn_char_fn is not None and world.cambions_born < 6 and rng.random() < 0.04:
        living = world.living_settlements()
        if living:
            target_s = min(living, key=lambda s: (s.x - rift.x) ** 2 + (s.y - rift.y) ** 2)
            patron = world.planar_lords.get(rift.lord_id) if rift.lord_id else pick_demon_lord(world, rng)
            patron_name = patron.name if patron else "Abyssal Prince"
            cambion = spawn_char_fn(
                world,
                house=f"Brim{target_s.house[:5] if hasattr(target_s, 'house') else 'blood'}",
                subrace_id="tiefling",
                age=rng.randint(20, 28),
                parent_id=None,
                settlement_id=target_s.id,
                role="ADVENTURER",
                rng=rng,
            )
            cambion.level = max(cambion.level, 8)
            cambion.planar_mark = "CAMBION"
            cambion.planar_patron_id = patron.id if patron else None
            cambion.planar_patron_name = patron_name
            cambion.ambition_id = rng.choice(("GRAND_CONQUEROR", "USURP_POWER"))
            cambion.ambition_stage = 2
            cambion.ambition_progress = 42.0
            cambion.ambition_status = "ACTIVE"
            if can_add_flaw(cambion, "BLOODLUST"):
                cambion.flaws.append("BLOODLUST")
            cambion.personality = synthesize_personality_label(cambion, cambion.personality)
            world.cambions_born += 1
            emit(
                "CAMBION_WARLORD_BORN",
                7,
                f"CAMBION WARLORD: Scion of Demon Lord {patron_name}, half-fiend warlord {cambion.name} of House {cambion.house} "
                f"emerged from the rift-scarred borderlands near {target_s.name}!",
                [cambion.id],
                target_s.id,
            )


def _step_celestial_politics(world: World, rng: random.Random, emit: EmitFn) -> None:
    """Celestial Mercy vs Purge dynamics: Divine Tyranny, Angelic Sanctuaries, and Fallen Archangels."""
    living = world.living_settlements()
    if not living:
        return

    # 1. Purge Archangel imposes Divine Tyranny on an ultra-zealous / crisis-stricken city
    purge_lord = pick_archangel(world, rng, prefer_aspect="PURGE")
    if purge_lord and rng.random() < (0.065 if world.fiend_threat >= 20.0 else 0.025):
        candidates = [
            s for s in living
            if s.divine_tyranny_until < world.year
            and not s.has_infernal_pact
            and (s.zealotry >= 28.0 or s.faith_level >= 72.0 or s.is_apocalyptic_cult)
        ]
        if candidates:
            target = max(candidates, key=lambda st: (st.zealotry + st.faith_level * 0.5, -st.id))
            target.divine_tyranny_until = world.year + 30
            target.divine_tyranny_lord = purge_lord.name
            target.fortification = round(min(1.0, target.fortification + 0.22), 3)
            target.trade_unrest = round(min(100.0, target.trade_unrest + 22.0), 1)
            target.zealotry = round(min(100.0, target.zealotry + 25.0), 1)
            target.is_apocalyptic_cult = False
            target.apocalyptic_cult_name = None
            world.divine_tyrannies_count += 1
            purge_lord.rifts_or_descents_led += 1
            _append_lord_history(purge_lord, f"Y{world.year}: Imposed Divine Tyranny over {target.name}")
            emit(
                "DIVINE_TYRANNY_IMPOSED",
                7,
                f"DIVINE TYRANNY: Purge Archangel {purge_lord.name} ({purge_lord.epithet}) imposed unyielding sacred "
                f"martial law over {target.name} for 30 years—fortifying walls against fiends while crushing mortal dissent!",
                [target.ruler_id] if target.ruler_id else [],
                target.id,
            )

    # 2. Mercy Archangel establishes an Angelic Sanctuary & calms tyranny/unrest
    mercy_lord = pick_archangel(world, rng, prefer_aspect="MERCY")
    if mercy_lord and rng.random() < 0.04:
        candidates = [
            s for s in living
            if s.angelic_sanctuary_until < world.year
            and (s.divine_tyranny_until >= world.year or s.trade_unrest >= 20.0 or world.fiend_threat >= 20.0)
        ]
        if candidates:
            target = rng.choice(candidates)
            target.angelic_sanctuary_until = world.year + 25
            target.angelic_sanctuary_lord = mercy_lord.name
            target.divine_tyranny_until = 0
            target.divine_tyranny_lord = None
            target.trade_unrest = round(max(0.0, target.trade_unrest - 24.0), 1)
            target.faith_level = round(min(100.0, target.faith_level + 12.0), 1)
            _append_lord_history(mercy_lord, f"Y{world.year}: Consecrated Sanctuary in {target.name}")
            emit(
                "ANGELIC_SANCTUARY",
                5,
                f"ANGELIC SANCTUARY: Mercy Archangel {mercy_lord.name} ({mercy_lord.epithet}) blessed {target.name} "
                f"as a Haven of Redemption, soothing unrest and lifting harsh zealot decrees!",
                [target.ruler_id] if target.ruler_id else [],
                target.id,
            )

    # 3. Rare Fallen Archangel event when a Purge Archangel succumbs to HUBRIS / GOD_COMPLEX
    if purge_lord and "HUBRIS" in purge_lord.flaws and world.divine_tyrannies_count >= 2 and rng.random() < 0.012:
        purge_lord.status = "FALLEN"
        purge_lord.plane = "NINE_HELLS"
        purge_lord.lord_type = "ARCHDEVIL"
        purge_lord.faction_aspect = "Fallen Choir of Cinders"
        purge_lord.rank_order = 1
        if "GOD_COMPLEX" not in purge_lord.flaws:
            purge_lord.flaws.append("GOD_COMPLEX")
        _append_lord_history(purge_lord, f"Y{world.year}: Fell from grace into the Nine Hells!")
        site = rng.choice(living)
        emit(
            "ARCHANGEL_FALLEN",
            9,
            f"THE FALL OF AN ARCHANGEL: Consumed by fatal hubris and ruthless zeal, Archangel {purge_lord.name} "
            f"was cast down from the Celestial Realms into the Nine Hells—shaking temples across {site.name} and beyond!",
            [site.ruler_id] if site.ruler_id else [],
            site.id,
        )
        from simworld.landmarks import apply_extreme_terrain_mutation

        apply_extreme_terrain_mutation(
            world,
            "HELLFIRE_CHASM",
            site.x,
            site.y,
            f"The celestial fall of Archangel {purge_lord.name} sundered the earth near {site.name} in hellfire.",
            rng,
            emit,
            settlement_name=site.name,
            actor_ids=[site.ruler_id] if site.ruler_id else [],
            settlement_id=site.id,
        )
        if rng.random() < 0.50:
            forge_planar_artifact(
                world, site, "NINE_HELLS", purge_lord,
                f"shattered from the blackened wings of Fallen Archangel {purge_lord.name}", rng, emit,
            )


# ------------------------------------------------------------------
# 5. Personal Temptation, Soul Contracts, Loopholes & Blessings
# ------------------------------------------------------------------
def settle_soul_contract_on_death(world: World, char: Character, emit: EmitFn) -> None:
    """When a SOUL_BOUND mortal dies, their Archdevil collects the soul immediately."""
    if char.planar_mark != "SOUL_BOUND":
        return
    for sc in world.soul_contracts.values():
        if sc.status == "ACTIVE" and sc.character_id == char.id:
            sc.status = "COLLECTED"
            sc.resolved_year = world.year
            sc.resolution_note = f"Soul claimed upon mortal death ({char.death_cause or 'death'})."
            lord = world.planar_lords.get(sc.lord_id)
            if lord:
                lord.souls_claimed += 1
                lord.power = round(min(100.0, lord.power + 2.5), 1)
                _append_lord_history(lord, f"Y{world.year}: Claimed soul of {char.name} of House {char.house}")
            nh = world.noble_houses.get(char.house)
            if nh:
                nh.prestige = round(max(0.0, nh.prestige - 10.0), 1)
            emit(
                "SOUL_COLLECTED",
                6,
                f"SOUL COLLECTED: Upon the death of {char.name} of House {char.house}, Archdevil {sc.lord_name} "
                f"collected their pledged soul under the terms of their secret pact!",
                [char.id],
                char.settlement_id,
            )


def _active_soul_contracts(world: World) -> list[PersonalSoulContract]:
    sdict = world.soul_contracts
    if not sdict:
        return []
    cached: list[PersonalSoulContract] | None = world.__dict__.get("_active_sc_list")
    seen: int = world.__dict__.get("_active_sc_len", -1)
    if cached is None or seen != len(sdict):
        live = [sc for sc in sdict.values() if sc.status == "ACTIVE"]
        world.__dict__["_active_sc_list"] = live
        world.__dict__["_active_sc_len"] = len(sdict)
        return live
    live = [sc for sc in cached if sc.status == "ACTIVE"]
    if len(live) != len(cached):
        world.__dict__["_active_sc_list"] = live
    return live


def _resolve_due_soul_contracts(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
) -> None:
    """Evaluate active PersonalSoulContracts for Legal Loopholes, Mercy Redemption, or Collection."""
    active_scs = _active_soul_contracts(world)
    if not active_scs:
        return
    mercy_lord = pick_archangel(world, rng, prefer_aspect="MERCY")
    for sc in active_scs:
        if sc.status != "ACTIVE":
            continue
        char = world.characters.get(sc.character_id)
        if char is None or not char.alive:
            sc.status = "COLLECTED"
            sc.resolved_year = world.year
            sc.resolution_note = "Claimed after mortal passing."
            continue

        # 1. Legal Loophole escape (cunning / deceitful / just / patient — boosted if Archdevil was deposed!)
        intrigue = char.skills.get("intrigue", 45) / 100.0
        learning = char.skills.get("learning", 45) / 100.0
        cleverness = 0.55 * intrigue + 0.45 * learning
        if "deceitful" in char.personality_traits or "just" in char.personality_traits:
            cleverness += 0.16
        if "patient" in char.personality_traits:
            cleverness += 0.08
        if cleverness >= sc.loophole_difficulty and rng.random() < 0.24:
            sc.status = "LOOPHOLE_BROKEN"
            sc.resolved_year = world.year
            sc.resolution_note = "Outwitted infernal clauses via a legal loophole."
            char.planar_mark = None
            char.reputation = round(min(100.0, char.reputation + 14.0), 1)
            lord = world.planar_lords.get(sc.lord_id)
            if lord:
                lord.power = round(max(20.0, lord.power - 3.0), 1)
                _append_lord_history(lord, f"Y{world.year}: Outwitted by {char.name} via contract loophole")
            emit(
                "SOUL_CONTRACT_LOOPHOLE",
                6,
                f"INFERNAL LOOPHOLE: Exploiting a razor-thin clause in the fine print, {char.name} of House {char.house} "
                f"voided their Soul Contract with Archdevil {sc.lord_name} while keeping their gains!",
                [char.id],
                char.settlement_id,
            )
            continue

        # 2. Mercy Archangel Redemption
        home = world.settlements.get(char.settlement_id) if char.settlement_id else None
        if mercy_lord and home and home.alive and (home.angelic_sanctuary_until >= world.year or home.faith_level >= 70.0):
            if rng.random() < 0.14:
                sc.status = "REDEEMED"
                sc.resolved_year = world.year
                sc.resolution_note = f"Redeemed by Mercy Archangel {mercy_lord.name}."
                char.planar_mark = "ANGELIC_CHAMPION"
                char.planar_patron_id = mercy_lord.id
                char.planar_patron_name = mercy_lord.name
                _append_lord_history(mercy_lord, f"Y{world.year}: Redeemed {char.name} from {sc.lord_name}")
                emit(
                    "SOUL_CONTRACT_REDEEMED",
                    6,
                    f"SOUL REDEEMED: Mercy Archangel {mercy_lord.name} shattered {char.name} of House {char.house}'s "
                    f"infernal debt to {sc.lord_name} in {home.name}, turning them toward redemption!",
                    [char.id],
                    home.id,
                )
                continue

        # 3. Contract Due -> Soul Collection!
        if world.year >= sc.due_year:
            sc.status = "COLLECTED"
            sc.resolved_year = world.year
            sc.resolution_note = f"Contract matured; soul collected by {sc.lord_name}."
            lord = world.planar_lords.get(sc.lord_id)
            if lord:
                lord.souls_claimed += 1
                lord.power = round(min(100.0, lord.power + 3.5), 1)
                _append_lord_history(lord, f"Y{world.year}: Collected overdue soul of {char.name}")
            if not char.is_lich:
                kill_char_fn(char, f"soul collected by Archdevil {sc.lord_name} upon contract maturity")
            else:
                char.reputation = round(max(-100.0, char.reputation - 20.0), 1)
            emit(
                "SOUL_COLLECTED",
                7,
                f"INFERNAL COLLECTION: The contract matured! Archdevil {sc.lord_name} claimed the pledged soul of "
                f"{char.name} of House {char.house} ({sc.boon_summary})!",
                [char.id],
                char.settlement_id,
            )


def _step_personal_temptations(
    world: World,
    living_char_ids: set[int],
    rng: random.Random,
    emit: EmitFn,
) -> None:
    """Connect mortal Ambitions, Personality Traits & Complexes/Flaws to Devils, Demons, and Angels."""
    active_contracts = sum(1 for sc in world.soul_contracts.values() if sc.status == "ACTIVE")
    ruler_ids = {s.ruler_id for s in world.living_settlements() if s.ruler_id is not None}

    candidates: list[Character] = []
    for cid in sorted(living_char_ids):
        c = world.characters.get(cid)
        if c is None or not c.alive or c.age < 18:
            continue
        if cid in ruler_ids or c.ambition_status == "ACTIVE" or c.flaws:
            candidates.append(c)
    if not candidates:
        return
    # Deterministic bounded sample (at most 16 mortal candidates per 5y tick)
    candidates.sort(key=lambda ch: (0 if ch.id in ruler_ids else 1, -ch.trait("ambition"), ch.id))
    pool = candidates[:16]

    for c in pool:
        home = world.settlements.get(c.settlement_id) if c.settlement_id is not None else None
        if home is None or not home.alive:
            continue
        flaw_set = set(c.flaws)
        pt_set = set(c.personality_traits)

        # A. Fallen Zealot Tyrant check for already-blessed Angelic Champions / Chosen with HUBRIS / GOD_COMPLEX
        if (c.planar_mark == "ANGELIC_CHAMPION" or c.is_chosen) and c.planar_mark != "FALLEN_ZEALOT":
            if ("HUBRIS" in flaw_set or "GOD_COMPLEX" in flaw_set or "arrogant" in pt_set) and rng.random() < 0.045:
                c.planar_mark = "FALLEN_ZEALOT"
                home.divine_tyranny_until = max(home.divine_tyranny_until, world.year + 25)
                home.divine_tyranny_lord = f"Fallen Zealot {c.name}"
                home.zealotry = round(min(100.0, home.zealotry + 30.0), 1)
                home.trade_unrest = round(min(100.0, home.trade_unrest + 20.0), 1)
                world.divine_tyrannies_count += 1
                emit(
                    "FALLEN_ZEALOT_TYRANT",
                    7,
                    f"FALLEN ZEALOT: Blinded by hubris, blessed champion {c.name} of House {c.house} twisted sacred "
                    f"authority into ruthless Divine Tyranny over {home.name}!",
                    [c.id],
                    home.id,
                )
                continue

        if c.planar_mark is not None:
            continue

        # B. Archdevil Personal Soul Contract Temptation
        devil_tempted = (
            c.ambition_id in ("USURP_POWER", "SEEK_IMMORTALITY", "HOARD_WEALTH", "RELIC_COLLECTOR")
            or "INFERIORITY_COMPLEX" in flaw_set
            or "DEATH_OBSESSED" in flaw_set
            or "greedy" in pt_set
            or "deceitful" in pt_set
        )
        if devil_tempted and active_contracts < 10 and rng.random() < 0.028:
            devil = pick_archdevil(world, rng)
            if devil is not None:
                boon_map = {
                    "USURP_POWER": ("POWER_COUP", "Shadow conspiracy & +35% Usurpation surge", "Bloodline taint & soul debt"),
                    "SEEK_IMMORTALITY": ("IMMORTAL_LORE", "Forbidden longevity secrets & +35% Immortality surge", "Withered faith & soul debt"),
                    "HOARD_WEALTH": ("GOLD_MONOPOLY", "Infernal gold bullion (+150 wealth) & +35% Coin surge", "Cursed avarice & soul debt"),
                }
                b_type, b_sum, c_sum = boon_map.get(
                    c.ambition_id or "",
                    ("WAR_MIGHT", "Infernal backing (+30% Ambition progress & +8 Intrigue)", "Pledged soul upon maturity"),
                )
                sc_id = world.allocate_soul_contract_id()
                contract = PersonalSoulContract(
                    id=sc_id,
                    character_id=c.id,
                    character_name=c.name,
                    house=c.house,
                    settlement_id=home.id,
                    lord_id=devil.id,
                    lord_name=devil.name,
                    signed_year=world.year,
                    due_year=world.year + rng.randint(20, 35),
                    boon_type=b_type,
                    boon_summary=b_sum,
                    curse_summary=c_sum,
                    loophole_difficulty=round(clamp(0.48 + devil.rank_order * 0.035, 0.45, 0.82), 2),
                    status="ACTIVE",
                )
                world.soul_contracts[sc_id] = contract
                c.planar_mark = "SOUL_BOUND"
                c.planar_patron_id = devil.id
                c.planar_patron_name = f"{devil.name} ({devil.faction_aspect})"
                if c.ambition_status == "ACTIVE":
                    c.ambition_progress = round(min(98.0, c.ambition_progress + 32.0), 1)
                c.personal_wealth += 150.0 if b_type == "GOLD_MONOPOLY" else 40.0
                c.skills["intrigue"] = min(100, c.skills.get("intrigue", 45) + 8)
                devil.contracts_brokered += 1
                _append_lord_history(devil, f"Y{world.year}: Bound {c.name} of House {c.house} in Soul Contract #{sc_id}")
                active_contracts += 1
                emit(
                    "SOUL_CONTRACT_SIGNED",
                    6,
                    f"PERSONAL SOUL CONTRACT: Driven by ambition in {home.name}, {c.name} of House {c.house} ({c.role.title()}) "
                    f"struck a secret soul-pact with Archdevil {devil.name} ({devil.faction_aspect}) for {b_sum}!",
                    [c.id],
                    home.id,
                )
                continue

        # C. Demon Whisper -> Abyssal Cult Leader
        demon_tempted = (
            "BLOODLUST" in flaw_set
            or "DECADENT" in flaw_set
            or "sadistic" in pt_set
            or c.ambition_id == "AVENGING_NEMESIS"
        )
        if demon_tempted and (world.fiend_threat >= 12.0 or any(r.active for r in world.abyssal_rifts.values())) and rng.random() < 0.022:
            demon = pick_demon_lord(world, rng)
            if demon is not None:
                c.planar_mark = "ABYSSAL_CULTIST"
                c.planar_patron_id = demon.id
                c.planar_patron_name = f"{demon.name} ({demon.epithet})"
                home.is_apocalyptic_cult = True
                home.apocalyptic_cult_name = f"Cult of {demon.name}"
                home.faith_level = round(max(0.0, home.faith_level - 18.0), 1)
                _append_lord_history(demon, f"Y{world.year}: Corrupted {c.name} into Cult Leader at {home.name}")
                emit(
                    "DEMON_CULT_AWAKENED",
                    6,
                    f"ABYSSAL WHISPERS: Seduced by Demon Lord {demon.name}, {c.name} of House {c.house} established "
                    f"the Cult of {demon.name} inside {home.name}!",
                    [c.id],
                    home.id,
                )
                continue

        # D. Angelic Blessing -> Paladin / Angelic Champion
        angel_worthy = (
            "MESSIAH_COMPLEX" in flaw_set
            or "MARTYR_COMPLEX" in flaw_set
            or "zealous" in pt_set
            or "just" in pt_set
            or c.ambition_id == "DIVINE_HERALD"
        ) and not home.has_infernal_pact and not home.is_apocalyptic_cult
        if angel_worthy and rng.random() < 0.022:
            prefer = "PURGE" if ("zealous" in pt_set or "MESSIAH_COMPLEX" in flaw_set) else "MERCY"
            angel = pick_archangel(world, rng, prefer_aspect=prefer)
            if angel is not None:
                c.planar_mark = "ANGELIC_CHAMPION"
                c.planar_patron_id = angel.id
                c.planar_patron_name = f"{angel.name} ({angel.faction_aspect})"
                c.reputation = round(min(100.0, c.reputation + 15.0), 1)
                c.level = min(20, c.level + 1)
                from simworld.abilities import ensure_subclass

                ensure_subclass(world, c)
                _append_lord_history(angel, f"Y{world.year}: Blessed {c.name} of House {c.house} as Champion")
                emit(
                    "ANGELIC_CHAMPION_BLESSED",
                    6,
                    f"ANGELIC BLESSING: Archangel {angel.name} ({angel.faction_aspect}) anointed {c.name} of House {c.house} "
                    f"in {home.name} as an Angelic Champion against the encroaching dark!",
                    [c.id],
                    home.id,
                )


def update_planar_politics_and_temptations_5y(
    world: World,
    living_char_ids: set[int],
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
    spawn_char_fn: SpawnCharFn | None = None,
) -> None:
    """5-year bounded planar tick: Nine Hells politics, Abyssal chaos, Celestial schism & mortal temptations."""
    if world.year % 5 != 0:
        return
    initialize_planar_lords(world)
    _step_nine_hells_politics(world, rng, emit)
    _step_abyssal_chaos(world, rng, emit, spawn_char_fn)
    _step_celestial_politics(world, rng, emit)
    _resolve_due_soul_contracts(world, rng, emit, kill_char_fn)
    _step_personal_temptations(world, living_char_ids, rng, emit)
