"""Phase 11 (Steps 11.2-11.5): Emergent Historical Generation.

Provides:
  - Step 11.2: 6-factor EventDependencyEvaluator (world state, previous events, character traits,
    political conditions, economic conditions, environmental conditions).
  - Step 11.3: Long-term HistoricalConsequence tracking & execution (border shifts, city ruin,
    migration waves, cultural shifts, new dynasty emergence).
  - Step 11.4: Living HistoricalMemory system (remembering fallen kingdoms, historical
    misinterpretation/distortion, forgetting ancient languages, mythologizing heroes into legends,
    and building legacy traditions from past relics/ruins).
  - Step 11.5: HistoricalConsistencyValidator auditing all 5 temporal & causal invariants.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

from simworld.models import EventLog, Settlement, World
from simworld.worldgen import clamp

EmitFn = Callable[[str, int, str, list[int] | None, int | None], None]


class ConsequenceCategory(str, Enum):
    """Long-term multi-domain consequence categories (Step 11.3)."""

    BORDER_SHIFT = "BORDER_SHIFT"
    CITY_RUIN = "CITY_RUIN"
    MIGRATION_WAVE = "MIGRATION_WAVE"
    CULTURAL_SHIFT = "CULTURAL_SHIFT"
    NEW_DYNASTY = "NEW_DYNASTY"


class MemoryKind(str, Enum):
    """Five living historical memory mechanisms (Step 11.4)."""

    FALLEN_KINGDOM = "FALLEN_KINGDOM"
    MISINTERPRETATION = "MISINTERPRETATION"
    FORGOTTEN_LANGUAGE = "FORGOTTEN_LANGUAGE"
    HERO_LEGEND = "HERO_LEGEND"
    LEGACY_TRADITION = "LEGACY_TRADITION"


@dataclass
class EventDependencySnapshot:
    """Six-factor dependency evaluation driving emergent historical events (Step 11.2)."""

    world_state_score: float
    previous_events_score: float
    character_decision_score: float
    political_score: float
    economic_score: float
    environmental_score: float
    composite_pressure: float
    dominant_driver: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "world_state_score": round(self.world_state_score, 3),
            "previous_events_score": round(self.previous_events_score, 3),
            "character_decision_score": round(self.character_decision_score, 3),
            "political_score": round(self.political_score, 3),
            "economic_score": round(self.economic_score, 3),
            "environmental_score": round(self.environmental_score, 3),
            "composite_pressure": round(self.composite_pressure, 3),
            "dominant_driver": self.dominant_driver,
        }


@dataclass
class HistoricalConsequence:
    """Recorded long-term consequence of a major historical event (Step 11.3)."""

    id: int
    year: int
    trigger_event_id: int | None
    trigger_event_type: str
    category: ConsequenceCategory
    settlement_id: int | None
    faction_id: int | None
    dependency_snapshot: dict[str, Any]
    summary: str
    long_term_effect: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "year": self.year,
            "trigger_event_id": self.trigger_event_id,
            "trigger_event_type": self.trigger_event_type,
            "category": self.category.value,
            "settlement_id": self.settlement_id,
            "faction_id": self.faction_id,
            "dependency_snapshot": dict(self.dependency_snapshot),
            "summary": self.summary,
            "long_term_effect": self.long_term_effect,
        }


@dataclass
class HistoricalMemoryRecord:
    """Living cultural memory of a past kingdom, figure, event, language, or relic (Step 11.4)."""

    id: int
    kind: MemoryKind
    subject_type: str
    subject_id: str
    subject_name: str
    holder_settlement_id: int | None
    holder_culture_id: str | None
    origin_year: int
    recorded_year: int
    accuracy: float = 0.92  # 0.0..1.0; decays over centuries -> misinterpretation
    distorted: bool = False
    narrative: str = ""
    misinterpreted_version: str | None = None
    linked_event_id: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind.value,
            "subject_type": self.subject_type,
            "subject_id": self.subject_id,
            "subject_name": self.subject_name,
            "holder_settlement_id": self.holder_settlement_id,
            "holder_culture_id": self.holder_culture_id,
            "origin_year": self.origin_year,
            "recorded_year": self.recorded_year,
            "accuracy": round(self.accuracy, 3),
            "distorted": self.distorted,
            "narrative": self.narrative,
            "misinterpreted_version": self.misinterpreted_version,
            "linked_event_id": self.linked_event_id,
        }


@dataclass
class HistoricalConsistencyIssue:
    """Single temporal or causal consistency violation detected by Step 11.5 validator."""

    severity: str  # ERROR or WARNING
    code: str
    entity_type: str
    entity_id: str
    message: str

    def to_dict(self) -> dict[str, str]:
        return {
            "severity": self.severity,
            "code": self.code,
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "message": self.message,
        }


@dataclass
class HistoricalConsistencyReport:
    """Full audit report produced by HistoricalConsistencyValidator (Step 11.5)."""

    valid: bool
    issues: list[HistoricalConsistencyIssue] = field(default_factory=list)
    checked_events: int = 0
    checked_characters: int = 0
    checked_settlements: int = 0
    checked_artifacts: int = 0
    checked_anchors: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "issues": [i.to_dict() for i in self.issues],
            "checked_events": self.checked_events,
            "checked_characters": self.checked_characters,
            "checked_settlements": self.checked_settlements,
            "checked_artifacts": self.checked_artifacts,
            "checked_anchors": self.checked_anchors,
        }


MAX_HISTORICAL_CONSEQUENCES = 240
MAX_HISTORICAL_MEMORIES = 180

_MAJOR_TRIGGER_TYPES: frozenset[str] = frozenset(
    {
        "WAR_DECLARED",
        "CITY_SACKED",
        "SETTLEMENT_RAZED",
        "FACTION_COLLAPSED",
        "PEACE_TREATY",
        "SPELLPLAGUE_TRIGGERED",
        "ABYSSAL_RIFT_OPENED",
    }
)


# ---------------------------------------------------------------------------
# Step 11.2 — 6-Factor Event Dependency Evaluator (O(1))
# ---------------------------------------------------------------------------

def evaluate_event_dependencies(
    world: World,
    settlement: Settlement,
    recent_event_types: set[str] | tuple[str, ...] = (),
) -> EventDependencySnapshot:
    """Evaluate all 6 historical dependency dimensions in O(1) for a settlement."""
    # 1. Current world state (Weave instability, Fiend threat, Dragon threat)
    weave_stress = clamp((100.0 - world.weave_stability) / 100.0, 0.0, 1.0)
    fiend_stress = clamp(world.fiend_threat / 100.0, 0.0, 1.0)
    world_state_score = clamp(0.55 * weave_stress + 0.45 * fiend_stress, 0.0, 1.0)

    # 2. Previous events pressure
    recent = set(recent_event_types)
    crisis_hits = sum(
        1
        for et in recent
        if et in (
            "WAR_DECLARED",
            "CITY_SACKED",
            "SETTLEMENT_RAZED",
            "FACTION_COLLAPSED",
            "SPELLPLAGUE_TRIGGERED",
            "TRADE_SUPPLY_SHOCK",
            "FAITH_SCHISM",
            "ABYSSAL_RIFT_OPENED",
        )
    )
    previous_events_score = clamp(crisis_hits * 0.22, 0.0, 1.0)

    # 3. Character decisions / ruler traits
    ruler = world.characters.get(settlement.ruler_id) if settlement.ruler_id is not None else None
    if ruler is not None and ruler.alive:
        amb = ruler.trait("ambition")
        caut = ruler.trait("caution")
        emp = ruler.trait("empathy")
        character_decision_score = clamp(0.55 * amb + 0.25 * (1.0 - caut) + 0.20 * (1.0 - emp), 0.0, 1.0)
    else:
        character_decision_score = 0.50

    # 4. Political conditions (active wars, centralization, zealotry)
    active_wars = sum(
        1
        for w in world.wars.values()
        if w.active and settlement.faction_id in (w.attacker_faction_id, w.defender_faction_id)
    )
    political_score = clamp(active_wars * 0.35 + (settlement.zealotry / 150.0), 0.0, 1.0)

    # 5. Economic conditions (food scarcity & trade unrest)
    food_ratio = settlement.food / max(1.0, settlement.population * 1.5)
    scarcity = clamp(1.0 - food_ratio, 0.0, 1.0)
    economic_score = clamp(0.55 * scarcity + 0.45 * clamp(settlement.trade_unrest / 100.0, 0.0, 1.0), 0.0, 1.0)

    # 6. Environmental conditions (EcoZone ecological stress, deforestation, magical contamination)
    from simworld.ecology import get_eco_zone

    zone = get_eco_zone(world, settlement.x, settlement.y, settlement.biome)
    if zone is not None:
        env_stress = clamp(zone.ecological_stress / 100.0, 0.0, 1.0)
        canopy_loss = clamp((100.0 - zone.canopy_cover) / 100.0, 0.0, 1.0)
        contam = clamp(zone.magical_contamination / 100.0, 0.0, 1.0)
        environmental_score = clamp(0.50 * env_stress + 0.25 * canopy_loss + 0.25 * contam, 0.0, 1.0)
    else:
        environmental_score = 0.15

    scores = {
        "world_state": world_state_score,
        "previous_events": previous_events_score,
        "character_decisions": character_decision_score,
        "political": political_score,
        "economic": economic_score,
        "environmental": environmental_score,
    }
    composite = sum(scores.values()) / 6.0
    dominant = max(sorted(scores.keys()), key=lambda k: scores[k])

    return EventDependencySnapshot(
        world_state_score=round(world_state_score, 3),
        previous_events_score=round(previous_events_score, 3),
        character_decision_score=round(character_decision_score, 3),
        political_score=round(political_score, 3),
        economic_score=round(economic_score, 3),
        environmental_score=round(environmental_score, 3),
        composite_pressure=round(composite, 3),
        dominant_driver=dominant,
    )


# ---------------------------------------------------------------------------
# Step 11.3 — Long-Term Historical Consequences (10-year cadence)
# ---------------------------------------------------------------------------

def update_historical_consequences_10y(
    world: World,
    events: list[EventLog],
    rng: random.Random,
    emit: EmitFn,
) -> None:
    """Evaluate major recent events through 6-factor dependencies and record/apply long-term consequences."""
    if world.year % 10 != 0 or len(world.historical_consequences) >= MAX_HISTORICAL_CONSEQUENCES:
        return

    window_start = max(1, world.year - 10)
    # Scan only the tail of events in reverse (O(k) where k = events in last 10 years)
    recent_major: list[EventLog] = []
    recent_types: set[str] = set()
    for ev in reversed(events):
        if ev.year < window_start:
            break
        recent_types.add(ev.event_type)
        if ev.event_type in _MAJOR_TRIGGER_TYPES:
            recent_major.append(ev)

    if not recent_major:
        return

    already_triggered = {
        c.trigger_event_id for c in world.historical_consequences.values() if c.trigger_event_id is not None  # type: ignore[attr-defined]
    }
    living = sorted(world.living_settlements(), key=lambda s: s.id)
    if not living:
        return

    recorded_this_tick = 0
    for ev in reversed(recent_major):
        if recorded_this_tick >= 2 or len(world.historical_consequences) >= MAX_HISTORICAL_CONSEQUENCES:
            break
        if ev.id in already_triggered:
            continue

        target_s = world.settlements.get(ev.settlement_id) if ev.settlement_id is not None else None
        if target_s is None or not target_s.alive:
            target_s = living[ev.id % len(living)]

        dep = evaluate_event_dependencies(world, target_s, recent_types)

        if ev.event_type in ("CITY_SACKED", "PEACE_TREATY"):
            cat = ConsequenceCategory.BORDER_SHIFT
            effect = "Borderlands shifted and frontier garrisons fortified after the conflict."
            summary = f"Following {ev.event_type} (Y{ev.year}), frontier borders around {target_s.name} realigned (driver: {dep.dominant_driver})."
            emit(
                "WAR_CONSEQUENCE_BORDER_SHIFT",
                7,
                f"BORDER SHIFT: {summary}",
                [target_s.ruler_id] if target_s.ruler_id else [],
                target_s.id,
            )
        elif ev.event_type == "SETTLEMENT_RAZED":
            cat = ConsequenceCategory.CITY_RUIN
            effect = "Fallen city became a permanent ruin node shaping regional memory and refugee flows."
            summary = f"Destruction recorded in Y{ev.year} left lasting regional scars felt in {target_s.name} (driver: {dep.dominant_driver})."
        elif ev.event_type == "FACTION_COLLAPSED":
            cat = ConsequenceCategory.NEW_DYNASTY
            effect = "Power vacuum elevated a rising local noble lineage to regional prominence."
            summary = f"In the wake of realm collapse (Y{ev.year}), a new noble lineage consolidated influence in {target_s.name}."
            emit(
                "DYNASTY_EMERGED",
                7,
                f"NEW DYNASTY EMERGED: {summary}",
                [target_s.ruler_id] if target_s.ruler_id else [],
                target_s.id,
            )
        elif ev.event_type in ("SPELLPLAGUE_TRIGGERED", "ABYSSAL_RIFT_OPENED"):
            cat = ConsequenceCategory.CULTURAL_SHIFT
            effect = "Cataclysmic trauma reshaped civic traditions and collective caution."
            summary = f"The shock of {ev.event_type} (Y{ev.year}) altered cultural outlook in {target_s.name} (pressure {dep.composite_pressure:.2f})."
            trad = f"Vigil of Year {ev.year}"
            if trad not in target_s.civic_traditions and len(target_s.civic_traditions) < 8:
                target_s.civic_traditions.append(trad)
        else:
            cat = ConsequenceCategory.MIGRATION_WAVE
            effect = "Prolonged mobilization displaced frontier households toward safer regional hubs."
            summary = f"Wartime pressures from {ev.event_type} (Y{ev.year}) drove demographic shifts around {target_s.name}."

        cid = world.allocate_consequence_id()
        cons = HistoricalConsequence(
            id=cid,
            year=world.year,
            trigger_event_id=ev.id,
            trigger_event_type=ev.event_type,
            category=cat,
            settlement_id=target_s.id,
            faction_id=target_s.faction_id,
            dependency_snapshot=dep.to_dict(),
            summary=summary,
            long_term_effect=effect,
        )
        world.historical_consequences[cid] = cons
        already_triggered.add(ev.id)
        recorded_this_tick += 1


# ---------------------------------------------------------------------------
# Step 11.4 — Living Historical Memory (20-year cadence)
# ---------------------------------------------------------------------------

def _misinterpret_narrative(mem: HistoricalMemoryRecord) -> str:
    if mem.kind == MemoryKind.FALLEN_KINGDOM:
        return (
            f"Later chroniclers claimed {mem.subject_name} never truly fell to mortal foes, "
            f"but was swallowed by divine wrath for hidden hubris."
        )
    if mem.kind == MemoryKind.HERO_LEGEND:
        return (
            f"Ballads exaggerated {mem.subject_name} into a demigod who slew armies single-handedly "
            f"and forged the realm's borders in a single night."
        )
    return (
        f"Over centuries of retelling, the true origins of {mem.subject_name} blurred into mythic allegory."
    )


def update_historical_memory_20y(
    world: World,
    events: list[EventLog],
    rng: random.Random,
    emit: EmitFn,
) -> None:
    """Evolve world historical memory: remember kingdoms, distort history, forget languages, birth legends & traditions."""
    if world.year % 20 != 0:
        return

    living = sorted(world.living_settlements(), key=lambda s: s.id)
    if not living:
        return

    # 1. Decay accuracy on existing memories -> Misinterpretation / Distortion!
    existing_keys: set[tuple[MemoryKind, str]] = set()
    distorted_now = 0
    for mem in sorted(world.historical_memories.values(), key=lambda m: m.id):  # type: ignore[attr-defined]
        existing_keys.add((mem.kind, mem.subject_id))
        age = world.year - mem.recorded_year
        if age >= 40:
            host = world.settlements.get(mem.holder_settlement_id) if mem.holder_settlement_id else None
            # Archives slow down historical distortion!
            decay = 0.03 if (host and host.alive and host.archive_level >= 1) else 0.075
            mem.accuracy = round(max(0.18, mem.accuracy - decay), 3)
            if not mem.distorted and mem.accuracy < 0.55 and distorted_now < 1 and age >= 100:
                mem.distorted = True
                mem.misinterpreted_version = _misinterpret_narrative(mem)
                distorted_now += 1
                if len(world.historical_memories) < MAX_HISTORICAL_MEMORIES:
                    mid = world.allocate_memory_id()
                    world.historical_memories[mid] = HistoricalMemoryRecord(
                        id=mid,
                        kind=MemoryKind.MISINTERPRETATION,
                        subject_type=mem.subject_type,
                        subject_id=f"distorted:{mem.id}",
                        subject_name=mem.subject_name,
                        holder_settlement_id=mem.holder_settlement_id,
                        holder_culture_id=mem.holder_culture_id,
                        origin_year=mem.origin_year,
                        recorded_year=world.year,
                        accuracy=mem.accuracy,
                        distorted=True,
                        narrative=mem.misinterpreted_version,
                        misinterpreted_version=mem.misinterpreted_version,
                        linked_event_id=mem.linked_event_id,
                    )
                emit(
                    "HISTORY_MISINTERPRETED",
                    6,
                    f"HISTORY MISINTERPRETED: Centuries after Year {mem.origin_year}, chroniclers distorted the story of "
                    f"{mem.subject_name} — {mem.misinterpreted_version}",
                    [],
                    mem.holder_settlement_id,
                )

    if len(world.historical_memories) >= MAX_HISTORICAL_MEMORIES:
        return

    # 2. Remember Fallen Kingdoms
    for fac in sorted(world.factions.values(), key=lambda f: f.id):
        if fac.alive or fac.is_planar or fac.collapsed_year is None:
            continue
        key = (MemoryKind.FALLEN_KINGDOM, f"faction:{fac.id}")
        if key in existing_keys:
            continue
        holder = rng.choice(living)
        mid = world.allocate_memory_id()
        mem = HistoricalMemoryRecord(
            id=mid,
            kind=MemoryKind.FALLEN_KINGDOM,
            subject_type="faction",
            subject_id=f"faction:{fac.id}",
            subject_name=fac.name,
            holder_settlement_id=holder.id,
            holder_culture_id=holder.culture_id,
            origin_year=fac.collapsed_year,
            recorded_year=world.year,
            accuracy=0.88,
            narrative=(
                f"Elders in {holder.name} preserved chronicles of {fac.name} ({fac.race}), "
                f"which endured from Year {fac.founded_year} until its fall in Year {fac.collapsed_year}."
            ),
        )
        world.historical_memories[mid] = mem
        existing_keys.add(key)
        break

    # 3. Forget Extinct / Unarchived Ancient Languages
    if len(world.historical_memories) < MAX_HISTORICAL_MEMORIES and world.year >= 80:
        for lid, lang in sorted(world.languages.items()):
            if getattr(lang, "extinct_year", None) is None:
                continue
            key = (MemoryKind.FORGOTTEN_LANGUAGE, f"language:{lid}")
            if key in existing_keys:
                continue
            if (world.year - int(lang.extinct_year)) < 40:  # type: ignore[arg-type]
                continue
            holder = rng.choice(living)
            mid = world.allocate_memory_id()
            mem = HistoricalMemoryRecord(
                id=mid,
                kind=MemoryKind.FORGOTTEN_LANGUAGE,
                subject_type="language",
                subject_id=f"language:{lid}",
                subject_name=str(lang.name),  # type: ignore[attr-defined]
                holder_settlement_id=holder.id,
                holder_culture_id=holder.culture_id,
                origin_year=int(lang.extinct_year),  # type: ignore[arg-type]
                recorded_year=world.year,
                accuracy=0.35,
                distorted=True,
                narrative=(
                    f"Without living speakers since Year {lang.extinct_year}, the tongue of {lang.name} "  # type: ignore[attr-defined]
                    f"faded from everyday memory in {holder.name}, surviving only in cryptic stone fragments."
                ),
            )
            world.historical_memories[mid] = mem
            existing_keys.add(key)
            emit(
                "ANCIENT_LANGUAGE_FORGOTTEN",
                6,
                f"LANGUAGE FORGOTTEN: With no active speakers remaining, {lang.name} faded into forgotten lore.",  # type: ignore[attr-defined]
                [],
                holder.id,
            )
            break

    # 4. Mythologize Notable Deceased Historical Figures into Legends (O(1) tail scan)
    if len(world.historical_memories) < MAX_HISTORICAL_MEMORIES:
        notable_dead = []
        # Scan recent event actors (last 400 events) in O(1) instead of scanning all historical characters
        seen_cids: set[int] = set()
        for ev in reversed(events[-400:]):
            for cid in ev.actor_ids:
                if cid in seen_cids:
                    continue
                seen_cids.add(cid)
                c = world.characters.get(cid)
                if (
                    c is not None
                    and not c.alive
                    and c.death_year is not None
                    and (world.year - c.death_year) >= 30
                    and (c.is_chosen or c.is_dragon_tamer or c.level >= 9 or c.reputation >= 55.0)
                    and (MemoryKind.HERO_LEGEND, f"character:{c.id}") not in existing_keys
                ):
                    notable_dead.append(c)
        if notable_dead:
            notable_dead.sort(key=lambda c: (c.reputation + c.level * 5.0, -c.id), reverse=True)
            hero = notable_dead[0]
            holder = world.settlements.get(hero.settlement_id) if hero.settlement_id else None
            if holder is None or not holder.alive:
                holder = living[hero.id % len(living)]
            mid = world.allocate_memory_id()
            mem = HistoricalMemoryRecord(
                id=mid,
                kind=MemoryKind.HERO_LEGEND,
                subject_type="character",
                subject_id=f"character:{hero.id}",
                subject_name=f"{hero.name} of House {hero.house}",
                holder_settlement_id=holder.id,
                holder_culture_id=holder.culture_id,
                origin_year=hero.death_year or world.year,
                recorded_year=world.year,
                accuracy=0.80,
                narrative=(
                    f"Bards in {holder.name} immortalized {hero.name} of House {hero.house} ({hero.race}, "
                    f"Lv {hero.level} {hero.dnd_class}) as a mythic exemplar of the realm."
                ),
            )
            world.historical_memories[mid] = mem
            existing_keys.add((MemoryKind.HERO_LEGEND, f"character:{hero.id}"))
            emit(
                "HISTORICAL_LEGEND_BORN",
                7,
                f"LEGEND BORN: Generations after their passing (Y{hero.death_year}), {hero.name} of House {hero.house} "
                f"became a revered legend in {holder.name}!",
                [hero.id],
                holder.id,
            )

    # 5. Build Legacy Traditions from Ancient Ruins or Artifacts
    if len(world.historical_memories) < MAX_HISTORICAL_MEMORIES and rng.random() < 0.35:
        for s in living:
            # Check if settlement holds an artifact or sits in a region with an ancient ruin
            held_art = next(
                (a for a in world.artifacts.values() if a.status == "HELD" and a.holder_settlement_id == s.id),
                None,
            )
            local_ruin = next(
                (d for d in world.dungeons.values() if d.region_id == s.region_id),
                None,
            )
            if held_art is not None:
                subj_type, subj_id, subj_name, orig_y = "artifact", f"artifact:{held_art.id}", held_art.name, held_art.origin_year
            elif local_ruin is not None:
                subj_type, subj_id, subj_name, orig_y = "ruin", f"dungeon:{local_ruin.id}", local_ruin.name, local_ruin.created_year
            else:
                continue

            key = (MemoryKind.LEGACY_TRADITION, f"{subj_id}@{s.id}")
            if key in existing_keys:
                continue

            trad_name = f"Rite of {subj_name}"
            if trad_name not in s.civic_traditions and len(s.civic_traditions) < 8:
                s.civic_traditions.append(trad_name)
            if not s.is_apocalyptic_cult:
                s.faith_devotion = round(min(0.98, s.faith_devotion + 0.015), 3)

            mid = world.allocate_memory_id()
            world.historical_memories[mid] = HistoricalMemoryRecord(
                id=mid,
                kind=MemoryKind.LEGACY_TRADITION,
                subject_type=subj_type,
                subject_id=f"{subj_id}@{s.id}",
                subject_name=trad_name,
                holder_settlement_id=s.id,
                holder_culture_id=s.culture_id,
                origin_year=orig_y,
                recorded_year=world.year,
                accuracy=0.85,
                narrative=(
                    f"Citizens of {s.name} established '{trad_name}', a civic & sacred observance "
                    f"inspired by the ancient legacy of {subj_name}."
                ),
            )
            existing_keys.add(key)
            emit(
                "LEGACY_TRADITION_FOUNDED",
                6,
                f"LEGACY TRADITION: Inspired by {subj_name}, the people of {s.name} founded the '{trad_name}'.",
                [s.ruler_id] if s.ruler_id else [],
                s.id,
            )
            break


# ---------------------------------------------------------------------------
# Step 11.5 — Historical Consistency Validator (5 Invariants)
# ---------------------------------------------------------------------------

class HistoricalConsistencyValidator:
    """Audits the entire timeline for 5 strict temporal, genealogical, and canonical invariants."""

    @staticmethod
    def validate_timeline(world: World, events: list[EventLog]) -> HistoricalConsistencyReport:
        issues: list[HistoricalConsistencyIssue] = []

        # Invariant 1: No character appears in an event before their birth_year
        for ev in events:
            for cid in ev.actor_ids:
                ch = world.characters.get(cid)
                if ch is not None and ev.year < ch.birth_year:
                    issues.append(
                        HistoricalConsistencyIssue(
                            severity="ERROR",
                            code="CHARACTER_BEFORE_BIRTH",
                            entity_type="character",
                            entity_id=str(cid),
                            message=(
                                f"Character #{cid} '{ch.name}' (born Y{ch.birth_year}) appeared in event "
                                f"#{ev.id} ({ev.event_type}) in Y{ev.year}."
                            ),
                        )
                    )

        # Invariant 2: No dynasty / faction has an invalid ruler or impossible succession link
        for fac in sorted(world.factions.values(), key=lambda f: f.id):
            if fac.ruler_id is not None:
                ruler = world.characters.get(fac.ruler_id)
                if ruler is None:
                    issues.append(
                        HistoricalConsistencyIssue(
                            severity="ERROR",
                            code="INVALID_DYNASTY_RULER",
                            entity_type="faction",
                            entity_id=str(fac.id),
                            message=f"Faction #{fac.id} '{fac.name}' references missing ruler_id={fac.ruler_id}.",
                        )
                    )
                elif ruler.birth_year > world.year:
                    issues.append(
                        HistoricalConsistencyIssue(
                            severity="ERROR",
                            code="RULER_BORN_IN_FUTURE",
                            entity_type="faction",
                            entity_id=str(fac.id),
                            message=(
                                f"Faction #{fac.id} '{fac.name}' ruler #{ruler.id} '{ruler.name}' "
                                f"has birth_year Y{ruler.birth_year} > current year Y{world.year}."
                            ),
                        )
                    )
        for hname, nh in sorted(world.noble_houses.items()):
            if nh.founder_id is not None and nh.founder_id not in world.characters:
                issues.append(
                    HistoricalConsistencyIssue(
                        severity="ERROR",
                        code="INVALID_HOUSE_FOUNDER",
                        entity_type="noble_house",
                        entity_id=hname,
                        message=f"Noble House '{hname}' references missing founder_id={nh.founder_id}.",
                    )
                )
            if nh.head_id is not None and nh.head_id not in world.characters:
                issues.append(
                    HistoricalConsistencyIssue(
                        severity="ERROR",
                        code="INVALID_HOUSE_HEAD",
                        entity_type="noble_house",
                        entity_id=hname,
                        message=f"Noble House '{hname}' references missing head_id={nh.head_id}.",
                    )
                )

        # Invariant 3: No settlement founded without valid supporting region or with impossible years
        for s in sorted(world.settlements.values(), key=lambda st: st.id):
            if s.region_id not in world.regions:
                issues.append(
                    HistoricalConsistencyIssue(
                        severity="ERROR",
                        code="SETTLEMENT_MISSING_REGION",
                        entity_type="settlement",
                        entity_id=str(s.id),
                        message=f"Settlement #{s.id} '{s.name}' references non-existent region_id={s.region_id}.",
                    )
                )
            if s.founded_year < 0 or s.founded_year > world.year:
                issues.append(
                    HistoricalConsistencyIssue(
                        severity="ERROR",
                        code="SETTLEMENT_INVALID_FOUNDING_YEAR",
                        entity_type="settlement",
                        entity_id=str(s.id),
                        message=f"Settlement #{s.id} '{s.name}' has invalid founded_year={s.founded_year} (world.year={world.year}).",
                    )
                )
            if s.destroyed_year is not None and s.destroyed_year < s.founded_year:
                issues.append(
                    HistoricalConsistencyIssue(
                        severity="ERROR",
                        code="SETTLEMENT_DESTROYED_BEFORE_FOUNDING",
                        entity_type="settlement",
                        entity_id=str(s.id),
                        message=(
                            f"Settlement #{s.id} '{s.name}' destroyed in Y{s.destroyed_year} "
                            f"before founding in Y{s.founded_year}."
                        ),
                    )
                )

        # Invariant 4: No artifact discovered, looted, or buried before its origin_year
        for art in sorted(world.artifacts.values(), key=lambda a: a.id):
            for entry in art.history:
                ey = int(entry.get("year", art.origin_year))
                if ey < art.origin_year:
                    issues.append(
                        HistoricalConsistencyIssue(
                            severity="ERROR",
                            code="ARTIFACT_EVENT_BEFORE_CREATION",
                            entity_type="artifact",
                            entity_id=str(art.id),
                            message=(
                                f"Artifact #{art.id} '{art.name}' (origin Y{art.origin_year}) has history entry "
                                f"'{entry.get('event')}' in Y{ey}."
                            ),
                        )
                    )
            for own in art.ownership_history:
                oy = int(own.get("year", art.origin_year))
                if oy < art.origin_year:
                    issues.append(
                        HistoricalConsistencyIssue(
                            severity="ERROR",
                            code="ARTIFACT_OWNED_BEFORE_CREATION",
                            entity_type="artifact",
                            entity_id=str(art.id),
                            message=(
                                f"Artifact #{art.id} '{art.name}' (origin Y{art.origin_year}) has ownership entry "
                                f"in Y{oy}."
                            ),
                        )
                    )

        # Invariant 5: No event contradicts registered HistoricalAnchors in CanonRegistry
        anchors_checked = 0
        canon_reg = getattr(world, "canon_registry", None)
        if canon_reg is not None and hasattr(canon_reg, "list_anchors"):
            ev_by_id = {e.id: e for e in events if e.id > 0}
            for anc in canon_reg.list_anchors():
                anchors_checked += 1
                mode_val = anc.anchor_mode.value if hasattr(anc.anchor_mode, "value") else str(anc.anchor_mode)
                if mode_val == "PRE_TIMELINE" and anc.year >= 0:
                    issues.append(
                        HistoricalConsistencyIssue(
                            severity="ERROR",
                            code="ANCHOR_PRE_TIMELINE_YEAR_INVALID",
                            entity_type="historical_anchor",
                            entity_id=anc.id,
                            message=f"PRE_TIMELINE anchor '{anc.id}' has non-negative year {anc.year}.",
                        )
                    )
                if anc.triggered and anc.triggered_event_id is not None:
                    ev = ev_by_id.get(anc.triggered_event_id)
                    if ev is None:
                        issues.append(
                            HistoricalConsistencyIssue(
                                severity="ERROR",
                                code="ANCHOR_EVENT_MISSING",
                                entity_type="historical_anchor",
                                entity_id=anc.id,
                                message=f"Triggered anchor '{anc.id}' points to missing event #{anc.triggered_event_id}.",
                            )
                        )
                    elif ev.year != anc.year or ev.event_type != anc.event_type:
                        issues.append(
                            HistoricalConsistencyIssue(
                                severity="ERROR",
                                code="ANCHOR_EVENT_CONTRADICTION",
                                entity_type="historical_anchor",
                                entity_id=anc.id,
                                message=(
                                    f"Anchor '{anc.id}' expected ({anc.event_type}, Y{anc.year}) "
                                    f"but event #{ev.id} has ({ev.event_type}, Y{ev.year})."
                                ),
                            )
                        )

        has_error = any(i.severity == "ERROR" for i in issues)
        return HistoricalConsistencyReport(
            valid=not has_error,
            issues=issues,
            checked_events=len(events),
            checked_characters=len(world.characters),
            checked_settlements=len(world.settlements),
            checked_artifacts=len(world.artifacts),
            checked_anchors=anchors_checked,
        )
