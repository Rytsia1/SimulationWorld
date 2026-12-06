"""SQLite session metadata, lossless engine state serialization, checkpoints, and restore/resume."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, fields, is_dataclass
from datetime import datetime, timezone
from enum import Enum
import json
from pathlib import Path
import sqlite3
import threading
from typing import Any, Iterator
import zlib

from simworld import ancients as _ancients
from simworld import arcane_research as _arcane_research
from simworld import canon as _canon
from simworld import characters as _characters
from simworld import civilizations as _civilizations
from simworld import config as _config
from simworld import history as _history
from simworld import languages as _languages
from simworld import models as _models
from simworld import politics as _politics
from simworld import religion as _religion
from simworld import species as _species
from simworld import world_map as _world_map
from simworld.ancients import RuinType
from simworld.arcane_research import ArcaneInstitutionType, MagicalDiscoveryCategory
from simworld.config import GeographyProfile, WorldSizePreset
from simworld.history import ConsequenceCategory, MemoryKind
from simworld.generation import provenance as _gen_provenance
from simworld.generation import seeds as _gen_seeds
from simworld.canon import AnchorMode, CanonEntityType, EnforcementMode
from simworld.characters import RelationshipType
from simworld.civilizations import SettlementSpecialization
from simworld.engine import SimulationConfig, SimulationEngine
from simworld.languages import GenderSystem, MorphologyType, NamingOrder, WordOrder
from simworld.politics import GovernmentForm, InstitutionCategory
from simworld.religion import DoctrineStance, ReligiousInstitutionType
from simworld.models import Biome, DiplomacyStatus, FactionTier
from simworld.species import FoodWebRelation, SpeciesCategory, TrophicRole
from simworld.world_map import BIOME_PROFILES, Landform, WorldMap

PERSISTENCE_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    seed INTEGER NOT NULL,
    current_year INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'IDLE',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    config_json TEXT NOT NULL DEFAULT '{}',
    latest_seq INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS session_checkpoints (
    checkpoint_id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    year INTEGER NOT NULL,
    seq INTEGER NOT NULL DEFAULT 0,
    reason TEXT NOT NULL DEFAULT 'manual',
    created_at TEXT NOT NULL,
    byte_size INTEGER NOT NULL,
    state_blob BLOB NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_session_checkpoints_sid_year
    ON session_checkpoints (session_id, year DESC, checkpoint_id DESC);

CREATE TABLE IF NOT EXISTS session_world_maps (
    session_id TEXT PRIMARY KEY,
    byte_size INTEGER NOT NULL,
    map_blob BLOB NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS session_event_chunks (
    session_id TEXT NOT NULL,
    start_event_id INTEGER NOT NULL,
    end_event_id INTEGER NOT NULL,
    byte_size INTEGER NOT NULL,
    payload_blob BLOB NOT NULL,
    PRIMARY KEY (session_id, start_event_id),
    FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_session_event_chunks_sid_end
    ON session_event_chunks (session_id, end_event_id ASC);

CREATE TABLE IF NOT EXISTS session_snapshots (
    session_id TEXT NOT NULL,
    year INTEGER NOT NULL,
    byte_size INTEGER NOT NULL,
    payload_blob BLOB NOT NULL,
    PRIMARY KEY (session_id, year),
    FOREIGN KEY (session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS generated_worlds (
    world_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    seed INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    config_json TEXT NOT NULL,
    preview_json TEXT NOT NULL,
    validation_json TEXT NOT NULL,
    byte_size INTEGER NOT NULL,
    state_blob BLOB NOT NULL
);
"""

# Explicit allow-lists for safe, lossless typed JSON serialization (no pickle).
_ENUM_REGISTRY: dict[str, type[Enum]] = {
    "AnchorMode": AnchorMode,
    "ArcaneInstitutionType": ArcaneInstitutionType,
    "Biome": Biome,
    "CanonEntityType": CanonEntityType,
    "ConsequenceCategory": ConsequenceCategory,
    "DiplomacyStatus": DiplomacyStatus,
    "DoctrineStance": DoctrineStance,
    "EnforcementMode": EnforcementMode,
    "FactionTier": FactionTier,
    "FoodWebRelation": FoodWebRelation,
    "GenderSystem": GenderSystem,
    "GeographyProfile": GeographyProfile,
    "GovernmentForm": GovernmentForm,
    "InstitutionCategory": InstitutionCategory,
    "Landform": Landform,
    "MagicalDiscoveryCategory": MagicalDiscoveryCategory,
    "MemoryKind": MemoryKind,
    "MorphologyType": MorphologyType,
    "NamingOrder": NamingOrder,
    "RelationshipType": RelationshipType,
    "ReligiousInstitutionType": ReligiousInstitutionType,
    "RuinType": RuinType,
    "SettlementSpecialization": SettlementSpecialization,
    "SpeciesCategory": SpeciesCategory,
    "TrophicRole": TrophicRole,
    "WordOrder": WordOrder,
    "WorldSizePreset": WorldSizePreset,
}

_DATACLASS_REGISTRY: dict[str, type[Any]] = {
    "SimulationConfig": SimulationConfig,
}
for _mod in (_config, _models, _world_map, _canon, _species, _civilizations, _languages, _characters, _politics, _religion, _arcane_research, _ancients, _history, _gen_seeds, _gen_provenance):
    for _name in dir(_mod):
        _obj = getattr(_mod, _name)
        if isinstance(_obj, type) and is_dataclass(_obj):
            _DATACLASS_REGISTRY[_name] = _obj


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _encode_value(obj: Any, *, omit_world_map: bool = False) -> Any:
    if isinstance(obj, Enum):
        cls_name = type(obj).__name__
        if cls_name not in _ENUM_REGISTRY:
            raise TypeError(f"Unsupported Enum type for checkpoint serialization: {cls_name}")
        return {"__enum__": cls_name, "v": obj.value}
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj
    if isinstance(obj, WorldMap):
        if omit_world_map:
            return None
        return {
            "__world_map__": True,
            "width": obj.width,
            "height": obj.height,
            "seed": obj.seed,
            "danger_corridor_x": obj.danger_corridor_x,
            "tiles": [_encode_value(t) for t in obj.tiles],
            "hab_idx": [
                [_encode_value(b), [t.y * obj.width + t.x for t in lst]]
                for b, lst in obj._habitable_by_biome.items()
            ],
            "rivers": [_encode_value(r) for r in obj.rivers],
            "lakes": [_encode_value(lk) for lk in obj.lakes],
            "watersheds": [_encode_value(ws) for ws in obj.watersheds],
            "deltas": [_encode_value(dt) for dt in obj.deltas],
            "underground_waters": [_encode_value(aq) for aq in obj.underground_waters],
            "canon_pins": [_encode_value(p) for p in obj.canon_pins],
            "continents": [_encode_value(c) for c in obj.continents],
            "sea_lanes": [_encode_value(ln) for ln in obj.sea_lanes],
        }
    if is_dataclass(obj) and not isinstance(obj, type):
        cls_name = type(obj).__name__
        if cls_name not in _DATACLASS_REGISTRY:
            raise TypeError(f"Unsupported dataclass for checkpoint serialization: {cls_name}")
        return {
            "__dc__": cls_name,
            "f": {
                f.name: _encode_value(getattr(obj, f.name), omit_world_map=omit_world_map)
                for f in fields(obj)
            },
        }
    if isinstance(obj, list):
        return [_encode_value(x, omit_world_map=omit_world_map) for x in obj]
    if isinstance(obj, tuple):
        return {"__tuple__": [_encode_value(x, omit_world_map=omit_world_map) for x in obj]}
    if isinstance(obj, set):
        return {"__set__": [_encode_value(x, omit_world_map=omit_world_map) for x in obj]}
    if isinstance(obj, dict):
        if all(type(k) is str and not k.startswith("__") for k in obj.keys()):
            return {k: _encode_value(v, omit_world_map=omit_world_map) for k, v in obj.items()}
        return {
            "__dict__": [
                [_encode_value(k, omit_world_map=omit_world_map), _encode_value(v, omit_world_map=omit_world_map)]
                for k, v in obj.items()
            ]
        }
    raise TypeError(f"Unsupported object type in checkpoint state: {type(obj).__name__}")


def _decode_value(obj: Any) -> Any:
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj
    if isinstance(obj, list):
        return [_decode_value(x) for x in obj]
    if isinstance(obj, dict):
        if "__enum__" in obj:
            enum_cls = _ENUM_REGISTRY[obj["__enum__"]]
            return enum_cls(obj["v"])
        if "__world_map__" in obj:
            tiles = [_decode_value(t) for t in obj["tiles"]]
            wm = WorldMap(
                width=int(obj["width"]),
                height=int(obj["height"]),
                seed=int(obj["seed"]),
                tiles=tiles,
                danger_corridor_x=float(obj["danger_corridor_x"]),
                rivers=[_decode_value(r) for r in obj.get("rivers", [])],
                lakes=[_decode_value(lk) for lk in obj.get("lakes", [])],
                watersheds=[_decode_value(ws) for ws in obj.get("watersheds", [])],
                deltas=[_decode_value(dt) for dt in obj.get("deltas", [])],
                underground_waters=[_decode_value(aq) for aq in obj.get("underground_waters", [])],
                canon_pins=[_decode_value(p) for p in obj.get("canon_pins", [])],
                continents=[_decode_value(c) for c in obj.get("continents", [])],
                sea_lanes=[_decode_value(ln) for ln in obj.get("sea_lanes", [])],
            )
            if "hab_idx" in obj:
                wm._habitable_by_biome = {
                    _decode_value(b): [tiles[int(idx)] for idx in idxs]
                    for b, idxs in obj["hab_idx"]
                }
            return wm
        if "__dc__" in obj:
            dc_cls = _DATACLASS_REGISTRY[obj["__dc__"]]
            kwargs = {k: _decode_value(v) for k, v in obj["f"].items()}
            return dc_cls(**kwargs)
        if "__tuple__" in obj:
            return tuple(_decode_value(x) for x in obj["__tuple__"])
        if "__set__" in obj:
            return {_decode_value(x) for x in obj["__set__"]}
        if "__dict__" in obj:
            return {_decode_value(k): _decode_value(v) for k, v in obj["__dict__"]}
        return {k: _decode_value(v) for k, v in obj.items()}
    return obj


def serialize_engine_state(state: dict[str, Any], *, omit_world_map: bool = False) -> bytes:
    """Serialize exported SimulationEngine state into a compact zlib-compressed typed JSON blob."""
    encoded = _encode_value(state, omit_world_map=omit_world_map)
    raw = json.dumps(encoded, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return zlib.compress(raw, level=6)


def serialize_typed_blob(obj: Any) -> bytes:
    """Serialize any supported typed dataclass/WorldMap/collection into a zlib-compressed JSON blob."""
    encoded = _encode_value(obj)
    raw = json.dumps(encoded, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return zlib.compress(raw, level=6)


def deserialize_typed_blob(blob: bytes) -> Any:
    """Deserialize a zlib-compressed typed JSON blob produced by serialize_typed_blob()."""
    raw = zlib.decompress(blob).decode("utf-8")
    return _decode_value(json.loads(raw))


def _reapply_corrupted_tiles(world: Any) -> None:
    """Re-apply active corrupted_tiles overrides onto a restored static WorldMap."""
    wm = getattr(world, "world_map", None)
    corrupted = getattr(world, "corrupted_tiles", None)
    if wm is None or not corrupted:
        return
    prof = BIOME_PROFILES[Biome.CORRUPTED_WASTELAND]
    for (tx, ty) in corrupted.keys():
        if 0 <= tx < wm.width and 0 <= ty < wm.height:
            tile = wm.tile_at(tx, ty)
            tile.biome = Biome.CORRUPTED_WASTELAND
            tile.base_food_yield = prof.base_food_yield
            tile.base_defense = prof.base_defense
            tile.mineral_richness = prof.mineral_richness
            tile.disaster_risk = prof.disaster_risk
            tile.carrying_capacity = prof.carrying_capacity
            tile.is_danger_zone = True


def deserialize_engine_state(blob: bytes) -> dict[str, Any]:
    """Deserialize a zlib-compressed typed JSON blob back into an engine state dictionary."""
    raw = zlib.decompress(blob).decode("utf-8")
    decoded = _decode_value(json.loads(raw))
    if not isinstance(decoded, dict):
        raise ValueError("Invalid checkpoint blob: expected top-level dict")
    return decoded


@dataclass(slots=True)
class SessionMetadata:
    session_id: str
    seed: int
    current_year: int
    status: str
    created_at: str
    updated_at: str
    config: dict[str, Any]
    latest_seq: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "seed": self.seed,
            "current_year": self.current_year,
            "status": self.status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "config": self.config,
            "latest_seq": self.latest_seq,
        }


@dataclass(slots=True)
class CheckpointInfo:
    checkpoint_id: int
    session_id: str
    year: int
    seq: int
    reason: str
    created_at: str
    byte_size: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "checkpoint_id": self.checkpoint_id,
            "session_id": self.session_id,
            "year": self.year,
            "seq": self.seq,
            "reason": self.reason,
            "created_at": self.created_at,
            "byte_size": self.byte_size,
        }


class SessionStore:
    """Thread-safe SQLite store for session metadata and rolling engine checkpoints."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(PERSISTENCE_SCHEMA_SQL)

    def upsert_session(
        self,
        *,
        session_id: str,
        seed: int,
        current_year: int = 0,
        status: str = "IDLE",
        config: dict[str, Any] | None = None,
        latest_seq: int = 0,
    ) -> SessionMetadata:
        now = _utc_now_iso()
        config_json = json.dumps(config or {}, separators=(",", ":"))
        with self._lock, self._connect() as conn:
            existing = conn.execute(
                "SELECT created_at FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            created_at = str(existing["created_at"]) if existing else now
            conn.execute(
                """
                INSERT INTO sessions (
                    session_id, seed, current_year, status, created_at, updated_at, config_json, latest_seq
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    seed = excluded.seed,
                    current_year = excluded.current_year,
                    status = excluded.status,
                    updated_at = excluded.updated_at,
                    config_json = excluded.config_json,
                    latest_seq = excluded.latest_seq
                """,
                (session_id, seed, current_year, status, created_at, now, config_json, latest_seq),
            )
        return SessionMetadata(
            session_id=session_id,
            seed=seed,
            current_year=current_year,
            status=status,
            created_at=created_at,
            updated_at=now,
            config=dict(config or {}),
            latest_seq=latest_seq,
        )

    def update_session_progress(
        self,
        session_id: str,
        *,
        current_year: int,
        status: str,
        latest_seq: int | None = None,
    ) -> None:
        now = _utc_now_iso()
        with self._lock, self._connect() as conn:
            if latest_seq is None:
                conn.execute(
                    """
                    UPDATE sessions
                    SET current_year = ?, status = ?, updated_at = ?
                    WHERE session_id = ?
                    """,
                    (current_year, status, now, session_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE sessions
                    SET current_year = ?, status = ?, latest_seq = ?, updated_at = ?
                    WHERE session_id = ?
                    """,
                    (current_year, status, latest_seq, now, session_id),
                )

    def get_session_meta(self, session_id: str) -> SessionMetadata | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
        if row is None:
            return None
        return SessionMetadata(
            session_id=str(row["session_id"]),
            seed=int(row["seed"]),
            current_year=int(row["current_year"]),
            status=str(row["status"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
            config=json.loads(str(row["config_json"])),
            latest_seq=int(row["latest_seq"]),
        )

    def list_sessions(self) -> list[SessionMetadata]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM sessions ORDER BY updated_at DESC"
            ).fetchall()
        return [
            SessionMetadata(
                session_id=str(r["session_id"]),
                seed=int(r["seed"]),
                current_year=int(r["current_year"]),
                status=str(r["status"]),
                created_at=str(r["created_at"]),
                updated_at=str(r["updated_at"]),
                config=json.loads(str(r["config_json"])),
                latest_seq=int(r["latest_seq"]),
            )
            for r in rows
        ]

    def delete_session(self, session_id: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))

    def save_checkpoint(
        self,
        session_id: str,
        engine: SimulationEngine,
        *,
        seq: int = 0,
        status: str = "PAUSED",
        reason: str = "manual",
        max_checkpoints: int = 3,
        config: dict[str, Any] | None = None,
    ) -> CheckpointInfo:
        """Persist a lossless incremental v2 engine checkpoint and enforce rolling retention.

        Static WorldMap tiles are persisted once per session in ``session_world_maps``;
        append-only ``events``, ``snapshots``, and ``settlement_snapshots`` are persisted
        incrementally in ``session_events`` and ``session_snapshots``; each checkpoint row
        only stores compact active mutable world state.
        """
        state = engine.export_state(include_history=False)
        blob = serialize_engine_state(state, omit_world_map=True)
        now = _utc_now_iso()
        year = engine.world.year if engine._ticks_completed > 0 else 0

        with self._lock, self._connect() as conn:
            exists = conn.execute(
                "SELECT 1 FROM sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            if not exists:
                cfg_json = json.dumps(
                    config
                    or {
                        "seed": engine.config.seed,
                        "years": engine.config.years,
                        "snapshot_interval": engine.config.snapshot_interval,
                    },
                    separators=(",", ":"),
                )
                conn.execute(
                    """
                    INSERT INTO sessions (
                        session_id, seed, current_year, status, created_at, updated_at, config_json, latest_seq
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (session_id, engine.config.seed, year, status, now, now, cfg_json, seq),
                )
            else:
                conn.execute(
                    """
                    UPDATE sessions
                    SET current_year = ?, status = ?, latest_seq = ?, updated_at = ?
                    WHERE session_id = ?
                    """,
                    (year, status, seq, now, session_id),
                )

            # 1. Persist immutable WorldMap once per session (restoring any currently corrupted tiles temporarily)
            has_map = conn.execute(
                "SELECT 1 FROM session_world_maps WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            if not has_map and engine.world.world_map is not None:
                wm = engine.world.world_map
                corrupted = engine.world.corrupted_tiles
                saved_corrupted: list[tuple[Any, Any]] = []
                if corrupted:
                    for (tx, ty), (orig_biome, _heal_yr) in corrupted.items():
                        if 0 <= tx < wm.width and 0 <= ty < wm.height:
                            tile = wm.tile_at(tx, ty)
                            saved_corrupted.append((
                                tile,
                                (
                                    tile.biome,
                                    tile.base_food_yield,
                                    tile.base_defense,
                                    tile.mineral_richness,
                                    tile.disaster_risk,
                                    tile.carrying_capacity,
                                    tile.is_danger_zone,
                                ),
                            ))
                            prof = BIOME_PROFILES[orig_biome]
                            tile.biome = orig_biome
                            tile.base_food_yield = prof.base_food_yield
                            tile.base_defense = prof.base_defense
                            tile.mineral_richness = prof.mineral_richness
                            tile.disaster_risk = prof.disaster_risk
                            tile.carrying_capacity = prof.carrying_capacity
                            tile.is_danger_zone = (orig_biome == Biome.VOLCANIC) or (
                                orig_biome not in (Biome.OCEAN, Biome.UNDERGROUND)
                                and tx >= engine.world.danger_corridor_x
                            )
                try:
                    map_blob = serialize_typed_blob(wm)
                finally:
                    for tile, orig_vals in saved_corrupted:
                        (
                            tile.biome,
                            tile.base_food_yield,
                            tile.base_defense,
                            tile.mineral_richness,
                            tile.disaster_risk,
                            tile.carrying_capacity,
                            tile.is_danger_zone,
                        ) = orig_vals
                conn.execute(
                    """
                    INSERT OR IGNORE INTO session_world_maps (session_id, byte_size, map_blob)
                    VALUES (?, ?, ?)
                    """,
                    (session_id, len(map_blob), sqlite3.Binary(map_blob)),
                )

            # 2. Incrementally append new events as one zlib-compressed chunk since last checkpoint
            row_max_ev = conn.execute(
                "SELECT COALESCE(MAX(end_event_id), 0) AS m FROM session_event_chunks WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            last_ev_id = int(row_max_ev["m"]) if row_max_ev is not None else 0
            new_events = [ev for ev in engine.events if ev.id > last_ev_id]
            if new_events:
                ev_blob = serialize_typed_blob(new_events)
                conn.execute(
                    """
                    INSERT OR REPLACE INTO session_event_chunks (
                        session_id, start_event_id, end_event_id, byte_size, payload_blob
                    ) VALUES (?, ?, ?, ?, ?)
                    """,
                    (session_id, new_events[0].id, new_events[-1].id, len(ev_blob), sqlite3.Binary(ev_blob)),
                )

            # 3. Incrementally append new yearly + settlement snapshots grouped by year
            row_max_snap = conn.execute(
                "SELECT COALESCE(MAX(year), -1) AS m FROM session_snapshots WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            last_snap_year = int(row_max_snap["m"]) if row_max_snap is not None else -1
            new_snaps = [sn for sn in engine.snapshots if sn.year > last_snap_year]
            if new_snaps:
                ss_by_year: dict[int, list[Any]] = {}
                for ss in engine.settlement_snapshots:
                    if ss.year > last_snap_year:
                        ss_by_year.setdefault(ss.year, []).append(ss)
                snap_rows = []
                for sn in new_snaps:
                    s_blob = serialize_typed_blob({"s": sn, "ss": ss_by_year.get(sn.year, [])})
                    snap_rows.append((session_id, sn.year, len(s_blob), sqlite3.Binary(s_blob)))
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO session_snapshots (session_id, year, byte_size, payload_blob)
                    VALUES (?, ?, ?, ?)
                    """,
                    snap_rows,
                )

            # 4. Insert lean active-state checkpoint row
            cur = conn.execute(
                """
                INSERT INTO session_checkpoints (
                    session_id, year, seq, reason, created_at, byte_size, state_blob
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (session_id, year, seq, reason, now, len(blob), sqlite3.Binary(blob)),
            )
            checkpoint_id = int(cur.lastrowid)

            # Rolling retention: keep only the newest ``max_checkpoints`` rows per session
            if max_checkpoints >= 1:
                conn.execute(
                    """
                    DELETE FROM session_checkpoints
                    WHERE session_id = ?
                      AND checkpoint_id NOT IN (
                          SELECT checkpoint_id FROM session_checkpoints
                          WHERE session_id = ?
                          ORDER BY checkpoint_id DESC
                          LIMIT ?
                      )
                    """,
                    (session_id, session_id, max_checkpoints),
                )

        return CheckpointInfo(
            checkpoint_id=checkpoint_id,
            session_id=session_id,
            year=year,
            seq=seq,
            reason=reason,
            created_at=now,
            byte_size=len(blob),
        )

    def list_checkpoints(self, session_id: str) -> list[CheckpointInfo]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT checkpoint_id, session_id, year, seq, reason, created_at, byte_size
                FROM session_checkpoints
                WHERE session_id = ?
                ORDER BY checkpoint_id DESC
                """,
                (session_id,),
            ).fetchall()
        return [
            CheckpointInfo(
                checkpoint_id=int(r["checkpoint_id"]),
                session_id=str(r["session_id"]),
                year=int(r["year"]),
                seq=int(r["seq"]),
                reason=str(r["reason"]),
                created_at=str(r["created_at"]),
                byte_size=int(r["byte_size"]),
            )
            for r in rows
        ]

    def load_checkpoint(
        self,
        session_id: str,
        checkpoint_id: int | None = None,
    ) -> tuple[CheckpointInfo, dict[str, Any]]:
        with self._lock, self._connect() as conn:
            if checkpoint_id is not None:
                row = conn.execute(
                    """
                    SELECT checkpoint_id, session_id, year, seq, reason, created_at, byte_size, state_blob
                    FROM session_checkpoints
                    WHERE session_id = ? AND checkpoint_id = ?
                    """,
                    (session_id, checkpoint_id),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT checkpoint_id, session_id, year, seq, reason, created_at, byte_size, state_blob
                    FROM session_checkpoints
                    WHERE session_id = ?
                    ORDER BY checkpoint_id DESC
                    LIMIT 1
                    """,
                    (session_id,),
                ).fetchone()

        if row is None:
            raise KeyError(
                f"No checkpoint found for session '{session_id}'"
                + (f" (checkpoint_id={checkpoint_id})" if checkpoint_id is not None else "")
            )

        info = CheckpointInfo(
            checkpoint_id=int(row["checkpoint_id"]),
            session_id=str(row["session_id"]),
            year=int(row["year"]),
            seq=int(row["seq"]),
            reason=str(row["reason"]),
            created_at=str(row["created_at"]),
            byte_size=int(row["byte_size"]),
        )
        state = deserialize_engine_state(bytes(row["state_blob"]))

        # Reassemble normalized v2 checkpoints (static WorldMap + incremental events/snapshots)
        if int(state.get("format_version", 1)) == 2:
            max_ev_id = int(state.get("max_event_id", 0))
            max_snap_year = int(state.get("max_snapshot_year", -1))
            with self._lock, self._connect() as conn:
                map_row = conn.execute(
                    "SELECT map_blob FROM session_world_maps WHERE session_id = ?",
                    (session_id,),
                ).fetchone()
                ev_rows = conn.execute(
                    """
                    SELECT payload_blob FROM session_event_chunks
                    WHERE session_id = ? AND start_event_id <= ?
                    ORDER BY start_event_id ASC
                    """,
                    (session_id, max_ev_id),
                ).fetchall()
                snap_rows = conn.execute(
                    """
                    SELECT payload_blob FROM session_snapshots
                    WHERE session_id = ? AND year <= ?
                    ORDER BY year ASC
                    """,
                    (session_id, max_snap_year),
                ).fetchall()

            if map_row is not None and state.get("world") is not None:
                state["world"].world_map = deserialize_typed_blob(bytes(map_row["map_blob"]))
                _reapply_corrupted_tiles(state["world"])

            restored_events: list[Any] = []
            for r in ev_rows:
                chunk = deserialize_typed_blob(bytes(r["payload_blob"]))
                for ev in chunk:
                    if ev.id <= max_ev_id:
                        restored_events.append(ev)
            state["events"] = restored_events
            snaps: list[Any] = []
            s_snaps: list[Any] = []
            for r in snap_rows:
                bundle = deserialize_typed_blob(bytes(r["payload_blob"]))
                snaps.append(bundle["s"])
                s_snaps.extend(bundle.get("ss", []))
            state["snapshots"] = snaps
            state["settlement_snapshots"] = s_snaps

        return info, state

    def restore_engine(
        self,
        session_id: str,
        checkpoint_id: int | None = None,
    ) -> tuple[CheckpointInfo, SimulationEngine]:
        """Load a checkpoint from SQLite and return ``(CheckpointInfo, restored SimulationEngine)``."""
        info, state = self.load_checkpoint(session_id, checkpoint_id=checkpoint_id)
        engine = SimulationEngine.from_state(state)
        return info, engine

    # ------------------------------------------------------------------
    # Phase 12.5: Saved Initial Generated Worlds
    # ------------------------------------------------------------------
    def save_generated_world(
        self,
        *,
        world_id: str,
        name: str,
        seed: int,
        config_dict: dict[str, Any],
        preview_dict: dict[str, Any],
        validation_dict: dict[str, Any],
        state_blob: bytes,
    ) -> dict[str, Any]:
        now = _utc_now_iso()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO generated_worlds (
                    world_id, name, seed, created_at, config_json, preview_json,
                    validation_json, byte_size, state_blob
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(world_id) DO UPDATE SET
                    name = excluded.name,
                    seed = excluded.seed,
                    created_at = excluded.created_at,
                    config_json = excluded.config_json,
                    preview_json = excluded.preview_json,
                    validation_json = excluded.validation_json,
                    byte_size = excluded.byte_size,
                    state_blob = excluded.state_blob
                """,
                (
                    world_id,
                    name,
                    int(seed),
                    now,
                    json.dumps(config_dict, separators=(",", ":")),
                    json.dumps(preview_dict, separators=(",", ":")),
                    json.dumps(validation_dict, separators=(",", ":")),
                    len(state_blob),
                    sqlite3.Binary(state_blob),
                ),
            )
            conn.commit()
        return {
            "world_id": world_id,
            "name": name,
            "seed": int(seed),
            "created_at": now,
            "byte_size": len(state_blob),
            "config": config_dict,
            "preview": preview_dict,
            "validation": validation_dict,
        }

    def list_generated_worlds(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT world_id, name, seed, created_at, config_json, validation_json, byte_size
                FROM generated_worlds
                ORDER BY created_at DESC, world_id ASC
                """
            ).fetchall()
        return [
            {
                "world_id": str(r["world_id"]),
                "name": str(r["name"]),
                "seed": int(r["seed"]),
                "created_at": str(r["created_at"]),
                "byte_size": int(r["byte_size"]),
                "config": json.loads(r["config_json"]),
                "validation": json.loads(r["validation_json"]),
            }
            for r in rows
        ]

    def get_generated_world(self, world_id: str, *, include_blob: bool = False) -> dict[str, Any] | None:
        cols = "world_id, name, seed, created_at, config_json, preview_json, validation_json, byte_size"
        if include_blob:
            cols += ", state_blob"
        with self._lock, self._connect() as conn:
            row = conn.execute(
                f"SELECT {cols} FROM generated_worlds WHERE world_id = ?",
                (world_id,),
            ).fetchone()
        if row is None:
            return None
        out: dict[str, Any] = {
            "world_id": str(row["world_id"]),
            "name": str(row["name"]),
            "seed": int(row["seed"]),
            "created_at": str(row["created_at"]),
            "byte_size": int(row["byte_size"]),
            "config": json.loads(row["config_json"]),
            "preview": json.loads(row["preview_json"]),
            "validation": json.loads(row["validation_json"]),
        }
        if include_blob:
            out["state_blob"] = bytes(row["state_blob"])
        return out

    def delete_generated_world(self, world_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM generated_worlds WHERE world_id = ?", (world_id,))
            conn.commit()
            return cur.rowcount > 0

    def seed_session_from_blob(
        self,
        *,
        session_id: str,
        seed: int,
        config_dict: dict[str, Any],
        state_blob: bytes,
    ) -> int:
        """Create a persisted session row and store a Year-0 initial world blob as its first checkpoint."""
        now = _utc_now_iso()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO sessions (
                    session_id, seed, current_year, status, created_at, updated_at, config_json, latest_seq
                ) VALUES (?, ?, 0, 'IDLE', ?, ?, ?, 0)
                """,
                (session_id, int(seed), now, now, json.dumps(config_dict, separators=(",", ":"))),
            )
            cur = conn.execute(
                """
                INSERT INTO session_checkpoints (session_id, year, seq, reason, created_at, byte_size, state_blob)
                VALUES (?, 0, 0, 'generated_world', ?, ?, ?)
                """,
                (session_id, now, len(state_blob), sqlite3.Binary(state_blob)),
            )
            conn.commit()
            return int(cur.lastrowid)

    def get_storage_stats(self, active_session_ids: set[str] | None = None) -> dict[str, Any]:
        """Return SQLite file size and per-session checkpoint/map/history storage breakdown."""
        active_set = active_session_ids or set()
        db_bytes = self.db_path.stat().st_size if self.db_path.exists() else 0
        wal_path = Path(f"{self.db_path}-wal")
        wal_bytes = wal_path.stat().st_size if wal_path.exists() else 0

        with self._lock, self._connect() as conn:
            sess_rows = conn.execute(
                """
                SELECT s.session_id, s.seed, s.current_year, s.status, s.updated_at,
                       COALESCE(c.cnt, 0) AS ckpt_count,
                       COALESCE(c.bytes, 0) AS ckpt_bytes,
                       COALESCE(m.bytes, 0) AS map_bytes,
                       COALESCE(ev.bytes, 0) AS event_bytes,
                       COALESCE(sn.bytes, 0) AS snap_bytes
                FROM sessions s
                LEFT JOIN (
                    SELECT session_id, COUNT(*) AS cnt, SUM(byte_size) AS bytes
                    FROM session_checkpoints GROUP BY session_id
                ) c ON c.session_id = s.session_id
                LEFT JOIN (
                    SELECT session_id, byte_size AS bytes
                    FROM session_world_maps
                ) m ON m.session_id = s.session_id
                LEFT JOIN (
                    SELECT session_id, SUM(byte_size) AS bytes
                    FROM session_event_chunks GROUP BY session_id
                ) ev ON ev.session_id = s.session_id
                LEFT JOIN (
                    SELECT session_id, SUM(byte_size) AS bytes
                    FROM session_snapshots GROUP BY session_id
                ) sn ON sn.session_id = s.session_id
                ORDER BY s.updated_at DESC
                """
            ).fetchall()
            gw_row = conn.execute(
                "SELECT COUNT(*) AS cnt, COALESCE(SUM(byte_size), 0) AS bytes FROM generated_worlds"
            ).fetchone()

        sessions_out = []
        total_checkpoints = 0
        for r in sess_rows:
            sid = str(r["session_id"])
            ckpt_cnt = int(r["ckpt_count"])
            total_checkpoints += ckpt_cnt
            ckpt_b = int(r["ckpt_bytes"])
            map_b = int(r["map_bytes"])
            hist_b = int(r["event_bytes"]) + int(r["snap_bytes"])
            sessions_out.append(
                {
                    "session_id": sid,
                    "seed": int(r["seed"]),
                    "current_year": int(r["current_year"]),
                    "status": str(r["status"]),
                    "active": sid in active_set,
                    "updated_at": str(r["updated_at"]),
                    "checkpoint_count": ckpt_cnt,
                    "checkpoint_bytes": ckpt_b,
                    "map_bytes": map_b,
                    "history_bytes": hist_b,
                    "total_bytes": ckpt_b + map_b + hist_b,
                }
            )

        return {
            "db_path": str(self.db_path),
            "db_bytes": db_bytes,
            "wal_bytes": wal_bytes,
            "total_disk_bytes": db_bytes + wal_bytes,
            "session_count": len(sessions_out),
            "total_checkpoints": total_checkpoints,
            "generated_worlds_count": int(gw_row["cnt"]) if gw_row else 0,
            "generated_worlds_bytes": int(gw_row["bytes"]) if gw_row else 0,
            "sessions": sessions_out,
        }

    def vacuum(
        self,
        *,
        prune_inactive: bool = False,
        active_session_ids: set[str] | None = None,
    ) -> dict[str, Any]:
        """Optionally prune inactive persisted sessions, checkpoint WAL, and VACUUM SQLite."""
        active_set = active_session_ids or set()
        before_bytes = (self.db_path.stat().st_size if self.db_path.exists() else 0) + (
            Path(f"{self.db_path}-wal").stat().st_size if Path(f"{self.db_path}-wal").exists() else 0
        )
        pruned_ids: list[str] = []

        with self._lock:
            if prune_inactive:
                with self._connect() as conn:
                    rows = conn.execute("SELECT session_id FROM sessions").fetchall()
                    for r in rows:
                        sid = str(r["session_id"])
                        if sid not in active_set:
                            conn.execute("DELETE FROM sessions WHERE session_id = ?", (sid,))
                            pruned_ids.append(sid)

            # VACUUM requires autocommit mode (isolation_level=None)
            conn = sqlite3.connect(str(self.db_path), timeout=30.0, isolation_level=None)
            try:
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
                conn.execute("VACUUM;")
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            finally:
                conn.close()

        after_bytes = (self.db_path.stat().st_size if self.db_path.exists() else 0) + (
            Path(f"{self.db_path}-wal").stat().st_size if Path(f"{self.db_path}-wal").exists() else 0
        )
        return {
            "before_bytes": before_bytes,
            "after_bytes": after_bytes,
            "reclaimed_bytes": max(0, before_bytes - after_bytes),
            "pruned_sessions": pruned_ids,
        }
