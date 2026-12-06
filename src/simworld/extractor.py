"""Story Extractor: high-impact chronicle, dynasty lineage tracer, and multi-seed batch benchmark."""

from __future__ import annotations

import json
import re
import sqlite3
import statistics
import time
from pathlib import Path
from typing import Any

from simworld.engine import SimulationConfig, SimulationEngine
from simworld.storage import load_events, load_pantheon, load_run_meta


def format_chronicle(
    db_path: str | Path,
    min_impact: int = 7,
    min_year: int | None = None,
    max_year: int | None = None,
    limit: int | None = 80,
) -> str:
    """Return a readable historical chronicle filtered by impact_score >= min_impact."""
    meta = load_run_meta(db_path)
    events = load_events(
        db_path,
        min_impact=min_impact,
        min_year=min_year,
        max_year=max_year,
        limit=limit,
    )

    lines: list[str] = [
        f"=== CHRONICLE OF THE DRAGON CONTINENT (Seed {meta.get('seed')}) ===",
        (
            f"Outcome: {meta.get('outcome')} | Years Simulated: {meta.get('years_simulated')} | "
            f"Final Pop: {meta.get('final_population'):,} | Peak Pop: {meta.get('peak_population'):,} "
            f"(Year {meta.get('peak_population_year')})"
        ),
        (
            f"Dragonbonds Forged: {meta.get('dragonbond_forged')} | Lost: {meta.get('dragonbond_lost')} | "
            f"Active Bonded Houses: {', '.join(meta.get('dragonbond_houses', [])) or 'None'}"
        ),
    ]
    ages = extract_dynamic_ages(db_path)
    if ages:
        lines.append("Dynamic Ages: " + " -> ".join(f"{a['roman']}. {a['name']} (Y{a['startYear']}-{a['endYear']})" for a in ages))
    lines.extend([
        f"Filter: impact_score >= {min_impact}"
        + (f", years {min_year or 1}..{max_year}" if max_year is not None else "")
        + f" (showing {len(events)} events)",
        "-" * 78,
    ])
    for ev in events:
        cause_tag = (
            f" [<- #{ev['cause_event_id']} {ev.get('cause_relation') or 'CAUSED_BY'}]"
            if ev.get("cause_event_id")
            else ""
        )
        lines.append(
            f"[Year {ev['year']:5d}] (#{ev['id']:<5d} | Impact {ev['impact_score']:2d} | {ev['event_type']:<23}) "
            f"{ev['summary']}{cause_tag}"
        )
    if not events:
        lines.append("No historical events matched the requested filter.")
    return "\n".join(lines)


def list_notable_houses(db_path: str | Path, top_n: int = 10) -> list[dict[str, Any]]:
    """Rank dynasties by Dragonbond distinction, lifespan, and member count."""
    meta = load_run_meta(db_path)
    founding: dict[str, int] = meta.get("house_founding_years", {})
    extinction: dict[str, int] = meta.get("house_extinction_years", {})
    ever_bonded = set(meta.get("ever_bonded_houses", []))
    years_sim = int(meta.get("years_simulated", 1))

    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT house, COUNT(*) AS members,
                   SUM(CASE WHEN is_dragon_tamer = 1 THEN 1 ELSE 0 END) AS tamers,
                   SUM(CASE WHEN alive = 1 THEN 1 ELSE 0 END) AS living
            FROM characters
            GROUP BY house
            """
        ).fetchall()
    finally:
        conn.close()

    houses: list[dict[str, Any]] = []
    for house, members, tamers, living in rows:
        fy = founding.get(house, 1)
        ey = extinction.get(house)
        end_year = ey if ey is not None else years_sim
        houses.append(
            {
                "house": house,
                "founded_year": fy,
                "extinction_year": ey,
                "lifespan": max(0, end_year - fy),
                "members": members,
                "living": living,
                "dragonbound": house in ever_bonded or tamers > 0,
            }
        )

    houses.sort(
        key=lambda h: (int(h["dragonbound"]), h["lifespan"], h["members"]),
        reverse=True,
    )
    return houses[:top_n]


def trace_lineage(
    db_path: str | Path,
    house: str | None = None,
    root_char_id: int | None = None,
    max_nodes: int = 120,
) -> str:
    """Trace a complete bloodline by House name or root character ID (parent_id tree)."""
    meta = load_run_meta(db_path)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        if root_char_id is not None:
            root = conn.execute("SELECT * FROM characters WHERE id = ?", (root_char_id,)).fetchone()
            if not root:
                return f"Character ID {root_char_id} not found in {db_path}."
            house = root["house"]
            all_rows = [dict(r) for r in conn.execute("SELECT * FROM characters ORDER BY id ASC").fetchall()]
            children_map: dict[int | None, list[dict[str, Any]]] = {}
            for r in all_rows:
                children_map.setdefault(r["parent_id"], []).append(r)
            # BFS/DFS collect subtree starting from root_char_id
            selected: dict[int, dict[str, Any]] = {}
            stack = [dict(root)]
            while stack:
                node = stack.pop()
                selected[node["id"]] = node
                for ch in children_map.get(node["id"], []):
                    if ch["id"] not in selected:
                        stack.append(ch)
            chars = list(selected.values())
            roots = [dict(root)]
        else:
            if not house:
                top = list_notable_houses(db_path, top_n=1)
                if not top:
                    return "No dynasties found in database."
                house = top[0]["house"]
            chars = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM characters WHERE LOWER(house) = LOWER(?) ORDER BY birth_year ASC, id ASC",
                    (house,),
                ).fetchall()
            ]
            if not chars:
                suggestions = ", ".join(h["house"] for h in list_notable_houses(db_path, top_n=8))
                return f"House '{house}' not found. Notable houses: {suggestions}"
            house = chars[0]["house"]
            char_ids = {c["id"] for c in chars}
            roots = [c for c in chars if c["parent_id"] not in char_ids]

        settlements = {
            r["id"]: r["name"]
            for r in conn.execute("SELECT id, name FROM settlements").fetchall()
        }
        # Fetch major events involving members of this bloodline
        member_ids = {c["id"] for c in chars}
        all_major = conn.execute(
            "SELECT year, event_type, impact_score, actor_ids_json, summary FROM events WHERE impact_score >= 6 ORDER BY year ASC"
        ).fetchall()
        house_events = [
            dict(e)
            for e in all_major
            if (set(json.loads(e["actor_ids_json"])) & member_ids)
            or (f"House {house}" in e["summary"])
        ]
    finally:
        conn.close()

    founding_year = meta.get("house_founding_years", {}).get(house, chars[0]["birth_year"])
    extinct_year = meta.get("house_extinction_years", {}).get(house)
    ever_bonded = house in set(meta.get("ever_bonded_houses", []))
    still_bonded = house in set(meta.get("dragonbond_houses", []))

    status = (
        f"EXTINCT in Year {extinct_year} (lasted {extinct_year - founding_year} years)"
        if extinct_year is not None
        else f"SURVIVING at Year {meta.get('years_simulated')} (endured {int(meta.get('years_simulated', 0)) - founding_year} years)"
    )
    bond_status = (
        "ACTIVE DRAGONBOND"
        if still_bonded
        else ("FORMER DRAGONBOND (LOST)" if ever_bonded else "Unbonded")
    )

    lines: list[str] = [
        f"=== DYNASTY LINEAGE REPORT: HOUSE {house.upper()} ===",
        f"Founded: Year {founding_year} | Status: {status} | Bond: {bond_status}",
        f"Tracked Notable Members: {len(chars)}",
        "-" * 78,
        "Genealogy Tree:",
    ]

    children_by_parent: dict[int | None, list[dict[str, Any]]] = {}
    for c in chars:
        children_by_parent.setdefault(c["parent_id"], []).append(c)

    emitted = 0

    def render_node(node: dict[str, Any], prefix: str, is_last: bool) -> None:
        nonlocal emitted
        if emitted >= max_nodes:
            return
        emitted += 1
        branch = "`-- " if is_last else "|-- "
        traits = json.loads(node["traits_json"])
        top_traits = sorted(traits.items(), key=lambda kv: kv[1], reverse=True)[:2]
        trait_str = ", ".join(f"{k}={v:.2f}" for k, v in top_traits)
        town = settlements.get(node["settlement_id"], "Unknown")
        tamer_tag = " [DRAGON TAMER]" if node["is_dragon_tamer"] else ""
        life_str = (
            f"b.{node['birth_year']} - alive (age {node['age']})"
            if node["alive"]
            else f"b.{node['birth_year']} - d.{node['death_year']} (age {node['age']}, {node['death_cause']})"
        )
        lines.append(
            f"{prefix}{branch}#{node['id']} {node['name']} ({node['role']} of {town}, {life_str}; {trait_str}){tamer_tag}"
        )
        kids = children_by_parent.get(node["id"], [])
        child_prefix = prefix + ("    " if is_last else "|   ")
        for idx, kid in enumerate(kids):
            render_node(kid, child_prefix, idx == len(kids) - 1)

    for idx, r in enumerate(roots):
        render_node(r, "", idx == len(roots) - 1)

    if len(chars) > emitted:
        lines.append(f"... ({len(chars) - emitted} more descendants omitted; pass --max-nodes to expand)")

    lines.append("-" * 78)
    lines.append(f"Key Dynasty Events ({len(house_events)} total, showing up to 25):")
    for ev in house_events[:25]:
        lines.append(f"  [Year {ev['year']:5d}] (Impact {ev['impact_score']:2d}) {ev['summary']}")

    return "\n".join(lines)


def run_batch_test(
    num_seeds: int = 20,
    years: int = 10_000,
    start_seed: int = 1,
) -> tuple[list[dict[str, Any]], str]:
    """Run multiple independent seeds headless and return comparative statistics."""
    t_start = time.perf_counter()
    results: list[dict[str, Any]] = []

    for offset in range(num_seeds):
        seed = start_seed + offset
        engine = SimulationEngine(
            SimulationConfig(
                seed=seed,
                years=years,
                snapshot_interval=max(10, years // 500),
            )
        )
        res = engine.run()
        results.append(dict(res.stats))

    total_elapsed = time.perf_counter() - t_start
    survived = [r for r in results if r["outcome"] == "SURVIVED"]
    extinct = [r for r in results if r["outcome"] == "EXTINCTION"]

    lines: list[str] = [
        f"=== BATCH SIMULATION BENCHMARK ({num_seeds} seeds x {years:,} years) ===",
        f"Total Wall Time: {total_elapsed:.2f}s (avg {total_elapsed / max(num_seeds, 1):.3f}s/seed)",
        (
            f"Survival Rate: {len(survived)}/{num_seeds} ({100.0 * len(survived) / max(num_seeds, 1):.1f}%) | "
            f"Extinctions: {len(extinct)}"
        ),
        "-" * 102,
        (
            f"{'Seed':>4} | {'Outcome':<10} | {'Years':>6} | {'FinalPop':>9} | {'PeakPop':>9} | "
            f"{'Towns':>5} | {'Tech':>5} | {'Bonds(F/L)':>10} | {'Razed':>5} | {'Time(s)':>7}"
        ),
        "-" * 102,
    ]

    for r in results:
        bonds_str = f"{r['dragonbond_forged']}/{r['dragonbond_lost']}"
        lines.append(
            f"{r['seed']:>4} | {r['outcome']:<10} | {r['years_simulated']:>6} | "
            f"{r['final_population']:>9,} | {r['peak_population']:>9,} | "
            f"{r['active_settlements']:>5} | {r['avg_tech_level']:>5.2f} | "
            f"{bonds_str:>10} | {r['settlements_razed']:>5} | {r['elapsed_seconds']:>7.3f}"
        )

    lines.append("-" * 102)
    final_pops = [int(r["final_population"]) for r in results]
    peak_pops = [int(r["peak_population"]) for r in results]
    bonds_forged = [int(r["dragonbond_forged"]) for r in results]
    bonds_lost = [int(r["dragonbond_lost"]) for r in results]
    razed_vals = [int(r["settlements_razed"]) for r in results]
    lines.append(
        "Aggregate Stats: "
        f"Median Final Pop={int(statistics.median(final_pops)):,} | "
        f"Mean Peak Pop={int(statistics.mean(peak_pops)):,} | "
        f"Avg Dragonbonds Forged={statistics.mean(bonds_forged):.2f} (Lost={statistics.mean(bonds_lost):.2f}) | "
        f"Avg Settlements Razed={statistics.mean(razed_vals):.2f}"
    )

    return results, "\n".join(lines)


def format_pantheon_chronicle(db_path: str | Path, max_events: int = 25) -> str:
    """Summarize the rise, divine rank shifts, schisms, falls, ascensions & cult outbreaks of the 10 domains."""
    meta = load_run_meta(db_path)
    deities = load_pantheon(db_path)
    events = load_events(db_path, min_impact=6, limit=None)
    faith_types = {
        "DEITY_FALLEN",
        "MORTAL_ASCENSION",
        "FAITH_SCHISM",
        "APOCALYPTIC_CULT_BORN",
        "FAITH_CONVERTED",
    }
    faith_events = [e for e in events if e["event_type"] in faith_types]

    lines: list[str] = [
        f"=== 10-DOMAIN PANTHEON CHRONICLE (Seed {meta.get('seed')}, {meta.get('years_simulated', 0):,}y) ===",
        f"{'Domain':<10} | {'Deity':<22} | {'Align':<7} | {'Final Rank':<12} | {'Share':>6} | {'Peak':>6} | {'Schism Sects'}",
        "-" * 102,
    ]
    for d in deities:
        sects = ", ".join(d["schism_sects"]) if d["schism_sects"] else "Orthodox only"
        asc = " *" if d.get("ascended_from") else ""
        lines.append(
            f"{d['domain']:<10} | {d['name'] + asc:<22} | {d['alignment']:<7} | "
            f"{d['divine_rank']:<12} | {d['worshiper_share'] * 100:>5.1f}% | {d['peak_share'] * 100:>5.1f}% | {sects}"
        )
    lines.append("-" * 102)
    lines.append(
        f"Faith Events -> Fallen: {sum(1 for e in faith_events if e['event_type'] == 'DEITY_FALLEN')} | "
        f"Ascensions: {sum(1 for e in faith_events if e['event_type'] == 'MORTAL_ASCENSION')} | "
        f"Schisms: {sum(1 for e in faith_events if e['event_type'] == 'FAITH_SCHISM')} | "
        f"Apocalyptic Cults: {sum(1 for e in faith_events if e['event_type'] == 'APOCALYPTIC_CULT_BORN')} | "
        f"Conversions: {sum(1 for e in faith_events if e['event_type'] == 'FAITH_CONVERTED')}"
    )
    major_faith = [e for e in faith_events if e["event_type"] != "FAITH_CONVERTED"][:max_events]
    if major_faith:
        lines.append("\nKey Divine Turning Points:")
        for ev in major_faith:
            lines.append(f"  [Y{ev['year']:>5}] [{ev['event_type']:<21}] {ev['summary']}")
    return "\n".join(lines)


# ------------------------------------------------------------------
# Dynamic Ages (Automatic Era Naming from Dominant Event Clusters)
# ------------------------------------------------------------------
_ROMAN_NUMERALS: tuple[str, ...] = (
    "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII",
    "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX",
)

_AGE_THEME_EVENT_MAP: dict[str, set[str]] = {
    "EMBERS": {
        "DRAGON_MIGRATION",
        "DRAGON_MIGRATION_BURN",
        "DRAGON_MIGRATION_WARDED",
        "ELDER_WYRM_SURGE",
        "DRAGONBOND_FORGED",
        "DRAGONBOND_LOST",
        "VOLCANIC_ERUPTION",
        "ASH_WINTER_BLIGHT",
    },
    "BLOOD_WAR": {
        "ABYSSAL_RIFT_OPENED",
        "ABYSSAL_RIFT_CLOSED",
        "BLOOD_WAR_CLASH",
        "BLOOD_WAR_TRUCE",
        "INFERNAL_PACT_SIGNED",
        "PACT_BROKEN",
        "CELESTIAL_HOST_DESCENDED",
        "DIVINE_CHOSEN_ANOINTED",
        "CORPSE_BOMB_OUTBREAK",
    },
    "SPELLPLAGUE": {
        "SPELLPLAGUE_TRIGGERED",
        "DEAD_MAGIC_ZONE_FORMED",
        "FORBIDDEN_RITUAL_SUCCEEDED",
        "TECH_LOST",
        "ARCHIVE_BURNED",
        "MAGICAL_CATASTROPHE",
        "WILD_MAGIC_ZONE_FORMED",
        "MYTHAL_SHATTERED",
        "ANCIENT_CURSE_BACKFIRE",
    },
    "UNDEAD": {
        "LICH_ASCENDED",
        "LICH_REFORMED",
        "LICH_DESTROYED",
        "NECROPOLIS_RISEN",
        "ANTI_LICH_CRUSADE",
    },
    "SCHISM": {
        "FAITH_SCHISM",
        "DEITY_FALLEN",
        "MORTAL_ASCENSION",
        "APOCALYPTIC_CULT_BORN",
        "HOLY_WAR_DECLARED",
        "FAITH_CONVERTED",
    },
    "TRADE": {
        "TRADE_ROUTE_ESTABLISHED",
        "TRADE_ROUTE_RESTORED",
        "TRADE_ROUTE_DISRUPTED",
        "TRADE_SUPPLY_SHOCK",
        "TRADE_WAR_DECLARED",
        "ZHENTARIM_SMUGGLING",
        "FAUNA_DOMESTICATED",
        "ARCHIVE_BUILT",
        "ALLIANCE_FORMED",
        "MARRIAGE_ALLIANCE",
        "ECONOMIC_MIGRATION",
        "CULTURAL_EXCHANGE",
        "TRADE_EMBARGO",
        "EMBARGO_LIFTED",
        "TRADE_PACT_SIGNED",
        "EMBASSY_ESTABLISHED",
        "ENVOY_REJECTED",
        "ENVOY_LOST",
        "CONTINENT_DISCOVERED",
        "FIRST_CONTACT",
        "THALASSOCRACY_RISES",
        "OVERSEAS_COLONY_FOUNDED",
        "COLONY_SHIP_DEPARTED",
        "COLONY_SHIP_LOST",
        "EXPEDITION_LOST_AT_SEA",
        "OVERSEAS_MIGRATION_DEPARTED",
        "OVERSEAS_MIGRATION_LOST_AT_SEA",
        "AREAL_SOUND_SHIFT",
    },
    "FRACTURED": {
        "WAR_DECLARED",
        "MAJOR_BATTLE",
        "CITY_SACKED",
        "CIVIL_WAR_SECESSION",
        "DYNASTIC_COUP",
        "SETTLEMENT_RAZED",
        "FACTION_COLLAPSED",
        "PEACE_TREATY",
        "REGENCY_BEGUN",
        "REGENT_USURPATION",
        "SUCCESSION_DISPUTE",
        "INHERITANCE_CLAIMED",
        "COURT_ASSASSINATION",
        "HOUSE_RIVALRY",
        "REFUGEE_EXODUS",
        "PERSECUTION_EXODUS",
        "REFUGEES_TURNED_AWAY",
    },
    "RELICS": {
        "ARTIFACT_FORGED",
        "ARTIFACT_REDISCOVERED",
        "ARTIFACT_LOOTED",
        "DUNGEON_FORMED",
        "DUNGEON_DELVED",
        "DUNGEON_THREAT_AWAKENED",
        "TECH_REDISCOVERED",
        "HERO_RETIRED",
        "COLONY_FOUNDED",
        "EMERGENT_RACE_BORN",
        "MAGICAL_ACADEMY_FOUNDED",
        "ARCANE_ORDER_FOUNDED",
        "MYTHAL_WOVEN",
        "MAGE_MIGRATION",
        "ANCIENT_INSCRIPTION_FOUND",
        "LANGUAGE_DECIPHERED",
        "ANCIENT_SECRET_UNLOCKED",
        "CULTURE_HYBRIDIZED",
        "CULTURE_DIVERGED",
        "CULTURE_SHIFTED",
    },
}

_EVENT_TO_AGE_THEME: dict[str, str] = {
    et: theme for theme, types in _AGE_THEME_EVENT_MAP.items() for et in types
}

_AGE_TITLES: dict[str, tuple[str, ...]] = {
    "EMBERS": (
        "The Age of Embers",
        "The Wyrmfire Reckoning",
        "The Ash-Choked Centuries",
        "The Second Age of Embers",
    ),
    "BLOOD_WAR": (
        "The First Blood War",
        "The Second Blood War",
        "The Abyssal Reckoning",
        "The Infernal Tide",
    ),
    "SPELLPLAGUE": (
        "The Blue-Fire Dark Age",
        "The Shattered Weave",
        "The Netherese Hubris",
        "The Dead-Magic Centuries",
    ),
    "UNDEAD": (
        "The Undying Reign",
        "The Pale Dominion",
        "The Phylactery Wars",
        "The Ashen Necropolis",
    ),
    "SCHISM": (
        "The Age of Schisms",
        "The Fractured Faiths",
        "The Twilight of the Gods",
        "The Heretic Crusades",
    ),
    "TRADE": (
        "The Long Trade",
        "The Gilded Crossroads",
        "The Merchant Centuries",
        "The Caravan Era",
    ),
    "FRACTURED": (
        "The Fractured Millennium",
        "The Age of Broken Crowns",
        "The Iron Strife",
        "The Sundering Wars",
    ),
    "RELICS": (
        "The Age of Relics",
        "The Delvers' Dawn",
        "The Heroic Renaissance",
        "The Unburied Past",
    ),
}

_AGE_THEME_COLORS: dict[str, str] = {
    "EMBERS": "#e07a3f",
    "BLOOD_WAR": "#c026d3",
    "SPELLPLAGUE": "#0ea5e9",
    "UNDEAD": "#10b981",
    "SCHISM": "#f43f5e",
    "TRADE": "#eab308",
    "FRACTURED": "#ef4444",
    "RELICS": "#8b5cf6",
}


_AGE_THEME_PROSE: dict[str, str] = {
    "EMBERS": "ash-choked skies, wyrmfire migrations, and desperate frontier survival",
    "BLOOD_WAR": "planar incursions, abyssal rifts, and infernal pacts",
    "SPELLPLAGUE": "arcane upheaval, weave instability, and forbidden sorcery",
    "UNDEAD": "necromantic dominion, lichdom, and crusades against the undying",
    "SCHISM": "theological rifts, falling gods, and sectarian crusades",
    "TRADE": "mercantile expansion, maritime routes, and economic rivalries",
    "FRACTURED": "dynastic wars, civil secessions, and shifting royal crowns",
    "RELICS": "exploration, rediscovered lore, and rising arcane institutions",
}

_EPOCH_WAR_TYPES = frozenset({
    "WAR_DECLARED", "TRADE_WAR_DECLARED", "HOLY_WAR_DECLARED",
    "ANTI_LICH_CRUSADE", "CIVIL_WAR_SECESSION", "GUILD_WAR",
})
_EPOCH_BATTLE_TYPES = frozenset({
    "MAJOR_BATTLE", "CITY_SACKED", "SETTLEMENT_RAZED", "BLOOD_WAR_CLASH",
})
_EPOCH_DISCOVERY_TYPES = frozenset({
    "ARCANE_BREAKTHROUGH", "MAGICAL_DISCOVERY_MADE", "RELIC_DISCOVERED",
    "TECH_REDISCOVERED", "ARTIFACT_FORGED", "MYTHAL_WOVEN",
    "LANGUAGE_DECIPHERED", "ANCIENT_SECRET_UNLOCKED", "CONTINENT_DISCOVERED",
    "ARCANE_INSTITUTION_FOUNDED", "MAGICAL_ACADEMY_FOUNDED",
})
_EPOCH_DISASTER_TYPES = frozenset({
    "DRAGON_MIGRATION_BURN", "ASH_WINTER_BLIGHT", "CONTINENTAL_PLAGUE",
    "PLAGUE_OUTBREAK", "PORT_PLAGUE", "CORPSE_BOMB_OUTBREAK",
    "ABYSSAL_RIFT_OPENED", "SPELLPLAGUE_TRIGGERED", "MAGICAL_CATASTROPHE",
    "DEAD_MAGIC_ZONE_FORMED", "ELDER_WYRM_SURGE", "TECH_LOST",
})
_HOUSE_NAME_RE = re.compile(r"\bHouse\s+([A-Z][a-zA-Z'-]{2,})\b")


def extract_dynamic_ages_from_events(
    events: list[Any],
    max_year: int,
) -> list[dict[str, Any]]:
    """
    Segment a simulation chronicle (0..max_year) into organic named Dynamic Ages
    using TF-IDF-normalized dominant event clusters and adjacent-theme merging,
    enriched with structured Epoch summaries, highlights, and era metrics.
    Accepts either EventLog dataclass instances or dict event rows.
    """
    safe_max = max(1, int(max_year))
    if not events:
        return [
            {
                "index": 1,
                "roman": "I",
                "name": "The Dawn Era",
                "theme": "RELICS",
                "color": _AGE_THEME_COLORS["RELICS"],
                "startYear": 0,
                "endYear": safe_max,
                "eventCount": 0,
                "summary": "A quiet era of early settlement.",
                "narrative": "Early settlers charted the coast and laid the first foundations of civilization.",
                "highlights": [],
                "stats": {"wars": 0, "battles": 0, "discoveries": 0, "disasters": 0, "majorEvents": 0},
                "dominantRealms": [],
            }
        ]

    # Normalize event records into lightweight tuples (id, year, event_type, impact_score, summary, cause_relation)
    norm: list[tuple[int, int, str, int, str, str | None]] = []
    for idx_e, e in enumerate(events, start=1):
        if isinstance(e, dict):
            eid = int(e.get("id", idx_e))
            yr = int(e.get("year", 0))
            et = str(e.get("event_type", e.get("eventType", "")))
            imp = int(e.get("impact_score", e.get("impactScore", 5)))
            sm = str(e.get("summary", ""))
            cr = e.get("cause_relation", e.get("causeRelation"))
        else:
            eid = int(getattr(e, "id", idx_e))
            yr = int(e.year)
            et = str(e.event_type)
            imp = int(e.impact_score)
            sm = str(e.summary)
            cr = getattr(e, "cause_relation", None)
        norm.append((eid, yr, et, imp, sm, str(cr) if cr else None))

    # Choose adaptive base window (~24 slices across the timeline, 100..450y each)
    target_windows = max(4, min(28, safe_max // 350 if safe_max >= 2000 else max(4, safe_max // 120)))
    win_size = max(50, int(round(safe_max / target_windows)))
    num_bins = max(1, (safe_max + win_size - 1) // win_size)

    # Aggregate raw impact-weighted theme scores per bin and globally
    bin_scores: list[dict[str, float]] = [{} for _ in range(num_bins)]
    bin_counts: list[int] = [0] * num_bins
    bin_top_by_theme: list[dict[str, tuple[int, str, str]]] = [{} for _ in range(num_bins)]
    global_theme_totals: dict[str, float] = {}

    for _eid, yr, et, imp, sm, _cr in norm:
        b = min(num_bins - 1, max(0, yr // win_size))
        bin_counts[b] += 1
        theme = _EVENT_TO_AGE_THEME.get(et)
        if theme:
            w = float(max(1, imp - 2)) ** 1.45
            bin_scores[b][theme] = bin_scores[b].get(theme, 0.0) + w
            global_theme_totals[theme] = global_theme_totals.get(theme, 0.0) + w
            prev = bin_top_by_theme[b].get(theme)
            if prev is None or imp > prev[0]:
                bin_top_by_theme[b][theme] = (imp, et, sm)

    # Compute TF-IDF lift per bin so bursty iconic crises (Spellplague, Blood War, Schism, Undead, Embers) pop cleanly!
    total_global = sum(global_theme_totals.values()) or 1.0
    bin_themes: list[str] = []
    for b in range(num_bins):
        scores = bin_scores[b]
        if not scores:
            bin_themes.append("RELICS")
            continue
        bin_total = sum(scores.values()) or 1.0
        best_theme = "FRACTURED"
        best_lift = -1.0
        for theme, val in sorted(scores.items()):
            local_share = val / bin_total
            global_share = max(0.015, global_theme_totals.get(theme, 1.0) / total_global)
            lift = local_share / (global_share ** 0.92)
            if lift > best_lift:
                best_lift = lift
                best_theme = theme
        bin_themes.append(best_theme)

    # Build contiguous segments by merging identical adjacent themes
    segments: list[dict[str, Any]] = []
    for b in range(num_bins):
        st_yr = b * win_size
        en_yr = min(safe_max, (b + 1) * win_size)
        theme = bin_themes[b]
        top_ev = bin_top_by_theme[b].get(theme)
        if segments and segments[-1]["theme"] == theme:
            segments[-1]["endYear"] = en_yr
            segments[-1]["eventCount"] += bin_counts[b]
            if top_ev is not None:
                cur_top = segments[-1]["_top"]
                if cur_top is None or top_ev[0] > cur_top[0]:
                    segments[-1]["_top"] = top_ev
        else:
            segments.append(
                {
                    "theme": theme,
                    "startYear": st_yr,
                    "endYear": en_yr,
                    "eventCount": bin_counts[b],
                    "_top": top_ev,
                }
            )

    # Collapse overly fragmented timelines to at most 11 crisp, readable ages
    while len(segments) > 11:
        idx = min(range(len(segments)), key=lambda i: (segments[i]["endYear"] - segments[i]["startYear"], i))
        if idx == 0:
            target = 1
        elif idx == len(segments) - 1:
            target = idx - 1
        else:
            left_span = segments[idx - 1]["endYear"] - segments[idx - 1]["startYear"]
            right_span = segments[idx + 1]["endYear"] - segments[idx + 1]["startYear"]
            target = idx - 1 if left_span >= right_span else idx + 1
        seg = segments.pop(idx)
        t_idx = target if target < idx else target - 1
        segments[t_idx]["startYear"] = min(segments[t_idx]["startYear"], seg["startYear"])
        segments[t_idx]["endYear"] = max(segments[t_idx]["endYear"], seg["endYear"])
        segments[t_idx]["eventCount"] += seg["eventCount"]

    if segments:
        segments[0]["startYear"] = 0
        segments[-1]["endYear"] = safe_max

    # Bucket normalized events into final segments for rich Epoch summaries
    seg_events: list[list[tuple[int, int, str, int, str, str | None]]] = [[] for _ in segments]
    for rec in norm:
        yr = rec[1]
        for s_idx, seg in enumerate(segments):
            if seg["startYear"] <= yr <= seg["endYear"]:
                seg_events[s_idx].append(rec)
                break

    # Ensure Year 0..max_year continuous coverage & assign unique evocative titles + Epoch summaries
    used_theme_counts: dict[str, int] = {}
    ages: list[dict[str, Any]] = []
    for i, seg in enumerate(segments):
        theme = seg["theme"]
        occ = used_theme_counts.get(theme, 0)
        used_theme_counts[theme] = occ + 1
        titles = _AGE_TITLES.get(theme, ("The Turning Age",))
        if occ < len(titles):
            name = titles[occ]
        else:
            name = f"{titles[0]} ({_ROMAN_NUMERALS[min(occ, len(_ROMAN_NUMERALS) - 1)]})"

        if i == 0 and seg["startYear"] == 0 and theme == "FRACTURED" and (seg["endYear"] - seg["startYear"]) >= 900:
            name = "The Fractured Millennium"

        evs = seg_events[i]
        wars = sum(1 for _eid, _yr, et, _imp, _sm, _cr in evs if et in _EPOCH_WAR_TYPES)
        battles = sum(1 for _eid, _yr, et, _imp, _sm, _cr in evs if et in _EPOCH_BATTLE_TYPES)
        discoveries = sum(1 for _eid, _yr, et, _imp, _sm, _cr in evs if et in _EPOCH_DISCOVERY_TYPES)
        disasters = sum(1 for _eid, _yr, et, _imp, _sm, _cr in evs if et in _EPOCH_DISASTER_TYPES)
        major_events = sum(1 for _eid, _yr, _et, imp, _sm, _cr in evs if imp >= 7)

        # Pick up to 4 diverse high-impact landmark highlights for the era
        ranked = sorted(evs, key=lambda r: (r[3], 1 if _EVENT_TO_AGE_THEME.get(r[2]) == theme else 0, -r[1]), reverse=True)
        chosen: list[tuple[int, int, str, int, str, str | None]] = []
        seen_types: dict[str, int] = {}
        for rec in ranked:
            if len(chosen) >= 4:
                break
            et = rec[2]
            if seen_types.get(et, 0) >= 2 and len(ranked) > 6:
                continue
            seen_types[et] = seen_types.get(et, 0) + 1
            chosen.append(rec)
        chosen.sort(key=lambda r: (r[1], r[0]))

        highlights = [
            {
                "id": eid,
                "year": yr,
                "eventType": et,
                "impactScore": imp,
                "summary": sm if len(sm) <= 150 else sm[:147].rstrip() + "...",
                "causeRelation": cr,
            }
            for eid, yr, et, imp, sm, cr in chosen
        ]

        # Extract dominant noble houses / powers mentioned in era events
        house_counts: dict[str, int] = {}
        for _eid, _yr, _et, imp, sm, _cr in evs:
            if imp < 5:
                continue
            for m in _HOUSE_NAME_RE.finditer(sm):
                hname = f"House {m.group(1)}"
                house_counts[hname] = house_counts.get(hname, 0) + imp
        dominant_realms = [
            h for h, _score in sorted(house_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
        ]

        top = seg.get("_top")
        landmark = (
            chosen[0][4]
            if chosen and (top is None or chosen[0][3] >= top[0])
            else (top[2] if top else f"Dominated by {theme.lower().replace('_', ' ')} upheavals.")
        )
        if len(landmark) > 135:
            landmark = landmark[:132].rstrip() + "..."

        # Build concise 2-3 sentence Epoch narrative
        span = max(1, int(seg["endYear"]) - int(seg["startYear"]))
        theme_prose = _AGE_THEME_PROSE.get(theme, "turbulent historical change")
        pulse_parts: list[str] = []
        if wars:
            pulse_parts.append(f"{wars} war{'s' if wars != 1 else ''}")
        if battles:
            pulse_parts.append(f"{battles} major clash{'es' if battles != 1 else ''}")
        if disasters:
            pulse_parts.append(f"{disasters} catastrophe{'s' if disasters != 1 else ''}")
        if discoveries:
            pulse_parts.append(f"{discoveries} breakthrough{'s' if discoveries != 1 else ''}")
        pulse_str = ", ".join(pulse_parts[:3]) if pulse_parts else f"{len(evs)} recorded events"
        narrative_sentences = [
            f"Spanning {span} years (Y{int(seg['startYear'])}–Y{int(seg['endYear'])}), {name} was defined by {theme_prose}, marked by {pulse_str}."
        ]
        if dominant_realms:
            narrative_sentences.append(
                f"Great lineages such as {', '.join(dominant_realms[:2])} shaped the balance of the realm."
            )
        if highlights:
            peak_h = max(highlights, key=lambda h: h["impactScore"])
            narrative_sentences.append(f"Defining turning point (Y{peak_h['year']}): {peak_h['summary']}")

        roman = _ROMAN_NUMERALS[i] if i < len(_ROMAN_NUMERALS) else str(i + 1)
        ages.append(
            {
                "index": i + 1,
                "roman": roman,
                "name": name,
                "theme": theme,
                "color": _AGE_THEME_COLORS.get(theme, "#d4a24c"),
                "startYear": int(seg["startYear"]),
                "endYear": int(seg["endYear"]),
                "eventCount": int(seg["eventCount"]),
                "summary": landmark,
                "narrative": " ".join(narrative_sentences),
                "highlights": highlights,
                "stats": {
                    "wars": wars,
                    "battles": battles,
                    "discoveries": discoveries,
                    "disasters": disasters,
                    "majorEvents": major_events,
                },
                "dominantRealms": dominant_realms,
            }
        )
    return ages


def extract_dynamic_ages(db_path: str | Path) -> list[dict[str, Any]]:
    """Load events from SQLite and compute the simulation's named Dynamic Ages."""
    meta = load_run_meta(db_path)
    max_year = int(meta.get("years_simulated", 1))
    events = load_events(db_path, min_impact=4, limit=None)
    return extract_dynamic_ages_from_events(events, max_year)


def format_ages_report(db_path: str | Path) -> str:
    """Format a readable CLI summary of all automatically named Dynamic Ages."""
    meta = load_run_meta(db_path)
    ages = extract_dynamic_ages(db_path)
    lines: list[str] = [
        f"=== DYNAMIC AGES OF THE CONTINENT (Seed {meta.get('seed')}, {meta.get('years_simulated', 0):,}y) ===",
        f"{'Era':<4} | {'Years':<13} | {'Theme':<11} | {'Era Name':<28} | {'Landmark Event'}",
        "-" * 112,
    ]
    for a in ages:
        span = f"{a['startYear']:,}-{a['endYear']:,}"
        lines.append(
            f"{a['roman']:<4} | {span:<13} | {a['theme']:<11} | {a['name']:<28} | {a['summary']}"
        )
        if a.get("narrative"):
            lines.append(f"     {a['narrative']}")
    return "\n".join(lines)


def format_magic_report(db_path: str | Path) -> str:
    """Format a readable CLI report of Ley Lines, Arcane Orders, Mythals & Wild Magic Zones."""
    from simworld.storage import load_magic_ecosystem

    meta = load_run_meta(db_path)
    data = load_magic_ecosystem(db_path)
    lines: list[str] = [
        f"=== ARCANE MAGIC ECOSYSTEM (Seed {meta.get('seed')}, {meta.get('years_simulated', 0):,}y) ===",
        (
            f"Ley Lines: {len(data['ley_lines'])} | Arcane Orders: {len(data['arcane_orders'])} | "
            f"Wild Magic Zones: {len(data['wild_magic_zones'])} | "
            f"Academies Founded: {meta.get('academies_founded', 0)} | "
            f"Mythals Woven/Shattered: {meta.get('mythals_woven', 0)}/{meta.get('mythals_shattered', 0)} | "
            f"Avg Arcane: {meta.get('avg_arcane_level', 0.0)}"
        ),
        "\nLey Lines:",
    ]
    for ll in data["ley_lines"]:
        pts_str = " -> ".join(f"({p[0]:.0f},{p[1]:.0f})" for p in ll["points"])
        lines.append(f"  #{ll['id']} {ll['name']} (Power {ll['power']}): {pts_str}")

    if data["arcane_orders"]:
        lines.append("\nArcane Orders:")
        for o in data["arcane_orders"]:
            status = "ACTIVE" if o["active"] else "DORMANT"
            lines.append(
                f"  - {o['name']} [{o['school']}] | Founded Y{o['founded_year']} | {status} | "
                f"Chapters: {len(o['member_settlement_ids'])} | Experiments: {o['experiments_run']}"
            )

    if data["wild_magic_zones"]:
        lines.append("\nWild Magic Zones:")
        for wmz in data["wild_magic_zones"]:
            state = "ACTIVE" if wmz["active"] else "CALMED"
            lines.append(
                f"  - #{wmz['id']} around {wmz['origin_name']} ({wmz['x']:.0f},{wmz['y']:.0f}, r={wmz['radius']}) "
                f"| Y{wmz['created_year']}-{wmz['expires_year']} [{state}] | Wild Surges: {wmz['surges_count']}"
            )
    return "\n".join(lines)


def format_guilds_report(db_path: str | Path, limit: int = 12) -> str:
    """Format complete dossiers for all independent Guilds, Orders & Institutions."""
    from simworld.storage import load_guilds

    meta = load_run_meta(db_path)
    guilds = load_guilds(db_path)
    if not guilds:
        return "No independent Guilds or Institutions recorded in this simulation."
    name_by_id = {g["id"]: g["name"] for g in guilds}
    shown = guilds if limit == 0 else guilds[:limit]
    lines: list[str] = [
        f"=== INDEPENDENT GUILDS & INSTITUTIONS ({len(shown)}/{len(guilds)} · Seed {meta.get('seed')}) ===",
        (
            f"Active: {meta.get('guilds_active', 0)}/{meta.get('guilds_founded', len(guilds))} | "
            f"Assassinations: {meta.get('guild_assassinations', 0)} | "
            f"Royal Defiances: {meta.get('guild_defiances', 0)} | "
            f"Economic Leverages: {meta.get('guild_leverages', 0)} | "
            f"Guild Wars: {meta.get('guild_wars', 0)}"
        ),
    ]
    for g in shown:
        status = "ACTIVE" if g["active"] else f"DISSOLVED Y{g['dissolved_year']}"
        allies = ", ".join(name_by_id.get(aid, f"#{aid}") for aid in g["allied_guild_ids"]) or "None"
        rivals = ", ".join(name_by_id.get(rid, f"#{rid}") for rid in g["rival_guild_ids"]) or "None"
        chapters = ", ".join(g["territory_names"]) if g["territory_names"] else "Nomadic"
        lines.append(
            f"\n#{g['id']} {g['name']} [{g['guild_type']}] ({status} · Founded Y{g['founding_year']:,})\n"
            f"   Leader: {g['leader_name']} | Members: {g['members_count']} | "
            f"Reputation: {g['reputation']:+.0f} | Resources: {int(g['resources'])}\n"
            f"   Territory ({len(g['territory_settlement_ids'])}): {chapters}\n"
            f"   Allies: {allies} | Rivals: {rivals}"
        )
        for rec in g["historical_records"][-5:]:
            lines.append(f"     Y{int(rec['year']):>5} [{rec['event']:<13}] {rec['detail']}")
    return "\n".join(lines)


def format_houses_report(db_path: str | Path, limit: int = 15) -> str:
    """Format dossiers of the highest-prestige Noble Houses, Marriage Alliances, Rivalries & Intrigue."""
    from simworld.storage import load_noble_houses

    meta = load_run_meta(db_path)
    houses = load_noble_houses(db_path)
    if not houses:
        return "No Noble Houses recorded in this simulation."
    shown = houses if limit == 0 else houses[:limit]
    lines: list[str] = [
        f"=== NOBLE HOUSES & COURT INTRIGUE ({len(shown)}/{len(houses)} · Seed {meta.get('seed')}) ===",
        (
            f"Marriages: {meta.get('marriages_forged', 0)} | "
            f"Regencies/Usurpations: {meta.get('regencies_begun', 0)}/{meta.get('regent_usurpations', 0)} | "
            f"Disputes/Unions: {meta.get('succession_disputes', 0)}/{meta.get('inheritances_claimed', 0)} | "
            f"Court Assassinations: {meta.get('court_assassinations', 0)} | "
            f"Rivalries: {meta.get('house_rivalries', 0)}"
        ),
        f"{'House':<16} | {'Race':<11} | {'Span':<13} | {'Prest':>5} | {'Marr':>4} | {'Clm':>3} | {'Plot':>4} | {'Allies / Rivals'}",
        "-" * 108,
    ]
    for h in shown:
        span = f"Y{h['founded_year']}-" + (f"Y{h['extinct_year']}" if h["extinct_year"] is not None else "alive")
        allies = ", ".join(h["married_houses"][:3]) or "-"
        rivals = ", ".join(h["rival_houses"][:3]) or "-"
        cadet = f" (Cadet of {h['parent_house_name']})" if h.get("parent_house_name") else ""
        bt = ", ".join(h.get("bloodline_traits") or []) or "none"
        lines.append(
            f"{h['name']:<16} | {h['race']:<11} | {span:<13} | {h['prestige']:5.0f} | "
            f"{h['marriages_count']:4d} | {h['claims_pressed']:3d} | {h['assassinations_plotted']:4d} | "
            f"M:[{allies}] R:[{rivals}]{cadet}"
        )
        lines.append(
            f"   Motto: \"{h.get('motto', 'Honor Through Endurance')}\" | Heraldry: {h.get('heraldry', 'N/A')} | "
            f"Gen {h.get('generation_count', 1)} | Bloodline: {bt}"
        )
    return "\n".join(lines)


def format_character_bio_report(
    db_path: str | Path,
    *,
    char_id: int | None = None,
    house: str | None = None,
) -> str:
    """Step 7.6: Format a strictly event-grounded historical biography from a simulation DB."""
    from simworld.characters import format_character_biography, generate_character_biography_from_db

    target_id = char_id
    if target_id is None:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        try:
            if house:
                row = conn.execute(
                    "SELECT id FROM characters WHERE LOWER(house) = LOWER(?) ORDER BY reputation DESC, id ASC LIMIT 1",
                    (house,),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT id FROM characters ORDER BY reputation DESC, id ASC LIMIT 1"
                ).fetchone()
            if row is None:
                return "No matching character found in database."
            target_id = int(row["id"])
        finally:
            conn.close()
    bio = generate_character_biography_from_db(db_path, target_id)
    return format_character_biography(bio)


def format_migrations_report(db_path: str | Path, limit: int = 20) -> str:
    """Format a readable CLI report of Refugee Exoduses, Persecution Flights, Economic Migrations & Cultural Exchange."""
    from simworld.storage import load_migration_waves

    meta = load_run_meta(db_path)
    waves = load_migration_waves(db_path)
    if not waves:
        return "No Migration or Refugee waves recorded in this simulation."
    shown = waves if limit == 0 else waves[:limit]
    lines: list[str] = [
        f"=== MIGRATION WAVES & REFUGEE EXODUSES ({len(shown)}/{len(waves)} · Seed {meta.get('seed')}) ===",
        (
            f"Total Moved: {meta.get('total_migrants_moved', 0):,} | "
            f"War/Disaster Refugees: {meta.get('refugees_war', 0)}/{meta.get('refugees_disaster', 0)} | "
            f"Persecution: {meta.get('persecution_exoduses', 0)} | "
            f"Economic: {meta.get('economic_migrations', 0)} | "
            f"Cultural Exchanges: {meta.get('cultural_exchanges', 0)} | "
            f"Turned Away: {meta.get('refugees_turned_away', 0)}"
        ),
        f"{'Year':>6} | {'Cause':<14} | {'Race':<10} | {'Count':>5} | {'Route':<34} | {'Outcome'}",
        "-" * 110,
    ]
    for w in shown:
        route = f"{w['origin_name']} -> {w['dest_name']}"
        if len(route) > 34:
            route = route[:31] + "..."
        if not w["accepted"]:
            outcome = "TURNED AWAY"
        elif w["cultural_exchange"]:
            tech = f" (+{w['tech_shared']})" if w["tech_shared"] else ""
            outcome = f"CULTURAL EXCHANGE{tech}"
        else:
            outcome = "ACCEPTED"
        lines.append(
            f"Y{w['year']:5d} | {w['cause']:<14} | {w['migrant_race']:<10} | {w['migrants_count']:5d} | "
            f"{route:<34} | {outcome}"
        )
    return "\n".join(lines)


def format_ancients_report(db_path: str | Path) -> str:
    """Format dossiers of all pre-timeline Ancient Civilizations, Ruins, Forgotten Languages & Magical Secrets."""
    from simworld.storage import load_ancient_civilizations

    meta = load_run_meta(db_path)
    civs = load_ancient_civilizations(db_path)
    if not civs:
        return "No Ancient Civilizations recorded in this simulation."
    lines: list[str] = [
        f"=== PRE-TIMELINE ANCIENT CIVILIZATIONS ({len(civs)} · Seed {meta.get('seed')}) ===",
        (
            f"Languages Deciphered: {meta.get('languages_deciphered', 0)}/{len(civs)} | "
            f"Magical Secrets Unlocked: {meta.get('ancient_secrets_unlocked', 0)}/{len(civs)} | "
            f"Translation Backfires: {meta.get('ancient_backfires', 0)}"
        ),
    ]
    for c in civs:
        lang_status = (
            f"DECIPHERED Y{c['deciphered_year']:,} by {c['deciphered_by_name']}"
            if c["language_deciphered"]
            else f"UNDECIPHERED ({c['decipher_progress']:.0f}%)"
        )
        sec_status = (
            f"UNLOCKED Y{c['secret_unlocked_year']:,} ({len(c['secret_holder_settlement_ids'])} cities)"
            if c["secret_unlocked"]
            else "SEALED"
        )
        lines.append(
            f"\n[{c['archetype']}] {c['name']} ({c['race_label']})\n"
            f"   Pre-Timeline Era: Year {c['rise_year']:,} to {c['fall_year']:,} | Fell to: {c['fall_cause']}\n"
            f"   Primordial Ruin : {c['ruin_name']} (#{c['ruin_dungeon_id']}) | Ancient Artifact: {c['artifact_name'] or 'None'}\n"
            f"   Forgotten Lang  : {c['language_name']} — {lang_status}\n"
            f"   Magical Secret  : {c['secret_name']} [{sec_status}] — {c['secret_effect']} (Backfires: {c['backfires_count']})"
        )
    return "\n".join(lines)


def format_festivals_report(db_path: str | Path, limit: int = 20) -> str:
    """Format a readable CLI report of Seasonal Events, Festivals & Living Civic Traditions."""
    meta = load_run_meta(db_path)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        ev_rows = conn.execute(
            """
            SELECT year, event_type, impact_score, summary
            FROM events
            WHERE event_type IN ('HARVEST_FESTIVAL', 'RELIGIOUS_FESTIVAL', 'ROYAL_WEDDING', 'ROYAL_CORONATION', 'MEMORIAL_DAY')
            ORDER BY year DESC
            """
            + (f" LIMIT {int(limit)}" if limit > 0 else "")
        ).fetchall()
        trad_rows = conn.execute(
            """
            SELECT name, urban_tier, civic_traditions_json
            FROM settlements
            WHERE alive = 1 AND civic_traditions_json != '[]'
            ORDER BY population DESC
            LIMIT 8
            """
        ).fetchall()
    finally:
        conn.close()

    lines: list[str] = [
        f"=== SEASONAL EVENTS, FESTIVALS & CIVIC TRADITIONS (Seed {meta.get('seed')}) ===",
        (
            f"Total Festivals: {meta.get('festivals_total', 0)} | "
            f"Harvest: {meta.get('harvest_festivals', 0)} | "
            f"Religious: {meta.get('religious_festivals', 0)} | "
            f"Royal Weddings: {meta.get('royal_weddings', 0)} | "
            f"Coronations: {meta.get('royal_coronations', 0)} | "
            f"Memorial Days: {meta.get('memorial_days', 0)}"
        ),
    ]
    if trad_rows:
        lines.append("\nLiving Civic Traditions:")
        for r in trad_rows:
            trads = json.loads(r["civic_traditions_json"])
            if trads:
                lines.append(f"  - {r['name']} ({r['urban_tier']}): " + " · ".join(trads))
    if ev_rows:
        lines.append(f"\nRecent Celebrations & Observances (showing {len(ev_rows)}):")
        for e in reversed(ev_rows):
            lines.append(
                f"  [Year {int(e['year']):5d}] (Impact {int(e['impact_score'])} | {e['event_type']:<18}) {e['summary']}"
            )
    else:
        lines.append("\nNo seasonal festivals recorded.")
    return "\n".join(lines)


def format_cultures_report(db_path: str | Path, limit: int = 15) -> str:
    """Format anthropological dossiers of independent & hybridized Cultures across the simulation."""
    from simworld.storage import load_cultures

    meta = load_run_meta(db_path)
    cultures = load_cultures(db_path)
    if not cultures:
        return "No independent Cultures recorded in this simulation."
    shown = cultures if limit == 0 else cultures[:limit]
    lines: list[str] = [
        f"=== TRUE CULTURAL IDENTITIES ({len(shown)}/{len(cultures)} · Seed {meta.get('seed')}) ===",
        (
            f"Living/Total: {meta.get('cultures_living', 0)}/{meta.get('cultures_total', len(cultures))} | "
            f"Hybridized: {meta.get('cultures_hybridized', 0)} | "
            f"Diverged: {meta.get('cultures_diverged', 0)} | "
            f"Legal Reforms: {meta.get('cultural_shifts', 0)} | "
            f"Royal Funerals: {meta.get('royal_funerals', 0)}"
        ),
    ]
    for c in shown:
        status = "LIVING" if c["extinct_year"] is None else f"EXTINCT Y{c['extinct_year']:,}"
        hyb = " [HYBRID]" if c["is_hybrid"] else ""
        parents = ", ".join(c["parent_culture_ids"]) if c["parent_culture_ids"] else "Independent Origin"
        div_txt = f" | Diverged via: {c['divergence_cause']}" if c.get("divergence_cause") else ""
        lang_id_txt = f" [{c['language_id']}]" if c.get("language_id") else ""
        lines.append(
            f"\n[{c['id']}] {c['name']}{hyb} ({c['origin_race']} · {status} · Est. Y{c['founded_year']:,})\n"
            f"   Ethos & Language : {c['ethos']} | Native Tongue: {c['native_language']} ({c['language_family']}){lang_id_txt}\n"
            f"   Values & Law     : {', '.join(c['social_values'])} | Law: {c['legal_system']} | Hierarchy: {c.get('social_hierarchy', 'N/A')}\n"
            f"   Family & Customs : {c.get('family_structure', 'N/A')} | Marriage: {c['marriage_custom']} | Funeral: {c['funeral_tradition']}\n"
            f"   Material Culture : Arch: {c['architecture_style']} | Dress: {c.get('clothing_style', 'N/A')} | Cuisine: {c.get('cuisine_style', 'N/A')}\n"
            f"   Arts & Music     : Art: {c.get('art_style', 'N/A')} | Music: {c.get('music_style', 'N/A')}\n"
            f"   Traditions       : {', '.join(c['cultural_traditions'])} | Lineage: {parents}{div_txt}"
        )
    return "\n".join(lines)


def format_languages_report(
    db_path: str | Path,
    *,
    family: str | None = None,
    limit: int = 20,
) -> str:
    """Format a readable CLI dossier of procedural Language Families, Phonology, Grammar, Lexicons & Evolution."""
    from simworld.storage import load_languages

    meta = load_run_meta(db_path)
    langs = load_languages(db_path, family=family)
    if not langs:
        return "No procedural Languages recorded in this simulation."
    shown = langs if limit == 0 else langs[:limit]
    living_cnt = sum(1 for lg in langs if lg["extinct_year"] is None)
    creole_cnt = sum(1 for lg in langs if lg["is_creole"])
    families = sorted({str(lg["family_name"]) for lg in langs})
    lines: list[str] = [
        f"=== PROCEDURAL LANGUAGES & EVOLUTION ({len(shown)}/{len(langs)} · Seed {meta.get('seed')}) ===",
        (
            f"Living/Total: {living_cnt}/{len(langs)} | Creoles: {creole_cnt} | "
            f"Families ({len(families)}): {', '.join(families)} | "
            f"Evolution Shifts Logged: {meta.get('language_evolutions', 0)}"
        ),
    ]
    for lg in shown:
        status = "LIVING" if lg["extinct_year"] is None else f"EXTINCT Y{lg['extinct_year']:,}"
        tag = " [CREOLE]" if lg["is_creole"] else ""
        gram = lg["grammar"]
        naming = lg["naming"]
        lex_sample = ", ".join(f"{k}={v}" for k, v in list(lg["lexicon"].items())[:6])
        shifts = "; ".join(lg["sound_shifts"][-3:]) if lg["sound_shifts"] else "None yet"
        loans = ", ".join(f"{k}:{v}" for k, v in list(lg["loanwords"].items())[:3]) if lg["loanwords"] else "None"
        lines.append(
            f"\n[{lg['id']}] {lg['name']}{tag} ({lg['family_name']} · {lg['evolution_stage']} Gen {lg['evolution_generation']} · {status})\n"
            f"   Grammar & Script : {gram.get('word_order')} | {gram.get('morphology')} | {gram.get('case_count')} cases | Gender: {gram.get('gender_system')} | Script: {gram.get('script_name')}\n"
            f"   Naming Convention: {naming.get('naming_order')} (Marker: '{naming.get('house_marker')}', Patronym: '-{naming.get('patronym_suffix')}')\n"
            f"   Core Lexicon     : {lex_sample}\n"
            f"   Sound Shifts     : {shifts}\n"
            f"   Loanwords        : {loans}"
        )
    return "\n".join(lines)


def _load_causal_events_index(db_path: str | Path) -> tuple[dict[int, dict[str, Any]], dict[int, list[int]]]:
    """Load all events from SQLite and build O(N) by_id and children_by_id adjacency maps."""
    events = load_events(db_path, min_impact=1, limit=None)
    by_id: dict[int, dict[str, Any]] = {}
    children: dict[int, list[int]] = {}
    for ev in events:
        eid = int(ev["id"])
        by_id[eid] = ev
        cid = ev.get("cause_event_id")
        if cid is not None:
            children.setdefault(int(cid), []).append(eid)
    return by_id, children


def extract_causal_chains(db_path: str | Path, top_n: int = 5) -> list[dict[str, Any]]:
    """
    Find the highest-narrative multi-step historical domino chains (ranked by cross-subsystem diversity,
    chain depth, and combined impact score).
    """
    from simworld.causality import EVENT_SUBSYSTEM

    by_id, children = _load_causal_events_index(db_path)
    if not by_id:
        return []

    # Compute deepest representative path from each causal root via iterative/memoized DFS
    memo_path: dict[int, list[int]] = {}
    memo_size: dict[int, int] = {}

    def best_path(eid: int) -> list[int]:
        cached = memo_path.get(eid)
        if cached is not None:
            return cached
        kids = children.get(eid, ())
        if not kids:
            res = [eid]
            memo_path[eid] = res
            memo_size[eid] = 1
            return res
        best_sub: list[int] = []
        best_score = (-1, -1, -1)
        total_desc = 1
        for k in kids:
            sub = best_path(k)
            total_desc += memo_size.get(k, 1)
            subs = {EVENT_SUBSYSTEM.get(by_id[x]["event_type"], "OTHER") for x in sub}
            imp = sum(int(by_id[x]["impact_score"]) for x in sub)
            sc = (len(subs), len(sub), imp)
            if sc > best_score:
                best_score = sc
                best_sub = sub
        res = [eid] + best_sub
        memo_path[eid] = res
        memo_size[eid] = total_desc
        return res

    roots = [eid for eid, ev in by_id.items() if ev.get("cause_event_id") is None and eid in children]
    chains: list[dict[str, Any]] = []
    for rid in roots:
        path_ids = best_path(rid)
        if len(path_ids) < 3:
            continue
        path_evs = [by_id[x] for x in path_ids]
        subsystems = list(dict.fromkeys(EVENT_SUBSYSTEM.get(e["event_type"], "OTHER") for e in path_evs))
        total_impact = sum(int(e["impact_score"]) for e in path_evs)
        chains.append(
            {
                "root_id": rid,
                "depth": len(path_ids),
                "total_descendants": memo_size.get(rid, len(path_ids)),
                "subsystems": subsystems,
                "total_impact": total_impact,
                "start_year": int(path_evs[0]["year"]),
                "end_year": int(path_evs[-1]["year"]),
                "path": path_evs,
            }
        )

    chains.sort(
        key=lambda c: (len(c["subsystems"]), c["depth"], c["total_impact"], c["total_descendants"]),
        reverse=True,
    )
    return chains[:top_n]


def trace_event_causality(db_path: str | Path, event_id: int) -> dict[str, Any] | None:
    """Explain WHY event_id happened (root-to-event ancestor chain) and WHAT it triggered (descendant cascade)."""
    by_id, children = _load_causal_events_index(db_path)
    target = by_id.get(event_id)
    if target is None:
        return None

    # Walk backward to root cause
    ancestors: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = target
    seen: set[int] = set()
    while cur is not None and int(cur["id"]) not in seen:
        seen.add(int(cur["id"]))
        ancestors.append(cur)
        cid = cur.get("cause_event_id")
        cur = by_id.get(int(cid)) if cid is not None else None
    ancestors.reverse()

    # Collect downstream cascade up to depth 4 (capped at 24 descendants for clean output)
    descendants: list[tuple[int, dict[str, Any]]] = []

    def walk_down(eid: int, level: int) -> None:
        if level > 4 or len(descendants) >= 24:
            return
        for k in children.get(eid, ()):
            if len(descendants) >= 24:
                return
            descendants.append((level, by_id[k]))
            walk_down(k, level + 1)

    walk_down(event_id, 1)
    return {
        "target": target,
        "ancestors": ancestors,
        "descendants": descendants,
    }


def format_causes_report(db_path: str | Path, top_n: int = 5, event_id: int | None = None) -> str:
    """Format either a single-event 'Why It Happened' trace or the Top Historical Domino Chains."""
    meta = load_run_meta(db_path)
    total_ev = int(meta.get("total_events", 0) or 1)
    linked = int(meta.get("causal_links_total", 0))
    pct = 100.0 * linked / max(1, total_ev)

    if event_id is not None:
        trace = trace_event_causality(db_path, event_id)
        if trace is None:
            return f"Event #{event_id} was not found in {db_path}."
        lines: list[str] = [
            f"=== CAUSAL EXPLANATION FOR EVENT #{event_id} (Seed {meta.get('seed')}) ===",
            "Why it happened (Root Cause -> Consequence Chain):",
        ]
        for idx, ev in enumerate(trace["ancestors"], start=1):
            rel = f" [{ev['cause_relation']}]" if ev.get("cause_relation") else " [ROOT CAUSE]"
            marker = " <<< TARGET" if int(ev["id"]) == event_id else ""
            lines.append(
                f"  {idx}. [Year {int(ev['year']):5d}] #{int(ev['id'])} {ev['event_type']}{rel}{marker}\n"
                f"     {ev['summary']}"
            )
        if trace["descendants"]:
            lines.append("\nDownstream Consequences Triggered:")
            for lvl, ev in trace["descendants"]:
                indent = "  " * lvl
                lines.append(
                    f"{indent}-> [Year {int(ev['year']):5d}] #{int(ev['id'])} {ev['event_type']} "
                    f"({ev.get('cause_relation') or 'CAUSED_BY'}): {ev['summary']}"
                )
        else:
            lines.append("\nDownstream Consequences: None recorded.")
        return "\n".join(lines)

    chains = extract_causal_chains(db_path, top_n=top_n)
    lines = [
        f"=== HISTORICAL CAUSALITY & DOMINO CHAINS (Seed {meta.get('seed')}) ===",
        (
            f"Linked Events: {linked:,}/{total_ev:,} ({pct:.1f}%) | "
            f"Causal Trees: {meta.get('causal_chains_count', 0):,} | "
            f"Longest Chain: {meta.get('longest_causal_chain', 1)} steps"
        ),
    ]
    if not chains:
        lines.append("\nNo multi-step causal chains (>= 3 steps) recorded.")
        return "\n".join(lines)

    for idx, ch in enumerate(chains, start=1):
        arc = " -> ".join(ch["subsystems"])
        lines.append(
            f"\n--- Domino Chain #{idx}: {ch['depth']} steps ({ch['total_descendants']} total events · "
            f"Y{ch['start_year']:,}..Y{ch['end_year']:,}) | Arc: {arc} ---"
        )
        for step_i, ev in enumerate(ch["path"], start=1):
            rel = f" <-- {ev['cause_relation']} #{ev['cause_event_id']}" if ev.get("cause_event_id") else " [ROOT CAUSE]"
            lines.append(
                f"  {step_i}. [Y{int(ev['year']):5d}] #{int(ev['id'])} {ev['event_type']}{rel}\n"
                f"     {ev['summary']}"
            )
    return "\n".join(lines)
