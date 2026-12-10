"""Character Psychology, 36 Personality Traits, 12 Complexes & Deep Flaws, and 14 Multi-Stage Ambition Arcs.

Pure-Python, deterministic, O(active notables) 5-year tick engine giving both Rulers
and Non-Rulers (Heirs, Consorts, Adventurers, Archmages, Nobles) autonomous agency
that reshapes Pantheon Ascension, Lichdom, Legendary Relics, Dragons, Warfare, and Dynasties.
"""

from __future__ import annotations

from dataclasses import dataclass
import random
from typing import Any, Callable

from simworld.models import Character, Faction, Settlement, World
from simworld.races import get_race_spec
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]
KillCharFn = Callable[[Character, str], None]
DeclareWarFn = Callable[[World, Faction, Faction, str, random.Random, EmitFn], object]


# =============================================================================
# 1. 36-TRAIT PERSONALITY CATALOG (Strict opposite-pair mutual exclusion)
# =============================================================================
@dataclass(frozen=True, slots=True)
class PersonalityTraitSpec:
    id: str
    label: str
    description: str
    tone: str  # "VIRTUE", "NEUTRAL", "VICE"
    conflicts_with: tuple[str, ...]
    skill_deltas: tuple[tuple[str, int], ...] = ()
    ai_biases: tuple[tuple[str, float], ...] = ()
    warfare_mod: float = 0.0
    fertility_mod: float = 1.0
    lifespan_delta: int = 0
    ambition_speed_mod: float = 0.0
    preferred_ambitions: tuple[str, ...] = ()
    trait_axis: tuple[str, bool] = ("courage", True)  # (float trait key, high_is_true)


PERSONALITY_TRAIT_CATALOG: dict[str, PersonalityTraitSpec] = {
    # Courage
    "brave": PersonalityTraitSpec(
        id="brave",
        label="Brave",
        description="Challenges or danger, this character fears nothing",
        tone="VIRTUE",
        conflicts_with=("craven",),
        skill_deltas=(("martial", 8),),
        ai_biases=(("RAID_CONQUER", 0.08), ("ATTEMPT_DRAGON_BOND", 0.10), ("EVACUATE_RELOCATE", -0.10)),
        warfare_mod=0.06,
        ambition_speed_mod=0.06,
        preferred_ambitions=("DRAGON_SLAYER", "GRAND_CONQUEROR", "WORLD_EXPLORER"),
        trait_axis=("courage", True),
    ),
    "craven": PersonalityTraitSpec(
        id="craven",
        label="Craven",
        description="This character does not enjoy being challenged, or scared, at all.",
        tone="VICE",
        conflicts_with=("brave",),
        skill_deltas=(("martial", -8), ("intrigue", 4)),
        ai_biases=(("EVACUATE_RELOCATE", 0.14), ("FORTIFY_SHELTER", 0.10), ("RAID_CONQUER", -0.12), ("ATTEMPT_DRAGON_BOND", -0.15)),
        warfare_mod=-0.08,
        ambition_speed_mod=-0.08,
        preferred_ambitions=("HOARD_WEALTH", "SHADOW_MASTERMIND"),
        trait_axis=("courage", False),
    ),
    # Temper
    "calm": PersonalityTraitSpec(
        id="calm",
        label="Calm",
        description="This character takes things in stride, leading a slow-paced life.",
        tone="NEUTRAL",
        conflicts_with=("wrathful",),
        skill_deltas=(("diplomacy", 6), ("intrigue", 4)),
        ai_biases=(("DIPLOMACY_TRADE", 0.07), ("FARM_STOCKPILE", 0.05), ("RAID_CONQUER", -0.06)),
        preferred_ambitions=("DYNASTIC_ARCHITECT", "DRAGON_FRIEND", "ARCANE_SUPREMACY"),
        trait_axis=("caution", True),
    ),
    "wrathful": PersonalityTraitSpec(
        id="wrathful",
        label="Wrathful",
        description="This character is quick to anger and fury.",
        tone="VICE",
        conflicts_with=("calm",),
        skill_deltas=(("martial", 7), ("diplomacy", -6)),
        ai_biases=(("RAID_CONQUER", 0.12), ("DIPLOMACY_TRADE", -0.08)),
        warfare_mod=0.05,
        preferred_ambitions=("GRAND_CONQUEROR", "DRAGON_SLAYER", "AVENGING_NEMESIS"),
        trait_axis=("courage", True),
    ),
    # Chastity
    "chaste": PersonalityTraitSpec(
        id="chaste",
        label="Chaste",
        description="This character dislikes intimate contact, avoiding the temptations of the flesh.",
        tone="NEUTRAL",
        conflicts_with=("lustful",),
        skill_deltas=(("learning", 6),),
        ai_biases=(("RESEARCH_ARCANE", 0.05),),
        fertility_mod=0.65,
        preferred_ambitions=("DIVINE_HERALD", "ARCANE_SUPREMACY", "MORTAL_ASCENSION"),
        trait_axis=("caution", True),
    ),
    "lustful": PersonalityTraitSpec(
        id="lustful",
        label="Lustful",
        description="Carnal desires burn hot in this character's core.",
        tone="VICE",
        conflicts_with=("chaste",),
        skill_deltas=(("intrigue", 5), ("diplomacy", 3)),
        ai_biases=(("DIPLOMACY_TRADE", 0.04),),
        fertility_mod=1.28,
        preferred_ambitions=("DYNASTIC_ARCHITECT", "HOARD_WEALTH", "USURP_POWER"),
        trait_axis=("ambition", True),
    ),
    # Drive
    "content": PersonalityTraitSpec(
        id="content",
        label="Content",
        description="What they already have, be it much or little, is enough for this character",
        tone="NEUTRAL",
        conflicts_with=("ambitious",),
        skill_deltas=(("stewardship", 5), ("diplomacy", 4)),
        ai_biases=(("FARM_STOCKPILE", 0.09), ("FORTIFY_SHELTER", 0.06), ("RAID_CONQUER", -0.10)),
        ambition_speed_mod=-0.22,
        preferred_ambitions=("DYNASTIC_ARCHITECT", "DRAGON_FRIEND"),
        trait_axis=("ambition", False),
    ),
    "ambitious": PersonalityTraitSpec(
        id="ambitious",
        label="Ambitious",
        description="This character knows what they want, and they are not afraid to try and get it.",
        tone="NEUTRAL",
        conflicts_with=("content",),
        skill_deltas=(("stewardship", 4), ("martial", 4), ("intrigue", 4), ("learning", 4)),
        ai_biases=(("LAUNCH_EXPEDITION", 0.08), ("RAID_CONQUER", 0.07), ("RESEARCH_ARCANE", 0.05)),
        ambition_speed_mod=0.25,
        preferred_ambitions=("GRAND_CONQUEROR", "USURP_POWER", "MORTAL_ASCENSION", "SEEK_IMMORTALITY"),
        trait_axis=("ambition", True),
    ),
    # Work Ethic
    "diligent": PersonalityTraitSpec(
        id="diligent",
        label="Diligent",
        description="This character does not shy away from hard work.",
        tone="VIRTUE",
        conflicts_with=("lazy",),
        skill_deltas=(("stewardship", 7), ("craft", 7), ("learning", 4)),
        ai_biases=(("FARM_STOCKPILE", 0.06), ("FORTIFY_SHELTER", 0.06), ("RESEARCH_ARCANE", 0.06)),
        ambition_speed_mod=0.15,
        preferred_ambitions=("DYNASTIC_ARCHITECT", "ARCANE_SUPREMACY", "RELIC_COLLECTOR"),
        trait_axis=("caution", True),
    ),
    "lazy": PersonalityTraitSpec(
        id="lazy",
        label="Lazy",
        description="The easiest road in life is the road most taken by this character.",
        tone="VICE",
        conflicts_with=("diligent",),
        skill_deltas=(("stewardship", -6), ("craft", -5)),
        ai_biases=(("FARM_STOCKPILE", -0.06), ("FORTIFY_SHELTER", -0.06)),
        ambition_speed_mod=-0.20,
        preferred_ambitions=("HOARD_WEALTH",),
        trait_axis=("ambition", False),
    ),
    # Grudge
    "forgiving": PersonalityTraitSpec(
        id="forgiving",
        label="Forgiving",
        description="This character is quick to move on from most things.",
        tone="VIRTUE",
        conflicts_with=("vengeful",),
        skill_deltas=(("diplomacy", 7), ("intrigue", -4)),
        ai_biases=(("DIPLOMACY_TRADE", 0.10), ("RAID_CONQUER", -0.08)),
        preferred_ambitions=("DYNASTIC_ARCHITECT", "DRAGON_FRIEND", "DIVINE_HERALD"),
        trait_axis=("empathy", True),
    ),
    "vengeful": PersonalityTraitSpec(
        id="vengeful",
        label="Vengeful",
        description="This character is slow to forget a slight or someone who does them wrong.",
        tone="VICE",
        conflicts_with=("forgiving",),
        skill_deltas=(("intrigue", 6), ("martial", 4), ("diplomacy", -5)),
        ai_biases=(("RAID_CONQUER", 0.10), ("DIPLOMACY_TRADE", -0.08)),
        ambition_speed_mod=0.08,
        preferred_ambitions=("AVENGING_NEMESIS", "USURP_POWER", "SHADOW_MASTERMIND"),
        trait_axis=("empathy", False),
    ),
    # Wealth
    "generous": PersonalityTraitSpec(
        id="generous",
        label="Generous",
        description="Acts of benevolence and charity are no strangers to this character.",
        tone="VIRTUE",
        conflicts_with=("greedy",),
        skill_deltas=(("diplomacy", 8), ("stewardship", -3)),
        ai_biases=(("DIPLOMACY_TRADE", 0.08), ("FARM_STOCKPILE", 0.05)),
        preferred_ambitions=("DYNASTIC_ARCHITECT", "DIVINE_HERALD", "DRAGON_FRIEND"),
        trait_axis=("empathy", True),
    ),
    "greedy": PersonalityTraitSpec(
        id="greedy",
        label="Greedy",
        description="This character keeps a tight grip on their purse and is always looking for ways to engorge it.",
        tone="VICE",
        conflicts_with=("generous",),
        skill_deltas=(("stewardship", 7), ("diplomacy", -5)),
        ai_biases=(("DIPLOMACY_TRADE", 0.08), ("RAID_CONQUER", 0.06)),
        ambition_speed_mod=0.08,
        preferred_ambitions=("HOARD_WEALTH", "RELIC_COLLECTOR", "USURP_POWER"),
        trait_axis=("cunning", True),
    ),
    # Sociability
    "gregarious": PersonalityTraitSpec(
        id="gregarious",
        label="Gregarious",
        description="This character enjoys spending time with other people.",
        tone="VIRTUE",
        conflicts_with=("shy",),
        skill_deltas=(("diplomacy", 8),),
        ai_biases=(("DIPLOMACY_TRADE", 0.10),),
        preferred_ambitions=("DYNASTIC_ARCHITECT", "WORLD_EXPLORER", "HOARD_WEALTH"),
        trait_axis=("empathy", True),
    ),
    "shy": PersonalityTraitSpec(
        id="shy",
        label="Shy",
        description="This character prefers to avoid interacting with other people.",
        tone="NEUTRAL",
        conflicts_with=("gregarious",),
        skill_deltas=(("learning", 6), ("diplomacy", -7)),
        ai_biases=(("RESEARCH_ARCANE", 0.08), ("DIPLOMACY_TRADE", -0.09)),
        preferred_ambitions=("ARCANE_SUPREMACY", "RELIC_COLLECTOR", "SEEK_IMMORTALITY"),
        trait_axis=("caution", True),
    ),
    # Integrity
    "honest": PersonalityTraitSpec(
        id="honest",
        label="Honest",
        description="This character values truth and sincerity highly",
        tone="VIRTUE",
        conflicts_with=("deceitful",),
        skill_deltas=(("diplomacy", 7), ("intrigue", -7)),
        ai_biases=(("DIPLOMACY_TRADE", 0.08),),
        preferred_ambitions=("DYNASTIC_ARCHITECT", "DIVINE_HERALD", "DRAGON_FRIEND"),
        trait_axis=("cunning", False),
    ),
    "deceitful": PersonalityTraitSpec(
        id="deceitful",
        label="Deceitful",
        description="To lie and deceive is in this character's nature.",
        tone="VICE",
        conflicts_with=("honest",),
        skill_deltas=(("intrigue", 10), ("diplomacy", -5)),
        ai_biases=(("RAID_CONQUER", 0.04),),
        ambition_speed_mod=0.08,
        preferred_ambitions=("SHADOW_MASTERMIND", "USURP_POWER", "RELIC_COLLECTOR"),
        trait_axis=("cunning", True),
    ),
    # Ego
    "humble": PersonalityTraitSpec(
        id="humble",
        label="Humble",
        description="This character does not ask for much in life.",
        tone="VIRTUE",
        conflicts_with=("arrogant",),
        skill_deltas=(("diplomacy", 5), ("learning", 4)),
        ai_biases=(("FARM_STOCKPILE", 0.06), ("FORTIFY_SHELTER", 0.05)),
        preferred_ambitions=("DYNASTIC_ARCHITECT", "DRAGON_FRIEND", "DIVINE_HERALD"),
        trait_axis=("ambition", False),
    ),
    "arrogant": PersonalityTraitSpec(
        id="arrogant",
        label="Arrogant",
        description="This character has no problem with their sense of worth.",
        tone="VICE",
        conflicts_with=("humble",),
        skill_deltas=(("martial", 4), ("diplomacy", -5)),
        ai_biases=(("RAID_CONQUER", 0.08), ("ATTEMPT_DRAGON_BOND", 0.08), ("EVACUATE_RELOCATE", -0.09)),
        ambition_speed_mod=0.08,
        preferred_ambitions=("MORTAL_ASCENSION", "GRAND_CONQUEROR", "ARCANE_SUPREMACY"),
        trait_axis=("ambition", True),
    ),
    # Law
    "just": PersonalityTraitSpec(
        id="just",
        label="Just",
        description="This character has a strong sense of justice",
        tone="VIRTUE",
        conflicts_with=("arbitrary",),
        skill_deltas=(("stewardship", 7), ("diplomacy", 5)),
        ai_biases=(("FORTIFY_SHELTER", 0.06), ("DIPLOMACY_TRADE", 0.06)),
        preferred_ambitions=("DYNASTIC_ARCHITECT", "DIVINE_HERALD", "DRAGON_SLAYER"),
        trait_axis=("empathy", True),
    ),
    "arbitrary": PersonalityTraitSpec(
        id="arbitrary",
        label="Arbitrary",
        description="This character does their own thing and has little regard for others.",
        tone="VICE",
        conflicts_with=("just",),
        skill_deltas=(("intrigue", 6), ("stewardship", -5)),
        ai_biases=(("RAID_CONQUER", 0.06), ("LAUNCH_EXPEDITION", 0.06)),
        preferred_ambitions=("USURP_POWER", "SHADOW_MASTERMIND", "HOARD_WEALTH"),
        trait_axis=("cunning", True),
    ),
    # Tempo
    "patient": PersonalityTraitSpec(
        id="patient",
        label="Patient",
        description="To wait and bide their time is a specialty of this character",
        tone="VIRTUE",
        conflicts_with=("impatient",),
        skill_deltas=(("learning", 6), ("intrigue", 5)),
        ai_biases=(("RESEARCH_ARCANE", 0.07), ("FORTIFY_SHELTER", 0.05)),
        preferred_ambitions=("SEEK_IMMORTALITY", "SHADOW_MASTERMIND", "ARCANE_SUPREMACY"),
        trait_axis=("caution", True),
    ),
    "impatient": PersonalityTraitSpec(
        id="impatient",
        label="Impatient",
        description="This character thinks that most things should happen fast: ideally they should happen now.",
        tone="VICE",
        conflicts_with=("patient",),
        skill_deltas=(("martial", 4), ("learning", -4)),
        ai_biases=(("RAID_CONQUER", 0.07), ("LAUNCH_EXPEDITION", 0.08), ("FORTIFY_SHELTER", -0.06)),
        ambition_speed_mod=0.10,
        preferred_ambitions=("GRAND_CONQUEROR", "USURP_POWER", "WORLD_EXPLORER"),
        trait_axis=("caution", False),
    ),
    # Moderation
    "temperate": PersonalityTraitSpec(
        id="temperate",
        label="Temperate",
        description="According to this character, it's best to enjoy things in moderation.",
        tone="VIRTUE",
        conflicts_with=("gluttonous",),
        skill_deltas=(("stewardship", 6),),
        ai_biases=(("FARM_STOCKPILE", 0.08),),
        lifespan_delta=4,
        preferred_ambitions=("DYNASTIC_ARCHITECT", "ARCANE_SUPREMACY"),
        trait_axis=("caution", True),
    ),
    "gluttonous": PersonalityTraitSpec(
        id="gluttonous",
        label="Gluttonous",
        description="This character scoffs at moderation; they want it all",
        tone="VICE",
        conflicts_with=("temperate",),
        skill_deltas=(("stewardship", -5),),
        ai_biases=(("FARM_STOCKPILE", -0.06), ("HOARD_WEALTH", 0.05)),
        lifespan_delta=-3,
        preferred_ambitions=("HOARD_WEALTH", "RELIC_COLLECTOR"),
        trait_axis=("caution", False),
    ),
    # Trust
    "trusting": PersonalityTraitSpec(
        id="trusting",
        label="Trusting",
        description="This character is quick to place their faith in others",
        tone="NEUTRAL",
        conflicts_with=("paranoid",),
        skill_deltas=(("diplomacy", 6), ("intrigue", -6)),
        ai_biases=(("DIPLOMACY_TRADE", 0.10),),
        preferred_ambitions=("DRAGON_FRIEND", "DYNASTIC_ARCHITECT", "DIVINE_HERALD"),
        trait_axis=("empathy", True),
    ),
    "paranoid": PersonalityTraitSpec(
        id="paranoid",
        label="Paranoid",
        description="This character sees enemies in every shadow",
        tone="VICE",
        conflicts_with=("trusting",),
        skill_deltas=(("intrigue", 8), ("diplomacy", -7)),
        ai_biases=(("FORTIFY_SHELTER", 0.12), ("DIPLOMACY_TRADE", -0.11)),
        preferred_ambitions=("SHADOW_MASTERMIND", "SEEK_IMMORTALITY", "USURP_POWER"),
        trait_axis=("caution", True),
    ),
    # Faith
    "zealous": PersonalityTraitSpec(
        id="zealous",
        label="Zealous",
        description="Religious conviction burns bright at the center of this character.",
        tone="NEUTRAL",
        conflicts_with=("cynical",),
        skill_deltas=(("martial", 5), ("learning", 4)),
        ai_biases=(("RAID_CONQUER", 0.06),),
        ambition_speed_mod=0.06,
        preferred_ambitions=("DIVINE_HERALD", "MORTAL_ASCENSION", "DRAGON_SLAYER"),
        trait_axis=("empathy", True),
    ),
    "cynical": PersonalityTraitSpec(
        id="cynical",
        label="Cynical",
        description="This character trusts the self-interest of others above all else.",
        tone="NEUTRAL",
        conflicts_with=("zealous",),
        skill_deltas=(("intrigue", 6), ("learning", 5)),
        ai_biases=(("RESEARCH_ARCANE", 0.08),),
        preferred_ambitions=("ARCANE_SUPREMACY", "HOARD_WEALTH", "SHADOW_MASTERMIND"),
        trait_axis=("cunning", True),
    ),
    # Empathy (3-way mutual exclusion)
    "compassionate": PersonalityTraitSpec(
        id="compassionate",
        label="Compassionate",
        description="Both merciful and sympathetic, this character is warmhearted.",
        tone="VIRTUE",
        conflicts_with=("callous", "sadistic"),
        skill_deltas=(("diplomacy", 7), ("intrigue", -5)),
        ai_biases=(("DIPLOMACY_TRADE", 0.09), ("FARM_STOCKPILE", 0.06), ("RAID_CONQUER", -0.10)),
        preferred_ambitions=("DRAGON_FRIEND", "DYNASTIC_ARCHITECT", "DIVINE_HERALD"),
        trait_axis=("empathy", True),
    ),
    "callous": PersonalityTraitSpec(
        id="callous",
        label="Callous",
        description="Being called both heartless and cold-blooded, this character is indifferent to most.",
        tone="VICE",
        conflicts_with=("compassionate", "sadistic"),
        skill_deltas=(("intrigue", 6), ("diplomacy", -5)),
        ai_biases=(("RAID_CONQUER", 0.07), ("DIPLOMACY_TRADE", -0.06)),
        preferred_ambitions=("SEEK_IMMORTALITY", "GRAND_CONQUEROR", "USURP_POWER"),
        trait_axis=("empathy", False),
    ),
    "sadistic": PersonalityTraitSpec(
        id="sadistic",
        label="Sadistic",
        description="Few things bring this character as much joy as the suffering of others.",
        tone="VICE",
        conflicts_with=("compassionate", "callous"),
        skill_deltas=(("intrigue", 7), ("martial", 5), ("diplomacy", -9)),
        ai_biases=(("RAID_CONQUER", 0.14), ("DIPLOMACY_TRADE", -0.12)),
        warfare_mod=0.07,
        preferred_ambitions=("GRAND_CONQUEROR", "AVENGING_NEMESIS", "SEEK_IMMORTALITY"),
        trait_axis=("empathy", False),
    ),
    # Resolve
    "fickle": PersonalityTraitSpec(
        id="fickle",
        label="Fickle",
        description="This character changes their mind more often than not, making them hard to predict.",
        tone="NEUTRAL",
        conflicts_with=("stubborn",),
        skill_deltas=(("intrigue", 3), ("stewardship", -4)),
        ai_biases=(("LAUNCH_EXPEDITION", 0.05),),
        ambition_speed_mod=-0.05,
        preferred_ambitions=("WORLD_EXPLORER", "RELIC_COLLECTOR"),
        trait_axis=("curiosity", True),
    ),
    "stubborn": PersonalityTraitSpec(
        id="stubborn",
        label="Stubborn",
        description="This character does not back down for anything.",
        tone="NEUTRAL",
        conflicts_with=("fickle",),
        skill_deltas=(("stewardship", 6), ("martial", 4)),
        ai_biases=(("FORTIFY_SHELTER", 0.08), ("EVACUATE_RELOCATE", -0.08)),
        ambition_speed_mod=0.08,
        preferred_ambitions=("DYNASTIC_ARCHITECT", "DRAGON_SLAYER", "SEEK_IMMORTALITY"),
        trait_axis=("courage", True),
    ),
    # Wildcard
    "eccentric": PersonalityTraitSpec(
        id="eccentric",
        label="Eccentric",
        description="This character’s behavior is seen by others to be erratic and irrational, but there appears to be some method to the madness",
        tone="NEUTRAL",
        conflicts_with=(),
        skill_deltas=(("learning", 8), ("craft", 6)),
        ai_biases=(("RESEARCH_ARCANE", 0.11), ("LAUNCH_EXPEDITION", 0.08), ("ATTEMPT_DRAGON_BOND", 0.08)),
        ambition_speed_mod=0.10,
        preferred_ambitions=("ARCANE_SUPREMACY", "WORLD_EXPLORER", "RELIC_COLLECTOR", "DRAGON_FRIEND"),
        trait_axis=("curiosity", True),
    ),
}

ALL_PERSONALITY_TRAIT_IDS: tuple[str, ...] = tuple(PERSONALITY_TRAIT_CATALOG.keys())


# =============================================================================
# 2. 12 PSYCHOLOGICAL COMPLEXES & DEEP FLAWS (Zero overlap with 36 traits)
# =============================================================================
@dataclass(frozen=True, slots=True)
class FlawOrComplexSpec:
    id: str
    label: str
    category: str  # "COMPLEX" or "FLAW"
    description: str
    conflicts_with: tuple[str, ...] = ()
    trait_conflicts: tuple[str, ...] = ()
    trait_synergies: tuple[str, ...] = ()
    ai_biases: tuple[tuple[str, float], ...] = ()
    warfare_mod: float = 0.0
    preferred_ambitions: tuple[str, ...] = ()


FLAW_CATALOG: dict[str, FlawOrComplexSpec] = {
    # --- 7 Psychological Complexes ---
    "GOD_COMPLEX": FlawOrComplexSpec(
        id="GOD_COMPLEX",
        label="God Complex",
        category="COMPLEX",
        description="Convinced of personal divinity; demands veneration and pursues apotheosis above mortal law.",
        conflicts_with=("INFERIORITY_COMPLEX", "MARTYR_COMPLEX"),
        trait_conflicts=("humble", "content", "craven"),
        trait_synergies=("arrogant", "ambitious", "zealous", "eccentric"),
        ai_biases=(("RESEARCH_ARCANE", 0.10), ("RAID_CONQUER", 0.08), ("EVACUATE_RELOCATE", -0.14)),
        warfare_mod=0.04,
        preferred_ambitions=("MORTAL_ASCENSION", "SEEK_IMMORTALITY", "ARCANE_SUPREMACY"),
    ),
    "SUPERIORITY_COMPLEX": FlawOrComplexSpec(
        id="SUPERIORITY_COMPLEX",
        label="Superiority Complex",
        category="COMPLEX",
        description="Scorns peers and neighbors as inferior; refuses equal alliances and hungers for dominance.",
        conflicts_with=("INFERIORITY_COMPLEX",),
        trait_conflicts=("humble", "shy", "compassionate"),
        trait_synergies=("arrogant", "callous", "ambitious", "stubborn"),
        ai_biases=(("RAID_CONQUER", 0.11), ("DIPLOMACY_TRADE", -0.11)),
        warfare_mod=0.05,
        preferred_ambitions=("GRAND_CONQUEROR", "ARCANE_SUPREMACY", "RELIC_COLLECTOR"),
    ),
    "INFERIORITY_COMPLEX": FlawOrComplexSpec(
        id="INFERIORITY_COMPLEX",
        label="Inferiority Complex",
        category="COMPLEX",
        description="Haunted by inadequacy; desperately overcompensates through coups, relic hunts, or reckless feats.",
        conflicts_with=("GOD_COMPLEX", "SUPERIORITY_COMPLEX", "HUBRIS"),
        trait_conflicts=("arrogant", "content"),
        trait_synergies=("shy", "craven", "ambitious", "vengeful", "impatient"),
        ai_biases=(("LAUNCH_EXPEDITION", 0.10), ("ATTEMPT_DRAGON_BOND", 0.08)),
        preferred_ambitions=("USURP_POWER", "RELIC_COLLECTOR", "DRAGON_SLAYER"),
    ),
    "MESSIAH_COMPLEX": FlawOrComplexSpec(
        id="MESSIAH_COMPLEX",
        label="Messiah Complex",
        category="COMPLEX",
        description="Believes only they can save the realm; imposes zealous crusades and sweeping reforms at any cost.",
        conflicts_with=("BLOODLUST", "DECADENT"),
        trait_conflicts=("sadistic", "callous", "cynical", "lazy"),
        trait_synergies=("zealous", "compassionate", "ambitious", "just"),
        ai_biases=(("FORTIFY_SHELTER", 0.08), ("DIPLOMACY_TRADE", 0.06)),
        warfare_mod=0.05,
        preferred_ambitions=("DIVINE_HERALD", "MORTAL_ASCENSION", "DRAGON_SLAYER"),
    ),
    "MARTYR_COMPLEX": FlawOrComplexSpec(
        id="MARTYR_COMPLEX",
        label="Martyr Complex",
        category="COMPLEX",
        description="Drawn toward noble self-sacrifice; defends kin fiercely even at fatal personal risk.",
        conflicts_with=("GOD_COMPLEX", "DECADENT", "DEATH_OBSESSED"),
        trait_conflicts=("greedy", "sadistic", "craven", "callous"),
        trait_synergies=("compassionate", "humble", "brave", "just"),
        ai_biases=(("FORTIFY_SHELTER", 0.12), ("FARM_STOCKPILE", 0.06), ("EVACUATE_RELOCATE", -0.06)),
        warfare_mod=0.04,
        preferred_ambitions=("DRAGON_SLAYER", "DYNASTIC_ARCHITECT", "DIVINE_HERALD"),
    ),
    "PERSECUTION_COMPLEX": FlawOrComplexSpec(
        id="PERSECUTION_COMPLEX",
        label="Persecution Complex",
        category="COMPLEX",
        description="Convinced hidden cabals conspire against them; strikes first and fortifies in isolation.",
        conflicts_with=("RECKLESS",),
        trait_conflicts=("trusting", "gregarious", "forgiving"),
        trait_synergies=("paranoid", "cynical", "vengeful", "shy"),
        ai_biases=(("FORTIFY_SHELTER", 0.14), ("DIPLOMACY_TRADE", -0.14)),
        preferred_ambitions=("SHADOW_MASTERMIND", "USURP_POWER", "SEEK_IMMORTALITY"),
    ),
    "HERO_COMPLEX": FlawOrComplexSpec(
        id="HERO_COMPLEX",
        label="Hero Complex",
        category="COMPLEX",
        description="Obsessed with mythic glory and adulation; charges headlong into wyrms, dungeons, and impossible foes.",
        conflicts_with=("DECADENT",),
        trait_conflicts=("craven", "lazy", "callous", "sadistic"),
        trait_synergies=("brave", "arrogant", "generous", "impatient"),
        ai_biases=(("ATTEMPT_DRAGON_BOND", 0.10), ("LAUNCH_EXPEDITION", 0.11), ("EVACUATE_RELOCATE", -0.12)),
        warfare_mod=0.06,
        preferred_ambitions=("DRAGON_SLAYER", "WORLD_EXPLORER", "RELIC_COLLECTOR"),
    ),
    # --- 5 Deep Fatal Obsessions / Flaws ---
    "DEATH_OBSESSED": FlawOrComplexSpec(
        id="DEATH_OBSESSED",
        label="Death-Obsessed",
        category="FLAW",
        description="Terrified of mortality; drawn irresistibly toward forbidden longevity rituals and undeath.",
        conflicts_with=("MARTYR_COMPLEX",),
        trait_conflicts=("content",),
        trait_synergies=("paranoid", "ambitious", "callous", "cynical"),
        ai_biases=(("RESEARCH_ARCANE", 0.14),),
        preferred_ambitions=("SEEK_IMMORTALITY", "ARCANE_SUPREMACY"),
    ),
    "BLOODLUST": FlawOrComplexSpec(
        id="BLOODLUST",
        label="Bloodlust",
        category="FLAW",
        description="Craves battlefield carnage; prolongs wars, sacks cities brutally, and provokes coalitions.",
        conflicts_with=("MESSIAH_COMPLEX",),
        trait_conflicts=("compassionate", "forgiving", "calm", "craven"),
        trait_synergies=("wrathful", "sadistic", "brave", "vengeful"),
        ai_biases=(("RAID_CONQUER", 0.16), ("DIPLOMACY_TRADE", -0.12)),
        warfare_mod=0.08,
        preferred_ambitions=("GRAND_CONQUEROR", "DRAGON_SLAYER", "AVENGING_NEMESIS"),
    ),
    "HUBRIS": FlawOrComplexSpec(
        id="HUBRIS",
        label="Fatal Hubris",
        category="FLAW",
        description="Overestimates own brilliance and destiny; ignores warnings and courts catastrophic backfires.",
        conflicts_with=("INFERIORITY_COMPLEX",),
        trait_conflicts=("humble", "craven", "patient"),
        trait_synergies=("arrogant", "ambitious", "impatient", "brave"),
        ai_biases=(("RAID_CONQUER", 0.09), ("RESEARCH_ARCANE", 0.08), ("EVACUATE_RELOCATE", -0.15)),
        warfare_mod=0.05,
        preferred_ambitions=("MORTAL_ASCENSION", "ARCANE_SUPREMACY", "GRAND_CONQUEROR"),
    ),
    "DECADENT": FlawOrComplexSpec(
        id="DECADENT",
        label="Decadent",
        category="FLAW",
        description="Indulgent and neglectful of duty; drains stores and defense, inviting usurpers and coups.",
        conflicts_with=("MESSIAH_COMPLEX", "MARTYR_COMPLEX", "HERO_COMPLEX"),
        trait_conflicts=("diligent", "temperate", "just"),
        trait_synergies=("gluttonous", "lazy", "lustful", "greedy"),
        ai_biases=(("FARM_STOCKPILE", -0.09), ("FORTIFY_SHELTER", -0.10)),
        warfare_mod=-0.10,
        preferred_ambitions=("HOARD_WEALTH",),
    ),
    "RECKLESS": FlawOrComplexSpec(
        id="RECKLESS",
        label="Reckless",
        category="FLAW",
        description="Impulsive high-stakes gambler who scorns safety for dazzling triumphs or sudden ruin.",
        conflicts_with=("PERSECUTION_COMPLEX",),
        trait_conflicts=("patient", "craven", "calm", "paranoid"),
        trait_synergies=("impatient", "brave", "fickle", "eccentric"),
        ai_biases=(("LAUNCH_EXPEDITION", 0.10), ("FORTIFY_SHELTER", -0.10), ("EVACUATE_RELOCATE", -0.12)),
        preferred_ambitions=("WORLD_EXPLORER", "DRAGON_SLAYER", "DRAGON_FRIEND"),
    ),
}

ALL_FLAW_IDS: tuple[str, ...] = tuple(FLAW_CATALOG.keys())


# =============================================================================
# 3. 14 MULTI-STAGE WORLD-INTEGRATED AMBITION ARCS
# =============================================================================
@dataclass(frozen=True, slots=True)
class AmbitionSpec:
    id: str
    label: str
    short_desc: str
    stage_labels: tuple[str, str, str]
    epithets: tuple[str, str, str]
    eligible_roles: tuple[str, ...]
    goal_text: str
    ai_biases: tuple[tuple[str, float], ...] = ()


AMBITION_CATALOG: dict[str, AmbitionSpec] = {
    "MORTAL_ASCENSION": AmbitionSpec(
        id="MORTAL_ASCENSION",
        label="Path to Apotheosis",
        short_desc="Transcend mortality to claim a divine domain or ascend as a Living Demigod.",
        stage_labels=("Prophetic Awakening", "Trials of Divinity", "Rite of Apotheosis"),
        epithets=("the Ascended", "the God-King", "the Apotheosized"),
        eligible_roles=("RULER", "FOUNDER", "HEIR", "ADVENTURER"),
        goal_text="Ascend Beyond Mortality into Divinity",
        ai_biases=(("RESEARCH_ARCANE", 0.12), ("DIPLOMACY_TRADE", 0.05)),
    ),
    "SEEK_IMMORTALITY": AmbitionSpec(
        id="SEEK_IMMORTALITY",
        label="Defy Death",
        short_desc="Conquer aging through forbidden Lichdom or the Ageless Elixir of Longevity.",
        stage_labels=("Forbidden Elixirs", "Soul-Binding Lore", "Defiance of the Grave"),
        epithets=("the Undying", "the Deathless", "the Ageless"),
        eligible_roles=("RULER", "FOUNDER", "HEIR", "ADVENTURER", "CONSORT"),
        goal_text="Defy Mortality and Achieve Eternal Life",
        ai_biases=(("RESEARCH_ARCANE", 0.16), ("FORTIFY_SHELTER", 0.05)),
    ),
    "RELIC_COLLECTOR": AmbitionSpec(
        id="RELIC_COLLECTOR",
        label="Seeker of All Relics",
        short_desc="Chart ruins, delve dungeons, and claim legendary artifacts to assemble a Vault of Ages.",
        stage_labels=("Charting Lost Relics", "Relic Expeditions & Heists", "Vault of Ages"),
        epithets=("the Relic-King", "the Arch-Collector", "Keeper of Relics"),
        eligible_roles=("RULER", "FOUNDER", "HEIR", "ADVENTURER", "CONSORT"),
        goal_text="Hunt and Collect the World's Legendary Relics",
        ai_biases=(("LAUNCH_EXPEDITION", 0.13), ("RESEARCH_ARCANE", 0.08), ("RAID_CONQUER", 0.06)),
    ),
    "DRAGON_SLAYER": AmbitionSpec(
        id="DRAGON_SLAYER",
        label="Wyrmsbane",
        short_desc="Hunt Great Dragons and Elder Wyrms to break their terror over the skies.",
        stage_labels=("Wyrm-Hunting Vow", "Stalking the Eastern Skies", "Slayer of Elder Wyrms"),
        epithets=("the Dragonslayer", "Wyrmsbane", "Scalebreaker"),
        eligible_roles=("RULER", "FOUNDER", "HEIR", "ADVENTURER"),
        goal_text="Slay Great Dragons and Break Wyrm Terror",
        ai_biases=(("FORTIFY_SHELTER", 0.09), ("RAID_CONQUER", 0.09), ("ATTEMPT_DRAGON_BOND", -0.15)),
    ),
    "DRAGON_FRIEND": AmbitionSpec(
        id="DRAGON_FRIEND",
        label="Wyrm-Whisperer",
        short_desc="Seek kinship with dragons, calm fiery migrations, and forge an enduring Dragonbond.",
        stage_labels=("Studying Draconic Tongues", "Truce of Ash & Wing", "Speaker of Dragons"),
        epithets=("the Dragonfriend", "Wyrm-Whisperer", "Flame-Kin"),
        eligible_roles=("RULER", "FOUNDER", "HEIR", "ADVENTURER", "CONSORT"),
        goal_text="Befriend the Great Wyrms and Forge a Dragonbond",
        ai_biases=(("ATTEMPT_DRAGON_BOND", 0.22), ("DIPLOMACY_TRADE", 0.07), ("RAID_CONQUER", -0.06)),
    ),
    "GRAND_CONQUEROR": AmbitionSpec(
        id="GRAND_CONQUEROR",
        label="Forge an Empire",
        short_desc="Unite rival realms beneath one iron banner through relentless military conquest.",
        stage_labels=("Iron Mobilization", "Campaign of Subjugation", "Imperial Hegemony"),
        epithets=("the Conqueror", "the Ironhand", "the Worldbreaker"),
        eligible_roles=("RULER", "FOUNDER", "HEIR", "ADVENTURER"),
        goal_text="Conquer Rival Realms and Forge an Empire",
        ai_biases=(("RAID_CONQUER", 0.18), ("FORTIFY_SHELTER", 0.05), ("DIPLOMACY_TRADE", -0.08)),
    ),
    "USURP_POWER": AmbitionSpec(
        id="USURP_POWER",
        label="Seize the Throne",
        short_desc="Weave court conspiracies and launch a decisive coup to claim supreme authority.",
        stage_labels=("Whisper Network", "Court Conspiracy", "Palace Coup"),
        epithets=("the Usurper", "the Shadow-Crowned", "the Schemer"),
        eligible_roles=("HEIR", "CONSORT", "ADVENTURER", "RULER"),
        goal_text="Seize the Crown Through Intrigue and Coup",
        ai_biases=(("RAID_CONQUER", 0.09),),
    ),
    "HOARD_WEALTH": AmbitionSpec(
        id="HOARD_WEALTH",
        label="Master of Coin",
        short_desc="Dominate trade networks, amass vast personal treasure, and sponsor golden-age wealth.",
        stage_labels=("Trade Ventures", "Guild Monopolies", "Golden Mogul"),
        epithets=("the Golden", "the Gilded", "the Magnate"),
        eligible_roles=("RULER", "FOUNDER", "HEIR", "CONSORT", "ADVENTURER"),
        goal_text="Monopolize Trade and Amass Unrivaled Wealth",
        ai_biases=(("DIPLOMACY_TRADE", 0.16), ("FARM_STOCKPILE", 0.06)),
    ),
    "ARCANE_SUPREMACY": AmbitionSpec(
        id="ARCANE_SUPREMACY",
        label="Master the Weave",
        short_desc="Unlock supreme arcane breakthroughs, ley-line mastery, and grand magical works.",
        stage_labels=("Ley-Line Studies", "Grand Experiment", "Archmage Supreme"),
        epithets=("the Archmage", "the Starweaver", "the Spellbinder"),
        eligible_roles=("RULER", "FOUNDER", "HEIR", "ADVENTURER", "CONSORT"),
        goal_text="Unlock the Deepest Mysteries of the Weave",
        ai_biases=(("RESEARCH_ARCANE", 0.18),),
    ),
    "DIVINE_HERALD": AmbitionSpec(
        id="DIVINE_HERALD",
        label="Herald of Faith",
        short_desc="Spread sacred devotion across the continent and rise as a Living Saint or Chosen.",
        stage_labels=("Sacred Pilgrimage", "Crusade of Devotion", "Living Saint"),
        epithets=("the Radiant", "the Saint", "the Zealot"),
        eligible_roles=("RULER", "FOUNDER", "HEIR", "CONSORT", "ADVENTURER"),
        goal_text="Spread Sacred Faith and Stand as Divine Herald",
        ai_biases=(("DIPLOMACY_TRADE", 0.07), ("FORTIFY_SHELTER", 0.06)),
    ),
    "DYNASTIC_ARCHITECT": AmbitionSpec(
        id="DYNASTIC_ARCHITECT",
        label="Eternal Bloodline",
        short_desc="Build monuments, secure royal marriages, and establish an unbroken golden dynasty.",
        stage_labels=("Royal Covenants", "Great Civic Works", "Golden Dynasty"),
        epithets=("the Lawgiver", "the Builder", "the Steadfast"),
        eligible_roles=("RULER", "FOUNDER", "CONSORT", "HEIR"),
        goal_text="Build an Enduring Golden Dynasty and Great Works",
        ai_biases=(("FARM_STOCKPILE", 0.09), ("FORTIFY_SHELTER", 0.08), ("DIPLOMACY_TRADE", 0.09)),
    ),
    "WORLD_EXPLORER": AmbitionSpec(
        id="WORLD_EXPLORER",
        label="Uncharted Horizon",
        short_desc="Chart distant continents, map forgotten ruins, and decipher ancient civilizations.",
        stage_labels=("Charting the Coast", "Expeditions Beyond", "Grand Pathfinder"),
        epithets=("the Navigator", "the Pathfinder", "Far-Strider"),
        eligible_roles=("RULER", "FOUNDER", "HEIR", "ADVENTURER"),
        goal_text="Chart Unexplored Continents and Forgotten Ruins",
        ai_biases=(("LAUNCH_EXPEDITION", 0.18), ("RESEARCH_ARCANE", 0.05)),
    ),
    "SHADOW_MASTERMIND": AmbitionSpec(
        id="SHADOW_MASTERMIND",
        label="Unseen Hand",
        short_desc="Pull the strings of guilds, shadow cells, and rival courts from behind the throne.",
        stage_labels=("Shadow Infiltration", "Proxy Intrigue", "Puppetmaster of Realms"),
        epithets=("the Spider", "the Unseen", "the Whisper-Lord"),
        eligible_roles=("HEIR", "CONSORT", "ADVENTURER", "RULER"),
        goal_text="Control Courts and Guilds from the Shadows",
        ai_biases=(("FORTIFY_SHELTER", 0.06), ("RESEARCH_ARCANE", 0.05)),
    ),
    "AVENGING_NEMESIS": AmbitionSpec(
        id="AVENGING_NEMESIS",
        label="Oath of Vengeance",
        short_desc="Exact blood retribution against the rival house or realm that wronged their kin.",
        stage_labels=("Oath of Ash", "Relentless Vendetta", "Vengeance Fulfilled"),
        epithets=("the Avenger", "the Relentless", "the Red-Handed"),
        eligible_roles=("RULER", "FOUNDER", "HEIR", "CONSORT", "ADVENTURER"),
        goal_text="Exact Blood Vengeance Against Sworn Rivals",
        ai_biases=(("RAID_CONQUER", 0.15), ("DIPLOMACY_TRADE", -0.10)),
    ),
}

ALL_AMBITION_IDS: tuple[str, ...] = tuple(AMBITION_CATALOG.keys())


# =============================================================================
# 4. CONFLICT RESOLUTION & PROFILE INITIALIZATION
# =============================================================================
def can_add_personality_trait(char: Character, trait_id: str, max_traits: int = 3) -> bool:
    if trait_id not in PERSONALITY_TRAIT_CATALOG:
        return False
    if trait_id in char.personality_traits or len(char.personality_traits) >= max_traits:
        return False
    spec = PERSONALITY_TRAIT_CATALOG[trait_id]
    for existing in char.personality_traits:
        if existing in spec.conflicts_with:
            return False
        ex_spec = PERSONALITY_TRAIT_CATALOG.get(existing)
        if ex_spec is not None and trait_id in ex_spec.conflicts_with:
            return False
    for fid in char.flaws:
        fspec = FLAW_CATALOG.get(fid)
        if fspec is not None and trait_id in fspec.trait_conflicts:
            return False
    return True


def can_add_flaw(char: Character, flaw_id: str, max_flaws: int = 2) -> bool:
    if flaw_id not in FLAW_CATALOG:
        return False
    if flaw_id in char.flaws or len(char.flaws) >= max_flaws:
        return False
    fspec = FLAW_CATALOG[flaw_id]
    for existing in char.flaws:
        if existing in fspec.conflicts_with:
            return False
        ex_spec = FLAW_CATALOG.get(existing)
        if ex_spec is not None and flaw_id in ex_spec.conflicts_with:
            return False
    for tid in char.personality_traits:
        if tid in fspec.trait_conflicts:
            return False
    return True


def assign_personality_traits(char: Character, rng: random.Random, count: int = 3) -> list[str]:
    """Deterministically pick 3 non-conflicting traits weighted by the character's 6 float traits."""
    char.personality_traits = [t for t in char.personality_traits if t in PERSONALITY_TRAIT_CATALOG][:count]
    if len(char.personality_traits) >= count:
        return char.personality_traits

    scored: list[tuple[float, str]] = []
    for tid in ALL_PERSONALITY_TRAIT_IDS:
        spec = PERSONALITY_TRAIT_CATALOG[tid]
        axis_key, high_is_true = spec.trait_axis
        axis_val = char.trait(axis_key)
        affinity = axis_val if high_is_true else (1.0 - axis_val)
        # Mild weight so extreme float traits strongly steer personality while keeping variety
        weight = 0.25 + (affinity ** 1.6) * 1.4 + rng.uniform(0.0, 0.85)
        if tid == "eccentric":
            weight *= 0.65  # Keep Eccentric memorable (~8-12% of characters)
        scored.append((weight, tid))
    scored.sort(key=lambda item: (-item[0], item[1]))

    for _, tid in scored:
        if len(char.personality_traits) >= count:
            break
        if can_add_personality_trait(char, tid, max_traits=count):
            char.personality_traits.append(tid)
    return char.personality_traits


def assign_flaws_and_complexes(char: Character, rng: random.Random, max_flaws: int = 2) -> list[str]:
    """Assign 0-2 non-conflicting Complexes / Deep Flaws aligned with personality traits & drive."""
    char.flaws = [f for f in char.flaws if f in FLAW_CATALOG][:max_flaws]
    if len(char.flaws) >= max_flaws:
        return char.flaws

    # Driven/extreme characters are likelier to develop a Complex or Deep Flaw (~62% get 1, ~18% get 2)
    drive = char.trait("ambition")
    if "ambitious" in char.personality_traits or "arrogant" in char.personality_traits or "paranoid" in char.personality_traits:
        drive += 0.18
    if "content" in char.personality_traits or "calm" in char.personality_traits:
        drive -= 0.12

    target_count = 0
    roll = rng.random()
    if roll < clamp(0.14 + 0.14 * drive, 0.08, 0.30):
        target_count = 2
    elif roll < clamp(0.56 + 0.24 * drive, 0.42, 0.84):
        target_count = 1
    if len(char.flaws) >= target_count:
        return char.flaws

    scored: list[tuple[float, str]] = []
    pt_set = set(char.personality_traits)
    for fid in ALL_FLAW_IDS:
        spec = FLAW_CATALOG[fid]
        syn_hits = sum(1 for t in spec.trait_synergies if t in pt_set)
        weight = 0.35 + 0.65 * syn_hits + rng.uniform(0.0, 0.75)
        if fid == "GOD_COMPLEX" and char.role not in ("RULER", "FOUNDER") and not char.is_chosen:
            weight *= 0.65
        if fid == "INFERIORITY_COMPLEX" and char.role in ("HEIR", "CONSORT"):
            weight += 0.45
        if fid == "HERO_COMPLEX" and char.role == "ADVENTURER":
            weight += 0.55
        if fid == "DEATH_OBSESSED" and char.age < 35:
            weight *= 0.55
        scored.append((weight, fid))
    scored.sort(key=lambda item: (-item[0], item[1]))

    for _, fid in scored:
        if len(char.flaws) >= target_count:
            break
        if can_add_flaw(char, fid, max_flaws=max_flaws):
            char.flaws.append(fid)
    return char.flaws


def _append_history(char: Character, entry: str) -> None:
    char.ambition_history.append(entry)
    if len(char.ambition_history) > 6:
        del char.ambition_history[:-6]


def sync_character_goals(char: Character) -> None:
    """Keep legacy char.goals synchronized with active Ambition Arc + personality."""
    goals: list[str] = []
    if char.ambition_id and char.ambition_id in AMBITION_CATALOG and char.ambition_status == "ACTIVE":
        spec = AMBITION_CATALOG[char.ambition_id]
        stage_idx = max(0, min(2, char.ambition_stage - 1))
        goals.append(f"{spec.label}: {spec.stage_labels[stage_idx]}")
        goals.append(spec.goal_text)
    else:
        for tid in char.personality_traits[:2]:
            tspec = PERSONALITY_TRAIT_CATALOG.get(tid)
            if tspec and tspec.preferred_ambitions:
                aspec = AMBITION_CATALOG.get(tspec.preferred_ambitions[0])
                if aspec and aspec.goal_text not in goals:
                    goals.append(aspec.goal_text)
    if not goals:
        goals.append("Maintain Stability & House Prosperity")
    char.goals = goals[:3]


def synthesize_personality_label(char: Character, base_personality: str = "Balanced") -> str:
    """Build a vivid 2-word archetype label reflecting dominant Complex/Flaw + Personality Traits."""
    if char.flaws:
        lead = char.flaws[0]
        complex_prefix = {
            "GOD_COMPLEX": "God-Struck",
            "SUPERIORITY_COMPLEX": "Imperious",
            "INFERIORITY_COMPLEX": "Driven",
            "MESSIAH_COMPLEX": "Messianic",
            "MARTYR_COMPLEX": "Selfless",
            "PERSECUTION_COMPLEX": "Haunted",
            "HERO_COMPLEX": "Glory-Bound",
            "DEATH_OBSESSED": "Death-Fearing",
            "BLOODLUST": "Bloodthirsty",
            "HUBRIS": "Hubristic",
            "DECADENT": "Decadent",
            "RECKLESS": "Reckless",
        }.get(lead, "")
        if complex_prefix:
            noun = base_personality.split()[-1] if base_personality else "Noble"
            if char.ambition_id == "USURP_POWER":
                noun = "Usurper"
            elif char.ambition_id == "MORTAL_ASCENSION":
                noun = "Visionary"
            elif char.ambition_id == "DRAGON_SLAYER":
                noun = "Slayer"
            elif char.ambition_id == "DRAGON_FRIEND":
                noun = "Whisperer"
            elif char.ambition_id == "RELIC_COLLECTOR":
                noun = "Seeker"
            elif char.ambition_id == "SHADOW_MASTERMIND":
                noun = "Mastermind"
            return f"{complex_prefix} {noun}"
    if char.personality_traits:
        first_lbl = PERSONALITY_TRAIT_CATALOG[char.personality_traits[0]].label
        noun = base_personality.split()[-1] if base_personality else "Noble"
        if first_lbl.lower() != noun.lower():
            return f"{first_lbl} {noun}"
    return base_personality or "Balanced"


def choose_ambition_for_character(
    char: Character,
    world: World | None,
    rng: random.Random,
    *,
    force: bool = False,
) -> str | None:
    """Select an eligible multi-stage Ambition Arc aligned with role, traits, and complexes."""
    if not char.alive or char.age < 16:
        return None
    if not force:
        if "content" in char.personality_traits and "ambitious" not in char.personality_traits and not char.flaws:
            if rng.random() < 0.60:
                return None
        if char.role not in ("RULER", "FOUNDER", "ADVENTURER") and char.trait("ambition") < 0.48 and not char.flaws:
            if rng.random() < 0.45:
                return None

    completed = set(char.completed_ambitions)
    pt_set = set(char.personality_traits)
    flaw_set = set(char.flaws)

    scored: list[tuple[float, str]] = []
    for aid in ALL_AMBITION_IDS:
        if aid in completed:
            continue
        spec = AMBITION_CATALOG[aid]
        if char.role not in spec.eligible_roles and not force:
            continue
        if aid == "SEEK_IMMORTALITY" and char.is_lich:
            continue
        if aid == "USURP_POWER" and char.role in ("RULER", "FOUNDER") and char.age > 35:
            continue

        score = 0.35 + rng.uniform(0.0, 0.70)
        for tid in pt_set:
            tspec = PERSONALITY_TRAIT_CATALOG.get(tid)
            if tspec and aid in tspec.preferred_ambitions:
                score += 0.95
        for fid in flaw_set:
            fspec = FLAW_CATALOG.get(fid)
            if fspec and aid in fspec.preferred_ambitions:
                score += 1.35

        # Role & world-context affinities
        if char.role in ("HEIR", "CONSORT") and aid in ("USURP_POWER", "SHADOW_MASTERMIND", "RELIC_COLLECTOR"):
            score += 0.75
        if char.role == "ADVENTURER" and aid in ("RELIC_COLLECTOR", "DRAGON_SLAYER", "WORLD_EXPLORER", "DRAGON_FRIEND"):
            score += 0.90
        if aid == "DRAGON_FRIEND" and (char.trait("animal_affinity") >= 0.65 or char.trait("empathy") >= 0.68):
            score += 0.85
        if aid == "DRAGON_SLAYER" and world is not None and world.dragon_population >= 25:
            score += 0.45
        if aid == "RELIC_COLLECTOR" and world is not None and (world.artifacts or world.dungeons):
            score += 0.50
        if aid == "MORTAL_ASCENSION" and ("GOD_COMPLEX" in flaw_set or char.is_chosen or char.level >= 8):
            score += 1.00
        if aid == "SEEK_IMMORTALITY":
            r_spec = get_race_spec(char.subrace_id)
            if char.age >= int(r_spec.lifespan_min * 0.55):
                score += 1.10
        if aid == "AVENGING_NEMESIS" and "vengeful" not in pt_set:
            score *= 0.35  # Primarily trauma/vengeful driven
        scored.append((score, aid))

    if not scored:
        return None
    scored.sort(key=lambda item: (-item[0], item[1]))
    chosen = scored[0][1]

    char.ambition_id = chosen
    char.ambition_stage = 1
    char.ambition_progress = round(rng.uniform(4.0, 14.0), 1)
    char.ambition_status = "ACTIVE"
    yr = world.year if world is not None else max(1, char.birth_year + char.age)
    _append_history(char, f"Y{yr}: Embarked on {AMBITION_CATALOG[chosen].label}")
    sync_character_goals(char)
    return chosen


def initialize_character_psychology(
    char: Character,
    rng: random.Random,
    *,
    world: World | None = None,
    base_personality: str = "Balanced",
) -> None:
    """Populate 36-trait personality, 0-2 complexes/flaws, active ambition (if adult), and synced goals."""
    assign_personality_traits(char, rng, count=3)
    assign_flaws_and_complexes(char, rng, max_flaws=2)
    if char.age >= 16 and not char.ambition_id:
        choose_ambition_for_character(char, world, rng, force=(char.role in ("RULER", "FOUNDER")))
    else:
        sync_character_goals(char)
    char.personality = synthesize_personality_label(char, base_personality)


# =============================================================================
# 5. MODIFIER HELPERS (Skills, AI, Warfare, Fertility, Lifespan, Dragonbond)
# =============================================================================
def get_character_skill_deltas(char: Character) -> dict[str, int]:
    deltas: dict[str, int] = {}
    for tid in char.personality_traits:
        spec = PERSONALITY_TRAIT_CATALOG.get(tid)
        if spec:
            for k, v in spec.skill_deltas:
                deltas[k] = deltas.get(k, 0) + v
    return deltas


def get_character_action_biases(char: Character) -> dict[str, float]:
    """Combined additive AI utility biases from Personality Traits, Complexes/Flaws, and active Ambition."""
    biases: dict[str, float] = {}
    for tid in char.personality_traits:
        spec = PERSONALITY_TRAIT_CATALOG.get(tid)
        if spec:
            for act, w in spec.ai_biases:
                biases[act] = biases.get(act, 0.0) + w
    for fid in char.flaws:
        fspec = FLAW_CATALOG.get(fid)
        if fspec:
            for act, w in fspec.ai_biases:
                biases[act] = biases.get(act, 0.0) + w
    if char.ambition_id and char.ambition_status == "ACTIVE":
        aspec = AMBITION_CATALOG.get(char.ambition_id)
        if aspec:
            for act, w in aspec.ai_biases:
                biases[act] = biases.get(act, 0.0) + w
    return biases


def get_commander_psychology_modifier(char: Character | None) -> float:
    """Bounded combat strength modifier (-0.18..+0.22) for a faction commander."""
    if char is None or not char.alive:
        return 0.0
    mod = 0.0
    for tid in char.personality_traits:
        spec = PERSONALITY_TRAIT_CATALOG.get(tid)
        if spec:
            mod += spec.warfare_mod
    for fid in char.flaws:
        fspec = FLAW_CATALOG.get(fid)
        if fspec:
            mod += fspec.warfare_mod
    if char.ambition_status == "ACTIVE":
        if char.ambition_id == "GRAND_CONQUEROR":
            mod += 0.05 + 0.03 * char.ambition_stage
        elif char.ambition_id == "DRAGON_SLAYER":
            mod += 0.05
        elif char.ambition_id == "AVENGING_NEMESIS":
            mod += 0.06
    if "GRAND_CONQUEROR" in char.completed_ambitions:
        mod += 0.06
    return clamp(mod, -0.18, 0.22)


def get_character_fertility_multiplier(char: Character) -> float:
    mult = 1.0
    for tid in char.personality_traits:
        spec = PERSONALITY_TRAIT_CATALOG.get(tid)
        if spec and spec.fertility_mod != 1.0:
            mult *= spec.fertility_mod
    return mult


def get_character_psychology_lifespan_delta(char: Character) -> int:
    delta = 0
    for tid in char.personality_traits:
        spec = PERSONALITY_TRAIT_CATALOG.get(tid)
        if spec:
            delta += spec.lifespan_delta
    if "SEEK_IMMORTALITY" in char.completed_ambitions and not char.is_lich:
        delta += 45  # Ageless Elixir longevity
    if "MORTAL_ASCENSION" in char.completed_ambitions:
        delta += 75  # Demigod / Ascended vitality
    return delta


def get_dragonbond_psychology_multiplier(char: Character) -> float:
    mult = 1.0
    if char.ambition_id == "DRAGON_FRIEND" and char.ambition_status == "ACTIVE":
        mult *= 1.45 + 0.15 * char.ambition_stage
    elif "DRAGON_FRIEND" in char.completed_ambitions:
        mult *= 1.50
    if char.ambition_id == "DRAGON_SLAYER":
        mult *= 0.45
    if "brave" in char.personality_traits:
        mult *= 1.12
    if "craven" in char.personality_traits:
        mult *= 0.65
    if "HERO_COMPLEX" in char.flaws:
        mult *= 1.15
    return mult


def format_character_name_with_epithet(char: Character) -> str:
    if char.epithet:
        return f'{char.name} "{char.epithet}"'
    return char.name


# =============================================================================
# 6. DYNAMIC LIFE-EVENT EVOLUTION (O(1) event-type guard)
# =============================================================================
_EVOLUTION_EVENT_TYPES: frozenset[str] = frozenset({
    "CITY_SACKED",
    "SETTLEMENT_RAZED",
    "COURT_ASSASSINATION",
    "DYNASTIC_COUP",
    "AMBITIOUS_USURPATION",
    "MAJOR_BATTLE",
    "DRAGONBOND_FORGED",
    "ARTIFACT_FORGED",
    "MAGICAL_CATASTROPHE",
    "SPELLPLAGUE_TRIGGERED",
    "DRAGON_SLAIN",
})


def react_character_to_event(
    world: World,
    event_type: str,
    actor_ids: list[int] | None,
    settlement_id: int | None,
    rng: random.Random,
    emit: EmitFn,
) -> None:
    """Fast O(1)-guarded life-event evolution: traumas & triumphs awaken complexes/flaws or pivot ambitions."""
    if event_type not in _EVOLUTION_EVENT_TYPES:
        return

    targets: list[Character] = []
    if actor_ids:
        for cid in actor_ids[:3]:
            ch = world.characters.get(cid)
            if ch and ch.alive and ch.age >= 16:
                targets.append(ch)
    if not targets and settlement_id is not None:
        st = world.settlements.get(settlement_id)
        if st and st.ruler_id is not None:
            rc = world.characters.get(st.ruler_id)
            if rc and rc.alive and rc.age >= 16:
                targets.append(rc)
    if not targets:
        return

    for ch in targets[:2]:
        if world.year < ch.flaw_cooldown_until:
            continue

        new_flaw: str | None = None
        new_ambition: str | None = None
        reason = ""

        if event_type in ("CITY_SACKED", "SETTLEMENT_RAZED", "COURT_ASSASSINATION", "DYNASTIC_COUP", "AMBITIOUS_USURPATION"):
            if rng.random() > 0.24:
                continue
            cand_flaws = ["PERSECUTION_COMPLEX", "INFERIORITY_COMPLEX", "BLOODLUST"]
            for f in cand_flaws:
                if can_add_flaw(ch, f):
                    new_flaw = f
                    break
            if ch.ambition_status != "ACTIVE" or ("fickle" in ch.personality_traits and rng.random() < 0.5):
                new_ambition = "AVENGING_NEMESIS"
            reason = f"the trauma of {event_type.replace('_', ' ').lower()}"

        elif event_type in ("MAJOR_BATTLE", "DRAGONBOND_FORGED", "ARTIFACT_FORGED", "DRAGON_SLAIN"):
            if rng.random() > 0.16:
                continue
            cand_flaws = ["GOD_COMPLEX", "SUPERIORITY_COMPLEX", "HUBRIS", "HERO_COMPLEX"]
            rng.shuffle(cand_flaws)
            for f in cand_flaws:
                if can_add_flaw(ch, f):
                    new_flaw = f
                    break
            if new_flaw == "GOD_COMPLEX" and "MORTAL_ASCENSION" not in ch.completed_ambitions and rng.random() < 0.45:
                new_ambition = "MORTAL_ASCENSION"
            reason = f"the intoxicating triumph of {event_type.replace('_', ' ').lower()}"

        elif event_type in ("MAGICAL_CATASTROPHE", "SPELLPLAGUE_TRIGGERED"):
            if rng.random() > 0.18:
                continue
            for f in ("DEATH_OBSESSED", "PERSECUTION_COMPLEX", "RECKLESS"):
                if can_add_flaw(ch, f):
                    new_flaw = f
                    break
            reason = "witnessing raw arcane devastation"

        if not new_flaw and not new_ambition:
            continue

        ch.flaw_cooldown_until = world.year + 35
        changes: list[str] = []
        if new_flaw and can_add_flaw(ch, new_flaw):
            ch.flaws.append(new_flaw)
            flbl = FLAW_CATALOG[new_flaw].label
            changes.append(f"developed {flbl}")
            _append_history(ch, f"Y{world.year}: Developed {flbl}")
        if new_ambition and new_ambition != ch.ambition_id and new_ambition not in ch.completed_ambitions:
            ch.ambition_id = new_ambition
            ch.ambition_stage = 1
            ch.ambition_progress = 10.0
            ch.ambition_status = "ACTIVE"
            albl = AMBITION_CATALOG[new_ambition].label
            changes.append(f"pivoted ambition to {albl}")
            _append_history(ch, f"Y{world.year}: Pivoted to {albl}")
            sync_character_goals(ch)

        if changes:
            ch.personality = synthesize_personality_label(ch, ch.personality)
            # Only emit a chronicle event for prominent figures to keep the log crisp
            if ch.role in ("RULER", "FOUNDER") or ch.level >= 6 or ch.reputation >= 20.0:
                emit(
                    "CHARACTER_CHANGED",
                    4,
                    f"TURNING POINT: Following {reason}, {ch.name} of House {ch.house} {' and '.join(changes)}.",
                    [ch.id],
                    ch.settlement_id,
                )


# =============================================================================
# 7. 5-YEAR AUTONOMOUS AMBITION & FLAW/TRAIT TICK ENGINE
# =============================================================================
def _grant_epithet(char: Character, ambition_id: str, rng: random.Random) -> str:
    spec = AMBITION_CATALOG[ambition_id]
    if not char.epithet:
        char.epithet = rng.choice(spec.epithets)
    return char.epithet


def _complete_ambition(
    world: World,
    char: Character,
    home: Settlement | None,
    ambition_id: str,
    rng: random.Random,
    emit: EmitFn,
    summary: str,
    event_type: str = "AMBITION_FULFILLED",
    impact: int = 8,
) -> None:
    epithet = _grant_epithet(char, ambition_id, rng)
    char.ambition_progress = 100.0
    char.ambition_stage = 3
    char.ambition_status = "FULFILLED"
    if ambition_id not in char.completed_ambitions:
        char.completed_ambitions.append(ambition_id)
    char.reputation = round(clamp(char.reputation + 18.0, -100.0, 100.0), 1)
    char.ambition_cooldown_until = world.year + 25
    _append_history(char, f"Y{world.year}: Fulfilled {AMBITION_CATALOG[ambition_id].label} ('{epithet}')")
    sync_character_goals(char)
    emit(event_type, impact, summary, [char.id], home.id if home else char.settlement_id)


def _fail_ambition(
    world: World,
    char: Character,
    home: Settlement | None,
    ambition_id: str,
    emit: EmitFn,
    summary: str,
    impact: int = 6,
) -> None:
    char.ambition_status = "FAILED"
    char.ambition_cooldown_until = world.year + 20
    char.reputation = round(clamp(char.reputation - 10.0, -100.0, 100.0), 1)
    _append_history(char, f"Y{world.year}: Failed {AMBITION_CATALOG[ambition_id].label}")
    sync_character_goals(char)
    emit("AMBITION_BACKFIRE", impact, summary, [char.id], home.id if home else char.settlement_id)


def _resolve_ambition_climax(
    world: World,
    char: Character,
    home: Settlement | None,
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
    declare_war_fn: DeclareWarFn,
) -> None:
    """Execute Stage-3 Climax for any of the 14 Ambition Arcs (with real world-subsystem hooks!)."""
    aid = char.ambition_id
    if not aid or aid not in AMBITION_CATALOG or home is None or not home.alive:
        return
    spec = AMBITION_CATALOG[aid]
    hubris_risk = (0.14 if "HUBRIS" in char.flaws else 0.0) + (0.10 if "RECKLESS" in char.flaws else 0.0) + (0.08 if "impatient" in char.personality_traits else 0.0)
    patient_safe = 0.08 if ("patient" in char.personality_traits or "diligent" in char.personality_traits) else 0.0

    # 1. PATH TO APOTHEOSIS (Pantheon integration!)
    if aid == "MORTAL_ASCENSION":
        from simworld.pantheon import attempt_ambition_apotheosis

        if rng.random() < clamp(0.22 + hubris_risk - patient_safe, 0.10, 0.48):
            _fail_ambition(
                world, char, home, aid, emit,
                f"APOTHEOSIS REBUKED: {char.name} of House {char.house} ({home.name}) overreached in a Rite of Apotheosis, "
                f"suffering divine backlash that shook the temples of {home.name}!",
                impact=7,
            )
            home.faith_devotion = round(max(0.2, home.faith_devotion - 0.12), 3)
            return
        outcome = attempt_ambition_apotheosis(world, home, char, rng, emit)
        if outcome == "DEITY":
            _grant_epithet(char, aid, rng)
            char.ambition_progress = 100.0
            char.ambition_stage = 3
            char.ambition_status = "FULFILLED"
            if aid not in char.completed_ambitions:
                char.completed_ambitions.append(aid)
            char.reputation = round(clamp(char.reputation + 28.0, -100.0, 100.0), 1)
            _append_history(char, f"Y{world.year}: Ascended to the Pantheon as a Deity")
            sync_character_goals(char)
        else:
            char.is_chosen = True
            char.chosen_year = char.chosen_year or world.year
            home.faith_devotion = round(min(1.0, home.faith_devotion + 0.18), 3)
            epithet = _grant_epithet(char, aid, rng)
            _complete_ambition(
                world, char, home, aid, rng, emit,
                f"LIVING DEMIGOD: {char.name} '{epithet}' of House {char.house} completed the Rite of Apotheosis in {home.name}, "
                f"ascending as an Immortal Demigod & Living Avatar revered across the realm!",
                impact=9,
            )
        return

    # 2. DEFY DEATH (Lichdom OR Ageless Elixir!)
    if aid == "SEEK_IMMORTALITY":
        dark_path = (
            char.trait("empathy") < 0.42
            or "sadistic" in char.personality_traits
            or "callous" in char.personality_traits
            or "DEATH_OBSESSED" in char.flaws
        )
        if dark_path:
            from simworld.lichdom import attempt_ambition_lichdom

            res = attempt_ambition_lichdom(world, home, char, rng, emit, kill_char_fn)
            if res == "ASCENDED":
                epithet = _grant_epithet(char, aid, rng)
                char.ambition_progress = 100.0
                char.ambition_stage = 3
                char.ambition_status = "FULFILLED"
                if aid not in char.completed_ambitions:
                    char.completed_ambitions.append(aid)
                _append_history(char, f"Y{world.year}: Ascended as Undying Lich ('{epithet}')")
                sync_character_goals(char)
                return
            if not char.alive:
                char.ambition_status = "FAILED"
                return
        # Arcane/Radiant Ageless Elixir path (or fallback if global Lich cap is reached)
        if rng.random() < clamp(0.18 + hubris_risk - patient_safe, 0.08, 0.40):
            _fail_ambition(
                world, char, home, aid, emit,
                f"ELIXIR BACKFIRE: {char.name} of House {char.house}'s longevity ritual in {home.name} destabilized, "
                f"scattering rare reagents and leaving them scarred by arcane backlash.",
                impact=6,
            )
            return
        home.arcane_level = round(min(10.0, home.arcane_level + 0.5), 2)
        char.epithet = char.epithet or "the Ageless"
        _complete_ambition(
            world, char, home, aid, rng, emit,
            f"AGELESS ELIXIR: {char.name} '{char.epithet}' of House {char.house} mastered the Elixir of Longevity in {home.name}, "
            f"defying mortal decay for nearly a century beyond their kin!",
            impact=8,
        )
        return

    # 3. SEEKER OF ALL RELICS (Real world.artifacts & LivingDungeons!)
    if aid == "RELIC_COLLECTOR":
        from simworld.artifacts import forge_legendary_artifact

        # Try to recover a buried artifact first!
        buried = [a for a in world.artifacts.values() if a.status == "BURIED"]
        recovered = None
        if buried:
            recovered = rng.choice(buried)
            recovered.status = "HELD"
            recovered.holder_settlement_id = home.id
            recovered.holder_character_id = char.id
            recovered.times_rediscovered += 1
            recovered.history.append({
                "year": world.year,
                "event": "REDISCOVERED",
                "race": char.race,
                "detail": f"Recovered by relic-hunter {char.name} of House {char.house} and enshrined in {home.name}.",
            })
            recovered.ownership_history.append({
                "year": world.year,
                "owner": f"{char.name} of House {char.house}",
                "settlement": home.name,
                "acquisition": "RELIC_QUEST",
            })
            char.relics_collected += 1
        else:
            forged = forge_legendary_artifact(
                world, home, char, rng.choice(("Relic", "Crown", "Grimoire", "Blade")),
                "from recovered ancient fragments gathered across the realm",
                rng, emit, is_cursed=("greedy" in char.personality_traits and rng.random() < 0.25),
            )
            if forged is not None:
                char.relics_collected += 1
                recovered = forged
            else:
                home.relics += 4
                char.relics_collected += 2

        home.relics += 2
        epithet = _grant_epithet(char, aid, rng)
        art_note = f" crowning their collection with {recovered.name}" if recovered else f" amassing {char.relics_collected} legendary relics"
        _complete_ambition(
            world, char, home, aid, rng, emit,
            f"VAULT OF AGES: {char.name} '{epithet}' of House {char.house} completed their legendary relic quest in {home.name},{art_note}!",
            event_type="RELIC_HOARD_COMPLETED",
            impact=8,
        )
        return

    # 4. DRAGON SLAYER (Real world.dragon_population + mortality risk!)
    if aid == "DRAGON_SLAYER":
        if world.dragon_population <= 0:
            char.ambition_status = "ABANDONED"
            _append_history(char, f"Y{world.year}: No Great Dragons remained to hunt")
            return
        death_risk = clamp(0.18 + hubris_risk - 0.015 * char.level + (0.06 if "MARTYR_COMPLEX" in char.flaws else 0.0), 0.06, 0.42)
        if rng.random() < death_risk:
            kill_char_fn(char, "incinerated in battle with a Great Wyrm")
            emit(
                "AMBITION_BACKFIRE",
                7,
                f"FALLEN WYRM-HUNTER: {char.name} of House {char.house} charged an Elder Wyrm near {home.name} and perished in dragonfire!",
                [char.id],
                home.id,
            )
            return
        slain_drop = rng.randint(4, 9)
        world.dragon_population = max(8, world.dragon_population - slain_drop)
        char.dragons_slain += 1
        char.level = min(20, char.level + 2)
        from simworld.abilities import ensure_subclass

        ensure_subclass(world, char)
        home.fortification = round(min(1.0, home.fortification + 0.12), 3)
        epithet = _grant_epithet(char, aid, rng)
        _complete_ambition(
            world, char, home, aid, rng, emit,
            f"WYRM SLAIN: {char.name} '{epithet}' of House {char.house} slew a Great Wyrm near {home.name} "
            f"(wild dragon flights reduced by {slain_drop}), winning undying renown!",
            event_type="DRAGON_SLAIN",
            impact=8,
        )
        return

    # 5. DRAGON FRIEND (Real Dragonbond + wyrm peace!)
    if aid == "DRAGON_FRIEND":
        if char.house not in world.dragonbond_houses and len(world.dragonbond_houses) < 6 and rng.random() < 0.45:
            world.dragonbond_houses.add(char.house)
            char.is_dragon_tamer = True
            epithet = _grant_epithet(char, aid, rng)
            _complete_ambition(
                world, char, home, aid, rng, emit,
                f"WYRM-WHISPERER'S COVENANT: Through patience and kinship near {home.name}, {char.name} '{epithet}' "
                f"befriended a Great Wyrm and forged a peaceful Dragonbond for House {char.house}!",
                event_type="DRAGONBOND_FORGED",
                impact=9,
            )
            return
        world.dragon_population = min(140, world.dragon_population + 4)
        home.fortification = round(min(1.0, home.fortification + 0.10), 3)
        epithet = _grant_epithet(char, aid, rng)
        _complete_ambition(
            world, char, home, aid, rng, emit,
            f"DRAGON SANCTUARY: {char.name} '{epithet}' of House {char.house} forged a lasting pact of coexistence with "
            f"the dragons near {home.name}, calming wyrm raids across the frontier!",
            impact=8,
        )
        return

    # 6. SEIZE THE THRONE (Autonomous Non-Ruler Palace Coup!)
    if aid == "USURP_POWER":
        current_ruler = world.characters.get(home.ruler_id) if home.ruler_id is not None else None
        if current_ruler is None or current_ruler.id == char.id or not current_ruler.alive:
            home.ruler_id = char.id
            char.role = "RULER"
            epithet = _grant_epithet(char, aid, rng)
            _complete_ambition(
                world, char, home, aid, rng, emit,
                f"THRONE CLAIMED: {char.name} '{epithet}' of House {char.house} stepped into the power vacuum and seized rule of {home.name}!",
                event_type="AMBITIOUS_USURPATION",
                impact=7,
            )
            return

        # Coup success depends on Intrigue vs target's paranoia/defense
        coup_chance = 0.44 + 0.004 * (char.skills.get("intrigue", 45) - current_ruler.skills.get("intrigue", 45))
        if "DECADENT" in current_ruler.flaws or "lazy" in current_ruler.personality_traits:
            coup_chance += 0.18
        if "paranoid" in current_ruler.personality_traits or "PERSECUTION_COMPLEX" in current_ruler.flaws:
            coup_chance -= 0.16
        if rng.random() > clamp(coup_chance, 0.18, 0.78):
            if rng.random() < 0.45:
                kill_char_fn(char, f"executed for a failed palace coup against {current_ruler.name}")
                emit(
                    "AMBITION_BACKFIRE",
                    7,
                    f"COUP CRUSHED: {current_ruler.name} uncovered {char.name} of House {char.house}'s conspiracy in {home.name} and had the would-be usurper executed!",
                    [current_ruler.id, char.id],
                    home.id,
                )
            else:
                _fail_ambition(
                    world, char, home, aid, emit,
                    f"PLOT EXPOSED: {char.name} of House {char.house}'s bid to usurp {current_ruler.name} in {home.name} was foiled and their faction scattered.",
                    impact=6,
                )
            return

        old_name = current_ruler.name
        old_house = current_ruler.house
        if rng.random() < 0.65 and not current_ruler.is_lich:
            kill_char_fn(current_ruler, f"deposed and slain in a palace coup by {char.name}")
        else:
            current_ruler.role = "HEIR"
        home.ruler_id = char.id
        char.role = "RULER"
        fac = world.factions.get(home.faction_id)
        if fac and fac.capital_settlement_id == home.id:
            fac.ruler_id = char.id
            fac.ruling_house = char.house
        epithet = _grant_epithet(char, aid, rng)
        _complete_ambition(
            world, char, home, aid, rng, emit,
            f"PALACE COUP: {char.name} '{epithet}' of House {char.house} overthrew {old_name} of House {old_house} "
            f"and seized the throne of {home.name}!",
            event_type="AMBITIOUS_USURPATION",
            impact=8,
        )
        return

    # 7. GRAND CONQUEROR
    if aid == "GRAND_CONQUEROR":
        fac = world.factions.get(home.faction_id)
        # Spark an expansionist war if currently at peace and a reachable rival exists
        if fac and fac.alive and not any(w.active and fac.id in (w.attacker_faction_id, w.defender_faction_id) for w in world.wars.values()):
            rivals = [f for f in world.living_factions() if f.id != fac.id and not f.is_planar]
            if rivals:
                target_fac = rng.choice(rivals)
                declare_war_fn(world, fac, target_fac, f"imperial conquest by {char.name}", rng, emit)
        char.level = min(20, char.level + 2)
        from simworld.abilities import ensure_subclass

        ensure_subclass(world, char)
        home.fortification = round(min(1.0, home.fortification + 0.10), 3)
        epithet = _grant_epithet(char, aid, rng)
        _complete_ambition(
            world, char, home, aid, rng, emit,
            f"IMPERIAL HEGEMON: {char.name} '{epithet}' of House {char.house} forged a feared military juggernaut from {home.name}, "
            f"reshaping the balance of power across the realm!",
            impact=8,
        )
        return

    # 8. HOARD WEALTH
    if aid == "HOARD_WEALTH":
        char.personal_wealth += 180.0
        home.food = min(max(500.0, home.population * 4.5), home.food + home.population * 0.7)
        home.population = int(home.population * 1.08) + 15
        epithet = _grant_epithet(char, aid, rng)
        _complete_ambition(
            world, char, home, aid, rng, emit,
            f"GOLDEN MOGUL: {char.name} '{epithet}' of House {char.house} built a continental mercantile fortune centered on {home.name}, "
            f"ushering in an era of gilded prosperity!",
            impact=7,
        )
        return

    # 9. ARCANE SUPREMACY
    if aid == "ARCANE_SUPREMACY":
        if rng.random() < clamp(0.16 + hubris_risk - patient_safe, 0.06, 0.36):
            world.weave_stability = round(max(15.0, world.weave_stability - 8.0), 2)
            _fail_ambition(
                world, char, home, aid, emit,
                f"ARCANE OVERREACH: {char.name} of House {char.house}'s grand spell-weaving in {home.name} tore the local Weave, "
                f"forcing their order to halt the experiment!",
                impact=7,
            )
            return
        home.arcane_level = round(min(10.0, home.arcane_level + 1.0), 2)
        home.tech_level = round(min(10.0, home.tech_level + 0.5), 2)
        home.arcane_golden_age_until = max(home.arcane_golden_age_until, world.year + 25)
        epithet = _grant_epithet(char, aid, rng)
        _complete_ambition(
            world, char, home, aid, rng, emit,
            f"ARCHMAGE SUPREME: {char.name} '{epithet}' of House {char.house} mastered the Ley-Weave in {home.name}, "
            f"sparking a 25-year Arcane Golden Age!",
            impact=8,
        )
        return

    # 10. DIVINE HERALD
    if aid == "DIVINE_HERALD":
        home.faith_devotion = round(min(1.0, home.faith_devotion + 0.22), 3)
        home.faith_level = round(min(100.0, home.faith_level + 15.0), 1)
        if not char.is_chosen and rng.random() < 0.35:
            char.is_chosen = True
            char.chosen_year = world.year
        epithet = _grant_epithet(char, aid, rng)
        _complete_ambition(
            world, char, home, aid, rng, emit,
            f"LIVING SAINT: {char.name} '{epithet}' of House {char.house} ignited a continent-wide revival of faith from {home.name}, "
            f"revered as a Living Herald of the divine!",
            impact=8,
        )
        return

    # 11. DYNASTIC ARCHITECT
    if aid == "DYNASTIC_ARCHITECT":
        nh = world.noble_houses.get(char.house)
        if nh is not None:
            nh.prestige = round(min(250.0, nh.prestige + 28.0), 1)
        home.fortification = round(min(1.0, home.fortification + 0.14), 3)
        home.population = int(home.population * 1.06) + 10
        epithet = _grant_epithet(char, aid, rng)
        _complete_ambition(
            world, char, home, aid, rng, emit,
            f"GOLDEN DYNASTY: {char.name} '{epithet}' of House {char.house} raised enduring civic monuments in {home.name} "
            f"and cemented House {char.house}'s prestige for generations!",
            impact=7,
        )
        return

    # 12. WORLD EXPLORER
    if aid == "WORLD_EXPLORER":
        undiscovered = [r for r in world.regions.values() if not r.discovered]
        revealed = 0
        for reg in undiscovered[:4]:
            reg.discovered = True
            revealed += 1
        home.tech_level = round(min(10.0, home.tech_level + 0.35), 2)
        home.relics += 2
        epithet = _grant_epithet(char, aid, rng)
        _complete_ambition(
            world, char, home, aid, rng, emit,
            f"GRAND PATHFINDER: {char.name} '{epithet}' of House {char.house} returned to {home.name} from uncharted horizons "
            f"(charting {max(1, revealed)} wild regions and distant sea-routes)!",
            impact=7,
        )
        return

    # 13. SHADOW MASTERMIND
    if aid == "SHADOW_MASTERMIND":
        char.personal_wealth += 110.0
        char.skills["intrigue"] = min(100, char.skills.get("intrigue", 50) + 12)
        epithet = _grant_epithet(char, aid, rng)
        _complete_ambition(
            world, char, home, aid, rng, emit,
            f"UNSEEN PUPPETMASTER: Operating from the shadows of {home.name}, {char.name} '{epithet}' of House {char.house} "
            f"wove an unrivaled web of spies, guilds, and compromised nobles across the realm!",
            impact=7,
        )
        return

    # 14. AVENGING NEMESIS
    if aid == "AVENGING_NEMESIS":
        from simworld.nobility import register_house_rivalry

        rival_towns = [s for s in world.living_settlements() if s.id != home.id and s.faction_id != home.faction_id]
        target_s = rng.choice(rival_towns) if rival_towns else None
        if target_s is not None:
            r_char = world.characters.get(target_s.ruler_id) if target_s.ruler_id else None
            if r_char and r_char.alive:
                register_house_rivalry(world, char.house, r_char.house, f"the blood oath of {char.name}")
            target_s.fortification = round(max(0.0, target_s.fortification - 0.14), 3)
            target_s.trade_unrest = round(min(100.0, target_s.trade_unrest + 18.0), 1)
        epithet = _grant_epithet(char, aid, rng)
        strike_phrase = (
            f"struck down their rivals in {target_s.name}"
            if target_s is not None
            else "exacted reckoning upon their sworn foes"
        )
        _complete_ambition(
            world, char, home, aid, rng, emit,
            f"VENGEANCE FULFILLED: {char.name} '{epithet}' of House {char.house} {strike_phrase}, "
            f"answering an old blood oath in fire and steel!",
            impact=8,
        )


def _maybe_trigger_psychology_crisis(
    world: World,
    char: Character,
    home: Settlement,
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
    declare_war_fn: DeclareWarFn,
) -> None:
    """Bounded, cooldown-gated Flaw, Complex, or Personality Trait crisis/flavor event."""
    if world.year < char.flaw_cooldown_until:
        return
    # ~5.5% per 5-year tick (~1.1%/year) per active character, keeping history readable
    if rng.random() > 0.055:
        return

    char.flaw_cooldown_until = world.year + 35
    is_ruler = home.ruler_id == char.id

    # Prioritize Complexes / Deep Flaws first, then vivid Personality Traits
    if "GOD_COMPLEX" in char.flaws and is_ruler:
        home.faith_devotion = round(max(0.15, home.faith_devotion - 0.10), 3)
        home.trade_unrest = round(min(100.0, home.trade_unrest + 14.0), 1)
        emit(
            "FLAW_CRISIS",
            6,
            f"GOD COMPLEX DECREE: Convinced of their own divinity, {char.name} of House {char.house} demanded temple "
            f"veneration in {home.name}, sparking outrage among the priesthood!",
            [char.id],
            home.id,
        )
        return

    if ("PERSECUTION_COMPLEX" in char.flaws or "paranoid" in char.personality_traits) and is_ruler:
        home.trade_unrest = round(min(100.0, home.trade_unrest + 16.0), 1)
        home.fortification = round(min(1.0, home.fortification + 0.06), 3)
        emit(
            "FLAW_CRISIS",
            6,
            f"PARANOID PURGE: Seeing traitors in every corridor, {char.name} of House {char.house} purged suspected "
            f"conspirators across {home.name}, tightening walls while sowing fear at court.",
            [char.id],
            home.id,
        )
        return

    if "DECADENT" in char.flaws and is_ruler:
        home.food = max(20.0, home.food * 0.84)
        home.fortification = round(max(0.0, home.fortification - 0.08), 3)
        emit(
            "FLAW_CRISIS",
            5,
            f"DECADENT COURT: {char.name} of House {char.house}'s lavish indulgences drained the granaries and "
            f"weakened the garrison of {home.name}, emboldening rivals.",
            [char.id],
            home.id,
        )
        return

    if ("BLOODLUST" in char.flaws or "sadistic" in char.personality_traits) and is_ruler:
        char.reputation = round(max(-100.0, char.reputation - 8.0), 1)
        home.trade_unrest = round(min(100.0, home.trade_unrest + 12.0), 1)
        emit(
            "FLAW_CRISIS",
            6,
            f"REIGN OF CRUELTY: {char.name} of House {char.house} imposed brutal punishments across {home.name}, "
            f"darkening their house's name and fueling quiet resentment.",
            [char.id],
            home.id,
        )
        return

    if "INFERIORITY_COMPLEX" in char.flaws and not is_ruler:
        char.ambition_progress = min(98.0, char.ambition_progress + 12.0)
        emit(
            "FLAW_CRISIS",
            5,
            f"DESPERATE GAMBIT: Haunted by the shadow of greater kin in {home.name}, {char.name} of House {char.house} "
            f"took reckless measures to prove their worth.",
            [char.id],
            home.id,
        )
        return

    if "SUPERIORITY_COMPLEX" in char.flaws and is_ruler:
        fac = world.factions.get(home.faction_id)
        if fac:
            for (fa, fb), rel in world.diplomacy.items():
                if fac.id in (fa, fb):
                    rel.score = max(-100.0, rel.score - 8.0)
                    break
        emit(
            "FLAW_CRISIS",
            5,
            f"IMPERIOUS SNUB: Scorning neighboring envoys as beneath their station, {char.name} of House {char.house} "
            f"soured diplomatic ties from {home.name}.",
            [char.id],
            home.id,
        )
        return

    if "greedy" in char.personality_traits and is_ruler:
        char.personal_wealth += 45.0
        home.trade_unrest = round(min(100.0, home.trade_unrest + 12.0), 1)
        emit(
            "TRAIT_EVENT",
            5,
            f"HARSH EXTORTION: Greedy ruler {char.name} of House {char.house} levied punitive tolls on merchants in {home.name}, "
            f"swelling their vault at the cost of civic unrest.",
            [char.id],
            home.id,
        )
        return

    if "eccentric" in char.personality_traits:
        home.tech_level = round(min(10.0, home.tech_level + 0.18), 2)
        emit(
            "TRAIT_EVENT",
            4,
            f"METHOD IN THE MADNESS: Eccentric figure {char.name} of House {char.house} stunned scholars in {home.name} "
            f"with an erratic yet ingenious innovation.",
            [char.id],
            home.id,
        )
        return

    if "generous" in char.personality_traits and is_ruler:
        home.trade_unrest = round(max(0.0, home.trade_unrest - 15.0), 1)
        char.reputation = round(min(100.0, char.reputation + 6.0), 1)
        emit(
            "TRAIT_EVENT",
            4,
            f"BENEVOLENT PATRONAGE: Generous ruler {char.name} of House {char.house} opened storehouses to the commons "
            f"of {home.name}, winning deep public loyalty.",
            [char.id],
            home.id,
        )


def update_character_ambitions_5y(
    world: World,
    living_char_ids: set[int],
    rng: random.Random,
    emit: EmitFn,
    kill_char_fn: KillCharFn,
    declare_war_fn: DeclareWarFn,
) -> None:
    """Every 5 years, advance Ambition Arcs, aging awakenings, and Flaw/Complex/Trait events.

    Strictly O(living rulers + <=24 prioritized adult non-rulers) to protect the 10,000-year perf budget.
    """
    if world.year % 5 != 0 or not living_char_ids:
        return

    rulers: list[Character] = []
    non_rulers: list[Character] = []
    ruler_ids = {s.ruler_id for s in world.living_settlements() if s.ruler_id is not None}

    for cid in sorted(living_char_ids):
        c = world.characters.get(cid)
        if c is None or not c.alive or c.age < 16:
            continue
        if cid in ruler_ids or c.role in ("RULER", "FOUNDER"):
            rulers.append(c)
        elif c.ambition_status == "ACTIVE" or c.flaws or c.trait("ambition") >= 0.52 or c.role == "ADVENTURER":
            non_rulers.append(c)

    # Cap non-rulers deterministically to at most 24 active figures per 5-year tick
    non_rulers.sort(
        key=lambda ch: (
            0 if ch.ambition_status == "ACTIVE" else 1,
            -len(ch.flaws),
            -ch.trait("ambition"),
            ch.id,
        )
    )
    active_pool = rulers + non_rulers[:24]

    for c in active_pool:
        if not c.alive:
            continue
        # Ensure legacy/newly adult characters have full 36-trait psychology
        if not c.personality_traits:
            initialize_character_psychology(c, rng, world=world, base_personality=c.personality)

        home = world.settlements.get(c.settlement_id) if c.settlement_id is not None else None
        if home is None or not home.alive:
            living_towns = world.living_settlements()
            if not living_towns:
                continue
            home = living_towns[c.id % len(living_towns)]
            c.settlement_id = home.id

        # 1. Aging-driven Mortality Dread -> DEATH_OBSESSED & SEEK_IMMORTALITY
        if not c.is_lich and "SEEK_IMMORTALITY" not in c.completed_ambitions:
            rspec = get_race_spec(c.subrace_id)
            if c.age >= int(rspec.lifespan_min * 0.64) and c.trait("ambition") >= 0.62:
                if "DEATH_OBSESSED" not in c.flaws and can_add_flaw(c, "DEATH_OBSESSED") and rng.random() < 0.14:
                    c.flaws.append("DEATH_OBSESSED")
                    c.personality = synthesize_personality_label(c, c.personality)
                    _append_history(c, f"Y{world.year}: Gripped by Mortality Dread")
                if c.ambition_id != "SEEK_IMMORTALITY" and "DEATH_OBSESSED" in c.flaws and rng.random() < 0.35:
                    c.ambition_id = "SEEK_IMMORTALITY"
                    c.ambition_stage = 1
                    c.ambition_progress = 15.0
                    c.ambition_status = "ACTIVE"
                    _append_history(c, f"Y{world.year}: Turned to Defy Death")
                    sync_character_goals(c)

        # 2. Pick a new ambition if currently none/completed and cooldown elapsed
        if (c.ambition_status in ("NONE", "FULFILLED", "FAILED", "ABANDONED") or not c.ambition_id) and world.year >= c.ambition_cooldown_until:
            if len(c.completed_ambitions) < 2:
                choose_ambition_for_character(c, world, rng, force=False)

        # 3. Advance active Ambition Arc
        if c.ambition_id and c.ambition_id in AMBITION_CATALOG and c.ambition_status == "ACTIVE":
            spec = AMBITION_CATALOG[c.ambition_id]

            # Fickle characters occasionally pivot ambition mid-way
            if "fickle" in c.personality_traits and c.ambition_progress < 60.0 and rng.random() < 0.06:
                c.ambition_status = "ABANDONED"
                _append_history(c, f"Y{world.year}: Fickly abandoned {spec.label}")
                choose_ambition_for_character(c, world, rng, force=False)
                continue

            speed_mult = 1.0
            for tid in c.personality_traits:
                tspec = PERSONALITY_TRAIT_CATALOG.get(tid)
                if tspec:
                    speed_mult += tspec.ambition_speed_mod
            speed_mult = clamp(speed_mult, 0.55, 1.55)
            # Scale progress cleanly to racial lifespan so elves don't finish in 15y while humans finish in ~25-45y
            rspec = get_race_spec(c.subrace_id)
            life_scale = clamp(75.0 / max(55.0, float(rspec.lifespan_min)), 0.45, 1.15)
            gain = (9.5 + 8.0 * c.trait("ambition") + rng.uniform(2.0, 8.5)) * speed_mult * life_scale
            prev_stage = c.ambition_stage
            c.ambition_progress = round(min(100.0, c.ambition_progress + gain), 1)

            # Stage 1 -> Stage 2 milestone
            if c.ambition_progress >= 34.0 and prev_stage < 2:
                c.ambition_stage = 2
                st_lbl = spec.stage_labels[1]
                _append_history(c, f"Y{world.year}: {spec.label} — {st_lbl}")
                sync_character_goals(c)
                if c.ambition_id == "HOARD_WEALTH":
                    c.personal_wealth += 60.0
                elif c.ambition_id == "RELIC_COLLECTOR":
                    c.relics_collected += 1
                    home.relics += 1
                elif c.ambition_id == "ARCANE_SUPREMACY":
                    home.arcane_level = round(min(10.0, home.arcane_level + 0.25), 2)
                elif c.ambition_id == "DRAGON_SLAYER" and world.dragon_population > 12:
                    world.dragon_population = max(10, world.dragon_population - 1)
                if c.role in ("RULER", "FOUNDER") or c.level >= 6 or rng.random() < 0.35:
                    emit(
                        "AMBITION_MILESTONE",
                        4,
                        f"AMBITION RISING: {c.name} of House {c.house} ({c.role.title()}, {home.name}) entered "
                        f"'{st_lbl}' on their {spec.label} arc.",
                        [c.id],
                        home.id,
                    )

            # Stage 2 -> Stage 3 milestone
            elif c.ambition_progress >= 67.0 and prev_stage < 3:
                c.ambition_stage = 3
                st_lbl = spec.stage_labels[2]
                _append_history(c, f"Y{world.year}: {spec.label} — {st_lbl}")
                sync_character_goals(c)
                if c.role in ("RULER", "FOUNDER") or c.level >= 5 or rng.random() < 0.50:
                    emit(
                        "AMBITION_MILESTONE",
                        5,
                        f"NEARING CLIMAX: {c.name} of House {c.house} ({home.name}) reached the final phase '{st_lbl}' "
                        f"of their {spec.label} ambition!",
                        [c.id],
                        home.id,
                    )

            # 100% -> Climax resolution!
            if c.ambition_progress >= 100.0:
                _resolve_ambition_climax(world, c, home, rng, emit, kill_char_fn, declare_war_fn)
                continue

        # 4. Periodic Flaw / Complex / Trait crisis or flavor event
        if c.alive:
            _maybe_trigger_psychology_crisis(world, c, home, rng, emit, kill_char_fn, declare_war_fn)


# =============================================================================
# 8. SERIALIZATION HELPERS (For Notables, Storage & UI)
# =============================================================================
def serialize_character_psychology(char: Character) -> dict[str, Any]:
    """Return structured JSON-ready psychology, traits, complexes/flaws, and ambition arc payload."""
    pt_items = []
    for tid in char.personality_traits:
        spec = PERSONALITY_TRAIT_CATALOG.get(tid)
        if spec:
            pt_items.append({
                "id": spec.id,
                "label": spec.label,
                "tone": spec.tone,
                "description": spec.description,
            })
    flaw_items = []
    for fid in char.flaws:
        fspec = FLAW_CATALOG.get(fid)
        if fspec:
            flaw_items.append({
                "id": fspec.id,
                "label": fspec.label,
                "category": fspec.category,
                "description": fspec.description,
            })

    ambition_payload: dict[str, Any] | None = None
    if char.ambition_id and char.ambition_id in AMBITION_CATALOG:
        aspec = AMBITION_CATALOG[char.ambition_id]
        s_idx = max(0, min(2, char.ambition_stage - 1))
        ambition_payload = {
            "id": aspec.id,
            "label": aspec.label,
            "description": aspec.short_desc,
            "stage": char.ambition_stage,
            "stageLabel": aspec.stage_labels[s_idx],
            "progress": round(char.ambition_progress, 1),
            "status": char.ambition_status,
            "history": list(char.ambition_history),
        }

    completed_labels = [
        AMBITION_CATALOG[cid].label if cid in AMBITION_CATALOG else cid
        for cid in char.completed_ambitions
    ]

    return {
        "epithet": char.epithet,
        "personalityTraits": pt_items,
        "flaws": flaw_items,
        "goals": list(char.goals),
        "ambition": ambition_payload,
        "completedAmbitions": completed_labels,
        "relicsCollected": char.relics_collected,
        "dragonsSlain": char.dragons_slain,
    }
