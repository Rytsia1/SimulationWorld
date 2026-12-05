"""Phase 6: Procedural Language Families, Phonology, Grammar, Naming Generator & Diachronic Language Evolution."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import Enum
import random
from typing import Callable

from simworld.models import World

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]


class MorphologyType(str, Enum):
    ISOLATING = "ISOLATING"
    AGGLUTINATIVE = "AGGLUTINATIVE"
    FUSIONAL = "FUSIONAL"
    POLYSYNTHETIC = "POLYSYNTHETIC"


class WordOrder(str, Enum):
    SVO = "SVO"
    SOV = "SOV"
    VSO = "VSO"
    VOS = "VOS"
    OVS = "OVS"


class GenderSystem(str, Enum):
    NONE = "NONE"
    ANIMATE_INANIMATE = "ANIMATE_INANIMATE"
    MASC_FEM = "MASC_FEM"
    THREE_GENDER = "THREE_GENDER"
    ARCANE_MUNDANE = "ARCANE_MUNDANE"


class NamingOrder(str, Enum):
    GIVEN_FAMILY = "GIVEN_FAMILY"
    PATRONYMIC = "PATRONYMIC"
    CLAN_GIVEN = "CLAN_GIVEN"
    GIVEN_OF_PLACE = "GIVEN_OF_PLACE"
    MONONYM_EPITHET = "MONONYM_EPITHET"


CORE_CONCEPTS: tuple[str, ...] = (
    "sun",
    "water",
    "stone",
    "forest",
    "star",
    "fire",
    "iron",
    "sea",
    "sky",
    "king",
    "city",
    "home",
    "song",
    "blade",
    "gold",
    "spirit",
)


@dataclass(slots=True)
class PhonologyProfile:
    consonants: list[str]
    vowels: list[str]
    onset_clusters: list[str] = field(default_factory=list)
    coda_clusters: list[str] = field(default_factory=list)
    diphthongs: list[str] = field(default_factory=list)
    syllable_structures: list[str] = field(default_factory=lambda: ["CV", "CVC", "VC"])
    syllable_weights: list[float] = field(default_factory=lambda: [0.55, 0.30, 0.15])
    forbidden_sequences: list[str] = field(default_factory=lambda: ["aa", "ii", "uu", "kkk", "ttt", "zzz"])

    def copy(self) -> PhonologyProfile:
        return PhonologyProfile(
            consonants=list(self.consonants),
            vowels=list(self.vowels),
            onset_clusters=list(self.onset_clusters),
            coda_clusters=list(self.coda_clusters),
            diphthongs=list(self.diphthongs),
            syllable_structures=list(self.syllable_structures),
            syllable_weights=list(self.syllable_weights),
            forbidden_sequences=list(self.forbidden_sequences),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "consonants": list(self.consonants),
            "vowels": list(self.vowels),
            "onset_clusters": list(self.onset_clusters),
            "coda_clusters": list(self.coda_clusters),
            "diphthongs": list(self.diphthongs),
            "syllable_structures": list(self.syllable_structures),
            "syllable_weights": list(self.syllable_weights),
            "forbidden_sequences": list(self.forbidden_sequences),
        }


@dataclass(slots=True)
class GrammarProfile:
    word_order: WordOrder = WordOrder.SVO
    morphology: MorphologyType = MorphologyType.FUSIONAL
    case_count: int = 2
    gender_system: GenderSystem = GenderSystem.NONE
    script_name: str = "Common Cursive"
    adjective_before_noun: bool = True

    def copy(self) -> GrammarProfile:
        return GrammarProfile(
            word_order=self.word_order,
            morphology=self.morphology,
            case_count=self.case_count,
            gender_system=self.gender_system,
            script_name=self.script_name,
            adjective_before_noun=self.adjective_before_noun,
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "word_order": self.word_order.value,
            "morphology": self.morphology.value,
            "case_count": self.case_count,
            "gender_system": self.gender_system.value,
            "script_name": self.script_name,
            "adjective_before_noun": self.adjective_before_noun,
        }


@dataclass(slots=True)
class NamingConvention:
    naming_order: NamingOrder = NamingOrder.GIVEN_FAMILY
    house_marker: str = "House"
    patronym_suffix: str = "son"
    place_suffixes: list[str] = field(default_factory=lambda: ["haven", "stead", "vale"])
    people_suffixes: list[str] = field(default_factory=lambda: ["ish", "ian", "folk"])
    noble_prefixes: list[str] = field(default_factory=lambda: ["Val", "Cor", "Ald"])

    def copy(self) -> NamingConvention:
        return NamingConvention(
            naming_order=self.naming_order,
            house_marker=self.house_marker,
            patronym_suffix=self.patronym_suffix,
            place_suffixes=list(self.place_suffixes),
            people_suffixes=list(self.people_suffixes),
            noble_prefixes=list(self.noble_prefixes),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "naming_order": self.naming_order.value,
            "house_marker": self.house_marker,
            "patronym_suffix": self.patronym_suffix,
            "place_suffixes": list(self.place_suffixes),
            "people_suffixes": list(self.people_suffixes),
            "noble_prefixes": list(self.noble_prefixes),
        }


@dataclass(frozen=True, slots=True)
class LanguageFamilySpec:
    name: str
    origin_race: str
    phonology: PhonologyProfile
    grammar: GrammarProfile
    naming: NamingConvention
    proto_lexicon: dict[str, str]


@dataclass(slots=True)
class Language:
    """First-class living or extinct Language entity with phonology, grammar, lexicon & diachronic shift history."""

    id: str
    name: str
    family_name: str
    parent_language_id: str | None = None
    secondary_parent_id: str | None = None
    founded_year: int = 1
    extinct_year: int | None = None
    phonology: PhonologyProfile = field(default_factory=lambda: PhonologyProfile(consonants=["m", "n", "l", "r", "s", "t", "k"], vowels=["a", "e", "i", "o", "u"]))
    grammar: GrammarProfile = field(default_factory=GrammarProfile)
    naming: NamingConvention = field(default_factory=NamingConvention)
    lexicon: dict[str, str] = field(default_factory=dict)
    evolution_stage: str = "Old"  # Old -> Middle -> Modern -> Late
    evolution_generation: int = 0
    sound_shifts: list[str] = field(default_factory=list)
    loanwords: dict[str, str] = field(default_factory=dict)
    is_creole: bool = False
    last_evolution_year: int = 1


# ------------------------------------------------------------------
# Step 6.2 — 9 Proto-Language Families + Syncretic-Creole Blueprint
# ------------------------------------------------------------------
LANGUAGE_FAMILIES: dict[str, LanguageFamilySpec] = {
    "Commonic": LanguageFamilySpec(
        name="Commonic",
        origin_race="Human",
        phonology=PhonologyProfile(
            consonants=["b", "c", "d", "f", "g", "h", "l", "m", "n", "p", "r", "s", "t", "v", "w"],
            vowels=["a", "e", "i", "o", "u"],
            onset_clusters=["br", "cr", "dr", "gr", "st", "tr", "th", "wh"],
            coda_clusters=["nd", "nt", "rd", "rn", "st", "ld"],
            diphthongs=["ae", "ai", "ea", "oa", "ou"],
            syllable_structures=["CV", "CVC", "CCV", "VC", "CVV"],
            syllable_weights=[0.42, 0.30, 0.12, 0.08, 0.08],
        ),
        grammar=GrammarProfile(
            word_order=WordOrder.SVO,
            morphology=MorphologyType.FUSIONAL,
            case_count=2,
            gender_system=GenderSystem.NONE,
            script_name="Common Cursive",
            adjective_before_noun=True,
        ),
        naming=NamingConvention(
            naming_order=NamingOrder.GIVEN_FAMILY,
            house_marker="of House",
            patronym_suffix="son",
            place_suffixes=["haven", "stead", "vale", "port", "watch", "mere"],
            people_suffixes=["ish", "ian", "folk", "men"],
            noble_prefixes=["Val", "Ald", "Cor", "Mar", "Ser"],
        ),
        proto_lexicon={
            "sun": "solen", "water": "vara", "stone": "stan", "forest": "wold",
            "star": "stera", "fire": "fyre", "iron": "iren", "sea": "mare",
            "sky": "cael", "king": "rexen", "city": "burg", "home": "ham",
            "song": "cant", "blade": "glav", "gold": "aur", "spirit": "anim",
        },
    ),
    "Elvish": LanguageFamilySpec(
        name="Elvish",
        origin_race="Elf",
        phonology=PhonologyProfile(
            consonants=["l", "n", "r", "s", "th", "v", "f", "m", "h", "c", "t", "y"],
            vowels=["a", "e", "i", "o", "u"],
            onset_clusters=["th", "sh", "fl", "sl", "gl", "rh"],
            coda_clusters=["nd", "rn", "th", "ls", "ns"],
            diphthongs=["ae", "ai", "ea", "ei", "ia", "ie", "oe"],
            syllable_structures=["CV", "CVV", "V", "CVC", "VC"],
            syllable_weights=[0.42, 0.28, 0.10, 0.12, 0.08],
        ),
        grammar=GrammarProfile(
            word_order=WordOrder.VSO,
            morphology=MorphologyType.AGGLUTINATIVE,
            case_count=5,
            gender_system=GenderSystem.ANIMATE_INANIMATE,
            script_name="Sylvan Flowing Script",
            adjective_before_noun=False,
        ),
        naming=NamingConvention(
            naming_order=NamingOrder.GIVEN_OF_PLACE,
            house_marker="vel",
            patronym_suffix="iel",
            place_suffixes=["loth", "dore", "riel", "syl", "glade", "thas"],
            people_suffixes=["im", "ai", "el", "en"],
            noble_prefixes=["Ael", "Sil", "Fae", "Thal", "Elen"],
        ),
        proto_lexicon={
            "sun": "anor", "water": "nen", "stone": "sarn", "forest": "taur",
            "star": "elen", "fire": "naur", "iron": "anga", "sea": "ear",
            "sky": "menel", "king": "aran", "city": "ost", "home": "mar",
            "song": "lin", "blade": "megil", "gold": "laur", "spirit": "fea",
        },
    ),
    "Dwarvic": LanguageFamilySpec(
        name="Dwarvic",
        origin_race="Dwarf",
        phonology=PhonologyProfile(
            consonants=["k", "g", "d", "t", "b", "r", "m", "n", "z", "kh", "gh", "v", "h"],
            vowels=["a", "o", "u", "e", "i"],
            onset_clusters=["kr", "gr", "dr", "br", "kh", "th", "sk", "tr"],
            coda_clusters=["rk", "rg", "rd", "rm", "rn", "nd", "zk", "ld"],
            diphthongs=["au", "ou", "ai"],
            syllable_structures=["CVC", "CV", "CCVC", "VC"],
            syllable_weights=[0.48, 0.24, 0.18, 0.10],
        ),
        grammar=GrammarProfile(
            word_order=WordOrder.SOV,
            morphology=MorphologyType.AGGLUTINATIVE,
            case_count=6,
            gender_system=GenderSystem.THREE_GENDER,
            script_name="Khazad Angular Runes",
            adjective_before_noun=True,
        ),
        naming=NamingConvention(
            naming_order=NamingOrder.CLAN_GIVEN,
            house_marker="Clan",
            patronym_suffix="sson",
            place_suffixes=["kazad", "delve", "hold", "dum", "grak", "vault"],
            people_suffixes=["im", "ar", "ak", "folk"],
            noble_prefixes=["Khor", "Durn", "Thar", "Bruk", "Grim"],
        ),
        proto_lexicon={
            "sun": "zarak", "water": "kheled", "stone": "gund", "forest": "barkh",
            "star": "kibil", "fire": "narag", "iron": "baraz", "sea": "zaram",
            "sky": "dumak", "king": "uzbad", "city": "khazad", "home": "gabil",
            "song": "shathur", "blade": "baruk", "gold": "zigil", "spirit": "rukh",
        },
    ),
    "Halflingic": LanguageFamilySpec(
        name="Halflingic",
        origin_race="Halfling",
        phonology=PhonologyProfile(
            consonants=["b", "p", "m", "n", "l", "r", "w", "h", "t", "d", "f", "s", "y"],
            vowels=["a", "e", "i", "o", "u"],
            onset_clusters=["br", "pr", "pl", "bl", "tw", "wh", "fl"],
            coda_clusters=["nd", "mb", "ld", "ll", "rn"],
            diphthongs=["ee", "oo", "ea", "ie", "ou"],
            syllable_structures=["CV", "CVC", "CVV", "VC"],
            syllable_weights=[0.46, 0.30, 0.14, 0.10],
        ),
        grammar=GrammarProfile(
            word_order=WordOrder.SVO,
            morphology=MorphologyType.ISOLATING,
            case_count=1,
            gender_system=GenderSystem.NONE,
            script_name="Hearth-Round Hand",
            adjective_before_noun=True,
        ),
        naming=NamingConvention(
            naming_order=NamingOrder.GIVEN_FAMILY,
            house_marker="of",
            patronym_suffix="kin",
            place_suffixes=["shire", "brook", "hollow", "mead", "burrow", "dale"],
            people_suffixes=["er", "kin", "folk"],
            noble_prefixes=["Pip", "Mer", "Ros", "Wil", "Tob"],
        ),
        proto_lexicon={
            "sun": "suni", "water": "bren", "stone": "peb", "forest": "bough",
            "star": "twil", "fire": "hearth", "iron": "tink", "sea": "wash",
            "sky": "bree", "king": "thain", "city": "toun", "home": "smial",
            "song": "lilt", "blade": "bodkin", "gold": "penni", "spirit": "mirth",
        },
    ),
    "Draconic": LanguageFamilySpec(
        name="Draconic",
        origin_race="Dragonborn",
        phonology=PhonologyProfile(
            consonants=["v", "r", "x", "z", "k", "s", "t", "d", "sh", "zh", "th", "n", "l"],
            vowels=["a", "e", "i", "o", "u"],
            onset_clusters=["vr", "kr", "dr", "sr", "zr", "th", "sh", "tr"],
            coda_clusters=["rx", "rz", "th", "sh", "sk", "nt", "st"],
            diphthongs=["ae", "ao", "ia", "au"],
            syllable_structures=["CVC", "CCV", "CV", "CVV"],
            syllable_weights=[0.42, 0.24, 0.22, 0.12],
        ),
        grammar=GrammarProfile(
            word_order=WordOrder.SOV,
            morphology=MorphologyType.POLYSYNTHETIC,
            case_count=7,
            gender_system=GenderSystem.ARCANE_MUNDANE,
            script_name="Iokharic Claw-Glyphs",
            adjective_before_noun=False,
        ),
        naming=NamingConvention(
            naming_order=NamingOrder.CLAN_GIVEN,
            house_marker="Clan",
            patronym_suffix="ix",
            place_suffixes=["roost", "caldera", "zar", "vrax", "spire", "maw"],
            people_suffixes=["ari", "ix", "orn"],
            noble_prefixes=["Vrax", "Kael", "Rhog", "Bala", "Sora"],
        ),
        proto_lexicon={
            "sun": "korth", "water": "svear", "stone": "tural", "forest": "vok",
            "star": "astrix", "fire": "ixil", "iron": "vrax", "sea": "maris",
            "sky": "svaust", "king": "maekrix", "city": "caex", "home": "daar",
            "song": "svent", "blade": "garurt", "gold": "aurix", "spirit": "kael",
        },
    ),
    "Sylvan-Commonic": LanguageFamilySpec(
        name="Sylvan-Commonic",
        origin_race="Half-Elf",
        phonology=PhonologyProfile(
            consonants=["l", "m", "n", "r", "s", "v", "t", "d", "f", "h", "th", "c"],
            vowels=["a", "e", "i", "o", "u"],
            onset_clusters=["fl", "gl", "br", "th", "sh", "tr"],
            coda_clusters=["nd", "rn", "ls", "st", "th"],
            diphthongs=["ae", "ea", "ai", "ie", "ou"],
            syllable_structures=["CV", "CVV", "CVC", "VC"],
            syllable_weights=[0.44, 0.22, 0.24, 0.10],
        ),
        grammar=GrammarProfile(
            word_order=WordOrder.SVO,
            morphology=MorphologyType.FUSIONAL,
            case_count=3,
            gender_system=GenderSystem.ANIMATE_INANIMATE,
            script_name="Briar-Cursive Script",
            adjective_before_noun=True,
        ),
        naming=NamingConvention(
            naming_order=NamingOrder.GIVEN_FAMILY,
            house_marker="of",
            patronym_suffix="en",
            place_suffixes=["glade", "vale", "haven", "riel", "brook"],
            people_suffixes=["en", "ian", "kin"],
            noble_prefixes=["Lyra", "Cael", "Row", "Syl", "Elow"],
        ),
        proto_lexicon={
            "sun": "solir", "water": "nenva", "stone": "sarn", "forest": "taurw",
            "star": "elena", "fire": "naur", "iron": "iren", "sea": "maril",
            "sky": "cael", "king": "aral", "city": "ostin", "home": "hamel",
            "song": "linc", "blade": "glavil", "gold": "lauren", "spirit": "fean",
        },
    ),
    "Orcish-Commonic": LanguageFamilySpec(
        name="Orcish-Commonic",
        origin_race="Half-Orc",
        phonology=PhonologyProfile(
            consonants=["g", "k", "r", "t", "d", "b", "m", "n", "z", "sh", "gh", "h"],
            vowels=["a", "o", "u", "e"],
            onset_clusters=["gr", "kr", "br", "dr", "tr", "sk", "gh"],
            coda_clusters=["rg", "rk", "rd", "sk", "sh", "nd", "rt"],
            diphthongs=["au", "ou"],
            syllable_structures=["CVC", "CCVC", "CV", "VC"],
            syllable_weights=[0.50, 0.20, 0.20, 0.10],
        ),
        grammar=GrammarProfile(
            word_order=WordOrder.SOV,
            morphology=MorphologyType.AGGLUTINATIVE,
            case_count=4,
            gender_system=GenderSystem.NONE,
            script_name="Notched Spear-Marks",
            adjective_before_noun=True,
        ),
        naming=NamingConvention(
            naming_order=NamingOrder.PATRONYMIC,
            house_marker="Tusk-Clan",
            patronym_suffix="gar",
            place_suffixes=["krag", "hold", "fang", "march", "camp"],
            people_suffixes=["ur", "ak", "folk"],
            noble_prefixes=["Grom", "Thok", "Karg", "Morg", "Druk"],
        ),
        proto_lexicon={
            "sun": "gorsh", "water": "ruk", "stone": "krag", "forest": "brag",
            "star": "skal", "fire": "burz", "iron": "gash", "sea": "murk",
            "sky": "varg", "king": "warch", "city": "khold", "home": "trog",
            "song": "drum", "blade": "kruk", "gold": "zog", "spirit": "shok",
        },
    ),
    "Infernal-Cant": LanguageFamilySpec(
        name="Infernal-Cant",
        origin_race="Tiefling",
        phonology=PhonologyProfile(
            consonants=["z", "v", "m", "n", "r", "s", "k", "t", "d", "sh", "zh", "x", "l"],
            vowels=["a", "e", "i", "o", "u"],
            onset_clusters=["vr", "zr", "kr", "dr", "sh", "th", "st"],
            coda_clusters=["rn", "rz", "st", "th", "nd", "x"],
            diphthongs=["ae", "ei", "ai", "au"],
            syllable_structures=["CVC", "CV", "CCV", "CVV"],
            syllable_weights=[0.40, 0.30, 0.16, 0.14],
        ),
        grammar=GrammarProfile(
            word_order=WordOrder.OVS,
            morphology=MorphologyType.FUSIONAL,
            case_count=6,
            gender_system=GenderSystem.MASC_FEM,
            script_name="Infernal Sigilary",
            adjective_before_noun=False,
        ),
        naming=NamingConvention(
            naming_order=NamingOrder.MONONYM_EPITHET,
            house_marker="House",
            patronym_suffix="iel",
            place_suffixes=["pyre", "spire", "gate", "cinder", "ward"],
            people_suffixes=["ite", "ian", "orn"],
            noble_prefixes=["Mal", "Zar", "Vex", "Ash", "Kael"],
        ),
        proto_lexicon={
            "sun": "ignis", "water": "styx", "stone": "basalt", "forest": "thorn",
            "star": "vesper", "fire": "pyra", "iron": "ferr", "sea": "abys",
            "sky": "aeth", "king": "archon", "city": "dis", "home": "pact",
            "song": "dirge", "blade": "scyth", "gold": "lux", "spirit": "umbra",
        },
    ),
    "Celestial-Liturgic": LanguageFamilySpec(
        name="Celestial-Liturgic",
        origin_race="Aasimar",
        phonology=PhonologyProfile(
            consonants=["s", "r", "l", "m", "n", "v", "t", "h", "ph", "th", "c", "d"],
            vowels=["a", "e", "i", "o", "u"],
            onset_clusters=["ser", "ph", "th", "cl", "gl", "tr"],
            coda_clusters=["el", "il", "on", "ar", "im"],
            diphthongs=["ae", "ea", "ia", "io", "au"],
            syllable_structures=["CV", "CVV", "CVC", "V"],
            syllable_weights=[0.44, 0.28, 0.18, 0.10],
        ),
        grammar=GrammarProfile(
            word_order=WordOrder.VSO,
            morphology=MorphologyType.FUSIONAL,
            case_count=5,
            gender_system=GenderSystem.ARCANE_MUNDANE,
            script_name="Radiant Choir-Script",
            adjective_before_noun=False,
        ),
        naming=NamingConvention(
            naming_order=NamingOrder.GIVEN_OF_PLACE,
            house_marker="of the",
            patronym_suffix="iel",
            place_suffixes=["sanctum", "spire", "dawn", "light", "haven"],
            people_suffixes=["im", "ael", "ian"],
            noble_prefixes=["Sera", "Aure", "Cael", "Lumi", "Raph"],
        ),
        proto_lexicon={
            "sun": "solis", "water": "fons", "stone": "petra", "forest": "sylva",
            "star": "astra", "fire": "lumen", "iron": "aegis", "sea": "pelag",
            "sky": "caelum", "king": "archon", "city": "sanct", "home": "aulam",
            "song": "hymn", "blade": "radien", "gold": "aurel", "spirit": "seraph",
        },
    ),
}

# Deterministic diachronic sound-shift rules: (label, source, target, kind)
_SOUND_SHIFT_RULES: tuple[tuple[str, str, str, str], ...] = (
    ("Lenition p->f", "p", "f", "consonant"),
    ("Lenition t->th", "t", "th", "consonant"),
    ("Lenition k->kh", "k", "kh", "consonant"),
    ("Voicing p->b", "p", "b", "consonant"),
    ("Voicing t->d", "t", "d", "consonant"),
    ("Voicing k->g", "k", "g", "consonant"),
    ("Sibilant Voicing s->z", "s", "z", "consonant"),
    ("Liquid Shift r->l", "r", "l", "consonant"),
    ("Palatalization k->sh", "k", "sh", "consonant"),
    ("Vowel Shift a->o", "a", "o", "vowel"),
    ("Vowel Raising e->i", "e", "i", "vowel"),
    ("Vowel Backing o->u", "o", "u", "vowel"),
    ("Fronting u->e", "u", "e", "vowel"),
)


def _apply_shift_to_word(word: str, src: str, dst: str) -> str:
    if src not in word:
        return word
    # Apply deterministically to first matching occurrence so words stay recognizable
    idx = word.find(src)
    if idx < 0:
        return word
    out = word[:idx] + dst + word[idx + len(src) :]
    # Collapse triple repeats
    for ch in "aeioubcdfghjklmnpqrstvwxyz":
        if ch * 3 in out:
            out = out.replace(ch * 3, ch * 2)
    return out


def _apply_shift_to_language(lang: Language, label: str, src: str, dst: str, kind: str, year: int) -> None:
    if kind == "consonant":
        if src in lang.phonology.consonants:
            lang.phonology.consonants = [dst if c == src else c for c in lang.phonology.consonants]
            # Deduplicate preserving order
            lang.phonology.consonants = list(dict.fromkeys(lang.phonology.consonants))
        elif dst not in lang.phonology.consonants:
            lang.phonology.consonants.append(dst)
    else:
        if src in lang.phonology.vowels and dst not in lang.phonology.vowels:
            lang.phonology.vowels.append(dst)

    for concept in sorted(lang.lexicon.keys()):
        lang.lexicon[concept] = _apply_shift_to_word(lang.lexicon[concept], src, dst)

    lang.sound_shifts.append(f"Y{year}: {label}")
    if len(lang.sound_shifts) > 12:
        lang.sound_shifts = lang.sound_shifts[-12:]


# ------------------------------------------------------------------
# Step 6.2 — Language Creation, Branching & Creole Synthesis
# ------------------------------------------------------------------
def create_language_for_culture(
    world: World,
    family_name: str,
    dialect_name: str,
    rng: random.Random,
    *,
    parent_language: Language | None = None,
) -> Language:
    """Create a living Language from a proto-family or branch a daughter tongue from a parent Language."""
    lid = world.allocate_language_id()
    if parent_language is not None:
        phon = parent_language.phonology.copy()
        gram = parent_language.grammar.copy()
        naming = parent_language.naming.copy()
        lex = dict(parent_language.lexicon)
        lang = Language(
            id=lid,
            name=dialect_name,
            family_name=parent_language.family_name,
            parent_language_id=parent_language.id,
            founded_year=max(1, world.year),
            phonology=phon,
            grammar=gram,
            naming=naming,
            lexicon=lex,
            evolution_stage="Old",
            evolution_generation=0,
            sound_shifts=[],
            loanwords=dict(parent_language.loanwords),
            is_creole=False,
            last_evolution_year=max(1, world.year),
        )
        # Apply 1 immediate dialectal sound shift so the daughter tongue starts distinct yet intelligible
        label, src, dst, kind = rng.choice(_SOUND_SHIFT_RULES)
        _apply_shift_to_language(lang, label, src, dst, kind, max(1, world.year))
    else:
        spec = LANGUAGE_FAMILIES.get(family_name, LANGUAGE_FAMILIES["Commonic"])
        phon = spec.phonology.copy()
        gram = spec.grammar.copy()
        naming = spec.naming.copy()
        lex = dict(spec.proto_lexicon)
        lang = Language(
            id=lid,
            name=dialect_name,
            family_name=spec.name,
            parent_language_id=None,
            founded_year=max(1, world.year),
            phonology=phon,
            grammar=gram,
            naming=naming,
            lexicon=lex,
            evolution_stage="Old",
            evolution_generation=0,
            sound_shifts=[],
            loanwords={},
            is_creole=False,
            last_evolution_year=max(1, world.year),
        )
        # Subtle dialectal variation on 2 lexicon roots so sibling Year-0 dialects differ organically
        for concept in rng.sample(list(CORE_CONCEPTS), k=2):
            base_w = lang.lexicon[concept]
            if len(base_w) >= 3:
                lang.lexicon[concept] = base_w[:-1] + rng.choice(phon.vowels)

    world.languages[lid] = lang
    return lang


def create_creole_language(
    world: World,
    lang_a: Language,
    lang_b: Language | None,
    creole_name: str,
    rng: random.Random,
    *,
    secondary_family_name: str | None = None,
) -> Language:
    """Step 6.5: Synthesize a phonological & lexical Creole Language from two interacting languages."""
    lid = world.allocate_language_id()
    if lang_b is None:
        sec_spec = LANGUAGE_FAMILIES.get(secondary_family_name or "Commonic", LANGUAGE_FAMILIES["Commonic"])
        b_phon = sec_spec.phonology
        b_gram = sec_spec.grammar
        b_naming = sec_spec.naming
        b_lex = sec_spec.proto_lexicon
        b_id = None
        b_name = sec_spec.name
    else:
        b_phon = lang_b.phonology
        b_gram = lang_b.grammar
        b_naming = lang_b.naming
        b_lex = lang_b.lexicon
        b_id = lang_b.id
        b_name = lang_b.name

    # Fuse phonemes (union of cores, capped for clean pronounceability)
    cons = list(dict.fromkeys(lang_a.phonology.consonants[:9] + b_phon.consonants[:7]))
    vows = list(dict.fromkeys(lang_a.phonology.vowels + b_phon.vowels))
    onsets = list(dict.fromkeys(lang_a.phonology.onset_clusters[:4] + b_phon.onset_clusters[:3]))
    codas = list(dict.fromkeys(lang_a.phonology.coda_clusters[:3] + b_phon.coda_clusters[:2]))
    diphs = list(dict.fromkeys(lang_a.phonology.diphthongs[:3] + b_phon.diphthongs[:3]))
    phon = PhonologyProfile(
        consonants=cons,
        vowels=vows,
        onset_clusters=onsets,
        coda_clusters=codas,
        diphthongs=diphs,
        syllable_structures=["CV", "CVC", "CVV", "VC"],
        syllable_weights=[0.48, 0.28, 0.14, 0.10],
    )

    # Creoles characteristically regularize/simplify inflectional morphology & case count
    gram = GrammarProfile(
        word_order=WordOrder.SVO if rng.random() < 0.70 else lang_a.grammar.word_order,
        morphology=MorphologyType.ISOLATING if rng.random() < 0.65 else MorphologyType.FUSIONAL,
        case_count=min(2, lang_a.grammar.case_count, b_gram.case_count),
        gender_system=GenderSystem.NONE,
        script_name=f"{lang_a.grammar.script_name.split()[0]}-{b_gram.script_name.split()[0]} Script",
        adjective_before_noun=True,
    )

    naming = NamingConvention(
        naming_order=lang_a.naming.naming_order,
        house_marker=lang_a.naming.house_marker,
        patronym_suffix=b_naming.patronym_suffix,
        place_suffixes=list(dict.fromkeys(lang_a.naming.place_suffixes[:3] + b_naming.place_suffixes[:3])),
        people_suffixes=list(dict.fromkeys(lang_a.naming.people_suffixes[:2] + b_naming.people_suffixes[:2])),
        noble_prefixes=list(dict.fromkeys(lang_a.naming.noble_prefixes[:3] + b_naming.noble_prefixes[:3])),
    )

    # Blend 50/50 core lexicon from both parent tongues
    lex: dict[str, str] = {}
    loans: dict[str, str] = {}
    for idx, concept in enumerate(CORE_CONCEPTS):
        if idx % 2 == 0:
            lex[concept] = lang_a.lexicon.get(concept, b_lex.get(concept, concept))
        else:
            borrowed = b_lex.get(concept, lang_a.lexicon.get(concept, concept))
            lex[concept] = borrowed
            loans[concept] = f"{borrowed} (from {b_name})"

    creole = Language(
        id=lid,
        name=creole_name,
        family_name="Syncretic-Creole",
        parent_language_id=lang_a.id,
        secondary_parent_id=b_id,
        founded_year=max(1, world.year),
        phonology=phon,
        grammar=gram,
        naming=naming,
        lexicon=lex,
        evolution_stage="Old",
        evolution_generation=0,
        sound_shifts=[f"Y{max(1, world.year)}: Creolized from {lang_a.name} + {b_name}"],
        loanwords=loans,
        is_creole=True,
        last_evolution_year=max(1, world.year),
    )
    world.languages[lid] = creole
    return creole


# ------------------------------------------------------------------
# Step 6.3 — Language- & Culture-Driven Naming Generator
# ------------------------------------------------------------------
def _pick_weighted_template(phon: PhonologyProfile, rng: random.Random) -> str:
    if not phon.syllable_structures:
        return "CV"
    if len(phon.syllable_weights) == len(phon.syllable_structures):
        return rng.choices(phon.syllable_structures, weights=phon.syllable_weights, k=1)[0]
    return rng.choice(phon.syllable_structures)


def _build_syllable(phon: PhonologyProfile, template: str, rng: random.Random) -> str:
    out: list[str] = []
    i = 0
    n = len(template)
    while i < n:
        if i + 1 < n and template[i : i + 2] == "CC" and phon.onset_clusters:
            out.append(rng.choice(phon.onset_clusters))
            i += 2
        elif i + 1 < n and template[i : i + 2] == "VV" and phon.diphthongs:
            out.append(rng.choice(phon.diphthongs))
            i += 2
        elif template[i] == "C":
            if i == n - 1 and phon.coda_clusters and rng.random() < 0.25:
                out.append(rng.choice(phon.coda_clusters))
            else:
                out.append(rng.choice(phon.consonants))
            i += 1
        else:  # "V"
            out.append(rng.choice(phon.vowels))
            i += 1
    return "".join(out)


def _is_pronounceable(word: str, phon: PhonologyProfile) -> bool:
    if len(word) < 2:
        return False
    for bad in phon.forbidden_sequences:
        if bad in word:
            return False
    # Reject 3 consecutive identical letters or 4 consecutive consonants
    vowels_set = set("aeiouy")
    cons_run = 0
    for idx, ch in enumerate(word):
        if idx >= 2 and word[idx] == word[idx - 1] == word[idx - 2]:
            return False
        if ch in vowels_set:
            cons_run = 0
        else:
            cons_run += 1
            if cons_run >= 4:
                return False
    return True


def generate_word(
    lang: Language,
    rng: random.Random,
    *,
    min_syllables: int = 2,
    max_syllables: int = 3,
    capitalize: bool = False,
) -> str:
    """Generate a deterministic, pronounceable word adhering to lang.phonology."""
    phon = lang.phonology
    for _ in range(18):
        n_syl = rng.randint(min_syllables, max_syllables)
        parts = [_build_syllable(phon, _pick_weighted_template(phon, rng), rng) for _ in range(n_syl)]
        cand = "".join(parts).lower()
        if 3 <= len(cand) <= 11 and _is_pronounceable(cand, phon):
            return cand.capitalize() if capitalize else cand
    # Guaranteed safe fallback
    fallback = (rng.choice(phon.consonants) + rng.choice(phon.vowels) + rng.choice(phon.consonants) + rng.choice(phon.vowels)).lower()
    return fallback.capitalize() if capitalize else fallback


def generate_character_name(
    lang: Language,
    rng: random.Random,
    role: str = "RULER",
) -> str:
    """Generate a culturally & phonologically authentic given name from a living Language."""
    if rng.random() < 0.35 and lang.naming.noble_prefixes and role in ("FOUNDER", "RULER", "HEIR"):
        stem = rng.choice(lang.naming.noble_prefixes)
        tail = _build_syllable(lang.phonology, "V" if stem[-1] not in "aeiou" else "CV", rng)
        cand = (stem + tail).capitalize()
        if 4 <= len(cand) <= 11 and _is_pronounceable(cand.lower(), lang.phonology):
            return cand
    return generate_word(lang, rng, min_syllables=2, max_syllables=3, capitalize=True)


def generate_house_name(
    lang: Language,
    rng: random.Random,
    existing: set[str] | None = None,
) -> str:
    """Generate a unique noble house / clan name following the Language's phonology & naming convention."""
    used = existing if existing is not None else set()
    for _ in range(30):
        if rng.random() < 0.45 and lang.naming.noble_prefixes:
            prefix = rng.choice(lang.naming.noble_prefixes)
            root = rng.choice(list(lang.lexicon.values())) if lang.lexicon else generate_word(lang, rng, min_syllables=1, max_syllables=1)
            cand = (prefix + root[:4]).capitalize()
        elif lang.naming.naming_order == NamingOrder.PATRONYMIC:
            base = generate_word(lang, rng, min_syllables=1, max_syllables=2, capitalize=True)
            cand = f"{base}{lang.naming.patronym_suffix}"
        else:
            cand = generate_word(lang, rng, min_syllables=2, max_syllables=3, capitalize=True)
        if cand not in used and 4 <= len(cand) <= 14:
            return cand
    return f"{generate_word(lang, rng, min_syllables=2, max_syllables=2, capitalize=True)}{len(used) + 1}"


def generate_settlement_name(
    lang: Language,
    rng: random.Random,
    *,
    specialization: str | None = None,
    existing: set[str] | None = None,
) -> str:
    """Generate a place name combining the Language's lexicon/phonology with its place suffixes."""
    used = existing if existing is not None else set()
    concept_by_spec = {
        "TIMBER": "forest",
        "METALLURGY": "iron",
        "MARITIME_TRADE": "sea",
        "AGRICULTURE": "sun",
        "MAGICAL_RESEARCH": "star",
        "MINING": "stone",
        "FORTRESS_BASTION": "blade",
        "PASTORAL": "sky",
    }
    preferred_concept = concept_by_spec.get(specialization or "")
    for _ in range(30):
        if preferred_concept and preferred_concept in lang.lexicon and rng.random() < 0.55:
            stem = lang.lexicon[preferred_concept]
        else:
            stem = generate_word(lang, rng, min_syllables=1, max_syllables=2, capitalize=False)
        suffix = rng.choice(lang.naming.place_suffixes) if lang.naming.place_suffixes else ""
        cand = (stem[:5] + suffix).capitalize()
        if cand not in used and 4 <= len(cand) <= 15:
            return cand
    return f"{generate_word(lang, rng, min_syllables=2, max_syllables=2, capitalize=True)}-{len(used) + 1}"


def format_full_character_title(
    given_name: str,
    house: str,
    lang: Language | None,
    settlement_name: str | None = None,
) -> str:
    """Format a character's full cultural name honoring the Language's NamingOrder."""
    if lang is None:
        return f"{given_name} of House {house}"
    order = lang.naming.naming_order
    if order == NamingOrder.CLAN_GIVEN:
        return f"{lang.naming.house_marker} {house} {given_name}"
    if order == NamingOrder.PATRONYMIC:
        return f"{given_name} {house}{lang.naming.patronym_suffix}"
    if order == NamingOrder.GIVEN_OF_PLACE and settlement_name:
        return f"{given_name} {lang.naming.house_marker} {settlement_name}"
    if order == NamingOrder.MONONYM_EPITHET:
        return f"{given_name} of {house}"
    return f"{given_name} {lang.naming.house_marker} {house}"


# ------------------------------------------------------------------
# Step 6.6 — Diachronic Language Evolution & Mutual Intelligibility
# ------------------------------------------------------------------
def _stage_for_generation(gen: int) -> str:
    if gen >= 7:
        return "Late"
    if gen >= 4:
        return "Modern"
    if gen >= 2:
        return "Middle"
    return "Old"


def evolve_language_step(
    world: World,
    lang: Language,
    rng: random.Random,
    *,
    neighbor_langs: list[Language] | tuple[Language, ...] = (),
    emit: EmitFn | None = None,
) -> dict[str, object]:
    """Apply one diachronic evolution step: sound shift + optional loanword borrowing + stage advancement."""
    label, src, dst, kind = rng.choice(_SOUND_SHIFT_RULES)
    _apply_shift_to_language(lang, label, src, dst, kind, max(1, world.year))

    borrowed_note: str | None = None
    if neighbor_langs:
        donor = rng.choice(list(neighbor_langs))
        if donor.id != lang.id and donor.lexicon:
            concept = rng.choice(CORE_CONCEPTS)
            donor_word = donor.lexicon.get(concept)
            if donor_word and donor_word != lang.lexicon.get(concept):
                lang.lexicon[concept] = donor_word
                lang.loanwords[concept] = f"{donor_word} (from {donor.name})"
                borrowed_note = f"'{donor_word}' ({concept}) from {donor.name}"

    lang.evolution_generation += 1
    prev_stage = lang.evolution_stage
    lang.evolution_stage = _stage_for_generation(lang.evolution_generation)
    lang.last_evolution_year = max(1, world.year)

    if emit is not None:
        loan_txt = f" and borrowed {borrowed_note}" if borrowed_note else ""
        stage_txt = f" (entering {lang.evolution_stage} stage)" if lang.evolution_stage != prev_stage else ""
        emit(
            "LANGUAGE_EVOLVED",
            5,
            f"LINGUISTIC SHIFT: {lang.name} ({lang.family_name}) underwent {label}{loan_txt}{stage_txt}.",
            [],
            None,
        )

    return {
        "language_id": lang.id,
        "sound_shift": label,
        "borrowed": borrowed_note,
        "stage": lang.evolution_stage,
        "generation": lang.evolution_generation,
    }


def _word_similarity(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    # Fast bigram Dice coefficient (O(len(w)), zero heavy DP overhead)
    if len(a) < 2 or len(b) < 2:
        return 0.5 if a[0] == b[0] else 0.0
    ba = {a[i : i + 2] for i in range(len(a) - 1)}
    bb = {b[i : i + 2] for i in range(len(b) - 1)}
    overlap = len(ba & bb)
    return (2.0 * overlap) / (len(ba) + len(bb))


def compute_mutual_intelligibility(lang_a: Language | None, lang_b: Language | None) -> float:
    """
    Fast O(1) mutual intelligibility score (0.0..1.0) between two living/extinct Languages,
    combining family/lineage kinship, 16-root lexicon similarity, and sound-shift divergence.
    """
    if lang_a is None or lang_b is None:
        return 0.0
    if lang_a.id == lang_b.id:
        return 1.0

    # 1. Core lexicon similarity across the 16 Swadesh-like concepts
    sim_sum = 0.0
    for concept in CORE_CONCEPTS:
        wa = lang_a.lexicon.get(concept, "")
        wb = lang_b.lexicon.get(concept, "")
        if wa and wb:
            sim_sum += _word_similarity(wa, wb)
    lex_sim = sim_sum / len(CORE_CONCEPTS)

    # 2. Kinship bonus (parent-child, creole parent, or same language family)
    kinship = 0.0
    if lang_a.parent_language_id == lang_b.id or lang_b.parent_language_id == lang_a.id:
        kinship = 0.25
    elif lang_a.secondary_parent_id == lang_b.id or lang_b.secondary_parent_id == lang_a.id:
        kinship = 0.20
    elif lang_a.family_name == lang_b.family_name:
        kinship = 0.18

    # 3. Sound-shift drift penalty over centuries
    shift_dist = abs(lang_a.evolution_generation - lang_b.evolution_generation) + 0.35 * (
        len(lang_a.sound_shifts) + len(lang_b.sound_shifts)
    ) * 0.25
    drift_penalty = min(0.35, shift_dist * 0.045)

    score = lex_sim * 0.78 + kinship - drift_penalty
    if score < 0.0:
        return 0.0
    if score > 1.0:
        return 1.0
    return round(score, 3)


def update_languages_5y(
    world: World,
    rng: random.Random,
    emit: EmitFn | None = None,
) -> int:
    """Every 5 years: mark extinct languages and evolve living languages gradually over centuries."""
    if world.year % 5 != 0 or not world.languages:
        return 0

    living_lang_ids: set[str] = set()
    for s in world.living_settlements():
        if s.culture_id and s.culture_id in world.cultures:
            lid = world.cultures[s.culture_id].language_id
            if lid and lid in world.languages:
                living_lang_ids.add(lid)

    for lid, lang in world.languages.items():
        if not isinstance(lang, Language):
            continue
        if lid not in living_lang_ids and lang.extinct_year is None:
            lang.extinct_year = world.year
        elif lid in living_lang_ids and lang.extinct_year is not None:
            lang.extinct_year = None

    # Gather active cross-language trade partner pairs for realistic loanword borrowing
    neighbors_by_lang: dict[str, set[str]] = {}
    for tr in world.trade_routes.values():
        if tr.status != "ACTIVE":
            continue
        sa = world.settlements.get(tr.exporter_settlement_id)
        sb = world.settlements.get(tr.importer_settlement_id)
        if not (sa and sb and sa.alive and sb.alive and sa.culture_id and sb.culture_id):
            continue
        la = world.cultures[sa.culture_id].language_id if sa.culture_id in world.cultures else None
        lb = world.cultures[sb.culture_id].language_id if sb.culture_id in world.cultures else None
        if la and lb and la != lb:
            neighbors_by_lang.setdefault(la, set()).add(lb)
            neighbors_by_lang.setdefault(lb, set()).add(la)

    # Where each living language is spoken: lang id -> [(x, y, continent)]
    wm = world.world_map
    homes: dict[str, list[tuple[float, float, int]]] = {}
    for st in world.living_settlements():
        cul = world.cultures.get(st.culture_id) if st.culture_id else None
        if cul and cul.language_id in living_lang_ids:
            homes.setdefault(cul.language_id, []).append((st.x, st.y, wm.continent_of(st.x, st.y) if wm else 0))

    def home_continent(lid: str) -> int:
        cs = [c for _, _, c in homes.get(lid, [])]
        return max(sorted(set(cs)), key=cs.count) if cs else 0

    def near_langs(lid: str, radius: float = 14.0) -> list[str]:
        """Other living languages spoken within `radius` tiles on the same continent (a regional sprachbund)."""
        mine = [p for p in homes.get(lid, []) if p[2] == home_continent(lid)]
        out = []
        for oid in sorted(homes):
            if oid != lid and any(
                oc == mc and math.hypot(ox - mx, oy - my) <= radius for ox, oy, oc in homes[oid] for mx, my, mc in mine
            ):
                out.append(oid)
        return out

    # Eligible living languages that haven't shifted in >= 180 years, grouped by continent
    by_cont: dict[int, list[Language]] = {}
    for lid in sorted(living_lang_ids):
        lang = world.languages[lid]
        if isinstance(lang, Language) and (world.year - lang.last_evolution_year) >= 180:
            by_cont.setdefault(home_continent(lid), []).append(lang)

    evolved = 0
    for cont in sorted(by_cont):
        # An isolated continent drifts faster (no contact to hold the standard together).
        facs = {s.faction_id for s in world.living_settlements() if wm and wm.continent_of(s.x, s.y) == cont}
        isolated = all(set(world.factions[f].known_continents) <= {cont} for f in facs if f in world.factions)
        if rng.random() > (0.34 if isolated and wm and len(wm.continents) > 1 else 0.24):
            continue
        chosen = rng.choice(by_cont[cont])
        local = near_langs(chosen.id)
        donor_ids = sorted(neighbors_by_lang.get(chosen.id, set()) | set(local))
        donors = [world.languages[d] for d in donor_ids if d in world.languages and isinstance(world.languages[d], Language)]
        res = evolve_language_step(world, chosen, rng, neighbor_langs=donors, emit=emit)
        evolved += 1
        # Areal shift: the change spreads to neighbouring languages of the same region.
        if local and rng.random() < 0.15:
            rule = next((r for r in _SOUND_SHIFT_RULES if r[0] == res["sound_shift"]), None)
            if rule:
                label, src, dst, kind = rule
                hit = [world.languages[d] for d in local if isinstance(world.languages.get(d), Language)][:2]
                for other in hit:
                    _apply_shift_to_language(other, label, src, dst, kind, max(1, world.year))
                if hit and emit is not None:
                    emit(
                        "AREAL_SOUND_SHIFT",
                        5,
                        f"AREAL SHIFT: {label} spread from {chosen.name} to {', '.join(o.name for o in hit)} across the region.",
                        [],
                        None,
                    )
    return evolved
