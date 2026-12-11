"""D&D-style ability scores, skills, saving throws and subclasses for tracked characters.

Everything here is derived from a per-character RNG (never the engine's main stream), so adding or
changing sheets cannot shift any other random draw in a run.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from simworld.dnd_classes import get_class_spec

if TYPE_CHECKING:
    from simworld.models import Character, World

ABILITIES: tuple[str, ...] = ("STR", "DEX", "CON", "INT", "WIS", "CHA")

SKILLS: dict[str, str] = {
    "Athletics": "STR",
    "Acrobatics": "DEX",
    "Sleight of Hand": "DEX",
    "Stealth": "DEX",
    "Arcana": "INT",
    "History": "INT",
    "Investigation": "INT",
    "Nature": "INT",
    "Religion": "INT",
    "Animal Handling": "WIS",
    "Insight": "WIS",
    "Medicine": "WIS",
    "Perception": "WIS",
    "Survival": "WIS",
    "Deception": "CHA",
    "Intimidation": "CHA",
    "Performance": "CHA",
    "Persuasion": "CHA",
}

# The existing six ruler skills lean on one ability each.
RULER_SKILL_ABILITY = {
    "martial": "STR",
    "intrigue": "DEX",
    "learning": "INT",
    "craft": "INT",
    "stewardship": "WIS",
    "diplomacy": "CHA",
}

QUEST_SKILL = {
    "EXPLORE_ANCIENT_RUINS": "Investigation",
    "PROTECT_TRADE_ROUTE": "Perception",
    "HUNT_THE_BEAST": "Survival",
    "NOBLE_RESCUE": "Stealth",
    "NOBLE_ASSASSINATION": "Stealth",
    "PURGE_SHADOW_CELL": "Insight",
    "RECOVER_LOST_KNOWLEDGE": "History",
    "FREE_THE_ENSLAVED": "Persuasion",
    "SEAL_ABYSSAL_RIFT": "Arcana",
    "HUNT_LICH_PHYLACTERY": "Religion",
}

# personality trait -> ability it nudges (+1 when the trait is strong)
_TRAIT_ABILITY = {
    "courage": "STR",
    "cunning": "DEX",
    "caution": "CON",
    "curiosity": "INT",
    "empathy": "WIS",
    "ambition": "CHA",
}

# racial ability bumps (race name, then a few subrace refinements)
_RACE_ASI: dict[str, dict[str, int]] = {
    "Human": {"STR": 1, "DEX": 1, "CON": 1, "INT": 1, "WIS": 1, "CHA": 1},
    "Elf": {"DEX": 2},
    "Dwarf": {"CON": 2},
    "Dragonborn": {"STR": 2, "CHA": 1},
    "Halfling": {"DEX": 2},
    "Half-Elf": {"CHA": 2, "DEX": 1, "WIS": 1},
    "Half-Orc": {"STR": 2, "CON": 1},
    "Tiefling": {"CHA": 2, "INT": 1},
    "Aasimar": {"CHA": 2, "WIS": 1},
}
_SUBRACE_ASI: dict[str, dict[str, int]] = {
    "high_elf": {"INT": 1},
    "wood_elf": {"WIS": 1},
    "dark_elf": {"CHA": 1},
    "hill_dwarf": {"WIS": 1},
    "mountain_dwarf": {"STR": 2},
    "lightfoot_halfling": {"CHA": 1},
    "stout_halfling": {"CON": 1},
}

_ASI_LEVELS = (4, 8, 12, 16, 19)
SUBCLASS_LEVEL = 3


@dataclass(frozen=True, slots=True)
class SubclassSpec:
    id: str
    skills: tuple[str, ...]
    arcane: bool
    bonuses: dict[str, float]


@dataclass(frozen=True, slots=True)
class ClassFeatures:
    primary: tuple[str, ...]
    saves: tuple[str, ...]
    skill_count: int
    skills: tuple[str, ...]
    subclasses: tuple[SubclassSpec, ...]


def _load() -> dict[str, ClassFeatures]:
    raw = json.loads(Path(__file__).with_name("class_features.json").read_text(encoding="utf-8"))
    out: dict[str, ClassFeatures] = {}
    for cid, e in raw["classes"].items():
        subs = tuple(
            SubclassSpec(s["id"], tuple(s.get("skills", ())), bool(s.get("arcane", False)), dict(s.get("bonuses", {})))
            for s in e["subclasses"]
        )
        out[cid] = ClassFeatures(
            tuple(e["primary"]), tuple(e["saves"]), int(e["skill_count"]), tuple(e["skills"]) or tuple(SKILLS), subs
        )
    return out


CLASS_FEATURES: dict[str, ClassFeatures] = _load()


def features(class_id: str) -> ClassFeatures:
    return CLASS_FEATURES.get(class_id, CLASS_FEATURES["Fighter"])


def get_subclass(char: Character) -> SubclassSpec | None:
    if not char.subclass:
        return None
    for s in features(char.dnd_class).subclasses:
        if s.id == char.subclass:
            return s
    return None


# ---- pure rules -------------------------------------------------------------------------------


def modifier(score: int) -> int:
    return (score - 10) // 2


def proficiency_bonus(level: int) -> int:
    return 2 + (max(1, level) - 1) // 4


def _char_rng(world: World, char: Character, purpose: str) -> random.Random:
    return random.Random(f"{world.seed}:char:{char.id}:{purpose}")


def _roll_4d6(rng: random.Random) -> int:
    d = sorted(rng.randint(1, 6) for _ in range(4))
    return sum(d[1:])


def effective_abilities(char: Character) -> dict[str, int]:
    """Base scores plus level-based ability score improvements (+2 points at 4/8/12/16/19, cap 20)."""
    scores = dict(char.abilities) if char.abilities else {a: 10 for a in ABILITIES}
    points = 2 * sum(1 for lv in _ASI_LEVELS if char.level >= lv)
    order = features(char.dnd_class).primary
    i = 0
    guard = 0
    while points > 0 and guard < 60:
        ab = order[i % len(order)]
        if scores[ab] < 20:
            scores[ab] += 1
            points -= 1
        i += 1
        guard += 1
    return scores


def ability_mod(char: Character, ability: str) -> int:
    return modifier(effective_abilities(char).get(ability, 10))


def skill_bonus(char: Character, skill: str) -> int:
    bonus = ability_mod(char, SKILLS[skill])
    if skill in char.proficiencies:
        bonus += proficiency_bonus(char.level)
    return bonus


def save_bonus(char: Character, ability: str) -> int:
    bonus = ability_mod(char, ability)
    if ability in features(char.dnd_class).saves:
        bonus += proficiency_bonus(char.level)
    return bonus


_CLASS_BONUS_CACHE: dict[tuple[str, str | None, str], float] = {}


def class_bonus(char: Character, key: str) -> float:
    """Class bonus (military/research/diplomacy/food/faith/espionage) plus the subclass's share."""
    ck = (char.dnd_class, char.subclass, key)
    val = _CLASS_BONUS_CACHE.get(ck)
    if val is not None:
        return val
    spec = get_class_spec(char.dnd_class)
    base = float(getattr(spec, f"{key}_bonus"))
    sub = get_subclass(char)
    val = base + (sub.bonuses.get(key, 0.0) if sub else 0.0)
    _CLASS_BONUS_CACHE[ck] = val
    return val


def is_arcane(char: Character) -> bool:
    sub = get_subclass(char)
    return get_class_spec(char.dnd_class).is_arcane or bool(sub and sub.arcane)


# ---- generation -------------------------------------------------------------------------------


def build_sheet(world: World, char: Character) -> None:
    """(Re)build ability scores, skill proficiencies and, when eligible, the subclass."""
    feat = features(char.dnd_class)
    rng = _char_rng(world, char, f"sheet:{char.dnd_class}")
    rolls = sorted((_roll_4d6(rng) for _ in range(6)), reverse=True)
    scores: dict[str, int] = {}
    for ab, val in zip(feat.primary, rolls[:3]):
        scores[ab] = val
    rest = [a for a in ABILITIES if a not in scores]
    rng.shuffle(rest)
    for ab, val in zip(rest, rolls[3:]):
        scores[ab] = val
    for ab, v in _RACE_ASI.get(char.race, {}).items():
        scores[ab] += v
    for ab, v in _SUBRACE_ASI.get(char.subrace_id, {}).items():
        scores[ab] += v
    for trait, ab in _TRAIT_ABILITY.items():
        if char.trait(trait) >= 0.72:
            scores[ab] += 1
    char.abilities = {a: max(3, min(20, scores[a])) for a in ABILITIES}

    pool = list(feat.skills)
    weights = [1.0 + 0.25 * max(0, modifier(char.abilities[SKILLS[s]])) for s in pool]
    chosen: list[str] = []
    for _ in range(min(feat.skill_count, len(pool))):
        pick = rng.choices(range(len(pool)), weights=weights)[0]
        chosen.append(pool.pop(pick))
        weights.pop(pick)
    char.proficiencies = chosen
    char.subclass = None
    ensure_subclass(world, char)


def ensure_subclass(world: World, char: Character) -> None:
    """Pick a subclass once the character reaches level 3 (idempotent)."""
    if char.subclass or char.level < SUBCLASS_LEVEL:
        return
    subs = features(char.dnd_class).subclasses
    rng = _char_rng(world, char, f"subclass:{char.dnd_class}")
    weights = []
    for s in subs:
        lead = SKILLS[s.skills[0]] if s.skills else "STR"
        weights.append(1.0 + 0.2 * max(0, modifier(char.abilities.get(lead, 10))))
    pick = subs[rng.choices(range(len(subs)), weights=weights)[0]]
    char.subclass = pick.id
    for sk in pick.skills:
        if sk not in char.proficiencies:
            char.proficiencies.append(sk)


def ensure_sheet(world: World, char: Character) -> None:
    """Fill a missing sheet (characters from older checkpoints) and any due subclass."""
    if not char.abilities:
        build_sheet(world, char)
    else:
        ensure_subclass(world, char)
