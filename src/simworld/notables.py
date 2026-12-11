"""Renown scoring and the short list of "important people" shown by the visualizer.

Runs only at export time (no per-tick cost): renown comes from how often and how weightily a person
appears in the event log, plus level, rulership and legendary flags.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Iterable

from simworld.abilities import (
    effective_abilities,
    ensure_sheet,
    features,
    proficiency_bonus,
)

if TYPE_CHECKING:
    from simworld.models import Character, EventLog, World

NOTABLE_LIMIT = 60


def compute_renown(world: World, events: Iterable[EventLog]) -> tuple[dict[int, float], dict[int, list[int]]]:
    """Renown for every character, plus each one's highest-impact event ids (up to 12)."""
    score: dict[int, float] = {}
    top_events: dict[int, list[tuple[int, int]]] = {}
    for idx, e in enumerate(events, start=1):
        eid = e.id if e.id > 0 else idx
        for cid in e.actor_ids:
            if cid in world.characters:
                score[cid] = score.get(cid, 0.0) + float(e.impact_score) ** 1.5
                top_events.setdefault(cid, []).append((e.impact_score, eid))
    legends = {
        m.subject_id for m in world.historical_memories.values() if getattr(m.kind, "value", m.kind) == "HERO_LEGEND"
    }
    rulers = {s.ruler_id for s in world.settlements.values() if s.ruler_id is not None}
    out: dict[int, float] = {}
    for cid, c in world.characters.items():
        r = score.get(cid, 0.0) + 3.0 * c.level + 0.3 * c.reputation
        if c.role in ("RULER", "FOUNDER") or cid in rulers:
            r += 15.0
        if c.is_chosen:
            r += 30.0
        if c.is_lich:
            r += 25.0
        if c.is_dragon_tamer:
            r += 20.0
        if f"character:{cid}" in legends:
            r += 25.0
        if c.epithet:
            r += 14.0
        if c.completed_ambitions:
            r += 16.0 * len(c.completed_ambitions)
        if c.dragons_slain > 0:
            r += 12.0 * c.dragons_slain
        if c.relics_collected > 0:
            r += 6.0 * c.relics_collected
        if c.planar_mark in ("ANGELIC_CHAMPION", "FALLEN_ZEALOT", "CAMBION"):
            r += 16.0
        elif c.planar_mark in ("SOUL_BOUND", "ABYSSAL_CULTIST"):
            r += 10.0
        out[cid] = round(r, 1)
    top = {cid: [eid for _, eid in sorted(v, key=lambda t: (-t[0], t[1]))[:12]] for cid, v in top_events.items()}
    return out, top


def _title(world: World, c: Character) -> str:
    ruled = [s.name for s in world.settlements.values() if s.ruler_id == c.id and s.alive]
    if ruled:
        return f"Ruler of {ruled[0]}" + (f" +{len(ruled) - 1}" if len(ruled) > 1 else "")
    base = {
        "FOUNDER": "Founder",
        "RULER": "Former ruler",
        "HEIR": "Heir",
        "CONSORT": "Consort",
        "ADVENTURER": "Adventurer",
    }.get(c.role, c.role.title())
    if c.is_lich:
        return f"Lich · {base}"
    if c.is_chosen:
        return f"Chosen · {base}"
    return f"{base} of House {c.house}"


def build_notables(world: World, events: list[EventLog], limit: int = NOTABLE_LIMIT) -> list[dict[str, Any]]:
    """Top `limit` characters by renown, each with a full D&D sheet, ready for JSON."""
    renown, ev_map = compute_renown(world, events)
    ranked = sorted(renown.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]
    result: list[dict[str, Any]] = []
    from simworld.ambitions import serialize_character_psychology

    for cid, r in ranked:
        c = world.characters[cid]
        ensure_sheet(world, c)
        feat = features(c.dnd_class)
        st = world.settlements.get(c.settlement_id) if c.settlement_id is not None else None
        pb = proficiency_bonus(c.level)
        psych = serialize_character_psychology(c)
        result.append(
            {
                "id": c.id,
                "name": c.name,
                "title": _title(world, c),
                "house": c.house,
                "race": c.race,
                "subrace": c.subrace_id,
                "role": c.role,
                "cls": c.dnd_class,
                "subclass": c.subclass,
                "level": c.level,
                "abilities": effective_abilities(c),
                "proficiencies": list(c.proficiencies),
                "saves": list(feat.saves),
                "profBonus": pb,
                "rulerSkills": dict(c.skills),
                "birthYear": c.birth_year,
                "deathYear": c.death_year,
                "deathCause": c.death_cause,
                "alive": c.alive,
                "settlementId": c.settlement_id,
                "settlementName": st.name if st else None,
                "renown": r,
                "flags": [
                    f
                    for f, on in (
                        ("Chosen", c.is_chosen),
                        ("Lich", c.is_lich),
                        ("Dragonbonded", c.is_dragon_tamer),
                        ("Vampire", c.affliction == "VAMPIRE"),
                        ("Lycanthrope", c.affliction == "LYCANTHROPE"),
                    )
                    if on
                ],
                "traits": {k: round(v, 2) for k, v in c.traits.items()},
                "personality": c.personality,
                "epithet": psych["epithet"],
                "personalityTraits": psych["personalityTraits"],
                "flaws": psych["flaws"],
                "goals": psych["goals"],
                "ambition": psych["ambition"],
                "completedAmbitions": psych["completedAmbitions"],
                "relicsCollected": psych["relicsCollected"],
                "dragonsSlain": psych["dragonsSlain"],
                "planarMark": c.planar_mark,
                "planarPatron": c.planar_patron_name,
                "affliction": c.affliction,
                "afflictionVariant": c.affliction_variant,
                "afflictionSire": c.affliction_sire_name,
                "afflictionHidden": c.affliction_hidden,
                "eventIds": ev_map.get(cid, []),
            }
        )
    return result
