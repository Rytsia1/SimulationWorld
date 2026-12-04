import type { SVGProps } from 'react';

type IconProps = SVGProps<SVGSVGElement>;

export function CompassIcon(props: IconProps) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.7} aria-hidden="true" {...props}>
      <circle cx="12" cy="12" r="9.5" />
      <polygon points="12,5 14.3,12 12,19 9.7,12" fill="currentColor" fillOpacity="0.18" />
      <path d="M12 5L14.3 12L12 19L9.7 12Z" />
      <circle cx="12" cy="12" r="1.2" fill="currentColor" />
    </svg>
  );
}

export function PlayIcon(props: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="currentColor" aria-hidden="true" {...props}>
      <path d="M6.2 4.3a.8.8 0 0 1 1.2-.68l8.8 5.7a.8.8 0 0 1 0 1.36l-8.8 5.7a.8.8 0 0 1-1.2-.68V4.3Z" />
    </svg>
  );
}

export function PauseIcon(props: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="currentColor" aria-hidden="true" {...props}>
      <rect x="5" y="4" width="3.5" height="12" rx="1" />
      <rect x="11.5" y="4" width="3.5" height="12" rx="1" />
    </svg>
  );
}

export function StepNextIcon(props: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="currentColor" aria-hidden="true" {...props}>
      <path d="M4.5 4.8a.75.75 0 0 1 1.15-.63l7.1 4.6a.75.75 0 0 1 0 1.26l-7.1 4.6a.75.75 0 0 1-1.15-.63V4.8Z" />
      <rect x="14" y="4.5" width="2.2" height="11" rx="0.8" />
    </svg>
  );
}

export function StepPrevIcon(props: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="currentColor" aria-hidden="true" {...props}>
      <path d="M15.5 4.8a.75.75 0 0 0-1.15-.63l-7.1 4.6a.75.75 0 0 0 0 1.26l7.1 4.6a.75.75 0 0 0 1.15-.63V4.8Z" />
      <rect x="3.8" y="4.5" width="2.2" height="11" rx="0.8" />
    </svg>
  );
}

export function UploadAtlasIcon(props: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth={1.7} aria-hidden="true" {...props}>
      <path d="M10 13V4.5" strokeLinecap="round" />
      <path d="M6.5 8L10 4.5L13.5 8" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M3.5 13.5V15a1.5 1.5 0 0 0 1.5 1.5h10a1.5 1.5 0 0 0 1.5-1.5v-1.5" strokeLinecap="round" />
    </svg>
  );
}

export function CinemaIcon(props: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth={1.6} aria-hidden="true" {...props}>
      <rect x="2.5" y="4.5" width="15" height="11" rx="1.8" />
      <path d="M6 4.5v11M14 4.5v11" />
    </svg>
  );
}

export function ThemeScrollIcon(props: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth={1.6} aria-hidden="true" {...props}>
      <circle cx="10" cy="10" r="6.5" />
      <path d="M10 3.5A6.5 6.5 0 0 0 10 16.5V3.5Z" fill="currentColor" />
    </svg>
  );
}

export function CloseIcon(props: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth={1.8} aria-hidden="true" {...props}>
      <path d="M5.5 5.5l9 9M14.5 5.5l-9 9" strokeLinecap="round" />
    </svg>
  );
}
