"""Dedicated multiprocessing worker isolating CPU-bound SimulationRunner from the API event loop."""

from __future__ import annotations

import multiprocessing as mp
import queue
from typing import Any

from simworld.engine import SimulationConfig
from simworld.persistence import SessionStore
from simworld.runtime import RunnerConfig, SimulationRunner
from simworld.updates import WorldUpdate


def _simulation_worker_main(
    session_id: str,
    sim_config: SimulationConfig,
    runner_config: RunnerConfig,
    auto_start: bool,
    cmd_queue: Any,
    out_queue: Any,
    db_path: str | None = None,
    restore_from_checkpoint: bool = False,
    restore_checkpoint_id: int | None = None,
) -> None:
    """Top-level spawn-safe worker process entrypoint for a single simulation session."""
    runner: SimulationRunner | None = None
    try:
        store = SessionStore(db_path) if db_path else None
        initial_state: dict[str, Any] | None = None
        initial_seq = 0
        if restore_from_checkpoint:
            if store is None:
                raise RuntimeError("Cannot restore checkpoint without db_path configured")
            ckpt_info, initial_state = store.load_checkpoint(
                session_id,
                checkpoint_id=restore_checkpoint_id,
            )
            initial_seq = ckpt_info.seq

        runner = SimulationRunner(
            sim_config=sim_config,
            runner_config=runner_config,
            initial_state=initial_state,
            initial_seq=initial_seq,
            session_store=store,
            session_id=session_id if store is not None else None,
        )
        metadata = runner.get_world_metadata()

        def _on_update(update: WorldUpdate) -> None:
            assert runner is not None
            out_queue.put(
                {
                    "type": "update",
                    "session_id": session_id,
                    "update": update.to_dict(),
                    "status": runner.get_status().to_dict(),
                }
            )

        runner.add_update_listener(_on_update)

        out_queue.put(
            {
                "type": "ready",
                "session_id": session_id,
                "metadata": metadata,
                "status": runner.get_status().to_dict(),
            }
        )

        if auto_start:
            runner.start()
            out_queue.put(
                {
                    "type": "status",
                    "session_id": session_id,
                    "status": runner.get_status().to_dict(),
                }
            )

        while True:
            try:
                cmd = cmd_queue.get(timeout=0.05)
            except queue.Empty:
                continue

            action = cmd.get("cmd")
            req_id = cmd.get("req_id")

            if action == "stop":
                runner.stop()
                if req_id is not None:
                    out_queue.put(
                        {
                            "type": "reply",
                            "req_id": req_id,
                            "ok": True,
                            "status": runner.get_status().to_dict(),
                        }
                    )
                break
            elif action == "start":
                runner.start()
                out_queue.put(
                    {
                        "type": "reply",
                        "req_id": req_id,
                        "ok": True,
                        "status": runner.get_status().to_dict(),
                    }
                )
            elif action == "pause":
                runner.pause()
                out_queue.put(
                    {
                        "type": "reply",
                        "req_id": req_id,
                        "ok": True,
                        "status": runner.get_status().to_dict(),
                    }
                )
            elif action == "resume":
                runner.resume()
                out_queue.put(
                    {
                        "type": "reply",
                        "req_id": req_id,
                        "ok": True,
                        "status": runner.get_status().to_dict(),
                    }
                )
            elif action == "step":
                try:
                    tick = runner.step_once()
                    out_queue.put(
                        {
                            "type": "reply",
                            "req_id": req_id,
                            "ok": True,
                            "year": tick.year,
                            "status": runner.get_status().to_dict(),
                        }
                    )
                except RuntimeError as exc:
                    out_queue.put(
                        {
                            "type": "reply",
                            "req_id": req_id,
                            "ok": False,
                            "code": "CONFLICT",
                            "error": str(exc),
                            "status": runner.get_status().to_dict(),
                        }
                    )
            elif action == "set_cadence":
                try:
                    tps = float(cmd.get("target_ticks_per_sec", 4.0))
                    applied = runner.set_target_ticks_per_sec(tps)
                    out_queue.put(
                        {
                            "type": "reply",
                            "req_id": req_id,
                            "ok": True,
                            "target_ticks_per_sec": applied,
                            "status": runner.get_status().to_dict(),
                        }
                    )
                except ValueError as exc:
                    out_queue.put(
                        {
                            "type": "reply",
                            "req_id": req_id,
                            "ok": False,
                            "code": "BAD_CADENCE",
                            "error": str(exc),
                            "status": runner.get_status().to_dict(),
                        }
                    )
            elif action == "history":
                try:
                    since_ev = int(cmd.get("since_event_id", 0))
                    inc_snaps = bool(cmd.get("include_snapshots", True))
                    out_queue.put(
                        {
                            "type": "reply",
                            "req_id": req_id,
                            "ok": True,
                            "history": runner.get_history(
                                since_event_id=since_ev,
                                include_snapshots=inc_snaps,
                            ),
                            "status": runner.get_status().to_dict(),
                        }
                    )
                except Exception as exc:
                    out_queue.put(
                        {
                            "type": "reply",
                            "req_id": req_id,
                            "ok": False,
                            "code": "HISTORY_FAILED",
                            "error": str(exc),
                            "status": runner.get_status().to_dict(),
                        }
                    )
            elif action == "overview":
                try:
                    out_queue.put(
                        {
                            "type": "reply",
                            "req_id": req_id,
                            "ok": True,
                            "overview": runner.get_overview(),
                            "status": runner.get_status().to_dict(),
                        }
                    )
                except Exception as exc:  # keep the worker alive; the client just keeps its last data
                    out_queue.put(
                        {
                            "type": "reply",
                            "req_id": req_id,
                            "ok": False,
                            "code": "OVERVIEW_FAILED",
                            "error": str(exc),
                            "status": runner.get_status().to_dict(),
                        }
                    )
            elif action == "status":
                out_queue.put(
                    {
                        "type": "reply",
                        "req_id": req_id,
                        "ok": True,
                        "status": runner.get_status().to_dict(),
                    }
                )
            elif action == "export":
                fmt = str(cmd.get("format", "json")).lower()
                out_path = str(cmd.get("out_path", ""))
                try:
                    exported = runner.export_dataset(fmt, out_path)
                    out_queue.put(
                        {
                            "type": "reply",
                            "req_id": req_id,
                            "ok": True,
                            "path": exported,
                            "format": fmt,
                            "status": runner.get_status().to_dict(),
                        }
                    )
                except Exception as exc:
                    out_queue.put(
                        {
                            "type": "reply",
                            "req_id": req_id,
                            "ok": False,
                            "code": "EXPORT_FAILED",
                            "error": str(exc),
                            "status": runner.get_status().to_dict(),
                        }
                    )
            elif action == "checkpoint":
                reason = str(cmd.get("reason", "manual"))
                ckpt = runner.save_checkpoint(reason=reason)
                if ckpt is None:
                    out_queue.put(
                        {
                            "type": "reply",
                            "req_id": req_id,
                            "ok": False,
                            "code": "PERSISTENCE_DISABLED",
                            "error": "SQLite persistence is not enabled for this session.",
                            "status": runner.get_status().to_dict(),
                        }
                    )
                else:
                    out_queue.put(
                        {
                            "type": "reply",
                            "req_id": req_id,
                            "ok": True,
                            "checkpoint": ckpt.to_dict(),
                            "status": runner.get_status().to_dict(),
                        }
                    )
            else:
                out_queue.put(
                    {
                        "type": "reply",
                        "req_id": req_id,
                        "ok": False,
                        "code": "BAD_COMMAND",
                        "error": f"Unknown worker command: {action!r}",
                    }
                )
    except Exception as exc:  # pragma: no cover - defensive worker crash reporting
        out_queue.put(
            {
                "type": "error",
                "session_id": session_id,
                "code": "WORKER_ERROR",
                "message": str(exc),
            }
        )
    finally:
        if runner is not None:
            runner.stop()


class WorkerHandle:
    """Process handle managing IPC queues and lifecycle for a single simulation worker process."""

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
        ctx = mp.get_context("spawn")
        self.session_id = session_id
        self.cmd_queue: Any = ctx.Queue()
        self.out_queue: Any = ctx.Queue()
        self._process = ctx.Process(
            target=_simulation_worker_main,
            args=(
                session_id,
                sim_config,
                runner_config,
                auto_start,
                self.cmd_queue,
                self.out_queue,
                db_path,
                restore_from_checkpoint,
                restore_checkpoint_id,
            ),
            name=f"SimWorldWorker-{session_id}",
            daemon=True,
        )
        self._process.start()

    @property
    def pid(self) -> int | None:
        return self._process.pid

    def is_alive(self) -> bool:
        return self._process.is_alive()

    def send(self, payload: dict[str, Any]) -> None:
        self.cmd_queue.put(payload)

    def drain_nowait(self, max_items: int = 128) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for _ in range(max_items):
            try:
                items.append(self.out_queue.get_nowait())
            except queue.Empty:
                break
        return items

    def shutdown(self, timeout: float = 3.0) -> None:
        if self._process.is_alive():
            try:
                self.cmd_queue.put({"cmd": "stop"})
            except Exception:
                pass
            self._process.join(timeout=timeout)
            if self._process.is_alive():
                self._process.terminate()
                self._process.join(timeout=1.0)
        for q in (self.cmd_queue, self.out_queue):
            try:
                q.close()
                q.join_thread()
            except Exception:
                pass
