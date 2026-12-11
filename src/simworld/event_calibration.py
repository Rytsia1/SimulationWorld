"""Centralized Event Impact Calibration & Crisis Pacing Rules.

Ensures a disciplined 1-10 historical impact scale across all 60+ simulation
subsystems so routine activity stays at impact 2-5, regional shifts sit at 6-7,
major turning points sit at 8, and truly rare world-shattering moments occupy 9-10.
"""

from __future__ import annotations

import re

# Target (min_impact, max_impact, default_offset) rules per event_type.
# When an event is emitted with raw_score, calibrate_impact_score() applies
# the offset and clamps into [min_impact, max_impact], preserving contextual
# differentiation (e.g. massive battle vs minor battle, legendary quest vs routine).
EVENT_IMPACT_BANDS: dict[str, tuple[int, int, int]] = {
    # --- Routine & ambient world activity (2-4) ---
    "SUCCESSION": (2, 4, 0),
    "BUILDING_CONSTRUCTED": (2, 4, -2),
    "BUILDING_DESTROYED": (3, 4, -2),
    "ARCHIVE_BUILT": (3, 4, -2),
    "FORTRESS_COMPLETED": (3, 4, -2),
    "REGENCY_BEGUN": (3, 4, -2),
    "TRADE_ROUTE_RESTORED": (3, 4, -3),
    "TRADE_ROUTE_ESTABLISHED": (3, 4, -2),
    "TRADE_EMBARGO": (4, 5, -2),
    "TRADE_PACT_SIGNED": (4, 5, -1),
    "QUEST_POSTED": (3, 4, -3),
    "QUEST_EXPIRED": (2, 3, -3),
    "PARTY_FORMED": (3, 4, -3),
    "WAR_RAID": (3, 4, -2),
    "ECONOMIC_MIGRATION": (3, 4, -2),
    "OVERSEAS_MIGRATION_DEPARTED": (3, 4, -2),
    "MAGE_MIGRATION": (3, 4, -2),
    "REFUGEE_STRAIN": (3, 4, -2),
    "CULTURAL_EXCHANGE": (3, 5, -2),
    "HISTORY_MISINTERPRETED": (3, 4, -2),
    "SETTLEMENT_DECLINED": (3, 4, -2),
    "WILD_MAGIC_ZONE_CALMED": (3, 4, -2),
    "EXPEDITION_LOST": (4, 5, -1),
    "ASSASSINATION_FOILED": (4, 5, -1),
    "LEGACY_TRADITION_FOUNDED": (4, 5, -1),
    "COMMON_THREAT_THAW": (4, 5, -1),
    "REFUGEES_TURNED_AWAY": (4, 5, -1),
    "CHARACTER_CHANGED": (4, 5, 0),
    "TRAIT_EVENT": (4, 5, 0),
    "AMBITION_MILESTONE": (4, 5, 0),
    "PIRATE_RAID": (4, 6, 0),
    "MERCENARY_HIRED": (4, 5, 0),

    # --- Regional & notable developments (4-6) ---
    "ARCANE_BREAKTHROUGH": (3, 5, -2),
    "MAGICAL_DISCOVERY_MADE": (4, 5, -1),
    "RELIC_DISCOVERED": (4, 5, -1),
    "WILD_MAGIC_SURGE": (4, 5, -2),
    "TRADE_ROUTE_DISRUPTED": (4, 5, -3),
    "TRADE_ROUTE_BLOCKED": (4, 5, -2),
    "QUEST_ESCALATED": (4, 5, -2),
    "QUEST_COMPLETED": (4, 7, -2),
    "DUNGEON_DELVED": (4, 5, -1),
    "SHADOW_CELL_PURGED": (4, 5, -2),
    "ZHENTARIM_SMUGGLING": (4, 5, -2),
    "ZHENTARIM_SABOTAGE": (5, 6, -1),
    "HARPER_SABOTAGE": (5, 6, -1),
    "HARPER_RESCUE": (5, 6, -1),
    "SETTLEMENT_UPGRADED": (4, 5, -1),
    "COLONY_FOUNDED": (5, 6, -1),
    "PEACE_TREATY": (5, 6, -2),
    "ALLIANCE_FORMED": (5, 6, -1),
    "ALLIANCE_BROKEN": (5, 6, -1),
    "MARRIAGE_ALLIANCE": (4, 5, -2),
    "HOUSE_RIVALRY": (4, 5, -2),
    "DYNASTY_EXTINCT": (5, 6, -1),
    "DYNASTY_EMERGED": (5, 6, -1),
    "GOVERNMENT_REFORMED": (5, 6, -1),
    "WAR_CONSEQUENCE_BORDER_SHIFT": (5, 6, -2),
    "REFUGEE_EXODUS": (4, 5, -2),
    "PERSECUTION_EXODUS": (5, 6, -2),
    "HISTORICAL_LEGEND_BORN": (5, 6, -2),
    "HERO_RETIRED": (5, 6, -3),
    "PARTY_TPK": (5, 6, -2),
    "GUILD_LEVERAGE": (5, 6, -2),
    "GUILD_ALLIANCE": (4, 5, -1),
    "GUILD_FOUNDED": (5, 6, -1),
    "GUILD_WAR": (5, 6, -1),
    "GUILD_DEFIANCE": (6, 7, -1),
    "FAUNA_DOMESTICATED": (5, 6, -3),
    "ECOLOGICAL_CASCADE": (5, 6, -1),
    "MAGICAL_MUTATION": (4, 5, -1),
    "CLIMATE_SHIFT_STRESS": (5, 6, -1),
    "COASTAL_STORM": (5, 6, -2),
    "TUNDRA_BLIZZARD": (5, 6, -2),
    "APEX_RAMPAGE": (5, 6, -2),
    "PLAGUE_OUTBREAK": (5, 6, -1),
    "PORT_PLAGUE": (5, 6, -2),
    "ARCANE_INSTITUTION_FOUNDED": (5, 6, -1),
    "RELIGIOUS_INSTITUTION_FOUNDED": (5, 6, -1),
    "MAGICAL_ACADEMY_FOUNDED": (5, 6, -2),
    "PILGRIMAGE_SITE_CONSECRATED": (5, 6, -2),
    "DOCTRINE_VARIATION_FORMED": (5, 6, -1),
    "CULTURE_SHIFTED": (5, 6, -1),
    "CULTURE_DIVERGED": (6, 7, -1),
    "ANCIENT_LANGUAGE_FORGOTTEN": (5, 6, -1),
    "ANCIENT_INSCRIPTION_FOUND": (5, 6, -1),
    "THALASSOCRACY_RISES": (5, 6, -1),
    "FIRST_CONTACT": (6, 7, -1),
    "CONTINENT_DISCOVERED": (6, 7, -1),
    "DUNGEON_FORMED": (5, 6, -1),
    "REALM_ELEVATED": (6, 7, -1),
    "FAITH_CONVERTED": (5, 6, -1),
    "SUCCESSION_DISPUTE": (6, 7, -1),
    "FORBIDDEN_EXPERIMENT_CONDUCTED": (6, 7, -2),
    "LICH_RITUAL_FAILED": (6, 7, -1),
    "DRAGONBOND_FAILED": (5, 7, -1),
    "DEAD_MAGIC_ZONE_HEALED": (5, 6, -1),
    "CELESTIAL_HOST_ASCENDED": (6, 7, -1),
    "FLAW_CRISIS": (5, 7, 0),
    "AMBITION_BACKFIRE": (6, 7, 0),
    "ABYSSAL_MUTATION": (5, 6, 0),
    "ANGELIC_SANCTUARY": (5, 6, 0),
    "SOUL_CONTRACT_SIGNED": (5, 7, 0),
    "SOUL_CONTRACT_LOOPHOLE": (5, 7, 0),
    "SOUL_CONTRACT_REDEEMED": (6, 7, 0),
    "DEMON_CULT_AWAKENED": (6, 7, 0),
    "ANGELIC_CHAMPION_BLESSED": (6, 7, 0),
    "PIRATE_HAVEN_FOUNDED": (5, 6, 0),
    "PRIVATEER_COMMISSIONED": (5, 6, 0),
    "PIRATE_HAVEN_PURGED": (6, 7, 0),
    "WONDER_STARTED": (5, 6, 0),
    "WONDER_UNREST": (4, 6, 0),
    "WONDER_SABOTAGED": (5, 7, 0),
    "WONDER_RACE_LOST": (5, 7, 0),
    "WONDER_REPAIRED": (5, 6, 0),
    "TREATY_EXPIRED": (4, 5, 0),
    "COUNCIL_DEADLOCKED": (5, 6, 0),
    "COUNCIL_CONVENED": (6, 7, 0),
    "VAMPIRE_EMBRACED": (4, 5, 0),
    "LUNAR_RAMPAGE": (4, 6, 0),
    "VAMPIRE_TURNED": (5, 6, 0),
    "LYCANTHROPE_OUTBREAK": (5, 6, 0),
    "LYCANTHROPE_CURSED": (5, 6, 0),
    "AFFLICTION_CURED": (5, 6, 0),
    "HUNTER_ORDER_FOUNDED": (5, 6, 0),

    # --- Major kingdom / continental shifts (6-8) ---
    "WAR_DECLARED": (6, 7, -1),
    "TRADE_WAR_DECLARED": (6, 7, -1),
    "TRADE_SUPPLY_SHOCK": (5, 6, -2),
    "MAJOR_BATTLE": (6, 8, -2),
    "ARCHIVE_BURNED": (5, 7, -2),
    "CITY_SACKED": (7, 8, -1),
    "FACTION_COLLAPSED": (6, 8, 0),
    "CIVIL_WAR_SECESSION": (7, 8, -1),
    "CORPSE_BOMB_OUTBREAK": (6, 7, -2),
    "DRAGON_MIGRATION": (6, 7, -1),
    "DRAGON_MIGRATION_BURN": (7, 8, -1),
    "ASH_WINTER_BLIGHT": (7, 8, 0),
    "CONTINENTAL_PLAGUE": (7, 8, 0),
    "DYNASTIC_COUP": (7, 8, -1),
    "AMBITIOUS_USURPATION": (7, 8, 0),
    "AMBITION_FULFILLED": (7, 9, 0),
    "DRAGON_SLAIN": (7, 9, 0),
    "RELIC_HOARD_COMPLETED": (7, 9, 0),
    "SOUL_COLLECTED": (6, 8, 0),
    "CAMBION_WARLORD_BORN": (6, 8, 0),
    "FALLEN_ZEALOT_TYRANT": (7, 8, 0),
    "ARCHDEVIL_COUP": (6, 8, 0),
    "ABYSSAL_CIVIL_WAR": (6, 8, 0),
    "DIVINE_TYRANNY_IMPOSED": (7, 8, 0),
    "ARCHANGEL_FALLEN": (8, 9, 0),
    "PLANAR_ARTIFACT_FORGED": (8, 9, 0),
    "PIRATE_REPUBLIC_FOUNDED": (7, 8, 0),
    "MERCENARY_BETRAYAL": (6, 8, 0),
    "MERCENARY_CITY_SEIZED": (7, 8, 0),
    "WONDER_CAPTURED": (7, 8, 0),
    "WONDER_RESTORED": (7, 8, 0),
    "WONDER_COMPLETED": (8, 9, 0),
    "WONDER_RAZED": (8, 9, 0),
    "TREATY_RATIFIED": (7, 8, 0),
    "TREATY_VIOLATED": (7, 8, 0),
    "COUNCIL_ENFORCEMENT_WAR": (7, 8, 0),
    "PARTITION_STATE_LIBERATED": (7, 8, 0),
    "VAMPIRE_EXPOSED": (7, 8, 0),
    "NIGHT_COURT_PROCLAIMED": (7, 8, 0),
    "LYCAN_HOLD_CLAIMED": (7, 8, 0),
    "TERRAIN_MUTATED": (7, 9, 0),
    "LANDMARK_FORGED": (6, 8, 0),
    "SUPERNATURAL_CLASH": (6, 8, 0),
    "VAMPIRE_SLAIN": (7, 8, 0),
    "LYCAN_PACK_PURGED": (6, 7, 0),
    "REGENT_USURPATION": (7, 8, -1),
    "COURT_ASSASSINATION": (7, 8, -1),
    "GUILD_ASSASSINATION": (7, 8, -1),
    "INHERITANCE_CLAIMED": (7, 8, -1),
    "CULTURE_HYBRIDIZED": (7, 8, -1),
    "FAITH_SCHISM": (7, 8, -1),
    "HOLY_WAR_DECLARED": (7, 8, -1),
    "ARCANE_ORDER_FOUNDED": (7, 8, -1),
    "WILD_MAGIC_ZONE_FORMED": (7, 8, -1),
    "EMERGENT_RACE_BORN": (7, 8, -1),
    "HYBRID_SETTLEMENT_FOUNDED": (7, 8, -1),
    "SPECIES_EXTINCT": (7, 8, -1),
    "INFERNAL_PACT_SIGNED": (7, 8, -1),
    "PACT_BROKEN": (7, 8, -1),
    "BLOOD_WAR_CLASH": (7, 8, -1),
    "BLOOD_WAR_TRUCE": (7, 8, -1),
    "APOCALYPTIC_CULT_BORN": (7, 8, -1),
    "CULT_WHISPER": (6, 7, -2),
    "ENCLAVE_INTERVENTION": (7, 8, -1),
    "LAND_PURIFIED": (7, 8, -1),
    "DIVINE_CHOSEN_ANOINTED": (7, 8, -1),
    "ZHENTARIM_MERCENARIES": (6, 7, -2),
    "ARTIFACT_LOOTED": (7, 8, -1),
    "ANCIENT_CURSE_BACKFIRE": (7, 8, -1),
    "LANGUAGE_DECIPHERED": (7, 8, -1),
    "ABYSSAL_RIFT_CLOSED": (8, 8, -2),

    # --- Historic / Era-Defining Turning Points (8-10) ---
    "HUMAN_ARRIVAL": (9, 9, 0),
    "SETTLEMENT_RAZED": (8, 9, -1),
    "MAGICAL_CATASTROPHE": (8, 9, -1),
    "DEAD_MAGIC_ZONE_FORMED": (8, 9, -1),
    "DEITY_FALLEN": (8, 9, -1),
    "DEITY_ASCENDED": (9, 10, 0),
    "CELESTIAL_HOST_DESCENDED": (8, 9, 0),
    "ELDER_WYRM_SURGE": (8, 9, 0),
    "ARTIFACT_FORGED": (8, 9, 0),
    "MYTHAL_WOVEN": (9, 9, 0),
    "MYTHAL_SHATTERED": (9, 9, 0),
    "ANCIENT_SECRET_UNLOCKED": (8, 9, -1),
    "TECH_REDISCOVERED": (8, 9, -1),
    "TECH_LOST": (9, 10, 0),
    "ABYSSAL_RIFT_OPENED": (9, 10, 0),
    "DRAGONBOND_FORGED": (10, 10, 0),
    "DRAGONBOND_LOST": (9, 9, 0),
    "LICH_ASCENSION": (9, 10, 0),
    "ANTI_LICH_CRUSADE": (8, 9, 0),
    "SPELLPLAGUE_TRIGGERED": (10, 10, 0),
    "SPELLPLAGUE_ENDED": (8, 9, 0),
    "EXTINCTION": (10, 10, 0),
}

# Pacing cooldowns (in years) for high-spam crisis systems.
CRISIS_WORLD_COOLDOWN_YEARS: dict[str, int] = {
    "ABYSSAL_RIFT_OPENED": 90,
    "CORPSE_BOMB_OUTBREAK": 10,
}

CRISIS_CITY_COOLDOWN_YEARS: dict[str, int] = {
    "TRADE_SUPPLY_SHOCK": 12,
    "ARCHIVE_BURNED": 20,
    "CORPSE_BOMB_OUTBREAK": 35,
}

_CASUALTY_RE = re.compile(r"(\d[\d,]*)\s+(?:soldiers?|lives?|dead|casualties|slain|fallen)", re.IGNORECASE)


def _extract_casualties(summary: str) -> int:
    m = _CASUALTY_RE.search(summary)
    if not m:
        return 0
    try:
        return int(m.group(1).replace(",", ""))
    except ValueError:
        return 0


def calibrate_impact_score(event_type: str, raw_score: int, summary: str = "") -> int:
    """Map a subsystem's raw impact score onto the calibrated 1-10 historical scale."""
    clamped_raw = max(1, min(10, int(raw_score)))
    band = EVENT_IMPACT_BANDS.get(event_type)
    if band is None:
        # Unregistered events gently compress 8-9 -> 7-8 unless explicitly 10
        if clamped_raw in (8, 9):
            return clamped_raw - 1
        return clamped_raw

    lo, hi, offset = band
    adjusted = clamped_raw + offset

    # Contextual differentiation for key variable-severity events
    if event_type == "MAJOR_BATTLE":
        casualties = _extract_casualties(summary)
        if casualties >= 1200:
            adjusted = 8
        elif casualties >= 450:
            adjusted = 7
        else:
            adjusted = 6
    elif event_type == "QUEST_COMPLETED":
        low = summary.lower()
        if any(k in low for k in ("abyssal", "rift", "lich", "dragon", "ancient", "artifact")):
            adjusted = 7
        elif any(k in low for k in ("dungeon", "cult", "fiend", "warlord")):
            adjusted = 6
        else:
            adjusted = 5
    elif event_type == "ARCHIVE_BURNED":
        low = summary.lower()
        if "grand citadel" in low:
            adjusted = 7
        elif "great library" in low:
            adjusted = 6
        else:
            adjusted = 5
    elif event_type == "TRADE_SUPPLY_SHOCK":
        low = summary.lower()
        if "unrest 8" in low or "unrest 9" in low or "unrest 100" in low:
            adjusted = 6
        else:
            adjusted = 5
    elif event_type == "FACTION_COLLAPSED":
        low = summary.lower()
        if "empire" in low or "hegemony" in low:
            adjusted = 8
        elif "kingdom" in low:
            adjusted = 7
        else:
            adjusted = 6
    elif event_type == "SETTLEMENT_RAZED":
        low = summary.lower()
        if "capital" in low or "citadel" in low or "metropolis" in low:
            adjusted = 9
        else:
            adjusted = 8

    return max(1, min(10, max(lo, min(hi, adjusted))))
