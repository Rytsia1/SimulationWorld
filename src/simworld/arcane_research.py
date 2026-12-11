"""Phase 9 (Steps 9.4-9.6): Arcane Institutions, Magical Research Generation & Law Validation.

Generates and maintains the 5 canonical arcane institution types (Mage Academies, Wizard Towers,
Magical Libraries, Arcane Research Centers, Magical Guilds) and runs a periodic magical research
pipeline producing New Spells, New Enchantments, Magical Applications, and Forbidden Experiments,
strictly validated against canonical MAGICAL_LAW rules in CanonRegistry.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable

from simworld.magic import is_in_wild_magic_zone, trigger_magical_catastrophe
from simworld.models import Character, Settlement, World
from simworld.weave import is_in_dead_magic_zone, is_spellplague_active
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]


class ArcaneInstitutionType(str, Enum):
    """Five canonical categories of arcane institutions (Step 9.4)."""

    MAGE_ACADEMY = "MAGE_ACADEMY"
    WIZARD_TOWER = "WIZARD_TOWER"
    MAGICAL_LIBRARY = "MAGICAL_LIBRARY"
    ARCANE_RESEARCH_CENTER = "ARCANE_RESEARCH_CENTER"
    MAGICAL_GUILD = "MAGICAL_GUILD"


class MagicalDiscoveryCategory(str, Enum):
    """Four canonical categories of magical research discoveries (Step 9.5)."""

    NEW_SPELL = "NEW_SPELL"
    NEW_ENCHANTMENT = "NEW_ENCHANTMENT"
    MAGICAL_APPLICATION = "MAGICAL_APPLICATION"
    FORBIDDEN_EXPERIMENT = "FORBIDDEN_EXPERIMENT"


ARCANE_SCHOOLS: tuple[str, ...] = (
    "Evocation",
    "Abjuration",
    "Divination",
    "Transmutation",
    "Conjuration",
    "Enchantment",
    "Illusion",
    "Necromancy",
)


@dataclass
class ArcaneInstitution:
    """An organized center of arcane learning, craft, or research."""

    id: int
    name: str
    institution_type: ArcaneInstitutionType
    settlement_id: int
    region_id: int
    school: str
    founded_year: int
    headmaster_id: int | None = None
    headmaster_title: str = "Archmage"
    prestige: float = 45.0
    research_capacity: float = 2.0
    linked_arcane_order_id: str | None = None
    linked_guild_id: int | None = None
    discoveries_count: int = 0
    active: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "institution_type": self.institution_type.value,
            "settlement_id": self.settlement_id,
            "region_id": self.region_id,
            "school": self.school,
            "founded_year": self.founded_year,
            "headmaster_id": self.headmaster_id,
            "headmaster_title": self.headmaster_title,
            "prestige": round(self.prestige, 1),
            "research_capacity": round(self.research_capacity, 2),
            "linked_arcane_order_id": self.linked_arcane_order_id,
            "linked_guild_id": self.linked_guild_id,
            "discoveries_count": self.discoveries_count,
            "active": self.active,
        }


@dataclass
class MagicalDiscovery:
    """A validated spell, enchantment, practical application, or forbidden experiment."""

    id: int
    name: str
    category: MagicalDiscoveryCategory
    school: str
    tier: int  # 1..5
    institution_id: int
    settlement_id: int
    researcher_id: int | None
    researcher_name: str
    discovered_year: int
    weave_cost: float
    effect_summary: str
    effect_type: str  # arcane_boost | defense_ward | harvest_yield | archive_insight | relic_forge | forbidden_power
    effect_magnitude: float
    is_forbidden: bool = False
    canon_validated: bool = True
    backlash_triggered: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category.value,
            "school": self.school,
            "tier": self.tier,
            "institution_id": self.institution_id,
            "settlement_id": self.settlement_id,
            "researcher_id": self.researcher_id,
            "researcher_name": self.researcher_name,
            "discovered_year": self.discovered_year,
            "weave_cost": round(self.weave_cost, 2),
            "effect_summary": self.effect_summary,
            "effect_type": self.effect_type,
            "effect_magnitude": round(self.effect_magnitude, 3),
            "is_forbidden": self.is_forbidden,
            "canon_validated": self.canon_validated,
            "backlash_triggered": self.backlash_triggered,
        }


# ---------------------------------------------------------------------------
# Templates & Constants
# ---------------------------------------------------------------------------

_HEADMASTER_TITLES: dict[ArcaneInstitutionType, str] = {
    ArcaneInstitutionType.MAGE_ACADEMY: "Arch-Chancellor",
    ArcaneInstitutionType.WIZARD_TOWER: "High Magister",
    ArcaneInstitutionType.MAGICAL_LIBRARY: "Grand Lore-Keeper",
    ArcaneInstitutionType.ARCANE_RESEARCH_CENTER: "Director of Arcana",
    ArcaneInstitutionType.MAGICAL_GUILD: "Guild-Archmage",
}

_INSTITUTION_PREFIXES: dict[ArcaneInstitutionType, tuple[str, ...]] = {
    ArcaneInstitutionType.MAGE_ACADEMY: ("Arcanum of", "Collegium of", "Grand Academy of"),
    ArcaneInstitutionType.WIZARD_TOWER: ("Ivory Spire of", "Starlight Tower of", "Obsidian Tower of", "Aether Spire of"),
    ArcaneInstitutionType.MAGICAL_LIBRARY: ("Athenaeum of", "Great Arcane Library of", "Vault of Scrolls at"),
    ArcaneInstitutionType.ARCANE_RESEARCH_CENTER: ("Ley-Observatory of", "Crucible of the Weave at", "Institute of High Arcana at"),
    ArcaneInstitutionType.MAGICAL_GUILD: ("Mages' Syndicate of", "Arcane Charter Hall of", "Conclave of Spellwrights at"),
}

_SPELL_TEMPLATES: dict[str, tuple[tuple[str, str, str], ...]] = {
    "Evocation": (
        ("Aetherial Lance", "arcane_boost", "Focuses ley-charged plasma into a precision siege bolt."),
        ("Solar Flare Cascade", "arcane_boost", "Channels harmonic Weave light to shatter hostile formations."),
    ),
    "Abjuration": (
        ("Ley-Anchored Aegis", "defense_ward", "Weaves a reinforcing barrier tied directly to local ley currents."),
        ("Null-Rift Sanctuary", "defense_ward", "Stabilizes city walls against planar tremors and wyrmfire."),
    ),
    "Divination": (
        ("Meridian Astrolabe Sight", "archive_insight", "Maps distant ley fluctuations and approaching threats."),
        ("Chronicle Echo", "archive_insight", "Reads residual Weave impressions from ancient ruins."),
    ),
    "Transmutation": (
        ("Verdant Ley-Germination", "harvest_yield", "Accelerates seasonal crop vitality along fertile basins."),
        ("Tempered Mithril-Weave", "defense_ward", "Refines municipal steel and stone through harmonic transmutation."),
    ),
    "Conjuration": (
        ("Aether-Courier Conduit", "archive_insight", "Summons ephemeral messengers for rapid scholarly dispatch."),
        ("Crystalline Rampart", "defense_ward", "Manifests temporary ley-quartz bulwarks during sieges."),
    ),
    "Enchantment": (
        ("Resonant Sigil-Ward", "defense_ward", "Inscribes calming harmonic runes across civic gates."),
        ("Chorus of Lucid Memory", "archive_insight", "Sharpens recall and transcription among academy scribes."),
    ),
    "Illusion": (
        ("Mirage Veil of the Spire", "defense_ward", "Shrouds vital storehouses in layered refractive glamer."),
        ("Phantasmic Cartography", "archive_insight", "Projects three-dimensional ley maps for classroom instruction."),
    ),
    "Necromancy": (
        ("Soul-Lantern Preservation", "archive_insight", "Preserves scholarly echoes without violating mortal rest."),
        ("Ossuary Ward-Seal", "defense_ward", "Binds restless spirits and slows necrotic blight."),
    ),
}

_ENCHANTMENT_TEMPLATES: tuple[tuple[str, str, str], ...] = (
    ("Runed Ley-Channeling Staff", "relic_forge", "Amplifies controlled Weave channeling without destabilizing ley flux."),
    ("Aegis-Etched Gate Keystone", "defense_ward", "Reinforces settlement fortifications with woven abjuration sigils."),
    ("Ever-Burning Archivist Lamp", "archive_insight", "Illuminates scriptoriums with smokeless Weave-light."),
    ("Frost-Tempered Ward Amulet", "relic_forge", "Shields bearers from ambient arcane backlash."),
)

_APPLICATION_TEMPLATES: tuple[tuple[str, str, str], ...] = (
    ("Ley-Irrigated Terraces", "harvest_yield", "Channels gentle ambient flux to enrich municipal agriculture."),
    ("Harmonic Weave-Loom", "arcane_boost", "Applies standardized spell-patterns to civic infrastructure."),
    ("Aetheric Signal Beacon", "defense_ward", "Relays early warnings across allied settlements via light-runes."),
    ("Runic Archive Indexing", "archive_insight", "Preserves fragile scrolls against fire and decay."),
)

_FORBIDDEN_TEMPLATES: tuple[tuple[str, str, str], ...] = (
    ("Overclocked Ley-Siphon", "forbidden_power", "Drains raw Weave tension for immense short-term arcane potency."),
    ("Unbound Rift-Fold Catalyst", "forbidden_power", "Tugs dangerously at planar seams to amplify spellcraft."),
    ("Crimson Soul-Crucible", "forbidden_power", "Harnesses volatile life-essence at severe risk of arcane backlash."),
    ("Karsite Resonance Probe", "forbidden_power", "Tests the upper stress limits of The Weave, risking Wild Magic tears."),
)

MAX_ACTIVE_ARCANE_INSTITUTIONS = 36
MAX_MAGICAL_DISCOVERIES = 160


# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------

def _pick_headmaster(world: World, s: Settlement, rng: random.Random) -> int | None:
    """Pick a living adult character in settlement s in O(1) without scanning all historical characters."""
    ruler = world.characters.get(s.ruler_id) if s.ruler_id is not None else None
    pool: list[Character] = []
    if ruler is not None and ruler.alive:
        pool.append(ruler)
        if ruler.spouse_id is not None:
            sp = world.characters.get(ruler.spouse_id)
            if sp is not None and sp.alive and sp.age >= 18:
                pool.append(sp)
        for cid in ruler.children_ids:
            ch = world.characters.get(cid)
            if ch is not None and ch.alive and ch.age >= 18:
                pool.append(ch)
    if not pool:
        return None
    pool.sort(
        key=lambda c: (
            1 if c.dnd_class in ("Wizard", "Sorcerer", "Warlock", "Artificer", "Bard") else 0,
            c.level,
            c.trait("curiosity"),
            -c.id,
        ),
        reverse=True,
    )
    return rng.choice(pool[: min(3, len(pool))]).id


def _pick_school_for_settlement(world: World, s: Settlement, rng: random.Random) -> str:
    if s.arcane_order_id and s.arcane_order_id in world.arcane_orders:
        return world.arcane_orders[s.arcane_order_id].school
    if s.dominant_faith_id == "KNOWLEDGE":
        return rng.choice(("Divination", "Abjuration", "Enchantment"))
    if s.dominant_faith_id == "FORGE":
        return rng.choice(("Transmutation", "Abjuration", "Evocation"))
    if s.dominant_faith_id == "DEATH":
        return rng.choice(("Necromancy", "Abjuration", "Divination"))
    return rng.choice(ARCANE_SCHOOLS)


def _found_arcane_institution(
    world: World,
    s: Settlement,
    inst_type: ArcaneInstitutionType,
    rng: random.Random,
    *,
    custom_name: str | None = None,
    school: str | None = None,
    linked_arcane_order_id: str | None = None,
    linked_guild_id: int | None = None,
) -> ArcaneInstitution:
    iid = world.allocate_arcane_institution_id()
    chosen_school = school or _pick_school_for_settlement(world, s, rng)
    prefix = rng.choice(_INSTITUTION_PREFIXES[inst_type])
    name = custom_name or f"{prefix} {s.name}"
    cap = clamp(
        1.2 + s.arcane_level * 0.45 + s.ley_flux * 2.2 + (0.8 if inst_type == ArcaneInstitutionType.ARCANE_RESEARCH_CENTER else 0.0),
        1.0,
        10.0,
    )
    inst = ArcaneInstitution(
        id=iid,
        name=name,
        institution_type=inst_type,
        settlement_id=s.id,
        region_id=s.region_id,
        school=chosen_school,
        founded_year=world.year,
        headmaster_id=_pick_headmaster(world, s, rng),
        headmaster_title=_HEADMASTER_TITLES[inst_type],
        prestige=round(clamp(38.0 + s.arcane_level * 4.5 + s.ley_flux * 15.0, 20.0, 96.0), 1),
        research_capacity=round(cap, 2),
        linked_arcane_order_id=linked_arcane_order_id or s.arcane_order_id,
        linked_guild_id=linked_guild_id,
        discoveries_count=0,
        active=True,
    )
    world.arcane_institutions[iid] = inst
    if inst_type == ArcaneInstitutionType.MAGE_ACADEMY and not s.has_academy:
        s.has_academy = True
        s.academy_name = name
        s.buildings.add("academy")
    return inst


def sync_arcane_institutions_from_world(world: World, rng: random.Random) -> int:
    """Ensure existing Settlement academies, ArcaneOrders, and MAGES_GUILD guilds are synced."""
    created = 0
    living = {s.id: s for s in world.living_settlements()}

    has_academy_inst: set[int] = set()
    synced_guild_ids: set[int] = set()
    for inst in world.arcane_institutions.values():  # type: ignore[attr-defined]
        if not inst.active:
            continue
        if inst.institution_type == ArcaneInstitutionType.MAGE_ACADEMY:
            has_academy_inst.add(inst.settlement_id)
        if inst.linked_guild_id is not None:
            synced_guild_ids.add(inst.linked_guild_id)
        host = living.get(inst.settlement_id)
        if host is not None and host.arcane_order_id and not inst.linked_arcane_order_id:
            inst.linked_arcane_order_id = host.arcane_order_id

    for sid in sorted(living.keys()):
        s = living[sid]
        if s.has_academy and sid not in has_academy_inst:
            _found_arcane_institution(
                world,
                s,
                ArcaneInstitutionType.MAGE_ACADEMY,
                rng,
                custom_name=s.academy_name,
                linked_arcane_order_id=s.arcane_order_id,
            )
            has_academy_inst.add(sid)
            created += 1

    for g in sorted(world.guilds.values(), key=lambda gld: gld.id):
        if g.active and g.guild_type == "MAGES_GUILD" and g.id not in synced_guild_ids:
            hq = living.get(g.headquarters_settlement_id)
            if hq is not None:
                _found_arcane_institution(
                    world,
                    hq,
                    ArcaneInstitutionType.MAGICAL_GUILD,
                    rng,
                    custom_name=g.name,
                    linked_guild_id=g.id,
                )
                synced_guild_ids.add(g.id)
                created += 1

    return created


# ---------------------------------------------------------------------------
# Step 9.5 & 9.6 — Magical Research Generation + Canon MAGICAL_LAW Validation
# ---------------------------------------------------------------------------

def propose_and_validate_discovery(
    world: World,
    inst: ArcaneInstitution,
    s: Settlement,
    researcher: Character | None,
    category: MagicalDiscoveryCategory,
    rng: random.Random,
    emit: EmitFn | None = None,
    *,
    candidate_override: dict[str, Any] | None = None,
) -> MagicalDiscovery | None:
    """Propose a magical discovery, validate it against MAGICAL_LAW in CanonRegistry, and apply effects."""
    # Respect Law of The Weave: no arcane research succeeds during Spellplague or inside a Dead Magic Zone
    if candidate_override is None and (is_spellplague_active(world) or is_in_dead_magic_zone(world, s.x, s.y)):
        return None

    ov = candidate_override or {}
    school = str(ov.get("school", inst.school))
    is_forbidden = category == MagicalDiscoveryCategory.FORBIDDEN_EXPERIMENT
    tier = int(ov.get("tier", clamp(1 + int(s.arcane_level // 2) + (1 if is_forbidden else 0), 1, 5)))

    if "name" in ov:
        disc_name = str(ov["name"])
        eff_type = str(ov.get("effect_type", "forbidden_power" if is_forbidden else "arcane_boost"))
        eff_summary = str(ov.get("effect_summary", "Experimental arcane breakthrough."))
    elif category == MagicalDiscoveryCategory.NEW_SPELL:
        base_name, eff_type, eff_summary = rng.choice(_SPELL_TEMPLATES.get(school, _SPELL_TEMPLATES["Evocation"]))
        disc_name = f"{base_name} of {s.name}"
    elif category == MagicalDiscoveryCategory.NEW_ENCHANTMENT:
        base_name, eff_type, eff_summary = rng.choice(_ENCHANTMENT_TEMPLATES)
        disc_name = f"{base_name} ({s.name})"
    elif category == MagicalDiscoveryCategory.MAGICAL_APPLICATION:
        base_name, eff_type, eff_summary = rng.choice(_APPLICATION_TEMPLATES)
        disc_name = f"{base_name} of {s.name}"
    else:
        base_name, eff_type, eff_summary = rng.choice(_FORBIDDEN_TEMPLATES)
        disc_name = f"{base_name} of {inst.name}"

    weave_cost = float(
        ov.get(
            "weave_cost",
            round(rng.uniform(2.5, 6.0), 2) if is_forbidden else round(rng.uniform(0.2, 1.2), 2),
        )
    )
    bypasses_weave = bool(ov.get("bypasses_weave", False))
    ignores_dead_magic = bool(ov.get("ignores_dead_magic", False))
    alters_ley_line_count = bool(ov.get("alters_ley_line_count", False))
    targets_deity_overthrow = bool(ov.get("targets_deity_overthrow", False))
    ley_count_after = int(ov.get("ley_line_count_after", len(world.ley_lines) if world.ley_lines else 4))

    # Strict Step 9.6 CanonValidator gate against MAGICAL_LAW
    if world.canon_registry is not None:
        from simworld.canon import CanonRegistry, CanonValidator

        if isinstance(world.canon_registry, CanonRegistry):
            vres = CanonValidator(world.canon_registry).validate_magical_discovery(
                name=disc_name,
                category=category.value,
                school=school,
                bypasses_weave=bypasses_weave,
                ignores_dead_magic=ignores_dead_magic,
                alters_ley_line_count=alters_ley_line_count,
                targets_deity_overthrow=targets_deity_overthrow,
                weave_cost=weave_cost,
                ley_line_count_after=ley_count_after,
            )
            if not vres.valid:
                return None

    # Determine O(1) effect magnitude & apply safely
    backlash = False
    eff_mag = round(0.12 + 0.06 * tier, 3)

    if eff_type == "arcane_boost":
        s.arcane_level = round(min(10.0, s.arcane_level + eff_mag), 2)
    elif eff_type == "defense_ward":
        s.fortification = round(min(3.0, s.fortification + min(0.08, eff_mag * 0.25)), 3)
    elif eff_type == "harvest_yield":
        s.food = min(max(450.0, s.population * 3.5), s.food + s.population * 0.20)
    elif eff_type == "archive_insight":
        s.arcane_level = round(min(10.0, s.arcane_level + 0.12), 2)
    elif eff_type == "relic_forge":
        s.relics += 1
    elif eff_type == "forbidden_power":
        world.weave_stability = round(max(12.0, world.weave_stability - weave_cost), 1)
        s.arcane_level = round(min(10.0, s.arcane_level + 0.45), 2)
        eff_mag = 0.45
        # Risk of Wild Magic Zone catastrophe when pushing The Weave
        wmz_active = sum(1 for z in world.wild_magic_zones.values() if z.active)
        backlash_prob = clamp(0.18 + (100.0 - world.weave_stability) * 0.005 + (0.08 if is_in_wild_magic_zone(world, s.x, s.y) else 0.0), 0.15, 0.65)
        if wmz_active < 6 and emit is not None and rng.random() < backlash_prob:
            backlash = True
            trigger_magical_catastrophe(
                world,
                epicenter=s,
                cause=f"Forbidden experiment '{disc_name}' at {inst.name}",
                rng=rng,
                emit=emit,
            )

    did = world.allocate_discovery_id()
    r_name = researcher.name if researcher is not None else f"{inst.headmaster_title} of {inst.name}"
    disc = MagicalDiscovery(
        id=did,
        name=disc_name,
        category=category,
        school=school,
        tier=tier,
        institution_id=inst.id,
        settlement_id=s.id,
        researcher_id=researcher.id if researcher is not None else None,
        researcher_name=r_name,
        discovered_year=world.year,
        weave_cost=weave_cost,
        effect_summary=eff_summary,
        effect_type=eff_type,
        effect_magnitude=eff_mag,
        is_forbidden=is_forbidden,
        canon_validated=True,
        backlash_triggered=backlash,
    )
    world.magical_discoveries[did] = disc
    inst.discoveries_count += 1
    inst.prestige = round(min(100.0, inst.prestige + (5.5 if is_forbidden else 3.5)), 1)

    if emit is not None:
        ev_type = "FORBIDDEN_EXPERIMENT_CONDUCTED" if is_forbidden else "MAGICAL_DISCOVERY_MADE"
        impact = 8 if is_forbidden else 6
        emit(
            ev_type,
            impact,
            f"{'FORBIDDEN EXPERIMENT' if is_forbidden else 'MAGICAL DISCOVERY'}: {r_name} at {inst.name} "
            f"({s.name}) completed '{disc_name}' [{category.value} / {school}, Tier {tier}] — {eff_summary}",
            [researcher.id] if researcher is not None else [],
            s.id,
        )
    return disc


# ---------------------------------------------------------------------------
# Year-0 Initialization & 10-Year Simulation Update
# ---------------------------------------------------------------------------

def initialize_arcane_institutions(world: World, rng: random.Random) -> None:
    """Populate Year-0 Arcane Institutions (all 5 types) and seed foundational research."""
    world.arcane_institutions.clear()
    world.magical_discoveries.clear()

    living = sorted(world.living_settlements(), key=lambda st: st.id)
    if not living:
        return

    # 1. Sync any existing academies & MAGES_GUILD guilds
    sync_arcane_institutions_from_world(world, rng)

    present_types = {i.institution_type for i in world.arcane_institutions.values() if i.active}  # type: ignore[attr-defined]
    ranked = sorted(
        living,
        key=lambda st: (
            st.ley_flux * 2.0 + st.arcane_level * 0.8 + (1.0 if st.subrace_id in ("elf_high", "aasimar") else 0.0),
            st.population,
            -st.id,
        ),
        reverse=True,
    )

    # 2. Ensure Year-0 coverage of all 5 arcane institution types across suitable hubs
    desired_types = (
        ArcaneInstitutionType.MAGE_ACADEMY,
        ArcaneInstitutionType.WIZARD_TOWER,
        ArcaneInstitutionType.MAGICAL_LIBRARY,
        ArcaneInstitutionType.ARCANE_RESEARCH_CENTER,
        ArcaneInstitutionType.MAGICAL_GUILD,
    )
    for idx, itype in enumerate(desired_types):
        if itype in present_types:
            continue
        host = ranked[idx % len(ranked)]
        _found_arcane_institution(world, host, itype, rng)
        present_types.add(itype)

    # 3. Seed 1 foundational validated discovery at the premier Year-0 arcane institution
    if world.arcane_institutions:
        first_inst: ArcaneInstitution = sorted(world.arcane_institutions.values(), key=lambda i: i.id)[0]  # type: ignore[assignment]
        host = world.settlements.get(first_inst.settlement_id)
        if host and host.alive:
            researcher = world.characters.get(first_inst.headmaster_id) if first_inst.headmaster_id else None
            propose_and_validate_discovery(
                world,
                first_inst,
                host,
                researcher,
                MagicalDiscoveryCategory.NEW_SPELL,
                rng,
                emit=None,
            )


def update_arcane_research_10y(world: World, rng: random.Random, emit: EmitFn) -> None:
    """Periodic 10-year update for arcane institutions, headmaster succession, and magical research."""
    if world.year % 10 != 0:
        return

    living = sorted(world.living_settlements(), key=lambda st: st.id)
    if not living:
        return
    living_map = {s.id: s for s in living}

    # Sync newly founded Academies / MAGES_GUILD guilds
    sync_arcane_institutions_from_world(world, rng)

    plague_now = is_spellplague_active(world)
    active_insts: list[ArcaneInstitution] = []
    insts_by_settlement: dict[int, list[ArcaneInstitution]] = {}

    for inst in sorted(world.arcane_institutions.values(), key=lambda i: i.id):  # type: ignore[attr-defined]
        if not inst.active:
            continue
        host = living_map.get(inst.settlement_id)
        if host is None:
            inst.active = False
            continue
        active_insts.append(inst)
        insts_by_settlement.setdefault(host.id, []).append(inst)

        # Rotate deceased headmaster
        hm = world.characters.get(inst.headmaster_id) if inst.headmaster_id is not None else None
        if hm is None or not hm.alive or hm.settlement_id != host.id:
            inst.headmaster_id = _pick_headmaster(world, host, rng)

        # Keep research_capacity synced
        inst.research_capacity = round(
            clamp(1.2 + host.arcane_level * 0.45 + host.ley_flux * 2.2, 1.0, 10.0),
            2,
        )

    if plague_now:
        return

    # Organic founding of new Wizard Towers, Magical Libraries, and Arcane Research Centers
    if len(active_insts) < MAX_ACTIVE_ARCANE_INSTITUTIONS:
        for s in living:
            if is_in_dead_magic_zone(world, s.x, s.y):
                continue
            here_types = {i.institution_type for i in insts_by_settlement.get(s.id, [])}
            if len(here_types) >= 2:
                continue
            new_type: ArcaneInstitutionType | None = None
            if (
                s.ley_flux >= 0.42
                and s.arcane_level >= 2.2
                and ArcaneInstitutionType.WIZARD_TOWER not in here_types
                and rng.random() < 0.045
            ):
                new_type = ArcaneInstitutionType.WIZARD_TOWER
            elif (
                s.archive_level >= 1
                and s.arcane_level >= 1.8
                and ArcaneInstitutionType.MAGICAL_LIBRARY not in here_types
                and rng.random() < 0.04
            ):
                new_type = ArcaneInstitutionType.MAGICAL_LIBRARY
            elif (
                s.arcane_level >= 3.2
                and ArcaneInstitutionType.ARCANE_RESEARCH_CENTER not in here_types
                and rng.random() < 0.035
            ):
                new_type = ArcaneInstitutionType.ARCANE_RESEARCH_CENTER

            if new_type is not None:
                inst = _found_arcane_institution(world, s, new_type, rng)
                active_insts.append(inst)
                insts_by_settlement.setdefault(s.id, []).append(inst)
                emit(
                    "ARCANE_INSTITUTION_FOUNDED",
                    6,
                    f"ARCANE INSTITUTION FOUNDED: Mages established {inst.name} ({new_type.value}, "
                    f"School of {inst.school}) in {s.name}.",
                    [inst.headmaster_id] if inst.headmaster_id else [],
                    s.id,
                )
                if len(active_insts) >= MAX_ACTIVE_ARCANE_INSTITUTIONS:
                    break

    # Apply light O(1) arcane growth bonus from active institutions
    for sid, insts in insts_by_settlement.items():
        s = living_map[sid]
        if is_in_dead_magic_zone(world, s.x, s.y):
            continue
        bonus = min(0.24, 0.08 * len(insts))
        s.arcane_level = round(min(10.0, s.arcane_level + bonus), 2)

    # Periodic Magical Research breakthroughs (capped at 2 per decade & MAX_MAGICAL_DISCOVERIES total)
    if len(world.magical_discoveries) >= MAX_MAGICAL_DISCOVERIES or not active_insts:
        return

    research_pool = [
        inst for inst in active_insts
        if not is_in_dead_magic_zone(world, living_map[inst.settlement_id].x, living_map[inst.settlement_id].y)
    ]
    if not research_pool:
        return

    breakthroughs = 0
    rng.shuffle(research_pool)
    for inst in research_pool:
        if breakthroughs >= 2 or len(world.magical_discoveries) >= MAX_MAGICAL_DISCOVERIES:
            break
        s = living_map[inst.settlement_id]
        prob = clamp(0.06 + inst.research_capacity * 0.015, 0.06, 0.22)
        if rng.random() > prob:
            continue

        researcher = world.characters.get(inst.headmaster_id) if inst.headmaster_id is not None else None
        ambition = researcher.trait("ambition") if (researcher and researcher.alive) else 0.5
        roll = rng.random()
        if s.arcane_level >= 3.0 and roll < (0.12 + 0.10 * ambition):
            cat = MagicalDiscoveryCategory.FORBIDDEN_EXPERIMENT
            if world.multilateral_treaties:
                from simworld.councils import (
                    is_faction_bound_by_arcane_restraint,
                    record_treaty_violation,
                )

                if is_faction_bound_by_arcane_restraint(world, s.faction_id):
                    if rng.random() < 0.80:
                        cat = MagicalDiscoveryCategory.NEW_SPELL
                    else:
                        record_treaty_violation(
                            world,
                            s.faction_id,
                            "ARCANE_RESTRAINT",
                            f"authorizing a forbidden arcane experiment at {inst.name} in {s.name}",
                            emit,
                        )
        elif roll < 0.45:
            cat = MagicalDiscoveryCategory.NEW_SPELL
        elif roll < 0.75:
            cat = MagicalDiscoveryCategory.NEW_ENCHANTMENT
        else:
            cat = MagicalDiscoveryCategory.MAGICAL_APPLICATION

        disc = propose_and_validate_discovery(world, inst, s, researcher, cat, rng, emit=emit)
        if disc is not None:
            breakthroughs += 1


def get_settlement_arcane_institution_bonus(world: World, s: Settlement) -> tuple[float, float]:
    """Return bounded O(1) (arcane_growth_bonus, defense_ward_bonus) for a settlement."""
    if not s.alive or is_spellplague_active(world) or is_in_dead_magic_zone(world, s.x, s.y):
        return 0.0, 0.0
    count = 0
    ward = 0.0
    for inst in world.arcane_institutions.values():  # type: ignore[attr-defined]
        if inst.active and inst.settlement_id == s.id:
            count += 1
            if inst.school == "Abjuration" or inst.institution_type == ArcaneInstitutionType.WIZARD_TOWER:
                ward += 0.15
    return round(min(0.24, count * 0.08), 3), round(min(0.45, ward), 2)


def validate_world_magical_discoveries(world: World) -> dict[str, Any]:
    """Audit all magical discoveries against canonical MAGICAL_LAW rules (Step 9.6)."""
    issues: list[str] = []
    validator = None
    if world.canon_registry is not None:
        from simworld.canon import CanonRegistry, CanonValidator

        if isinstance(world.canon_registry, CanonRegistry):
            validator = CanonValidator(world.canon_registry)

    ley_count = len(world.ley_lines) if world.ley_lines else 4
    for disc in world.magical_discoveries.values():  # type: ignore[attr-defined]
        if not disc.canon_validated:
            issues.append(f"Discovery #{disc.id} '{disc.name}' is not marked canon_validated.")
        if validator is not None:
            res = validator.validate_magical_discovery(
                name=disc.name,
                category=disc.category.value,
                school=disc.school,
                weave_cost=disc.weave_cost,
                ley_line_count_after=ley_count,
            )
            if not res.valid:
                issues.append(f"Discovery #{disc.id} '{disc.name}': {res.summary}")

    return {
        "valid": not issues,
        "issues": issues,
        "institutions_count": len(world.arcane_institutions),
        "discoveries_count": len(world.magical_discoveries),
        "forbidden_count": sum(1 for d in world.magical_discoveries.values() if d.is_forbidden),  # type: ignore[attr-defined]
    }
