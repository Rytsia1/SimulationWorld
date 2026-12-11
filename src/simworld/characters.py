"""Phase 7: Character Profiles, Biologically Validated Family Trees, Bloodlines, Social Networks & Event-Grounded Biographies."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import json
from pathlib import Path
import random
import sqlite3
from typing import Any, Callable

from simworld.models import Character, DiplomacyStatus, EventLog, Settlement, World
from simworld.races import get_race_spec

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]


class RelationshipType(str, Enum):
    FRIEND = "FRIEND"
    RIVAL = "RIVAL"
    MENTOR = "MENTOR"
    POLITICAL_ALLY = "POLITICAL_ALLY"
    ENEMY = "ENEMY"
    BUSINESS_PARTNER = "BUSINESS_PARTNER"


@dataclass(slots=True)
class CharacterRelationship:
    """Directed/symmetric interpersonal tie in World.social_network (Step 7.4)."""

    id: int
    char_a_id: int
    char_b_id: int
    rel_type: RelationshipType
    strength: float = 55.0  # 0.0..100.0
    formed_year: int = 1
    reason: str = "shared court history"
    active: bool = True

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "char_a_id": self.char_a_id,
            "char_b_id": self.char_b_id,
            "rel_type": self.rel_type.value,
            "strength": self.strength,
            "formed_year": self.formed_year,
            "reason": self.reason,
            "active": self.active,
        }


@dataclass(frozen=True, slots=True)
class HereditaryTraitSpec:
    id: str
    label: str
    category: str  # PHYSICAL, MENTAL, ARCANE, TEMPERAMENT
    conflicts_with: tuple[str, ...]
    inherit_chance: float
    lifespan_delta: int
    skill_bonuses: dict[str, int]
    reputation_delta: float
    is_negative: bool = False


HEREDITARY_TRAIT_CATALOG: dict[str, HereditaryTraitSpec] = {
    "dragon_blooded": HereditaryTraitSpec(
        id="dragon_blooded",
        label="Dragon-Blooded",
        category="ARCANE",
        conflicts_with=("frail",),
        inherit_chance=0.62,
        lifespan_delta=10,
        skill_bonuses={"martial": 8, "diplomacy": 4},
        reputation_delta=8.0,
    ),
    "ley_touched": HereditaryTraitSpec(
        id="ley_touched",
        label="Ley-Touched",
        category="ARCANE",
        conflicts_with=("cursed_vein",),
        inherit_chance=0.56,
        lifespan_delta=4,
        skill_bonuses={"learning": 10},
        reputation_delta=4.0,
    ),
    "silver_tongued": HereditaryTraitSpec(
        id="silver_tongued",
        label="Silver-Tongued",
        category="MENTAL",
        conflicts_with=("hot_tempered",),
        inherit_chance=0.52,
        lifespan_delta=0,
        skill_bonuses={"diplomacy": 10, "intrigue": 4},
        reputation_delta=6.0,
    ),
    "iron_constitution": HereditaryTraitSpec(
        id="iron_constitution",
        label="Iron Constitution",
        category="PHYSICAL",
        conflicts_with=("frail",),
        inherit_chance=0.58,
        lifespan_delta=8,
        skill_bonuses={"martial": 6},
        reputation_delta=2.0,
    ),
    "tactical_genius": HereditaryTraitSpec(
        id="tactical_genius",
        label="Tactical Genius",
        category="MENTAL",
        conflicts_with=("melancholic",),
        inherit_chance=0.48,
        lifespan_delta=0,
        skill_bonuses={"martial": 9, "stewardship": 4},
        reputation_delta=5.0,
    ),
    "keen_eyed": HereditaryTraitSpec(
        id="keen_eyed",
        label="Keen-Eyed",
        category="PHYSICAL",
        conflicts_with=(),
        inherit_chance=0.54,
        lifespan_delta=0,
        skill_bonuses={"intrigue": 7, "craft": 5},
        reputation_delta=2.0,
    ),
    "long_lived": HereditaryTraitSpec(
        id="long_lived",
        label="Long-Lived",
        category="PHYSICAL",
        conflicts_with=("frail",),
        inherit_chance=0.55,
        lifespan_delta=12,
        skill_bonuses={"learning": 4},
        reputation_delta=3.0,
    ),
    "master_artisan": HereditaryTraitSpec(
        id="master_artisan",
        label="Master Artisan",
        category="MENTAL",
        conflicts_with=(),
        inherit_chance=0.52,
        lifespan_delta=0,
        skill_bonuses={"craft": 10, "stewardship": 5},
        reputation_delta=4.0,
    ),
    "frail": HereditaryTraitSpec(
        id="frail",
        label="Frail",
        category="PHYSICAL",
        conflicts_with=("iron_constitution", "long_lived", "dragon_blooded"),
        inherit_chance=0.46,
        lifespan_delta=-8,
        skill_bonuses={"martial": -8, "learning": 4},
        reputation_delta=-3.0,
        is_negative=True,
    ),
    "hot_tempered": HereditaryTraitSpec(
        id="hot_tempered",
        label="Hot-Tempered",
        category="TEMPERAMENT",
        conflicts_with=("silver_tongued",),
        inherit_chance=0.50,
        lifespan_delta=0,
        skill_bonuses={"martial": 5, "diplomacy": -8},
        reputation_delta=-4.0,
        is_negative=True,
    ),
    "melancholic": HereditaryTraitSpec(
        id="melancholic",
        label="Melancholic",
        category="TEMPERAMENT",
        conflicts_with=("tactical_genius",),
        inherit_chance=0.45,
        lifespan_delta=-2,
        skill_bonuses={"learning": 6, "stewardship": -5},
        reputation_delta=-2.0,
        is_negative=True,
    ),
    "cursed_vein": HereditaryTraitSpec(
        id="cursed_vein",
        label="Cursed-Vein",
        category="ARCANE",
        conflicts_with=("ley_touched",),
        inherit_chance=0.44,
        lifespan_delta=-4,
        skill_bonuses={"intrigue": 7, "diplomacy": -6},
        reputation_delta=-6.0,
        is_negative=True,
    ),
}

ALL_HEREDITARY_TRAIT_IDS: tuple[str, ...] = tuple(HEREDITARY_TRAIT_CATALOG.keys())


@dataclass(frozen=True, slots=True)
class FamilyConsistencyIssue:
    code: str
    char_id: int
    other_id: int | None
    message: str


# ------------------------------------------------------------------
# Step 7.1 — Character Generation (Personality, Skills, Education, Occupation, Goals, Religion, Reputation)
# ------------------------------------------------------------------
_PERSONALITY_BY_PAIR: dict[tuple[str, str], str] = {
    ("courage", "ambition"): "Ambitious Warlord",
    ("courage", "empathy"): "Chivalric Protector",
    ("courage", "curiosity"): "Bold Explorer",
    ("cunning", "ambition"): "Cunning Schemer",
    ("cunning", "caution"): "Calculating Strategist",
    ("cunning", "empathy"): "Silver-Tongued Diplomat",
    ("curiosity", "empathy"): "Enlightened Humanist",
    ("curiosity", "ambition"): "Arcane Visionary",
    ("caution", "empathy"): "Prudent Steward",
    ("caution", "courage"): "Stoic Guardian",
    ("animal_affinity", "empathy"): "Wilderness Keeper",
    ("animal_affinity", "courage"): "Beastmaster Warden",
}


def _derive_personality(traits: dict[str, float]) -> str:
    if not traits:
        return "Balanced Pragmatist"
    ordered = sorted(traits.items(), key=lambda kv: (-kv[1], kv[0]))
    top1, top2 = ordered[0][0], ordered[1][0] if len(ordered) > 1 else ordered[0][0]
    if (top1, top2) in _PERSONALITY_BY_PAIR:
        return _PERSONALITY_BY_PAIR[(top1, top2)]
    if (top2, top1) in _PERSONALITY_BY_PAIR:
        return _PERSONALITY_BY_PAIR[(top2, top1)]
    single_map = {
        "courage": "Valiant Champion",
        "cunning": "Shrewd Tactician",
        "ambition": "Driven Sovereign",
        "caution": "Vigilant Sentinel",
        "empathy": "Compassionate Mediator",
        "curiosity": "Relentless Scholar",
        "animal_affinity": "Nature-Bound Seer",
    }
    return single_map.get(top1, "Balanced Pragmatist")


def _derive_education(s: Settlement | None, char: Character, rng: random.Random) -> str:
    if s is None:
        return "Frontier Self-Taught"
    if s.has_academy or "academy" in s.buildings:
        if char.trait("curiosity") >= 0.55 or char.dnd_class in ("Wizard", "Sorcerer", "Bard"):
            return "Grand Academy Laureate"
    if s.archive_level >= 2:
        return "Great Library Scholar"
    if "barracks" in s.buildings and (char.trait("courage") >= 0.58 or char.dnd_class in ("Fighter", "Paladin", "Barbarian")):
        return "Citadel War College"
    if "temple" in s.buildings and (char.trait("empathy") >= 0.60 or char.dnd_class in ("Cleric", "Paladin")):
        return "Temple Seminary"
    if ("market" in s.buildings or "harbor" in s.buildings) and char.trait("cunning") >= 0.52:
        return "Guildhouse Apprenticeship"
    if char.role in ("FOUNDER", "RULER", "HEIR", "CONSORT"):
        return "Court Tutelage"
    return rng.choice(("Court Tutelage", "Guildhouse Apprenticeship", "Frontier Self-Taught"))


def _derive_occupation(s: Settlement | None, char: Character) -> str:
    if char.role == "FOUNDER":
        return "Founding Sovereign"
    if char.role == "RULER":
        if s is not None:
            if s.government_type == "Merchant Oligarchy":
                return "Merchant Doge"
            if s.government_type == "Magocratic Conclave":
                return "High Archmage"
            if s.government_type == "Theocratic Synod":
                return "High Prelate"
            if s.government_type == "Tribal Chieftaincy":
                return "High Chieftain"
            if s.government_type == "Citadel Stratocracy":
                return "Lord Commander"
        return "Sovereign Monarch"
    if char.role == "CONSORT":
        return "Royal Consort & Diplomat"
    if char.role == "HEIR":
        return "Heir Apparent"
    if char.role == "ADVENTURER":
        return f"Errant {char.dnd_class}"
    return "Court Noble"


def _derive_skills(char: Character, education: str) -> dict[str, int]:
    t = char.traits
    base = {
        "stewardship": int(28 + 38 * t.get("caution", 0.5) + 22 * t.get("cunning", 0.5)),
        "diplomacy": int(26 + 42 * t.get("empathy", 0.5) + 20 * t.get("cunning", 0.5)),
        "martial": int(26 + 42 * t.get("courage", 0.5) + 20 * t.get("ambition", 0.5)),
        "intrigue": int(24 + 44 * t.get("cunning", 0.5) + 20 * t.get("ambition", 0.5)),
        "learning": int(25 + 46 * t.get("curiosity", 0.5) + 16 * t.get("caution", 0.5)),
        "craft": int(26 + 32 * t.get("curiosity", 0.5) + 26 * t.get("animal_affinity", 0.5)),
    }
    edu_mods = {
        "Grand Academy Laureate": {"learning": 14, "craft": 6},
        "Great Library Scholar": {"learning": 12, "diplomacy": 6},
        "Citadel War College": {"martial": 14, "stewardship": 4},
        "Temple Seminary": {"diplomacy": 10, "learning": 8},
        "Guildhouse Apprenticeship": {"stewardship": 12, "craft": 10},
        "Court Tutelage": {"diplomacy": 8, "intrigue": 6, "stewardship": 6},
    }
    for sk, bonus in edu_mods.get(education, {}).items():
        base[sk] = base.get(sk, 30) + bonus

    for htid in char.hereditary_traits:
        spec = HEREDITARY_TRAIT_CATALOG.get(htid)
        if spec is not None:
            for sk, delta in spec.skill_bonuses.items():
                base[sk] = base.get(sk, 30) + delta

    from simworld.abilities import RULER_SKILL_ABILITY, ability_mod

    for sk, ab in RULER_SKILL_ABILITY.items():
        base[sk] = base.get(sk, 30) + ability_mod(char, ab)

    return {k: max(1, min(100, v)) for k, v in base.items()}


def _derive_goals(char: Character, s: Settlement | None) -> list[str]:
    goals: list[str] = []
    if char.trait("ambition") >= 0.65:
        goals.append("Expand Realm Borders")
    if char.trait("curiosity") >= 0.65:
        goals.append("Master Arcane & Ancient Secrets")
    if char.trait("empathy") >= 0.65:
        goals.append("Secure Lasting Dynastic Alliances")
    if char.trait("cunning") >= 0.65:
        goals.append("Build Commercial & Guild Hegemony")
    if char.trait("courage") >= 0.68 and s is not None and s.is_danger_zone:
        goals.append("Forge a Dragonbond & Defend the Frontier")
    if char.trait("caution") >= 0.65:
        goals.append("Fortify Citadel & Preserve Lineage")
    if not goals:
        goals.append("Ensure Prosperity of the House")
    return goals[:2]


def populate_character_profile(
    world: World,
    char: Character,
    rng: random.Random,
    *,
    settlement: Settlement | None = None,
) -> None:
    """Step 7.1: Populate full character identity (personality, 6 skills, education, occupation, goals, religion, reputation)."""
    s = settlement
    if s is None and char.settlement_id is not None:
        s = world.settlements.get(char.settlement_id)

    base_personality = _derive_personality(char.traits)
    char.personality = base_personality
    char.education = _derive_education(s, char, rng)
    char.occupation = _derive_occupation(s, char)
    char.skills = _derive_skills(char, char.education)
    char.goals = _derive_goals(char, s)

    from simworld.ambitions import get_character_skill_deltas, initialize_character_psychology

    # Isolate psychology RNG deterministically so Year-0 worldgen RNG streams stay untouched
    psych_seed = (
        (world.seed * 6364136223846793005)
        + (char.id * 1442695040888963407)
        + (char.birth_year * 2654435761)
        + 0x9E3779B97F4A7C15
    ) & 0xFFFFFFFFFFFFFFFF
    initialize_character_psychology(char, random.Random(psych_seed), world=world, base_personality=base_personality)
    for sk, delta in get_character_skill_deltas(char).items():
        if sk in char.skills:
            char.skills[sk] = max(1, min(100, char.skills[sk] + delta))
    if s is not None and s.dominant_faith_id:
        char.religion = f"{s.dominant_faith_id} ({s.faith_sect})" if s.faith_sect else s.dominant_faith_id
    else:
        char.religion = None

    rep = 10.0 if char.role in ("FOUNDER", "RULER") else (4.0 if char.role in ("HEIR", "CONSORT") else 0.0)
    if char.house in world.noble_houses:
        rep += min(20.0, world.noble_houses[char.house].prestige * 0.12)
    for htid in char.hereditary_traits:
        spec = HEREDITARY_TRAIT_CATALOG.get(htid)
        if spec is not None:
            rep += spec.reputation_delta
    char.reputation = round(max(-100.0, min(100.0, rep)), 1)


# ------------------------------------------------------------------
# Step 7.3 — Bounded Hereditary Bloodline Traits
# ------------------------------------------------------------------
def _trait_conflicts(existing: list[str], candidate_id: str) -> bool:
    cand = HEREDITARY_TRAIT_CATALOG.get(candidate_id)
    if cand is None or candidate_id in existing:
        return True
    for ex_id in existing:
        if ex_id in cand.conflicts_with:
            return True
        ex_spec = HEREDITARY_TRAIT_CATALOG.get(ex_id)
        if ex_spec is not None and candidate_id in ex_spec.conflicts_with:
            return True
    return False


def inherit_hereditary_traits(
    parent_a: Character | None,
    parent_b: Character | None,
    rng: random.Random,
    *,
    house_traits: tuple[str, ...] | list[str] = (),
    is_dragon_bonded: bool = False,
    max_traits: int = 3,
) -> list[str]:
    """
    Step 7.3: Bounded Mendelian/polygenic bloodline inheritance from both parents (max 3 traits,
    strictly non-contradictory, ~45-68% inheritance probability, ~4% rare mutation/emergence).
    """
    inherited: list[str] = []
    pool_a = set(parent_a.hereditary_traits) if parent_a is not None else set()
    pool_b = set(parent_b.hereditary_traits) if parent_b is not None else set()
    all_parent_traits = sorted(pool_a | pool_b)

    for tid in all_parent_traits:
        if len(inherited) >= max_traits:
            break
        spec = HEREDITARY_TRAIT_CATALOG.get(tid)
        if spec is None or _trait_conflicts(inherited, tid):
            continue
        both = (tid in pool_a) and (tid in pool_b)
        chance = min(0.82, spec.inherit_chance + (0.20 if both else 0.0))
        if rng.random() < chance:
            inherited.append(tid)

    # Founder / lineage seed if no parents exist yet
    if parent_a is None and parent_b is None:
        for tid in house_traits:
            if len(inherited) >= max_traits:
                break
            if not _trait_conflicts(inherited, tid) and rng.random() < 0.65:
                inherited.append(tid)
        if not inherited and rng.random() < 0.38:
            cand = rng.choice(ALL_HEREDITARY_TRAIT_IDS)
            if not _trait_conflicts(inherited, cand):
                inherited.append(cand)

    # Dragonbond bloodline affinity
    if is_dragon_bonded and len(inherited) < max_traits and not _trait_conflicts(inherited, "dragon_blooded"):
        if rng.random() < 0.45:
            inherited.append("dragon_blooded")

    # Rare recessive/de-novo emergence (~4%)
    if len(inherited) < max_traits and rng.random() < 0.04:
        cand = rng.choice(ALL_HEREDITARY_TRAIT_IDS)
        if not _trait_conflicts(inherited, cand):
            inherited.append(cand)

    return inherited[:max_traits]


def get_character_bloodline_lifespan_delta(char: Character) -> int:
    """Fast O(1) bounded lifespan modifier from hereditary bloodline traits."""
    if not char.hereditary_traits:
        return 0
    total = 0
    for tid in char.hereditary_traits:
        spec = HEREDITARY_TRAIT_CATALOG.get(tid)
        if spec is not None:
            total += spec.lifespan_delta
    return max(-14, min(22, total))


# ------------------------------------------------------------------
# Step 7.2 — Family Relationships & Biological Age Consistency
# ------------------------------------------------------------------
def min_marriage_age_for_subrace(subrace_id: str) -> int:
    spec = get_race_spec(subrace_id)
    return max(16, min(38, int(spec.lifespan_min * 0.22)))


def min_reproductive_age_for_subrace(subrace_id: str) -> int:
    spec = get_race_spec(subrace_id)
    return max(16, min(40, int(spec.lifespan_min * 0.22)))


def link_parent_child(
    parent: Character | None,
    child: Character,
    *,
    is_second_parent: bool = False,
) -> None:
    """Wire parent-child link cleanly without duplicates."""
    if parent is None or parent.id == child.id:
        return
    if is_second_parent:
        child.second_parent_id = parent.id
    else:
        child.parent_id = parent.id
    if child.id not in parent.children_ids:
        parent.children_ids.append(child.id)


def get_parents(world: World, char_id: int) -> list[Character]:
    c = world.characters.get(char_id)
    if c is None:
        return []
    out: list[Character] = []
    for pid in (c.parent_id, c.second_parent_id):
        if pid is not None and pid in world.characters and pid != char_id:
            if all(p.id != pid for p in out):
                out.append(world.characters[pid])
    return out


def get_children(world: World, char_id: int) -> list[Character]:
    c = world.characters.get(char_id)
    if c is None:
        return []
    return [world.characters[cid] for cid in c.children_ids if cid in world.characters]


def get_spouse(world: World, char_id: int) -> Character | None:
    c = world.characters.get(char_id)
    if c is None or c.spouse_id is None:
        return None
    return world.characters.get(c.spouse_id)


def get_siblings(world: World, char_id: int) -> list[Character]:
    c = world.characters.get(char_id)
    if c is None:
        return []
    p_ids = {pid for pid in (c.parent_id, c.second_parent_id) if pid is not None}
    if not p_ids:
        return []
    sib_ids: set[int] = set()
    for pid in p_ids:
        for ch in get_children(world, pid):
            if ch.id != char_id:
                sib_ids.add(ch.id)
    return [world.characters[sid] for sid in sorted(sib_ids) if sid in world.characters]


def get_extended_family(world: World, char_id: int) -> dict[str, list[Character]]:
    """Compute grandparents, grandchildren, aunts/uncles, cousins & in-laws from the live family graph."""
    parents = get_parents(world, char_id)
    parent_ids = {p.id for p in parents}
    children = get_children(world, char_id)
    child_ids = {ch.id for ch in children}
    siblings = get_siblings(world, char_id)
    sib_ids = {sb.id for sb in siblings}
    spouse = get_spouse(world, char_id)

    gp_ids: set[int] = set()
    au_ids: set[int] = set()
    cousin_ids: set[int] = set()
    for p in parents:
        for gp in get_parents(world, p.id):
            gp_ids.add(gp.id)
        for au in get_siblings(world, p.id):
            if au.id not in parent_ids:
                au_ids.add(au.id)
                for cs in get_children(world, au.id):
                    if cs.id != char_id and cs.id not in sib_ids:
                        cousin_ids.add(cs.id)

    gc_ids: set[int] = set()
    for ch in children:
        for gc in get_children(world, ch.id):
            if gc.id != char_id and gc.id not in child_ids:
                gc_ids.add(gc.id)

    inlaw_ids: set[int] = set()
    if spouse is not None:
        for sp_p in get_parents(world, spouse.id):
            inlaw_ids.add(sp_p.id)
        for sp_s in get_siblings(world, spouse.id):
            inlaw_ids.add(sp_s.id)

    return {
        "grandparents": [world.characters[i] for i in sorted(gp_ids) if i in world.characters],
        "grandchildren": [world.characters[i] for i in sorted(gc_ids) if i in world.characters],
        "aunts_uncles": [world.characters[i] for i in sorted(au_ids) if i in world.characters],
        "cousins": [world.characters[i] for i in sorted(cousin_ids) if i in world.characters],
        "in_laws": [world.characters[i] for i in sorted(inlaw_ids) if i in world.characters],
    }


def link_marriage(world: World, char_a: Character, char_b: Character) -> bool:
    """Validate biological & social marriage constraints and set bidirectional spouse_id."""
    if char_a.id == char_b.id or not char_a.alive or not char_b.alive:
        return False
    if char_a.age < min_marriage_age_for_subrace(char_a.subrace_id):
        return False
    if char_b.age < min_marriage_age_for_subrace(char_b.subrace_id):
        return False
    # Forbid parent-child or sibling marriages
    a_parents = {p.id for p in get_parents(world, char_a.id)}
    b_parents = {p.id for p in get_parents(world, char_b.id)}
    if char_b.id in a_parents or char_a.id in b_parents:
        return False
    if a_parents and b_parents and (a_parents & b_parents):
        return False
    # Clear old spouse back-references if remarrying after widowhood
    if char_a.spouse_id is not None and char_a.spouse_id in world.characters:
        old_sp = world.characters[char_a.spouse_id]
        if old_sp.alive:
            return False
    if char_b.spouse_id is not None and char_b.spouse_id in world.characters:
        old_sp = world.characters[char_b.spouse_id]
        if old_sp.alive:
            return False
    char_a.spouse_id = char_b.id
    char_b.spouse_id = char_a.id
    return True


def ensure_ruler_consort(
    world: World,
    ruler: Character,
    rng: random.Random,
    *,
    partner_house: str | None = None,
    partner_subrace_id: str | None = None,
    existing_houses: set[str] | None = None,
) -> Character | None:
    """
    Step 7.2: Bounded Noble Consort spawner — ensures an adult living ruler has a biologically
    age-consistent spouse so offspring have both parent_id and second_parent_id.
    """
    if not ruler.alive or ruler.is_lich:
        return None
    if ruler.spouse_id is not None and ruler.spouse_id in world.characters:
        sp = world.characters[ruler.spouse_id]
        if sp.alive:
            return sp
    min_age = min_marriage_age_for_subrace(ruler.subrace_id)
    if ruler.age < min_age:
        return None

    from simworld.worldgen import spawn_character

    sub_id = partner_subrace_id or ruler.subrace_id
    c_min = min_marriage_age_for_subrace(sub_id)
    consort_age = max(c_min, ruler.age + rng.randint(-4, 4))
    house_name = partner_house if partner_house else ""
    consort = spawn_character(
        world,
        house=house_name,
        subrace_id=sub_id,
        age=consort_age,
        parent_id=None,
        settlement_id=ruler.settlement_id,
        role="CONSORT",
        rng=rng,
        existing_houses=existing_houses,
    )
    if link_marriage(world, ruler, consort):
        return consort
    return None


def validate_family_consistency(world: World) -> list[FamilyConsistencyIssue]:
    """Step 7.2: Audit every character in World for strict biological & chronological family consistency."""
    issues: list[FamilyConsistencyIssue] = []
    for c in sorted(world.characters.values(), key=lambda ch: ch.id):
        # 1. Parent-child biological age & chronology checks
        for pid in (c.parent_id, c.second_parent_id):
            if pid is None:
                continue
            if pid == c.id:
                issues.append(FamilyConsistencyIssue("SELF_PARENT", c.id, pid, f"Character #{c.id} is their own parent."))
                continue
            parent = world.characters.get(pid)
            if parent is None:
                continue
            min_gap = max(14, min_reproductive_age_for_subrace(parent.subrace_id) - 2)
            age_gap = c.birth_year - parent.birth_year
            if age_gap < min_gap:
                issues.append(
                    FamilyConsistencyIssue(
                        "IMPOSSIBLE_PARENT_AGE",
                        c.id,
                        pid,
                        f"Parent #{pid} (born Y{parent.birth_year}) is only {age_gap}y older than child #{c.id} (born Y{c.birth_year}; min {min_gap}y).",
                    )
                )

        # 2. Marriage symmetry & incest checks
        if c.spouse_id is not None:
            if c.spouse_id == c.id:
                issues.append(FamilyConsistencyIssue("SELF_MARRIAGE", c.id, c.id, f"Character #{c.id} is married to self."))
            else:
                sp = world.characters.get(c.spouse_id)
                if sp is not None:
                    if c.alive and sp.alive and sp.spouse_id != c.id:
                        issues.append(
                            FamilyConsistencyIssue(
                                "ASYMMETRIC_MARRIAGE",
                                c.id,
                                sp.id,
                                f"Character #{c.id} lists spouse #{sp.id} but back-link is #{sp.spouse_id}.",
                            )
                        )
                    if sp.id in (c.parent_id, c.second_parent_id) or c.id in (sp.parent_id, sp.second_parent_id):
                        issues.append(
                            FamilyConsistencyIssue(
                                "PARENT_CHILD_MARRIAGE",
                                c.id,
                                sp.id,
                                f"Parent-child marriage detected between #{c.id} and #{sp.id}.",
                            )
                        )
                    c_pars = {p for p in (c.parent_id, c.second_parent_id) if p is not None}
                    s_pars = {p for p in (sp.parent_id, sp.second_parent_id) if p is not None}
                    if c_pars and s_pars and (c_pars & s_pars):
                        issues.append(
                            FamilyConsistencyIssue(
                                "SIBLING_MARRIAGE",
                                c.id,
                                sp.id,
                                f"Sibling marriage detected between #{c.id} and #{sp.id}.",
                            )
                        )
    return issues


# ------------------------------------------------------------------
# Step 7.4 — Interpersonal Social Network Engine
# ------------------------------------------------------------------
def get_character_relationships(
    world: World,
    char_id: int,
    *,
    rel_type: RelationshipType | None = None,
    active_only: bool = True,
) -> list[CharacterRelationship]:
    out: list[CharacterRelationship] = []
    for rel in world.social_network.values():
        if not isinstance(rel, CharacterRelationship):
            continue
        if active_only and not rel.active:
            continue
        if rel.char_a_id != char_id and rel.char_b_id != char_id:
            continue
        if rel_type is not None and rel.rel_type != rel_type:
            continue
        out.append(rel)
    out.sort(key=lambda r: (-r.strength, r.id))
    return out


def add_or_update_relationship(
    world: World,
    char_a_id: int,
    char_b_id: int,
    rel_type: RelationshipType,
    reason: str,
    *,
    strength: float = 55.0,
    max_ties_per_char: int = 8,
) -> CharacterRelationship | None:
    """Create or strengthen a bounded interpersonal tie between two distinct characters."""
    if char_a_id == char_b_id or char_a_id not in world.characters or char_b_id not in world.characters:
        return None
    a_id, b_id = (char_a_id, char_b_id) if rel_type == RelationshipType.MENTOR else (min(char_a_id, char_b_id), max(char_a_id, char_b_id))

    # Update existing tie between the same pair if present
    for rel in world.social_network.values():
        if not isinstance(rel, CharacterRelationship):
            continue
        same_pair = (
            (rel.char_a_id == a_id and rel.char_b_id == b_id)
            or (rel_type != RelationshipType.MENTOR and rel.char_a_id == b_id and rel.char_b_id == a_id)
        )
        if same_pair and rel.rel_type == rel_type:
            rel.strength = round(min(100.0, max(rel.strength, strength) + 5.0), 1)
            rel.active = True
            return rel

    # Enforce per-character active cap so social_network never explodes over 10,000 years
    if len(get_character_relationships(world, a_id)) >= max_ties_per_char:
        return None
    if len(get_character_relationships(world, b_id)) >= max_ties_per_char:
        return None

    rid = world.allocate_relationship_id()
    tie = CharacterRelationship(
        id=rid,
        char_a_id=a_id,
        char_b_id=b_id,
        rel_type=rel_type,
        strength=round(max(1.0, min(100.0, strength)), 1),
        formed_year=max(1, world.year),
        reason=reason,
        active=True,
    )
    world.social_network[rid] = tie
    return tie


def update_social_network_5y(
    world: World,
    rng: random.Random,
    emit: EmitFn | None = None,
) -> int:
    """
    Step 7.4: Every 5 years, form/update interpersonal ties among living rulers & heirs from real
    world diplomacy, wars, trade routes, and mentorship, and apply lightweight skill/reputation hooks.
    Uses single-pass O(1) active-tie indexing so 10,000-year runs stay blazingly fast.
    """
    if world.year % 5 != 0:
        return 0

    living_sts = sorted(world.living_settlements(), key=lambda st: st.id)
    if not living_sts:
        return 0

    # Single pass over active social ties only (prune dead ties permanently from active cache!)
    active_count: dict[int, int] = {}
    active_pair_map: dict[tuple[int, int, RelationshipType], CharacterRelationship] = {}
    chars = world.characters
    sn = world.social_network
    cached_rels: list[CharacterRelationship] | None = world.__dict__.get("_sn_active_list")
    seen_len: int = world.__dict__.get("_sn_seen_len", -1)
    if cached_rels is None or seen_len > len(sn):
        source_rels = [r for r in sn.values() if isinstance(r, CharacterRelationship) and r.active]
    else:
        source_rels = cached_rels
        if len(sn) > seen_len:
            # Append any newly added ties since last 5y pass
            existing_ids = {r.id for r in source_rels}
            for rid in range(max(1, seen_len), len(sn) + 10):
                r = sn.get(rid)
                if isinstance(r, CharacterRelationship) and r.active and r.id not in existing_ids:
                    source_rels.append(r)
                    existing_ids.add(r.id)
    still_active: list[CharacterRelationship] = []
    for rel in source_rels:
        if not rel.active:
            continue
        ca = chars.get(rel.char_a_id)
        cb = chars.get(rel.char_b_id)
        if not (ca and cb and ca.alive and cb.alive):
            rel.active = False
            continue
        still_active.append(rel)
        active_count[rel.char_a_id] = active_count.get(rel.char_a_id, 0) + 1
        active_count[rel.char_b_id] = active_count.get(rel.char_b_id, 0) + 1
        key = (
            (rel.char_a_id, rel.char_b_id, rel.rel_type)
            if rel.rel_type == RelationshipType.MENTOR
            else (min(rel.char_a_id, rel.char_b_id), max(rel.char_a_id, rel.char_b_id), rel.rel_type)
        )
        active_pair_map[key] = rel
    world.__dict__["_sn_active_list"] = still_active
    world.__dict__["_sn_seen_len"] = len(sn)

    def _fast_upsert(
        ca_id: int,
        cb_id: int,
        rtype: RelationshipType,
        reason: str,
        strength: float = 55.0,
    ) -> CharacterRelationship | None:
        if ca_id == cb_id:
            return None
        a_id, b_id = (ca_id, cb_id) if rtype == RelationshipType.MENTOR else (min(ca_id, cb_id), max(ca_id, cb_id))
        k = (a_id, b_id, rtype)
        existing = active_pair_map.get(k)
        if existing is not None:
            existing.strength = round(min(100.0, max(existing.strength, strength) + 5.0), 1)
            return existing
        if active_count.get(a_id, 0) >= 8 or active_count.get(b_id, 0) >= 8:
            return None
        rid = world.allocate_relationship_id()
        tie = CharacterRelationship(
            id=rid,
            char_a_id=a_id,
            char_b_id=b_id,
            rel_type=rtype,
            strength=round(max(1.0, min(100.0, strength)), 1),
            formed_year=max(1, world.year),
            reason=reason,
            active=True,
        )
        world.social_network[rid] = tie
        still_active.append(tie)
        world.__dict__["_sn_seen_len"] = len(world.social_network)
        active_pair_map[k] = tie
        active_count[a_id] = active_count.get(a_id, 0) + 1
        active_count[b_id] = active_count.get(b_id, 0) + 1
        return tie

    created = 0

    # 1. Diplomacy & War -> POLITICAL_ALLY, ENEMY, RIVAL, FRIEND (iterate ONLY living factions, not historical dead pairs!)
    living_facs = sorted(world.living_factions(), key=lambda f: f.id)
    n_fac = len(living_facs)
    for i in range(n_fac):
        fa = living_facs[i]
        if not fa.ruler_id:
            continue
        ra = chars.get(fa.ruler_id)
        if not (ra and ra.alive):
            continue
        for j in range(i + 1, n_fac):
            fb = living_facs[j]
            if not fb.ruler_id or fa.ruler_id == fb.ruler_id:
                continue
            drel = world.diplomacy.get((fa.id, fb.id))
            if drel is None:
                continue
            rb = chars.get(fb.ruler_id)
            if not (rb and rb.alive):
                continue

            if drel.status == DiplomacyStatus.AT_WAR:
                if _fast_upsert(ra.id, rb.id, RelationshipType.ENEMY, f"war between {fa.name} and {fb.name}", 75.0):
                    created += 1
            elif drel.status == DiplomacyStatus.ALLIED:
                if _fast_upsert(ra.id, rb.id, RelationshipType.POLITICAL_ALLY, f"alliance of {fa.name} and {fb.name}", 72.0):
                    created += 1
            elif drel.grudge >= 35.0:
                if _fast_upsert(ra.id, rb.id, RelationshipType.RIVAL, f"diplomatic rivalry between {fa.name} and {fb.name}", 60.0):
                    created += 1
            elif drel.score >= 35.0 and rng.random() < 0.35:
                if _fast_upsert(ra.id, rb.id, RelationshipType.FRIEND, f"warm diplomatic accord between {fa.name} and {fb.name}", 62.0):
                    created += 1

    # 2. Active Trade Routes -> BUSINESS_PARTNER
    for tr in world.trade_routes.values():
        if tr.status != "ACTIVE":
            continue
        sa = world.settlements.get(tr.exporter_settlement_id)
        sb = world.settlements.get(tr.importer_settlement_id)
        if not (sa and sb and sa.alive and sb.alive and sa.ruler_id and sb.ruler_id and sa.ruler_id != sb.ruler_id):
            continue
        ra = chars.get(sa.ruler_id)
        rb = chars.get(sb.ruler_id)
        if ra and rb and ra.alive and rb.alive:
            if _fast_upsert(
                ra.id,
                rb.id,
                RelationshipType.BUSINESS_PARTNER,
                f"{tr.commodity_label} trade route ({sa.name} <-> {sb.name})",
                60.0,
            ):
                created += 1

    # 3. Mentorship: senior rulers mentor young heirs in their court (grants +2 skill growth!)
    for s in living_sts:
        if s.ruler_id is None:
            continue
        ruler = chars.get(s.ruler_id)
        if not (ruler and ruler.alive):
            continue
        for ch_id in ruler.children_ids:
            ch = chars.get(ch_id)
            if ch and ch.alive and ch.role == "HEIR" and 10 <= ch.age <= 35:
                tie = _fast_upsert(
                    ruler.id,
                    ch.id,
                    RelationshipType.MENTOR,
                    f"royal tutelage in {s.name}",
                    68.0,
                )
                if tie is not None and ch.skills:
                    best_sk = max(sorted(ruler.skills.keys()), key=lambda k: ruler.skills[k]) if ruler.skills else "stewardship"
                    ch.skills[best_sk] = min(100, ch.skills.get(best_sk, 35) + 2)
                    created += 1

    return created


# ------------------------------------------------------------------
# Step 7.6 — Strictly Event-Grounded Historical Biography Generator
# ------------------------------------------------------------------
def generate_character_biography(
    world: World,
    char_id: int,
    events: list[EventLog],
) -> dict[str, object]:
    """
    Step 7.6: Build a 100% factual, chronological historical biography strictly from verified
    character state, family/social graph, and real EventLog entries where char_id in ev.actor_ids.
    NEVER fabricates deeds, battles, or events absent from event history.
    """
    c = world.characters.get(char_id)
    if c is None:
        return {"found": False, "char_id": char_id, "narrative": f"Character #{char_id} not found."}

    parents = get_parents(world, char_id)
    spouse = get_spouse(world, char_id)
    children = get_children(world, char_id)
    siblings = get_siblings(world, char_id)
    ext = get_extended_family(world, char_id)
    ties = get_character_relationships(world, char_id, active_only=False)

    experienced_events = [
        {
            "event_id": ev.id,
            "year": ev.year,
            "event_type": ev.event_type,
            "impact_score": ev.impact_score,
            "summary": ev.summary,
        }
        for ev in events
        if char_id in ev.actor_ids
    ]
    experienced_events.sort(key=lambda e: (int(e["year"]), int(e["event_id"])))

    home = world.settlements.get(c.settlement_id) if c.settlement_id is not None else None
    home_name = home.name if home is not None else "Unknown Realm"
    status_str = f"Living (Age {c.age})" if c.alive else f"Died Y{c.death_year} ({c.death_cause or 'unknown cause'}, Age {c.age})"

    from simworld.ambitions import AMBITION_CATALOG, FLAW_CATALOG, PERSONALITY_TRAIT_CATALOG, format_character_name_with_epithet

    # Compose strictly factual narrative paragraphs
    display_name = format_character_name_with_epithet(c)
    p1 = (
        f"{display_name} of House {c.house} ({c.race}, {c.dnd_class} Lv.{c.level}) was born in Year {c.birth_year} "
        f"in {home_name}. Known as a {c.personality} {c.occupation} educated via {c.education}, "
        f"{c.name} held a reputation of {c.reputation:+.1f} ({status_str})."
    )
    pt_labels = [PERSONALITY_TRAIT_CATALOG[t].label for t in c.personality_traits if t in PERSONALITY_TRAIT_CATALOG]
    if pt_labels:
        p1 += f" Personality traits: {', '.join(pt_labels)}."
    flaw_labels = [FLAW_CATALOG[f].label for f in c.flaws if f in FLAW_CATALOG]
    if flaw_labels:
        p1 += f" Complexes & flaws: {', '.join(flaw_labels)}."
    if c.ambition_id and c.ambition_id in AMBITION_CATALOG:
        aspec = AMBITION_CATALOG[c.ambition_id]
        p1 += f" Ambition: {aspec.label} (Stage {c.ambition_stage}/3, {c.ambition_progress:.0f}%, {c.ambition_status})."
    if c.hereditary_traits:
        trait_labels = [HEREDITARY_TRAIT_CATALOG[t].label if t in HEREDITARY_TRAIT_CATALOG else t for t in c.hereditary_traits]
        p1 += f" Bloodline traits: {', '.join(trait_labels)}."
    if c.religion:
        p1 += f" Faith: {c.religion}."

    fam_parts: list[str] = []
    if parents:
        fam_parts.append("Parents: " + ", ".join(f"{p.name} (#{p.id})" for p in parents))
    if spouse:
        fam_parts.append(f"Spouse: {spouse.name} of House {spouse.house} (#{spouse.id})")
    if siblings:
        fam_parts.append("Siblings: " + ", ".join(f"{sb.name} (#{sb.id})" for sb in siblings[:5]))
    if children:
        fam_parts.append("Children: " + ", ".join(f"{ch.name} (#{ch.id})" for ch in children[:6]))
    p2 = "Family: " + ("; ".join(fam_parts) if fam_parts else "No recorded family ties.")

    if ties:
        tie_strs = []
        for t in ties[:8]:
            oid = t.char_b_id if t.char_a_id == char_id else t.char_a_id
            other = world.characters.get(oid)
            oname = f"{other.name} (#{oid})" if other else f"#{oid}"
            tie_strs.append(f"{t.rel_type.value} with {oname} since Y{t.formed_year} ({t.reason})")
        p3 = "Social Network: " + "; ".join(tie_strs) + "."
    else:
        p3 = "Social Network: No recorded interpersonal ties."

    if experienced_events:
        ev_lines = [f"Y{e['year']} (#{e['event_id']} {e['event_type']}): {e['summary']}" for e in experienced_events]
        p4 = f"Recorded Historical Deeds ({len(experienced_events)} verified events):\n  - " + "\n  - ".join(ev_lines)
    else:
        p4 = "Recorded Historical Deeds: No major continent-wide events were recorded involving this figure."

    return {
        "found": True,
        "char_id": c.id,
        "name": c.name,
        "house": c.house,
        "race": c.race,
        "role": c.role,
        "occupation": c.occupation,
        "personality": c.personality,
        "epithet": c.epithet,
        "personality_traits": pt_labels,
        "flaws": flaw_labels,
        "ambition_id": c.ambition_id,
        "ambition_label": AMBITION_CATALOG[c.ambition_id].label if (c.ambition_id and c.ambition_id in AMBITION_CATALOG) else None,
        "ambition_stage": c.ambition_stage,
        "ambition_progress": round(c.ambition_progress, 1),
        "ambition_status": c.ambition_status,
        "ambition_history": list(c.ambition_history),
        "completed_ambitions": [AMBITION_CATALOG[a].label if a in AMBITION_CATALOG else a for a in c.completed_ambitions],
        "education": c.education,
        "religion": c.religion,
        "reputation": c.reputation,
        "skills": dict(c.skills),
        "goals": list(c.goals),
        "hereditary_traits": list(c.hereditary_traits),
        "birth_year": c.birth_year,
        "death_year": c.death_year,
        "death_cause": c.death_cause,
        "alive": c.alive,
        "family": {
            "parents": [p.id for p in parents],
            "spouse": spouse.id if spouse else None,
            "siblings": [sb.id for sb in siblings],
            "children": [ch.id for ch in children],
            "grandparents": [g.id for g in ext["grandparents"]],
            "grandchildren": [g.id for g in ext["grandchildren"]],
            "cousins": [cs.id for cs in ext["cousins"]],
        },
        "relationships": [t.to_dict() for t in ties],
        "experienced_events": experienced_events,
        "narrative": "\n\n".join((p1, p2, p3, p4)),
    }


def generate_character_biography_from_db(db_path: str | Path, char_id: int) -> dict[str, object]:
    """Build a strictly event-grounded historical biography directly from a persisted SQLite simulation DB."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute("SELECT * FROM characters WHERE id = ?", (char_id,)).fetchone()
        if row is None:
            return {"found": False, "char_id": char_id, "narrative": f"Character #{char_id} not found in {db_path}."}
        c = dict(row)
        c["alive"] = bool(c["alive"])
        c["skills"] = json.loads(c.get("skills_json") or "{}")
        c["goals"] = json.loads(c.get("goals_json") or "[]")
        c["children_ids"] = json.loads(c.get("children_ids_json") or "[]")
        c["hereditary_traits"] = json.loads(c.get("hereditary_traits_json") or "[]")
        c["personality_traits"] = json.loads(c.get("personality_traits_json") or "[]")
        c["flaws"] = json.loads(c.get("flaws_json") or "[]")
        c["ambition_history"] = json.loads(c.get("ambition_history_json") or "[]")
        c["completed_ambitions"] = json.loads(c.get("completed_ambitions_json") or "[]")

        # Resolve settlement name
        home_name = "Unknown Realm"
        if c.get("settlement_id") is not None:
            srow = conn.execute("SELECT name FROM settlements WHERE id = ?", (c["settlement_id"],)).fetchone()
            if srow:
                home_name = str(srow["name"])

        # Resolve family names
        name_map = {
            int(r["id"]): f"{r['name']} of House {r['house']} (#{r['id']})"
            for r in conn.execute("SELECT id, name, house FROM characters").fetchall()
        }
        parent_ids = [pid for pid in (c.get("parent_id"), c.get("second_parent_id")) if pid is not None]
        spouse_id = c.get("spouse_id")
        children_ids = list(c["children_ids"])

        # Load verified events where char_id appears in actor_ids_json
        ev_rows = conn.execute(
            "SELECT id, year, event_type, impact_score, actor_ids_json, summary FROM events ORDER BY year ASC, id ASC"
        ).fetchall()
        experienced: list[dict[str, object]] = []
        for er in ev_rows:
            actors = json.loads(er["actor_ids_json"])
            if char_id in actors:
                experienced.append(
                    {
                        "event_id": int(er["id"]),
                        "year": int(er["year"]),
                        "event_type": str(er["event_type"]),
                        "impact_score": int(er["impact_score"]),
                        "summary": str(er["summary"]),
                    }
                )

        # Load social ties if table exists
        ties: list[dict[str, object]] = []
        has_rel = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='character_relationships'"
        ).fetchone()
        if has_rel:
            r_rows = conn.execute(
                "SELECT * FROM character_relationships WHERE char_a_id = ? OR char_b_id = ? ORDER BY strength DESC, id ASC",
                (char_id, char_id),
            ).fetchall()
            for rr in r_rows:
                ties.append(dict(rr))
    finally:
        conn.close()

    from simworld.ambitions import AMBITION_CATALOG, FLAW_CATALOG, PERSONALITY_TRAIT_CATALOG

    status_str = f"Living (Age {c['age']})" if c["alive"] else f"Died Y{c['death_year']} ({c['death_cause'] or 'unknown'}, Age {c['age']})"
    rep = float(c.get("reputation") or 0.0)
    epithet = c.get("epithet")
    display_name = f'{c["name"]} "{epithet}"' if epithet else str(c["name"])
    pt_labels = [PERSONALITY_TRAIT_CATALOG[t].label if t in PERSONALITY_TRAIT_CATALOG else str(t) for t in c["personality_traits"]]
    flaw_labels = [FLAW_CATALOG[f].label if f in FLAW_CATALOG else str(f) for f in c["flaws"]]
    amb_id = c.get("ambition_id")
    amb_label = AMBITION_CATALOG[amb_id].label if (amb_id and amb_id in AMBITION_CATALOG) else None
    p1 = (
        f"{display_name} of House {c['house']} ({c['race']}, Role: {c['role']}) was born in Year {c['birth_year']} "
        f"in {home_name}. Personality: {c.get('personality', 'Balanced')} | Occupation: {c.get('occupation', 'Noble')} | "
        f"Education: {c.get('education', 'Court Tutelage')} | Reputation: {rep:+.1f} ({status_str})."
    )
    if pt_labels:
        p1 += f" Personality Traits: {', '.join(pt_labels)}."
    if flaw_labels:
        p1 += f" Complexes & Flaws: {', '.join(flaw_labels)}."
    if amb_label:
        p1 += (
            f" Ambition: {amb_label} (Stage {int(c.get('ambition_stage') or 0)}/3, "
            f"{float(c.get('ambition_progress') or 0.0):.0f}%, {c.get('ambition_status') or 'ACTIVE'})."
        )
    if c["hereditary_traits"]:
        t_lbls = [HEREDITARY_TRAIT_CATALOG[t].label if t in HEREDITARY_TRAIT_CATALOG else t for t in c["hereditary_traits"]]
        p1 += f" Bloodline Traits: {', '.join(t_lbls)}."
    if c.get("religion"):
        p1 += f" Religion: {c['religion']}."

    fam_parts: list[str] = []
    if parent_ids:
        fam_parts.append("Parents: " + ", ".join(name_map.get(int(pid), f"#{pid}") for pid in parent_ids))
    if spouse_id is not None:
        fam_parts.append("Spouse: " + name_map.get(int(spouse_id), f"#{spouse_id}"))
    if children_ids:
        fam_parts.append("Children: " + ", ".join(name_map.get(int(cid), f"#{cid}") for cid in children_ids[:6]))
    p2 = "Family: " + ("; ".join(fam_parts) if fam_parts else "No recorded family ties.")

    if ties:
        tie_strs = []
        for t in ties[:8]:
            oid = int(t["char_b_id"]) if int(t["char_a_id"]) == char_id else int(t["char_a_id"])
            tie_strs.append(f"{t['rel_type']} with {name_map.get(oid, f'#{oid}')} since Y{t['formed_year']} ({t['reason']})")
        p3 = "Social Network: " + "; ".join(tie_strs) + "."
    else:
        p3 = "Social Network: No recorded interpersonal ties."

    if experienced:
        ev_lines = [f"Y{e['year']} (#{e['event_id']} {e['event_type']}): {e['summary']}" for e in experienced]
        p4 = f"Recorded Historical Deeds ({len(experienced)} verified events):\n  - " + "\n  - ".join(ev_lines)
    else:
        p4 = "Recorded Historical Deeds: No major continent-wide events were recorded involving this figure."

    return {
        "found": True,
        "char_id": int(c["id"]),
        "name": c["name"],
        "epithet": epithet,
        "house": c["house"],
        "race": c["race"],
        "skills": c["skills"],
        "goals": c["goals"],
        "personality_traits": pt_labels,
        "flaws": flaw_labels,
        "ambition_id": amb_id,
        "ambition_label": amb_label,
        "ambition_stage": int(c.get("ambition_stage") or 0),
        "ambition_progress": round(float(c.get("ambition_progress") or 0.0), 1),
        "ambition_status": c.get("ambition_status") or "NONE",
        "ambition_history": c["ambition_history"],
        "completed_ambitions": [AMBITION_CATALOG[a].label if a in AMBITION_CATALOG else str(a) for a in c["completed_ambitions"]],
        "hereditary_traits": c["hereditary_traits"],
        "relationships": ties,
        "experienced_events": experienced,
        "narrative": "\n\n".join((p1, p2, p3, p4)),
    }


def format_character_biography(bio: dict[str, object]) -> str:
    """Format a biography dict returned by generate_character_biography* into readable CLI text."""
    if not bio.get("found"):
        return str(bio.get("narrative", "Character not found."))
    skills = bio.get("skills") or {}
    sk_str = ", ".join(f"{k}:{v}" for k, v in sorted(skills.items())) if isinstance(skills, dict) and skills else "N/A"
    goals = bio.get("goals") or []
    g_str = ", ".join(str(g) for g in goals) if isinstance(goals, list) and goals else "None"
    epithet = bio.get("epithet")
    name_str = f'{bio["name"]} "{epithet}"' if epithet else str(bio["name"])
    pt = bio.get("personality_traits") or []
    pt_str = ", ".join(str(x) for x in pt) if isinstance(pt, list) and pt else "None"
    flaws = bio.get("flaws") or []
    flaw_str = ", ".join(str(x) for x in flaws) if isinstance(flaws, list) and flaws else "None"
    amb_lbl = bio.get("ambition_label")
    amb_line = (
        f"{amb_lbl} (Stage {bio.get('ambition_stage', 0)}/3, {bio.get('ambition_progress', 0)}% - {bio.get('ambition_status', 'ACTIVE')})"
        if amb_lbl
        else "None"
    )
    header = f"=== HISTORICAL BIOGRAPHY: {name_str} of House {bio['house']} (#{bio['char_id']}) ==="
    return (
        f"{header}\n"
        f"Traits  : {pt_str}\n"
        f"Complex : {flaw_str}\n"
        f"Ambition: {amb_line}\n"
        f"Skills  : {sk_str}\n"
        f"Goals   : {g_str}\n\n"
        f"{bio['narrative']}"
    )
