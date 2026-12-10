"""FastAPI + WebSocket live backend API connecting SessionManager, WorkerProcesses, and Frontend."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import inspect
import os
import tempfile
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Response, WebSocket, WebSocketDisconnect, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from simworld.sessions import SessionManager


_WS_CATCHUP_BATCH_SIZE = 25
_WS_LIVE_BATCH_MAX = 10


class CreateSimulationRequest(BaseModel):
    """Parameters for creating a new isolated live simulation session.

    Note: Animation speed is intentionally NOT a backend parameter; it is controlled
    strictly by the frontend over buffered updates.
    """

    seed: int = Field(default=42)
    years: int = Field(default=10_000, ge=1, le=100_000)
    snapshot_interval: int = Field(default=10, ge=1, le=1000)
    map_width: int = Field(default=60, ge=48, le=240)
    map_height: int = Field(default=60, ge=48, le=240)
    geography_profile: str = Field(default="BALANCED")
    max_active_settlements: int | None = Field(default=None, ge=10, le=80)
    target_ticks_per_sec: float = Field(default=20.0, gt=0.0, le=1000.0)
    full_snapshot_interval: int = Field(default=10, ge=1, le=1000)
    buffer_size: int = Field(default=512, ge=1, le=10_000)
    checkpoint_interval: int = Field(default=100, ge=0, le=10_000)
    max_checkpoints: int = Field(default=3, ge=1, le=200)
    auto_start: bool = Field(default=True)


class RestoreSimulationRequest(BaseModel):
    checkpoint_id: int | None = Field(default=None)
    auto_start: bool = Field(default=False)


class WorldGenRequest(BaseModel):
    """Eight-parameter request payload for Phase 12 World Generation Interface."""

    name: str | None = Field(default=None)
    world_seed: int = Field(default=42)
    world_size: str = Field(default="STANDARD")
    custom_width: int | None = Field(default=None, ge=48, le=240)
    custom_height: int | None = Field(default=None, ge=48, le=240)
    geography_profile: str = Field(default="BALANCED")
    civilization_density: float = Field(default=1.0, ge=0.5, le=2.0)
    population_density: float = Field(default=1.0, ge=0.5, le=2.0)
    magical_prevalence: float = Field(default=1.0, ge=0.25, le=2.0)
    ancient_civ_density: float = Field(default=1.0, ge=0.25, le=1.5)
    cultural_diversity: float = Field(default=1.0, ge=0.5, le=2.0)
    years: int = Field(default=10_000, ge=1, le=100_000)
    snapshot_interval: int = Field(default=10, ge=1, le=1000)


class SetCadenceRequest(BaseModel):
    target_ticks_per_sec: float = Field(gt=0.0, le=1000.0)


class VacuumStorageRequest(BaseModel):
    prune_inactive: bool = Field(default=False)


class StartGeneratedWorldRequest(BaseModel):
    target_ticks_per_sec: float = Field(default=20.0, gt=0.0, le=1000.0)
    auto_start: bool = Field(default=True)


def create_app(db_path: str | Path | None = None) -> FastAPI:
    """Create and configure the SimWorld live FastAPI + WebSocket application."""
    effective_db = db_path if db_path is not None else os.environ.get("SIMWORLD_DB_PATH")
    manager = SessionManager(db_path=effective_db)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            yield
        finally:
            await manager.shutdown_all()

    fastapi_kwargs: dict[str, Any] = {
        "title": "SimWorld Live Simulation API",
        "version": "0.1.0",
        "lifespan": lifespan,
    }
    if "telemetry" in inspect.signature(FastAPI.__init__).parameters:
        fastapi_kwargs["telemetry"] = {
            "tracing": False,
            "metrics": False,
            "logs": False,
            "operation_spans": False,
        }

    app = FastAPI(**fastapi_kwargs)
    app.state.session_manager = manager

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ------------------------------------------------------------------
    # REST Endpoints (4.3)
    # ------------------------------------------------------------------
    @app.get("/simulations")
    async def list_simulations() -> dict[str, Any]:
        return {"simulations": manager.list_sessions()}

    @app.post("/simulations", status_code=status.HTTP_201_CREATED)
    async def create_simulation(req: CreateSimulationRequest) -> dict[str, Any]:
        try:
            session = await manager.create_session(
                seed=req.seed,
                years=req.years,
                snapshot_interval=req.snapshot_interval,
                map_width=req.map_width,
                map_height=req.map_height,
                geography_profile=req.geography_profile,
                max_active_settlements=req.max_active_settlements,
                target_ticks_per_sec=req.target_ticks_per_sec,
                full_snapshot_interval=req.full_snapshot_interval,
                buffer_size=req.buffer_size,
                checkpoint_interval=req.checkpoint_interval,
                max_checkpoints=req.max_checkpoints,
                auto_start=req.auto_start,
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Failed to start simulation worker: {exc}") from exc
        return session.summary_dict()

    @app.get("/simulations/{session_id}")
    async def get_simulation(session_id: str) -> dict[str, Any]:
        try:
            session = manager.get_session(session_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Simulation session '{session_id}' not found") from exc

        if session.worker.is_alive():
            try:
                await session.send_command("status", timeout=5.0)
            except Exception:
                pass
        return session.summary_dict()

    @app.get("/simulations/{session_id}/overview")
    async def get_overview(session_id: str) -> dict[str, Any]:
        try:
            session = manager.get_session(session_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Simulation session '{session_id}' not found") from exc
        try:
            reply = await session.send_command("overview", timeout=30.0)
        except asyncio.TimeoutError as exc:
            raise HTTPException(status_code=504, detail="Overview timed out") from exc
        if not reply.get("ok"):
            raise HTTPException(status_code=500, detail=reply.get("error", "Overview failed"))
        return {
            "session_id": session_id,
            "year": reply.get("status", {}).get("simulation_year"),
            "overview": reply["overview"],
        }

    @app.get("/simulations/{session_id}/history")
    async def get_history(
        session_id: str,
        since_event_id: int = Query(default=0, ge=0),
        include_snapshots: bool = Query(default=True),
    ) -> dict[str, Any]:
        try:
            reply = await manager.get_session_history(
                session_id,
                since_event_id=since_event_id,
                include_snapshots=include_snapshots,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Simulation session '{session_id}' not found") from exc
        except asyncio.TimeoutError as exc:
            raise HTTPException(status_code=504, detail="History fetch timed out") from exc
        if not reply.get("ok"):
            raise HTTPException(status_code=500, detail=reply.get("error", "History fetch failed"))
        return {
            "session_id": session_id,
            **reply["history"],
        }

    @app.post("/simulations/{session_id}/cadence")
    async def set_cadence(session_id: str, req: SetCadenceRequest) -> dict[str, Any]:
        try:
            reply = await manager.set_session_cadence(session_id, req.target_ticks_per_sec)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Simulation session '{session_id}' not found") from exc
        if not reply.get("ok"):
            raise HTTPException(status_code=400, detail=reply.get("error", "Invalid cadence"))
        return {
            "session_id": session_id,
            "target_ticks_per_sec": reply.get("target_ticks_per_sec", req.target_ticks_per_sec),
            "status": reply.get("status", {}),
        }

    @app.post("/simulations/{session_id}/pause")
    async def pause_simulation(session_id: str) -> dict[str, Any]:
        try:
            session = manager.get_session(session_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Simulation session '{session_id}' not found") from exc

        reply = await session.send_command("pause")
        return {
            "session_id": session_id,
            "status": reply.get("status", session.status),
        }

    @app.post("/simulations/{session_id}/resume")
    async def resume_simulation(session_id: str) -> dict[str, Any]:
        try:
            session = manager.get_session(session_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Simulation session '{session_id}' not found") from exc

        current_state = session.status.get("state")
        cmd = "resume" if current_state == "PAUSED" else "start"
        reply = await session.send_command(cmd)
        return {
            "session_id": session_id,
            "status": reply.get("status", session.status),
        }

    @app.post("/simulations/{session_id}/step")
    async def step_simulation(session_id: str) -> dict[str, Any]:
        try:
            session = manager.get_session(session_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Simulation session '{session_id}' not found") from exc

        reply = await session.send_command("step")
        if not reply.get("ok", False):
            code = reply.get("code")
            http_status = 409 if code == "CONFLICT" else 400
            raise HTTPException(status_code=http_status, detail=reply.get("error", "Step failed"))
        return {
            "session_id": session_id,
            "year": reply.get("year"),
            "status": reply.get("status", session.status),
        }

    @app.delete("/simulations/{session_id}")
    async def delete_simulation(
        session_id: str,
        purge: bool = Query(default=False),
    ) -> dict[str, Any]:
        try:
            await manager.delete_session(session_id, purge_store=purge)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Simulation session '{session_id}' not found") from exc
        return {"session_id": session_id, "deleted": True, "purged": purge}

    @app.get("/simulations/{session_id}/export")
    async def export_simulation(
        session_id: str,
        format: str = Query(default="json", pattern="^(json|db)$"),
    ) -> Response:
        try:
            session = manager.get_session(session_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Simulation session '{session_id}' not found") from exc

        seed = session.metadata.get("seed", session.status.get("seed", 0))
        year = session.status.get("simulation_year", 0)
        ext = "db" if format == "db" else "json"
        filename = f"simworld_{session_id}_seed{seed}_{year}y.{ext}"
        media_type = "application/x-sqlite3" if format == "db" else "application/json"

        with tempfile.TemporaryDirectory() as tmp_dir:
            out_path = Path(tmp_dir) / filename
            try:
                reply = await manager.export_session(session_id, format, str(out_path))
            except asyncio.TimeoutError as exc:
                raise HTTPException(status_code=504, detail="Export timed out") from exc
            if not reply.get("ok"):
                raise HTTPException(status_code=500, detail=reply.get("error", "Export failed"))
            payload = out_path.read_bytes()

        return Response(
            content=payload,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    # ------------------------------------------------------------------
    # Storage Telemetry, Cleanup & VACUUM Endpoints
    # ------------------------------------------------------------------
    @app.get("/storage/stats")
    async def get_storage_stats() -> dict[str, Any]:
        return manager.get_storage_stats()

    @app.post("/storage/vacuum")
    async def vacuum_storage(req: VacuumStorageRequest | None = None) -> dict[str, Any]:
        body = req or VacuumStorageRequest()
        return manager.vacuum_storage(prune_inactive=body.prune_inactive)

    @app.delete("/storage/sessions/{session_id}")
    async def delete_persisted_session(session_id: str) -> dict[str, Any]:
        removed = await manager.delete_persisted_session(session_id)
        if not removed:
            raise HTTPException(status_code=404, detail=f"Persisted session '{session_id}' not found")
        return {"session_id": session_id, "deleted": True}

    # ------------------------------------------------------------------
    # Persistence & Checkpoint Endpoints (5.3, 5.4, 5.5)
    # ------------------------------------------------------------------
    @app.post("/simulations/{session_id}/checkpoint")
    async def checkpoint_simulation(session_id: str) -> dict[str, Any]:
        try:
            reply = await manager.checkpoint_session(session_id, reason="manual")
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=f"Simulation session '{session_id}' not found") from exc
        if not reply.get("ok", False):
            raise HTTPException(status_code=400, detail=reply.get("error", "Checkpoint failed"))
        return {
            "session_id": session_id,
            "checkpoint": reply["checkpoint"],
            "status": reply.get("status", {}),
        }

    @app.get("/simulations/{session_id}/checkpoints")
    async def list_simulation_checkpoints(session_id: str) -> dict[str, Any]:
        try:
            checkpoints = manager.list_checkpoints(session_id)
        except RuntimeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"session_id": session_id, "checkpoints": checkpoints}

    @app.post("/simulations/{session_id}/restore")
    async def restore_simulation(
        session_id: str,
        req: RestoreSimulationRequest | None = None,
    ) -> dict[str, Any]:
        body = req or RestoreSimulationRequest()
        try:
            session = await manager.restore_session(
                session_id,
                checkpoint_id=body.checkpoint_id,
                auto_start=body.auto_start,
            )
        except RuntimeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return session.summary_dict()

    # ------------------------------------------------------------------
    # Phase 12: World Generation Interface & Quality Control Endpoints
    # ------------------------------------------------------------------
    @app.post("/worlds/preview")
    async def preview_world(req: WorldGenRequest) -> dict[str, Any]:
        from simworld.config import WorldGenerationConfig
        from simworld.world_creator import generate_preview_and_validate

        try:
            gcfg = WorldGenerationConfig.from_dict(req.model_dump())
            _, preview, report = generate_preview_and_validate(gcfg)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"World preview failed: {exc}") from exc
        return {"preview": preview, "validation": report.to_dict()}

    @app.post("/worlds/validate")
    async def validate_world_endpoint(req: WorldGenRequest) -> dict[str, Any]:
        from simworld.config import WorldGenerationConfig
        from simworld.world_creator import generate_preview_and_validate

        try:
            gcfg = WorldGenerationConfig.from_dict(req.model_dump())
            _, _, report = generate_preview_and_validate(gcfg)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"World validation failed: {exc}") from exc
        return report.to_dict()

    @app.post("/worlds/save", status_code=status.HTTP_201_CREATED)
    async def save_world_endpoint(req: WorldGenRequest) -> dict[str, Any]:
        from simworld.config import WorldGenerationConfig
        from simworld.world_creator import build_configured_engine, save_validated_world

        try:
            gcfg = WorldGenerationConfig.from_dict(req.model_dump())
            engine = build_configured_engine(gcfg)
            store = manager.ensure_store()
            saved = save_validated_world(store, engine, gcfg, name=req.name)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Failed to save generated world: {exc}") from exc
        return saved

    @app.get("/worlds")
    async def list_saved_worlds() -> dict[str, Any]:
        store = manager.ensure_store()
        return {"worlds": store.list_generated_worlds()}

    @app.get("/worlds/{world_id}")
    async def get_saved_world(world_id: str) -> dict[str, Any]:
        store = manager.ensure_store()
        rec = store.get_generated_world(world_id, include_blob=False)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Generated world '{world_id}' not found")
        return rec

    @app.post("/worlds/{world_id}/start", status_code=status.HTTP_201_CREATED)
    async def start_saved_world(
        world_id: str,
        req: StartGeneratedWorldRequest | None = None,
    ) -> dict[str, Any]:
        body = req or StartGeneratedWorldRequest()
        try:
            session = await manager.start_from_generated_world(
                world_id,
                target_ticks_per_sec=body.target_ticks_per_sec,
                auto_start=body.auto_start,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Failed to launch live world: {exc}") from exc
        return session.summary_dict()

    # ------------------------------------------------------------------
    # WebSocket Streaming & Reconnect Endpoint (4.4 & 4.5)
    # ------------------------------------------------------------------
    @app.websocket("/ws/simulations/{session_id}")
    async def simulation_websocket(
        websocket: WebSocket,
        session_id: str,
        last_seq: int = Query(default=0, ge=0),
    ) -> None:
        await websocket.accept()
        try:
            session = manager.get_session(session_id)
        except KeyError:
            await websocket.send_json(
                {
                    "type": "error",
                    "session_id": session_id,
                    "code": "SESSION_NOT_FOUND",
                    "message": f"Simulation session '{session_id}' does not exist.",
                }
            )
            await websocket.close(code=4404)
            return

        sub_queue, init_payload, catchup_updates, resync_required = session.subscribe(
            last_seq=last_seq
        )
        recv_task: asyncio.Task[dict[str, Any]] | None = None
        try:
            await websocket.send_json(init_payload)

            last_sent_seq = last_seq
            if resync_required:
                await websocket.send_json(
                    {
                        "type": "resync",
                        "session_id": session_id,
                        "reason": "out_of_window",
                        "latest_seq": session.update_buffer.latest_seq,
                    }
                )

            # 8.3: Send catch-up updates in sequence-preserving batches (max 25/frame)
            if len(catchup_updates) == 1:
                u = catchup_updates[0]
                await websocket.send_json(
                    {
                        "type": "update",
                        "session_id": session_id,
                        "update": u.to_dict(),
                        "status": dict(session.status),
                    }
                )
                last_sent_seq = max(last_sent_seq, u.seq)
            elif len(catchup_updates) > 1:
                for idx in range(0, len(catchup_updates), _WS_CATCHUP_BATCH_SIZE):
                    chunk = catchup_updates[idx : idx + _WS_CATCHUP_BATCH_SIZE]
                    await websocket.send_json(
                        {
                            "type": "update_batch",
                            "session_id": session_id,
                            "updates": [u.to_dict() for u in chunk],
                            "status": dict(session.status),
                        }
                    )
                    last_sent_seq = max(last_sent_seq, chunk[-1].seq)

            recv_task = asyncio.create_task(websocket.receive())
            while True:
                get_task = asyncio.create_task(sub_queue.get())
                done, _ = await asyncio.wait(
                    {get_task, recv_task},
                    return_when=asyncio.FIRST_COMPLETED,
                )

                if recv_task in done:
                    get_task.cancel()
                    try:
                        await get_task
                    except asyncio.CancelledError:
                        pass
                    client_msg = recv_task.result()
                    if client_msg.get("type") == "websocket.disconnect":
                        break
                    # Ignore client pings/messages and keep listening for disconnect
                    recv_task = asyncio.create_task(websocket.receive())
                    continue

                msg = get_task.result()
                if msg.get("type") == "update":
                    batch: list[dict[str, Any]] = []
                    latest_status = msg.get("status", dict(session.status))
                    deferred: list[dict[str, Any]] = []

                    first_seq = int(msg["update"]["seq"])
                    if first_seq > last_sent_seq:
                        batch.append(msg["update"])
                        last_sent_seq = first_seq

                    # Coalesce any immediately queued updates without adding artificial latency
                    while len(batch) < _WS_LIVE_BATCH_MAX:
                        try:
                            nxt = sub_queue.get_nowait()
                        except asyncio.QueueEmpty:
                            break
                        if nxt.get("type") == "update":
                            nxt_seq = int(nxt["update"]["seq"])
                            if nxt_seq > last_sent_seq:
                                batch.append(nxt["update"])
                                last_sent_seq = nxt_seq
                            latest_status = nxt.get("status", latest_status)
                        else:
                            deferred.append(nxt)
                            break

                    if len(batch) == 1:
                        await websocket.send_json(
                            {
                                "type": "update",
                                "session_id": session_id,
                                "update": batch[0],
                                "status": latest_status,
                            }
                        )
                    elif len(batch) > 1:
                        await websocket.send_json(
                            {
                                "type": "update_batch",
                                "session_id": session_id,
                                "updates": batch,
                                "status": latest_status,
                            }
                        )

                    should_close = False
                    for dmsg in deferred:
                        await websocket.send_json(dmsg)
                        if dmsg.get("type") == "error" and dmsg.get("code") == "SESSION_CLOSED":
                            await websocket.close(code=1001)
                            should_close = True
                            break
                    if should_close:
                        break
                    continue

                await websocket.send_json(msg)

                if msg.get("type") == "error" and msg.get("code") == "SESSION_CLOSED":
                    await websocket.close(code=1001)
                    break
        except WebSocketDisconnect:
            pass
        finally:
            if recv_task is not None and not recv_task.done():
                recv_task.cancel()
                try:
                    await recv_task
                except (asyncio.CancelledError, WebSocketDisconnect, RuntimeError):
                    pass
            # Unsubscribe only — the simulation worker continues running for reconnects
            session.unsubscribe(sub_queue)

    return app


app = create_app()
