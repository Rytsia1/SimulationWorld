"""World update envelopes (full snapshots vs. compact deltas), sequence IDs, and bounded update buffers."""

from __future__ import annotations

from collections import deque
from copy import deepcopy
from dataclasses import dataclass
import threading
from typing import Any, Literal

from simworld.engine import TickResult
from simworld.models import EventLog, SettlementSnapshot, YearlySnapshot


UpdateKind = Literal["snapshot", "delta"]


def serialize_settlement_snapshot(ss: SettlementSnapshot) -> dict[str, Any]:
    """Serialize a SettlementSnapshot into the canonical frontend SettlementFrame schema."""
    return {
        "id": ss.settlement_id,
        "name": ss.name,
        "x": ss.x,
        "y": ss.y,
        "population": ss.population,
        "house": ss.house,
        "ruler": ss.ruler_name,
        "tech": ss.tech_level,
        "biome": ss.biome,
        "danger": ss.is_danger_zone,
        "shielded": ss.dragon_shielded,
        "status": ss.status,
        "faction": ss.faction_name,
        "hasArchive": ss.has_archive,
        "knownTechsCount": ss.known_techs_count,
        "race": ss.race,
        "subrace": ss.subrace_id,
        "isLichRuled": ss.is_lich_ruled,
        "undeadRatio": ss.undead_ratio,
        "shadowCells": list(ss.shadow_cells),
        "rulerId": ss.ruler_id,
        "rulerClass": ss.ruler_class,
        "rulerLevel": ss.ruler_level,
        "artifacts": list(ss.artifacts),
        "tradeImports": list(ss.trade_imports),
        "tradeExports": list(ss.trade_exports),
        "tradeShockYears": ss.trade_shock_years,
        "tradeUnrest": ss.trade_unrest,
        "dominantFaithId": ss.dominant_faith_id,
        "faithSect": ss.faith_sect,
        "faithDevotion": ss.faith_devotion,
        "isApocalypticCult": ss.is_apocalyptic_cult,
        "apocalypticCultName": ss.apocalyptic_cult_name,
        "arcaneLevel": ss.arcane_level,
        "leyFlux": ss.ley_flux,
        "academyName": ss.academy_name,
        "arcaneOrderName": ss.arcane_order_name,
        "hasMythal": ss.has_mythal,
        "mythalName": ss.mythal_name,
        "guilds": list(ss.guilds),
        "urbanTier": ss.urban_tier,
        "buildings": list(ss.buildings),
        "regentName": ss.regent_name,
        "regentHouse": ss.regent_house,
        "marriedHouses": list(ss.married_houses),
        "rivalHouses": list(ss.rival_houses),
        "claimsCount": ss.claims_count,
        "diaspora": dict(ss.diaspora),
        "culturalDiversity": ss.cultural_diversity,
        "refugeeStrainYears": ss.refugee_strain_years,
        "ancientSecrets": list(ss.ancient_secrets),
        "decipheredLanguages": list(ss.deciphered_languages),
        "civicTraditions": list(ss.civic_traditions),
        "lastFestival": ss.last_festival,
        "cultureId": ss.culture_id,
        "cultureName": ss.culture_name,
        "rulerEpithet": ss.ruler_epithet,
        "rulerPersonalityTraits": list(ss.ruler_personality_traits),
        "rulerAmbition": ss.ruler_ambition,
        "rulerAmbitionProgress": ss.ruler_ambition_progress,
        "rulerFlaws": list(ss.ruler_flaws),
        "hasInfernalPact": ss.has_infernal_pact,
        "divineTyranny": ss.divine_tyranny,
        "divineTyrannyLord": ss.divine_tyranny_lord,
        "angelicSanctuary": ss.angelic_sanctuary,
        "rulerPlanarMark": ss.ruler_planar_mark,
        "rulerPlanarPatron": ss.ruler_planar_patron,
        "isPirateRepublic": ss.is_pirate_republic,
        "isMercenaryPrincipality": ss.is_mercenary_principality,
        "pirateThreat": ss.pirate_threat,
        "hiredMercenaryName": ss.hired_mercenary_name,
        "wonderName": ss.wonder_name,
        "wonderArchetype": ss.wonder_archetype,
        "wonderStatus": ss.wonder_status,
        "wonderProgress": ss.wonder_progress,
        "activeTreatiesCount": ss.active_treaties_count,
        "isRogueState": ss.is_rogue_state,
        "hostedCouncilName": ss.hosted_council_name,
        "isNightCourt": ss.is_night_court,
        "lycanOutbreak": ss.lycan_outbreak,
        "isLycanHold": ss.is_lycan_hold,
        "hunterOrderName": ss.hunter_order_name,
        "rulerAffliction": ss.ruler_affliction,
        "rulerAfflictionHidden": ss.ruler_affliction_hidden,
    }


def serialize_yearly_snapshot(
    sn: YearlySnapshot,
    settlement_snapshots: list[SettlementSnapshot],
) -> dict[str, Any]:
    """Serialize a YearlySnapshot + SettlementSnapshots into the canonical frontend SnapshotFrame schema."""
    return {
        "year": sn.year,
        "totalPopulation": sn.total_population,
        "activeSettlements": sn.active_settlements,
        "avgTechLevel": sn.avg_tech_level,
        "dragonbondHouses": sn.dragonbond_houses,
        "dragonPopulation": sn.dragon_population,
        "weaveStability": sn.weave_stability,
        "spellplagueActive": sn.spellplague_active,
        "migrationYear": sn.migration_year,
        "activeParties": list(sn.active_parties),
        "activeQuests": list(sn.active_quests),
        "activeTradeRoutes": list(sn.active_trade_routes),
        "livingDungeons": list(sn.living_dungeons),
        "activeMigrations": list(sn.active_migrations),
        "activeJourneys": list(sn.active_journeys),
        "factionRelations": list(sn.faction_relations),
        "settlements": [serialize_settlement_snapshot(ss) for ss in settlement_snapshots],
    }


def serialize_event(ev: EventLog) -> dict[str, Any]:
    """Serialize an EventLog into the canonical frontend HistoryEvent schema."""
    payload: dict[str, Any] = {
        "id": ev.id,
        "year": ev.year,
        "event_type": ev.event_type,
        "impact_score": ev.impact_score,
        "actor_ids": list(ev.actor_ids),
        "settlement_id": ev.settlement_id,
        "summary": ev.summary,
    }
    if ev.cause_event_id is not None:
        payload["causeEventId"] = ev.cause_event_id
        payload["rootEventId"] = ev.root_event_id
        payload["causeRelation"] = ev.cause_relation
    return payload


@dataclass(slots=True)
class WorldDelta:
    """Compact incremental world change relative to ``base_seq``."""

    base_seq: int
    world_changes: dict[str, Any]
    settlement_patches: list[dict[str, Any]]
    settlement_removed: list[int]

    def to_dict(self) -> dict[str, Any]:
        return {
            "baseSeq": self.base_seq,
            "worldChanges": self.world_changes,
            "settlementPatches": self.settlement_patches,
            "settlementRemoved": self.settlement_removed,
        }


@dataclass(slots=True)
class WorldUpdate:
    """Sequenced yearly world update carrying either a full WorldSnapshot keyframe or a WorldDelta."""

    seq: int
    year: int
    kind: UpdateKind
    events: list[dict[str, Any]]
    snapshot: dict[str, Any] | None = None
    delta: WorldDelta | None = None
    extinct: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "year": self.year,
            "kind": self.kind,
            "extinct": self.extinct,
            "events": self.events,
            "snapshot": self.snapshot,
            "delta": self.delta.to_dict() if self.delta is not None else None,
        }


def apply_update_to_frame(
    prev_frame: dict[str, Any] | None,
    update: WorldUpdate,
) -> dict[str, Any]:
    """Reconstruct a complete SnapshotFrame dict by applying a WorldUpdate onto ``prev_frame``."""
    if update.kind == "snapshot":
        if update.snapshot is None:
            raise ValueError(f"Snapshot update seq={update.seq} has no snapshot payload")
        return deepcopy(update.snapshot)

    if prev_frame is None:
        raise ValueError(f"Cannot apply delta update seq={update.seq} without a prior frame")
    if update.delta is None:
        raise ValueError(f"Delta update seq={update.seq} has no delta payload")

    next_frame = deepcopy(prev_frame)
    next_frame["year"] = update.year
    for key, value in update.delta.world_changes.items():
        next_frame[key] = deepcopy(value)

    removed_set = set(update.delta.settlement_removed)
    settlements_by_id: dict[int, dict[str, Any]] = {}
    ordered_ids: list[int] = []
    for s in next_frame.get("settlements", []):
        sid = int(s["id"])
        if sid not in removed_set:
            settlements_by_id[sid] = s
            ordered_ids.append(sid)

    for patch in update.delta.settlement_patches:
        sid = int(patch["id"])
        if sid in settlements_by_id:
            settlements_by_id[sid].update(deepcopy(patch))
        else:
            settlements_by_id[sid] = deepcopy(patch)
            ordered_ids.append(sid)

    next_frame["settlements"] = [settlements_by_id[sid] for sid in ordered_ids]
    return next_frame


class WorldUpdateBuilder:
    """Converts engine TickResults into sequenced WorldSnapshot keyframes and compact WorldDeltas."""

    def __init__(self, full_snapshot_interval: int = 10) -> None:
        if full_snapshot_interval < 1:
            raise ValueError("full_snapshot_interval must be >= 1")
        self._full_snapshot_interval = full_snapshot_interval
        self._seq = 0
        self._prev_frame: dict[str, Any] | None = None
        self._prev_settlements_by_id: dict[int, dict[str, Any]] = {}

    @property
    def latest_seq(self) -> int:
        return self._seq

    def reset(self) -> None:
        self._seq = 0
        self._prev_frame = None
        self._prev_settlements_by_id = {}

    def set_seq(self, seq: int) -> None:
        """Anchor sequence numbering after restoring a checkpoint (next tick emits a full keyframe)."""
        self._seq = max(0, int(seq))
        self._prev_frame = None
        self._prev_settlements_by_id = {}

    def build_from_tick(self, tick: TickResult) -> WorldUpdate:
        """Build the next sequenced WorldUpdate from a TickResult."""
        prev_seq = self._seq
        self._seq += 1
        seq = self._seq
        events = [serialize_event(ev) for ev in tick.events]

        if tick.snapshot is None:
            # Lightweight delta when engine skipped snapshot capture on this tick
            world_changes: dict[str, Any] = {}
            scalar_updates = {
                "totalPopulation": tick.total_population,
                "activeSettlements": tick.active_settlements,
                "migrationYear": tick.migration_year,
            }
            if self._prev_frame is not None:
                for k, v in scalar_updates.items():
                    if self._prev_frame.get(k) != v:
                        world_changes[k] = v
                self._prev_frame["year"] = tick.year
                self._prev_frame.update(scalar_updates)
            else:
                world_changes = dict(scalar_updates)
            return WorldUpdate(
                seq=seq,
                year=tick.year,
                kind="delta",
                events=events,
                snapshot=None,
                delta=WorldDelta(
                    base_seq=prev_seq,
                    world_changes=world_changes,
                    settlement_patches=[],
                    settlement_removed=[],
                ),
                extinct=tick.extinct,
            )

        current_frame = serialize_yearly_snapshot(tick.snapshot, tick.settlement_snapshots)
        current_by_id = {int(s["id"]): s for s in current_frame["settlements"]}

        emit_full = (
            self._prev_frame is None
            or tick.year == 1
            or tick.year % self._full_snapshot_interval == 0
            or tick.migration_year
            or tick.extinct
        )

        if emit_full:
            self._prev_frame = current_frame
            self._prev_settlements_by_id = current_by_id
            return WorldUpdate(
                seq=seq,
                year=tick.year,
                kind="snapshot",
                events=events,
                snapshot=current_frame,
                delta=None,
                extinct=tick.extinct,
            )

        # Compute minimal world-level diff (excluding year & settlements)
        world_changes = {}
        assert self._prev_frame is not None
        for key, value in current_frame.items():
            if key in ("year", "settlements"):
                continue
            if self._prev_frame.get(key) != value:
                world_changes[key] = value

        # Compute minimal per-settlement patches & removals
        settlement_patches: list[dict[str, Any]] = []
        for sid, cur_s in current_by_id.items():
            prev_s = self._prev_settlements_by_id.get(sid)
            if prev_s is None:
                settlement_patches.append(cur_s)
            else:
                patch: dict[str, Any] = {}
                for k, v in cur_s.items():
                    if k == "id":
                        continue
                    if prev_s.get(k) != v:
                        patch[k] = v
                if patch:
                    patch["id"] = sid
                    settlement_patches.append(patch)

        settlement_removed = [
            sid for sid in self._prev_settlements_by_id if sid not in current_by_id
        ]

        self._prev_frame = current_frame
        self._prev_settlements_by_id = current_by_id

        return WorldUpdate(
            seq=seq,
            year=tick.year,
            kind="delta",
            events=events,
            snapshot=None,
            delta=WorldDelta(
                base_seq=prev_seq,
                world_changes=world_changes,
                settlement_patches=settlement_patches,
                settlement_removed=settlement_removed,
            ),
            extinct=tick.extinct,
        )


class UpdateBuffer:
    """Thread-safe bounded memory buffer for sequenced WorldUpdates and reconnect keyframes."""

    def __init__(self, max_updates: int = 512) -> None:
        if max_updates < 1:
            raise ValueError("max_updates must be >= 1")
        self._lock = threading.RLock()
        self._max_updates = max_updates
        self._updates: deque[WorldUpdate] = deque(maxlen=max_updates)
        self._latest_frame: dict[str, Any] | None = None
        self._latest_seq = 0
        self._latest_year = 0
        self._latest_extinct = False

    def push(self, update: WorldUpdate) -> None:
        with self._lock:
            self._updates.append(update)
            self._latest_seq = update.seq
            self._latest_year = update.year
            self._latest_extinct = update.extinct
            if update.kind == "snapshot" and update.snapshot is not None:
                self._latest_frame = deepcopy(update.snapshot)
            elif self._latest_frame is not None:
                self._latest_frame = apply_update_to_frame(self._latest_frame, update)

    @property
    def latest_seq(self) -> int:
        with self._lock:
            return self._latest_seq

    def __len__(self) -> int:
        with self._lock:
            return len(self._updates)

    def latest_snapshot_update(self) -> WorldUpdate | None:
        """Return a synthetic full-snapshot WorldUpdate representing the latest world state."""
        with self._lock:
            if self._latest_frame is None:
                return None
            return WorldUpdate(
                seq=self._latest_seq,
                year=self._latest_year,
                kind="snapshot",
                events=[],
                snapshot=deepcopy(self._latest_frame),
                delta=None,
                extinct=self._latest_extinct,
            )

    def get_since(self, last_seq: int = 0) -> tuple[list[WorldUpdate], bool]:
        """Return ``(updates, resync_required)`` for a consumer whose last received sequence is ``last_seq``.

        If ``last_seq`` fell behind the bounded retention window, ``resync_required`` is True
        and the returned list begins with a full ``snapshot`` keyframe so the consumer can
        seamlessly recover without missing intermediate deltas.
        """
        with self._lock:
            if not self._updates:
                return [], False

            oldest_seq = self._updates[0].seq
            newest_seq = self._updates[-1].seq

            if last_seq >= newest_seq:
                return [], False

            # Normal in-window catch-up (including fresh client when seq 1 is still buffered)
            if (last_seq == 0 and oldest_seq == 1) or (last_seq >= oldest_seq - 1):
                return [u for u in self._updates if u.seq > last_seq], False

            # Client fell out of retention window -> resync from a full snapshot keyframe
            first_keyframe_idx: int | None = None
            for idx, u in enumerate(self._updates):
                if u.kind == "snapshot":
                    first_keyframe_idx = idx
                    break

            if first_keyframe_idx is not None:
                return list(self._updates)[first_keyframe_idx:], True

            # Fallback when retention window is smaller than full_snapshot_interval:
            # emit a synthetic full snapshot at latest_seq.
            snap = self.latest_snapshot_update()
            return ([snap] if snap is not None else []), True

    def clear(self) -> None:
        with self._lock:
            self._updates.clear()
            self._latest_frame = None
            self._latest_seq = 0
            self._latest_year = 0
            self._latest_extinct = False
