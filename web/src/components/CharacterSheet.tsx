import { useEffect, useMemo, useRef } from 'react';
import { ABILITIES, ABILITY_NAMES, SKILLS, modifier, saveBonus, signed, skillBonus } from '../data/dnd';
import type { HistoryEvent, NotableInfo } from '../data/types';
import { CloseIcon } from './Icons';
import { PixelIcon, PixelPortrait, type BadgeId } from './PixelPortrait';

/** Pixel badge shown in each notable-flag chip. */
const FLAG_BADGE: Record<string, BadgeId> = { Chosen: 'halo', Ascended: 'halo', Lich: 'skull', Dragonbonded: 'dragon' };
/** Pixel badge for an ambition id (active arc title and completed-ambition chips). */
const AMBITION_BADGE: Record<string, BadgeId> = {
  MORTAL_ASCENSION: 'halo',
  RELIC_COLLECTOR: 'relic',
  ARCANE_SUPREMACY: 'relic',
  USURP_POWER: 'dagger',
  SHADOW_MASTERMIND: 'dagger',
  DRAGON_SLAYER: 'dragon',
  DRAGON_FRIEND: 'dragon',
  GRAND_CONQUEROR: 'swords',
};
/** Complexes and deep flaws wear the mask, except the two with an obvious emblem of their own. */
const flawBadge = (id: string): BadgeId => (id === 'MESSIAH_COMPLEX' ? 'halo' : id === 'BLOODLUST' ? 'horns' : 'mask');

interface CharacterSheetProps {
  notable: NotableInfo;
  events: HistoryEvent[];
  currentYear: number;
  onClose: () => void;
  onJumpYear: (year: number) => void;
}

const RULER_LABELS: Array<[string, string]> = [
  ['stewardship', 'Stewardship'],
  ['diplomacy', 'Diplomacy'],
  ['martial', 'Martial'],
  ['intrigue', 'Intrigue'],
  ['learning', 'Learning'],
  ['craft', 'Craft'],
];

function Dot({ on }: { on: boolean }) {
  return (
    <span
      aria-label={on ? 'proficient' : 'not proficient'}
      className="inline-block h-2 w-2 shrink-0 rounded-full border"
      style={{ borderColor: 'var(--accent-gold)', backgroundColor: on ? 'var(--accent-gold)' : 'transparent' }}
    />
  );
}

export function CharacterSheet({ notable: n, events, currentYear, onClose, onJumpYear }: CharacterSheetProps) {
  const closeRef = useRef<HTMLButtonElement>(null);
  useEffect(() => closeRef.current?.focus(), [n.id]);

  const keyEvents = useMemo(() => {
    const byId = new Map(events.map((e) => [e.id, e]));
    return n.eventIds.map((id) => byId.get(id)).filter((e): e is HistoryEvent => e !== undefined);
  }, [events, n.eventIds]);

  const lifespan = n.deathYear !== null ? `${n.birthYear} – ${n.deathYear}${n.deathCause ? ` (${n.deathCause})` : ''}` : `born ${n.birthYear}, still living`;
  const box = { backgroundColor: 'var(--bg-elevated)', borderColor: 'var(--border-subtle)' };

  return (
    <div className="absolute inset-0 z-[60] flex items-start justify-center overflow-y-auto p-4 sm:items-center" role="presentation">
      <div className="absolute inset-0 bg-black/55" onClick={onClose} aria-hidden="true" />
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="sheet-name"
        className="relative my-auto w-full max-w-[760px] rounded-xl border p-5 shadow-2xl"
        style={{ backgroundColor: 'var(--bg-panel)', borderColor: 'var(--border-strong)' }}
      >
        <button
          ref={closeRef}
          type="button"
          onClick={onClose}
          aria-label="Close character sheet"
          className="absolute top-3 right-3 rounded border p-1.5"
          style={box}
        >
          <CloseIcon className="h-4 w-4" />
        </button>

        <header className="flex items-start gap-4 pr-10">
          <PixelPortrait
            race={n.race}
            lich={n.flags.includes('Lich')}
            ascended={n.flags.includes('Ascended') || (n.completedAmbitions ?? []).includes('MORTAL_ASCENSION')}
            affliction={n.afflictionHidden ? null : n.affliction}
            size={96}
          />
          <div className="min-w-0">
            <h2 id="sheet-name" className="font-atlas text-2xl font-bold" style={{ color: 'var(--accent-gold)' }}>
              {n.name}
              {n.epithet && (
                <span className="ml-2 text-base font-normal italic" style={{ color: 'var(--text-secondary)' }}>
                  &ldquo;{n.epithet}&rdquo;
                </span>
              )}
            </h2>
            <p className="mt-0.5 text-sm" style={{ color: 'var(--text-secondary)' }}>
              {n.title}
            </p>
            <p className="mt-1 text-sm font-semibold">
              Level {n.level} {n.cls}
              {n.subclass ? ` · ${n.subclass}` : ''}
            </p>
            <p className="mt-0.5 text-xs" style={{ color: 'var(--text-muted)' }}>
              {n.race} · House {n.house} · {lifespan}
              {n.settlementName ? ` · ${n.settlementName}` : ''}
            </p>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {n.flags.map((f) => (
                <span key={f} className="inline-flex items-center gap-1 rounded border px-1.5 py-px text-[11px] font-semibold" style={{ borderColor: 'var(--accent-violet)', color: 'var(--accent-violet)' }}>
                  {FLAG_BADGE[f] && <PixelIcon name={FLAG_BADGE[f]} />}
                  {f}
                </span>
              ))}
              <span className="rounded border px-1.5 py-px text-[11px]" style={{ borderColor: 'var(--border-strong)', color: 'var(--text-secondary)' }}>
                Renown {Math.round(n.renown)}
              </span>
              <span className="rounded border px-1.5 py-px text-[11px]" style={{ borderColor: 'var(--border-strong)', color: 'var(--text-secondary)' }}>
                Proficiency {signed(n.profBonus)}
              </span>
              {n.personality && (
                <span className="rounded border px-1.5 py-px text-[11px]" style={{ borderColor: 'var(--border-strong)', color: 'var(--text-secondary)' }}>
                  {n.personality}
                </span>
              )}
              {n.planarMark && (
                <span
                  className="inline-flex items-center gap-1 rounded border px-1.5 py-px text-[11px] font-semibold"
                  style={{
                    borderColor: n.planarMark === 'ANGELIC_CHAMPION' ? 'var(--accent-teal)' : 'var(--accent-crimson)',
                    color: n.planarMark === 'ANGELIC_CHAMPION' ? 'var(--accent-teal)' : 'var(--accent-crimson)',
                  }}
                >
                  <PixelIcon name={n.planarMark === 'ANGELIC_CHAMPION' ? 'halo' : 'horns'} />
                  {n.planarMark.replace(/_/g, ' ')}
                  {n.planarPatron ? ` · ${n.planarPatron}` : ''}
                </span>
              )}
              {n.affliction && (
                <span
                  className="inline-flex items-center gap-1 rounded border px-1.5 py-px text-[11px] font-semibold"
                  style={{
                    borderColor: n.affliction === 'VAMPIRE' ? 'var(--accent-crimson)' : 'var(--accent-gold)',
                    color: n.affliction === 'VAMPIRE' ? 'var(--accent-crimson)' : 'var(--accent-gold)',
                  }}
                >
                  <PixelIcon name="moon" />
                  {n.affliction === 'VAMPIRE'
                    ? `${n.afflictionHidden ? 'Secret Vampire' : 'Vampire'}${n.afflictionSire ? ` · Sire: ${n.afflictionSire}` : ''}`
                    : `${n.afflictionVariant ?? 'Lycanthrope'}${n.afflictionSire ? ` · Bitten by ${n.afflictionSire}` : ''}`}
                </span>
              )}
            </div>
          </div>
        </header>

        {(n.ambition || (n.personalityTraits && n.personalityTraits.length > 0) || (n.flaws && n.flaws.length > 0)) && (
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            {/* Ambition Arc Card */}
            <div className="rounded-lg border p-3" style={box}>
              <div className="flex items-center justify-between gap-2">
                <h3 className="font-atlas text-[11px] font-bold tracking-wider" style={{ color: 'var(--accent-gold)' }}>
                  AMBITION ARC
                </h3>
                {n.ambition && (
                  <span
                    className="rounded border px-1.5 py-px text-[10px] font-semibold uppercase"
                    style={{
                      borderColor:
                        n.ambition.status === 'FULFILLED'
                          ? 'var(--accent-teal)'
                          : n.ambition.status === 'FAILED'
                            ? 'var(--accent-crimson)'
                            : 'var(--accent-gold)',
                      color:
                        n.ambition.status === 'FULFILLED'
                          ? 'var(--accent-teal)'
                          : n.ambition.status === 'FAILED'
                            ? 'var(--accent-crimson)'
                            : 'var(--accent-gold)',
                    }}
                  >
                    Stage {Math.max(1, n.ambition.stage)}/3 · {n.ambition.status}
                  </span>
                )}
              </div>
              {n.ambition ? (
                <div className="mt-1.5 space-y-1.5 text-xs">
                  <div className="flex items-center gap-1.5 font-semibold">
                    {AMBITION_BADGE[n.ambition.id] && <PixelIcon name={AMBITION_BADGE[n.ambition.id]} />}
                    {n.ambition.label}
                  </div>
                  <p className="text-[11px]" style={{ color: 'var(--text-secondary)' }}>
                    {n.ambition.stageLabel} — {n.ambition.description}
                  </p>
                  <div>
                    <div className="flex justify-between text-[10px]" style={{ color: 'var(--text-muted)' }}>
                      <span>Arc Progress</span>
                      <span className="tabular-nums">{Math.round(n.ambition.progress)}%</span>
                    </div>
                    <div className="mt-0.5 h-1.5 overflow-hidden rounded-full" style={{ backgroundColor: 'var(--border-subtle)' }}>
                      <div
                        className="h-full rounded-full"
                        style={{
                          width: `${Math.max(4, Math.min(100, n.ambition.progress))}%`,
                          backgroundColor: n.ambition.status === 'FAILED' ? 'var(--accent-crimson)' : 'var(--accent-gold)',
                        }}
                      />
                    </div>
                  </div>
                  {((n.relicsCollected ?? 0) > 0 || (n.dragonsSlain ?? 0) > 0) && (
                    <div className="flex flex-wrap gap-2 text-[10px]" style={{ color: 'var(--text-secondary)' }}>
                      {(n.relicsCollected ?? 0) > 0 && <span>Relics Claimed: <strong>{n.relicsCollected}</strong></span>}
                      {(n.dragonsSlain ?? 0) > 0 && <span>Dragons Slain: <strong>{n.dragonsSlain}</strong></span>}
                    </div>
                  )}
                  {n.completedAmbitions && n.completedAmbitions.length > 0 && (
                    <div className="flex flex-wrap gap-1 pt-0.5">
                      {n.completedAmbitions.map((ca) => (
                        <span
                          key={ca}
                          className="inline-flex items-center gap-1 rounded border px-1.5 py-px text-[10px] font-semibold"
                          style={{ borderColor: 'var(--accent-teal)', color: 'var(--accent-teal)' }}
                        >
                          {AMBITION_BADGE[ca] ? <PixelIcon name={AMBITION_BADGE[ca]} /> : '✓'} {ca}
                        </span>
                      ))}
                    </div>
                  )}
                  {n.ambition.history && n.ambition.history.length > 0 && (
                    <ul className="mt-1 space-y-0.5 border-t pt-1.5 text-[10px]" style={{ borderColor: 'var(--border-subtle)', color: 'var(--text-muted)' }}>
                      {n.ambition.history.slice(-4).map((h, i) => (
                        <li key={i} className="truncate" title={h}>• {h}</li>
                      ))}
                    </ul>
                  )}
                </div>
              ) : (
                <p className="mt-1.5 text-xs" style={{ color: 'var(--text-muted)' }}>
                  No active multi-stage ambition recorded.
                </p>
              )}
            </div>

            {/* Personality Traits, Complexes & Flaws Card */}
            <div className="rounded-lg border p-3" style={box}>
              <h3 className="font-atlas text-[11px] font-bold tracking-wider" style={{ color: 'var(--accent-gold)' }}>
                PERSONALITY TRAITS, COMPLEXES &amp; FLAWS
              </h3>
              {n.personalityTraits && n.personalityTraits.length > 0 && (
                <div className="mt-1.5">
                  <div className="text-[10px] uppercase" style={{ color: 'var(--text-muted)' }}>Traits</div>
                  <div className="mt-1 flex flex-wrap gap-1.5">
                    {n.personalityTraits.map((pt) => {
                      const col =
                        pt.tone === 'VIRTUE'
                          ? 'var(--accent-teal)'
                          : pt.tone === 'VICE'
                            ? 'var(--accent-crimson)'
                            : 'var(--accent-gold)';
                      return (
                        <span
                          key={pt.id}
                          title={pt.description}
                          className="cursor-help rounded border px-1.5 py-0.5 text-[11px] font-semibold"
                          style={{ borderColor: col, color: col }}
                        >
                          {pt.label}
                        </span>
                      );
                    })}
                  </div>
                </div>
              )}
              {n.flaws && n.flaws.length > 0 && (
                <div className="mt-2">
                  <div className="text-[10px] uppercase" style={{ color: 'var(--text-muted)' }}>Complexes &amp; Deep Flaws</div>
                  <div className="mt-1 flex flex-wrap gap-1.5">
                    {n.flaws.map((fl) => {
                      const isComplex = fl.category === 'COMPLEX';
                      const col = isComplex ? 'var(--accent-violet)' : 'var(--accent-crimson)';
                      return (
                        <span
                          key={fl.id}
                          title={fl.description}
                          className="inline-flex cursor-help items-center gap-1 rounded border px-1.5 py-0.5 text-[11px] font-semibold"
                          style={{ borderColor: col, color: col }}
                        >
                          <PixelIcon name={flawBadge(fl.id)} />
                          {fl.label}
                        </span>
                      );
                    })}
                  </div>
                </div>
              )}
              {n.goals && n.goals.length > 0 && (
                <div className="mt-2 border-t pt-1.5" style={{ borderColor: 'var(--border-subtle)' }}>
                  <div className="text-[10px] uppercase" style={{ color: 'var(--text-muted)' }}>Current Goals</div>
                  <ul className="mt-0.5 space-y-0.5 text-[11px]" style={{ color: 'var(--text-secondary)' }}>
                    {n.goals.slice(0, 2).map((g, idx) => (
                      <li key={idx} className="truncate" title={g}>→ {g}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          </div>
        )}

        <div className="mt-4 grid grid-cols-3 gap-2 sm:grid-cols-6" role="list" aria-label="Ability scores">
          {ABILITIES.map((a) => {
            const score = n.abilities[a] ?? 10;
            return (
              <div key={a} role="listitem" className="rounded-lg border px-2 py-2 text-center" style={box} title={ABILITY_NAMES[a]}>
                <div className="font-atlas text-[11px] font-bold tracking-wider" style={{ color: 'var(--text-secondary)' }}>
                  {a}
                </div>
                <div className="text-xl font-bold tabular-nums">{signed(modifier(score))}</div>
                <div className="mx-auto mt-0.5 w-9 rounded-full border text-xs tabular-nums" style={{ borderColor: 'var(--border-strong)' }}>
                  {score}
                </div>
              </div>
            );
          })}
        </div>

        <div className="mt-4 grid gap-3 sm:grid-cols-[200px_1fr]">
          <div className="space-y-3">
            <div className="rounded-lg border p-3" style={box}>
              <h3 className="font-atlas text-[11px] font-bold tracking-wider" style={{ color: 'var(--accent-gold)' }}>
                SAVING THROWS
              </h3>
              <ul className="mt-1.5 space-y-1 text-xs">
                {ABILITIES.map((a) => (
                  <li key={a} className="flex items-center gap-2">
                    <Dot on={n.saves.includes(a)} />
                    <span className="w-8 tabular-nums font-semibold">{signed(saveBonus(n, a))}</span>
                    <span style={{ color: 'var(--text-secondary)' }}>{ABILITY_NAMES[a]}</span>
                  </li>
                ))}
              </ul>
            </div>
            <div className="rounded-lg border p-3" style={box}>
              <h3 className="font-atlas text-[11px] font-bold tracking-wider" style={{ color: 'var(--accent-gold)' }}>
                RULER STATS
              </h3>
              <ul className="mt-1.5 space-y-1.5 text-xs">
                {RULER_LABELS.map(([k, label]) => (
                  <li key={k}>
                    <div className="flex justify-between" style={{ color: 'var(--text-secondary)' }}>
                      <span>{label}</span>
                      <span className="tabular-nums">{n.rulerSkills[k] ?? 0}</span>
                    </div>
                    <div className="h-1 rounded-full" style={{ backgroundColor: 'var(--border-subtle)' }} aria-hidden="true">
                      <div className="h-full rounded-full" style={{ width: `${Math.min(100, n.rulerSkills[k] ?? 0)}%`, backgroundColor: 'var(--accent-teal)' }} />
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          </div>

          <div className="rounded-lg border p-3" style={box}>
            <h3 className="font-atlas text-[11px] font-bold tracking-wider" style={{ color: 'var(--accent-gold)' }}>
              SKILLS
            </h3>
            <ul className="mt-1.5 grid gap-x-4 gap-y-1 text-xs sm:grid-cols-2">
              {SKILLS.map(([skill, ab]) => (
                <li key={skill} className="flex items-center gap-2">
                  <Dot on={n.proficiencies.includes(skill)} />
                  <span className="w-8 tabular-nums font-semibold">{signed(skillBonus(n, skill, ab))}</span>
                  <span className="truncate">{skill}</span>
                  <span className="ml-auto text-[10px]" style={{ color: 'var(--text-muted)' }}>
                    {ab}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </div>

        <div className="mt-4 rounded-lg border p-3" style={box}>
          <h3 className="font-atlas text-[11px] font-bold tracking-wider" style={{ color: 'var(--accent-gold)' }}>
            DEEDS
          </h3>
          {keyEvents.length === 0 ? (
            <p className="mt-1.5 text-xs" style={{ color: 'var(--text-muted)' }}>
              No recorded deeds.
            </p>
          ) : (
            <ul className="mt-1.5 space-y-1">
              {keyEvents.map((e) => (
                <li key={e.id}>
                  <button
                    type="button"
                    onClick={() => {
                      onJumpYear(e.year);
                      onClose();
                    }}
                    className="flex w-full gap-2 rounded px-1.5 py-1 text-left text-xs hover:bg-black/10"
                  >
                    <span className="w-14 shrink-0 tabular-nums" style={{ color: e.year > currentYear ? 'var(--text-muted)' : 'var(--accent-gold)' }}>
                      Yr {e.year}
                    </span>
                    <span>{e.summary}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
    </div>
  );
}
