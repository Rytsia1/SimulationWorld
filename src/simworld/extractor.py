"""Story Extractor: high-impact chronicle, dynasty lineage tracer, and multi-seed batch benchmark."""

from __future__ import annotations

import json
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
        f"Filter: impact_score >= {min_impact}"
        + (f", years {min_year or 1}..{max_year}" if max_year is not None else "")
        + f" (showing {len(events)} events)",
        "-" * 78,
    ]
    for ev in events:
        lines.append(
            f"[Year {ev['year']:5d}] (Impact {ev['impact_score']:2d} | {ev['event_type']:<23}) {ev['summary']}"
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
