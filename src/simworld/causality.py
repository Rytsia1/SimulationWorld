"""Historical Causality System: O(1) Cross-Subsystem Causal Tracking & Domino Chain Resolution."""

from __future__ import annotations

from simworld.models import EventLog

MAX_CHAIN_DEPTH = 14

# Mapping: downstream event_type -> prioritized list of (upstream_type, relation_label, max_gap_years, prefer_same_city)
_CAUSAL_RULES: dict[str, tuple[tuple[str, str, int, bool], ...]] = {
    # --- Warfare & Geopolitics ---
    "WAR_DECLARED": (
        ("SUCCESSION_DISPUTE", "ESCALATED_FROM", 3, True),
        ("AMBITIOUS_USURPATION", "PROVOKED_BY", 10, False),
        ("FLAW_CRISIS", "PROVOKED_BY", 12, False),
        ("TRADE_SUPPLY_SHOCK", "PROVOKED_BY", 10, True),
        ("HOUSE_RIVALRY", "SPARKED_BY", 15, False),
        ("COURT_ASSASSINATION", "PROVOKED_BY", 10, False),
        ("FAITH_SCHISM", "IGNITED_BY", 20, False),
        ("APOCALYPTIC_CULT_BORN", "LAUNCHED_AGAINST", 25, False),
    ),
    "MAJOR_BATTLE": (
        ("WAR_DECLARED", "FOUGHT_IN", 25, False),
        ("TRADE_WAR_DECLARED", "FOUGHT_IN", 25, False),
        ("HOLY_WAR_DECLARED", "FOUGHT_IN", 25, False),
        ("ANTI_LICH_CRUSADE", "FOUGHT_IN", 25, False),
    ),
    "CITY_SACKED": (
        ("MAJOR_BATTLE", "FOLLOWED_BATTLE", 4, True),
        ("WAR_DECLARED", "CONSEQUENCE_OF", 25, False),
        ("TRADE_WAR_DECLARED", "CONSEQUENCE_OF", 25, False),
        ("HOLY_WAR_DECLARED", "CONSEQUENCE_OF", 25, False),
    ),
    "PEACE_TREATY": (
        ("CITY_SACKED", "CONCLUDED_AFTER", 15, False),
        ("MAJOR_BATTLE", "CONCLUDED_AFTER", 15, False),
        ("WAR_DECLARED", "CONCLUDED", 35, False),
    ),
    "FACTION_COLLAPSED": (
        ("SETTLEMENT_RAZED", "COLLAPSED_AFTER", 5, True),
        ("CITY_SACKED", "COLLAPSED_AFTER", 5, True),
        ("WAR_DECLARED", "DESTROYED_IN", 25, False),
    ),
    # --- Trade Routes & Economic Dominoes ---
    "TRADE_ROUTE_DISRUPTED": (
        ("PIRATE_RAID", "PLUNDERED_BY", 3, True),
        ("CITY_SACKED", "DISRUPTED_BY", 4, True),
        ("SETTLEMENT_RAZED", "DISRUPTED_BY", 4, True),
        ("TRADE_ROUTE_BLOCKED", "BLOCKADED_BY", 8, True),
        ("WAR_DECLARED", "DISRUPTED_BY", 8, False),
        ("ABYSSAL_RIFT_OPENED", "DISRUPTED_BY", 10, False),
        ("APEX_RAMPAGE", "DISRUPTED_BY", 8, True),
        ("DRAGON_MIGRATION_BURN", "DISRUPTED_BY", 6, True),
    ),
    "TRADE_SUPPLY_SHOCK": (
        ("TRADE_ROUTE_DISRUPTED", "TRIGGERED_BY", 6, True),
        ("TRADE_ROUTE_BLOCKED", "TRIGGERED_BY", 8, True),
    ),
    "TRADE_WAR_DECLARED": (
        ("TRADE_SUPPLY_SHOCK", "ESCALATED_FROM", 8, True),
        ("TRADE_ROUTE_DISRUPTED", "ESCALATED_FROM", 8, True),
    ),
    "ZHENTARIM_SMUGGLING": (
        ("TRADE_SUPPLY_SHOCK", "EXPLOITED", 8, True),
        ("TRADE_ROUTE_DISRUPTED", "EXPLOITED", 8, True),
    ),
    "TRADE_ROUTE_RESTORED": (
        ("QUEST_COMPLETED", "REOPENED_BY", 5, False),
        ("PEACE_TREATY", "REOPENED_AFTER", 8, False),
        ("TRADE_ROUTE_DISRUPTED", "RECOVERED_FROM", 30, True),
    ),
    # --- Migration, Refugees & Cultural Consequences ---
    "REFUGEE_EXODUS": (
        ("CITY_SACKED", "FLED_FROM", 2, False),
        ("SETTLEMENT_RAZED", "FLED_FROM", 2, False),
        ("DRAGON_MIGRATION_BURN", "FLED_FROM", 2, False),
        ("PORT_PLAGUE", "FLED_FROM", 2, False),
        ("TUNDRA_BLIZZARD", "FLED_FROM", 2, False),
        ("ABYSSAL_RIFT_OPENED", "FLED_FROM", 5, False),
        ("SPELLPLAGUE_TRIGGERED", "FLED_FROM", 5, False),
        ("MAGICAL_CATASTROPHE", "FLED_FROM", 3, False),
        ("TRADE_SUPPLY_SHOCK", "FLED_CRISIS", 5, False),
        ("WAR_DECLARED", "FLED_WAR", 8, False),
    ),
    "REFUGEE_STRAIN": (
        ("REFUGEE_EXODUS", "STRAINED_BY", 2, True),
        ("PERSECUTION_EXODUS", "STRAINED_BY", 2, True),
    ),
    "REFUGEES_TURNED_AWAY": (
        ("REFUGEE_STRAIN", "REJECTED_DUE_TO", 15, True),
        ("CITY_SACKED", "FLED_FROM", 2, False),
        ("SETTLEMENT_RAZED", "FLED_FROM", 2, False),
        ("DRAGON_MIGRATION_BURN", "FLED_FROM", 2, False),
        ("TRADE_SUPPLY_SHOCK", "FLED_CRISIS", 5, False),
    ),
    "PERSECUTION_EXODUS": (
        ("DIVINE_TYRANNY_IMPOSED", "FLED_TYRANNY", 30, True),
        ("FALLEN_ZEALOT_TYRANT", "FLED_TYRANNY", 30, True),
        ("REFUGEE_STRAIN", "BACKLASH_FROM", 15, False),
        ("APOCALYPTIC_CULT_BORN", "FLED_FANATICISM", 40, False),
        ("FAITH_SCHISM", "FLED_PERSECUTION", 30, False),
        ("HOLY_WAR_DECLARED", "FLED_CRUSADE", 25, False),
    ),
    "ECONOMIC_MIGRATION": (
        ("TRADE_SUPPLY_SHOCK", "DRIVEN_BY", 10, False),
        ("SETTLEMENT_UPGRADED", "DRAWN_BY", 25, True),
        ("BUILDING_CONSTRUCTED", "DRAWN_BY", 25, True),
    ),
    "CULTURAL_EXCHANGE": (
        ("REFUGEE_EXODUS", "SPARKED_BY", 2, True),
        ("ECONOMIC_MIGRATION", "SPARKED_BY", 2, True),
        ("PERSECUTION_EXODUS", "SPARKED_BY", 2, True),
    ),
    "CULTURE_HYBRIDIZED": (
        ("CULTURAL_EXCHANGE", "SYNTHESIZED_FROM", 250, True),
        ("REFUGEE_EXODUS", "SYNTHESIZED_FROM", 250, True),
        ("ECONOMIC_MIGRATION", "SYNTHESIZED_FROM", 250, True),
    ),
    "CULTURE_SHIFTED": (
        ("BUILDING_CONSTRUCTED", "INFLUENCED_BY", 60, True),
        ("MAGICAL_ACADEMY_FOUNDED", "INFLUENCED_BY", 80, True),
        ("GUILD_LEVERAGE", "INFLUENCED_BY", 40, True),
    ),
    # --- Guilds & Independent Institutions ---
    "GUILD_LEVERAGE": (
        ("TRADE_SUPPLY_SHOCK", "EXPLOITED_CRISIS", 15, True),
        ("TRADE_ROUTE_DISRUPTED", "EXPLOITED_CRISIS", 15, True),
        ("WAR_DECLARED", "LEVERAGED_WAR", 15, False),
    ),
    "GUILD_DEFIANCE": (
        ("GUILD_LEVERAGE", "EMBOLDENED_BY", 25, True),
        ("MAGICAL_CATASTROPHE", "PROTESTED", 20, True),
        ("WAR_DECLARED", "OPPOSED", 15, False),
        ("REFUGEE_STRAIN", "PROTESTED", 15, True),
    ),
    "GUILD_ASSASSINATION": (
        ("GUILD_DEFIANCE", "RETALIATED_FOR", 25, True),
        ("HOUSE_RIVALRY", "CONTRACTED_IN", 25, True),
        ("WAR_DECLARED", "STRUCK_DURING", 15, False),
    ),
    "GUILD_WAR": (
        ("GUILD_LEVERAGE", "SPARKED_BY", 30, False),
        ("GUILD_ASSASSINATION", "SPARKED_BY", 25, False),
        ("TRADE_SUPPLY_SHOCK", "COMPETED_OVER", 20, False),
    ),
    # --- Quests, Adventurers & Artifacts ---
    "QUEST_POSTED": (
        ("TRADE_SUPPLY_SHOCK", "POSTED_FOR", 6, True),
        ("TRADE_ROUTE_DISRUPTED", "POSTED_FOR", 6, True),
        ("ABYSSAL_RIFT_OPENED", "POSTED_FOR", 8, False),
        ("DUNGEON_FORMED", "POSTED_FOR", 12, False),
        ("APEX_RAMPAGE", "POSTED_FOR", 8, False),
        ("INFERNAL_PACT_SIGNED", "POSTED_FOR", 10, False),
        ("HOUSE_RIVALRY", "POSTED_FOR", 10, False),
        ("TECH_LOST", "POSTED_FOR", 15, False),
    ),
    "QUEST_COMPLETED": (
        ("QUEST_POSTED", "RESOLVED_QUEST", 35, False),
    ),
    "QUEST_ESCALATED": (
        ("QUEST_POSTED", "ESCALATED_FROM", 30, False),
    ),
    "PARTY_TPK": (
        ("QUEST_POSTED", "FALLEN_ON", 30, False),
    ),
    "ARTIFACT_FORGED": (
        ("QUEST_COMPLETED", "FORGED_AFTER", 10, False),
        ("ABYSSAL_RIFT_CLOSED", "FORGED_AFTER", 10, False),
        ("LICH_DESTROYED", "FORGED_AFTER", 10, False),
        ("DRAGONBOND_FORGED", "FORGED_AFTER", 10, True),
    ),
    # --- Ruins, Archives, Living Dungeons & Lost Tech ---
    "ARCHIVE_BURNED": (
        ("CITY_SACKED", "BURNED_IN", 2, True),
        ("SETTLEMENT_RAZED", "BURNED_IN", 2, True),
        ("DRAGON_MIGRATION_BURN", "BURNED_IN", 2, True),
    ),
    "BUILDING_DESTROYED": (
        ("CITY_SACKED", "DESTROYED_IN", 2, True),
        ("DRAGON_MIGRATION_BURN", "DESTROYED_IN", 2, True),
    ),
    "ARTIFACT_LOOTED": (
        ("CITY_SACKED", "LOOTED_IN", 2, True),
    ),
    "TECH_LOST": (
        ("ARCHIVE_BURNED", "LOST_IN", 2, True),
        ("SETTLEMENT_RAZED", "LOST_IN", 2, True),
    ),
    "ARTIFACT_BURIED": (
        ("SETTLEMENT_RAZED", "BURIED_IN", 2, True),
    ),
    "DUNGEON_FORMED": (
        ("SETTLEMENT_RAZED", "FORMED_FROM", 2, True),
    ),
    "DUNGEON_DELVED": (
        ("QUEST_COMPLETED", "DELVED_FOR", 5, False),
        ("DUNGEON_FORMED", "EXCAVATED_FROM", 4000, False),
    ),
    "DUNGEON_THREAT_AWAKENED": (
        ("DUNGEON_DELVED", "AWAKENED_BY", 2, False),
    ),
    "TECH_REDISCOVERED": (
        ("DUNGEON_DELVED", "UNEARTHED_IN", 2, True),
        ("TECH_LOST", "RECOVERED_FROM", 3000, False),
    ),
    "ARTIFACT_REDISCOVERED": (
        ("DUNGEON_DELVED", "UNEARTHED_IN", 2, True),
        ("ARTIFACT_BURIED", "RECOVERED_FROM", 5000, False),
    ),
    # --- Fiends, Pantheon & Celestials ---
    "ABYSSAL_RIFT_OPENED": (
        ("DUNGEON_THREAT_AWAKENED", "TORN_OPEN_BY", 2, False),
        ("APOCALYPTIC_CULT_BORN", "SUMMONED_BY", 60, False),
        ("INFERNAL_PACT_SIGNED", "DRAWN_BY", 40, False),
    ),
    "APOCALYPTIC_CULT_BORN": (
        ("ABYSSAL_RIFT_OPENED", "BORN_FROM", 15, False),
        ("CORPSE_BOMB_OUTBREAK", "BORN_FROM", 10, True),
        ("DRAGON_MIGRATION_BURN", "BORN_FROM", 5, True),
        ("CITY_SACKED", "BORN_FROM", 5, True),
    ),
    "CELESTIAL_HOST_DESCENDED": (
        ("ABYSSAL_RIFT_OPENED", "INTERVENED_AGAINST", 30, False),
        ("INFERNAL_PACT_SIGNED", "INTERVENED_AGAINST", 30, False),
        ("APOCALYPTIC_CULT_BORN", "INTERVENED_AGAINST", 30, False),
    ),
    "DIVINE_CHOSEN_ANOINTED": (
        ("ABYSSAL_RIFT_OPENED", "ANOINTED_AGAINST", 30, False),
        ("APOCALYPTIC_CULT_BORN", "ANOINTED_AGAINST", 30, False),
        ("LICH_ASCENDED", "ANOINTED_AGAINST", 40, False),
    ),
    "ABYSSAL_RIFT_CLOSED": (
        ("CELESTIAL_HOST_DESCENDED", "SEALED_BY", 25, False),
        ("QUEST_COMPLETED", "SEALED_BY", 4, False),
        ("ABYSSAL_RIFT_OPENED", "CLOSED", 60, False),
    ),
    "LAND_PURIFIED": (
        ("CELESTIAL_HOST_DESCENDED", "PURIFIED_BY", 15, False),
        ("ABYSSAL_RIFT_CLOSED", "CLEANSED_AFTER", 15, False),
    ),
    "MORTAL_ASCENSION": (
        ("AMBITION_MILESTONE", "CULMINATED_FROM", 60, True),
        ("DEITY_FALLEN", "CLAIMED_VACANT_DOMAIN", 600, False),
        ("DIVINE_CHOSEN_ANOINTED", "ASCENDED_FROM", 120, False),
    ),
    "AMBITION_FULFILLED": (
        ("AMBITION_MILESTONE", "CULMINATED_FROM", 80, True),
        ("CHARACTER_CHANGED", "DRIVEN_BY", 80, True),
    ),
    "AMBITION_BACKFIRE": (
        ("AMBITION_MILESTONE", "BACKFIRED_FROM", 60, True),
        ("FLAW_CRISIS", "EXACERBATED_BY", 40, True),
    ),
    "AMBITIOUS_USURPATION": (
        ("AMBITION_MILESTONE", "CULMINATED_FROM", 60, True),
        ("FLAW_CRISIS", "EXPLOITED", 30, True),
    ),
    "DRAGON_SLAIN": (
        ("AMBITION_MILESTONE", "CULMINATED_FROM", 60, True),
    ),
    "RELIC_HOARD_COMPLETED": (
        ("AMBITION_MILESTONE", "CULMINATED_FROM", 60, True),
    ),
    "SOUL_COLLECTED": (
        ("SOUL_CONTRACT_SIGNED", "COLLECTED_FROM", 60, True),
    ),
    "SOUL_CONTRACT_LOOPHOLE": (
        ("ARCHDEVIL_COUP", "EXPLOITED_CHAOS_FROM", 25, False),
        ("SOUL_CONTRACT_SIGNED", "VOIDED", 60, True),
    ),
    "SOUL_CONTRACT_REDEEMED": (
        ("ANGELIC_SANCTUARY", "REDEEMED_AT", 30, True),
        ("SOUL_CONTRACT_SIGNED", "LIBERATED_FROM", 60, True),
    ),
    "FALLEN_ZEALOT_TYRANT": (
        ("ANGELIC_CHAMPION_BLESSED", "FALLEN_FROM", 100, True),
    ),
    "DIVINE_TYRANNY_IMPOSED": (
        ("CELESTIAL_HOST_DESCENDED", "ESCALATED_FROM", 40, False),
        ("ARCHANGEL_FALLEN", "SPARKED_BY", 40, False),
    ),
    "ARCHANGEL_FALLEN": (
        ("DIVINE_TYRANNY_IMPOSED", "CORRUPTED_BY", 80, False),
    ),
    "ABYSSAL_CIVIL_WAR": (
        ("ABYSSAL_RIFT_OPENED", "FOUGHT_OVER", 40, False),
    ),
    "CAMBION_WARLORD_BORN": (
        ("ABYSSAL_RIFT_OPENED", "SPAWNED_FROM", 40, False),
    ),
    "PLANAR_ARTIFACT_FORGED": (
        ("ARCHDEVIL_COUP", "FORGED_IN", 10, False),
        ("ARCHANGEL_FALLEN", "SHATTERED_IN", 10, False),
        ("ABYSSAL_RIFT_OPENED", "HURLED_FROM", 10, False),
        ("ABYSSAL_RIFT_CLOSED", "BEQUEATHED_AFTER", 10, False),
    ),
    "PIRATE_HAVEN_FOUNDED": (
        ("TRADE_ROUTE_ESTABLISHED", "DRAWN_BY", 60, False),
    ),
    "PRIVATEER_COMMISSIONED": (
        ("WAR_DECLARED", "COMMISSIONED_FOR", 20, False),
        ("PIRATE_HAVEN_FOUNDED", "CONTRACTED_FROM", 120, False),
    ),
    "PIRATE_RAID": (
        ("PRIVATEER_COMMISSIONED", "RAIDED_UNDER_MARQUE", 30, False),
        ("PIRATE_HAVEN_FOUNDED", "LAUNCHED_FROM", 200, False),
    ),
    "PIRATE_HAVEN_PURGED": (
        ("PIRATE_RAID", "RETALIATED_FOR", 40, False),
    ),
    "PIRATE_REPUBLIC_FOUNDED": (
        ("PIRATE_HAVEN_FOUNDED", "EVOLVED_FROM", 400, False),
    ),
    "MERCENARY_HIRED": (
        ("WAR_DECLARED", "HIRED_FOR", 15, False),
    ),
    "MERCENARY_BETRAYAL": (
        ("TRADE_SUPPLY_SHOCK", "PROVOKED_BY", 25, False),
        ("MERCENARY_HIRED", "BETRAYED_CONTRACT", 30, False),
    ),
    "MERCENARY_CITY_SEIZED": (
        ("TRADE_SUPPLY_SHOCK", "EXPLOITED", 25, False),
        ("MERCENARY_HIRED", "SEIZED_FROM_EMPLOYER", 30, False),
    ),
    "WONDER_UNREST": (
        ("WONDER_STARTED", "STRAINED_BY", 80, True),
    ),
    "WONDER_SABOTAGED": (
        ("WONDER_STARTED", "TARGETED_PROJECT", 80, True),
        ("WAR_DECLARED", "SABOTAGED_DURING", 20, False),
    ),
    "WONDER_COMPLETED": (
        ("WONDER_STARTED", "COMPLETED_FROM", 120, True),
    ),
    "WONDER_RACE_LOST": (
        ("WONDER_COMPLETED", "BEATEN_BY", 5, False),
        ("WONDER_STARTED", "HALTED_FROM", 120, True),
    ),
    "WONDER_CAPTURED": (
        ("CITY_SACKED", "SEIZED_IN", 2, True),
    ),
    "WONDER_RAZED": (
        ("CITY_SACKED", "RAZED_IN", 2, True),
        ("SETTLEMENT_RAZED", "RUINED_IN", 2, True),
    ),
    "WONDER_REPAIRED": (
        ("WONDER_CAPTURED", "REPAIRED_AFTER", 40, True),
    ),
    "WONDER_RESTORED": (
        ("WONDER_RAZED", "REBUILT_FROM", 2000, False),
        ("WONDER_STARTED", "RESTORED_FROM", 120, True),
    ),
    "COUNCIL_CONVENED": (
        ("SPELLPLAGUE_TRIGGERED", "RESPONDED_TO", 80, False),
        ("NECROPOLIS_RISEN", "RESPONDED_TO", 80, False),
        ("ABYSSAL_RIFT_OPENED", "RESPONDED_TO", 60, False),
        ("PEACE_TREATY", "FOLLOWED_WAR", 25, False),
        ("PIRATE_HAVEN_FOUNDED", "RESPONDED_TO", 80, False),
    ),
    "COUNCIL_DEADLOCKED": (
        ("COUNCIL_CONVENED", "COLLAPSED_AT", 2, True),
    ),
    "TREATY_RATIFIED": (
        ("COUNCIL_CONVENED", "RATIFIED_AT", 2, True),
    ),
    "PARTITION_STATE_LIBERATED": (
        ("TREATY_RATIFIED", "CHARTERED_BY", 2, False),
    ),
    "TREATY_VIOLATED": (
        ("TREATY_RATIFIED", "DEFIED", 80, False),
    ),
    "COUNCIL_ENFORCEMENT_WAR": (
        ("TREATY_VIOLATED", "ENFORCED_AGAINST", 40, False),
    ),
    "TREATY_EXPIRED": (
        ("TREATY_RATIFIED", "LAPSED_FROM", 100, True),
    ),
    "VAMPIRE_EMBRACED": (
        ("VAMPIRE_TURNED", "SIRED_BY", 250, True),
    ),
    "VAMPIRE_EXPOSED": (
        ("HUNTER_ORDER_FOUNDED", "UNMASKED_BY", 200, False),
        ("VAMPIRE_TURNED", "EXPOSED_COVEN", 300, True),
    ),
    "NIGHT_COURT_PROCLAIMED": (
        ("VAMPIRE_TURNED", "REVEALED_FROM", 300, True),
    ),
    "VAMPIRE_SLAIN": (
        ("NIGHT_COURT_PROCLAIMED", "HUNTED_AFTER", 300, True),
        ("VAMPIRE_EXPOSED", "HUNTED_AFTER", 300, True),
        ("HUNTER_ORDER_FOUNDED", "STAKED_BY", 400, False),
    ),
    "LYCANTHROPE_CURSED": (
        ("LYCANTHROPE_OUTBREAK", "INFECTED_BY", 100, False),
    ),
    "LUNAR_RAMPAGE": (
        ("LYCANTHROPE_CURSED", "DRIVEN_BY", 120, True),
    ),
    "LYCAN_HOLD_CLAIMED": (
        ("LYCANTHROPE_OUTBREAK", "OVERRAN_FROM", 150, False),
    ),
    "LYCAN_PACK_PURGED": (
        ("LYCANTHROPE_OUTBREAK", "HUNTED_FROM", 300, False),
        ("HUNTER_ORDER_FOUNDED", "PURGED_BY", 400, False),
    ),
    "SUPERNATURAL_CLASH": (
        ("NIGHT_COURT_PROCLAIMED", "FEUDED_WITH", 300, False),
        ("LYCANTHROPE_OUTBREAK", "FEUDED_WITH", 300, False),
    ),
    "AFFLICTION_CURED": (
        ("LYCANTHROPE_CURSED", "CURED_FROM", 120, True),
        ("VAMPIRE_EMBRACED", "CURED_FROM", 60, True),
    ),
    "HUNTER_ORDER_FOUNDED": (
        ("NIGHT_COURT_PROCLAIMED", "MOBILIZED_AGAINST", 60, False),
        ("LYCANTHROPE_OUTBREAK", "MOBILIZED_AGAINST", 60, False),
    ),
    "TERRAIN_MUTATED": (
        ("MAJOR_BATTLE", "SCARRED_BY", 2, True),
        ("CITY_SACKED", "SCARRED_BY", 2, True),
        ("SPELLPLAGUE_TRIGGERED", "VITRIFIED_BY", 2, True),
        ("MYTHAL_SHATTERED", "VITRIFIED_BY", 2, True),
        ("DRAGON_MIGRATION_BURN", "SCORCHED_BY", 2, True),
        ("ELDER_WYRM_SURGE", "SCORCHED_BY", 2, False),
        ("BLOOD_WAR_CLASH", "SUNDERED_BY", 2, False),
        ("ARCHANGEL_FALLEN", "SUNDERED_BY", 2, True),
        ("LICH_DESTROYED", "BLIGHTED_BY", 2, True),
        ("WONDER_RAZED", "SHATTERED_BY", 2, True),
        ("SUPERNATURAL_CLASH", "SHATTERED_BY", 2, True),
    ),
    "LANDMARK_FORGED": (
        ("TERRAIN_MUTATED", "ETCHED_FROM", 2, True),
    ),
    # --- Noble Houses, Court Intrigue & Festivals ---
    "ROYAL_WEDDING": (
        ("MARRIAGE_ALLIANCE", "CELEBRATED", 1, True),
    ),
    "INHERITANCE_CLAIMED": (
        ("MARRIAGE_ALLIANCE", "CLAIMED_VIA", 140, False),
        ("DYNASTY_EXTINCT", "TRIGGERED_BY", 5, False),
    ),
    "SUCCESSION_DISPUTE": (
        ("MARRIAGE_ALLIANCE", "CLAIMED_VIA", 140, False),
        ("SUCCESSION", "CONTESTED", 2, True),
        ("COURT_ASSASSINATION", "SPARKED_BY", 5, True),
    ),
    "HOUSE_RIVALRY": (
        ("SUCCESSION_DISPUTE", "SPARKED_BY", 3, True),
        ("COURT_ASSASSINATION", "SPARKED_BY", 3, True),
        ("ASSASSINATION_FOILED", "SPARKED_BY", 3, True),
        ("REGENT_USURPATION", "SPARKED_BY", 3, True),
    ),
    "COURT_ASSASSINATION": (
        ("HOUSE_RIVALRY", "PLOTTED_IN_FEUD", 80, False),
        ("SUCCESSION_DISPUTE", "PLOTTED_IN_DISPUTE", 30, False),
    ),
    "ASSASSINATION_FOILED": (
        ("HOUSE_RIVALRY", "PLOTTED_IN_FEUD", 80, False),
    ),
    "SUCCESSION": (
        ("COURT_ASSASSINATION", "FOLLOWED_REGICIDE", 2, True),
        ("GUILD_ASSASSINATION", "FOLLOWED_REGICIDE", 2, True),
        ("CITY_SACKED", "FOLLOWED_SACK", 2, True),
    ),
    "ROYAL_FUNERAL": (
        ("COURT_ASSASSINATION", "MOURNED_REGICIDE", 2, True),
        ("GUILD_ASSASSINATION", "MOURNED_REGICIDE", 2, True),
    ),
    "REGENCY_BEGUN": (
        ("SUCCESSION", "ENTERED_AFTER", 1, True),
    ),
    "REGENCY_ENDED": (
        ("REGENCY_BEGUN", "CONCLUDED", 40, True),
    ),
    "REGENT_USURPATION": (
        ("REGENCY_BEGUN", "BETRAYED_TRUST", 40, True),
    ),
    "ROYAL_CORONATION": (
        ("REGENCY_ENDED", "CELEBRATED", 1, True),
        ("SUCCESSION", "CELEBRATED", 1, True),
    ),
    "MEMORIAL_DAY": (
        ("CITY_SACKED", "COMMEMORATES", 3500, True),
        ("DRAGON_MIGRATION_BURN", "COMMEMORATES", 3500, True),
        ("PORT_PLAGUE", "COMMEMORATES", 3500, True),
        ("TUNDRA_BLIZZARD", "COMMEMORATES", 3500, True),
    ),
    # --- Magic Ecosystem & Ancient Civilizations ---
    "MAGICAL_ACADEMY_FOUNDED": (
        ("MAGE_MIGRATION", "GREW_FROM", 40, True),
        ("BUILDING_CONSTRUCTED", "EXPANDED_FROM", 40, True),
    ),
    "MAGICAL_CATASTROPHE": (
        ("MAGICAL_ACADEMY_FOUNDED", "BACKFIRED_AT", 150, True),
        ("ARCANE_ORDER_FOUNDED", "BACKFIRED_IN", 150, False),
    ),
    "WILD_MAGIC_ZONE_FORMED": (
        ("MAGICAL_CATASTROPHE", "SCARRED_BY", 2, True),
        ("ANCIENT_CURSE_BACKFIRE", "SCARRED_BY", 2, True),
    ),
    "DEAD_MAGIC_ZONE_FORMED": (
        ("SPELLPLAGUE_TRIGGERED", "SCARRED_BY", 5, False),
        ("DUNGEON_THREAT_AWAKENED", "SCARRED_BY", 2, False),
    ),
    "LANGUAGE_DECIPHERED": (
        ("ANCIENT_INSCRIPTION_FOUND", "DECIPHERED_FROM", 250, False),
        ("DUNGEON_DELVED", "DECIPHERED_FROM", 10, True),
    ),
    "ANCIENT_SECRET_UNLOCKED": (
        ("LANGUAGE_DECIPHERED", "UNLOCKED_BY", 60, True),
    ),
    # --- Phase 4-11 Ecology, Religion, Arcane Research & Emergent History ---
    "SPECIES_MIGRATION": (
        ("CLIMATE_SHIFT_STRESS", "DRIVEN_BY", 25, False),
        ("DEFORESTATION_CRISIS", "DRIVEN_BY", 25, False),
        ("WILD_MAGIC_ZONE_FORMED", "DRIVEN_BY", 30, False),
    ),
    "MAGICAL_MUTATION": (
        ("WILD_MAGIC_ZONE_FORMED", "MUTATED_BY", 60, False),
        ("SPELLPLAGUE_TRIGGERED", "MUTATED_BY", 60, False),
        ("ABYSSAL_RIFT_OPENED", "MUTATED_BY", 40, False),
    ),
    "ECOLOGICAL_CASCADE": (
        ("SPECIES_MIGRATION", "CASCADED_FROM", 30, False),
        ("APEX_RAMPAGE", "CASCADED_FROM", 25, False),
        ("DEFORESTATION_CRISIS", "CASCADED_FROM", 30, False),
    ),
    "DOCTRINE_VARIATION_FORMED": (
        ("FAITH_SCHISM", "CODIFIED_FROM", 30, True),
        ("CULTURE_DIVERGED", "INSPIRED_BY", 80, True),
    ),
    "PILGRIMAGE_SITE_CONSECRATED": (
        ("CELESTIAL_HOST_DESCENDED", "SANCTIFIED_AFTER", 60, False),
        ("LAND_PURIFIED", "SANCTIFIED_AFTER", 60, False),
        ("FAITH_CONVERTED", "GROWN_FROM", 60, True),
    ),
    "ARCANE_INSTITUTION_FOUNDED": (
        ("MAGICAL_ACADEMY_FOUNDED", "BRANCHED_FROM", 100, True),
        ("MAGE_MIGRATION", "FOUNDED_BY", 50, True),
    ),
    "MAGICAL_DISCOVERY_MADE": (
        ("ARCANE_INSTITUTION_FOUNDED", "RESEARCHED_AT", 200, True),
        ("MAGICAL_ACADEMY_FOUNDED", "RESEARCHED_AT", 200, True),
    ),
    "FORBIDDEN_EXPERIMENT_CONDUCTED": (
        ("MAGICAL_ACADEMY_FOUNDED", "ATTEMPTED_AT", 250, True),
        ("ARCANE_INSTITUTION_FOUNDED", "ATTEMPTED_AT", 250, True),
    ),
    "WAR_CONSEQUENCE_BORDER_SHIFT": (
        ("CITY_SACKED", "ANNEXED_AFTER", 15, False),
        ("PEACE_TREATY", "REDRAWN_BY", 15, False),
        ("WAR_DECLARED", "RESULTED_FROM", 25, False),
    ),
    "DYNASTY_EMERGED": (
        ("FACTION_COLLAPSED", "ROSE_FROM_ASHES", 30, False),
        ("CITY_SACKED", "ROSE_AFTER", 20, True),
        ("SUCCESSION_DISPUTE", "ROSE_FROM", 20, True),
    ),
    "HISTORICAL_LEGEND_BORN": (
        ("DIVINE_CHOSEN_ANOINTED", "MYTHOLOGIZED", 400, False),
        ("LICH_DESTROYED", "MYTHOLOGIZED", 400, False),
        ("DRAGONBOND_FORGED", "MYTHOLOGIZED", 400, False),
        ("WAR_DECLARED", "MYTHOLOGIZED", 400, False),
    ),
    "HISTORY_MISINTERPRETED": (
        ("ARCHIVE_BURNED", "DISTORTED_AFTER", 600, False),
        ("FACTION_COLLAPSED", "DISTORTED_OVER_TIME", 600, False),
        ("SPELLPLAGUE_TRIGGERED", "DISTORTED_OVER_TIME", 600, False),
    ),
    "ANCIENT_LANGUAGE_FORGOTTEN": (
        ("ARCHIVE_BURNED", "LOST_AFTER", 400, False),
        ("SETTLEMENT_RAZED", "LOST_AFTER", 400, False),
    ),
    "LEGACY_TRADITION_FOUNDED": (
        ("DUNGEON_DELVED", "INSPIRED_BY", 120, True),
        ("ARTIFACT_REDISCOVERED", "INSPIRED_BY", 120, True),
        ("HISTORICAL_LEGEND_BORN", "HONORS", 200, True),
    ),
}

# Subsystem bucket labels so Story Extractor can rank cross-subsystem domino chains!
EVENT_SUBSYSTEM: dict[str, str] = {
    "WAR_DECLARED": "WAR",
    "MAJOR_BATTLE": "WAR",
    "CITY_SACKED": "WAR",
    "PEACE_TREATY": "WAR",
    "FACTION_COLLAPSED": "WAR",
    "TRADE_ROUTE_DISRUPTED": "TRADE",
    "TRADE_SUPPLY_SHOCK": "TRADE",
    "TRADE_WAR_DECLARED": "TRADE",
    "TRADE_ROUTE_RESTORED": "TRADE",
    "ZHENTARIM_SMUGGLING": "TRADE",
    "REFUGEE_EXODUS": "MIGRATION",
    "REFUGEE_STRAIN": "MIGRATION",
    "REFUGEES_TURNED_AWAY": "MIGRATION",
    "PERSECUTION_EXODUS": "MIGRATION",
    "ECONOMIC_MIGRATION": "MIGRATION",
    "CULTURAL_EXCHANGE": "CULTURE",
    "CULTURE_HYBRIDIZED": "CULTURE",
    "CULTURE_DIVERGED": "CULTURE",
    "CULTURE_SHIFTED": "CULTURE",
    "GUILD_LEVERAGE": "GUILD",
    "GUILD_DEFIANCE": "GUILD",
    "GUILD_ASSASSINATION": "GUILD",
    "GUILD_WAR": "GUILD",
    "QUEST_POSTED": "ADVENTURERS",
    "QUEST_COMPLETED": "ADVENTURERS",
    "QUEST_ESCALATED": "ADVENTURERS",
    "PARTY_TPK": "ADVENTURERS",
    "ARTIFACT_FORGED": "ARTIFACTS",
    "ARTIFACT_LOOTED": "ARTIFACTS",
    "ARTIFACT_BURIED": "ARTIFACTS",
    "ARTIFACT_REDISCOVERED": "ARTIFACTS",
    "DUNGEON_FORMED": "DUNGEONS",
    "DUNGEON_DELVED": "DUNGEONS",
    "DUNGEON_THREAT_AWAKENED": "DUNGEONS",
    "ARCHIVE_BURNED": "KNOWLEDGE",
    "TECH_LOST": "KNOWLEDGE",
    "TECH_REDISCOVERED": "KNOWLEDGE",
    "ABYSSAL_RIFT_OPENED": "FIENDS",
    "ABYSSAL_RIFT_CLOSED": "FIENDS",
    "INFERNAL_PACT_SIGNED": "FIENDS",
    "APOCALYPTIC_CULT_BORN": "PANTHEON",
    "FAITH_SCHISM": "PANTHEON",
    "DEITY_FALLEN": "PANTHEON",
    "MORTAL_ASCENSION": "PANTHEON",
    "CELESTIAL_HOST_DESCENDED": "CELESTIALS",
    "DIVINE_CHOSEN_ANOINTED": "CELESTIALS",
    "LAND_PURIFIED": "CELESTIALS",
    "MARRIAGE_ALLIANCE": "COURT",
    "SUCCESSION_DISPUTE": "COURT",
    "INHERITANCE_CLAIMED": "COURT",
    "HOUSE_RIVALRY": "COURT",
    "COURT_ASSASSINATION": "COURT",
    "REGENCY_BEGUN": "COURT",
    "REGENCY_ENDED": "COURT",
    "REGENT_USURPATION": "COURT",
    "MAGICAL_ACADEMY_FOUNDED": "MAGIC",
    "MAGICAL_CATASTROPHE": "MAGIC",
    "WILD_MAGIC_ZONE_FORMED": "MAGIC",
    "SPELLPLAGUE_TRIGGERED": "MAGIC",
    "DEAD_MAGIC_ZONE_FORMED": "MAGIC",
    "ANCIENT_INSCRIPTION_FOUND": "ANCIENTS",
    "LANGUAGE_DECIPHERED": "ANCIENTS",
    "ANCIENT_SECRET_UNLOCKED": "ANCIENTS",
    "ANCIENT_CURSE_BACKFIRE": "ANCIENTS",
    "SPECIES_MIGRATION": "ECOLOGY",
    "MAGICAL_MUTATION": "ECOLOGY",
    "ECOLOGICAL_CASCADE": "ECOLOGY",
    "CLIMATE_SHIFT_STRESS": "ECOLOGY",
    "DOCTRINE_VARIATION_FORMED": "PANTHEON",
    "PILGRIMAGE_SITE_CONSECRATED": "PANTHEON",
    "ARCANE_INSTITUTION_FOUNDED": "MAGIC",
    "MAGICAL_DISCOVERY_MADE": "MAGIC",
    "FORBIDDEN_EXPERIMENT_CONDUCTED": "MAGIC",
    "WAR_CONSEQUENCE_BORDER_SHIFT": "WAR",
    "DYNASTY_EMERGED": "COURT",
    "HISTORICAL_LEGEND_BORN": "MEMORY",
    "HISTORY_MISINTERPRETED": "MEMORY",
    "ANCIENT_LANGUAGE_FORGOTTEN": "MEMORY",
    "LEGACY_TRADITION_FOUNDED": "MEMORY",
}


class CausalityTracker:
    """Fast O(1) causal linker recording parent/root event IDs as events stream through engine._emit."""

    def __init__(self) -> None:
        self._global_last: dict[str, tuple[int, int]] = {}  # event_type -> (event_id, year)
        self._city_last: dict[tuple[int, str], tuple[int, int]] = {}  # (settlement_id, event_type) -> (id, year)
        self._root_of: dict[int, int] = {}
        self._depth_of: dict[int, int] = {}
        self.linked_count: int = 0
        self.max_chain_depth: int = 1
        self.root_ids_with_children: set[int] = set()

    def link_event(
        self,
        ev: EventLog,
        explicit_cause_id: int | None = None,
        explicit_relation: str | None = None,
    ) -> None:
        """Resolve cause_event_id, root_event_id & cause_relation in O(1) and index ev for future consequences."""
        cause_id: int | None = explicit_cause_id
        relation: str | None = explicit_relation

        if cause_id is None:
            rules = _CAUSAL_RULES.get(ev.event_type)
            if rules:
                sid = ev.settlement_id
                yr = ev.year
                for up_type, rel_label, max_gap, prefer_city in rules:
                    match: tuple[int, int] | None = None
                    if sid is not None:
                        c_match = self._city_last.get((sid, up_type))
                        if c_match is not None and 0 <= (yr - c_match[1]) <= max_gap:
                            match = c_match
                    if match is None and not prefer_city:
                        g_match = self._global_last.get(up_type)
                        if g_match is not None and 0 <= (yr - g_match[1]) <= max_gap:
                            match = g_match
                    elif match is None and prefer_city and sid is None:
                        g_match = self._global_last.get(up_type)
                        if g_match is not None and 0 <= (yr - g_match[1]) <= max_gap:
                            match = g_match

                    if match is not None and match[0] != ev.id:
                        cand_id = match[0]
                        if self._depth_of.get(cand_id, 1) < MAX_CHAIN_DEPTH:
                            cause_id = cand_id
                            relation = rel_label
                            break

        if cause_id is not None:
            root_id = self._root_of.get(cause_id, cause_id)
            depth = self._depth_of.get(cause_id, 1) + 1
            ev.cause_event_id = cause_id
            ev.root_event_id = root_id
            ev.cause_relation = relation or "CAUSED_BY"
            self._root_of[ev.id] = root_id
            self._depth_of[ev.id] = depth
            self.linked_count += 1
            self.root_ids_with_children.add(root_id)
            if depth > self.max_chain_depth:
                self.max_chain_depth = depth
        else:
            self._root_of[ev.id] = ev.id
            self._depth_of[ev.id] = 1

        # Index this event for subsequent downstream consequences
        self._global_last[ev.event_type] = (ev.id, ev.year)
        if ev.settlement_id is not None:
            self._city_last[(ev.settlement_id, ev.event_type)] = (ev.id, ev.year)

    def to_state_dict(self) -> dict[str, object]:
        """Export complete internal causality tracker state for lossless checkpointing."""
        return {
            "global_last": dict(self._global_last),
            "city_last": dict(self._city_last),
            "root_of": dict(self._root_of),
            "depth_of": dict(self._depth_of),
            "linked_count": self.linked_count,
            "max_chain_depth": self.max_chain_depth,
            "root_ids_with_children": set(self.root_ids_with_children),
        }

    @classmethod
    def from_state_dict(cls, data: dict[str, object]) -> CausalityTracker:
        """Restore a CausalityTracker from an exported state dictionary."""
        tracker = cls()
        tracker._global_last = {
            str(k): (int(v[0]), int(v[1]))  # type: ignore[index]
            for k, v in dict(data.get("global_last", {})).items()  # type: ignore[arg-type]
        }
        tracker._city_last = {
            (int(k[0]), str(k[1])): (int(v[0]), int(v[1]))  # type: ignore[index]
            for k, v in dict(data.get("city_last", {})).items()  # type: ignore[arg-type]
        }
        tracker._root_of = {
            int(k): int(v)
            for k, v in dict(data.get("root_of", {})).items()  # type: ignore[arg-type]
        }
        tracker._depth_of = {
            int(k): int(v)
            for k, v in dict(data.get("depth_of", {})).items()  # type: ignore[arg-type]
        }
        tracker.linked_count = int(data.get("linked_count", 0))  # type: ignore[arg-type]
        tracker.max_chain_depth = int(data.get("max_chain_depth", 1))  # type: ignore[arg-type]
        tracker.root_ids_with_children = {
            int(x) for x in data.get("root_ids_with_children", set())  # type: ignore[union-attr]
        }
        return tracker
