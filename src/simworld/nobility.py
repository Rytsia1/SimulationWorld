"""Noble Houses & Court Intrigue: Marriage Alliances, Inheritance Claims, Regency, Succession Disputes & Regicide."""

from __future__ import annotations

import random
from typing import Callable

from simworld.diplomacy import get_or_create_relation
from simworld.maritime import can_reach
from simworld.models import (
    Character,
    DiplomacyStatus,
    Faction,
    InheritanceClaim,
    NobleHouse,
    Settlement,
    World,
)
from simworld.races import get_race_spec
from simworld.worldgen import clamp, generate_house_name

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]
KillCharFn = Callable[[Character, str], None]
DeclareWarFn = Callable[[World, Faction, Faction, str, random.Random, EmitFn], object]

_REGENT_NAMES: tuple[str, ...] = (
    "Aldous", "Beatrix", "Corvus", "Evelyn", "Godfrey", "Isolde",
    "Lucian", "Margery", "Oswin", "Rowena", "Soren", "Vivienne",
)

_DYNASTY_MOTTOS: tuple[str, ...] = (
    "Honor Through Endurance",
    "By Blade and Charter",
    "From Ash We Rise",
    "Ever Vigilant, Never Broken",
    "Crown, Kin, and Covenant",
    "Blood Remembers the Oath",
    "Through Storm and Starlight",
    "Stone Holds, Steel Prevails",
    "Wealth Follows Wisdom",
    "First in the Breach",
    "Roots Deep, Branches High",
    "Light Against the Long Night",
)

_HERALDRY_FIELDS: tuple[str, ...] = ("Argent", "Azure", "Gules", "Sable", "Vert", "Or", "Purpure")
_HERALDRY_CHARGES: tuple[str, ...] = (
    "Crowned Wyrm", "Iron Tower", "Golden Stag", "Twin Oars", "Starlit Oak",
    "Crossed Halberds", "Silver Compass", "Obsidian Anvil", "Crescent Hawk", "Radiant Sun",
)


def _deterministic_house_identity(house_name: str) -> tuple[str, str]:
    h = sum((idx + 1) * ord(ch) for idx, ch in enumerate(house_name))
    motto = _DYNASTY_MOTTOS[h % len(_DYNASTY_MOTTOS)]
    f1 = _HERALDRY_FIELDS[h % len(_HERALDRY_FIELDS)]
    f2 = _HERALDRY_FIELDS[(h // 7 + 2) % len(_HERALDRY_FIELDS)]
    if f2 == f1:
        f2 = _HERALDRY_FIELDS[(h + 1) % len(_HERALDRY_FIELDS)]
    charge = _HERALDRY_CHARGES[(h // 13) % len(_HERALDRY_CHARGES)]
    return motto, f"{f1} Field, {f2} {charge}"


def ensure_noble_house(
    world: World,
    house_name: str,
    race: str = "Human",
    founded_year: int | None = None,
    *,
    founder_id: int | None = None,
    parent_house_name: str | None = None,
) -> NobleHouse:
    """Ensure a first-class NobleHouse entry exists with motto, heraldry, bloodline & cadet branch metadata."""
    if not house_name:
        house_name = "Commonborn"
    existing = world.noble_houses.get(house_name)
    if existing is not None:
        if existing.founder_id is None and founder_id is not None:
            existing.founder_id = founder_id
        if existing.head_id is None and founder_id is not None:
            existing.head_id = founder_id
        if existing.parent_house_name is None and parent_house_name is not None:
            existing.parent_house_name = parent_house_name
        return existing
    fy = founded_year if founded_year is not None else world.house_founding_years.get(house_name, world.year)
    motto, heraldry = _deterministic_house_identity(house_name)
    bloodline: list[str] = []
    if founder_id is not None and founder_id in world.characters:
        bloodline = list(world.characters[founder_id].hereditary_traits)
    elif parent_house_name and parent_house_name in world.noble_houses:
        bloodline = list(world.noble_houses[parent_house_name].bloodline_traits)
    nh = NobleHouse(
        name=house_name,
        race=race,
        founded_year=fy,
        prestige=35.0 if house_name in world.dragonbond_houses else 20.0,
        motto=motto,
        heraldry=heraldry,
        founder_id=founder_id,
        head_id=founder_id,
        bloodline_traits=bloodline,
        parent_house_name=parent_house_name,
        generation_count=1,
    )
    world.noble_houses[house_name] = nh
    return nh


def create_cadet_branch_house(
    world: World,
    parent_house_name: str,
    scion: Character,
    rng: random.Random,
) -> NobleHouse:
    """Step 7.5: Establish a cadet branch NobleHouse linked to parent_house_name when a junior scion founds a colony."""
    existing = set(world.noble_houses.keys()) | set(world.house_founding_years.keys())
    base_stem = parent_house_name[:6]
    suffixes = ("mont", "vale", "crest", "ward", "ford", "mere", "hold", "spire")
    cadet_name = None
    for suf in suffixes:
        cand = f"{base_stem}{suf}"
        if cand not in existing:
            cadet_name = cand
            break
    if cadet_name is None:
        cadet_name = generate_house_name(rng, existing)
    scion.house = cadet_name
    world.house_founding_years.setdefault(cadet_name, max(1, world.year))
    nh = ensure_noble_house(
        world,
        cadet_name,
        race=scion.race,
        founded_year=max(1, world.year),
        founder_id=scion.id,
        parent_house_name=parent_house_name,
    )
    if scion.hereditary_traits and not nh.bloodline_traits:
        nh.bloodline_traits = list(scion.hereditary_traits)
    return nh


def initialize_noble_houses(world: World) -> None:
    """Register all Year-0 ruling houses into world.noble_houses with founders, heads & bloodline traits."""
    for c in sorted(world.characters.values(), key=lambda ch: ch.id):
        if c.house:
            nh = ensure_noble_house(
                world,
                c.house,
                race=c.race,
                founded_year=world.house_founding_years.get(c.house, 1),
                founder_id=c.id if c.role in ("FOUNDER", "RULER") else None,
            )
            if c.role in ("FOUNDER", "RULER") and c.alive:
                nh.head_id = c.id
            if c.hereditary_traits and not nh.bloodline_traits:
                nh.bloodline_traits = list(c.hereditary_traits)


def register_house_rivalry(
    world: World,
    house_a: str,
    house_b: str,
    reason: str,
    emit: EmitFn | None = None,
    settlement_id: int | None = None,
) -> bool:
    """Lock two noble houses into a generational Blood Feud / Rivalry."""
    if not house_a or not house_b or house_a == house_b:
        return False
    nh_a = ensure_noble_house(world, house_a)
    nh_b = ensure_noble_house(world, house_b)
    if house_b in nh_a.rival_houses:
        return False
    nh_a.rival_houses.add(house_b)
    nh_b.rival_houses.add(house_a)
    nh_a.married_houses.discard(house_b)
    nh_b.married_houses.discard(house_a)
    if nh_a.head_id and nh_b.head_id and nh_a.head_id != nh_b.head_id:
        from simworld.characters import RelationshipType, add_or_update_relationship

        add_or_update_relationship(
            world, nh_a.head_id, nh_b.head_id, RelationshipType.RIVAL, f"blood feud ({reason})", strength=75.0
        )
    if emit is not None:
        emit(
            "HOUSE_RIVALRY",
            7,
            f"NOBLE BLOOD FEUD: House {house_a} and House {house_b} swore eternal rivalry after {reason}!",
            [],
            settlement_id,
        )
    return True


def grant_inheritance_claim(
    world: World,
    claimant_house: str,
    target_settlement: Settlement,
    reason: str,
    strength: str = "STRONG",
    duration_years: int = 120,
) -> InheritanceClaim | None:
    """Mint an active InheritanceClaim for claimant_house over target_settlement's throne."""
    if not claimant_house or not target_settlement.alive:
        return None
    for c in world.inheritance_claims.values():
        if (
            c.active
            and c.claimant_house == claimant_house
            and c.target_settlement_id == target_settlement.id
        ):
            c.expires_year = max(c.expires_year, world.year + duration_years)
            return c
    cid = world.allocate_claim_id()
    claim = InheritanceClaim(
        id=cid,
        claimant_house=claimant_house,
        target_settlement_id=target_settlement.id,
        target_faction_id=target_settlement.faction_id,
        origin_year=world.year,
        expires_year=world.year + duration_years,
        strength=strength,
        reason=reason,
        active=True,
    )
    world.inheritance_claims[cid] = claim
    return claim


def forge_marriage_alliance(
    world: World,
    fa: Faction,
    fb: Faction,
    emit: EmitFn,
) -> bool:
    """Seal a royal marriage alliance between fa and fb (+22 diplomacy, reciprocal Inheritance Claims)."""
    if not fa.alive or not fb.alive or fa.id == fb.id or fa.is_planar or fb.is_planar:
        return False
    if not can_reach(world, fa.id, fb.id):
        return False
    ha, hb = fa.ruling_house, fb.ruling_house
    if not ha or not hb or ha == hb:
        return False
    nh_a = ensure_noble_house(world, ha, race=fa.race)
    nh_b = ensure_noble_house(world, hb, race=fb.race)
    if hb in nh_a.married_houses or hb in nh_a.rival_houses:
        return False

    nh_a.married_houses.add(hb)
    nh_b.married_houses.add(ha)
    nh_a.marriages_count += 1
    nh_b.marriages_count += 1
    cap_a = world.settlements.get(fa.capital_settlement_id)
    cap_b = world.settlements.get(fb.capital_settlement_id)
    custom_prestige = 0.0
    custom_note = ""
    if world.cultures and cap_a and cap_a.culture_id:
        from simworld.cultures import get_settlement_culture_modifiers

        custom_prestige = get_settlement_culture_modifiers(world, cap_a)["marriage_prestige"]
        cul_a = world.cultures.get(cap_a.culture_id)
        if cul_a is not None:
            custom_note = f" under {cul_a.marriage_custom}"
    nh_a.prestige = round(min(1000.0, nh_a.prestige + 22.0 + custom_prestige), 1)
    nh_b.prestige = round(min(1000.0, nh_b.prestige + 22.0 + custom_prestige), 1)

    rel = get_or_create_relation(world, fa.id, fb.id)
    rel.score = round(clamp(rel.score + 22.0, -100.0, 100.0), 2)
    rel.grudge = round(max(0.0, rel.grudge - 12.0), 2)

    if cap_b and cap_b.alive:
        grant_inheritance_claim(world, ha, cap_b, f"royal marriage alliance between House {ha} and House {hb}")
    if cap_a and cap_a.alive:
        grant_inheritance_claim(world, hb, cap_a, f"royal marriage alliance between House {hb} and House {ha}")

    # Phase 7: Record interpersonal POLITICAL_ALLY tie & reputation boost between allied rulers
    if fa.ruler_id and fb.ruler_id and fa.ruler_id != fb.ruler_id:
        from simworld.characters import RelationshipType, add_or_update_relationship

        add_or_update_relationship(
            world,
            fa.ruler_id,
            fb.ruler_id,
            RelationshipType.POLITICAL_ALLY,
            f"royal marriage alliance between House {ha} and House {hb}",
            strength=78.0,
        )
        ra = world.characters.get(fa.ruler_id)
        rb = world.characters.get(fb.ruler_id)
        if ra and ra.alive:
            ra.reputation = round(min(100.0, ra.reputation + 6.0), 1)
        if rb and rb.alive:
            rb.reputation = round(min(100.0, rb.reputation + 6.0), 1)

    emit(
        "MARRIAGE_ALLIANCE",
        7,
        f"ROYAL MARRIAGE ALLIANCE: House {ha} ({fa.name}) and House {hb} ({fb.name}) united in royal marriage{custom_note} "
        f"(+22 diplomacy), binding their bloodlines with reciprocal inheritance claims!",
        [cid for cid in (fa.ruler_id, fb.ruler_id) if cid],
        fa.capital_settlement_id,
    )
    from simworld.festivals import celebrate_royal_wedding

    celebrate_royal_wedding(world, fa, fb, emit)
    return True


def _adult_age_for_subrace(subrace_id: str) -> int:
    spec = get_race_spec(subrace_id)
    return max(16, min(40, int(spec.lifespan_min * 0.22)))


def begin_regency_if_minor(
    world: World,
    s: Settlement,
    heir: Character,
    rng: random.Random,
    emit: EmitFn,
) -> bool:
    """If an inheriting ruler is below racial adulthood age, appoint a Court Regent."""
    adult_age = _adult_age_for_subrace(heir.subrace_id)
    if heir.is_lich or heir.age >= adult_age:
        s.regent_name = None
        s.regent_house = None
        s.regent_ambition = 0.0
        s.regency_until_age = 0
        return False

    regent_name = rng.choice(_REGENT_NAMES)
    # 55% chance regent is from a rival/cadet noble house at court (high intrigue potential!)
    existing_houses = set(world.house_founding_years.keys())
    if rng.random() < 0.55:
        regent_house = generate_house_name(rng, existing_houses)
    else:
        regent_house = heir.house
    s.regent_name = regent_name
    s.regent_house = regent_house
    s.regent_ambition = round(clamp(rng.uniform(0.25, 0.94), 0.1, 0.98), 2)
    s.regency_until_age = adult_age

    emit(
        "REGENCY_BEGUN",
        6,
        f"COURT REGENCY: Young heir {heir.name} of House {heir.house} (age {heir.age}) ascended in {s.name}; "
        f"Lord Regent {regent_name} of House {regent_house} assumed stewardship until age {adult_age}.",
        [heir.id],
        s.id,
    )
    return True


def check_foreign_inheritance_claim_on_extinction(
    world: World,
    s: Settlement,
    old_house: str | None,
    rng: random.Random,
    emit: EmitFn,
    declare_war_fn: DeclareWarFn,
) -> Faction | None:
    """
    When a settlement's ruling dynasty dies without an heir, check if a living foreign Noble House
    holds an active InheritanceClaim over s -> Personal Union (peaceful inheritance) or War of Succession!
    Returns the inheriting Faction if peaceful Personal Union occurred, else None.
    """
    if not s.alive:
        return None
    claims = [
        c
        for c in world.inheritance_claims.values()
        if c.active and not c.pressed and c.target_settlement_id == s.id and world.year <= c.expires_year
    ]
    if not claims:
        return None

    for claim in sorted(claims, key=lambda x: x.id):
        claimant_fac = next(
            (
                f
                for f in world.living_factions()
                if f.ruling_house == claim.claimant_house and f.id != s.faction_id
            ),
            None,
        )
        if claimant_fac is None:
            continue
        cur_fac = world.factions.get(s.faction_id)
        claim.pressed = True
        claim.active = False
        nh = ensure_noble_house(world, claim.claimant_house, race=claimant_fac.race)
        nh.claims_pressed += 1

        rel = get_or_create_relation(world, claimant_fac.id, s.faction_id) if cur_fac else None
        # Peaceful Personal Union if relations are cordial & city isn't the sole capital of a hostile empire
        if rel is not None and rel.score >= 10.0 and rng.random() < 0.45:
            old_fac_name = cur_fac.name if cur_fac else "independent nobles"
            s.faction_id = claimant_fac.id
            nh.prestige = round(min(1000.0, nh.prestige + 40.0), 1)
            emit(
                "INHERITANCE_CLAIMED",
                9,
                f"PERSONAL UNION: With House {old_house or 'Unknown'} extinct in {s.name}, House {claim.claimant_house} "
                f"({claimant_fac.name}) pressed its {claim.reason} and peacefully inherited {s.name} from {old_fac_name}!",
                [claimant_fac.ruler_id] if claimant_fac.ruler_id else [],
                s.id,
            )
            return claimant_fac
        elif cur_fac and cur_fac.alive and rel is not None and rel.status != DiplomacyStatus.AT_WAR:
            declare_war_fn(world, claimant_fac, cur_fac, "war_of_succession", rng, emit)
            register_house_rivalry(world, claim.claimant_house, cur_fac.ruling_house, f"disputed succession of {s.name}", emit, s.id)
            emit(
                "SUCCESSION_DISPUTE",
                8,
                f"WAR OF SUCCESSION: Disputing the vacant throne of {s.name}, House {claim.claimant_house} "
                f"({claimant_fac.name}) marched against {cur_fac.name} to enforce its inheritance claim!",
                [cid for cid in (claimant_fac.ruler_id, cur_fac.ruler_id) if cid],
                s.id,
            )
            return None
    return None


def handle_succession_dispute_among_heirs(
    world: World,
    s: Settlement,
    new_ruler: Character,
    other_heirs: list[Character],
    rng: random.Random,
    emit: EmitFn,
) -> None:
    """If an ambitious sibling/relative loses out on succession, they may spark a court Succession Dispute."""
    if not other_heirs or not s.alive:
        return
    rival = max(other_heirs, key=lambda c: c.trait("ambition") + c.trait("cunning"))
    if rival.trait("ambition") < 0.68 or rng.random() > 0.24:
        return

    cadet_house = generate_house_name(rng, set(world.house_founding_years.keys()))
    world.house_founding_years[cadet_house] = world.year
    rival.house = cadet_house
    ensure_noble_house(world, cadet_house, race=rival.race, founded_year=world.year)
    grant_inheritance_claim(world, cadet_house, s, f"disputed bloodline claim of {rival.name}", strength="STRONG")
    register_house_rivalry(world, new_ruler.house, cadet_house, f"the succession dispute of {s.name}", emit, s.id)
    s.trade_unrest = round(min(100.0, s.trade_unrest + 20.0), 1)
    emit(
        "SUCCESSION_DISPUTE",
        7,
        f"SUCCESSION DISPUTE: Passed over for the throne of {s.name}, ambitious claimant {rival.name} broke away "
        f"to found cadet House {cadet_house} with a rival inheritance claim against {new_ruler.name} of House {new_ruler.house}!",
        [new_ruler.id, rival.id],
        s.id,
    )


def _step_active_regencies(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
    spawn_char_fn: Callable[..., Character],
) -> None:
    """Resolve active court Regencies: peaceful handoff at adulthood OR ambitious Regent Usurpation!"""
    for s in sorted(world.living_settlements(), key=lambda st: st.id):
        if not s.regent_name or s.ruler_id is None:
            continue
        ruler = world.characters.get(s.ruler_id)
        if not ruler or not ruler.alive or ruler.is_lich:
            s.regent_name = None
            s.regent_house = None
            s.regency_until_age = 0
            continue

        if ruler.age >= s.regency_until_age:
            old_regent = s.regent_name
            s.regent_name = None
            s.regent_house = None
            s.regent_ambition = 0.0
            s.regency_until_age = 0
            emit(
                "REGENCY_ENDED",
                5,
                f"COMING OF AGE: Reaching age {ruler.age}, {ruler.name} of House {ruler.house} ended Lord Regent "
                f"{old_regent}'s stewardship and assumed full rule of {s.name}.",
                [ruler.id],
                s.id,
            )
            from simworld.festivals import celebrate_royal_coronation

            celebrate_royal_coronation(world, s, ruler, emit, from_regency=True)
            continue

        # Ambitious Regent Usurpation check!
        if s.regent_ambition >= 0.72 and rng.random() < clamp((s.regent_ambition - 0.65) * 0.25, 0.02, 0.14):
            usurper_house = s.regent_house or generate_house_name(rng, set(world.house_founding_years.keys()))
            world.house_founding_years.setdefault(usurper_house, world.year)
            ensure_noble_house(world, usurper_house, race=s.race, founded_year=world.year)
            victim_house = ruler.house
            regent_label = s.regent_name
            kill_char_fn(ruler, f"deposed and slain in a palace usurpation by Lord Regent {regent_label}")

            usurper = spawn_char_fn(
                world,
                house=usurper_house,
                subrace_id=s.subrace_id,
                age=rng.randint(32, 48),
                parent_id=None,
                settlement_id=s.id,
                role="RULER",
                rng=rng,
            )
            usurper.name = regent_label
            s.ruler_id = usurper.id
            s.regent_name = None
            s.regent_house = None
            s.regent_ambition = 0.0
            s.regency_until_age = 0
            register_house_rivalry(world, victim_house, usurper_house, f"usurpation of {s.name}", emit, s.id)
            emit(
                "REGENT_USURPATION",
                8,
                f"REGENT USURPATION: Betraying their oath in {s.name}, Lord Regent {usurper.name} of House "
                f"{usurper_house} slew young {ruler.name} (House {victim_house}) and seized the crown!",
                [usurper.id, ruler.id],
                s.id,
            )


def _step_court_assassinations(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
) -> None:
    """Rival Noble Houses & cunning schemers plot court assassinations (boosted by Assassin Brotherhood!)."""
    living_factions = sorted(world.living_factions(), key=lambda f: f.id)
    if len(living_factions) < 2 or rng.random() > 0.16:
        return

    # Check if an Assassin Brotherhood chapter boosts plots
    assassin_cities: set[int] = set()
    for g in world.guilds.values():
        if g.active and g.guild_type == "ASSASSIN_BROTHERHOOD":
            assassin_cities |= g.territory_settlement_ids

    for plotter_fac in living_factions:
        p_ruler = world.characters.get(plotter_fac.ruler_id) if plotter_fac.ruler_id else None
        if not p_ruler or not p_ruler.alive or p_ruler.trait("cunning") < 0.64:
            continue
        nh_p = ensure_noble_house(world, plotter_fac.ruling_house, race=plotter_fac.race)

        # Pick a rival-house or deeply hostile target faction
        targets = [
            f
            for f in living_factions
            if f.id != plotter_fac.id
            and (
                f.ruling_house in nh_p.rival_houses
                or get_or_create_relation(world, plotter_fac.id, f.id).score <= -45.0
            )
        ]
        if not targets:
            continue
        t_fac = rng.choice(targets)
        t_ruler = world.characters.get(t_fac.ruler_id) if t_fac.ruler_id else None
        if not t_ruler or not t_ruler.alive or t_ruler.is_lich or t_ruler.is_chosen:
            continue

        cap = world.settlements.get(t_fac.capital_settlement_id)
        if not cap or not cap.alive:
            continue

        nh_p.assassinations_plotted += 1
        guild_boost = 0.22 if cap.id in assassin_cities else 0.0
        success_prob = clamp(0.24 + (p_ruler.trait("cunning") - t_ruler.trait("cunning")) * 0.45 + guild_boost, 0.12, 0.68)

        if rng.random() < success_prob:
            kill_char_fn(t_ruler, f"poisoned in a court assassination plotted by House {plotter_fac.ruling_house}")
            register_house_rivalry(world, plotter_fac.ruling_house, t_fac.ruling_house, f"the poisoning of {t_ruler.name}", emit, cap.id)
            emit(
                "COURT_ASSASSINATION",
                9,
                f"COURT ASSASSINATION: Agents of House {plotter_fac.ruling_house} ({plotter_fac.name}) poisoned "
                f"{t_ruler.name} of House {t_fac.ruling_house} inside the royal court of {cap.name}!",
                [p_ruler.id, t_ruler.id],
                cap.id,
            )
        else:
            rel = get_or_create_relation(world, plotter_fac.id, t_fac.id)
            rel.score = round(clamp(rel.score - 28.0, -100.0, 100.0), 2)
            rel.grudge = round(rel.grudge + 22.0, 2)
            register_house_rivalry(world, plotter_fac.ruling_house, t_fac.ruling_house, f"a foiled assassination in {cap.name}", emit, cap.id)
            emit(
                "ASSASSINATION_FOILED",
                6,
                f"PLOT EXPOSED: Guards in {cap.name} foiled a court assassination attempt by House "
                f"{plotter_fac.ruling_house} against {t_ruler.name} of House {t_fac.ruling_house}!",
                [p_ruler.id, t_ruler.id],
                cap.id,
            )
        break


def update_court_intrigue_5y(
    world: World,
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
    spawn_char_fn: Callable[..., Character],
    declare_war_fn: DeclareWarFn,
) -> None:
    """Every 5 years: resolve Regencies, arrange Marriage Alliances, press Inheritance Claims & plot Court Intrigue."""
    if world.year % 5 != 0:
        return

    # 1. Sync house extinctions & expire old claims
    for hname, ext_yr in world.house_extinction_years.items():
        if hname in world.noble_houses and world.noble_houses[hname].extinct_year is None:
            world.noble_houses[hname].extinct_year = ext_yr
    for fac in world.living_factions():
        nh = ensure_noble_house(world, fac.ruling_house, race=fac.race)
        nh.prestige = round(min(1000.0, nh.prestige + 1.5 + (3.0 if fac.ruling_house in world.dragonbond_houses else 0.0)), 1)
    for claim in world.inheritance_claims.values():
        if claim.active and world.year > claim.expires_year:
            claim.active = False

    # 2. Active Regencies (adulthood or Regent Usurpation)
    _step_active_regencies(world, rng, emit, kill_char_fn, spawn_char_fn)

    # 3. Marriage Alliances between cordial factions
    factions = sorted(world.living_factions(), key=lambda f: f.id)
    if len(factions) >= 2 and rng.random() < 0.22:
        pairs: list[tuple[Faction, Faction]] = []
        for i in range(len(factions)):
            for j in range(i + 1, len(factions)):
                fa, fb = factions[i], factions[j]
                if fa.ruling_house == fb.ruling_house:
                    continue
                rel = get_or_create_relation(world, fa.id, fb.id)
                if rel.status in (DiplomacyStatus.NEUTRAL, DiplomacyStatus.ALLIED) and rel.score >= 15.0:
                    nh_a = ensure_noble_house(world, fa.ruling_house, race=fa.race)
                    if fb.ruling_house not in nh_a.married_houses and fb.ruling_house not in nh_a.rival_houses:
                        pairs.append((fa, fb))
        if pairs:
            fa, fb = rng.choice(pairs)
            forge_marriage_alliance(world, fa, fb, emit)

    # 4. Ambitious claimants press Inheritance Claims into Wars of Succession
    active_wars = sum(1 for w in world.wars.values() if w.active)
    if active_wars < 4 and rng.random() < 0.14:
        for claim in sorted(world.inheritance_claims.values(), key=lambda c: c.id):
            if not claim.active or claim.pressed:
                continue
            target_s = world.settlements.get(claim.target_settlement_id)
            if not target_s or not target_s.alive:
                claim.active = False
                continue
            claimant_fac = next(
                (f for f in factions if f.ruling_house == claim.claimant_house and f.id != target_s.faction_id),
                None,
            )
            target_fac = world.factions.get(target_s.faction_id)
            if not claimant_fac or not target_fac or not target_fac.alive:
                continue
            c_ruler = world.characters.get(claimant_fac.ruler_id) if claimant_fac.ruler_id else None
            if not c_ruler or not c_ruler.alive or c_ruler.trait("ambition") < 0.62:
                continue
            rel = get_or_create_relation(world, claimant_fac.id, target_fac.id)
            if rel.status in (DiplomacyStatus.AT_WAR, DiplomacyStatus.TRUCE, DiplomacyStatus.ALLIED):
                continue
            claim.pressed = True
            claim.active = False
            nh = ensure_noble_house(world, claim.claimant_house, race=claimant_fac.race)
            nh.claims_pressed += 1
            declare_war_fn(world, claimant_fac, target_fac, "war_of_succession", rng, emit)
            register_house_rivalry(world, claim.claimant_house, target_fac.ruling_house, f"the War of Succession over {target_s.name}", emit, target_s.id)
            emit(
                "SUCCESSION_DISPUTE",
                8,
                f"CLAIM PRESSED: Ambitious {c_ruler.name} of House {claim.claimant_house} ({claimant_fac.name}) "
                f"launched a War of Succession against {target_fac.name} to claim {target_s.name}!",
                [cid for cid in (c_ruler.id, target_fac.ruler_id) if cid],
                target_s.id,
            )
            break

    # 5. Court Assassinations
    _step_court_assassinations(world, rng, emit, kill_char_fn)


# ------------------------------------------------------------------
# Fast O(1) Diplomacy & Snapshot Helpers
# ------------------------------------------------------------------
def get_house_diplomacy_offset(world: World, house_a: str, house_b: str) -> float:
    """Marriage Alliances (+18) and Rival Noble Houses (-20) shape cross-generational diplomacy."""
    if not house_a or not house_b or house_a == house_b or not world.noble_houses:
        return 0.0
    nh_a = world.noble_houses.get(house_a)
    if nh_a is None:
        return 0.0
    if house_b in nh_a.rival_houses:
        return -20.0
    if house_b in nh_a.married_houses:
        return 18.0
    return 0.0


def get_settlement_court_snapshot_fields(
    world: World, s: Settlement, house_name: str
) -> tuple[list[str], list[str], int]:
    """Return (married_houses, rival_houses, active_claims_on_settlement)."""
    nh = world.noble_houses.get(house_name)
    married = sorted(nh.married_houses)[:4] if nh else []
    rivals = sorted(nh.rival_houses)[:4] if nh else []
    claims = sum(
        1
        for c in world.inheritance_claims.values()
        if c.active and c.target_settlement_id == s.id
    )
    return married, rivals, claims
