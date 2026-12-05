import type { WsConnectionState } from './wsClient';

/**
 * Explicit 5-state frontend buffer & playback status (7.5):
 * - playing: advancing smoothly at or near the live edge (or static playback)
 * - paused: animation playhead paused (backend engine may still be running)
 * - catching_up: playing through buffered history behind simulationYear
 * - waiting_for_data: playing, clamped at simulationYear awaiting the next backend tick
 * - disconnected: live session WebSocket is disconnected or errored
 */
export type BufferPlaybackStatus =
  | 'playing'
  | 'paused'
  | 'catching_up'
  | 'waiting_for_data'
  | 'disconnected';

export interface BufferStatusMeta {
  label: string;
  dotColor: string;
  description: string;
}

export const BUFFER_STATUS_META: Record<BufferPlaybackStatus, BufferStatusMeta> = {
  playing: {
    label: 'Playing',
    dotColor: '#22c55e',
    description: 'Animation is advancing smoothly.',
  },
  paused: {
    label: 'Paused',
    dotColor: '#94a3b8',
    description: 'Animation playhead is paused; backend simulation state is independent.',
  },
  catching_up: {
    label: 'Catching up',
    dotColor: '#38bdf8',
    description: 'Consuming buffered historical ticks behind the backend simulation year.',
  },
  waiting_for_data: {
    label: 'Waiting for new data',
    dotColor: '#f59e0b',
    description: 'Reached the live edge; holding until the backend emits the next year.',
  },
  disconnected: {
    label: 'Disconnected',
    dotColor: '#ef4444',
    description: 'WebSocket connection to the live simulation backend is offline.',
  },
};

export interface DeriveBufferStatusInput {
  isLiveMode: boolean;
  connectionState?: WsConnectionState;
  playing: boolean;
  displayYear: number;
  simulationYear: number;
  waitingAtLiveEdge: boolean;
}

export function deriveBufferStatus(input: DeriveBufferStatusInput): BufferPlaybackStatus {
  const {
    isLiveMode,
    connectionState,
    playing,
    displayYear,
    simulationYear,
    waitingAtLiveEdge,
  } = input;

  if (isLiveMode && (connectionState === 'disconnected' || connectionState === 'error')) {
    return 'disconnected';
  }
  if (!playing) {
    return 'paused';
  }
  if (isLiveMode) {
    if (waitingAtLiveEdge || displayYear >= simulationYear - 0.001) {
      return 'waiting_for_data';
    }
    if (simulationYear - displayYear >= 1.5) {
      return 'catching_up';
    }
  }
  return 'playing';
}

export interface ThroughputComparison {
  engineActualTps: number;
  engineTargetTps: number;
  selectedAnimationSpeed: number;
  effectiveDisplayRate: number;
  isThroughputLimited: boolean;
  isEnginePaused: boolean;
  summaryLabel: string;
}

export interface ComputeThroughputInput {
  isLiveMode: boolean;
  playing: boolean;
  selectedAnimationSpeed: number;
  effectiveDisplayRate: number;
  engineActualTps: number;
  engineTargetTps: number;
  engineState?: string;
}

/**
 * Measure and compare backend engine throughput vs. frontend animation speed independently (7.6).
 *
 * If the user selects e.g. 20x playback while the backend engine produces 5 ticks/sec,
 * ``isThroughputLimited`` becomes true so the UI clearly explains why playback catches up
 * to the live edge and waits for new backend updates.
 */
export function computeThroughputComparison(
  input: ComputeThroughputInput,
): ThroughputComparison {
  const engineActualTps = Math.max(0, input.engineActualTps);
  const engineTargetTps = Math.max(0, input.engineTargetTps);
  const effectiveDisplayRate = Math.max(0, input.effectiveDisplayRate);
  const isEnginePaused =
    input.engineState === 'PAUSED' ||
    input.engineState === 'IDLE' ||
    input.engineState === 'STOPPED';

  const referenceEngineRate =
    engineActualTps > 0.05 ? engineActualTps : engineTargetTps;

  const isThroughputLimited =
    input.isLiveMode &&
    input.playing &&
    !isEnginePaused &&
    referenceEngineRate > 0 &&
    input.selectedAnimationSpeed > referenceEngineRate * 1.05;

  let summaryLabel = `Engine ${engineActualTps.toFixed(1)} y/s · Anim ${input.selectedAnimationSpeed}×`;
  if (isEnginePaused) {
    summaryLabel = `Engine ${input.engineState ?? 'PAUSED'} · Anim ${input.selectedAnimationSpeed}×`;
  } else if (isThroughputLimited) {
    summaryLabel = `Engine ${engineActualTps.toFixed(1)} y/s < Anim ${input.selectedAnimationSpeed}× (capped at live edge)`;
  }

  return {
    engineActualTps,
    engineTargetTps,
    selectedAnimationSpeed: input.selectedAnimationSpeed,
    effectiveDisplayRate,
    isThroughputLimited,
    isEnginePaused,
    summaryLabel,
  };
}
