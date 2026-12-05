"""Shared world-overview serializers (static web export and live `overview` command).

One source for the people/realm/culture/guild/war payloads, so exports and live sessions cannot drift.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from simworld.notables import build_notables

if TYPE_CHECKING:
    from simworld.models import EventLog, World


def serialize_pantheon(world: World) -> list[dict[str, Any]]:
    return [
        {
            "id": d.id,
            "name": d.name,
            "epithet": d.epithet,
            "domain": d.domain,
            "alignment": d.alignment,
            "orthodoxSect": d.orthodox_sect,
            "worshiperCount": d.worshiper_count,
            "worshiperShare": d.worshiper_share,
            "divineRank": d.divine_rank,
            "schismSects": d.schism_sects,
            "fallenYear": d.fallen_year,
            "ascendedFrom": d.ascended_from,
        }
        for d in world.pantheon.values()
    ]

def serialize_arcane_orders(world: World) -> list[dict[str, Any]]:
    return [
        {
            "id": o.id,
            "name": o.name,
            "school": o.school,
            "foundedYear": o.founded_year,
            "active": o.active,
        }
        for o in world.arcane_orders.values()
    ]

def serialize_guilds(world: World) -> list[dict[str, Any]]:
    return [
        {
            "id": g.id,
            "guildType": g.guild_type,
            "name": g.name,
            "foundingYear": g.founding_year,
            "leaderName": g.leader_name,
            "membersCount": g.members_count,
            "reputation": round(g.reputation, 1),
            "resources": round(g.resources, 1),
            "territoryCount": len(g.territory_settlement_ids),
            "alliedNames": [
                world.guilds[aid].name for aid in sorted(g.allied_guild_ids) if aid in world.guilds
            ],
            "rivalNames": [
                world.guilds[rid].name for rid in sorted(g.rival_guild_ids) if rid in world.guilds
            ],
            "historicalRecords": g.historical_records,
            "active": g.active,
        }
        for g in sorted(world.guilds.values(), key=lambda x: x.id)
    ]

def serialize_noble_houses(world: World, limit: int = 200) -> list[dict[str, Any]]:
    return [
        {
            "name": nh.name,
            "race": nh.race,
            "foundedYear": nh.founded_year,
            "extinctYear": nh.extinct_year,
            "prestige": round(nh.prestige, 1),
            "marriedHouses": sorted(nh.married_houses),
            "rivalHouses": sorted(nh.rival_houses),
            "marriagesCount": nh.marriages_count,
            "assassinationsPlotted": nh.assassinations_plotted,
            "claimsPressed": nh.claims_pressed,
        }
        for nh in sorted(
            world.noble_houses.values(),
            key=lambda x: (x.prestige, x.marriages_count),
            reverse=True,
        )[:limit]
    ]

def serialize_cultures(world: World) -> list[dict[str, Any]]:
    return [
        {
            "id": cu.id,
            "name": cu.name,
            "ethos": cu.ethos,
            "nativeLanguage": cu.native_language,
            "languageFamily": cu.language_family,
            "originRace": cu.origin_race,
            "foundedYear": cu.founded_year,
            "extinctYear": cu.extinct_year,
            "parentCultureIds": cu.parent_culture_ids,
            "socialValues": cu.social_values,
            "legalSystem": cu.legal_system,
            "architectureStyle": cu.architecture_style,
            "marriageCustom": cu.marriage_custom,
            "funeralTradition": cu.funeral_tradition,
            "culturalTraditions": cu.cultural_traditions,
            "languageId": cu.language_id,
            "familyStructure": cu.family_structure,
            "clothingStyle": cu.clothing_style,
            "cuisineStyle": cu.cuisine_style,
            "artStyle": cu.art_style,
            "musicStyle": cu.music_style,
            "socialHierarchy": cu.social_hierarchy,
            "divergenceCause": cu.divergence_cause,
            "isHybrid": cu.is_hybrid,
            "shiftsCount": cu.shifts_count,
        }
        for cu in world.cultures.values()
    ]

def serialize_languages(world: World, full: bool = True) -> list[dict[str, Any]]:
    rows = [
        {
            "id": lg.id,
            "name": lg.name,
            "familyName": lg.family_name,
            "parentLanguageId": lg.parent_language_id,
            "secondaryParentId": lg.secondary_parent_id,
            "foundedYear": lg.founded_year,
            "extinctYear": lg.extinct_year,
            "evolutionStage": lg.evolution_stage,
            "evolutionGeneration": lg.evolution_generation,
            "isCreole": lg.is_creole,
            "grammar": lg.grammar.to_dict(),
            "naming": lg.naming.to_dict(),
            "lexicon": lg.lexicon,
            "soundShifts": lg.sound_shifts,
            "loanwords": lg.loanwords,
        }
        for lg in sorted(world.languages.values(), key=lambda x: getattr(x, "id", ""))
        if hasattr(lg, "grammar")
    ]
    if not full:
        # The Overview tab lists languages; the heavy linguistic tables stay in static exports only.
        for r in rows:
            for k in ("grammar", "naming", "lexicon", "soundShifts", "loanwords"):
                r.pop(k, None)
    return rows


def serialize_factions(world: World) -> list[dict[str, Any]]:
    """Every non-planar realm, alive or fallen."""
    return [
        {
            "id": f.id,
            "name": f.name,
            "tier": getattr(f.tier, "value", str(f.tier)),
            "governmentType": f.government_type,
            "race": f.race,
            "subraceId": f.subrace_id,
            "rulingHouse": f.ruling_house,
            "capitalSettlementId": f.capital_settlement_id,
            "rulerId": f.ruler_id,
            "ideology": f.ideology,
            "foundedYear": f.founded_year,
            "collapsedYear": f.collapsed_year,
            "alive": f.alive,
        }
        for f in sorted(world.factions.values(), key=lambda x: x.id)
        if not f.is_planar
    ]


def serialize_wars(world: World) -> list[dict[str, Any]]:
    return [
        {
            "id": w.id,
            "attackerFactionId": w.attacker_faction_id,
            "defenderFactionId": w.defender_faction_id,
            "attackerAllies": sorted(w.attacker_allies),
            "defenderAllies": sorted(w.defender_allies),
            "startYear": w.start_year,
            "endYear": w.end_year,
            "outcome": w.outcome,
            "casusBelli": w.casus_belli,
            "casualties": w.casualties,
            "active": w.active,
        }
        for w in sorted(world.wars.values(), key=lambda x: x.id)
    ]


def build_overview(world: World, events: list[EventLog]) -> dict[str, Any]:
    """Everything the visualizer's Notables and Overview panels need, as one JSON-ready dict."""
    return {
        "notables": build_notables(world, events),
        "factions": serialize_factions(world),
        "wars": serialize_wars(world),
        "languages": serialize_languages(world, full=False),
        "nobleHouses": serialize_noble_houses(world),
        "guilds": serialize_guilds(world),
        "arcaneOrders": serialize_arcane_orders(world),
        "cultures": serialize_cultures(world),
        "pantheon": serialize_pantheon(world),
    }
