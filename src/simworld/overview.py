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


def serialize_artifacts(world: World) -> list[dict[str, Any]]:
    return [
        {
            "id": a.id,
            "name": a.name,
            "archetype": a.archetype,
            "isCursed": a.is_cursed,
            "originYear": a.origin_year,
            "creatorName": a.creator_name,
            "creatorRace": a.creator_race,
            "originDeed": a.origin_deed,
            "status": a.status,
            "bonusSummary": a.bonus_summary,
            "timesLooted": a.times_looted,
            "timesBuried": a.times_buried,
            "timesRediscovered": a.times_rediscovered,
            "longestBurialYears": a.longest_burial_years,
            "planarOrigin": getattr(a, "planar_origin", None),
            "history": a.history,
        }
        for a in sorted(world.artifacts.values(), key=lambda x: x.id)
    ]


def serialize_ancient_civilizations(world: World) -> list[dict[str, Any]]:
    return [
        {
            "id": c.id,
            "name": c.name,
            "archetype": c.archetype,
            "raceLabel": c.race_label,
            "riseYear": c.rise_year,
            "fallYear": c.fall_year,
            "fallCause": c.fall_cause,
            "ruinName": c.ruin_name,
            "artifactName": c.artifact_name,
            "languageName": c.language_name,
            "secretId": c.secret_id,
            "secretName": c.secret_name,
            "secretEffect": c.secret_effect,
            "decipherProgress": round(c.decipher_progress, 1),
            "languageDeciphered": c.language_deciphered,
            "decipheredYear": c.deciphered_year,
            "decipheredByName": c.deciphered_by_name,
            "secretUnlocked": c.secret_unlocked,
            "secretUnlockedYear": c.secret_unlocked_year,
            "backfiresCount": c.backfires_count,
        }
        for c in world.ancient_civilizations.values()
    ]


def serialize_ancient_settlements(world: World) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for a in sorted(world.ancient_settlements.values(), key=lambda x: getattr(x, "id", 0)):
        out.append(
            {
                "id": int(getattr(a, "id", 0)),
                "name": str(getattr(a, "name", "")),
                "ancientCivId": str(getattr(a, "ancient_civ_id", "")),
                "role": str(getattr(a, "role", "")),
                "ruinType": getattr(getattr(a, "ruin_type", ""), "value", str(getattr(a, "ruin_type", ""))),
                "biome": getattr(getattr(a, "biome", ""), "value", str(getattr(a, "biome", ""))),
                "x": float(getattr(a, "x", 0.0)),
                "y": float(getattr(a, "y", 0.0)),
                "foundedYear": int(getattr(a, "founded_year", 0)),
                "abandonedYear": int(getattr(a, "abandoned_year", 0)),
                "peakPopulation": int(getattr(a, "peak_population", 0)),
                "abandonmentCause": str(getattr(a, "abandonment_cause", "")),
            }
        )
    return out


def serialize_institutions(world: World) -> list[dict[str, Any]]:
    """Unified list of Political, Religious, and Arcane institutions."""
    out: list[dict[str, Any]] = []

    for f in sorted(world.factions.values(), key=lambda x: x.id):
        if f.is_planar:
            continue
        prof = getattr(f, "political_profile", None)
        if prof is None:
            continue
        cap_id = f.capital_settlement_id
        cap = world.settlements.get(cap_id) if cap_id else None
        for inst in getattr(prof, "institutions", []) or []:
            cat = getattr(inst, "category", "")
            out.append(
                {
                    "id": f"pol-{f.id}-{getattr(inst, 'id', '')}",
                    "kind": "political",
                    "name": str(getattr(inst, "name", "")),
                    "institutionType": getattr(cat, "value", str(cat)),
                    "settlementId": cap_id,
                    "settlementName": cap.name if cap else None,
                    "factionId": f.id,
                    "factionName": f.name,
                    "influence": round(float(getattr(inst, "influence", 0.0)), 1),
                    "prestige": round(float(getattr(inst, "loyalty", 0.0)), 1),
                    "foundedYear": f.founded_year,
                    "active": f.alive,
                    "summary": str(getattr(inst, "summary", "")),
                }
            )

    for r in sorted(world.religious_institutions.values(), key=lambda x: getattr(x, "id", 0)):
        sid = getattr(r, "settlement_id", None)
        s = world.settlements.get(sid) if sid else None
        itype = getattr(r, "institution_type", "")
        deity = world.pantheon.get(getattr(r, "deity_id", ""))
        out.append(
            {
                "id": f"rel-{getattr(r, 'id', 0)}",
                "kind": "religious",
                "name": str(getattr(r, "name", "")),
                "institutionType": getattr(itype, "value", str(itype)),
                "settlementId": sid,
                "settlementName": s.name if s else None,
                "deityName": deity.name if deity else None,
                "sectName": str(getattr(r, "sect_name", "")),
                "leaderTitle": str(getattr(r, "leader_title", "")),
                "prestige": round(float(getattr(r, "prestige", 0.0)), 1),
                "foundedYear": int(getattr(r, "founded_year", 0)),
                "active": bool(getattr(r, "active", True)),
                "summary": str(getattr(r, "notes", "")),
            }
        )

    for a in sorted(world.arcane_institutions.values(), key=lambda x: getattr(x, "id", 0)):
        sid = getattr(a, "settlement_id", None)
        s = world.settlements.get(sid) if sid else None
        itype = getattr(a, "institution_type", "")
        out.append(
            {
                "id": f"arc-{getattr(a, 'id', 0)}",
                "kind": "arcane",
                "name": str(getattr(a, "name", "")),
                "institutionType": getattr(itype, "value", str(itype)),
                "settlementId": sid,
                "settlementName": s.name if s else None,
                "school": str(getattr(a, "school", "")),
                "leaderTitle": str(getattr(a, "headmaster_title", "")),
                "prestige": round(float(getattr(a, "prestige", 0.0)), 1),
                "discoveriesCount": int(getattr(a, "discoveries_count", 0)),
                "foundedYear": int(getattr(a, "founded_year", 0)),
                "active": bool(getattr(a, "active", True)),
                "summary": f"Research capacity {round(float(getattr(a, 'research_capacity', 0.0)), 1)}",
            }
        )

    return out


def serialize_magical_discoveries(world: World, limit: int = 120) -> list[dict[str, Any]]:
    rows = sorted(
        world.magical_discoveries.values(),
        key=lambda d: (int(getattr(d, "tier", 1)), int(getattr(d, "discovered_year", 0))),
        reverse=True,
    )[:limit]
    out: list[dict[str, Any]] = []
    for d in rows:
        sid = getattr(d, "settlement_id", None)
        s = world.settlements.get(sid) if sid else None
        cat = getattr(d, "category", "")
        out.append(
            {
                "id": int(getattr(d, "id", 0)),
                "name": str(getattr(d, "name", "")),
                "category": getattr(cat, "value", str(cat)),
                "school": str(getattr(d, "school", "")),
                "tier": int(getattr(d, "tier", 1)),
                "settlementId": sid,
                "settlementName": s.name if s else None,
                "researcherName": str(getattr(d, "researcher_name", "")),
                "discoveredYear": int(getattr(d, "discovered_year", 0)),
                "effectSummary": str(getattr(d, "effect_summary", "")),
                "isForbidden": bool(getattr(d, "is_forbidden", False)),
                "backlashTriggered": bool(getattr(d, "backlash_triggered", False)),
            }
        )
    return out


def serialize_historical_memories(world: World, limit: int = 120) -> list[dict[str, Any]]:
    rows = sorted(
        world.historical_memories.values(),
        key=lambda m: (int(getattr(m, "recorded_year", 0)), int(getattr(m, "id", 0))),
        reverse=True,
    )[:limit]
    out: list[dict[str, Any]] = []
    for m in rows:
        sid = getattr(m, "holder_settlement_id", None)
        s = world.settlements.get(sid) if sid else None
        kind = getattr(m, "kind", "")
        out.append(
            {
                "id": int(getattr(m, "id", 0)),
                "kind": getattr(kind, "value", str(kind)),
                "subjectName": str(getattr(m, "subject_name", "")),
                "settlementId": sid,
                "settlementName": s.name if s else None,
                "originYear": int(getattr(m, "origin_year", 0)),
                "recordedYear": int(getattr(m, "recorded_year", 0)),
                "accuracy": round(float(getattr(m, "accuracy", 1.0)), 2),
                "distorted": bool(getattr(m, "distorted", False)),
                "narrative": str(getattr(m, "narrative", "")),
                "misinterpretedVersion": getattr(m, "misinterpreted_version", None),
                "linkedEventId": getattr(m, "linked_event_id", None),
            }
        )
    return out


def serialize_historical_consequences(world: World, limit: int = 120) -> list[dict[str, Any]]:
    rows = sorted(
        world.historical_consequences.values(),
        key=lambda c: (int(getattr(c, "year", 0)), int(getattr(c, "id", 0))),
        reverse=True,
    )[:limit]
    out: list[dict[str, Any]] = []
    for c in rows:
        sid = getattr(c, "settlement_id", None)
        fid = getattr(c, "faction_id", None)
        s = world.settlements.get(sid) if sid else None
        f = world.factions.get(fid) if fid else None
        cat = getattr(c, "category", "")
        out.append(
            {
                "id": int(getattr(c, "id", 0)),
                "year": int(getattr(c, "year", 0)),
                "triggerEventId": getattr(c, "trigger_event_id", None),
                "triggerEventType": str(getattr(c, "trigger_event_type", "")),
                "category": getattr(cat, "value", str(cat)),
                "settlementId": sid,
                "settlementName": s.name if s else None,
                "factionId": fid,
                "factionName": f.name if f else None,
                "summary": str(getattr(c, "summary", "")),
                "longTermEffect": str(getattr(c, "long_term_effect", "")),
            }
        )
    return out


def serialize_urban_districts(world: World) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for s in sorted(world.settlements.values(), key=lambda x: x.id):
        for d in getattr(s, "urban_districts", []) or []:
            out.append(
                {
                    "settlementId": s.id,
                    "id": str(getattr(d, "id", "")),
                    "name": str(getattr(d, "name", "")),
                    "districtType": str(getattr(d, "district_type", "")),
                    "buildings": list(getattr(d, "buildings", []) or []),
                    "populationShare": round(float(getattr(d, "population_share", 0.0)), 2),
                    "architectureStyle": str(getattr(d, "architecture_style", "")),
                    "damaged": bool(getattr(d, "damaged", False)),
                }
            )
    return out


def serialize_planar_lords(world: World) -> list[dict[str, Any]]:
    from simworld.ambitions import FLAW_CATALOG, PERSONALITY_TRAIT_CATALOG

    out: list[dict[str, Any]] = []
    for l in sorted(world.planar_lords.values(), key=lambda x: (x.plane, -x.rank_order, x.id)):
        out.append(
            {
                "id": l.id,
                "name": l.name,
                "epithet": l.epithet,
                "plane": l.plane,
                "lordType": l.lord_type,
                "factionAspect": l.faction_aspect,
                "rankOrder": l.rank_order,
                "personalityTraits": [
                    PERSONALITY_TRAIT_CATALOG[t].label if t in PERSONALITY_TRAIT_CATALOG else t
                    for t in l.personality_traits
                ],
                "flaws": [
                    FLAW_CATALOG[f].label if f in FLAW_CATALOG else f
                    for f in l.flaws
                ],
                "ambition": l.ambition,
                "power": round(l.power, 1),
                "status": l.status,
                "contractsBrokered": l.contracts_brokered,
                "soulsClaimed": l.souls_claimed,
                "riftsOrDescentsLed": l.rifts_or_descents_led,
                "history": list(l.history),
            }
        )
    return out


def serialize_soul_contracts(world: World) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for sc in sorted(world.soul_contracts.values(), key=lambda x: (-x.signed_year, x.id)):
        st = world.settlements.get(sc.settlement_id) if sc.settlement_id else None
        out.append(
            {
                "id": sc.id,
                "characterId": sc.character_id,
                "characterName": sc.character_name,
                "house": sc.house,
                "settlementId": sc.settlement_id,
                "settlementName": st.name if st else None,
                "lordId": sc.lord_id,
                "lordName": sc.lord_name,
                "signedYear": sc.signed_year,
                "dueYear": sc.due_year,
                "boonType": sc.boon_type,
                "boonSummary": sc.boon_summary,
                "curseSummary": sc.curse_summary,
                "loopholeDifficulty": round(sc.loophole_difficulty, 2),
                "status": sc.status,
                "resolvedYear": sc.resolved_year,
                "resolutionNote": sc.resolution_note,
            }
        )
    return out


def serialize_celestial_hosts(world: World) -> list[dict[str, Any]]:
    return [
        {
            "id": h.id,
            "x": h.x,
            "y": h.y,
            "descendedYear": h.descended_year,
            "expiresYear": h.expires_year,
            "strength": round(h.strength, 1),
            "riftsClosed": h.rifts_closed,
            "tilesPurified": h.tiles_purified,
            "vassalsLiberated": h.vassals_liberated,
            "active": h.active,
            "lordId": getattr(h, "lord_id", None),
            "lordName": getattr(h, "lord_name", None),
            "aspect": getattr(h, "aspect", "MERCY"),
        }
        for h in sorted(world.celestial_hosts.values(), key=lambda x: (-x.descended_year, x.id))
    ]


def serialize_infernal_pacts(world: World) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for p in sorted(world.infernal_pacts.values(), key=lambda x: (-x.signed_year, x.id)):
        fac = world.factions.get(p.faction_id)
        out.append(
            {
                "id": p.id,
                "factionId": p.faction_id,
                "factionName": fac.name if fac else f"Faction #{p.faction_id}",
                "signedYear": p.signed_year,
                "brokenYear": p.broken_year,
                "active": p.active,
                "lordId": getattr(p, "lord_id", None),
                "lordName": getattr(p, "lord_name", None),
            }
        )
    return out


def serialize_pirate_havens(world: World) -> list[dict[str, Any]]:
    from simworld.ambitions import AMBITION_CATALOG, FLAW_CATALOG, PERSONALITY_TRAIT_CATALOG

    out: list[dict[str, Any]] = []
    for h in sorted(world.pirate_havens.values(), key=lambda x: (0 if x.status in ("ACTIVE", "PRIVATEER") else 1, -x.fleet_strength, x.id)):
        sponsor = world.factions.get(h.sponsor_faction_id) if h.sponsor_faction_id else None
        out.append(
            {
                "id": h.id,
                "name": h.name,
                "x": h.x,
                "y": h.y,
                "foundedYear": h.founded_year,
                "captainName": h.captain_name,
                "captainRace": h.captain_race,
                "captainTraits": [
                    PERSONALITY_TRAIT_CATALOG[t].label if t in PERSONALITY_TRAIT_CATALOG else t
                    for t in h.captain_traits
                ],
                "captainFlaws": [
                    FLAW_CATALOG[f].label if f in FLAW_CATALOG else f
                    for f in h.captain_flaws
                ],
                "captainAmbition": (
                    AMBITION_CATALOG[h.captain_ambition].label
                    if h.captain_ambition in AMBITION_CATALOG
                    else h.captain_ambition
                ),
                "fleetStrength": round(h.fleet_strength, 1),
                "plunder": round(h.plunder, 1),
                "raidsConducted": h.raids_conducted,
                "sponsorFactionId": h.sponsor_faction_id,
                "sponsorFactionName": sponsor.name if sponsor else None,
                "sponsorUntilYear": h.sponsor_until_year,
                "status": h.status,
                "resolvedYear": h.resolved_year,
                "republicSettlementId": h.republic_settlement_id,
                "history": list(h.history),
            }
        )
    return out


def serialize_mercenary_companies(world: World) -> list[dict[str, Any]]:
    from simworld.ambitions import AMBITION_CATALOG, FLAW_CATALOG, PERSONALITY_TRAIT_CATALOG

    out: list[dict[str, Any]] = []
    for mc in sorted(world.mercenary_companies.values(), key=lambda x: (0 if x.status == "HIRED" else 1, -x.strength, x.id)):
        hirer = world.factions.get(mc.hired_by_faction_id) if mc.hired_by_faction_id else None
        home = world.settlements.get(mc.home_settlement_id) if mc.home_settlement_id else None
        princ = world.factions.get(mc.principality_faction_id) if mc.principality_faction_id else None
        out.append(
            {
                "id": mc.id,
                "name": mc.name,
                "motto": mc.motto,
                "foundedYear": mc.founded_year,
                "homeSettlementName": home.name if home else None,
                "captainName": mc.captain_name,
                "captainRace": mc.captain_race,
                "captainTraits": [
                    PERSONALITY_TRAIT_CATALOG[t].label if t in PERSONALITY_TRAIT_CATALOG else t
                    for t in mc.captain_traits
                ],
                "captainFlaws": [
                    FLAW_CATALOG[f].label if f in FLAW_CATALOG else f
                    for f in mc.captain_flaws
                ],
                "captainAmbition": (
                    AMBITION_CATALOG[mc.captain_ambition].label
                    if mc.captain_ambition in AMBITION_CATALOG
                    else mc.captain_ambition
                ),
                "strength": round(mc.strength, 1),
                "reputation": round(mc.reputation, 1),
                "treasury": round(mc.treasury, 1),
                "hiredByFactionId": mc.hired_by_faction_id,
                "hiredByFactionName": hirer.name if hirer else None,
                "hiredWarId": mc.hired_war_id,
                "contractUntilYear": mc.contract_until_year,
                "warsFought": mc.wars_fought,
                "betrayalsCount": mc.betrayals_count,
                "status": mc.status,
                "principalityFactionName": princ.name if princ else None,
                "history": list(mc.history),
            }
        )
    return out


def serialize_great_wonders(world: World) -> list[dict[str, Any]]:
    from simworld.wonders import STAGE_LABELS, WONDER_CATALOG

    out: list[dict[str, Any]] = []
    # Count active builds per archetype so UI can flag contested Wonder Races
    race_counts: dict[str, int] = {}
    for w in world.great_wonders.values():
        if w.status == "UNDER_CONSTRUCTION":
            race_counts[w.archetype_id] = race_counts.get(w.archetype_id, 0) + 1

    for w in sorted(world.great_wonders.values(), key=lambda x: x.id):
        spec = WONDER_CATALOG.get(w.archetype_id)
        out.append(
            {
                "id": w.id,
                "archetypeId": w.archetype_id,
                "archetypeLabel": spec.label if spec else w.archetype_id,
                "name": w.name,
                "category": w.category,
                "isForbidden": bool(spec.is_forbidden) if spec else False,
                "settlementId": w.settlement_id,
                "settlementName": w.settlement_name,
                "factionId": w.faction_id,
                "factionName": w.faction_name,
                "founderHouse": w.founder_house,
                "x": w.x,
                "y": w.y,
                "status": w.status,
                "stage": w.stage,
                "stageLabel": STAGE_LABELS.get(w.stage, "Foundation"),
                "progress": round(w.progress, 1),
                "repairProgress": round(w.repair_progress, 1),
                "startedYear": w.started_year,
                "completedYear": w.completed_year,
                "ruinedYear": w.ruined_year,
                "ruinedBy": w.ruined_by,
                "generationsSpan": w.generations_span,
                "builders": list(w.builders),
                "timesCaptured": w.times_captured,
                "timesSabotaged": w.times_sabotaged,
                "timesRestored": w.times_restored,
                "prestigeValue": round(w.prestige_value, 1),
                "bonusSummary": w.bonus_summary,
                "contestedRace": w.status == "UNDER_CONSTRUCTION" and race_counts.get(w.archetype_id, 0) > 1,
                "history": list(w.history),
            }
        )
    return out


def serialize_world_councils(world: World) -> list[dict[str, Any]]:
    return [
        {
            "id": c.id,
            "councilType": c.council_type,
            "name": c.name,
            "year": c.year,
            "hostSettlementId": c.host_settlement_id,
            "hostSettlementName": c.host_settlement_name,
            "hostX": c.host_x,
            "hostY": c.host_y,
            "convenerFactionId": c.convener_faction_id,
            "convenerFactionName": c.convener_faction_name,
            "triggerReason": c.trigger_reason,
            "targetFactionId": c.target_faction_id,
            "targetFactionName": c.target_faction_name,
            "ayes": list(c.ayes),
            "nays": list(c.nays),
            "abstains": list(c.abstains),
            "passed": c.passed,
            "treatyId": c.treaty_id,
            "outcomeSummary": c.outcome_summary,
        }
        for c in sorted(world.world_councils.values(), key=lambda x: x.id, reverse=True)
    ]


def serialize_multilateral_treaties(world: World) -> list[dict[str, Any]]:
    return [
        {
            "id": tr.id,
            "councilId": tr.council_id,
            "treatyType": tr.treaty_type,
            "name": tr.name,
            "signedYear": tr.signed_year,
            "expiresYear": tr.expires_year,
            "hostSettlementId": tr.host_settlement_id,
            "hostSettlementName": tr.host_settlement_name,
            "targetFactionId": tr.target_faction_id,
            "targetFactionName": tr.target_faction_name,
            "signatoryFactionIds": list(tr.signatory_faction_ids),
            "signatoryNames": list(tr.signatory_names),
            "violatorFactionIds": list(tr.violator_faction_ids),
            "violatorNames": list(tr.violator_names),
            "effectSummary": tr.effect_summary,
            "active": tr.active,
            "enforcementWars": tr.enforcement_wars,
            "history": list(tr.history),
        }
        for tr in sorted(world.multilateral_treaties.values(), key=lambda x: (x.active, x.id), reverse=True)
    ]


def serialize_vampire_covens(world: World) -> list[dict[str, Any]]:
    return [
        {
            "id": cv.id,
            "name": cv.name,
            "bloodlineHouse": cv.bloodline_house,
            "lordCharacterId": cv.lord_character_id,
            "lordName": cv.lord_name,
            "settlementId": cv.settlement_id,
            "settlementName": cv.settlement_name,
            "x": cv.x,
            "y": cv.y,
            "foundedYear": cv.founded_year,
            "exposedYear": cv.exposed_year,
            "purgedYear": cv.purged_year,
            "masqueradeSuspicion": round(cv.masquerade_suspicion, 1),
            "power": round(cv.power, 1),
            "memberNames": list(cv.member_names),
            "feedingsCount": cv.feedings_count,
            "status": cv.status,
            "history": list(cv.history),
        }
        for cv in sorted(world.vampire_covens.values(), key=lambda x: (x.status != "PURGED", x.id), reverse=True)
    ]


def serialize_lycan_packs(world: World) -> list[dict[str, Any]]:
    return [
        {
            "id": pk.id,
            "name": pk.name,
            "variant": pk.variant,
            "biome": pk.biome,
            "x": pk.x,
            "y": pk.y,
            "foundedYear": pk.founded_year,
            "purgedYear": pk.purged_year,
            "alphaName": pk.alpha_name,
            "alphaRace": pk.alpha_race,
            "strength": round(pk.strength, 1),
            "rampagesCount": pk.rampages_count,
            "infectedCount": pk.infected_count,
            "holdSettlementId": pk.hold_settlement_id,
            "holdSettlementName": pk.hold_settlement_name,
            "status": pk.status,
            "history": list(pk.history),
        }
        for pk in sorted(world.lycan_packs.values(), key=lambda x: (x.status != "PURGED", x.id), reverse=True)
    ]


def serialize_hunter_orders(world: World) -> list[dict[str, Any]]:
    return [
        {
            "id": ho.id,
            "name": ho.name,
            "headquartersSettlementId": ho.headquarters_settlement_id,
            "headquartersName": ho.headquarters_name,
            "foundedYear": ho.founded_year,
            "grandmasterName": ho.grandmaster_name,
            "zeal": round(ho.zeal, 1),
            "vampiresSlain": ho.vampires_slain,
            "lycansSlain": ho.lycans_slain,
            "covensPurged": ho.covens_purged,
            "packsPurged": ho.packs_purged,
            "curesPerformed": ho.cures_performed,
            "active": ho.active,
            "history": list(ho.history),
        }
        for ho in sorted(world.hunter_orders.values(), key=lambda x: (x.active, x.id), reverse=True)
    ]


def serialize_terrain_scars(world: World) -> list[dict[str, Any]]:
    return [
        {
            "id": sc.id,
            "scarType": sc.scar_type,
            "name": sc.name,
            "x": round(sc.x, 2),
            "y": round(sc.y, 2),
            "radius": round(sc.radius, 2),
            "createdYear": sc.created_year,
            "causeSummary": sc.cause_summary,
            "mutatedBiome": sc.mutated_biome,
            "tilesMutated": sc.tiles_mutated,
            "casualties": sc.casualties,
            "healable": sc.healable,
            "healedFraction": round(sc.healed_fraction, 3),
            "landmarkId": sc.landmark_id,
        }
        for sc in sorted(world.terrain_scars.values(), key=lambda x: (x.created_year, x.id))
    ]


def serialize_map_landmarks(world: World) -> list[dict[str, Any]]:
    return [
        {
            "id": lm.id,
            "kind": lm.kind,
            "origin": lm.origin,
            "name": lm.name,
            "x": round(lm.x, 2),
            "y": round(lm.y, 2),
            "createdYear": lm.created_year,
            "biome": lm.biome,
            "description": lm.description,
            "localBonusSummary": lm.local_bonus_summary,
            "leyBonus": round(lm.ley_bonus, 3),
            "mineralBonus": round(lm.mineral_bonus, 3),
            "defenseBonus": round(lm.defense_bonus, 3),
            "prestigeBonus": round(lm.prestige_bonus, 3),
            "scarId": lm.scar_id,
            "relatedSettlementName": lm.related_settlement_name,
        }
        for lm in sorted(world.map_landmarks.values(), key=lambda x: (x.origin != "NATURAL", x.created_year, x.id))
    ]


def build_overview(world: World, events: list[EventLog]) -> dict[str, Any]:
    """Everything the visualizer's Notables, Overview, Inspector, and Era panels need, as one JSON-ready dict."""
    from simworld.extractor import extract_dynamic_ages_from_events

    return {
        "ages": extract_dynamic_ages_from_events(events, max(1, world.year)),
        "notables": build_notables(world, events),
        "factions": serialize_factions(world),
        "wars": serialize_wars(world),
        "languages": serialize_languages(world, full=False),
        "nobleHouses": serialize_noble_houses(world),
        "guilds": serialize_guilds(world),
        "arcaneOrders": serialize_arcane_orders(world),
        "cultures": serialize_cultures(world),
        "pantheon": serialize_pantheon(world),
        "artifacts": serialize_artifacts(world),
        "ancientCivilizations": serialize_ancient_civilizations(world),
        "ancientSettlements": serialize_ancient_settlements(world),
        "institutions": serialize_institutions(world),
        "discoveries": serialize_magical_discoveries(world),
        "memories": serialize_historical_memories(world),
        "consequences": serialize_historical_consequences(world),
        "urbanDistricts": serialize_urban_districts(world),
        "planarLords": serialize_planar_lords(world),
        "soulContracts": serialize_soul_contracts(world),
        "celestialHosts": serialize_celestial_hosts(world),
        "infernalPacts": serialize_infernal_pacts(world),
        "pirateHavens": serialize_pirate_havens(world),
        "mercenaryCompanies": serialize_mercenary_companies(world),
        "greatWonders": serialize_great_wonders(world),
        "worldCouncils": serialize_world_councils(world),
        "multilateralTreaties": serialize_multilateral_treaties(world),
        "vampireCovens": serialize_vampire_covens(world),
        "lycanPacks": serialize_lycan_packs(world),
        "hunterOrders": serialize_hunter_orders(world),
        "terrainScars": serialize_terrain_scars(world),
        "mapLandmarks": serialize_map_landmarks(world),
        "rifts": [
            {
                "id": r.id,
                "x": r.x,
                "y": r.y,
                "openedYear": r.opened_year,
                "closedYear": r.closed_year,
                "lordName": getattr(r, "lord_name", None),
            }
            for r in world.abyssal_rifts.values()
        ],
        "deadMagicZones": [
            {
                "id": d.id,
                "x": d.x,
                "y": d.y,
                "radius": d.radius,
                "createdYear": d.created_year,
                "expiresYear": d.expires_year,
                "originName": d.origin_name,
            }
            for d in world.dead_magic_zones.values()
        ],
        "leyLines": [
            {"id": ll.id, "name": ll.name, "points": ll.points, "power": ll.power}
            for ll in world.ley_lines
        ],
        "leyNexuses": [
            {"x": nx, "y": ny, "name": nname}
            for nx, ny, nname in world.ley_nexuses
        ],
        "wildMagicZones": [
            {
                "id": z.id,
                "x": z.x,
                "y": z.y,
                "radius": z.radius,
                "createdYear": z.created_year,
                "expiresYear": z.expires_year,
                "originName": z.origin_name,
                "surgesCount": z.surges_count,
            }
            for z in sorted(world.wild_magic_zones.values(), key=lambda x: x.id)
        ],
    }
