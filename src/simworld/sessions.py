"""Async simulation session manager bridging worker processes, UpdateBuffer, and WebSocket subscribers."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any
import uuid

from simworld.config import clamp_map_dim, recommended_max_settlements
from simworld.engine import SimulationConfig
from simworld.persistence import SessionStore
from simworld.runtime import RunnerConfig
from simworld.updates import UpdateBuffer, WorldDelta, WorldUpdate
from simworld.worker import WorkerHandle


def _world_update_from_dict(raw: dict[str, Any]) -> WorldUpdate:
    raw_delta = raw.get("delta")
    delta: WorldDelta | None = None
    if raw_delta is not None:
        delta = WorldDelta(
            base_seq=int(raw_delta["baseSeq"]),
            world_changes=dict(raw_delta.get("worldChanges", {})),
            settlement_patches=list(raw_delta.get("settlementPatches", [])),
            settlement_removed=list(raw_delta.get("settlementRemoved", [])),
        )
    return WorldUpdate(
        seq=int(raw["seq"]),
        year=int(raw["year"]),
        kind=raw["kind"],
        events=list(raw.get("events", [])),
        snapshot=raw.get("snapshot"),
        delta=delta,
        extinct=bool(raw.get("extinct", False)),
    )


class SimulationSession:
    """Owns one isolated simulation worker process, its bounded UpdateBuffer, and WS subscribers."""

    def __init__(
        self,
        session_id: str,
        sim_config: SimulationConfig,
        runner_config: RunnerConfig,
        auto_start: bool = True,
        *,
        db_path: str | None = None,
        restore_from_checkpoint: bool = False,
        restore_checkpoint_id: int | None = None,
    ) -> None:
        self.session_id = session_id
        self.sim_config = sim_config
        self.runner_config = runner_config
        self.worker = WorkerHandle(
            session_id=session_id,
            sim_config=sim_config,
            runner_config=runner_config,
            auto_start=auto_start,
            db_path=db_path,
            restore_from_checkpoint=restore_from_checkpoint,
            restore_checkpoint_id=restore_checkpoint_id,
        )
        self.update_buffer = UpdateBuffer(max_updates=runner_config.buffer_size)
        self.metadata: dict[str, Any] = {}
        self.status: dict[str, Any] = {}
        self.last_error: str | None = None

        self._ready_event = asyncio.Event()
        self._pending_replies: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
        self._closed = False
        self._pump_task: asyncio.Task[None] = asyncio.create_task(
            self._pump_worker_queue(),
            name=f"SessionPump-{session_id}",
        )

    @property
    def worker_pid(self) -> int | None:
        return self.worker.pid

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)

    async def wait_ready(self, timeout: float = 15.0) -> None:
        await asyncio.wait_for(self._ready_event.wait(), timeout=timeout)
        if self.last_error is not None and not self.metadata:
            raise RuntimeError(self.last_error)

    def summary_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "worker_pid": self.worker_pid,
            "subscribers": len(self._subscribers),
            "status": dict(self.status),
            "metadata": self.metadata,
        }

    def subscribe(
        self,
        last_seq: int = 0,
    ) -> tuple[asyncio.Queue[dict[str, Any]], dict[str, Any], list[WorldUpdate], bool]:
        """Attach a WebSocket subscriber and atomically snapshot catch-up state from UpdateBuffer."""
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=512)
        self._subscribers.add(q)
        catchup_updates, resync_required = self.update_buffer.get_since(last_seq=last_seq)
        init_payload = {
            "type": "init",
            "session_id": self.session_id,
            "worker_pid": self.worker_pid,
            "metadata": self.metadata,
            "status": dict(self.status),
        }
        return q, init_payload, catchup_updates, resync_required

    def unsubscribe(self, q: asyncio.Queue[dict[str, Any]]) -> None:
        """Detach a disconnected WebSocket without affecting the running worker process."""
        self._subscribers.discard(q)

    async def send_command(
        self,
        cmd: str,
        extra: dict[str, Any] | None = None,
        timeout: float = 10.0,
    ) -> dict[str, Any]:
        if self._closed:
            raise RuntimeError(f"Session {self.session_id} is closed")
        req_id = uuid.uuid4().hex
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._pending_replies[req_id] = fut
        payload: dict[str, Any] = {"cmd": cmd, "req_id": req_id}
        if extra:
            payload.update(extra)
        self.worker.send(payload)
        try:
            reply = await asyncio.wait_for(fut, timeout=timeout)
            if "status" in reply and isinstance(reply["status"], dict):
                self.status = reply["status"]
            return reply
        finally:
            self._pending_replies.pop(req_id, None)

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._pump_task.cancel()
        try:
            await self._pump_task
        except asyncio.CancelledError:
            pass

        for fut in self._pending_replies.values():
            if not fut.done():
                fut.set_exception(RuntimeError(f"Session {self.session_id} was closed"))
        self._pending_replies.clear()

        self._broadcast(
            {
                "type": "error",
                "session_id": self.session_id,
                "code": "SESSION_CLOSED",
                "message": "Simulation session was terminated.",
            }
        )
        self._subscribers.clear()
        await asyncio.to_thread(self.worker.shutdown)

    def _broadcast(self, message: dict[str, Any]) -> None:
        for q in list(self._subscribers):
            try:
                q.put_nowait(message)
            except asyncio.QueueFull:
                # Drop oldest unread message for slow consumer; seq gap will trigger resync
                try:
                    q.get_nowait()
                    q.put_nowait(message)
                except Exception:
                    pass

    async def _pump_worker_queue(self) -> None:
        while not self._closed:
            messages = self.worker.drain_nowait(max_items=64)
            if not messages:
                await asyncio.sleep(0.008)
                continue

            for msg in messages:
                msg_type = msg.get("type")
                if msg_type == "ready":
                    self.metadata = msg.get("metadata", {})
                    self.status = msg.get("status", {})
                    self._ready_event.set()
                elif msg_type == "status":
                    self.status = msg.get("status", self.status)
                    self._broadcast(
                        {
                            "type": "status",
                            "session_id": self.session_id,
                            "status": dict(self.status),
                        }
                    )
                elif msg_type == "update":
                    raw_update = msg["update"]
                    update_obj = _world_update_from_dict(raw_update)
                    self.update_buffer.push(update_obj)
                    self.status = msg.get("status", self.status)
                    self._broadcast(
                        {
                            "type": "update",
                            "session_id": self.session_id,
                            "update": raw_update,
                            "status": dict(self.status),
                        }
                    )
                elif msg_type == "reply":
                    req_id = msg.get("req_id")
                    if "status" in msg and isinstance(msg["status"], dict):
                        self.status = msg["status"]
                    if req_id and req_id in self._pending_replies:
                        fut = self._pending_replies[req_id]
                        if not fut.done():
                            fut.set_result(msg)
                elif msg_type == "error":
                    self.last_error = str(msg.get("message", "Unknown worker error"))
                    self._ready_event.set()
                    self._broadcast(
                        {
                            "type": "error",
                            "session_id": self.session_id,
                            "code": msg.get("code", "WORKER_ERROR"),
                            "message": self.last_error,
                        }
                    )


class SessionManager:
    """Registry managing multiple isolated SimulationSessions with optional SQLite persistence."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._sessions: dict[str, SimulationSession] = {}
        self.db_path: str | None = str(db_path) if db_path is not None else None
        self.store: SessionStore | None = SessionStore(db_path) if db_path is not None else None

    async def create_session(
        self,
        *,
        seed: int = 42,
        years: int = 10_000,
        snapshot_interval: int = 10,
        map_width: int = 60,
        map_height: int = 60,
        geography_profile: str = "BALANCED",
        max_active_settlements: int | None = None,
        target_ticks_per_sec: float = 20.0,
        full_snapshot_interval: int = 10,
        buffer_size: int = 512,
        checkpoint_interval: int = 100,
        max_checkpoints: int = 3,
        auto_start: bool = True,
    ) -> SimulationSession:
        session_id = uuid.uuid4().hex[:12]
        mw = clamp_map_dim(map_width)
        mh = clamp_map_dim(map_height)
        max_st = (
            int(max_active_settlements)
            if max_active_settlements is not None
            else recommended_max_settlements(mw, mh)
        )
        sim_cfg = SimulationConfig(
            seed=seed,
            years=years,
            snapshot_interval=snapshot_interval,
            map_width=mw,
            map_height=mh,
            geography_profile=str(geography_profile).upper(),
            max_active_settlements=max_st,
        )
        runner_cfg = RunnerConfig(
            target_ticks_per_sec=target_ticks_per_sec,
            capture_snapshot=True,
            full_snapshot_interval=full_snapshot_interval,
            buffer_size=buffer_size,
            checkpoint_interval=checkpoint_interval,
            max_checkpoints=max_checkpoints,
        )
        session = SimulationSession(
            session_id=session_id,
            sim_config=sim_cfg,
            runner_config=runner_cfg,
            auto_start=auto_start,
            db_path=self.db_path,
        )
        try:
            await session.wait_ready(timeout=30.0)
        except Exception:
            await session.close()
            raise
        self._sessions[session_id] = session
        return session

    async def checkpoint_session(self, session_id: str, reason: str = "manual") -> dict[str, Any]:
        session = self.get_session(session_id)
        return await session.send_command("checkpoint", extra={"reason": reason})

    def list_checkpoints(self, session_id: str) -> list[dict[str, Any]]:
        if self.store is None:
            raise RuntimeError("SQLite persistence is not enabled on this SessionManager.")
        return [c.to_dict() for c in self.store.list_checkpoints(session_id)]

    async def restore_session(
        self,
        session_id: str,
        *,
        checkpoint_id: int | None = None,
        auto_start: bool = False,
    ) -> SimulationSession:
        """Restore a persisted session from a SQLite checkpoint into a fresh isolated worker process."""
        if self.store is None or self.db_path is None:
            raise RuntimeError("SQLite persistence is not enabled on this SessionManager.")

        meta = self.store.get_session_meta(session_id)
        if meta is None:
            raise KeyError(session_id)

        # Verify checkpoint exists before tearing down any existing active session
        checkpoints = self.store.list_checkpoints(session_id)
        if not checkpoints:
            raise KeyError(f"No checkpoints found for session '{session_id}'")
        if checkpoint_id is not None and not any(c.checkpoint_id == checkpoint_id for c in checkpoints):
            raise KeyError(f"Checkpoint {checkpoint_id} not found for session '{session_id}'")

        existing = self._sessions.pop(session_id, None)
        if existing is not None:
            await existing.close()

        cfg = meta.config
        mw = clamp_map_dim(int(cfg.get("map_width", 60)))
        mh = clamp_map_dim(int(cfg.get("map_height", 60)))
        sim_cfg = SimulationConfig(
            seed=int(cfg.get("seed", meta.seed)),
            years=int(cfg.get("years", 10_000)),
            snapshot_interval=int(cfg.get("snapshot_interval", 10)),
            map_width=mw,
            map_height=mh,
            geography_profile=str(cfg.get("geography_profile", "BALANCED")).upper(),
            max_active_settlements=int(cfg.get("max_active_settlements", recommended_max_settlements(mw, mh))),
        )
        runner_cfg = RunnerConfig(
            target_ticks_per_sec=float(cfg.get("target_ticks_per_sec", 20.0)),
            capture_snapshot=True,
            full_snapshot_interval=int(cfg.get("full_snapshot_interval", 10)),
            buffer_size=int(cfg.get("buffer_size", 512)),
            checkpoint_interval=int(cfg.get("checkpoint_interval", 100)),
            max_checkpoints=int(cfg.get("max_checkpoints", 3)),
        )

        session = SimulationSession(
            session_id=session_id,
            sim_config=sim_cfg,
            runner_config=runner_cfg,
            auto_start=auto_start,
            db_path=self.db_path,
            restore_from_checkpoint=True,
            restore_checkpoint_id=checkpoint_id,
        )
        try:
            await session.wait_ready(timeout=30.0)
        except Exception:
            await session.close()
            raise
        self._sessions[session_id] = session
        return session

    def ensure_store(self) -> SessionStore:
        """Return active SessionStore, lazily creating output/live_sessions.db if none was configured."""
        if self.store is None:
            default_db = Path("output") / "live_sessions.db"
            default_db.parent.mkdir(parents=True, exist_ok=True)
            self.db_path = str(default_db)
            self.store = SessionStore(default_db)
        return self.store

    async def start_from_generated_world(
        self,
        world_id: str,
        *,
        target_ticks_per_sec: float = 20.0,
        full_snapshot_interval: int = 10,
        buffer_size: int = 512,
        checkpoint_interval: int = 100,
        max_checkpoints: int = 3,
        auto_start: bool = True,
    ) -> SimulationSession:
        """Launch a Live Simulation session initialized from a validated saved generated world (Step 12.5)."""
        store = self.ensure_store()
        saved = store.get_generated_world(world_id, include_blob=True)
        if saved is None:
            raise KeyError(f"Generated world '{world_id}' not found")
        if not saved.get("validation", {}).get("valid", False):
            raise ValueError(f"Generated world '{world_id}' did not pass Quality Control validation")

        cfg = saved["config"]
        session_id = uuid.uuid4().hex[:12]
        session_cfg = {
            "seed": int(saved["seed"]),
            "years": int(cfg.get("years", 10_000)),
            "snapshot_interval": int(cfg.get("snapshot_interval", 10)),
            "target_ticks_per_sec": target_ticks_per_sec,
            "full_snapshot_interval": full_snapshot_interval,
            "buffer_size": buffer_size,
            "checkpoint_interval": checkpoint_interval,
            "max_checkpoints": max_checkpoints,
            "generated_world_id": world_id,
        }
        ckpt_id = store.seed_session_from_blob(
            session_id=session_id,
            seed=int(saved["seed"]),
            config_dict=session_cfg,
            state_blob=saved["state_blob"],
        )
        return await self.restore_session(
            session_id,
            checkpoint_id=ckpt_id,
            auto_start=auto_start,
        )

    def get_session(self, session_id: str) -> SimulationSession:
        if session_id not in self._sessions:
            raise KeyError(session_id)
        return self._sessions[session_id]

    def list_sessions(self) -> list[dict[str, Any]]:
        return [
            {
                "session_id": s.session_id,
                "worker_pid": s.worker_pid,
                "subscribers": s.subscriber_count,
                "status": dict(s.status),
            }
            for s in self._sessions.values()
        ]

    async def delete_session(self, session_id: str, *, purge_store: bool = False) -> None:
        session = self._sessions.pop(session_id, None)
        if session is not None:
            await session.close()
        elif not purge_store:
            raise KeyError(session_id)
        if purge_store and self.store is not None:
            self.store.delete_session(session_id)

    async def export_session(self, session_id: str, fmt: str, out_path: str) -> dict[str, Any]:
        session = self.get_session(session_id)
        return await session.send_command(
            "export",
            extra={"format": fmt, "out_path": out_path},
            timeout=60.0,
        )

    async def set_session_cadence(self, session_id: str, target_ticks_per_sec: float) -> dict[str, Any]:
        session = self.get_session(session_id)
        return await session.send_command(
            "set_cadence",
            extra={"target_ticks_per_sec": float(target_ticks_per_sec)},
            timeout=5.0,
        )

    async def get_session_history(
        self,
        session_id: str,
        *,
        since_event_id: int = 0,
        include_snapshots: bool = True,
    ) -> dict[str, Any]:
        session = self.get_session(session_id)
        return await session.send_command(
            "history",
            extra={
                "since_event_id": int(since_event_id),
                "include_snapshots": bool(include_snapshots),
            },
            timeout=30.0,
        )

    def get_storage_stats(self) -> dict[str, Any]:
        store = self.ensure_store()
        return store.get_storage_stats(active_session_ids=set(self._sessions.keys()))

    def vacuum_storage(self, *, prune_inactive: bool = False) -> dict[str, Any]:
        store = self.ensure_store()
        return store.vacuum(
            prune_inactive=prune_inactive,
            active_session_ids=set(self._sessions.keys()),
        )

    async def delete_persisted_session(self, session_id: str) -> bool:
        session = self._sessions.pop(session_id, None)
        if session is not None:
            await session.close()
        store = self.ensure_store()
        meta = store.get_session_meta(session_id)
        store.delete_session(session_id)
        return meta is not None or session is not None

    async def shutdown_all(self) -> None:
        sessions = list(self._sessions.values())
        self._sessions.clear()
        for session in sessions:
            await session.close()
