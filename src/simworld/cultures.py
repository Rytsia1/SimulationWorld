"""True Cultural Identity: Independent 8-Pillar Cultures, Divergence, Multi-Century Hybridization & Systemic Coupling."""

from __future__ import annotations

import random
from typing import Callable

from simworld.models import Biome, Character, Culture, Settlement, World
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
) -> Culture:
    """Create a genuinely independent 8-pillar Culture shaped by biome, race, and founding ethos."""
    cid = world.allocate_culture_id()
    existing_names = {c.name for c in world.cultures.values()}
    ethos = rng.choice(_BIOME_ETHOS.get(s.biome, ("Egalitarian Frontier",)))
    name = custom_name or _generate_culture_name(s, ethos, rng, existing_names)

    # Pick 3 non-contradictory social values
    chosen_pairs = rng.sample(_SOCIAL_VALUE_PAIRS, 3)
    values = [rng.choice(pair) for pair in chosen_pairs]

    lang_family = _RACE_LANGUAGE_FAMILIES.get(s.race, "Commonic")
    dialect = rng.choice(_BIOME_LANGUAGE_DIALECTS.get(s.biome, ("Heartland Speech",)))
    native_lang = f"{s.name.split()[0][:5]}ish {dialect}" if rng.random() < 0.45 else f"{s.race} {dialect}"

    legal = _pick_legal_system(s, rng, ethos, values)
    arch = rng.choice(_BIOME_ARCHITECTURES.get(s.biome, ("Timber-Keep & Stone",)))
    marriage = _pick_marriage_custom(s, rng, legal, values)
    funeral = rng.choice(_FUNERAL_TRADITIONS.get(s.biome, ("Ancestral Barrow Crypts",)))
    trads = list(rng.sample(_CULTURAL_TRADITION_POOL.get(s.biome, ("Open-Field Assemblies", "Bards' Chronicle Cycles")), 2))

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
        is_hybrid=bool(foreign_race),
        history=[
            f"Y{world.year}: Emerged in {s.name} ({s.biome.value}, {s.race}) speaking {native_lang} under {legal}."
        ],
    )
    world.cultures[cid] = culture
    s.culture_id = cid
    s.architecture_style = culture.architecture_style
    s.cultural_drift_years = 0
    s.hybrid_exposure_years = 0
    return culture


def initialize_cultures(world: World, rng: random.Random) -> None:
    """Seed each Year-0 starting settlement with its own independent 8-pillar Culture."""
    world.cultures.clear()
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
) -> Culture:
    """After centuries of sustained multi-race migration & diaspora, synthesize a new Hybrid Culture & Creole Language!"""
    # Find an existing culture of foreign_race if one exists in the world to cross-pollinate from
    foreign_cul = next(
        (c for c in world.cultures.values() if c.origin_race == foreign_race and c.id != base.id),
        None,
    )
    existing_names = {c.name for c in world.cultures.values()}
    root_stem = base.name.split()[0].split("-")[0]
    hybrid_name = f"{root_stem}-{foreign_race} Syncretic"
    if hybrid_name in existing_names:
        hybrid_name = f"New {s.name.split()[0]}-{foreign_race}"
    if hybrid_name in existing_names:
        hybrid_name = f"{s.name.split()[0]} {foreign_race}-Kin"
    if hybrid_name in existing_names:
        hybrid_name = f"{root_stem}-{foreign_race} ({world.year})"

    cid = world.allocate_culture_id()
    parent_ids = [base.id] + ([foreign_cul.id] if foreign_cul else [])

    # Blend language, values, architecture, marriage, funeral & traditions!
    lang_root = base.native_language.split()[0].split("-")[0]
    creole_lang = f"{lang_root}-{foreign_race} Creole"
    merged_values = list(dict.fromkeys(["Cosmopolitan"] + base.social_values[:1] + (foreign_cul.social_values[:1] if foreign_cul else ["Hospitality"])))[:3]
    legal = foreign_cul.legal_system if (foreign_cul and rng.random() < 0.45) else base.legal_system
    arch = (
        f"{base.architecture_style.split('&')[0].strip()} & {foreign_cul.architecture_style.split()[-1]}"
        if foreign_cul
        else f"Syncretic {base.architecture_style}"
    )
    marriage = foreign_cul.marriage_custom if (foreign_cul and rng.random() < 0.50) else "Consensual Civic Pact"
    funeral = foreign_cul.funeral_tradition if (foreign_cul and rng.random() < 0.45) else base.funeral_tradition
    trads = list(
        dict.fromkeys(
            base.cultural_traditions[:1]
            + (foreign_cul.cultural_traditions[:1] if foreign_cul else [])
            + [f"{s.race}-{foreign_race} Syncretic Craft"]
        )
    )[:3]

    hybrid = Culture(
        id=cid,
        name=hybrid_name,
        ethos="Cosmopolitan Syncretic",
        native_language=creole_lang,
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
        is_hybrid=True,
        history=[
            f"Y{world.year}: Synthesized in {s.name} after centuries of {s.race} & {foreign_race} coexistence "
            f"(blending {base.name} with {foreign_cul.name if foreign_cul else foreign_race + ' diaspora'})."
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
        f"CULTURAL HYBRIDIZATION: After centuries of multi-race migration in {s.name}, {base.name} and "
        f"{foreign_race} diaspora fused into the new '{hybrid.name}' culture (Language: {creole_lang}; "
        f"Law: {legal}; Architecture: {arch})!",
        [s.ruler_id] if s.ruler_id else [],
        s.id,
    )
    return hybrid


def _diverge_settlement_culture(
    world: World,
    s: Settlement,
    base: Culture,
    rng: random.Random,
    emit: EmitFn,
) -> Culture:
    """Split a long-drifting or distinct regional city into an independent branch Culture."""
    new_cul = create_culture_for_settlement(world, s, rng, parent_ids=[base.id])
    # Retain linguistic kinship with parent culture while diverging laws/customs
    new_cul.language_family = base.language_family
    new_cul.history = [
        f"Y{world.year}: Diverged from {base.name} in {s.name} ({s.biome.value}), forging {new_cul.native_language} "
        f"and {new_cul.legal_system}."
    ]
    emit(
        "CULTURE_DIVERGED",
        7,
        f"CULTURAL DIVERGENCE: Centuries of regional evolution in {s.name} split '{new_cul.name}' from {base.name} "
        f"(Language: {new_cul.native_language}; Values: {', '.join(new_cul.social_values)}; Law: {new_cul.legal_system}).",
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
    """Every 5 years: track multi-century diaspora hybridization, regional divergence, reforms & extinctions."""
    if world.year % 5 != 0:
        return
    living = sorted(world.living_settlements(), key=lambda s: s.id)
    if not living:
        return

    # 1. Ensure all living settlements have a Culture and count living cities per culture
    cities_per_cul: dict[str, int] = {}
    for s in living:
        c = ensure_settlement_culture(world, s, rng)
        cities_per_cul[c.id] = cities_per_cul.get(c.id, 0) + 1

    # 2. Mark extinct cultures cleanly
    for cid, cul in world.cultures.items():
        if cities_per_cul.get(cid, 0) == 0 and cul.extinct_year is None:
            cul.extinct_year = world.year
        elif cities_per_cul.get(cid, 0) > 0 and cul.extinct_year is not None:
            cul.extinct_year = None

    # 3. Accumulate multi-century Hybridization & Divergence clocks
    hybrid_candidates: list[tuple[Settlement, Culture, str]] = []
    diverge_candidates: list[tuple[Settlement, Culture]] = []

    for s in living:
        cul = world.cultures[s.culture_id]  # type: ignore[index]
        # Sustained multi-race diaspora builds toward Cultural Hybridization (~450-500y of migration!)
        if s.diaspora and s.cultural_diversity >= 0.22:
            top_foreign_race = max(s.diaspora.items(), key=lambda kv: (kv[1], kv[0]))[0]
            # Avoid re-hybridizing the exact same race pair repeatedly into the same culture
            already_blended = cul.is_hybrid and (top_foreign_race in cul.name or top_foreign_race in cul.native_language)
            if not already_blended:
                s.hybrid_exposure_years += 5
                if s.hybrid_exposure_years >= 420 and len(world.cultures) < 120:
                    hybrid_candidates.append((s, cul, top_foreign_race))
        else:
            s.hybrid_exposure_years = max(0, s.hybrid_exposure_years - 2)

        # Shared-culture cities in distinct realms/biomes accumulate Cultural Drift toward Divergence
        if cities_per_cul.get(cul.id, 0) >= 2:
            s.cultural_drift_years += 5
            if s.cultural_drift_years >= 300 and len(world.cultures) < 120:
                diverge_candidates.append((s, cul))

    # Fire at most 1 Hybridization or Divergence per 5y tick so cultural history stays crisp & meaningful
    if hybrid_candidates and rng.random() < 0.22:
        s, cul, f_race = rng.choice(hybrid_candidates)
        _hybridize_settlement_culture(world, s, cul, f_race, rng, emit)
    elif diverge_candidates and rng.random() < 0.22:
        s, cul = rng.choice(diverge_candidates)
        _diverge_settlement_culture(world, s, cul, rng, emit)
    elif rng.random() < 0.06:
        # Rare institutional Cultural Shift / Reform
        reformer = rng.choice(living)
        cul = world.cultures[reformer.culture_id]  # type: ignore[index]
        _reform_culture_shift(world, reformer, cul, rng, emit)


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
    if (
        ca.language_family == cb.language_family
        or ca.id in cb.parent_culture_ids
        or cb.id in ca.parent_culture_ids
    ):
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
        f"ROYAL FUNERAL: Citizens of {s.name} ({cul.name}) honored the late {deceased.name} of House "
        f"{deceased.house} with traditional {cul.funeral_tradition} and hymns in {cul.native_language}.",
        [deceased.id],
        s.id,
    )
