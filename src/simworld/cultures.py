"""True Cultural Identity: Independent 8-Pillar Cultures, Divergence, Multi-Century Hybridization & Systemic Coupling."""

from __future__ import annotations

import math
import random
from typing import Callable

from simworld.languages import (
    Language,
    compute_mutual_intelligibility,
    create_creole_language,
    create_language_for_culture,
    update_languages_5y,
)
from simworld.maritime import travel
from simworld.models import Biome, Character, Culture, DiplomacyStatus, Settlement, World
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]

_RACE_LANGUAGE_FAMILIES: dict[str, str] = {
    "Human": "Commonic",
    "Elf": "Elvish",
    "Dwarf": "Dwarvic",
    "Halfling": "Halflingic",
    "Dragonborn": "Draconic",
    "Half-Elf": "Sylvan-Commonic",
    "Half-Orc": "Orcish-Commonic",
    "Tiefling": "Infernal-Cant",
    "Aasimar": "Celestial-Liturgic",
}

_BIOME_LANGUAGE_DIALECTS: dict[Biome, tuple[str, ...]] = {
    Biome.COASTAL: ("Salt-Cant", "Pelagic Vernacular", "Tide-Speech", "Harbor-Tongue"),
    Biome.PLAINS: ("High Valish", "Heartland Speech", "Crown-Tongue", "Steppe-Cant"),
    Biome.FOREST: ("Leaf-Whisper", "Sylvanic", "Bough-Speech", "Green-Tongue"),
    Biome.VOLCANIC: ("Ash-Tongue", "Cinder-Speech", "Ember-Cant", "Caldera-Script"),
    Biome.TUNDRA: ("Frost-Speech", "Boreal Cant", "Glacier-Tongue", "Rime-Vernacular"),
    Biome.UNDERGROUND: ("Deep-Cant", "Khazad-Speech", "Echo-Tongue", "Delve-Script"),
}

_BIOME_ETHOS: dict[Biome, tuple[str, ...]] = {
    Biome.COASTAL: ("Maritime Mercantile", "Cosmopolitan Seafaring", "Guild-Republic"),
    Biome.PLAINS: ("Agrarian Chivalric", "Egalitarian Frontier", "Imperial Bureaucratic"),
    Biome.FOREST: ("Mystic Grove-Kin", "Archival Woodland", "Harmony-Bound"),
    Biome.VOLCANIC: ("Martial Forge-Honor", "Stoic Ash-Lords", "Arcane Foundry"),
    Biome.TUNDRA: ("Stoic Survivalist", "Clan-Oath Warriors", "Aurora Mystics"),
    Biome.UNDERGROUND: ("Stoic Mountain-Craft", "Deep-Vault Traditionalist", "Runic Guildcraft"),
}

_BIOME_ARCHITECTURES: dict[Biome, tuple[str, ...]] = {
    Biome.COASTAL: ("Canal-Arch & Red-Tile", "Limestone Sea-Terraces", "Gilded Harbor Pavilions"),
    Biome.PLAINS: ("Timber-Keep & Stone", "Terraced White-Marble", "Domed Citadel Courts"),
    Biome.FOREST: ("Living Canopy Spires", "Carved Heartwood Halls", "Moss-Arched Cloisters"),
    Biome.VOLCANIC: ("Obsidian Ziggurats", "Basalt Crucible Keeps", "Bronze-Brazier Bastions"),
    Biome.TUNDRA: ("Frost-Timber Longhalls", "Glacier-Stone Cairns", "Steep-Gabled Hearth-Keeps"),
    Biome.UNDERGROUND: ("Carved Basalt Vaults", "Pillared Cavern Citadels", "Runic Quarry Galleries"),
}

_LEGAL_SYSTEMS: tuple[str, ...] = (
    "Common Charter Law",
    "Guild Contract Law",
    "Oath-Duel Custom",
    "Elders' Consensus",
    "Theocratic Canon",
    "Imperial Edict",
    "Arcane Compact",
)

_MARRIAGE_CUSTOMS: tuple[str, ...] = (
    "Dynastic Alliance Unions",
    "Dowry & Guild Compact",
    "Matrilineal Hearth-Vows",
    "Trial-of-Valor Betrothal",
    "Star-Chosen Companionship",
    "Consensual Civic Pact",
)

_FUNERAL_TRADITIONS: dict[Biome, tuple[str, ...]] = {
    Biome.COASTAL: ("Sea-Burial Lanterns", "Tide-Barge Pyres", "Coral Ossuary Reefs"),
    Biome.PLAINS: ("Ancestral Barrow Crypts", "Sun-Field Stone Cairns", "Bell-Tower Mausoleums"),
    Biome.FOREST: ("Root-Weaving Interments", "Starlight Ash-Scattering", "Amber-Sap Shrines"),
    Biome.VOLCANIC: ("Sky-Pyre Cremation", "Caldera Ember-Rites", "Basalt Ash-Urns"),
    Biome.TUNDRA: ("Frost-Cairn Vigils", "Aurora Ice-Tombs", "Hearth-Fire Sending"),
    Biome.UNDERGROUND: ("Hall of Echoes Ossuary", "Gem-Sealed Sarcophagi", "Deep-Stone Memorials"),
}

_SOCIAL_VALUE_PAIRS: tuple[tuple[str, str], ...] = (
    ("Egalitarian", "Hierarchical"),
    ("Cosmopolitan", "Traditionalist"),
    ("Mercantile", "Martial"),
    ("Scholarly", "Mystic"),
    ("Hospitality", "Stoic"),
)

_CLASHING_VALUES: frozenset[tuple[str, str]] = frozenset(
    {pair for pair in _SOCIAL_VALUE_PAIRS} | {(b, a) for a, b in _SOCIAL_VALUE_PAIRS}
)

_CULTURAL_TRADITION_POOL: dict[Biome, tuple[str, ...]] = {
    Biome.COASTAL: ("Salt-Oath Hospitality", "Navigators' Star-Charts", "Free-Port Debating Halls", "Shipwright Guild-Marks"),
    Biome.PLAINS: ("Heraldic Banner-Weaving", "Open-Field Assemblies", "Bards' Chronicle Cycles", "Harvest Tithe-Sharing"),
    Biome.FOREST: ("Living-Wood Sculpture", "Silent-Step Hunting", "Moonlit Poetry Vigils", "Herb-Lore Apprenticeships"),
    Biome.VOLCANIC: ("Masterwork Smithing Trials", "Ember-Scar Coming-of-Age", "Cinder-Glass Blowing", "Honor-Duel Mediation"),
    Biome.TUNDRA: ("Long-Night Saga Chanting", "Hearth-Kin Adoption", "Wolf-Pelt Cloak Heraldry", "Ice-Carved Lineage Stones"),
    Biome.UNDERGROUND: ("Ancestral Stone-Carving", "Echo-Choir Resonance", "Guild-Ledger Oaths", "Mushroom-Wine Brewing"),
}

# Phase 6 (Step 6.1): 6 New Anthropological Culture Pillars (expanding 8 -> 11 total attributes)
_FAMILY_STRUCTURES: tuple[str, ...] = (
    "Nuclear Household",
    "Extended Clan-Kin",
    "Matrilineal Hearth-Line",
    "Guild-Adopted House",
    "Patrilineal Agnate",
    "Communal Grove-Kin",
)

_SOCIAL_HIERARCHIES: tuple[str, ...] = (
    "Meritocratic Guild-Tiers",
    "Feudal Estate Orders",
    "Council of Elders & Kin",
    "Caste of Arcane Scholars",
    "Warrior-Oath Band",
    "Egalitarian Commons",
)

_BIOME_CLOTHING: dict[Biome, tuple[str, ...]] = {
    Biome.COASTAL: ("Salt-Dyed Linen & Oilskin", "Indigo Silk Sash & Tunic", "Brocade Harbor Cloaks"),
    Biome.PLAINS: ("Woven Wool & Heraldic Tabard", "Embroidered Flax & Leather", "Dyed Homespun & Belt-Chains"),
    Biome.FOREST: ("Leaf-Woven Silk & Silver Clasps", "Moss-Dyed Hooded Mantles", "Bark-Cloth & Antler Brooches"),
    Biome.VOLCANIC: ("Ash-Weave Tunics & Bronze Torcs", "Cinder-Scale Leather & Copper", "Obsidian-Beaded Kilts"),
    Biome.TUNDRA: ("Layered Fur-Trimmed Parkas", "Wolf-Pelt Mantles & Bone Pins", "Felted Wool & Frost-Weave"),
    Biome.UNDERGROUND: ("Basalt-Dyed Heavy Linen & Brass", "Runic Aprons & Silver Clasps", "Fungal-Silk Robes & Iron Torcs"),
}

_BIOME_CUISINE: dict[Biome, tuple[str, ...]] = {
    Biome.COASTAL: ("Spiced Sea-Broths & Salted Kelp", "Charred Shellfish & Citrus-Wine", "Smoked Eel & Sea-Biscuit"),
    Biome.PLAINS: ("Hearth-Breads & Honeyed Roots", "Spit-Roasted Venison & Grain Ale", "Herb-Crusted Pies & Cider"),
    Biome.FOREST: ("Sylvan Berry-Reductions & Herb Tea", "Foraged Truffles & Acorn Flatbread", "Pine-Smoked Game & Mead"),
    Biome.VOLCANIC: ("Ash-Baked Peppers & Charred Meats", "Brimstone-Spiced Stews & Firewine", "Obsidian-Stone Flatbreads"),
    Biome.TUNDRA: ("Smoked Elk Jerky & Cloudberry Broth", "Blubber-Fried Bannock & Pine Tea", "Frost-Cured Fish & Marrow Stew"),
    Biome.UNDERGROUND: ("Bluecap Sporebread & Cave-Aged Cheese", "Mushroom-Wine Braises & Blindfish", "Mineral-Salted Root Cakes"),
}

_BIOME_ART: dict[Biome, tuple[str, ...]] = {
    Biome.COASTAL: ("Scrimshaw & Wave-Mosaic", "Mother-of-Pearl Inlay & Charts", "Painted Timber Figureheads"),
    Biome.PLAINS: ("Heraldic Tapestry & Fresco", "Illuminated Chronicles & Pottery", "Gilded Relief & Stained Glass"),
    Biome.FOREST: ("Living-Wood Filigree & Amber", "Leaf-Ink Calligraphy & Masks", "Woven Tapestry & Moon-Glass"),
    Biome.VOLCANIC: ("Obsidian Glassblowing & Bronze", "Etched Crucible Reliefs & Ash-Ink", "Molten-Gold Filigree"),
    Biome.TUNDRA: ("Bone-Carving & Aurora Weavings", "Runic Ice-Sculpture & Hide Painting", "Silver-Inlaid Totem Poles"),
    Biome.UNDERGROUND: ("Geometric Runic Bas-Relief", "Faceted Gem-Mosaic & Pewter", "Bioluminescent Crystal Murals"),
}

_BIOME_MUSIC: dict[Biome, tuple[str, ...]] = {
    Biome.COASTAL: ("Sea-Chantey Accordions & Hornpipes", "Shell-Horn Calls & Fiddle Reels", "Tide-Bell Polyphony"),
    Biome.PLAINS: ("Lute Ballads & Chivalric Choirs", "Bagpipe Marches & Harvest Fiddles", "Harp-Song Chronicles"),
    Biome.FOREST: ("Sylvan Harp & Wind-Flutes", "Canopy Chimes & Whisper-Choirs", "Willow-Pipe Pastoral Airs"),
    Biome.VOLCANIC: ("Anvil Percussion & War-Horns", "Deep Throat-Chanting & Bronze Gongs", "Ember-Drum Ritual Rhythms"),
    Biome.TUNDRA: ("Frame-Drum Sagas & Bone Flutes", "Long-Night Choral Overtones", "Horn-Calls & Bowed Lyres"),
    Biome.UNDERGROUND: ("Cavern Echo-Drums & Brass Horns", "Hammer-Cadence Work Chants", "Resonant Stone-Chime Hymns"),
}


def _pick_family_structure(s: Settlement, rng: random.Random, marriage: str, values: list[str]) -> str:
    if marriage == "Matrilineal Hearth-Vows":
        return "Matrilineal Hearth-Line"
    if marriage == "Dowry & Guild Compact" or "Mercantile" in values:
        return rng.choice(("Guild-Adopted House", "Nuclear Household"))
    if s.race in ("Elf",) or s.biome == Biome.FOREST:
        return rng.choice(("Communal Grove-Kin", "Matrilineal Hearth-Line"))
    if s.race in ("Dwarf", "Dragonborn", "Half-Orc") or "Martial" in values:
        return rng.choice(("Extended Clan-Kin", "Patrilineal Agnate"))
    return rng.choice(_FAMILY_STRUCTURES)


def _pick_social_hierarchy(s: Settlement, rng: random.Random, legal: str, values: list[str]) -> str:
    if legal == "Arcane Compact" or "Scholarly" in values:
        return "Caste of Arcane Scholars"
    if legal == "Guild Contract Law" or "Mercantile" in values:
        return "Meritocratic Guild-Tiers"
    if legal == "Oath-Duel Custom" or "Martial" in values:
        return "Warrior-Oath Band"
    if "Egalitarian" in values:
        return rng.choice(("Egalitarian Commons", "Council of Elders & Kin"))
    if "Hierarchical" in values:
        return rng.choice(("Feudal Estate Orders", "Caste of Arcane Scholars"))
    return rng.choice(_SOCIAL_HIERARCHIES)


def _pick_legal_system(s: Settlement, rng: random.Random, ethos: str, values: list[str]) -> str:
    if "academy" in s.buildings or s.has_academy or "Scholarly" in values:
        if rng.random() < 0.55:
            return "Arcane Compact"
    if "Mercantile" in values or "Maritime" in ethos or "Guild" in ethos:
        if rng.random() < 0.65:
            return "Guild Contract Law"
    if "Martial" in values or "Warrior" in ethos or "Forge" in ethos:
        if rng.random() < 0.60:
            return "Oath-Duel Custom"
    if "Egalitarian" in values:
        return rng.choice(("Common Charter Law", "Elders' Consensus"))
    if "Hierarchical" in values:
        return rng.choice(("Imperial Edict", "Theocratic Canon", "Common Charter Law"))
    return rng.choice(_LEGAL_SYSTEMS)


def _pick_marriage_custom(s: Settlement, rng: random.Random, legal_system: str, values: list[str]) -> str:
    if legal_system == "Guild Contract Law" or "Mercantile" in values:
        return rng.choice(("Dowry & Guild Compact", "Consensual Civic Pact"))
    if legal_system == "Oath-Duel Custom" or "Martial" in values:
        return rng.choice(("Trial-of-Valor Betrothal", "Dynastic Alliance Unions"))
    if "Egalitarian" in values or "Hospitality" in values:
        return rng.choice(("Consensual Civic Pact", "Matrilineal Hearth-Vows"))
    if "Mystic" in values or s.race == "Elf":
        return rng.choice(("Star-Chosen Companionship", "Matrilineal Hearth-Vows"))
    return rng.choice(_MARRIAGE_CUSTOMS)


def _generate_culture_name(s: Settlement, ethos: str, rng: random.Random, existing_names: set[str]) -> str:
    prefix_by_biome = {
        Biome.COASTAL: ("Thalassic", "Pelagic", "Saltborn", "Tide-Folk"),
        Biome.PLAINS: ("Valish", "Heartland", "Sunfield", "Crownland"),
        Biome.FOREST: ("Sylvanic", "Canopy", "Greenbough", "Briar-Folk"),
        Biome.VOLCANIC: ("Cinderborn", "Ashland", "Obsidian", "Ember-Folk"),
        Biome.TUNDRA: ("Boreal", "Frostborn", "Rime-Clan", "Aurora"),
        Biome.UNDERGROUND: ("Deep-Stone", "Cavernic", "Basalt-Kin", "Delveborn"),
    }
    stem = rng.choice(prefix_by_biome.get(s.biome, ("Freehold",)))
    # Derive regional adjective from settlement name so even two Human coastal towns get distinct identities!
    city_stem = s.name.split()[0][:6]
    candidates = [
        f"{city_stem} {stem}",
        f"{stem} {s.race}",
        f"{city_stem} {ethos.split()[0]}",
        f"Old {city_stem}",
    ]
    for cand in candidates:
        if cand not in existing_names:
            return cand
    return f"{city_stem}-{s.id} {stem}"


def create_culture_for_settlement(
    world: World,
    s: Settlement,
    rng: random.Random,
    parent_ids: list[str] | None = None,
    custom_name: str | None = None,
    foreign_race: str | None = None,
    parent_language: Language | None = None,
    divergence_cause: str | None = None,
) -> Culture:
    """Create a genuinely independent 11-pillar Culture with a living procedural Language."""
    cid = world.allocate_culture_id()
    existing_names = {c.name for c in world.cultures.values()}
    ethos = rng.choice(_BIOME_ETHOS.get(s.biome, ("Egalitarian Frontier",)))
    name = custom_name or _generate_culture_name(s, ethos, rng, existing_names)

    # Pick 3 non-contradictory social values
    chosen_pairs = rng.sample(_SOCIAL_VALUE_PAIRS, 3)
    values = [rng.choice(pair) for pair in chosen_pairs]

    lang_family = parent_language.family_name if parent_language is not None else _RACE_LANGUAGE_FAMILIES.get(s.race, "Commonic")
    dialect = rng.choice(_BIOME_LANGUAGE_DIALECTS.get(s.biome, ("Heartland Speech",)))
    native_lang = f"{s.name.split()[0][:5]}ish {dialect}" if rng.random() < 0.45 else f"{s.race} {dialect}"
    lang_obj = create_language_for_culture(
        world,
        lang_family,
        native_lang,
        rng,
        parent_language=parent_language,
    )

    legal = _pick_legal_system(s, rng, ethos, values)
    arch = rng.choice(_BIOME_ARCHITECTURES.get(s.biome, ("Timber-Keep & Stone",)))
    marriage = _pick_marriage_custom(s, rng, legal, values)
    funeral = rng.choice(_FUNERAL_TRADITIONS.get(s.biome, ("Ancestral Barrow Crypts",)))
    trads = list(rng.sample(_CULTURAL_TRADITION_POOL.get(s.biome, ("Open-Field Assemblies", "Bards' Chronicle Cycles")), 2))
    family_struct = _pick_family_structure(s, rng, marriage, values)
    hierarchy = _pick_social_hierarchy(s, rng, legal, values)
    clothing = rng.choice(_BIOME_CLOTHING.get(s.biome, ("Woven Wool & Heraldic Tabard",)))
    cuisine = rng.choice(_BIOME_CUISINE.get(s.biome, ("Hearth-Breads & Honeyed Roots",)))
    art = rng.choice(_BIOME_ART.get(s.biome, ("Heraldic Tapestry & Fresco",)))
    music = rng.choice(_BIOME_MUSIC.get(s.biome, ("Lute Ballads & Chivalric Choirs",)))

    culture = Culture(
        id=cid,
        name=name,
        ethos=ethos,
        native_language=native_lang,
        language_family=lang_family,
        origin_race=s.race,
        founded_year=world.year,
        parent_culture_ids=list(parent_ids or []),
        social_values=values,
        legal_system=legal,
        architecture_style=arch,
        marriage_custom=marriage,
        funeral_tradition=funeral,
        cultural_traditions=trads,
        language_id=lang_obj.id,
        family_structure=family_struct,
        clothing_style=clothing,
        cuisine_style=cuisine,
        art_style=art,
        music_style=music,
        social_hierarchy=hierarchy,
        divergence_cause=divergence_cause,
        is_hybrid=bool(foreign_race),
        history=[
            f"Y{world.year}: Emerged in {s.name} ({s.biome.value}, {s.race}) speaking {native_lang} ({lang_obj.id}) under {legal}."
        ],
    )
    world.cultures[cid] = culture
    s.culture_id = cid
    s.architecture_style = culture.architecture_style
    s.cultural_drift_years = 0
    s.hybrid_exposure_years = 0
    return culture


def initialize_cultures(world: World, rng: random.Random) -> None:
    """Seed each Year-0 starting settlement with its own independent 11-pillar Culture & living Language."""
    world.cultures.clear()
    world.languages.clear()
    for s in sorted(world.settlements.values(), key=lambda st: st.id):
        create_culture_for_settlement(world, s, rng)


def ensure_settlement_culture(world: World, s: Settlement, rng: random.Random) -> Culture:
    """Guarantee a living settlement has a valid Culture (inheriting capital/nearest kin or founding one)."""
    if s.culture_id and s.culture_id in world.cultures:
        return world.cultures[s.culture_id]
    # Inherit from same-faction capital if same race, else create a new independent culture
    fac = world.factions.get(s.faction_id)
    if fac is not None:
        cap = world.settlements.get(fac.capital_settlement_id)
        if cap and cap.id != s.id and cap.culture_id and cap.race == s.race and cap.culture_id in world.cultures:
            s.culture_id = cap.culture_id
            s.architecture_style = world.cultures[cap.culture_id].architecture_style
            return world.cultures[cap.culture_id]
    return create_culture_for_settlement(world, s, rng)


def _hybridize_settlement_culture(
    world: World,
    s: Settlement,
    base: Culture,
    foreign_race: str,
    rng: random.Random,
    emit: EmitFn,
    *,
    partner_culture: Culture | None = None,
    channel: str = "migration",
) -> Culture:
    """Step 6.5: Synthesize a new 11-pillar Hybrid Culture & phonological Creole Language from two interacting cultures."""
    foreign_cul = partner_culture
    if foreign_cul is None:
        foreign_cul = next(
            (c for c in sorted(world.cultures.values(), key=lambda x: x.id) if c.origin_race == foreign_race and c.id != base.id),
            None,
        )
    existing_names = {c.name for c in world.cultures.values()}
    root_stem = base.name.split()[0].split("-")[0]
    partner_label = (
        foreign_cul.name.split()[0].split("-")[0]
        if (foreign_cul is not None and foreign_cul.origin_race == s.race)
        else foreign_race
    )
    hybrid_name = f"{root_stem}-{partner_label} Syncretic"
    if hybrid_name in existing_names:
        hybrid_name = f"New {s.name.split()[0]}-{partner_label}"
    if hybrid_name in existing_names:
        hybrid_name = f"{s.name.split()[0]} {partner_label}-Kin"
    if hybrid_name in existing_names:
        hybrid_name = f"{root_stem}-{partner_label} ({world.year})"

    cid = world.allocate_culture_id()
    parent_ids = [base.id] + ([foreign_cul.id] if foreign_cul else [])

    # Blend language, values, architecture, marriage, funeral, clothing, cuisine, art, music, family & hierarchy!
    lang_root = base.native_language.split()[0].split("-")[0]
    creole_lang_name = f"{lang_root}-{partner_label} Creole"
    base_lang = world.languages.get(base.language_id) if base.language_id else None
    if not isinstance(base_lang, Language):
        base_lang = create_language_for_culture(world, base.language_family, base.native_language, rng)
        base.language_id = base_lang.id
    sec_lang = world.languages.get(foreign_cul.language_id) if (foreign_cul and foreign_cul.language_id) else None
    creole_obj = create_creole_language(
        world,
        base_lang,
        sec_lang if isinstance(sec_lang, Language) else None,
        creole_lang_name,
        rng,
        secondary_family_name=(foreign_cul.language_family if foreign_cul else _RACE_LANGUAGE_FAMILIES.get(foreign_race, "Commonic")),
    )

    merged_values = list(dict.fromkeys(["Cosmopolitan"] + base.social_values[:1] + (foreign_cul.social_values[:1] if foreign_cul else ["Hospitality"])))[:3]
    legal = foreign_cul.legal_system if (foreign_cul and rng.random() < 0.45) else base.legal_system
    arch = (
        f"{base.architecture_style.split('&')[0].strip()} & {foreign_cul.architecture_style.split()[-1]}"
        if foreign_cul
        else f"Syncretic {base.architecture_style}"
    )
    marriage = foreign_cul.marriage_custom if (foreign_cul and rng.random() < 0.50) else "Consensual Civic Pact"
    funeral = foreign_cul.funeral_tradition if (foreign_cul and rng.random() < 0.45) else base.funeral_tradition
    family_struct = foreign_cul.family_structure if (foreign_cul and rng.random() < 0.50) else base.family_structure
    hierarchy = foreign_cul.social_hierarchy if (foreign_cul and rng.random() < 0.45) else base.social_hierarchy
    clothing = (
        f"{base.clothing_style.split('&')[0].strip()} & {foreign_cul.clothing_style.split('&')[-1].strip()}"
        if foreign_cul
        else f"Syncretic {base.clothing_style}"
    )
    cuisine = (
        f"{base.cuisine_style.split('&')[0].strip()} & {foreign_cul.cuisine_style.split('&')[-1].strip()}"
        if foreign_cul
        else f"Spiced {base.cuisine_style}"
    )
    art = foreign_cul.art_style if (foreign_cul and rng.random() < 0.50) else base.art_style
    music = foreign_cul.music_style if (foreign_cul and rng.random() < 0.50) else base.music_style
    trads = list(
        dict.fromkeys(
            base.cultural_traditions[:1]
            + (foreign_cul.cultural_traditions[:1] if foreign_cul else [])
            + [f"{s.race}-{partner_label} Syncretic Craft"]
        )
    )[:3]

    partner_desc = foreign_cul.name if foreign_cul else f"{foreign_race} diaspora"
    hybrid = Culture(
        id=cid,
        name=hybrid_name,
        ethos="Cosmopolitan Syncretic",
        native_language=creole_lang_name,
        language_family="Syncretic-Creole",
        origin_race=s.race,
        founded_year=world.year,
        parent_culture_ids=parent_ids,
        social_values=merged_values,
        legal_system=legal,
        architecture_style=arch,
        marriage_custom=marriage,
        funeral_tradition=funeral,
        cultural_traditions=trads,
        language_id=creole_obj.id,
        family_structure=family_struct,
        clothing_style=clothing,
        cuisine_style=cuisine,
        art_style=art,
        music_style=music,
        social_hierarchy=hierarchy,
        is_hybrid=True,
        history=[
            f"Y{world.year}: Synthesized in {s.name} via sustained {channel} coexistence "
            f"(blending {base.name} with {partner_desc}; Creole {creole_lang_name})."
        ],
    )
    world.cultures[cid] = hybrid
    s.culture_id = cid
    s.architecture_style = hybrid.architecture_style
    s.hybrid_exposure_years = 0
    s.cultural_drift_years = 0

    emit(
        "CULTURE_HYBRIDIZED",
        8,
        f"CULTURAL HYBRIDIZATION: Sustained {channel} contact in {s.name} fused {base.name} and "
        f"{partner_desc} into '{hybrid.name}' (Creole: {creole_lang_name}; Law: {legal}; "
        f"Cuisine: {cuisine}; Music: {music})!",
        [s.ruler_id] if s.ruler_id else [],
        s.id,
    )
    return hybrid


def compute_divergence_pressures(
    world: World,
    s: Settlement,
    cul: Culture,
    sister_cities: list[Settlement],
) -> dict[str, float]:
    """
    Step 6.4: Score all 6 Cultural Divergence drivers for settlement s relative to sister cities of cul:
      1. Geographic Isolation (distance >= 18 or distinct biome)
      2. Political Separation (different Faction from primary faction of cul)
      3. Migration (diaspora/cultural diversity or recent migration inflow)
      4. Religious Differences (distinct dominant faith, schism sect, or cult)
      5. War (active war or high diplomatic grudge between same-culture factions)
      6. Trade (active cross-cultural trade routes exposing s to foreign customs)
    """
    others = [o for o in sister_cities if o.id != s.id]
    pressures: dict[str, float] = {
        "Geographic Isolation": 0.0,
        "Political Separation": 0.0,
        "Migration": 0.0,
        "Religious Differences": 0.0,
        "War": 0.0,
        "Trade": 0.0,
    }
    if not others:
        return pressures

    # 1. Geographic Isolation
    routes = [travel(world, s.x, s.y, o.x, o.y) for o in others]
    reachable = [r.cost for r in routes if r is not None]
    # Unreachable sister cities (no sea lane) are maximally isolated; overseas ones pay the sea-lane cost.
    min_dist = min(reachable) if reachable else 60.0
    if routes and all(r is None or r.overseas for r in routes):
        min_dist = max(min_dist, 30.0)
    same_biome = any(o.biome == s.biome for o in others)
    if min_dist >= 18.0:
        pressures["Geographic Isolation"] += min(1.0, (min_dist - 12.0) / 24.0)
    if not same_biome:
        pressures["Geographic Isolation"] = min(1.0, pressures["Geographic Isolation"] + 0.55)

    # 2. Political Separation
    fac_counts: dict[int, int] = {}
    for o in others:
        fac_counts[o.faction_id] = fac_counts.get(o.faction_id, 0) + 1
    primary_fid = max(sorted(fac_counts.keys()), key=lambda fid: fac_counts[fid])
    if s.faction_id != primary_fid:
        pressures["Political Separation"] = 0.75

    # 3. Migration
    if s.cultural_diversity >= 0.12 or s.diaspora or (world.year - s.last_migration_year) <= 60:
        pressures["Migration"] = min(1.0, 0.35 + s.cultural_diversity * 1.4)

    # 4. Religious Differences
    faith_counts: dict[str, int] = {}
    for o in others:
        if o.dominant_faith_id:
            faith_counts[o.dominant_faith_id] = faith_counts.get(o.dominant_faith_id, 0) + 1
    primary_faith = max(sorted(faith_counts.keys()), key=lambda k: faith_counts[k]) if faith_counts else None
    if s.is_apocalyptic_cult:
        pressures["Religious Differences"] = 0.95
    elif primary_faith and s.dominant_faith_id and s.dominant_faith_id != primary_faith:
        pressures["Religious Differences"] = 0.80
    elif s.faith_sect is not None:
        pressures["Religious Differences"] = 0.50

    # 5. War (active war or deep grudge against a sister city's faction)
    for o in others:
        if o.faction_id == s.faction_id:
            continue
        key = (min(s.faction_id, o.faction_id), max(s.faction_id, o.faction_id))
        rel = world.diplomacy.get(key)
        if rel is not None:
            if rel.status == DiplomacyStatus.AT_WAR:
                pressures["War"] = 1.0
                break
            if rel.grudge >= 25.0:
                pressures["War"] = max(pressures["War"], min(0.85, rel.grudge / 60.0))

    # 6. Trade (active cross-cultural trade routes)
    foreign_trade_cnt = 0
    for tr in world.trade_routes.values():
        if tr.status != "ACTIVE":
            continue
        partner_id = None
        if tr.exporter_settlement_id == s.id:
            partner_id = tr.importer_settlement_id
        elif tr.importer_settlement_id == s.id:
            partner_id = tr.exporter_settlement_id
        if partner_id is not None:
            partner = world.settlements.get(partner_id)
            if partner and partner.alive and partner.culture_id and partner.culture_id != cul.id:
                foreign_trade_cnt += 1
    if foreign_trade_cnt > 0:
        pressures["Trade"] = min(1.0, 0.35 + foreign_trade_cnt * 0.25)

    return {k: round(v, 3) for k, v in pressures.items()}


def _diverge_settlement_culture(
    world: World,
    s: Settlement,
    base: Culture,
    rng: random.Random,
    emit: EmitFn,
    *,
    divergence_cause: str = "Geographic Isolation",
) -> Culture:
    """Step 6.4: Split a drifting regional city into an independent branch Culture & daughter Language."""
    base_lang = world.languages.get(base.language_id) if base.language_id else None
    parent_lang_obj = base_lang if isinstance(base_lang, Language) else None
    new_cul = create_culture_for_settlement(
        world,
        s,
        rng,
        parent_ids=[base.id],
        parent_language=parent_lang_obj,
        divergence_cause=divergence_cause,
    )
    new_cul.language_family = base.language_family
    # Tailor legal/hierarchy shift to the historical divergence cause
    if divergence_cause == "Religious Differences":
        new_cul.legal_system = "Theocratic Canon"
    elif divergence_cause == "Trade":
        new_cul.legal_system = "Guild Contract Law"
        new_cul.social_hierarchy = "Meritocratic Guild-Tiers"
    elif divergence_cause == "War":
        new_cul.legal_system = "Oath-Duel Custom"
        new_cul.social_hierarchy = "Warrior-Oath Band"
    new_cul.history = [
        f"Y{world.year}: Diverged from {base.name} in {s.name} ({s.biome.value}) due to {divergence_cause}, "
        f"forging {new_cul.native_language} ({new_cul.language_id}) and {new_cul.legal_system}."
    ]
    emit(
        "CULTURE_DIVERGED",
        7,
        f"CULTURAL DIVERGENCE: Driven by {divergence_cause}, {s.name} split '{new_cul.name}' from {base.name} "
        f"(Language: {new_cul.native_language}; Hierarchy: {new_cul.social_hierarchy}; Law: {new_cul.legal_system}).",
        [s.ruler_id] if s.ruler_id else [],
        s.id,
    )
    return new_cul


def _reform_culture_shift(
    world: World,
    s: Settlement,
    cul: Culture,
    rng: random.Random,
    emit: EmitFn,
) -> bool:
    """Evolve a living culture's Legal System, Social Values, or Customs in response to city institutions."""
    new_legal = cul.legal_system
    if ("academy" in s.buildings or s.has_academy) and cul.legal_system != "Arcane Compact" and rng.random() < 0.45:
        new_legal = "Arcane Compact"
    elif "market" in s.buildings and cul.legal_system != "Guild Contract Law" and rng.random() < 0.45:
        new_legal = "Guild Contract Law"
    elif "temple" in s.buildings and s.faith_devotion >= 0.78 and cul.legal_system != "Theocratic Canon" and rng.random() < 0.35:
        new_legal = "Theocratic Canon"
    else:
        alts = [ls for ls in _LEGAL_SYSTEMS if ls != cul.legal_system]
        new_legal = rng.choice(alts)

    old_legal = cul.legal_system
    cul.legal_system = new_legal
    cul.shifts_count += 1
    cul.history.append(f"Y{world.year}: Reformed law in {s.name} from {old_legal} to {new_legal}.")
    if len(cul.history) > 10:
        cul.history = cul.history[-10:]
    emit(
        "CULTURE_SHIFTED",
        6,
        f"CULTURAL REFORM: Influenced by the institutions of {s.name}, {cul.name} culture transitioned "
        f"from {old_legal} to {new_legal}.",
        [s.ruler_id] if s.ruler_id else [],
        s.id,
    )
    return True


def update_cultures_5y(
    world: World,
    rng: random.Random,
    emit: EmitFn,
) -> None:
    """Every 5 years: track multi-channel hybridization, 6-driver divergence, language evolution, reforms & extinctions."""
    if world.year % 5 != 0:
        return
    living = sorted(world.living_settlements(), key=lambda s: s.id)
    if not living:
        return

    # 1. Ensure all living settlements have a Culture and index cities per culture
    cities_by_cul: dict[str, list[Settlement]] = {}
    for s in living:
        c = ensure_settlement_culture(world, s, rng)
        cities_by_cul.setdefault(c.id, []).append(s)

    # 2. Mark extinct cultures cleanly
    for cid, cul in world.cultures.items():
        if not cities_by_cul.get(cid) and cul.extinct_year is None:
            cul.extinct_year = world.year
        elif cities_by_cul.get(cid) and cul.extinct_year is not None:
            cul.extinct_year = None

    # Pre-index active cross-cultural trade partner per settlement for O(1) lookup
    trade_partner_cul: dict[int, Culture] = {}
    for tr in world.trade_routes.values():
        if tr.status != "ACTIVE":
            continue
        sa = world.settlements.get(tr.exporter_settlement_id)
        sb = world.settlements.get(tr.importer_settlement_id)
        if not (sa and sb and sa.alive and sb.alive and sa.culture_id and sb.culture_id):
            continue
        if sa.culture_id != sb.culture_id:
            if sa.id not in trade_partner_cul and sb.culture_id in world.cultures:
                trade_partner_cul[sa.id] = world.cultures[sb.culture_id]
            if sb.id not in trade_partner_cul and sa.culture_id in world.cultures:
                trade_partner_cul[sb.id] = world.cultures[sa.culture_id]

    # 3. Accumulate multi-channel Hybridization & 6-driver Divergence clocks
    hybrid_candidates: list[tuple[Settlement, Culture, str, Culture | None, str]] = []
    diverge_candidates: list[tuple[Settlement, Culture, str]] = []

    for s in living:
        cul = world.cultures[s.culture_id]  # type: ignore[index]
        partner_cul: Culture | None = None
        foreign_race: str | None = None
        channel = "migration"

        # Channel A: Multi-race migration / diaspora
        if s.diaspora and s.cultural_diversity >= 0.22:
            foreign_race = max(s.diaspora.items(), key=lambda kv: (kv[1], kv[0]))[0]
            channel = "migration"
        # Channel B: Multi-culture political union (different culture from faction capital)
        else:
            fac = world.factions.get(s.faction_id)
            cap = world.settlements.get(fac.capital_settlement_id) if fac else None
            if cap and cap.alive and cap.id != s.id and cap.culture_id and cap.culture_id != cul.id and cap.culture_id in world.cultures:
                partner_cul = world.cultures[cap.culture_id]
                foreign_race = partner_cul.origin_race
                channel = "political union"
            # Channel C: Sustained cross-cultural trade route
            elif s.id in trade_partner_cul:
                partner_cul = trade_partner_cul[s.id]
                foreign_race = partner_cul.origin_race
                channel = "trade"

        if foreign_race is not None:
            p_tag = partner_cul.name.split()[0].split("-")[0] if (partner_cul and partner_cul.origin_race == s.race) else foreign_race
            already_blended = cul.is_hybrid and (p_tag in cul.name or p_tag in cul.native_language)
            if not already_blended:
                s.hybrid_exposure_years += 5 if channel == "migration" else 4
                if s.hybrid_exposure_years >= 420 and len(world.cultures) < 120:
                    hybrid_candidates.append((s, cul, foreign_race, partner_cul, channel))
        else:
            s.hybrid_exposure_years = max(0, s.hybrid_exposure_years - 2)

        # 6-Driver Cultural Divergence (Step 6.4)
        sisters = cities_by_cul.get(cul.id, [])
        if len(sisters) >= 2:
            pressures = compute_divergence_pressures(world, s, cul, sisters)
            top_cause = max(sorted(pressures.keys()), key=lambda k: pressures[k])
            top_val = pressures[top_cause]
            drift_gain = 5 + int(round(sum(pressures.values()) * 4.0))
            s.cultural_drift_years += drift_gain
            if s.cultural_drift_years >= 300 and len(world.cultures) < 120:
                diverge_candidates.append((s, cul, top_cause if top_val > 0.0 else "Geographic Isolation"))

    # Fire at most 1 Hybridization or Divergence per 5y tick so cultural history stays crisp & meaningful
    if hybrid_candidates and rng.random() < 0.22:
        s, cul, f_race, p_cul, ch = rng.choice(hybrid_candidates)
        _hybridize_settlement_culture(world, s, cul, f_race, rng, emit, partner_culture=p_cul, channel=ch)
    elif diverge_candidates and rng.random() < 0.22:
        s, cul, cause = rng.choice(diverge_candidates)
        _diverge_settlement_culture(world, s, cul, rng, emit, divergence_cause=cause)
    elif rng.random() < 0.06:
        # Rare institutional Cultural Shift / Reform
        reformer = rng.choice(living)
        cul = world.cultures[reformer.culture_id]  # type: ignore[index]
        _reform_culture_shift(world, reformer, cul, rng, emit)

    # 4. Step 6.6: Diachronic Language Evolution (sound shifts & loanword borrowing)
    update_languages_5y(world, rng, emit)


# ------------------------------------------------------------------
# Deep Systemic Coupling Helpers (O(1) Diplomacy, Bonuses & Funerals)
# ------------------------------------------------------------------
def get_faction_culture(world: World, faction_id: int) -> Culture | None:
    fac = world.factions.get(faction_id)
    if fac is None:
        return None
    cap = world.settlements.get(fac.capital_settlement_id)
    if cap and cap.culture_id:
        return world.cultures.get(cap.culture_id)
    return None


def get_culture_diplomacy_offset(world: World, fid_a: int, fid_b: int) -> float:
    """Shared culture (+12), shared language/parentage (+6), or clashing Social Values (-10)."""
    if not world.cultures:
        return 0.0
    ca = get_faction_culture(world, fid_a)
    cb = get_faction_culture(world, fid_b)
    if ca is None or cb is None:
        return 0.0
    if ca.id == cb.id:
        return 12.0

    offset = 0.0
    la = world.languages.get(ca.language_id) if ca.language_id else None
    lb = world.languages.get(cb.language_id) if cb.language_id else None
    same_family_or_kin = (
        ca.language_family == cb.language_family
        or ca.id in cb.parent_culture_ids
        or cb.id in ca.parent_culture_ids
    )
    if isinstance(la, Language) and isinstance(lb, Language) and same_family_or_kin:
        mi = compute_mutual_intelligibility(la, lb)
        offset += round(mi * 8.0, 2)
    elif same_family_or_kin:
        offset += 6.0

    va = set(ca.social_values)
    vb = set(cb.social_values)
    if "Cosmopolitan" in va or "Cosmopolitan" in vb:
        offset += 4.0
    clashes = sum(1 for a in va for b in vb if (a, b) in _CLASHING_VALUES)
    if clashes > 0:
        offset -= min(12.0, clashes * 5.0)
    return round(clamp(offset, -14.0, 14.0), 2)


def get_settlement_culture_modifiers(world: World, s: Settlement) -> dict[str, float]:
    """Derive concrete mechanical modifiers from a settlement's Legal System & Social Values."""
    out = {
        "research_bonus": 0.0,
        "food_bonus": 0.0,
        "military_bonus": 0.0,
        "unrest_relief": 0.0,
        "marriage_prestige": 0.0,
    }
    if not s.alive or not s.culture_id:
        return out
    cul = world.cultures.get(s.culture_id)
    if cul is None:
        return out

    if cul.legal_system == "Arcane Compact":
        out["research_bonus"] += 0.14
    elif cul.legal_system == "Guild Contract Law":
        out["food_bonus"] += 0.08
    elif cul.legal_system == "Oath-Duel Custom":
        out["military_bonus"] += 0.12
    elif cul.legal_system == "Elders' Consensus":
        out["unrest_relief"] += 2.0
    elif cul.legal_system == "Common Charter Law":
        out["unrest_relief"] += 1.0
        out["food_bonus"] += 0.04
    elif cul.legal_system == "Imperial Edict":
        out["military_bonus"] += 0.07

    vals = set(cul.social_values)
    if "Scholarly" in vals:
        out["research_bonus"] += 0.08
    if "Martial" in vals:
        out["military_bonus"] += 0.08
    if "Mercantile" in vals:
        out["food_bonus"] += 0.06
    if "Egalitarian" in vals or "Hospitality" in vals:
        out["unrest_relief"] += 1.0

    if cul.marriage_custom in ("Dynastic Alliance Unions", "Dowry & Guild Compact"):
        out["marriage_prestige"] += 8.0

    # Phase 6 (Step 6.1): Lightweight O(1) modifiers from social_hierarchy & family_structure
    if cul.social_hierarchy == "Egalitarian Commons":
        out["unrest_relief"] += 1.0
    elif cul.social_hierarchy == "Warrior-Oath Band":
        out["military_bonus"] += 0.05
    elif cul.social_hierarchy == "Meritocratic Guild-Tiers":
        out["food_bonus"] += 0.04
    elif cul.social_hierarchy == "Caste of Arcane Scholars":
        out["research_bonus"] += 0.05
    if cul.family_structure in ("Extended Clan-Kin", "Guild-Adopted House"):
        out["marriage_prestige"] += 4.0
    return out


def celebrate_royal_funeral(
    world: World,
    s: Settlement,
    deceased: Character,
    emit: EmitFn,
) -> None:
    """Low-impact slice-of-life Royal Funeral ceremony honoring a city's Funeral Tradition."""
    if not s.alive or s.urban_tier not in ("Town", "City") or not s.culture_id:
        return
    cul = world.cultures.get(s.culture_id)
    if cul is None:
        return
    if (world.year - s.last_festival_year) < 12:
        return

    s.last_festival_name = f"{cul.funeral_tradition} for {deceased.name}"
    s.last_festival_year = world.year
    emit(
        "ROYAL_FUNERAL",
        3,
        f"ROYAL FUNERAL: Citizens of {s.name} ({cul.name}) clad in {cul.clothing_style} honored the late "
        f"{deceased.name} of House {deceased.house} with {cul.funeral_tradition}, accompanied by "
        f"{cul.music_style} and hymns in {cul.native_language}.",
        [deceased.id],
        s.id,
    )
