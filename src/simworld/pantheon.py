"""10-Domain Forgotten Realms-Inspired Pantheon, Faith Schisms, Mortal Ascension & Apocalyptic Cults."""

from __future__ import annotations

import json
import math
import random
from pathlib import Path
from typing import Callable

from simworld.models import Biome, Character, DeityState, Faction, Settlement, World
from simworld.races import get_race_spec
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]

RANK_WEIGHT: dict[str, float] = {
    "GREATER": 1.00,
    "INTERMEDIATE": 0.72,
    "LESSER": 0.45,
    "DEMIGOD": 0.22,
    "FORGOTTEN": 0.00,
}

BIOME_FAITH_PREFERENCE: dict[Biome, tuple[str, ...]] = {
    Biome.FOREST: ("NATURE", "KNOWLEDGE", "LIFE"),
    Biome.UNDERGROUND: ("FORGE", "DARKNESS", "DEATH"),
    Biome.COASTAL: ("TEMPEST", "TRICKERY", "LIGHT"),
    Biome.PLAINS: ("LIFE", "LIGHT", "WAR"),
    Biome.VOLCANIC: ("FORGE", "WAR", "TEMPEST"),
    Biome.TUNDRA: ("DEATH", "WAR", "NATURE"),
}

ZEALOT_SCHISM_SECTS: frozenset[str] = frozenset({
    "Order of the Blazing Pyre",
    "The Thorn-Reclaimers",
    "The Storm-Callers",
    "The Red Vanguard",
    "The Whispering Knife",
    "The Ash-Reapers",
    "The Night-Eaters",
})


def _load_pantheon_config() -> tuple[list[dict[str, object]], tuple[str, ...]]:
    path = Path(__file__).with_name("pantheon.json")
    raw = json.loads(path.read_text(encoding="utf-8"))
    deities = list(raw.get("deities", []))
    cults = tuple(raw.get("apocalyptic_cult_names", ["Cult of the Broken Sky"]))
    return deities, cults


PANTHEON_RAW, APOCALYPTIC_CULT_NAMES = _load_pantheon_config()
PANTHEON_CONFIG_BY_ID: dict[str, dict[str, object]] = {str(d["id"]): d for d in PANTHEON_RAW}
ALL_DOMAIN_IDS: tuple[str, ...] = tuple(str(d["id"]) for d in PANTHEON_RAW)


def _rank_from_share(share: float, count: int) -> str:
    if count <= 0 or share <= 0.0:
        return "FORGOTTEN"
    if share >= 0.18:
        return "GREATER"
    if share >= 0.08:
        return "INTERMEDIATE"
    if share >= 0.02:
        return "LESSER"
    return "DEMIGOD"


def _pick_faith_for_settlement(
    world: World,
    s: Settlement,
    rng: random.Random,
    used_domains: set[str] | None = None,
) -> str:
    """Choose a lore-fitting starting deity using preferred_races + biome synergy (encouraging wide spread)."""
    if s.subrace_id == "aasimar":
        return "LIGHT"
    if s.subrace_id == "half_orc":
        return "WAR"
    if s.subrace_id == "tiefling":
        return rng.choice(("TRICKERY", "DEATH", "DARKNESS"))

    spec = get_race_spec(s.subrace_id)
    race_keys: list[str] = [s.subrace_id]
    if spec.race == "Dragonborn" and spec.alignment_group:
        race_keys.append(f"dragonborn_{spec.alignment_group.lower()}")

    scored: list[tuple[float, str]] = []
    biome_prefs = BIOME_FAITH_PREFERENCE.get(s.biome, ("LIGHT", "LIFE", "WAR"))
    for did in ALL_DOMAIN_IDS:
        cfg = PANTHEON_CONFIG_BY_ID[did]
        pref_races = list(cfg.get("preferred_races", []))
        score = 0.0
        for rk in race_keys:
            if rk in pref_races:
                score += 3.2 - 0.5 * pref_races.index(rk)
                break
        if did in biome_prefs:
            score += 2.2 - 0.5 * biome_prefs.index(did)
        if used_domains is not None and did not in used_domains:
            score += 2.6  # encourage broad Year-0 coverage across all 10 domains
        score += rng.uniform(0.0, 0.9)
        scored.append((score, did))
    scored.sort(key=lambda item: item[0], reverse=True)
    return scored[0][1]


def initialize_pantheon(world: World, rng: random.Random) -> None:
    """Populate all 10 deities on World and assign initial faiths to Year-0 settlements."""
    world.pantheon.clear()
    for cfg in PANTHEON_RAW:
        did = str(cfg["id"])
        world.pantheon[did] = DeityState(
            id=did,
            name=str(cfg["name"]),
            epithet=str(cfg["epithet"]),
            domain=str(cfg["domain"]),
            alignment=str(cfg["alignment"]),
            preferred_races=tuple(str(r) for r in cfg.get("preferred_races", [])),
            orthodox_sect=str(cfg.get("orthodox_sect", f"Church of {cfg['name']}")),
            passive_modifiers={str(k): float(v) for k, v in dict(cfg.get("passive_modifiers", {})).items()},
        )

    used: set[str] = set()
    for s in sorted(world.living_settlements(), key=lambda st: st.id):
        if s.dominant_faith_id is None:
            fid = _pick_faith_for_settlement(world, s, rng, used_domains=used)
            s.dominant_faith_id = fid
            s.faith_sect = None
            s.faith_devotion = round(clamp(0.58 + rng.uniform(0.0, 0.25), 0.35, 0.92), 3)
            s.is_apocalyptic_cult = False
            s.apocalyptic_cult_name = None
            used.add(fid)

    recompute_pantheon_ranks(world, emit=None)
    for s in world.living_settlements():
        sync_settlement_faith_defense(world, s)


def assign_initial_faith_for_settlement(world: World, s: Settlement, rng: random.Random) -> None:
    """Assign a fitting deity to a newly founded colony or emergent-race settlement."""
    if not world.pantheon:
        return
    if s.dominant_faith_id is None:
        s.dominant_faith_id = _pick_faith_for_settlement(world, s, rng, used_domains=None)
        s.faith_sect = None
        s.faith_devotion = round(clamp(0.55 + rng.uniform(0.0, 0.25), 0.35, 0.90), 3)
        s.is_apocalyptic_cult = False
        s.apocalyptic_cult_name = None
    sync_settlement_faith_defense(world, s)


def recompute_pantheon_ranks(world: World, emit: EmitFn | None = None) -> None:
    """Aggregate living population per dominant_faith_id and update Faith = Power divine ranks."""
    if not world.pantheon:
        return

    counts: dict[str, int] = {did: 0 for did in world.pantheon}
    total_pop = 0
    for s in world.living_settlements():
        total_pop += s.population
        if not s.is_apocalyptic_cult and s.dominant_faith_id in counts:
            counts[s.dominant_faith_id] += s.population

    for did in ALL_DOMAIN_IDS:
        deity = world.pantheon.get(did)
        if deity is None:
            continue
        prev_rank = deity.divine_rank
        cnt = counts.get(did, 0)
        share = (cnt / total_pop) if total_pop > 0 else 0.0
        # Active DEATH devotion surge temporarily amplifies Morvath's effective share
        eff_share = share
        if did == "DEATH" and world.year <= world.death_devotion_surge_until and cnt > 0:
            eff_share = min(1.0, share * 1.45 + 0.04)

        new_rank = _rank_from_share(eff_share, cnt)
        deity.worshiper_count = cnt
        deity.worshiper_share = round(share, 4)
        deity.divine_rank = new_rank
        if share > deity.peak_share:
            deity.peak_share = round(share, 4)
        if RANK_WEIGHT.get(new_rank, 0.0) > RANK_WEIGHT.get(deity.peak_rank, 0.0):
            deity.peak_rank = new_rank

        if prev_rank != "FORGOTTEN" and new_rank == "FORGOTTEN":
            deity.fallen_year = world.year
            if emit is not None:
                emit(
                    "DEITY_FALLEN",
                    9,
                    f"DEITY FALLEN: With no living temples left to speak the sacred rites, "
                    f"{deity.name}, {deity.epithet} ({deity.domain}) faded into silence (FORGOTTEN).",
                    [],
                    None,
                )
        elif prev_rank == "FORGOTTEN" and new_rank != "FORGOTTEN":
            deity.fallen_year = None


def _pick_cult_name(cause: str, deity_forgotten: bool, rng: random.Random) -> str:
    lower = cause.lower()
    if deity_forgotten:
        return "Choir of the Empty Throne"
    if "spore" in lower or "corpse" in lower or "plague" in lower:
        return "Heralds of the Quiet End"
    if "rift" in lower or "volcanic" in lower or "abyss" in lower or "spellplague" in lower:
        return "Cult of the Broken Sky"
    if "dragon" in lower or "wyrm" in lower or "fire" in lower:
        return "The Ash-Borne"
    return rng.choice(APOCALYPTIC_CULT_NAMES)


def handle_mass_casualty_faith_shock(
    world: World,
    s: Settlement,
    loss_fraction: float,
    cause: str,
    rng: random.Random,
    emit: EmitFn,
) -> str | None:
    """
    When a settlement loses >40% population (or suffers a severe Rift/Spore/Catastrophe shock),
    survivors may abandon their deity to form an Apocalyptic Cult — or convert to DEATH (Morvath).
    Returns 'CULT', 'DEATH', or None.
    """
    if not world.pantheon or not s.alive or loss_fraction < 0.40:
        return None

    # Any mass-mortality event fuels Morvath's temporary DEATH devotion surge!
    world.death_devotion_surge_until = max(world.death_devotion_surge_until, world.year + 25)
    death_deity = world.pantheon.get("DEATH")

    if s.is_apocalyptic_cult:
        return None

    # LIFE & LIGHT devotion + urban Temple resist despair somewhat, but severe loss can still shatter faith
    prev_deity = world.pantheon.get(s.dominant_faith_id) if s.dominant_faith_id else None
    deity_forgotten = prev_deity is not None and prev_deity.divine_rank == "FORGOTTEN"
    resist = (0.14 if s.dominant_faith_id in ("LIFE", "LIGHT") and not deity_forgotten else 0.0) + (
        0.12 if "temple" in s.buildings else 0.0
    )
    cult_prob = clamp(0.32 + (loss_fraction - 0.40) * 0.90 + (0.20 if deity_forgotten else 0.0) - resist, 0.15, 0.72)

    roll = rng.random()
    if roll < cult_prob:
        prev_name = prev_deity.name if prev_deity else "their ancient gods"
        cult_name = _pick_cult_name(cause, deity_forgotten, rng)
        s.is_apocalyptic_cult = True
        s.apocalyptic_cult_name = cult_name
        s.cult_born_year = world.year
        s.dominant_faith_id = None
        s.faith_sect = None
        s.faith_devotion = 0.85
        s.zealotry = round(min(100.0, s.zealotry + 35.0), 1)
        sync_settlement_faith_defense(world, s)
        emit(
            "APOCALYPTIC_CULT_BORN",
            9,
            f"APOCALYPTIC CULT BORN: Survivors of {cause} in {s.name} ({s.race}) abandoned {prev_name} "
            f"and raised the banners of {cult_name}!",
            [s.ruler_id] if s.ruler_id else [],
            s.id,
        )
        return "CULT"

    # Secondary chance: traumatized survivors turn to Morvath (DEATH) for solemn order over chaos
    if s.dominant_faith_id != "DEATH" and roll < (cult_prob + 0.24):
        old_name = prev_deity.name if prev_deity else "their old faith"
        s.dominant_faith_id = "DEATH"
        s.faith_sect = None
        s.faith_devotion = 0.78
        sync_settlement_faith_defense(world, s)
        dname = f"{death_deity.name}, {death_deity.epithet}" if death_deity else "Morvath"
        emit(
            "FAITH_CONVERTED",
            7,
            f"SOLEMN CONVERSION: After {cause} scarred {s.name}, its grieving people turned from {old_name} "
            f"to {dname} (DEATH) for order over the dead.",
            [s.ruler_id] if s.ruler_id else [],
            s.id,
        )
        return "DEATH"

    return None


def purge_apocalyptic_cult(
    world: World,
    s: Settlement,
    purifier_label: str,
    new_faith_id: str | None,
    emit: EmitFn,
) -> bool:
    """Cleanse an Apocalyptic Cult settlement via Celestial/Chosen/Party/Conquest and restore worship."""
    if not s.is_apocalyptic_cult or not s.alive:
        return False
    old_cult = s.apocalyptic_cult_name or "an Apocalyptic Cult"
    target_faith = new_faith_id if (new_faith_id in world.pantheon) else "LIGHT"
    deity = world.pantheon.get(target_faith)
    s.is_apocalyptic_cult = False
    s.apocalyptic_cult_name = None
    s.cult_born_year = None
    s.dominant_faith_id = target_faith
    s.faith_sect = None
    s.faith_devotion = 0.68
    s.zealotry = round(max(0.0, s.zealotry - 25.0), 1)
    sync_settlement_faith_defense(world, s)
    emit(
        "FAITH_CONVERTED",
        8,
        f"CULT PURGED: {purifier_label} shattered {old_cult} in {s.name}, restoring worship of "
        f"{deity.name if deity else target_faith} ({target_faith})!",
        [s.ruler_id] if s.ruler_id else [],
        s.id,
    )
    return True


def _check_faith_schisms(world: World, rng: random.Random, emit: EmitFn) -> None:
    """Trigger FAITH_SCHISM when a deity holds >=28% global share and two major cities clash in rivalry or traits."""
    living = world.living_settlements()
    if len(living) < 3:
        return

    for did in ALL_DOMAIN_IDS:
        deity = world.pantheon.get(did)
        if deity is None or deity.worshiper_share < 0.28:
            continue
        if world.year - deity.last_schism_year < 180:
            continue

        cfg = PANTHEON_CONFIG_BY_ID.get(did, {})
        avail_sects = [str(x) for x in cfg.get("schism_sects", []) if str(x) not in deity.schism_sects]
        if not avail_sects:
            continue

        orthodox_towns = [
            s for s in living
            if not s.is_apocalyptic_cult and s.dominant_faith_id == did and s.faith_sect is None
        ]
        if len(orthodox_towns) < 2:
            continue

        # Look for rival cities or opposing ruler traits (empathy vs ambition/zealotry)
        anchor: Settlement | None = None
        for i in range(len(orthodox_towns)):
            sa = orthodox_towns[i]
            ra = world.characters.get(sa.ruler_id) if sa.ruler_id else None
            for j in range(i + 1, len(orthodox_towns)):
                sb = orthodox_towns[j]
                rb = world.characters.get(sb.ruler_id) if sb.ruler_id else None
                is_rival = (sb.id in sa.rivals) or (sa.faction_id != sb.faction_id and sa.zealotry + sb.zealotry >= 35.0)
                trait_clash = False
                if ra and rb and ra.alive and rb.alive:
                    diff_emp = abs(ra.trait("empathy") - rb.trait("empathy"))
                    amb_hi = max(ra.trait("ambition"), rb.trait("ambition")) >= 0.65
                    trait_clash = (diff_emp >= 0.28) and amb_hi
                if is_rival or trait_clash:
                    # Pick the more ambitious/zealous city to lead the breakaway sect
                    sa_score = (ra.trait("ambition") if ra else 0.5) + sa.zealotry * 0.01
                    sb_score = (rb.trait("ambition") if rb else 0.5) + sb.zealotry * 0.01
                    anchor = sa if sa_score >= sb_score else sb
                    break
            if anchor is not None:
                break

        if anchor is None or rng.random() > 0.28:
            continue

        sect_name = avail_sects[0]
        deity.schism_sects.append(sect_name)
        deity.last_schism_year = world.year

        # Split off a cluster of settlements near anchor (up to ~40% of orthodox cities)
        cluster = [anchor]
        others = [s for s in orthodox_towns if s.id != anchor.id]
        others.sort(key=lambda st: math.hypot(st.x - anchor.x, st.y - anchor.y))
        max_split = max(1, len(orthodox_towns) // 2)
        for st in others[: max_split - 1]:
            if st.faction_id == anchor.faction_id or math.hypot(st.x - anchor.x, st.y - anchor.y) <= 22.0:
                cluster.append(st)

        for st in cluster:
            st.faith_sect = sect_name
            st.zealotry = round(min(100.0, st.zealotry + (22.0 if sect_name in ZEALOT_SCHISM_SECTS else 10.0)), 1)

        emit(
            "FAITH_SCHISM",
            8,
            f"FAITH SCHISM: Amid rival ambitions in {anchor.name}, {sect_name} broke away from the "
            f"{deity.orthodox_sect} of {deity.name}, {deity.epithet} ({deity.domain}; {len(cluster)} cities split), "
            f"branding the orthodox temples as heretics!",
            [anchor.ruler_id] if anchor.ruler_id else [],
            anchor.id,
        )
        break


def register_deity(world: World, deity: DeityState) -> bool:
    """Register a deity into world.pantheon after validating against CanonRegistry (if present)."""
    if world.canon_registry is not None:
        from simworld.canon import CanonRegistry, CanonValidator

        if isinstance(world.canon_registry, CanonRegistry):
            res = CanonValidator(world.canon_registry).validate_new_deity(
                deity_id=deity.id,
                name=deity.name,
                domain=deity.domain,
                alignment=deity.alignment,
            )
            if not res.valid:
                return False
    world.pantheon[deity.id] = deity
    return True


def _check_mortal_ascension(world: World, rng: random.Random, emit: EmitFn) -> None:
    """Allow a legendary Mortal Chosen or Lv 14+ arch-hero to claim a FORGOTTEN domain."""
    forgotten = [d for d in world.pantheon.values() if d.divine_rank == "FORGOTTEN"]
    if not forgotten or rng.random() > 0.035:
        return

    candidates: list[tuple[float, Settlement, Character]] = []
    for s in world.living_settlements():
        if s.is_apocalyptic_cult or s.ruler_id is None:
            continue
        r = world.characters.get(s.ruler_id)
        if not r or not r.alive or r.is_lich:
            continue
        if r.is_chosen or r.level >= 14 or r.is_dragon_tamer:
            score = (35.0 if r.is_chosen else 0.0) + r.level * 2.5 + s.faith_level * 0.4
            candidates.append((score, s, r))
    if not candidates:
        return

    candidates.sort(key=lambda item: item[0], reverse=True)
    _, home, hero = candidates[0]
    deity = rng.choice(forgotten)
    new_epithet = f"The Ascended of {home.name}"
    if world.canon_registry is not None:
        from simworld.canon import CanonRegistry, CanonValidator

        if isinstance(world.canon_registry, CanonRegistry):
            res = CanonValidator(world.canon_registry).validate_deity_mutation(
                deity_id=deity.id,
                proposed_changes={
                    "name": hero.name,
                    "epithet": new_epithet,
                    "domain": deity.domain,
                    "alignment": deity.alignment,
                },
                current_rank=deity.divine_rank,
                is_mortal_ascension=True,
                current_deity_count=len(world.pantheon),
            )
            if not res.valid:
                return

    old_name = deity.name
    deity.name = hero.name
    deity.epithet = new_epithet
    deity.ascended_from = f"{hero.name} of House {hero.house} ({hero.race})"
    deity.fallen_year = None
    deity.schism_sects.clear()

    # Convert the ascending hero's faction cities to the reborn domain!
    for st in world.faction_settlements(home.faction_id):
        if not st.is_apocalyptic_cult:
            st.dominant_faith_id = deity.id
            st.faith_sect = None
            st.faith_devotion = 0.92
            sync_settlement_faith_defense(world, st)

    emit(
        "MORTAL_ASCENSION",
        10,
        f"MORTAL ASCENSION: Transcending mortality, {hero.name} of House {hero.house} ({hero.race}, {home.name}) "
        f"claimed the FORGOTTEN {deity.domain} throne of {old_name}, ascending as {deity.name}, {deity.epithet}!",
        [hero.id],
        home.id,
    )


def attempt_ambition_apotheosis(
    world: World,
    home: Settlement,
    hero: Character,
    rng: random.Random,
    emit: EmitFn,
) -> str:
    """Allow a Stage-3 MORTAL_ASCENSION character to claim a FORGOTTEN Pantheon domain (respecting CanonValidator).

    Returns 'DEITY' if they ascended into world.pantheon, else 'DEMIGOD' (when all domains are active or canon-locked).
    """
    if not hero.alive or not home.alive or hero.is_lich or not world.pantheon:
        return "DEMIGOD"
    forgotten = [d for d in world.pantheon.values() if d.divine_rank == "FORGOTTEN"]
    if not forgotten:
        return "DEMIGOD"

    deity = rng.choice(forgotten)
    new_epithet = f"The Ascended of {home.name}"
    if world.canon_registry is not None:
        from simworld.canon import CanonRegistry, CanonValidator

        if isinstance(world.canon_registry, CanonRegistry):
            res = CanonValidator(world.canon_registry).validate_deity_mutation(
                deity_id=deity.id,
                proposed_changes={
                    "name": hero.name,
                    "epithet": new_epithet,
                    "domain": deity.domain,
                    "alignment": deity.alignment,
                },
                current_rank=deity.divine_rank,
                is_mortal_ascension=True,
                current_deity_count=len(world.pantheon),
            )
            if not res.valid:
                return "DEMIGOD"

    old_name = deity.name
    deity.name = hero.name
    deity.epithet = new_epithet
    deity.ascended_from = f"{hero.name} of House {hero.house} ({hero.race})"
    deity.fallen_year = None
    deity.schism_sects.clear()
    hero.is_chosen = True
    hero.chosen_year = hero.chosen_year or world.year

    for st in world.faction_settlements(home.faction_id):
        if not st.is_apocalyptic_cult:
            st.dominant_faith_id = deity.id
            st.faith_sect = None
            st.faith_devotion = 0.94
            sync_settlement_faith_defense(world, st)

    emit(
        "MORTAL_ASCENSION",
        10,
        f"APOTHEOSIS ACHIEVED: Completing their Path to Apotheosis, {hero.name} of House {hero.house} ({hero.race}, {home.name}) "
        f"claimed the FORGOTTEN {deity.domain} throne of {old_name}, ascending as {deity.name}, {deity.epithet}!",
        [hero.id],
        home.id,
    )
    return "DEITY"


def _step_organic_conversions_and_cults(world: World, rng: random.Random, emit: EmitFn) -> None:
    """Organic mission conversions via GREATER faiths / trade routes, plus Apocalyptic Cult spread & decay."""
    living = world.living_settlements()
    if not living:
        return

    greater_ids = {d.id for d in world.pantheon.values() if d.divine_rank == "GREATER"}

    for s in sorted(living, key=lambda st: st.id):
        if s.is_apocalyptic_cult:
            # Spread instability to nearby non-cult settlements
            for other in living:
                if other.id != s.id and not other.is_apocalyptic_cult:
                    if math.hypot(other.x - s.x, other.y - s.y) <= 16.0:
                        other.trade_unrest = round(min(100.0, other.trade_unrest + 3.5), 1)
                        other.faith_devotion = round(max(0.20, other.faith_devotion - 0.02), 3)
            # Slow peaceful recovery after 110+ years of calm if fiend threat is low
            if (
                s.cult_born_year is not None
                and (world.year - s.cult_born_year) >= 110
                and world.fiend_threat < 25.0
                and rng.random() < 0.08
            ):
                new_fid = _pick_faith_for_settlement(world, s, rng)
                purge_apocalyptic_cult(world, s, f"reforming elders of {s.name}", new_fid, emit)
            continue

        # Subtle devotion drift
        if s.dominant_faith_id is None:
            assign_initial_faith_for_settlement(world, s, rng)
        deity = world.pantheon.get(s.dominant_faith_id) if s.dominant_faith_id else None
        if deity and deity.divine_rank == "FORGOTTEN":
            s.faith_devotion = round(max(0.15, s.faith_devotion - 0.06), 3)
        else:
            s.faith_devotion = round(clamp(s.faith_devotion + 0.015, 0.25, 0.96), 3)

        # Organic missionary conversion from an active trade partner or nearby GREATER faith
        if s.dominant_faith_id not in greater_ids and rng.random() < 0.025:
            influencer: Settlement | None = None
            for tr in world.trade_routes.values():
                if tr.status == "ACTIVE" and tr.importer_settlement_id == s.id:
                    exp = world.settlements.get(tr.exporter_settlement_id)
                    if exp and exp.alive and not exp.is_apocalyptic_cult and exp.dominant_faith_id in greater_ids:
                        influencer = exp
                        break
            if influencer is None:
                near = [
                    o for o in living
                    if o.id != s.id
                    and not o.is_apocalyptic_cult
                    and o.dominant_faith_id in greater_ids
                    and math.hypot(o.x - s.x, o.y - s.y) <= 18.0
                ]
                if near:
                    influencer = rng.choice(near)
            if influencer is not None and influencer.dominant_faith_id and influencer.dominant_faith_id != s.dominant_faith_id:
                new_d = world.pantheon.get(influencer.dominant_faith_id)
                old_d = world.pantheon.get(s.dominant_faith_id) if s.dominant_faith_id else None
                s.dominant_faith_id = influencer.dominant_faith_id
                s.faith_sect = influencer.faith_sect
                s.faith_devotion = 0.62
                sync_settlement_faith_defense(world, s)
                emit(
                    "FAITH_CONVERTED",
                    6,
                    f"FAITH CONVERTED: Missionaries from {influencer.name} won the hearts of {s.name}, "
                    f"turning them from {old_d.name if old_d else 'old rites'} to "
                    f"{new_d.name if new_d else s.dominant_faith_id} ({s.dominant_faith_id}).",
                    [s.ruler_id] if s.ruler_id else [],
                    s.id,
                )


def update_pantheon_5y(world: World, rng: random.Random, emit: EmitFn) -> None:
    """Core Pantheon tick (executes every 5 years for fast 10,000-year throughput)."""
    if world.year % 5 != 0 or not world.pantheon:
        return

    recompute_pantheon_ranks(world, emit=emit)
    _check_mortal_ascension(world, rng, emit)
    _check_faith_schisms(world, rng, emit)
    _step_organic_conversions_and_cults(world, rng, emit)
    recompute_pantheon_ranks(world, emit=emit)


def convert_city_on_conquest(
    world: World,
    sacked_city: Settlement,
    winner_faction: Faction,
    rng: random.Random,
    emit: EmitFn,
) -> None:
    """When a city is sacked, victorious zealots/orthodox realms can purge cults or convert the city."""
    if not world.pantheon or not sacked_city.alive:
        return
    win_cap = world.settlements.get(winner_faction.capital_settlement_id)
    if not win_cap or not win_cap.alive or win_cap.is_apocalyptic_cult or not win_cap.dominant_faith_id:
        return

    if sacked_city.is_apocalyptic_cult:
        purge_apocalyptic_cult(world, sacked_city, f"forces of {winner_faction.name}", win_cap.dominant_faith_id, emit)
        return

    if sacked_city.dominant_faith_id != win_cap.dominant_faith_id and rng.random() < 0.35:
        old_d = world.pantheon.get(sacked_city.dominant_faith_id) if sacked_city.dominant_faith_id else None
        new_d = world.pantheon.get(win_cap.dominant_faith_id)
        sacked_city.dominant_faith_id = win_cap.dominant_faith_id
        sacked_city.faith_sect = win_cap.faith_sect
        sacked_city.faith_devotion = 0.58
        sync_settlement_faith_defense(world, sacked_city)
        emit(
            "FAITH_CONVERTED",
            6,
            f"CONQUEST CONVERSION: Following the sack of {sacked_city.name}, {winner_faction.name} replaced "
            f"shrines of {old_d.name if old_d else 'old gods'} with temples to "
            f"{new_d.name if new_d else win_cap.dominant_faith_id} ({win_cap.dominant_faith_id}).",
            [winner_faction.ruler_id] if winner_faction.ruler_id else [],
            sacked_city.id,
        )


# ------------------------------------------------------------------
# Fast O(1) Domain Power & Cross-Module Coupling Helpers
# ------------------------------------------------------------------
def _domain_scale(world: World, domain_id: str | None) -> float:
    """Return active 0.0..1.0 scaling weight of a deity based on its live divine_rank (0.0 if FORGOTTEN)."""
    if not domain_id or not world.pantheon:
        return 0.0
    d = world.pantheon.get(domain_id)
    if d is None or d.divine_rank == "FORGOTTEN":
        return 0.0
    return RANK_WEIGHT.get(d.divine_rank, 0.45)


def get_settlement_domain_modifier(world: World, s: Settlement, mod_key: str) -> float:
    """Return scaled passive modifier for a settlement's active dominant deity (0.0 if cult or FORGOTTEN)."""
    if s.is_apocalyptic_cult or not s.dominant_faith_id or not world.pantheon:
        return 0.0
    d = world.pantheon.get(s.dominant_faith_id)
    if d is None or d.divine_rank == "FORGOTTEN":
        return 0.0
    base = d.passive_modifiers.get(mod_key, 0.0)
    if base == 0.0:
        return 0.0
    return round(base * RANK_WEIGHT.get(d.divine_rank, 0.45) * clamp(s.faith_devotion, 0.4, 1.0), 4)


def sync_settlement_faith_defense(world: World, s: Settlement) -> None:
    """Keep Settlement.faith_defense_bonus synced for FORGE & DARKNESS (UNDERGROUND)."""
    bonus = 0.0
    if not s.is_apocalyptic_cult and s.dominant_faith_id:
        forge_b = get_settlement_domain_modifier(world, s, "defense_bonus")
        if forge_b > 0.0:
            bonus += forge_b * 4.5  # up to ~+1.1 defense_level
        if s.biome == Biome.UNDERGROUND:
            dark_b = get_settlement_domain_modifier(world, s, "underground_defense_bonus")
            if dark_b > 0.0:
                bonus += dark_b * 5.0  # up to ~+1.5 underground defense
    s.faith_defense_bonus = round(bonus, 2)
    if s.alive:
        from simworld.knowledge import recompute_settlement_derived_stats

        recompute_settlement_derived_stats(s)


def get_good_divine_power_multiplier(world: World) -> float:
    """
    Scale celestials.py Chosen & Celestial Host strength from active GOOD deities (LIGHT, LIFE, FORGE)
    plus supporting KNOWLEDGE/NATURE domains. Drops sharply if LIGHT & LIFE fall to FORGOTTEN!
    """
    if not world.pantheon:
        return 1.0
    good_score = (
        1.15 * _domain_scale(world, "LIGHT")
        + 0.85 * _domain_scale(world, "LIFE")
        + 0.65 * _domain_scale(world, "FORGE")
        + 0.25 * _domain_scale(world, "KNOWLEDGE")
        + 0.25 * _domain_scale(world, "NATURE")
    )
    # Typical active pantheon good_score ~ 1.4..2.4 -> multiplier 0.85..1.35; if LIGHT+LIFE=FORGOTTEN -> ~0.25..0.45
    return round(clamp(0.22 + good_score * 0.48, 0.22, 1.45), 3)


def is_celestial_purge_mode(world: World) -> bool:
    """
    Shift divine interventions into Purge Mode when LIGHT & LIFE fall to LESSER/FORGOTTEN
    while WAR, TEMPEST, or a ZEALOT schism sect dominates the mortal world.
    """
    if not world.pantheon:
        return False
    light_weak = _domain_scale(world, "LIGHT") <= 0.45
    life_weak = _domain_scale(world, "LIFE") <= 0.45
    if not (light_weak and life_weak):
        return False
    wrath_strong = max(_domain_scale(world, "WAR"), _domain_scale(world, "TEMPEST")) >= 0.72
    has_zealot_sect = any(
        (not s.is_apocalyptic_cult and s.faith_sect in ZEALOT_SCHISM_SECTS)
        for s in world.living_settlements()
    )
    return wrath_strong or has_zealot_sect


def get_cult_fiend_threat_bonus(world: World) -> float:
    """Each active Apocalyptic Cult city adds +7 to global fiend_threat (capped at +28)."""
    cults = sum(1 for s in world.living_settlements() if s.is_apocalyptic_cult)
    return min(28.0, cults * 7.0)


def get_faction_dominant_faith(world: World, faction_id: int) -> tuple[str | None, str | None, bool]:
    """Return (dominant_faith_id, faith_sect, is_apocalyptic_cult) of a faction's capital or majority."""
    fac = world.factions.get(faction_id)
    if fac is None:
        return (None, None, False)
    cap = world.settlements.get(fac.capital_settlement_id)
    if cap and cap.alive:
        return (cap.dominant_faith_id, cap.faith_sect, cap.is_apocalyptic_cult)
    towns = world.faction_settlements(faction_id)
    if not towns:
        return (None, None, False)
    lead = max(towns, key=lambda st: st.population)
    return (lead.dominant_faith_id, lead.faith_sect, lead.is_apocalyptic_cult)


def get_faith_pact_acceptance_multiplier(world: World, fac: Faction) -> float:
    """
    Modify Infernal Pact acceptance in fiends.py:
      - Apocalyptic Cult: 2.1x acceptance!
      - DARKNESS: +35% reduced friction -> 1.35x acceptance
      - LIGHT / LIFE: strong pact resistance -> 0.50x..0.75x
    """
    if not world.pantheon:
        return 1.0
    fid, _, is_cult = get_faction_dominant_faith(world, fac.id)
    if is_cult:
        return 2.10
    if fid == "DARKNESS":
        return round(1.0 + 0.35 * _domain_scale(world, "DARKNESS"), 3)
    if fid == "LIGHT":
        return round(max(0.45, 1.0 - 0.45 * _domain_scale(world, "LIGHT")), 3)
    if fid == "LIFE":
        return round(max(0.65, 1.0 - 0.25 * _domain_scale(world, "LIFE")), 3)
    return 1.0


def try_trickery_pact_loophole(world: World, fac: Faction, rng: random.Random, emit: EmitFn) -> bool:
    """TRICKERY (Vespera) followers can exploit clever legal loopholes to escape an Infernal Pact!"""
    if not world.pantheon or not fac.has_infernal_pact or not fac.alive:
        return False
    fid, _, is_cult = get_faction_dominant_faith(world, fac.id)
    if is_cult or fid != "TRICKERY":
        return False
    scale = _domain_scale(world, "TRICKERY")
    if scale <= 0.0:
        return False
    if rng.random() < (0.04 * scale):
        from simworld.celestials import liberate_infernal_vassal

        return liberate_infernal_vassal(
            world,
            fac,
            f"a contractual loophole blessed by {world.pantheon['TRICKERY'].name} (TRICKERY)",
            emit,
            [fac.ruler_id] if fac.ruler_id else [],
        )
    return False


def get_faction_faith_diplomacy_offset(
    faith_a: tuple[str | None, str | None, bool],
    faith_b: tuple[str | None, str | None, bool],
) -> float:
    """
    Compute bilateral diplomatic baseline/drift offset:
      - Apocalyptic Cult vs Non-Cultist: -50.0
      - Same Deity & Same Sect: +15.0
      - Same Deity & Opposing Schism Sects: -45.0 (Heresy penalty!)
    """
    fid_a, sect_a, cult_a = faith_a
    fid_b, sect_b, cult_b = faith_b
    if cult_a != cult_b:
        return -50.0
    if cult_a and cult_b:
        return 10.0
    if fid_a and fid_a == fid_b:
        return 15.0 if sect_a == sect_b else -45.0
    return 0.0


def get_faction_faith_military_bonus(world: World, faction_id: int, vs_fiend: bool = False) -> float:
    """WAR (+military), LIGHT (+anti-fiend), TEMPEST (+collateral strike), DEATH (+anti-demon)."""
    if not world.pantheon:
        return 0.0
    fid, _, is_cult = get_faction_dominant_faith(world, faction_id)
    if is_cult or not fid:
        return 0.0
    scale = _domain_scale(world, fid)
    if scale <= 0.0:
        return 0.0
    bonus = 0.0
    if fid == "WAR":
        bonus += 0.25 * scale
    elif fid == "TEMPEST":
        bonus += 0.14 * scale
    elif fid == "LIGHT" and vs_fiend:
        bonus += 0.24 * scale
    elif fid == "DEATH" and vs_fiend:
        bonus += 0.18 * scale
    return round(bonus, 3)


def get_nature_apex_reduction(world: World, s: Settlement) -> float:
    return get_settlement_domain_modifier(world, s, "apex_raid_reduction")


def get_tempest_kraken_resistance(world: World, s: Settlement) -> float:
    return get_settlement_domain_modifier(world, s, "kraken_blockade_resistance")


def get_nature_cleansing_bonus(world: World) -> float:
    return round(0.25 * _domain_scale(world, "NATURE"), 3)
