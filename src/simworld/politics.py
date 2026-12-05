"""Phase 8: Political & Economic Generation (6 Governments, 6 Law Domains, 6 Military Pillars, 5-Factor Economy, 6 Institutions & PoliticalValidator)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Callable

from simworld.models import Biome, Faction, FactionTier, Settlement, World

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]


class GovernmentForm(str, Enum):
    MONARCHY = "MONARCHY"
    REPUBLIC = "REPUBLIC"
    OLIGARCHY = "OLIGARCHY"
    THEOCRACY = "THEOCRACY"
    TRIBAL_CONFEDERATION = "TRIBAL_CONFEDERATION"
    MERCHANT_REPUBLIC = "MERCHANT_REPUBLIC"


class InstitutionCategory(str, Enum):
    NOBLE_HOUSES = "NOBLE_HOUSES"
    COUNCILS = "COUNCILS"
    GUILDS = "GUILDS"
    BUREAUCRACY = "BUREAUCRACY"
    RELIGIOUS_AUTHORITIES = "RELIGIOUS_AUTHORITIES"
    MILITARY_ORDERS = "MILITARY_ORDERS"


@dataclass(slots=True)
class LawCode:
    """Step 8.2: 6-domain statutory & customary law code per sovereign faction."""

    inheritance: str  # Hereditary Primogeniture, Elective Senate Charter, Agnatic Clan-Vote, Merchant Share-Succession, Sacred Conclave Selection, Oligarchic Co-Optation
    property_law: str  # Crown Feudal Tenure, Freehold Civic Property, Guild-Chartered Ownership, Communal Clan-Land, Temple Tithe-Trust
    taxation: str  # Agrarian Hearth-Tithe, Maritime Customs & Tariffs, Progressive Guild Levy, Tribal Tribute, Sacred Alms-Tithe, Imperial Poll & War Tax
    crime: str  # Royal Writ & Trial, Civic Magistrate Courts, Guild Arbitration, Blood-Price & Wergild, Ecclesiastical Inquisition, Trial by Oath-Duel
    military_obligation: str  # Feudal Vassal Levy, Universal Citizen Militia, Mercenary Charter-Tax, Clan Warband Muster, Sacred Militant Vow, Professional Standing Service
    citizenship: str  # Hereditary Subjecthood, Civic Franchise, Guild-Membership Franchise, Clan-Blood Kinship, Faithful-Only Covenant, Cosmopolitan Charter

    def to_dict(self) -> dict[str, str]:
        return {
            "inheritance": self.inheritance,
            "property_law": self.property_law,
            "taxation": self.taxation,
            "crime": self.crime,
            "military_obligation": self.military_obligation,
            "citizenship": self.citizenship,
        }


@dataclass(slots=True)
class MilitaryDoctrine:
    """Step 8.3: 6-pillar military composition (normalized to 1.0) & specialized units."""

    professional_army: float = 0.20
    feudal_levies: float = 0.25
    mercenary_forces: float = 0.10
    militia: float = 0.25
    naval_forces: float = 0.10
    specialized_units_share: float = 0.10
    specialized_units: list[str] = field(default_factory=list)
    primary_pillar: str = "feudal_levies"
    combat_bonus: float = 0.0
    defense_bonus: float = 0.0
    mobilization_bonus: float = 0.0

    def to_dict(self) -> dict[str, object]:
        return {
            "professional_army": self.professional_army,
            "feudal_levies": self.feudal_levies,
            "mercenary_forces": self.mercenary_forces,
            "militia": self.militia,
            "naval_forces": self.naval_forces,
            "specialized_units_share": self.specialized_units_share,
            "specialized_units": list(self.specialized_units),
            "primary_pillar": self.primary_pillar,
            "combat_bonus": self.combat_bonus,
            "defense_bonus": self.defense_bonus,
            "mobilization_bonus": self.mobilization_bonus,
        }


@dataclass(slots=True)
class EconomicProfile:
    """Step 8.4: 5-factor economic identity (geography, resources, population, infrastructure, trade)."""

    primary_sector: str
    secondary_sector: str
    geography_driver: str
    resource_driver: str
    population_scale: int
    infrastructure_score: float  # 0.0..1.0
    trade_connections_count: int
    trade_openness: float  # 0.0..1.0
    fiscal_capacity: float  # 0.0..100.0
    key_exports: list[str] = field(default_factory=list)
    economy_bonus: float = 0.0

    def to_dict(self) -> dict[str, object]:
        return {
            "primary_sector": self.primary_sector,
            "secondary_sector": self.secondary_sector,
            "geography_driver": self.geography_driver,
            "resource_driver": self.resource_driver,
            "population_scale": self.population_scale,
            "infrastructure_score": self.infrastructure_score,
            "trade_connections_count": self.trade_connections_count,
            "trade_openness": self.trade_openness,
            "fiscal_capacity": self.fiscal_capacity,
            "key_exports": list(self.key_exports),
            "economy_bonus": self.economy_bonus,
        }


@dataclass(slots=True)
class PoliticalInstitution:
    """Step 8.5: Live political institution linked to world houses, guilds, faith, or orders."""

    id: str
    name: str
    category: InstitutionCategory
    influence: float  # 0.0..100.0
    loyalty: float  # 0.0..100.0
    linked_entity_id: str | None = None
    summary: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category.value,
            "influence": self.influence,
            "loyalty": self.loyalty,
            "linked_entity_id": self.linked_entity_id,
            "summary": self.summary,
        }


@dataclass(slots=True)
class PoliticalProfile:
    """Complete Phase 8 political, legal, military, economic & institutional dossier for a Faction."""

    faction_id: int
    government_form: GovernmentForm
    executive_title: str
    legislative_body: str
    centralization: float  # 0.0..1.0
    law_code: LawCode
    military: MilitaryDoctrine
    economy: EconomicProfile
    institutions: list[PoliticalInstitution] = field(default_factory=list)
    valid: bool = True

    def to_dict(self) -> dict[str, object]:
        return {
            "faction_id": self.faction_id,
            "government_form": self.government_form.value,
            "executive_title": self.executive_title,
            "legislative_body": self.legislative_body,
            "centralization": self.centralization,
            "law_code": self.law_code.to_dict(),
            "military": self.military.to_dict(),
            "economy": self.economy.to_dict(),
            "institutions": [i.to_dict() for i in self.institutions],
            "valid": self.valid,
        }


@dataclass(frozen=True, slots=True)
class PoliticalValidationIssue:
    severity: str  # "ERROR" | "WARNING"
    code: str
    faction_id: int
    message: str

    def to_dict(self) -> dict[str, object]:
        return {
            "severity": self.severity,
            "code": self.code,
            "faction_id": self.faction_id,
            "message": self.message,
        }


@dataclass(slots=True)
class PoliticalValidationReport:
    valid: bool = True
    issues: list[PoliticalValidationIssue] = field(default_factory=list)
    realigned_faction_ids: list[int] = field(default_factory=list)

    def summary_dict(self) -> dict[str, object]:
        return {
            "valid": self.valid,
            "errors": sum(1 for i in self.issues if i.severity == "ERROR"),
            "warnings": sum(1 for i in self.issues if i.severity == "WARNING"),
            "realigned_count": len(self.realigned_faction_ids),
            "issues": [i.to_dict() for i in self.issues[:30]],
        }


# ------------------------------------------------------------------
# Step 8.1 — Government Generation
# ------------------------------------------------------------------
def _has_maritime_access(world: World, towns: list[Settlement]) -> bool:
    for s in towns:
        if s.biome == Biome.COASTAL or "harbor" in s.buildings:
            return True
        if world.world_map is not None:
            tile = world.world_map.tile_at(s.x, s.y)
            if tile.is_delta:
                return True
    return False


def select_government_form(
    world: World,
    faction: Faction,
    towns: list[Settlement],
) -> tuple[GovernmentForm, str, str, float]:
    """Step 8.1: Determine GovernmentForm (6 forms), executive title, legislative body & centralization."""
    if not towns:
        return GovernmentForm.REPUBLIC, "Civic Magistrate", "Citizens' Assembly", 0.35

    cap = world.settlements.get(faction.capital_settlement_id) or towns[0]
    cul = world.cultures.get(cap.culture_id) if cap.culture_id else None
    legal = cul.legal_system if cul is not None else ""
    values = set(cul.social_values) if cul is not None else set()
    avg_tech = sum(t.tech_level for t in towns) / len(towns)
    gov_str = faction.government_type or cap.government_type or ""

    if faction.tier == FactionTier.MERCHANT_REPUBLIC:
        return (
            GovernmentForm.MERCHANT_REPUBLIC,
            "Grand Doge",
            "Grand Merchant Senate",
            round(min(0.75, 0.42 + 0.04 * len(towns)), 2),
        )
    if faction.tier == FactionTier.TRIBAL_CONFEDERATION:
        return (
            GovernmentForm.TRIBAL_CONFEDERATION,
            "High Chieftain",
            "Council of Clan Chieftains",
            round(min(0.45, 0.18 + 0.03 * len(towns)), 2),
        )
    if (
        "Theocrat" in gov_str
        or legal == "Theocratic Canon"
        or any(t.is_apocalyptic_cult for t in towns)
        or (cap.dominant_faith_id and cap.faith_devotion >= 0.85 and "temple" in cap.buildings)
    ):
        return (
            GovernmentForm.THEOCRACY,
            "High Hierophant",
            "Sacred Synod",
            round(min(0.88, 0.58 + 0.05 * len(towns)), 2),
        )
    if (
        "Oligarchy" in gov_str
        or "Magocrat" in gov_str
        or "Conclave" in gov_str
        or legal == "Arcane Compact"
        or (cap.specialization == "MAGICAL_RESEARCH" and cap.has_academy)
    ):
        return (
            GovernmentForm.OLIGARCHY,
            "Arch-Magister" if ("Magocrat" in gov_str or legal == "Arcane Compact") else "First Archon",
            "High Conclave of Magnates",
            round(min(0.80, 0.50 + 0.04 * len(towns)), 2),
        )
    if (
        faction.tier == FactionTier.CITY_STATE
        and ("Egalitarian" in values or legal in ("Common Charter Law", "Elders' Consensus") or "Assembly" in gov_str or "Elders" in gov_str)
    ):
        return (
            GovernmentForm.REPUBLIC,
            "First Consul",
            "Free Citizens' Senate",
            round(min(0.70, 0.44 + 0.03 * avg_tech), 2),
        )
    # Default: MONARCHY (Kingdoms, Empires, Dynastic City-States)
    exec_title = "Emperor" if faction.tier == FactionTier.EMPIRE else ("Sovereign Monarch" if faction.tier == FactionTier.KINGDOM else "Prince-Regent")
    leg_body = "Imperial Diet & Privy Council" if faction.tier == FactionTier.EMPIRE else "Royal Council of Peers"
    cent = min(0.92, (0.62 if faction.tier == FactionTier.EMPIRE else 0.48) + 0.03 * avg_tech)
    return GovernmentForm.MONARCHY, exec_title, leg_body, round(cent, 2)


# ------------------------------------------------------------------
# Step 8.2 — Law System Generation (6 Domains)
# ------------------------------------------------------------------
def generate_law_code(
    world: World,
    faction: Faction,
    gov_form: GovernmentForm,
    towns: list[Settlement],
) -> LawCode:
    """Step 8.2: Generate coherent 6-domain LawCode aligned with GovernmentForm & culture."""
    cap = world.settlements.get(faction.capital_settlement_id) or (towns[0] if towns else None)
    cul = world.cultures.get(cap.culture_id) if (cap and cap.culture_id) else None
    values = set(cul.social_values) if cul is not None else set()
    avg_tech = (sum(t.tech_level for t in towns) / len(towns)) if towns else 1.0

    if gov_form == GovernmentForm.MERCHANT_REPUBLIC:
        return LawCode(
            inheritance="Merchant Share-Succession",
            property_law="Guild-Chartered Ownership",
            taxation="Maritime Customs & Tariffs",
            crime="Guild Arbitration",
            military_obligation="Mercenary Charter-Tax",
            citizenship="Guild-Membership Franchise",
        )
    if gov_form == GovernmentForm.THEOCRACY:
        return LawCode(
            inheritance="Sacred Conclave Selection",
            property_law="Temple Tithe-Trust",
            taxation="Sacred Alms-Tithe",
            crime="Ecclesiastical Inquisition",
            military_obligation="Sacred Militant Vow",
            citizenship="Faithful-Only Covenant",
        )
    if gov_form == GovernmentForm.TRIBAL_CONFEDERATION:
        return LawCode(
            inheritance="Agnatic Clan-Vote",
            property_law="Communal Clan-Land",
            taxation="Tribal Tribute",
            crime="Blood-Price & Wergild",
            military_obligation="Clan Warband Muster",
            citizenship="Clan-Blood Kinship",
        )
    if gov_form == GovernmentForm.REPUBLIC:
        return LawCode(
            inheritance="Elective Senate Charter",
            property_law="Freehold Civic Property",
            taxation="Progressive Guild Levy",
            crime="Civic Magistrate Courts",
            military_obligation="Universal Citizen Militia",
            citizenship="Cosmopolitan Charter" if "Cosmopolitan" in values else "Civic Franchise",
        )
    if gov_form == GovernmentForm.OLIGARCHY:
        return LawCode(
            inheritance="Oligarchic Co-Optation",
            property_law="Guild-Chartered Ownership",
            taxation="Progressive Guild Levy",
            crime="Civic Magistrate Courts",
            military_obligation="Professional Standing Service" if avg_tech >= 4.0 else "Mercenary Charter-Tax",
            citizenship="Guild-Membership Franchise",
        )
    # MONARCHY
    return LawCode(
        inheritance="Hereditary Primogeniture",
        property_law="Crown Feudal Tenure",
        taxation="Imperial Poll & War Tax" if faction.tier == FactionTier.EMPIRE else "Agrarian Hearth-Tithe",
        crime="Trial by Oath-Duel" if "Martial" in values else "Royal Writ & Trial",
        military_obligation="Professional Standing Service" if avg_tech >= 5.0 else "Feudal Vassal Levy",
        citizenship="Cosmopolitan Charter" if "Cosmopolitan" in values else "Hereditary Subjecthood",
    )


# ------------------------------------------------------------------
# Step 8.3 — Military Structure Generation (6 Pillars + Specialized Units)
# ------------------------------------------------------------------
def generate_military_doctrine(
    world: World,
    faction: Faction,
    gov_form: GovernmentForm,
    law_code: LawCode,
    towns: list[Settlement],
) -> MilitaryDoctrine:
    """Step 8.3: Build normalized 6-pillar MilitaryDoctrine with race/fauna/magic Specialized Units."""
    has_navy = _has_maritime_access(world, towns)
    avg_tech = (sum(t.tech_level for t in towns) / len(towns)) if towns else 1.0
    barracks_share = (sum(1 for t in towns if "barracks" in t.buildings) / len(towns)) if towns else 0.0

    # Base weights by GovernmentForm
    if gov_form == GovernmentForm.MONARCHY:
        w = {"professional_army": 0.22 + 0.04 * avg_tech, "feudal_levies": 0.38, "mercenary_forces": 0.08, "militia": 0.14, "naval_forces": 0.14 if has_navy else 0.0, "specialized": 0.12}
    elif gov_form == GovernmentForm.MERCHANT_REPUBLIC:
        w = {"professional_army": 0.12, "feudal_levies": 0.0, "mercenary_forces": 0.34, "militia": 0.14, "naval_forces": 0.32 if has_navy else 0.0, "specialized": 0.10}
    elif gov_form == GovernmentForm.REPUBLIC:
        w = {"professional_army": 0.24 + 0.03 * barracks_share, "feudal_levies": 0.0, "mercenary_forces": 0.10, "militia": 0.40, "naval_forces": 0.18 if has_navy else 0.0, "specialized": 0.10}
    elif gov_form == GovernmentForm.OLIGARCHY:
        w = {"professional_army": 0.26, "feudal_levies": 0.05, "mercenary_forces": 0.26, "militia": 0.14, "naval_forces": 0.16 if has_navy else 0.0, "specialized": 0.18}
    elif gov_form == GovernmentForm.THEOCRACY:
        w = {"professional_army": 0.26, "feudal_levies": 0.12, "mercenary_forces": 0.05, "militia": 0.24, "naval_forces": 0.12 if has_navy else 0.0, "specialized": 0.24}
    else:  # TRIBAL_CONFEDERATION
        w = {"professional_army": 0.04, "feudal_levies": 0.18, "mercenary_forces": 0.04, "militia": 0.52, "naval_forces": 0.10 if has_navy else 0.0, "specialized": 0.16}

    if law_code.military_obligation == "Professional Standing Service":
        w["professional_army"] += 0.16
    elif law_code.military_obligation == "Mercenary Charter-Tax":
        w["mercenary_forces"] += 0.14
    elif law_code.military_obligation == "Universal Citizen Militia":
        w["militia"] += 0.14

    if not has_navy:
        w["naval_forces"] = 0.0

    # Specialized Units grounded in real world state (Dragonbond, Fauna, Magic, Race, Tech, Coast)
    spec_units: list[str] = []
    if faction.ruling_house in world.dragonbond_houses or "dragon_riding" in faction.domesticated_fauna:
        spec_units.append("Dragonbond Sky-Guard")
    if "griffon_cavalry" in faction.domesticated_fauna:
        spec_units.append("Griffon Sky-Lancers")
    if any(t.has_academy or t.arcane_level >= 3.0 for t in towns):
        spec_units.append("Arcane Battle-Mages")
    if faction.race == "Dwarf" or any(t.specialization == "METALLURGY" for t in towns):
        spec_units.append("Runic Ironbreakers")
    if faction.race == "Elf" or any(t.biome == Biome.FOREST for t in towns):
        spec_units.append("Sylvan Shadow-Rangers")
    if has_navy and any("harbor" in t.buildings for t in towns):
        spec_units.append("Ironclad Marines")
    if any("gunpowder" in t.known_techs or "siege_engineering" in t.known_techs for t in towns):
        spec_units.append("Siege Artillerists")
    if gov_form == GovernmentForm.THEOCRACY:
        spec_units.append("Sacred Templar Knights")
    if not spec_units:
        spec_units.append("Heavy Household Vanguard")
    spec_units = spec_units[:4]

    total = sum(w.values()) or 1.0
    prof = round(w["professional_army"] / total, 3)
    feud = round(w["feudal_levies"] / total, 3)
    merc = round(w["mercenary_forces"] / total, 3)
    mili = round(w["militia"] / total, 3)
    navl = round(w["naval_forces"] / total, 3) if has_navy else 0.0
    spec_sh = round(max(0.01, 1.0 - (prof + feud + merc + mili + navl)), 3)

    shares = {
        "professional_army": prof,
        "feudal_levies": feud,
        "mercenary_forces": merc,
        "militia": mili,
        "naval_forces": navl,
        "specialized_units": spec_sh,
    }
    primary = max(sorted(shares.keys()), key=lambda k: shares[k])

    # Precompute bounded O(1) warfare bonuses
    combat_bonus = round(min(0.20, prof * 0.22 + spec_sh * 0.25 + merc * 0.12 + 0.02 * len(spec_units)), 3)
    defense_bonus = round(min(0.18, mili * 0.20 + feud * 0.10 + navl * 0.12), 3)
    mob_bonus = round(min(0.06, (mili + feud) * 0.08 - prof * 0.02), 3)

    return MilitaryDoctrine(
        professional_army=prof,
        feudal_levies=feud,
        mercenary_forces=merc,
        militia=mili,
        naval_forces=navl,
        specialized_units_share=spec_sh,
        specialized_units=spec_units,
        primary_pillar=primary,
        combat_bonus=combat_bonus,
        defense_bonus=defense_bonus,
        mobilization_bonus=max(-0.02, mob_bonus),
    )


# ------------------------------------------------------------------
# Step 8.4 — 5-Factor Economic Identity
# ------------------------------------------------------------------
def generate_economic_profile(
    world: World,
    faction: Faction,
    towns: list[Settlement],
    *,
    active_routes: list[object] | None = None,
) -> EconomicProfile:
    """Step 8.4: Synthesize primary/secondary economic identity from geography, resources, population, infrastructure & trade."""
    if not towns:
        return EconomicProfile(
            primary_sector="Subsistence",
            secondary_sector="Local Barter",
            geography_driver="Frontier",
            resource_driver="Mixed",
            population_scale=0,
            infrastructure_score=0.0,
            trade_connections_count=0,
            trade_openness=0.0,
            fiscal_capacity=5.0,
            key_exports=[],
            economy_bonus=0.0,
        )

    total_pop = sum(t.population for t in towns)
    town_ids = {t.id for t in towns}

    # 1. Geography driver
    biome_counts: dict[str, int] = {}
    for t in towns:
        biome_counts[t.biome.value] = biome_counts.get(t.biome.value, 0) + 1
    dom_biome = max(sorted(biome_counts.keys()), key=lambda b: biome_counts[b])

    # 2. Resource & Specialization counts
    spec_counts: dict[str, int] = {}
    res_totals: dict[str, float] = {}
    for t in towns:
        spec_counts[t.specialization] = spec_counts.get(t.specialization, 0) + 1
        if world.world_map is not None:
            tile = world.world_map.tile_at(t.x, t.y)
            for rk, rv in tile.resources.items():
                if rv > 0.0:
                    res_totals[rk] = res_totals.get(rk, 0.0) + rv
    top_res = max(sorted(res_totals.keys()), key=lambda k: res_totals[k]) if res_totals else "fertile_soil"

    # 3. Infrastructure score (buildings, urban tiers, archives, academies)
    infra_pts = 0.0
    for t in towns:
        infra_pts += len(t.buildings) * 0.14 + t.archive_level * 0.08 + (0.12 if t.has_academy else 0.0)
        if t.urban_tier == "City":
            infra_pts += 0.25
        elif t.urban_tier == "Town":
            infra_pts += 0.14
    infra_score = round(min(1.0, infra_pts / max(1.0, len(towns) * 1.1)), 3)

    # 4. Trade connections
    trade_cnt = 0
    export_goods: list[str] = []
    routes_iter = active_routes if active_routes is not None else world.trade_routes.values()
    for tr in routes_iter:
        if tr.status != "ACTIVE":  # type: ignore[attr-defined]
            continue
        exp_id = tr.exporter_settlement_id  # type: ignore[attr-defined]
        imp_id = tr.importer_settlement_id  # type: ignore[attr-defined]
        if exp_id in town_ids or imp_id in town_ids:
            trade_cnt += 1
            if exp_id in town_ids and tr.commodity_label not in export_goods:  # type: ignore[attr-defined]
                export_goods.append(tr.commodity_label)  # type: ignore[attr-defined]

    # 5. Sector ranking
    sector_map = {
        "AGRICULTURE": "Agrarian Breadbasket",
        "MARITIME_TRADE": "Maritime Commerce & Shipping",
        "METALLURGY": "Metallurgy & Armaments",
        "TIMBER": "Forestry & Timbercraft",
        "MAGICAL_RESEARCH": "Arcane Industry & Enchantment",
        "MINING": "Mining & Precious Metals",
        "FORTRESS_BASTION": "Toll-Transit & Garrison Economy",
        "PASTORAL": "Pastoral Herding & Furs",
    }
    ordered_specs = sorted(spec_counts.keys(), key=lambda k: (-spec_counts[k], k))
    primary_sec = sector_map.get(ordered_specs[0], "Agrarian Breadbasket")
    secondary_sec = (
        sector_map.get(ordered_specs[1], "Regional Craft & Trade")
        if len(ordered_specs) > 1
        else ("Maritime Commerce & Shipping" if trade_cnt >= 2 else "Regional Craft & Trade")
    )
    if not export_goods:
        export_goods = [top_res.replace("_", " ").title()]

    trade_openness = round(min(1.0, 0.15 + trade_cnt * 0.14 + (0.20 if _has_maritime_access(world, towns) else 0.0)), 3)
    fiscal_cap = round(min(100.0, 12.0 + (total_pop / 350.0) + infra_score * 28.0 + trade_cnt * 6.0), 1)
    eco_bonus = round(min(0.04, infra_score * 0.025 + trade_openness * 0.02), 3)

    return EconomicProfile(
        primary_sector=primary_sec,
        secondary_sector=secondary_sec,
        geography_driver=dom_biome,
        resource_driver=top_res,
        population_scale=total_pop,
        infrastructure_score=infra_score,
        trade_connections_count=trade_cnt,
        trade_openness=trade_openness,
        fiscal_capacity=fiscal_cap,
        key_exports=export_goods[:4],
        economy_bonus=eco_bonus,
    )


# ------------------------------------------------------------------
# Step 8.5 — Live Political Institution Generation (6 Categories)
# ------------------------------------------------------------------
def generate_political_institutions(
    world: World,
    faction: Faction,
    gov_form: GovernmentForm,
    towns: list[Settlement],
) -> list[PoliticalInstitution]:
    """Step 8.5: Build live PoliticalInstitutions across 6 categories linked to world houses, guilds, faith & orders."""
    insts: list[PoliticalInstitution] = []
    town_ids = {t.id for t in towns}
    cap = world.settlements.get(faction.capital_settlement_id) or (towns[0] if towns else None)

    # 1. NOBLE_HOUSES (linked to world.noble_houses)
    ruling_nh = world.noble_houses.get(faction.ruling_house)
    if gov_form in (GovernmentForm.MONARCHY, GovernmentForm.OLIGARCHY, GovernmentForm.TRIBAL_CONFEDERATION) or ruling_nh is not None:
        inf = 78.0 if gov_form == GovernmentForm.MONARCHY else (64.0 if gov_form == GovernmentForm.TRIBAL_CONFEDERATION else 45.0)
        if ruling_nh is not None:
            inf = min(95.0, inf + ruling_nh.prestige * 0.05)
        insts.append(
            PoliticalInstitution(
                id="noble_houses",
                name=f"Assembly of House {faction.ruling_house}" if gov_form == GovernmentForm.MONARCHY else f"Clans & Houses of {faction.name}",
                category=InstitutionCategory.NOBLE_HOUSES,
                influence=round(inf, 1),
                loyalty=82.0,
                linked_entity_id=faction.ruling_house,
                summary=f"Ruling dynasty House {faction.ruling_house} & peerage",
            )
        )

    # 2. COUNCILS (always present — Senate, Privy Council, Clan Council, or Synod)
    council_name = {
        GovernmentForm.MERCHANT_REPUBLIC: "Grand Merchant Senate",
        GovernmentForm.REPUBLIC: "Free Citizens' Senate",
        GovernmentForm.OLIGARCHY: "High Conclave of Magnates",
        GovernmentForm.THEOCRACY: "High Ecclesiastical Council",
        GovernmentForm.TRIBAL_CONFEDERATION: "Council of Clan Chieftains",
        GovernmentForm.MONARCHY: "Privy Council of Peers",
    }[gov_form]
    c_inf = 80.0 if gov_form in (GovernmentForm.REPUBLIC, GovernmentForm.MERCHANT_REPUBLIC, GovernmentForm.OLIGARCHY) else 52.0
    insts.append(
        PoliticalInstitution(
            id="council_primary",
            name=council_name,
            category=InstitutionCategory.COUNCILS,
            influence=round(c_inf, 1),
            loyalty=78.0,
            linked_entity_id=f"faction:{faction.id}",
            summary=f"Primary deliberative body of {faction.name}",
        )
    )

    # 3. GUILDS (linked to live world.guilds present in faction settlements, or local Merchant Chamber)
    local_guilds = [
        g for g in sorted(world.guilds.values(), key=lambda x: x.id)
        if g.active and (g.territory_settlement_ids & town_ids)
    ]
    if local_guilds or gov_form in (GovernmentForm.MERCHANT_REPUBLIC, GovernmentForm.OLIGARCHY) or any("market" in t.buildings for t in towns):
        top_g = local_guilds[0] if local_guilds else None
        g_name = top_g.name if top_g is not None else f"Chamber of Guilds of {cap.name if cap else faction.name}"
        g_inf = 84.0 if gov_form == GovernmentForm.MERCHANT_REPUBLIC else (58.0 if local_guilds else 38.0)
        insts.append(
            PoliticalInstitution(
                id="guilds_chamber",
                name=g_name,
                category=InstitutionCategory.GUILDS,
                influence=round(g_inf, 1),
                loyalty=74.0,
                linked_entity_id=(f"guild:{top_g.id}" if top_g is not None else None),
                summary=f"{len(local_guilds)} active supra-kingdom guilds operating in realm",
            )
        )

    # 4. BUREAUCRACY (present for non-tribal centralized polities)
    if gov_form != GovernmentForm.TRIBAL_CONFEDERATION:
        b_name = "Imperial Chancellery" if faction.tier == FactionTier.EMPIRE else "Civic Treasury & Chancellery"
        b_inf = 74.0 if faction.tier == FactionTier.EMPIRE else (52.0 if len(towns) >= 2 else 36.0)
        insts.append(
            PoliticalInstitution(
                id="state_bureaucracy",
                name=b_name,
                category=InstitutionCategory.BUREAUCRACY,
                influence=round(b_inf, 1),
                loyalty=85.0,
                linked_entity_id=f"settlement:{faction.capital_settlement_id}",
                summary="Tax collectors, scribes, magistrates & charter archives",
            )
        )

    # 5. RELIGIOUS_AUTHORITIES (linked to dominant Pantheon deity / temple network)
    dom_faith = cap.dominant_faith_id if cap else None
    if gov_form == GovernmentForm.THEOCRACY or dom_faith is not None or any("temple" in t.buildings for t in towns):
        deity = world.pantheon.get(dom_faith) if (dom_faith and world.pantheon) else None
        r_name = f"High Temple of {deity.name}" if deity is not None else f"Sacred Clergy of {dom_faith or 'the Realm'}"
        r_inf = 92.0 if gov_form == GovernmentForm.THEOCRACY else (54.0 if any("temple" in t.buildings for t in towns) else 34.0)
        insts.append(
            PoliticalInstitution(
                id="religious_authority",
                name=r_name,
                category=InstitutionCategory.RELIGIOUS_AUTHORITIES,
                influence=round(r_inf, 1),
                loyalty=80.0,
                linked_entity_id=(f"deity:{dom_faith}" if dom_faith else None),
                summary=f"Clerical hierarchy governing faith ({dom_faith or 'syncretic'})",
            )
        )

    # 6. MILITARY_ORDERS (linked to Knightly Orders, Barracks garrisons, or Dragonbond/Arcane Orders)
    mil_guilds = [g for g in local_guilds if g.guild_type in ("KNIGHTLY_ORDER", "RELIGIOUS_ORDER")]
    if mil_guilds or any("barracks" in t.buildings for t in towns) or faction.ruling_house in world.dragonbond_houses or gov_form in (GovernmentForm.MONARCHY, GovernmentForm.THEOCRACY):
        mo_name = (
            mil_guilds[0].name
            if mil_guilds
            else (f"Dragonbond Order of {faction.ruling_house}" if faction.ruling_house in world.dragonbond_houses else f"Marshalcy & Garrison Order of {faction.name}")
        )
        m_inf = 68.0 if faction.ideology == "Militarist" else 48.0
        insts.append(
            PoliticalInstitution(
                id="military_order",
                name=mo_name,
                category=InstitutionCategory.MILITARY_ORDERS,
                influence=round(m_inf, 1),
                loyalty=82.0,
                linked_entity_id=(f"guild:{mil_guilds[0].id}" if mil_guilds else None),
                summary="Standing command, knightly chapters & fortress garrisons",
            )
        )

    return insts


# ------------------------------------------------------------------
# Step 8.6 — Political Validator & Deterministic Realignment
# ------------------------------------------------------------------
class PoliticalValidator:
    """Step 8.6: Validates coherence across GovernmentForm, LawCode, MilitaryDoctrine, Economy & Institutions."""

    @staticmethod
    def validate_profile(
        world: World,
        faction: Faction,
        profile: PoliticalProfile,
        towns: list[Settlement],
    ) -> list[PoliticalValidationIssue]:
        issues: list[PoliticalValidationIssue] = []
        fid = faction.id
        gov = profile.government_form
        law = profile.law_code
        mil = profile.military
        cats = {i.category for i in profile.institutions}

        # 1. Theocracy coherence
        if gov == GovernmentForm.THEOCRACY:
            if InstitutionCategory.RELIGIOUS_AUTHORITIES not in cats:
                issues.append(
                    PoliticalValidationIssue(
                        "ERROR", "THEOCRACY_NO_CLERGY", fid,
                        f"Theocracy {faction.name} lacks a RELIGIOUS_AUTHORITIES institution.",
                    )
                )
            if law.property_law == "Crown Feudal Tenure" or law.inheritance == "Merchant Share-Succession":
                issues.append(
                    PoliticalValidationIssue(
                        "ERROR", "THEOCRACY_INCOHERENT_LAW", fid,
                        f"Theocracy {faction.name} holds secular/feudal law incompatible with theocratic rule.",
                    )
                )

        # 2. Merchant Republic coherence
        if gov == GovernmentForm.MERCHANT_REPUBLIC:
            if law.property_law == "Crown Feudal Tenure" or law.military_obligation == "Feudal Vassal Levy":
                issues.append(
                    PoliticalValidationIssue(
                        "ERROR", "MERCHANT_REPUBLIC_FEUDAL_LAW", fid,
                        f"Merchant Republic {faction.name} cannot enforce feudal tenure or feudal levies.",
                    )
                )
            if InstitutionCategory.GUILDS not in cats:
                issues.append(
                    PoliticalValidationIssue(
                        "ERROR", "MERCHANT_REPUBLIC_NO_GUILDS", fid,
                        f"Merchant Republic {faction.name} requires a GUILDS institution.",
                    )
                )

        # 3. Tribal Confederation coherence
        if gov == GovernmentForm.TRIBAL_CONFEDERATION:
            if profile.centralization > 0.60 or InstitutionCategory.BUREAUCRACY in cats:
                issues.append(
                    PoliticalValidationIssue(
                        "ERROR", "TRIBAL_OVER_CENTRALIZED", fid,
                        f"Tribal Confederation {faction.name} cannot maintain centralized state bureaucracy.",
                    )
                )
            if law.military_obligation == "Professional Standing Service":
                issues.append(
                    PoliticalValidationIssue(
                        "ERROR", "TRIBAL_PROFESSIONAL_ARMY_LAW", fid,
                        f"Tribal Confederation {faction.name} cannot mandate a professional standing army.",
                    )
                )

        # 4. Republic coherence
        if gov == GovernmentForm.REPUBLIC:
            if law.inheritance == "Hereditary Primogeniture":
                issues.append(
                    PoliticalValidationIssue(
                        "ERROR", "REPUBLIC_HEREDITARY_LAW", fid,
                        f"Republic {faction.name} cannot enforce Hereditary Primogeniture.",
                    )
                )

        # 5. Geography <-> Naval Forces coherence
        if not _has_maritime_access(world, towns) and mil.naval_forces > 0.0:
            issues.append(
                PoliticalValidationIssue(
                    "ERROR", "LANDLOCKED_NAVAL_FORCES", fid,
                    f"Landlocked faction {faction.name} cannot maintain naval_forces ({mil.naval_forces}).",
                )
            )

        # 6. Military share normalization
        share_sum = (
            mil.professional_army
            + mil.feudal_levies
            + mil.mercenary_forces
            + mil.militia
            + mil.naval_forces
            + mil.specialized_units_share
        )
        if abs(share_sum - 1.0) > 0.03:
            issues.append(
                PoliticalValidationIssue(
                    "ERROR", "MILITARY_SHARES_UNNORMALIZED", fid,
                    f"Faction {faction.name} military shares sum to {share_sum:.3f} (expected 1.0).",
                )
            )

        # 7. Minimum institutional presence
        if len(profile.institutions) < 2:
            issues.append(
                PoliticalValidationIssue(
                    "ERROR", "INSUFFICIENT_INSTITUTIONS", fid,
                    f"Faction {faction.name} has fewer than 2 political institutions.",
                )
            )

        return issues

    @staticmethod
    def validate_world_politics(world: World) -> PoliticalValidationReport:
        report = PoliticalValidationReport(valid=True)
        by_fid: dict[int, list[Settlement]] = {}
        for s in world.living_settlements():
            by_fid.setdefault(s.faction_id, []).append(s)

        for fac in sorted(world.living_factions(), key=lambda f: f.id):
            towns = by_fid.get(fac.id, [])
            prof = fac.political_profile
            if not isinstance(prof, PoliticalProfile):
                prof = build_or_sync_faction_politics(world, fac, towns)
            errs = PoliticalValidator.validate_profile(world, fac, prof, towns)
            if any(e.severity == "ERROR" for e in errs):
                prof.valid = False
                report.issues.extend(errs)
            else:
                prof.valid = True
        report.valid = not any(i.severity == "ERROR" for i in report.issues)
        return report


def build_or_sync_faction_politics(
    world: World,
    faction: Faction,
    towns: list[Settlement] | None = None,
    *,
    active_routes: list[object] | None = None,
) -> PoliticalProfile:
    """Build or deterministically realign a Faction's complete Phase 8 PoliticalProfile."""
    t_list = towns if towns is not None else world.faction_settlements(faction.id)
    gov_form, exec_title, leg_body, cent = select_government_form(world, faction, t_list)
    law = generate_law_code(world, faction, gov_form, t_list)
    mil = generate_military_doctrine(world, faction, gov_form, law, t_list)
    eco = generate_economic_profile(world, faction, t_list, active_routes=active_routes)
    insts = generate_political_institutions(world, faction, gov_form, t_list)
    prof = PoliticalProfile(
        faction_id=faction.id,
        government_form=gov_form,
        executive_title=exec_title,
        legislative_body=leg_body,
        centralization=cent,
        law_code=law,
        military=mil,
        economy=eco,
        institutions=insts,
        valid=True,
    )
    errs = PoliticalValidator.validate_profile(world, faction, prof, t_list)
    prof.valid = not any(e.severity == "ERROR" for e in errs)
    faction.political_profile = prof
    return prof


def initialize_political_profiles(world: World) -> PoliticalValidationReport:
    """Year-0 PoliticalEconomyGenerator entrypoint across all living non-planar factions."""
    by_fid: dict[int, list[Settlement]] = {}
    for s in world.living_settlements():
        by_fid.setdefault(s.faction_id, []).append(s)
    for fac in sorted(world.living_factions(), key=lambda f: f.id):
        build_or_sync_faction_politics(world, fac, by_fid.get(fac.id, []))
    return PoliticalValidator.validate_world_politics(world)


def update_politics_5y(
    world: World,
    emit: EmitFn | None = None,
) -> int:
    """Every 10 years: sync living faction governments, laws, military doctrines, economies & institutions."""
    if world.year % 10 != 0:
        return 0
    by_fid: dict[int, list[Settlement]] = {}
    for s in world.living_settlements():
        by_fid.setdefault(s.faction_id, []).append(s)
    active_routes = [tr for tr in world.trade_routes.values() if tr.status == "ACTIVE"]
    updated = 0
    for fac in sorted(world.living_factions(), key=lambda f: f.id):
        towns = by_fid.get(fac.id, [])
        if not towns:
            continue
        prev = fac.political_profile
        prev_gov = prev.government_form if isinstance(prev, PoliticalProfile) else None
        prof = build_or_sync_faction_politics(world, fac, towns, active_routes=active_routes)
        updated += 1
        if emit is not None and prev_gov is not None and prof.government_form != prev_gov:
            emit(
                "GOVERNMENT_REFORMED",
                6,
                f"CONSTITUTIONAL SHIFT: {fac.name} transitioned from {prev_gov.value.replace('_', ' ').title()} "
                f"to {prof.government_form.value.replace('_', ' ').title()} ({prof.legislative_body}; "
                f"Law: {prof.law_code.inheritance}).",
                [fac.ruler_id] if fac.ruler_id else [],
                fac.capital_settlement_id,
            )
    return updated


# ------------------------------------------------------------------
# Fast O(1) Cross-System Gameplay Hooks
# ------------------------------------------------------------------
def get_faction_political_warfare_bonus(world: World, faction_id: int) -> float:
    fac = world.factions.get(faction_id)
    if fac is None:
        return 0.0
    prof = fac.political_profile
    if not isinstance(prof, PoliticalProfile):
        return 0.0
    return prof.military.combat_bonus


def get_faction_political_mobilization_bonus(world: World, faction_id: int) -> float:
    fac = world.factions.get(faction_id)
    if fac is None:
        return 0.0
    prof = fac.political_profile
    if not isinstance(prof, PoliticalProfile):
        return 0.0
    return prof.military.mobilization_bonus


def get_settlement_political_economy_bonus(world: World, s: Settlement) -> float:
    fac = world.factions.get(s.faction_id)
    if fac is None:
        return 0.0
    prof = fac.political_profile
    if not isinstance(prof, PoliticalProfile):
        return 0.0
    return prof.economy.economy_bonus


def is_elective_succession(world: World, faction_id: int) -> bool:
    fac = world.factions.get(faction_id)
    if fac is None:
        return False
    prof = fac.political_profile
    if not isinstance(prof, PoliticalProfile):
        return False
    return prof.law_code.inheritance in (
        "Elective Senate Charter",
        "Merchant Share-Succession",
        "Sacred Conclave Selection",
        "Oligarchic Co-Optation",
    )
