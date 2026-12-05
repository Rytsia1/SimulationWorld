"""Phase 9 (Steps 9.1-9.3): Religious Institutions, Regional Practices & Doctrine Variations.

Generates rich institutional, regional, and doctrinal diversity across the 10-domain Pantheon
without ever altering fundamental canonical deities or violating CanonRegistry rules.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

from simworld.models import Biome, Character, Settlement, World
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]


class ReligiousInstitutionType(str, Enum):
    """Five canonical categories of religious institutions (Step 9.1)."""

    TEMPLE = "TEMPLE"
    MONASTERY = "MONASTERY"
    RELIGIOUS_ORDER = "RELIGIOUS_ORDER"
    PILGRIMAGE_SITE = "PILGRIMAGE_SITE"
    RELIGIOUS_LEADERSHIP = "RELIGIOUS_LEADERSHIP"


class DoctrineStance(str, Enum):
    """Doctrinal interpretation stances permitted within canonical deity boundaries (Step 9.3)."""

    ORTHODOX = "ORTHODOX"
    REFORMIST = "REFORMIST"
    MYSTICAL = "MYSTICAL"
    ASCETIC = "ASCETIC"
    MILITANT = "MILITANT"
    SYNCRETIC = "SYNCRETIC"


@dataclass
class ReligiousInstitution:
    """A concrete religious institution anchored to a settlement and canonical deity."""

    id: int
    name: str
    institution_type: ReligiousInstitutionType
    deity_id: str
    settlement_id: int
    region_id: int
    founded_year: int
    leader_id: int | None = None
    leader_title: str = "High Priest"
    sect_name: str | None = None
    prestige: float = 40.0
    pilgrims_annual: int = 0
    linked_guild_id: int | None = None
    active: bool = True
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "institution_type": self.institution_type.value,
            "deity_id": self.deity_id,
            "settlement_id": self.settlement_id,
            "region_id": self.region_id,
            "founded_year": self.founded_year,
            "leader_id": self.leader_id,
            "leader_title": self.leader_title,
            "sect_name": self.sect_name,
            "prestige": round(self.prestige, 1),
            "pilgrims_annual": self.pilgrims_annual,
            "linked_guild_id": self.linked_guild_id,
            "active": self.active,
            "notes": self.notes,
        }


@dataclass
class RegionalPractice:
    """Region-specific liturgical and cultural tradition for worshipping a canonical deity (Step 9.2)."""

    id: str  # f"{region_id}:{deity_id}"
    deity_id: str
    region_id: int
    biome: str
    culture_id: str | None
    tradition_name: str
    liturgy_style: str
    sacred_festival: str
    offering_custom: str
    taboo: str
    clergy_attire: str
    founded_year: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "deity_id": self.deity_id,
            "region_id": self.region_id,
            "biome": self.biome,
            "culture_id": self.culture_id,
            "tradition_name": self.tradition_name,
            "liturgy_style": self.liturgy_style,
            "sacred_festival": self.sacred_festival,
            "offering_custom": self.offering_custom,
            "taboo": self.taboo,
            "clergy_attire": self.clergy_attire,
            "founded_year": self.founded_year,
        }


@dataclass
class DoctrineVariation:
    """Canon-compliant doctrinal interpretation of a canonical deity's teachings (Step 9.3)."""

    id: int
    deity_id: str
    region_id: int | None
    sect_name: str | None
    name: str
    stance: DoctrineStance
    core_tenet: str
    interpretation_summary: str
    canon_validated: bool = True
    founded_year: int = 0
    adherent_settlement_ids: set[int] = field(default_factory=set)
    active: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "deity_id": self.deity_id,
            "region_id": self.region_id,
            "sect_name": self.sect_name,
            "name": self.name,
            "stance": self.stance.value,
            "core_tenet": self.core_tenet,
            "interpretation_summary": self.interpretation_summary,
            "canon_validated": self.canon_validated,
            "founded_year": self.founded_year,
            "adherent_settlement_ids": sorted(self.adherent_settlement_ids),
            "active": self.active,
        }


# ---------------------------------------------------------------------------
# Lore Templates (Deterministic, Biome & Domain Aware)
# ---------------------------------------------------------------------------

_LEADERSHIP_TITLES: dict[str, dict[ReligiousInstitutionType, str]] = {
    "LIGHT": {
        ReligiousInstitutionType.TEMPLE: "Dawn-Prelate",
        ReligiousInstitutionType.MONASTERY: "Abbot of the Vigil",
        ReligiousInstitutionType.RELIGIOUS_ORDER: "Grand Templar",
        ReligiousInstitutionType.PILGRIMAGE_SITE: "Keeper of the Beacon",
        ReligiousInstitutionType.RELIGIOUS_LEADERSHIP: "Arch-Hierophant of Dawn",
    },
    "NATURE": {
        ReligiousInstitutionType.TEMPLE: "Grove-Speaker",
        ReligiousInstitutionType.MONASTERY: "Elder Hermit",
        ReligiousInstitutionType.RELIGIOUS_ORDER: "Warden-Marshal",
        ReligiousInstitutionType.PILGRIMAGE_SITE: "Root-Tender",
        ReligiousInstitutionType.RELIGIOUS_LEADERSHIP: "Arch-Druid of the Canopy",
    },
    "FORGE": {
        ReligiousInstitutionType.TEMPLE: "Hearth-Priest",
        ReligiousInstitutionType.MONASTERY: "Master Crucible-Monk",
        ReligiousInstitutionType.RELIGIOUS_ORDER: "Iron-Cantor",
        ReligiousInstitutionType.PILGRIMAGE_SITE: "Anvil-Keeper",
        ReligiousInstitutionType.RELIGIOUS_LEADERSHIP: "Grand Forgemaster-Prelate",
    },
    "KNOWLEDGE": {
        ReligiousInstitutionType.TEMPLE: "Lore-Curator",
        ReligiousInstitutionType.MONASTERY: "Prior of the Scriptorium",
        ReligiousInstitutionType.RELIGIOUS_ORDER: "Inquisitor of Truth",
        ReligiousInstitutionType.PILGRIMAGE_SITE: "Oracle-Archivist",
        ReligiousInstitutionType.RELIGIOUS_LEADERSHIP: "Supreme Savant-Hierophant",
    },
    "TEMPEST": {
        ReligiousInstitutionType.TEMPLE: "Tide-Caller",
        ReligiousInstitutionType.MONASTERY: "Cliff-Ascetic",
        ReligiousInstitutionType.RELIGIOUS_ORDER: "Storm-Captain",
        ReligiousInstitutionType.PILGRIMAGE_SITE: "Gale-Seer",
        ReligiousInstitutionType.RELIGIOUS_LEADERSHIP: "High Tempest-Lord",
    },
    "WAR": {
        ReligiousInstitutionType.TEMPLE: "War-Chaplain",
        ReligiousInstitutionType.MONASTERY: "Battle-Abbot",
        ReligiousInstitutionType.RELIGIOUS_ORDER: "Lord Commander of the Faith",
        ReligiousInstitutionType.PILGRIMAGE_SITE: "Banner-Keeper",
        ReligiousInstitutionType.RELIGIOUS_LEADERSHIP: "Supreme War-Prelate",
    },
    "TRICKERY": {
        ReligiousInstitutionType.TEMPLE: "Mask-Minister",
        ReligiousInstitutionType.MONASTERY: "Silent Prior",
        ReligiousInstitutionType.RELIGIOUS_ORDER: "Veil-Master",
        ReligiousInstitutionType.PILGRIMAGE_SITE: "Riddle-Keeper",
        ReligiousInstitutionType.RELIGIOUS_LEADERSHIP: "Grand Whisperer",
    },
    "DEATH": {
        ReligiousInstitutionType.TEMPLE: "Doom-Scribe",
        ReligiousInstitutionType.MONASTERY: "Abbot of the Quiet Bell",
        ReligiousInstitutionType.RELIGIOUS_ORDER: "Pale Marshal",
        ReligiousInstitutionType.PILGRIMAGE_SITE: "Ossuary-Warden",
        ReligiousInstitutionType.RELIGIOUS_LEADERSHIP: "Arch-Exarch of the Veil",
    },
    "LIFE": {
        ReligiousInstitutionType.TEMPLE: "Hearth-Healer",
        ReligiousInstitutionType.MONASTERY: "Abbess of Mercy",
        ReligiousInstitutionType.RELIGIOUS_ORDER: "Hospitaller-Commander",
        ReligiousInstitutionType.PILGRIMAGE_SITE: "Spring-Keeper",
        ReligiousInstitutionType.RELIGIOUS_LEADERSHIP: "High Matriarch of Renewal",
    },
    "DARKNESS": {
        ReligiousInstitutionType.TEMPLE: "Umbral Cantor",
        ReligiousInstitutionType.MONASTERY: "Prior of the Deep",
        ReligiousInstitutionType.RELIGIOUS_ORDER: "Night-Marshal",
        ReligiousInstitutionType.PILGRIMAGE_SITE: "Gloom-Oracle",
        ReligiousInstitutionType.RELIGIOUS_LEADERSHIP: "Arch-Prelate of the Shadow",
    },
}

_INSTITUTION_PREFIXES: dict[ReligiousInstitutionType, tuple[str, ...]] = {
    ReligiousInstitutionType.TEMPLE: ("Grand Temple of", "Sanctuary of", "Cathedral of", "Shrine of"),
    ReligiousInstitutionType.MONASTERY: ("Abbey of", "Cloister of", "Monastery of", "Hermitage of"),
    ReligiousInstitutionType.RELIGIOUS_ORDER: ("Order of", "Brotherhood of", "Militant Choir of", "Knights of"),
    ReligiousInstitutionType.PILGRIMAGE_SITE: ("Sacred Way of", "Pilgrim Shrine of", "Hallowed Reliquary of", "Sanctum of"),
    ReligiousInstitutionType.RELIGIOUS_LEADERSHIP: ("Holy See of", "High Conclave of", "Synod of", "Patriarchate of"),
}

_BIOME_PRACTICE_FLAVOR: dict[str, dict[str, str]] = {
    Biome.FOREST.value: {
        "tradition_adj": "Sylvan",
        "liturgy": "open-air grove chants beneath woven boughs",
        "festival": "Canopy Solstice Vigil",
        "offering": "braided evergreens, wild honey, and carved cedar tokens",
        "taboo": "felling consecrated heartwood during holy days",
        "attire": "moss-dyed vestments clasped with antler pins",
    },
    Biome.COASTAL.value: {
        "tradition_adj": "Tidebound",
        "liturgy": "lantern-lit harbor processions timed to the high tide",
        "festival": "Feast of the Returning Sails",
        "offering": "sea-salt crystals, pearl shells, and drifted amber",
        "taboo": "casting unblessed iron into sacred harbor waters",
        "attire": "indigo-trimmed cloaks embroidered with wave-knots",
    },
    Biome.PLAINS.value: {
        "tradition_adj": "Sunfield",
        "liturgy": "choral hymns sung around stone circle altars at noon",
        "festival": "Golden Sheaf Consecration",
        "offering": "first-harvest wheat loaves, pressed oil, and tallow tapers",
        "taboo": "breaking hospitality oaths during the harvest octave",
        "attire": "unbleached linen robes belted with woven gold cord",
    },
    Biome.UNDERGROUND.value: {
        "tradition_adj": "Deepstone",
        "liturgy": "echoing bell-chants inside resonance caverns",
        "festival": "Vigil of the Unfading Lamp",
        "offering": "polished quartz, hammered copper discs, and cavern incense",
        "taboo": "extinguishing a sanctum brazier without ritual relief",
        "attire": "slate-gray wool mantles bordered with runic brass thread",
    },
    Biome.VOLCANIC.value: {
        "tradition_adj": "Cinder",
        "liturgy": "ember-drum invocations beside basalt fire-altars",
        "festival": "Night of the Tempered Flame",
        "offering": "obsidian shards, smelted slag-rings, and spiced ash",
        "taboo": "speaking false oaths before an active crucible",
        "attire": "charcoal-dyed tabards trimmed with copper scales",
    },
    Biome.TUNDRA.value: {
        "tradition_adj": "Frostbound",
        "liturgy": "horn-blasts and silent hearth-prayers through the long dusk",
        "festival": "Midwinter Hearth-Kindling",
        "offering": "carved bone talismans, pine resin, and preserved tallow",
        "taboo": "denying shelter to pilgrims during winter storms",
        "attire": "fur-lined ceremonial cowls stitched with silver thread",
    },
}

_DOMAIN_DOCTRINE_TEMPLATES: dict[str, tuple[tuple[DoctrineStance, str, str, str], ...]] = {
    "LIGHT": (
        (DoctrineStance.ORTHODOX, "Canon of the Unbroken Dawn", "Radiant vigilance sustains mortal order.", "Teaches ordered worship, charity, and steadfast opposition to planar corruption."),
        (DoctrineStance.MILITANT, "Covenant of the Cleansing Flame", "Evil must be purged before it takes root.", "Emphasizes martial paladinhood and proactive crusades against fiends and cults."),
        (DoctrineStance.MYSTICAL, "Contemplation of the Inner Sun", "Divine light resides within disciplined conscience.", "Focuses on meditative dawn vigils and ascetic self-perfection."),
    ),
    "NATURE": (
        (DoctrineStance.ORTHODOX, "Way of the Balanced Root", "Mortal realms prosper only in harmony with the wild.", "Teaches sustainable forestry, seasonal rites, and reverence for living cycles."),
        (DoctrineStance.ASCETIC, "Vow of the Untamed Bough", "Stone walls dull the spirit of the living world.", "Advocates austere wilderness retreats and strict limits on urban expansion."),
        (DoctrineStance.SYNCRETIC, "Concord of Hearth and Grove", "Cultivated fields and wild woods share one breath.", "Blends agrarian harvest blessings with ancient druidic conservation."),
    ),
    "FORGE": (
        (DoctrineStance.ORTHODOX, "Creed of the Tempered Anvil", "Honest craft is the highest form of prayer.", "Honors guild craftsmanship, durable fortifications, and oath-bound labor."),
        (DoctrineStance.REFORMIST, "Doctrine of the Open Crucible", "Innovation honors the Forge as much as tradition.", "Encourages experimental metallurgy and sharing masterwork techniques."),
        (DoctrineStance.MILITANT, "Oath of the Iron Bulwark", "Steel forged in faith shields the realm from ruin.", "Prioritizes fortress consecration and runic arms for realm defense."),
    ),
    "KNOWLEDGE": (
        (DoctrineStance.ORTHODOX, "Codex of the Preserved Scroll", "Truth recorded endures beyond empires.", "Mandates libraries, historical chronicles, and disciplined scholarship."),
        (DoctrineStance.REFORMIST, "Lamp of the Open Archive", "Knowledge hoarded withers; shared wisdom multiplies.", "Promotes public literacy and cross-cultural translation of ancient texts."),
        (DoctrineStance.MYSTICAL, "Path of the Astral Cipher", "Creation itself is written in hidden patterns.", "Seeks mathematical and arcane harmony without violating The Weave."),
    ),
    "TEMPEST": (
        (DoctrineStance.ORTHODOX, "Law of the Turning Gale", "Respect the storm, and the sea grants passage.", "Teaches navigational rites, storm-offering oaths, and maritime courage."),
        (DoctrineStance.MILITANT, "Creed of the Crashing Wave", "Strength is proven against the fiercest squall.", "Celebrates naval prowess and bold expansion across contested waters."),
        (DoctrineStance.MYSTICAL, "Whisper of the Horizon", "Every wind carries an omen for those who listen.", "Emphasizes weather-augury and solitary cliffside contemplation."),
    ),
    "WAR": (
        (DoctrineStance.ORTHODOX, "Code of the Honored Banner", "Valor without discipline is mere slaughter.", "Upheld by chivalric oaths, martial training, and protection of the weak."),
        (DoctrineStance.MILITANT, "Iron Mandate of Victory", "Only the resolute endure an age of monsters.", "Stresses constant readiness, standing levies, and decisive campaigns."),
        (DoctrineStance.ASCETIC, "Discipline of the Quiet Blade", "Mastery of self precedes mastery of the field.", "Trains warrior-monks in restraint, endurance, and tactical clarity."),
    ),
    "TRICKERY": (
        (DoctrineStance.ORTHODOX, "Maxim of the Clever Coin", "Wit outlasts brute strength and rigid thrones.", "Celebrates shrewd diplomacy, mercantile ingenuity, and satirical theater."),
        (DoctrineStance.SYNCRETIC, "Covenant of the Crossroads", "Every border is a marketplace of ideas.", "Welcomes travelers, multilingual trade customs, and flexible laws."),
        (DoctrineStance.MYSTICAL, "Riddle of the Shifting Mask", "Truth wears many faces to humble the proud.", "Uses paradox, allegory, and masked festivals to teach humility."),
    ),
    "DEATH": (
        (DoctrineStance.ORTHODOX, "Rite of the Quiet Ledger", "All mortal lives deserve a dignified crossing.", "Governs funerary law, ancestral memorials, and opposition to undeath."),
        (DoctrineStance.ASCETIC, "Vigil of the Silent Bell", "Remember mortality so pride never blinds the living.", "Practices austere fasting, quiet tombs, and solemn remembrance."),
        (DoctrineStance.MILITANT, "Wardens of the Sealed Grave", "Necromancy is theft against the natural end.", "Mobilizes witch-hunters and inquisitors against liches and corpse plagues."),
    ),
    "LIFE": (
        (DoctrineStance.ORTHODOX, "Blessing of the Abundant Hearth", "To shelter and heal is to echo creation.", "Centers on infirmaries, midwifery, famine relief, and community solidarity."),
        (DoctrineStance.REFORMIST, "Charter of the Common Granary", "No citizen should starve while vaults overflow.", "Pushes civic grain reserves and charitable redistribution during crises."),
        (DoctrineStance.SYNCRETIC, "Song of the Living Soil", "Health of body flows from health of land.", "Unites herbal medicine with ecological stewardship."),
    ),
    "DARKNESS": (
        (DoctrineStance.ORTHODOX, "Sanctuary of the Sheltering Shade", "In the deep dark, the watchful endure unseen.", "Teaches subterranean vigilance, stealth, and shelter from surface cataclysms."),
        (DoctrineStance.MYSTICAL, "Contemplation of the Starless Deep", "Silence reveals what blinding glare conceals.", "Cultivates nocturnal meditation, echo-chanting, and secret lore."),
        (DoctrineStance.MILITANT, "Covenant of the Umbral Watch", "Strike from shadow to defend the deep holds.", "Organizes subterranean scouts and ambush-wardens."),
    ),
}

MAX_ACTIVE_RELIGIOUS_INSTITUTIONS = 44
MAX_DOCTRINE_VARIATIONS = 36


# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------

def _pick_living_leader(world: World, s: Settlement, rng: random.Random) -> int | None:
    """Pick a living adult character in settlement s in O(1) without scanning all historical characters."""
    ruler = world.characters.get(s.ruler_id) if s.ruler_id is not None else None
    pool: list[Character] = []
    if ruler is not None and ruler.alive:
        pool.append(ruler)
        if ruler.spouse_id is not None:
            sp = world.characters.get(ruler.spouse_id)
            if sp is not None and sp.alive and sp.age >= 18 and not sp.is_lich:
                pool.append(sp)
        for cid in ruler.children_ids:
            ch = world.characters.get(cid)
            if ch is not None and ch.alive and ch.age >= 18 and not ch.is_lich:
                pool.append(ch)
    if not pool:
        return None
    pool.sort(
        key=lambda c: (
            1 if c.dnd_class in ("Cleric", "Paladin", "Druid", "Monk") else 0,
            1 if c.id != s.ruler_id else 0,
            c.level,
            -c.id,
        ),
        reverse=True,
    )
    return rng.choice(pool[: min(3, len(pool))]).id


def _title_for(deity_id: str, inst_type: ReligiousInstitutionType) -> str:
    return _LEADERSHIP_TITLES.get(deity_id, {}).get(inst_type, "High Priest")


def _validate_doctrine_against_canon(
    world: World,
    *,
    deity_id: str,
    doctrine_name: str,
    claimed_domain: str | None = None,
    claimed_alignment: str | None = None,
    denies_deity_existence: bool = False,
) -> bool:
    if world.canon_registry is None:
        return True
    from simworld.canon import CanonRegistry, CanonValidator

    if isinstance(world.canon_registry, CanonRegistry):
        res = CanonValidator(world.canon_registry).validate_religious_doctrine(
            deity_id=deity_id,
            doctrine_name=doctrine_name,
            claimed_domain=claimed_domain,
            claimed_alignment=claimed_alignment,
            denies_deity_existence=denies_deity_existence,
        )
        return res.valid
    return True


def _ensure_regional_practice(
    world: World,
    s: Settlement,
    deity_id: str,
) -> RegionalPractice | None:
    """Create a deterministic RegionalPractice for (region_id, deity_id) if not yet recorded."""
    if not deity_id or deity_id not in world.pantheon:
        return None
    key = f"{s.region_id}:{deity_id}"
    existing = world.regional_practices.get(key)
    if existing is not None:
        return existing  # type: ignore[return-value]

    deity = world.pantheon[deity_id]
    reg = world.regions.get(s.region_id)
    reg_name = reg.name if reg is not None else f"Region {s.region_id}"
    biome_val = s.biome.value
    flavor = _BIOME_PRACTICE_FLAVOR.get(biome_val, _BIOME_PRACTICE_FLAVOR[Biome.PLAINS.value])

    cult_prefix = ""
    if s.culture_id and s.culture_id in world.cultures:
        cult = world.cultures[s.culture_id]
        cult_prefix = f"{cult.name} "

    tradition_name = f"{cult_prefix}{flavor['tradition_adj']} Rite of {deity.name}"
    practice = RegionalPractice(
        id=key,
        deity_id=deity_id,
        region_id=s.region_id,
        biome=biome_val,
        culture_id=s.culture_id,
        tradition_name=tradition_name.strip(),
        liturgy_style=f"{flavor['liturgy']} honoring {deity.name} ({deity.domain}) across {reg_name}",
        sacred_festival=f"{flavor['festival']} of {deity.name}",
        offering_custom=flavor["offering"],
        taboo=flavor["taboo"],
        clergy_attire=flavor["attire"],
        founded_year=world.year,
    )
    world.regional_practices[key] = practice
    return practice


def create_doctrine_variation(
    world: World,
    *,
    deity_id: str,
    region_id: int | None,
    sect_name: str | None,
    name: str,
    stance: DoctrineStance,
    core_tenet: str,
    interpretation_summary: str,
    adherent_settlement_ids: set[int] | None = None,
    claimed_domain: str | None = None,
    claimed_alignment: str | None = None,
    denies_deity_existence: bool = False,
) -> DoctrineVariation | None:
    """Create and register a DoctrineVariation after strict CanonValidator verification (Step 9.3)."""
    deity = world.pantheon.get(deity_id)
    if deity is None:
        return None
    eff_domain = claimed_domain if claimed_domain is not None else deity.domain
    eff_align = claimed_alignment if claimed_alignment is not None else deity.alignment

    if not _validate_doctrine_against_canon(
        world,
        deity_id=deity_id,
        doctrine_name=name,
        claimed_domain=eff_domain,
        claimed_alignment=eff_align,
        denies_deity_existence=denies_deity_existence,
    ):
        return None

    did = world.allocate_doctrine_id()
    doc = DoctrineVariation(
        id=did,
        deity_id=deity_id,
        region_id=region_id,
        sect_name=sect_name,
        name=name,
        stance=stance,
        core_tenet=core_tenet,
        interpretation_summary=interpretation_summary,
        canon_validated=True,
        founded_year=world.year,
        adherent_settlement_ids=set(adherent_settlement_ids or ()),
        active=True,
    )
    world.doctrine_variations[did] = doc
    return doc


def _found_religious_institution(
    world: World,
    s: Settlement,
    inst_type: ReligiousInstitutionType,
    deity_id: str,
    rng: random.Random,
    *,
    linked_guild_id: int | None = None,
    custom_name: str | None = None,
    notes: str = "",
) -> ReligiousInstitution:
    deity = world.pantheon[deity_id]
    prefix = rng.choice(_INSTITUTION_PREFIXES[inst_type])
    name = custom_name or f"{prefix} {deity.name} at {s.name}"
    iid = world.allocate_religious_institution_id()
    leader_id = _pick_living_leader(world, s, rng)
    base_prestige = {
        ReligiousInstitutionType.TEMPLE: 42.0,
        ReligiousInstitutionType.MONASTERY: 46.0,
        ReligiousInstitutionType.RELIGIOUS_ORDER: 54.0,
        ReligiousInstitutionType.PILGRIMAGE_SITE: 62.0,
        ReligiousInstitutionType.RELIGIOUS_LEADERSHIP: 68.0,
    }[inst_type]
    pilgrims = 0
    if inst_type == ReligiousInstitutionType.PILGRIMAGE_SITE:
        pilgrims = max(60, int(s.population * 0.25) + rng.randint(40, 120))
    elif inst_type == ReligiousInstitutionType.TEMPLE:
        pilgrims = max(15, int(s.population * 0.06))

    inst = ReligiousInstitution(
        id=iid,
        name=name,
        institution_type=inst_type,
        deity_id=deity_id,
        settlement_id=s.id,
        region_id=s.region_id,
        founded_year=world.year,
        leader_id=leader_id,
        leader_title=_title_for(deity_id, inst_type),
        sect_name=s.faith_sect or deity.orthodox_sect,
        prestige=round(clamp(base_prestige + s.faith_devotion * 18.0, 20.0, 95.0), 1),
        pilgrims_annual=pilgrims,
        linked_guild_id=linked_guild_id,
        active=True,
        notes=notes,
    )
    world.religious_institutions[iid] = inst
    if inst_type == ReligiousInstitutionType.TEMPLE:
        s.buildings.add("temple")
    return inst


# ---------------------------------------------------------------------------
# Year-0 Initialization & 10-Year Simulation Update
# ---------------------------------------------------------------------------

def initialize_religion_system(world: World, rng: random.Random) -> None:
    """Populate Year-0 Religious Institutions (all 5 types), Regional Practices, and Doctrines."""
    world.religious_institutions.clear()
    world.regional_practices.clear()
    world.doctrine_variations.clear()

    if not world.pantheon:
        return

    living = sorted(
        (s for s in world.living_settlements() if not s.is_apocalyptic_cult and s.dominant_faith_id in world.pantheon),
        key=lambda st: st.id,
    )
    if not living:
        return

    # 1. Temples + Regional Practices for every living faithful settlement
    by_deity: dict[str, list[Settlement]] = {}
    for s in living:
        did = str(s.dominant_faith_id)
        by_deity.setdefault(did, []).append(s)
        _found_religious_institution(
            world,
            s,
            ReligiousInstitutionType.TEMPLE,
            did,
            rng,
            notes=f"Founding temple of {world.pantheon[did].name}.",
        )
        _ensure_regional_practice(world, s, did)

    # 2. Religious Leadership seat (highest-population settlement per active deity)
    for did in sorted(by_deity.keys()):
        towns = sorted(by_deity[did], key=lambda st: (-st.population, st.id))
        seat = towns[0]
        _found_religious_institution(
            world,
            seat,
            ReligiousInstitutionType.RELIGIOUS_LEADERSHIP,
            did,
            rng,
            notes=f"Canonical ecclesiastical seat of {world.pantheon[did].name}.",
        )

    # 3. Monasteries (at least 2 at Year-0, favoring contemplative biomes/domains)
    monastery_candidates = sorted(
        living,
        key=lambda st: (
            1 if st.biome in (Biome.FOREST, Biome.UNDERGROUND, Biome.TUNDRA) else 0,
            1 if st.dominant_faith_id in ("KNOWLEDGE", "NATURE", "DEATH", "LIFE") else 0,
            st.faith_devotion,
            -st.id,
        ),
        reverse=True,
    )
    for s in monastery_candidates[: min(3, len(monastery_candidates))]:
        _found_religious_institution(
            world,
            s,
            ReligiousInstitutionType.MONASTERY,
            str(s.dominant_faith_id),
            rng,
            notes="Contemplative cloister preserving sacred rites and chronicles.",
        )

    # 4. Pilgrimage Sites (top 2-3 highest devotion settlements)
    pilgrim_candidates = sorted(living, key=lambda st: (-st.faith_devotion, -st.population, st.id))
    for s in pilgrim_candidates[: min(2, len(pilgrim_candidates))]:
        _found_religious_institution(
            world,
            s,
            ReligiousInstitutionType.PILGRIMAGE_SITE,
            str(s.dominant_faith_id),
            rng,
            notes="Hallowed destination drawing regional pilgrims.",
        )

    # 5. Religious Orders (sync from existing guilds + ensure at least 1 order exists)
    synced_order = False
    for g in sorted(world.guilds.values(), key=lambda gld: gld.id):
        if g.active and g.guild_type in ("RELIGIOUS_ORDER", "DRUID_CIRCLE"):
            hq = world.settlements.get(g.headquarters_settlement_id)
            if hq and hq.alive and not hq.is_apocalyptic_cult and hq.dominant_faith_id in world.pantheon:
                _found_religious_institution(
                    world,
                    hq,
                    ReligiousInstitutionType.RELIGIOUS_ORDER,
                    str(hq.dominant_faith_id),
                    rng,
                    linked_guild_id=g.id,
                    custom_name=g.name,
                    notes=f"Chartered religious order linked to guild #{g.id}.",
                )
                synced_order = True
    if not synced_order:
        order_host = sorted(
            living,
            key=lambda st: (
                1 if st.dominant_faith_id in ("LIGHT", "WAR", "FORGE", "DEATH") else 0,
                st.population,
                -st.id,
            ),
            reverse=True,
        )[0]
        _found_religious_institution(
            world,
            order_host,
            ReligiousInstitutionType.RELIGIOUS_ORDER,
            str(order_host.dominant_faith_id),
            rng,
            notes="Sworn order defending shrines and pilgrims.",
        )

    # 6. Initial Canon-Validated Doctrine Variations (Orthodox baseline + regional variation)
    for did in sorted(by_deity.keys()):
        towns = by_deity[did]
        deity = world.pantheon[did]
        templates = _DOMAIN_DOCTRINE_TEMPLATES.get(did, _DOMAIN_DOCTRINE_TEMPLATES["LIGHT"])
        stance0, name0, tenet0, summary0 = templates[0]
        create_doctrine_variation(
            world,
            deity_id=did,
            region_id=towns[0].region_id,
            sect_name=deity.orthodox_sect,
            name=name0,
            stance=stance0,
            core_tenet=tenet0,
            interpretation_summary=summary0,
            adherent_settlement_ids={st.id for st in towns},
        )
        # If multiple regions worship the same deity, create a distinct regional doctrine variation
        distinct_regions = sorted({st.region_id for st in towns})
        if len(distinct_regions) >= 2 and len(templates) >= 2:
            alt_reg = distinct_regions[1]
            alt_towns = [st for st in towns if st.region_id == alt_reg]
            stance1, name1, tenet1, summary1 = templates[1]
            reg_obj = world.regions.get(alt_reg)
            reg_label = reg_obj.name if reg_obj else f"Region {alt_reg}"
            create_doctrine_variation(
                world,
                deity_id=did,
                region_id=alt_reg,
                sect_name=deity.orthodox_sect,
                name=f"{name1} ({reg_label})",
                stance=stance1,
                core_tenet=tenet1,
                interpretation_summary=f"Regional {reg_label} interpretation: {summary1}",
                adherent_settlement_ids={st.id for st in alt_towns},
            )


def update_religion_10y(world: World, rng: random.Random, emit: EmitFn) -> None:
    """Periodic 10-year update for religious institutions, practices, doctrines, and O(1) faith effects."""
    if world.year % 10 != 0 or not world.pantheon:
        return

    living = sorted(world.living_settlements(), key=lambda st: st.id)
    if not living:
        return
    living_map = {s.id: s for s in living}

    # 1. Maintain existing institutions: deactivate destroyed/cult hosts, rotate deceased leaders
    active_by_settlement: dict[int, list[ReligiousInstitution]] = {}
    linked_guild_ids: set[int] = set()
    active_count = 0

    for inst in sorted(world.religious_institutions.values(), key=lambda i: i.id):  # type: ignore[attr-defined]
        if not inst.active:
            continue
        host = living_map.get(inst.settlement_id)
        if host is None or host.is_apocalyptic_cult or host.dominant_faith_id not in world.pantheon:
            inst.active = False
            continue
        active_count += 1
        active_by_settlement.setdefault(host.id, []).append(inst)
        if inst.linked_guild_id is not None:
            linked_guild_ids.add(inst.linked_guild_id)

        # Rotate leader if deceased
        leader = world.characters.get(inst.leader_id) if inst.leader_id is not None else None
        if leader is None or not leader.alive or leader.settlement_id != host.id:
            inst.leader_id = _pick_living_leader(world, host, rng)

        # Update pilgrimage traffic modestly
        if inst.institution_type == ReligiousInstitutionType.PILGRIMAGE_SITE:
            inst.pilgrims_annual = max(50, int(host.population * (0.18 + 0.16 * host.faith_devotion)))

    # 2. Sync newly founded RELIGIOUS_ORDER / DRUID_CIRCLE guilds
    if active_count < MAX_ACTIVE_RELIGIOUS_INSTITUTIONS:
        for g in sorted(world.guilds.values(), key=lambda gld: gld.id):
            if g.active and g.guild_type in ("RELIGIOUS_ORDER", "DRUID_CIRCLE") and g.id not in linked_guild_ids:
                hq = living_map.get(g.headquarters_settlement_id)
                if hq and not hq.is_apocalyptic_cult and hq.dominant_faith_id in world.pantheon:
                    inst = _found_religious_institution(
                        world,
                        hq,
                        ReligiousInstitutionType.RELIGIOUS_ORDER,
                        str(hq.dominant_faith_id),
                        rng,
                        linked_guild_id=g.id,
                        custom_name=g.name,
                        notes=f"Chartered religious order linked to guild #{g.id}.",
                    )
                    active_by_settlement.setdefault(hq.id, []).append(inst)
                    active_count += 1

    # 3. Ensure RegionalPractice for new (region, deity) pairs & apply O(1) modifiers
    existing_doctrines_by_key: set[tuple[str, str | None]] = {
        (d.deity_id, d.sect_name) for d in world.doctrine_variations.values() if d.active  # type: ignore[attr-defined]
    }

    for s in living:
        if s.is_apocalyptic_cult or s.dominant_faith_id not in world.pantheon:
            continue
        did = str(s.dominant_faith_id)
        _ensure_regional_practice(world, s, did)

        # Sync schism sect into a canon-validated DoctrineVariation
        if (
            s.faith_sect
            and (did, s.faith_sect) not in existing_doctrines_by_key
            and len(world.doctrine_variations) < MAX_DOCTRINE_VARIATIONS
        ):
            templates = _DOMAIN_DOCTRINE_TEMPLATES.get(did, _DOMAIN_DOCTRINE_TEMPLATES["LIGHT"])
            tpl = templates[len(existing_doctrines_by_key) % len(templates)]
            doc = create_doctrine_variation(
                world,
                deity_id=did,
                region_id=s.region_id,
                sect_name=s.faith_sect,
                name=f"Doctrine of {s.faith_sect}",
                stance=tpl[0],
                core_tenet=tpl[2],
                interpretation_summary=f"Sectarian interpretation held by {s.faith_sect} in {s.name}: {tpl[3]}",
                adherent_settlement_ids={s.id},
            )
            if doc is not None:
                existing_doctrines_by_key.add((did, s.faith_sect))
                emit(
                    "DOCTRINE_VARIATION_FORMED",
                    6,
                    f"DOCTRINE FORMED: Clerics of {s.faith_sect} in {s.name} codified '{doc.name}' "
                    f"({doc.stance.value}) within the canonical faith of {world.pantheon[did].name}.",
                    [s.ruler_id] if s.ruler_id else [],
                    s.id,
                )

        insts = active_by_settlement.get(s.id, [])
        # Apply bounded O(1) institutional effects
        if insts:
            dev_bonus = 0.0
            unrest_cut = 0.0
            pilgrim_pop = 0
            for inst in insts:
                if inst.institution_type == ReligiousInstitutionType.TEMPLE:
                    dev_bonus += 0.012
                    unrest_cut += 1.2
                elif inst.institution_type == ReligiousInstitutionType.MONASTERY:
                    dev_bonus += 0.015
                    unrest_cut += 1.5
                elif inst.institution_type == ReligiousInstitutionType.PILGRIMAGE_SITE:
                    dev_bonus += 0.018
                    pilgrim_pop += min(12, max(2, inst.pilgrims_annual // 40))
                elif inst.institution_type == ReligiousInstitutionType.RELIGIOUS_LEADERSHIP:
                    dev_bonus += 0.015
                    unrest_cut += 1.8
                elif inst.institution_type == ReligiousInstitutionType.RELIGIOUS_ORDER:
                    unrest_cut += 1.4
            s.faith_devotion = round(clamp(s.faith_devotion + min(0.035, dev_bonus), 0.25, 0.98), 3)
            if unrest_cut > 0.0 and s.trade_unrest > 0.0:
                s.trade_unrest = round(max(0.0, s.trade_unrest - min(4.0, unrest_cut)), 1)
            if pilgrim_pop > 0 and s.population < 4000:
                s.population += min(12, pilgrim_pop)

        # Organic founding of new Monastery / Pilgrimage Site / Temple
        if active_count < MAX_ACTIVE_RELIGIOUS_INSTITUTIONS:
            inst_types_here = {i.institution_type for i in insts}
            if ReligiousInstitutionType.TEMPLE not in inst_types_here and s.population >= 120 and rng.random() < 0.20:
                inst = _found_religious_institution(world, s, ReligiousInstitutionType.TEMPLE, did, rng)
                active_by_settlement.setdefault(s.id, []).append(inst)
                active_count += 1
            elif (
                ReligiousInstitutionType.PILGRIMAGE_SITE not in inst_types_here
                and s.faith_devotion >= 0.80
                and s.population >= 260
                and rng.random() < 0.035
            ):
                inst = _found_religious_institution(world, s, ReligiousInstitutionType.PILGRIMAGE_SITE, did, rng)
                active_by_settlement.setdefault(s.id, []).append(inst)
                active_count += 1
                emit(
                    "PILGRIMAGE_SITE_CONSECRATED",
                    7,
                    f"PILGRIMAGE SITE: {inst.name} was consecrated in {s.name}, drawing faithful of "
                    f"{world.pantheon[did].name} from across the region.",
                    [inst.leader_id] if inst.leader_id else [],
                    s.id,
                )
            elif (
                ReligiousInstitutionType.MONASTERY not in inst_types_here
                and s.population >= 180
                and rng.random() < 0.03
            ):
                inst = _found_religious_institution(world, s, ReligiousInstitutionType.MONASTERY, did, rng)
                active_by_settlement.setdefault(s.id, []).append(inst)
                active_count += 1
                emit(
                    "RELIGIOUS_INSTITUTION_FOUNDED",
                    6,
                    f"MONASTERY FOUNDED: Devotees of {world.pantheon[did].name} established {inst.name} in {s.name}.",
                    [inst.leader_id] if inst.leader_id else [],
                    s.id,
                )


def get_settlement_religion_modifiers(world: World, s: Settlement) -> tuple[float, float, int]:
    """Return bounded O(1) (devotion_delta, unrest_reduction, pilgrimage_pop_bonus) for a settlement."""
    if not s.alive or s.is_apocalyptic_cult:
        return 0.0, 0.0, 0
    dev = 0.0
    unrest = 0.0
    pilgrims = 0
    for inst in world.religious_institutions.values():  # type: ignore[attr-defined]
        if not inst.active or inst.settlement_id != s.id:
            continue
        if inst.institution_type == ReligiousInstitutionType.TEMPLE:
            dev += 0.012
            unrest += 1.2
        elif inst.institution_type == ReligiousInstitutionType.MONASTERY:
            dev += 0.015
            unrest += 1.5
        elif inst.institution_type == ReligiousInstitutionType.PILGRIMAGE_SITE:
            dev += 0.018
            pilgrims += min(12, max(2, inst.pilgrims_annual // 40))
        elif inst.institution_type == ReligiousInstitutionType.RELIGIOUS_LEADERSHIP:
            dev += 0.015
            unrest += 1.8
        elif inst.institution_type == ReligiousInstitutionType.RELIGIOUS_ORDER:
            unrest += 1.4
    return round(min(0.035, dev), 4), round(min(4.0, unrest), 2), min(12, pilgrims)


def validate_world_religions(world: World) -> dict[str, Any]:
    """Audit all religious institutions, regional practices, and doctrines against CanonRegistry."""
    issues: list[str] = []
    canon_ids = set(world.pantheon.keys())
    if world.canon_registry is not None:
        from simworld.canon import CanonRegistry

        if isinstance(world.canon_registry, CanonRegistry):
            canon_ids = world.canon_registry.canonical_deity_ids()

    for inst in world.religious_institutions.values():  # type: ignore[attr-defined]
        if inst.deity_id not in canon_ids:
            issues.append(f"Institution #{inst.id} '{inst.name}' references non-canonical deity '{inst.deity_id}'.")

    for prac in world.regional_practices.values():  # type: ignore[attr-defined]
        if prac.deity_id not in canon_ids:
            issues.append(f"RegionalPractice '{prac.id}' references non-canonical deity '{prac.deity_id}'.")

    for doc in world.doctrine_variations.values():  # type: ignore[attr-defined]
        if not doc.canon_validated or doc.deity_id not in canon_ids:
            issues.append(f"Doctrine #{doc.id} '{doc.name}' failed canon validation for deity '{doc.deity_id}'.")

    return {
        "valid": not issues,
        "issues": issues,
        "institutions_count": len(world.religious_institutions),
        "regional_practices_count": len(world.regional_practices),
        "doctrines_count": len(world.doctrine_variations),
    }
