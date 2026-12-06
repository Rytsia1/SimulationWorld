import { useCallback, useEffect, useRef, useState } from 'react';
import {
  PLAYBACK_SPEEDS,
  type PlaybackSpeed,
} from '../components/TimelineScrubber';
import {
  deriveBufferStatus,
  type BufferPlaybackStatus,
} from '../live/animationState';
import type { WsConnectionState } from '../live/wsClient';

export interface AnimationControllerOptions {
  /** Maximum available year (``simulationYear`` in Live Mode, ``dataset.metadata.years`` in Static Mode). */
  maxYear: number;
  /** True when attached to a live streaming backend session. */
  isLiveMode: boolean;
  /** Current WebSocket connection state when in Live Mode. */
  connectionState?: WsConnectionState;
  initialYear?: number;
  initialSpeed?: PlaybackSpeed;
}

export interface AnimationController {
  displayYear: number;
  speed: PlaybackSpeed;
  playing: boolean;
  followLive: boolean;
  isAtLiveEdge: boolean;
  waitingAtLiveEdge: boolean;
  lagYears: number;
  bufferStatus: BufferPlaybackStatus;
  /** Actual measured frontend display progression rate (years/sec), independent of backend tps. */
  effectiveDisplayRate: number;
  setSpeed: (speed: PlaybackSpeed) => void;
  cycleSpeed: () => void;
  togglePlay: () => void;
  play: () => void;
  pause: () => void;
  seekTo: (year: number) => void;
  jumpToLive: () => void;
  resetToYear: (year: number, autoPlay?: boolean, stickyLive?: boolean) => void;
}

/**
 * Decoupled frontend animation controller (6.4 & Phase 7).
 *
 * - Controls ``displayYear`` at ``1x | 2x | 4x | 8x | 16x | 20x`` without ever touching backend cadence.
 * - Strictly clamps ``displayYear <= maxYear`` (``simulationYear``).
 * - Supports ``followLive`` (sticky live-edge tracking) vs. manual scrubbing + gradual ``catching_up``.
 * - Measures ``effectiveDisplayRate`` (years/sec) independently of backend engine throughput.
 */
export function useAnimationController({
  maxYear,
  isLiveMode,
  connectionState,
  initialYear = 180,
  initialSpeed = 4,
}: AnimationControllerOptions): AnimationController {
  const safeMaxYear = Math.max(1, maxYear);
  const [displayYear, setDisplayYear] = useState<number>(() =>
    Math.max(1, Math.min(safeMaxYear, initialYear)),
  );
  const [speed, setSpeed] = useState<PlaybackSpeed>(initialSpeed);
  const [playing, setPlaying] = useState<boolean>(false);
  const [followLive, setFollowLive] = useState<boolean>(false);
  const [effectiveDisplayRate, setEffectiveDisplayRate] = useState<number>(0);

  const speedRef = useRef<PlaybackSpeed>(speed);
  speedRef.current = speed;
  const maxYearRef = useRef<number>(safeMaxYear);
  maxYearRef.current = safeMaxYear;
  const isLiveRef = useRef<boolean>(isLiveMode);
  isLiveRef.current = isLiveMode;
  const followLiveRef = useRef<boolean>(followLive);
  followLiveRef.current = followLive;

  // Clamp displayYear if maxYear shrinks (e.g. switching datasets or starting a new session)
  useEffect(() => {
    setDisplayYear((prev) => {
      if (prev > safeMaxYear) return safeMaxYear;
      if (prev < 1) return 1;
      return prev;
    });
  }, [safeMaxYear]);

  // Reset followLive when exiting live mode
  useEffect(() => {
    if (!isLiveMode) {
      setFollowLive(false);
    }
  }, [isLiveMode]);

  useEffect(() => {
    if (!playing) {
      setEffectiveDisplayRate(0);
      return;
    }

    let rafId = 0;
    let lastTs = performance.now();
    let windowStartTs = lastTs;
    let windowYearDelta = 0;

    const step = (now: number) => {
      const dt = Math.min(0.1, (now - lastTs) / 1000);
      lastTs = now;

      setDisplayYear((prev) => {
        const ceiling = maxYearRef.current;
        if (prev >= ceiling) {
          if (!isLiveRef.current) {
            setPlaying(false);
          } else if (!followLiveRef.current) {
            setFollowLive(true);
          }
          return ceiling;
        }
        const gap = ceiling - prev;
        let rate: number = speedRef.current;
        if (isLiveRef.current && followLiveRef.current) {
          if (gap > 8) rate = speedRef.current * 1.5;
          else if (gap > 1.2) rate = speedRef.current * 1.15;
        }
        const next = prev + dt * rate;
        if (next >= ceiling) {
          windowYearDelta += Math.max(0, ceiling - prev);
          if (!isLiveRef.current) {
            setPlaying(false);
          } else if (!followLiveRef.current) {
            setFollowLive(true);
          }
          return ceiling;
        }
        windowYearDelta += Math.max(0, next - prev);
        return next;
      });

      const windowElapsedSec = (now - windowStartTs) / 1000;
      if (windowElapsedSec >= 0.5) {
        setEffectiveDisplayRate(Number((windowYearDelta / windowElapsedSec).toFixed(1)));
        windowStartTs = now;
        windowYearDelta = 0;
      }

      rafId = requestAnimationFrame(step);
    };

    rafId = requestAnimationFrame(step);
    return () => cancelAnimationFrame(rafId);
  }, [playing]);

  const seekTo = useCallback((year: number) => {
    const clamped = Math.max(1, Math.min(maxYearRef.current, year));
    setDisplayYear(clamped);
    // Reviewing older history disengages sticky followLive
    if (clamped < maxYearRef.current - 0.5) {
      setFollowLive(false);
    }
  }, []);

  const jumpToLive = useCallback(() => {
    setDisplayYear(maxYearRef.current);
    setPlaying(true);
    setFollowLive(true);
  }, []);

  const play = useCallback(() => setPlaying(true), []);

  const pause = useCallback(() => {
    setPlaying(false);
    setFollowLive(false);
  }, []);

  const togglePlay = useCallback(() => {
    setPlaying((p) => {
      if (p) {
        setFollowLive(false);
        return false;
      }
      if (!isLiveRef.current) {
        setDisplayYear((cur) => (cur >= maxYearRef.current - 0.5 ? 1 : cur));
      }
      return true;
    });
  }, []);

  const cycleSpeed = useCallback(() => {
    setSpeed((s) => {
      const idx = PLAYBACK_SPEEDS.indexOf(s);
      return PLAYBACK_SPEEDS[(idx + 1) % PLAYBACK_SPEEDS.length];
    });
  }, []);

  const resetToYear = useCallback((year: number, autoPlay = false, stickyLive = false) => {
    setDisplayYear(Math.max(1, year));
    setPlaying(autoPlay);
    setFollowLive(stickyLive || (autoPlay && isLiveRef.current));
    setEffectiveDisplayRate(0);
  }, []);

  const lagYears = Math.max(0, safeMaxYear - displayYear);
  const isAtLiveEdge = isLiveMode && displayYear >= safeMaxYear - 0.5;
  const waitingAtLiveEdge = isLiveMode && playing && displayYear >= safeMaxYear - 0.001;
  const bufferStatus = deriveBufferStatus({
    isLiveMode,
    connectionState,
    playing,
    displayYear,
    simulationYear: safeMaxYear,
    waitingAtLiveEdge,
  });

  return {
    displayYear,
    speed,
    playing,
    followLive,
    isAtLiveEdge,
    waitingAtLiveEdge,
    lagYears,
    bufferStatus,
    effectiveDisplayRate,
    setSpeed,
    cycleSpeed,
    togglePlay,
    play,
    pause,
    seekTo,
    jumpToLive,
    resetToYear,
  };
}
