import { useMemo, useState } from 'react';
import {
  getCategoryColor,
  type AncientCivilizationSummary,
  type ArtifactBiography,
  type CultureProfile,
  type DeitySummary,
  type GreatWonderInfo,
  type GuildProfile,
  type HistoricalMemoryInfo,
  type HistoryEvent,
  type InstitutionInfo,
  type MapLandmarkInfo,
  type SettlementFrame,
  type TerrainScarInfo,
  type ThemeMode,
  type UrbanDistrictInfo,
  type BiomeGridData,
} from '../data/types';
import { CloseIcon } from './Icons';
import { BiomeBanner, PixelIcon, PixelPortrait } from './PixelPortrait';

interface SettlementInspectorProps {
  settlement: SettlementFrame;
  events: HistoryEvent[];
  artifacts?: ArtifactBiography[];
  pantheon?: DeitySummary[];
  guilds?: GuildProfile[];
  ancientCivilizations?: AncientCivilizationSummary[];
  cultures?: CultureProfile[];
  urbanDistricts?: UrbanDistrictInfo[];
  greatWonders?: GreatWonderInfo[];
  mapLandmarks?: MapLandmarkInfo[];
  terrainScars?: TerrainScarInfo[];
  institutions?: InstitutionInfo[];
  memories?: HistoricalMemoryInfo[];
  biomeGrid?: BiomeGridData | null;
  currentYear: number;
  theme: ThemeMode;
  selectedHouse: string | null;
  onTrackHouse: (house: string | null) => void;
  onJumpYear: (year: number) => void;
  onClose: () => void;
  /** Opens the ruler's character sheet when they are a notable person. */
  onOpenPerson?: (id: number) => void;
  notableIds?: Set<number>;
}

export function SettlementInspector({
  settlement,
  events,
  artifacts = [],
  pantheon = [],
  guilds = [],
  ancientCivilizations = [],
  cultures = [],
  urbanDistricts = [],
  greatWonders = [],
  mapLandmarks = [],
  terrainScars = [],
  institutions = [],
  memories = [],
  biomeGrid = null,
  currentYear,
  theme,
  selectedHouse,
  onTrackHouse,
  onJumpYear,
  onClose,
  onOpenPerson,
  notableIds,
}: SettlementInspectorProps) {
  const continentName = useMemo(() => {
    const row = biomeGrid?.continentRows?.[Math.round(settlement.y)];
    const id = row ? parseInt(row[Math.round(settlement.x)] ?? '0', 36) || 0 : 0;
    return biomeGrid?.continents?.find((c) => c.id === id)?.name ?? null;
  }, [biomeGrid, settlement.x, settlement.y]);
  const [expandedArtifactId, setExpandedArtifactId] = useState<number | null>(null);
  const [expandedGuildId, setExpandedGuildId] = useState<number | null>(null);

  const guildById = useMemo(() => {
    const map = new Map<number, GuildProfile>();
    for (const g of guilds) map.set(g.id, g);
    return map;
  }, [guilds]);

  const secretById = useMemo(() => {
    const map = new Map<string, AncientCivilizationSummary>();
    for (const c of ancientCivilizations) map.set(c.secretId, c);
    return map;
  }, [ancientCivilizations]);

  const cultureById = useMemo(() => {
    const map = new Map<string, CultureProfile>();
    for (const cu of cultures) map.set(cu.id, cu);
    return map;
  }, [cultures]);

  const nearbyLandmarks = useMemo(() => {
    const scarById = new Map<number, TerrainScarInfo>();
    for (const sc of terrainScars) scarById.set(sc.id, sc);
    return mapLandmarks
      .filter((lm) => lm.createdYear <= currentYear)
      .map((lm) => ({
        lm,
        dist: Math.hypot(lm.x - settlement.x, lm.y - settlement.y),
        scar: lm.scarId != null ? scarById.get(lm.scarId) ?? null : null,
      }))
      .filter((entry) => entry.dist <= 10.0)
      .sort((a, b) => a.dist - b.dist);
  }, [mapLandmarks, terrainScars, settlement.x, settlement.y, currentYear]);

  const cityCulture = settlement.cultureId ? cultureById.get(settlement.cultureId) : undefined;

  const localDistricts = useMemo(
    () => urbanDistricts.filter((d) => d.settlementId === settlement.id),
    [urbanDistricts, settlement.id],
  );
  const localWonder = useMemo(
    () =>
      greatWonders.find(
        (w) =>
          w.settlementId === settlement.id &&
          (w.status === 'COMPLETED' || w.status === 'DAMAGED' || w.status === 'UNDER_CONSTRUCTION'),
      ) ?? null,
    [greatWonders, settlement.id],
  );
  const localInstitutions = useMemo(
    () => institutions.filter((inst) => inst.settlementId === settlement.id && inst.active),
    [institutions, settlement.id],
  );
  const localMemories = useMemo(
    () => memories.filter((m) => m.settlementId === settlement.id).slice(0, 6),
    [memories, settlement.id],
  );

  const deityInfo = useMemo(() => {
    if (!settlement.dominantFaithId) return null;
    return pantheon.find((d) => d.id === settlement.dominantFaithId) ?? null;
  }, [pantheon, settlement.dominantFaithId]);

  const artifactById = useMemo(() => {
    const map = new Map<number, ArtifactBiography>();
    for (const a of artifacts) {
      map.set(a.id, a);
    }
    return map;
  }, [artifacts]);
  const settlementEvents = useMemo(() => {
    return events
      .filter((e) => e.settlementId === settlement.id && e.year <= currentYear)
      .slice(-24)
      .reverse();
  }, [events, settlement.id, currentYear]);

  const isTrackingThisHouse = selectedHouse === settlement.house;

  return (
    <section
      aria-label={`Details for ${settlement.name}`}
      className="absolute top-3 left-3 z-30 flex max-h-[calc(100%-24px)] w-80 max-w-[calc(100%-24px)] flex-col rounded border shadow-xl"
      style={{
        backgroundColor: 'var(--bg-panel)',
        borderColor: 'var(--border-strong)',
        color: 'var(--text-primary)',
      }}
    >
      <BiomeBanner biome={settlement.biome} />
      {/* Header */}
      <div
        className="flex items-start justify-between gap-2 border-b p-3.5"
        style={{ borderColor: 'var(--border-subtle)' }}
      >
        <div>
          <div className="flex items-center gap-2">
            <h3 className="font-atlas text-base font-bold">{settlement.name}</h3>
            {settlement.urbanTier && settlement.status === 'active' && (
              <span
                className="rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase"
                style={{
                  borderColor: 'var(--border-strong)',
                  backgroundColor: 'var(--bg-elevated)',
                  color: 'var(--accent-gold)',
                }}
              >
                {settlement.urbanTier}
              </span>
            )}
          </div>
          <p className="text-xs" style={{ color: 'var(--text-secondary)' }}>
            {settlement.race ? `${settlement.race} · ` : ''}
            {settlement.biome} · ({settlement.x.toFixed(0)}, {settlement.y.toFixed(0)}){continentName ? ` · ${continentName}` : ''}
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close settlement inspector"
          className="rounded p-1.5 hover:bg-black/15"
          style={{ color: 'var(--text-secondary)' }}
        >
          <CloseIcon className="h-4 w-4" />
        </button>
      </div>

      {/* Vital Stats */}
      <div className="grid grid-cols-2 gap-2 border-b p-3.5 text-xs" style={{ borderColor: 'var(--border-subtle)' }}>
        <div className="rounded p-2" style={{ backgroundColor: 'var(--bg-elevated)' }}>
          <div className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
            Population
          </div>
          <div className="mt-0.5 text-sm font-bold tabular-nums">
            {settlement.population.toLocaleString()}
          </div>
        </div>
        <div className="rounded p-2" style={{ backgroundColor: 'var(--bg-elevated)' }}>
          <div className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
            Tech · Arcane
          </div>
          <div className="mt-0.5 text-sm font-bold tabular-nums">
            T{settlement.tech.toFixed(1)} · <span style={{ color: theme === 'dark' ? '#a5b4fc' : '#4338ca' }}>A{(settlement.arcaneLevel ?? 0).toFixed(1)}</span>
          </div>
        </div>
        <div className="col-span-2 rounded p-2" style={{ backgroundColor: 'var(--bg-elevated)' }}>
          <div className="flex items-center justify-between gap-2">
            <PixelPortrait
              race={settlement.race}
              lich={settlement.isLichRuled}
              affliction={settlement.isNightCourt ? 'VAMPIRE' : settlement.isLycanHold ? 'LYCANTHROPE' : null}
              size={64}
            />
            <div className="min-w-0 flex-1">
              <div className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
                Ruler and Bloodline
              </div>
              <div className="mt-0.5 text-xs font-semibold">
                {onOpenPerson && settlement.rulerId != null && notableIds?.has(settlement.rulerId) ? (
                  <button
                    type="button"
                    onClick={() => onOpenPerson(settlement.rulerId as number)}
                    className="underline decoration-dotted underline-offset-2"
                    style={{ color: 'var(--accent-gold)' }}
                    title="Open character sheet"
                  >
                    {settlement.ruler}
                  </button>
                ) : (
                  settlement.ruler
                )}
                {settlement.rulerEpithet && (
                  <span className="ml-1 font-normal italic" style={{ color: 'var(--text-secondary)' }}>
                    &ldquo;{settlement.rulerEpithet}&rdquo;
                  </span>
                )}{' '}
                of House {settlement.house}
              </div>
              {settlement.rulerClass && (
                <div className="mt-0.5 text-[11px] font-medium" style={{ color: 'var(--accent-gold)' }}>
                  Lv {settlement.rulerLevel ?? 3} {settlement.rulerClass}
                </div>
              )}
              {(settlement.rulerAmbition || (settlement.rulerFlaws && settlement.rulerFlaws.length > 0) || (settlement.rulerPersonalityTraits && settlement.rulerPersonalityTraits.length > 0) || settlement.rulerPlanarMark) && (
                <div className="mt-1 flex flex-wrap gap-1">
                  {settlement.rulerAmbition && (
                    <span
                      className="rounded border px-1 py-px text-[9px] font-semibold"
                      style={{ borderColor: 'var(--accent-gold)', color: 'var(--accent-gold)' }}
                    >
                      {settlement.rulerAmbition} {Math.round(settlement.rulerAmbitionProgress ?? 0)}%
                    </span>
                  )}
                  {(settlement.rulerFlaws ?? []).map((fl) => (
                    <span
                      key={fl}
                      className="rounded border px-1 py-px text-[9px] font-semibold"
                      style={{
                        borderColor: fl.includes('Complex') ? 'var(--accent-violet)' : 'var(--accent-crimson)',
                        color: fl.includes('Complex') ? 'var(--accent-violet)' : 'var(--accent-crimson)',
                      }}
                    >
                      {fl}
                    </span>
                  ))}
                  {(settlement.rulerPersonalityTraits ?? []).slice(0, 3).map((pt) => (
                    <span
                      key={pt}
                      className="rounded border px-1 py-px text-[9px]"
                      style={{ borderColor: 'var(--border-strong)', color: 'var(--text-secondary)' }}
                    >
                      {pt}
                    </span>
                  ))}
                  {settlement.rulerPlanarMark && (
                    <span
                      className="inline-flex items-center gap-1 rounded border px-1 py-px text-[9px] font-semibold"
                      style={{
                        borderColor: settlement.rulerPlanarMark === 'ANGELIC_CHAMPION' ? 'var(--accent-teal)' : 'var(--accent-crimson)',
                        color: settlement.rulerPlanarMark === 'ANGELIC_CHAMPION' ? 'var(--accent-teal)' : 'var(--accent-crimson)',
                      }}
                      title={settlement.rulerPlanarPatron ?? undefined}
                    >
                      <PixelIcon name={settlement.rulerPlanarMark === 'ANGELIC_CHAMPION' ? 'halo' : 'horns'} />
                      {settlement.rulerPlanarMark.replace(/_/g, ' ')}
                      {settlement.rulerPlanarPatron ? ` · ${settlement.rulerPlanarPatron}` : ''}
                    </span>
                  )}
                </div>
              )}
              {(settlement.hasInfernalPact || settlement.divineTyranny || settlement.angelicSanctuary || settlement.isPirateRepublic || settlement.isMercenaryPrincipality || settlement.pirateThreat || settlement.hiredMercenaryName || settlement.isRogueState || (settlement.activeTreatiesCount ?? 0) > 0 || settlement.hostedCouncilName || settlement.isNightCourt || settlement.lycanOutbreak || settlement.isLycanHold || settlement.hunterOrderName || settlement.rulerAffliction) && (
                <div className="mt-1 flex flex-wrap gap-1 text-[9px] font-semibold">
                  {settlement.hasInfernalPact && (
                    <span className="inline-flex items-center gap-1 rounded border px-1.5 py-px" style={{ borderColor: 'var(--accent-crimson)', color: 'var(--accent-crimson)' }}>
                      <PixelIcon name="horns" />
                      Infernal Vassal (Soul Tax)
                    </span>
                  )}
                  {settlement.divineTyranny && (
                    <span className="inline-flex items-center gap-1 rounded border px-1.5 py-px" style={{ borderColor: 'var(--accent-gold)', color: 'var(--accent-gold)' }}>
                      <PixelIcon name="halo" />
                      Divine Tyranny{settlement.divineTyrannyLord ? ` · ${settlement.divineTyrannyLord}` : ''}
                    </span>
                  )}
                  {settlement.angelicSanctuary && (
                    <span className="inline-flex items-center gap-1 rounded border px-1.5 py-px" style={{ borderColor: 'var(--accent-teal)', color: 'var(--accent-teal)' }}>
                      <PixelIcon name="halo" />
                      Angelic Sanctuary
                    </span>
                  )}
                  {settlement.isPirateRepublic && (
                    <span className="rounded border px-1.5 py-px" style={{ borderColor: 'var(--accent-crimson)', color: 'var(--accent-crimson)' }}>
                      Pirate Republic
                    </span>
                  )}
                  {settlement.isMercenaryPrincipality && (
                    <span className="rounded border px-1.5 py-px" style={{ borderColor: 'var(--accent-violet)', color: 'var(--accent-violet)' }}>
                      Mercenary Principality
                    </span>
                  )}
                  {settlement.pirateThreat && (
                    <span className="rounded border px-1.5 py-px" style={{ borderColor: 'var(--accent-crimson)', color: 'var(--accent-crimson)' }}>
                      Corsair Raids Active
                    </span>
                  )}
                  {settlement.hiredMercenaryName && (
                    <span className="rounded border px-1.5 py-px" style={{ borderColor: 'var(--accent-gold)', color: 'var(--accent-gold)' }}>
                      Mercs: {settlement.hiredMercenaryName}
                    </span>
                  )}
                  {settlement.isRogueState && (
                    <span className="inline-flex items-center gap-1 rounded border px-1.5 py-px font-bold" style={{ borderColor: 'var(--accent-crimson)', color: 'var(--accent-crimson)' }}>
                      <PixelIcon name="dagger" />
                      Rogue / Pariah State
                    </span>
                  )}
                  {(settlement.activeTreatiesCount ?? 0) > 0 && (
                    <span className="inline-flex items-center gap-1 rounded border px-1.5 py-px" style={{ borderColor: 'var(--accent-teal)', color: 'var(--accent-teal)' }}>
                      <PixelIcon name="scale" />
                      {settlement.activeTreatiesCount} World {settlement.activeTreatiesCount === 1 ? 'Treaty' : 'Treaties'}
                    </span>
                  )}
                  {settlement.hostedCouncilName && (
                    <span className="inline-flex items-center gap-1 rounded border px-1.5 py-px" style={{ borderColor: 'var(--accent-gold)', color: 'var(--accent-gold)' }}>
                      <PixelIcon name="scale" />
                      Host: {settlement.hostedCouncilName}
                    </span>
                  )}
                  {settlement.isNightCourt && (
                    <span className="inline-flex items-center gap-1 rounded border px-1.5 py-px font-bold" style={{ borderColor: 'var(--accent-crimson)', color: 'var(--accent-crimson)' }}>
                      <PixelIcon name="moon" />
                      Vampire Night Court
                    </span>
                  )}
                  {settlement.isLycanHold && (
                    <span className="inline-flex items-center gap-1 rounded border px-1.5 py-px font-bold" style={{ borderColor: 'var(--accent-gold)', color: 'var(--accent-gold)' }}>
                      <PixelIcon name="moon" />
                      Lycanthrope Hold
                    </span>
                  )}
                  {settlement.lycanOutbreak && !settlement.isLycanHold && (
                    <span className="inline-flex items-center gap-1 rounded border px-1.5 py-px" style={{ borderColor: 'var(--accent-crimson)', color: 'var(--accent-crimson)' }}>
                      <PixelIcon name="moon" />
                      Lycan Outbreak
                    </span>
                  )}
                  {settlement.hunterOrderName && (
                    <span className="rounded border px-1.5 py-px" style={{ borderColor: 'var(--accent-gold)', color: 'var(--accent-gold)' }}>
                      Hunters: {settlement.hunterOrderName}
                    </span>
                  )}
                  {settlement.rulerAffliction && (
                    <span className="rounded border px-1.5 py-px" style={{ borderColor: 'var(--accent-violet)', color: 'var(--accent-violet)' }}>
                      {settlement.rulerAffliction === 'VAMPIRE'
                        ? (settlement.rulerAfflictionHidden ? 'Secret Vampire' : 'Vampire Lord')
                        : 'Lycanthrope Ruler'}
                    </span>
                  )}
                </div>
              )}
            </div>
            {settlement.house && settlement.house !== 'Unclaimed' && (
              <button
                type="button"
                onClick={() => onTrackHouse(isTrackingThisHouse ? null : settlement.house)}
                className="rounded border px-2 py-1 text-[11px] font-semibold"
                style={{
                  borderColor: 'var(--accent-gold)',
                  backgroundColor: isTrackingThisHouse ? 'var(--accent-gold)' : 'transparent',
                  color: isTrackingThisHouse
                    ? theme === 'dark' ? '#120e07' : '#fffdf8'
                    : 'var(--accent-gold)',
                }}
              >
                {isTrackingThisHouse ? 'Tracking' : 'Track House'}
              </button>
            )}
          </div>
          <div className="mt-1.5 flex flex-wrap gap-2 text-[11px]" style={{ color: 'var(--text-secondary)' }}>
            {settlement.faction && (
              <span className="inline-flex items-center gap-1">
                <PixelIcon name="crown" />
                Realm: <strong style={{ color: 'var(--text-primary)' }}>{settlement.faction}</strong>
              </span>
            )}
            <span className="inline-flex items-center gap-1">
              {settlement.status !== 'active' && <PixelIcon name="ruins" />}
              Status: {settlement.status === 'active' ? 'Active' : 'Destroyed Ruins'}
            </span>
            {settlement.isLichRuled && (
              <span className="inline-flex items-center gap-1 font-semibold" style={{ color: theme === 'dark' ? '#34d399' : '#047857' }}>
                <PixelIcon name="skull" />
                Undying Lich Lord
                {settlement.undeadRatio !== undefined && settlement.undeadRatio >= 0.5
                  ? ` · Necropolis (${Math.round(settlement.undeadRatio * 100)}% Undead)`
                  : settlement.undeadRatio !== undefined && settlement.undeadRatio > 0
                    ? ` (${Math.round(settlement.undeadRatio * 100)}% Undead)`
                    : ''}
              </span>
            )}
            {settlement.hasArchive && (
              <span className="inline-flex items-center gap-1 font-semibold" style={{ color: 'var(--accent-teal)' }}>
                <PixelIcon name="crystal" />
                Archive Active{settlement.knownTechsCount !== undefined ? ` (${settlement.knownTechsCount} techs)` : ''}
              </span>
            )}
            {settlement.shielded && (
              <span className="inline-flex items-center gap-1 font-semibold" style={{ color: 'var(--accent-gold)' }}>
                <PixelIcon name="dragon" />
                Dragonbond Shielded
              </span>
            )}
            {settlement.danger && !settlement.shielded && (
              <span className="inline-flex items-center gap-1 font-semibold" style={{ color: 'var(--accent-crimson)' }}>
                <PixelIcon name="swords" />
                Exposed to Migration
              </span>
            )}
          </div>
          {(localWonder || settlement.wonderName) && (
            <div
              className="mt-2 rounded border p-2 text-[11px]"
              style={{
                borderColor:
                  (localWonder?.status ?? settlement.wonderStatus) === 'DAMAGED'
                    ? 'var(--accent-crimson)'
                    : 'var(--accent-gold)',
                backgroundColor: 'var(--bg-panel)',
              }}
            >
              <div className="flex items-center justify-between gap-2 font-semibold">
                <span className="inline-flex items-center gap-1" style={{ color: localWonder?.isForbidden ? 'var(--accent-violet)' : 'var(--accent-gold)' }}>
                  <PixelIcon name="relic" />
                  {localWonder?.name ?? settlement.wonderName}
                </span>
                <span className="shrink-0 text-[10px]" style={{ color: 'var(--text-secondary)' }}>
                  {(localWonder?.status ?? settlement.wonderStatus) === 'UNDER_CONSTRUCTION'
                    ? `Stage ${localWonder?.stage ?? 1}/3 · ${Math.round(localWonder?.progress ?? settlement.wonderProgress ?? 0)}%`
                    : (localWonder?.status ?? settlement.wonderStatus) === 'DAMAGED'
                      ? `Damaged (Repair ${Math.round(localWonder?.repairProgress ?? 0)}%)`
                      : 'Great Wonder'}
                </span>
              </div>
              {(localWonder?.status ?? settlement.wonderStatus) === 'UNDER_CONSTRUCTION' && (
                <div className="mt-1 h-1.5 w-full overflow-hidden rounded bg-black/25">
                  <div
                    className="h-full rounded"
                    style={{
                      width: `${Math.min(100, Math.max(3, localWonder?.progress ?? settlement.wonderProgress ?? 0))}%`,
                      backgroundColor: localWonder?.contestedRace ? 'var(--accent-crimson)' : 'var(--accent-gold)',
                    }}
                  />
                </div>
              )}
              {localWonder && (
                <>
                  <div className="mt-1 text-[10px]" style={{ color: 'var(--text-secondary)' }}>
                    {localWonder.bonusSummary}
                  </div>
                  <div className="mt-0.5 text-[10px]" style={{ color: 'var(--text-muted)' }}>
                    {localWonder.generationsSpan} gen(s) · House {localWonder.founderHouse}
                    {localWonder.builders.length > 0 ? ` · ${localWonder.builders.slice(-3).join(' → ')}` : ''}
                  </div>
                </>
              )}
            </div>
          )}
          {((settlement.buildings && settlement.buildings.length > 0) || localDistricts.length > 0) && (
            <div className="mt-2 border-t pt-1.5" style={{ borderColor: 'var(--border-subtle)' }}>
              <div className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
                Urban Districts &amp; Buildings
              </div>
              {localDistricts.length > 0 && (
                <div className="mt-1 space-y-1">
                  {localDistricts.map((d) => (
                    <div
                      key={d.id}
                      className="rounded border px-2 py-1 text-[10px]"
                      style={{
                        borderColor: d.damaged ? 'var(--accent-crimson)' : 'var(--border-subtle)',
                        backgroundColor: 'var(--bg-panel)',
                      }}
                    >
                      <div className="flex items-center justify-between gap-1 font-semibold">
                        <span className="truncate">{d.name}</span>
                        <span className="shrink-0 tabular-nums" style={{ color: 'var(--text-muted)' }}>
                          {Math.round(d.populationShare * 100)}% pop{d.damaged ? ' · damaged' : ''}
                        </span>
                      </div>
                      <div className="capitalize" style={{ color: 'var(--text-muted)' }}>
                        {d.districtType.replace(/_/g, ' ')}
                        {d.architectureStyle ? ` · ${d.architectureStyle}` : ''}
                      </div>
                    </div>
                  ))}
                </div>
              )}
              {settlement.buildings && settlement.buildings.length > 0 && (
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {settlement.buildings.map((b) => (
                    <span
                      key={b}
                      className="rounded border px-1.5 py-0.5 text-[10px] font-semibold capitalize"
                      style={{
                        borderColor: theme === 'dark' ? 'rgba(212, 162, 76, 0.42)' : 'rgba(146, 64, 14, 0.38)',
                        backgroundColor: theme === 'dark' ? 'rgba(212, 162, 76, 0.12)' : 'rgba(212, 162, 76, 0.10)',
                        color: theme === 'dark' ? '#fde68a' : '#78350f',
                      }}
                    >
                      {b}
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}
          {localInstitutions.length > 0 && (
            <div className="mt-2 border-t pt-1.5" style={{ borderColor: 'var(--border-subtle)' }}>
              <div className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
                Civic, Religious &amp; Arcane Institutions ({localInstitutions.length})
              </div>
              <div className="mt-1 space-y-1">
                {localInstitutions.slice(0, 6).map((inst) => (
                  <div
                    key={inst.id}
                    className="rounded border px-2 py-1 text-[10px]"
                    style={{ borderColor: 'var(--border-subtle)', backgroundColor: 'var(--bg-panel)' }}
                  >
                    <div className="flex items-center justify-between gap-1 font-semibold">
                      <span className="truncate">{inst.name}</span>
                      <span
                        className="shrink-0 uppercase"
                        style={{
                          color:
                            inst.kind === 'arcane'
                              ? '#a78bfa'
                              : inst.kind === 'religious'
                                ? '#f59e0b'
                                : '#38bdf8',
                        }}
                      >
                        {inst.kind}
                      </span>
                    </div>
                    <div style={{ color: 'var(--text-muted)' }}>
                      {inst.institutionType.replace(/_/g, ' ')}
                      {inst.school ? ` · ${inst.school}` : ''}
                      {inst.deityName ? ` · ${inst.deityName}` : ''}
                      {inst.prestige !== undefined ? ` · prestige ${inst.prestige}` : ''}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
          {localMemories.length > 0 && (
            <div className="mt-2 border-t pt-1.5" style={{ borderColor: 'var(--border-subtle)' }}>
              <div className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
                Local Historical Memory ({localMemories.length})
              </div>
              <div className="mt-1 space-y-1">
                {localMemories.map((m) => (
                  <div
                    key={m.id}
                    className="rounded border px-2 py-1 text-[10px]"
                    style={{ borderColor: 'var(--border-subtle)', backgroundColor: 'var(--bg-panel)' }}
                  >
                    <div className="flex items-center justify-between gap-1 font-semibold">
                      <span className="truncate">{m.subjectName}</span>
                      <span className="shrink-0 tabular-nums" style={{ color: m.distorted ? '#f59e0b' : 'var(--text-muted)' }}>
                        Y{m.originYear} · {Math.round(m.accuracy * 100)}%{m.distorted ? ' myth' : ''}
                      </span>
                    </div>
                    <p className="mt-0.5 leading-snug" style={{ color: 'var(--text-secondary)' }}>
                      {m.distorted && m.misinterpretedVersion ? m.misinterpretedVersion : m.narrative}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}
          {nearbyLandmarks.length > 0 && (
            <div className="mt-2 border-t pt-1.5" style={{ borderColor: 'var(--border-subtle)' }}>
              <div className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
                Nearby Landmarks &amp; Terrain Scars ({nearbyLandmarks.length})
              </div>
              <div className="mt-1 space-y-1">
                {nearbyLandmarks.slice(0, 5).map(({ lm, dist, scar }) => (
                  <div
                    key={lm.id}
                    className="rounded border px-2 py-1 text-[10px]"
                    style={{
                      borderColor: lm.origin === 'NATURAL' ? 'var(--accent-gold)' : 'var(--border-subtle)',
                      backgroundColor: 'var(--bg-panel)',
                    }}
                  >
                    <div className="flex items-center justify-between gap-1 font-semibold">
                      <span className="truncate" style={{ color: lm.origin === 'NATURAL' ? 'var(--accent-gold)' : 'var(--text-primary)' }}>
                        {lm.origin === 'NATURAL' ? '✦ ' : '◆ '}
                        {lm.name}
                      </span>
                      <span className="shrink-0 tabular-nums" style={{ color: 'var(--text-muted)' }}>
                        {dist.toFixed(1)}t · {lm.createdYear === 0 ? 'Y0' : `Y${lm.createdYear}`}
                      </span>
                    </div>
                    <div style={{ color: 'var(--accent-teal)' }}>{lm.localBonusSummary}</div>
                    {scar && (
                      <div style={{ color: 'var(--text-muted)' }}>
                        {scar.scarType.replace(/_/g, ' ')} ({scar.tilesMutated} tiles)
                        {scar.healable ? ` · Soil ${Math.round(scar.healedFraction * 100)}% healed` : ' · Permanent'}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
          {(settlement.regentName ||
            (settlement.marriedHouses && settlement.marriedHouses.length > 0) ||
            (settlement.rivalHouses && settlement.rivalHouses.length > 0) ||
            (settlement.claimsCount ?? 0) > 0) && (
            <div className="mt-2 border-t pt-1.5" style={{ borderColor: 'var(--border-subtle)' }}>
              <div className="flex items-center justify-between text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
                <span>Noble Court &amp; Intrigue</span>
                {(settlement.claimsCount ?? 0) > 0 && (
                  <span
                    className="font-semibold tabular-nums"
                    style={{ color: theme === 'dark' ? '#fbbf24' : '#b45309' }}
                  >
                    {settlement.claimsCount} Active Claim{settlement.claimsCount === 1 ? '' : 's'}
                  </span>
                )}
              </div>
              {settlement.regentName && (
                <div
                  className="mt-1 rounded border px-2 py-1 text-[11px] font-semibold"
                  style={{
                    borderColor: theme === 'dark' ? 'rgba(245, 158, 11, 0.50)' : 'rgba(180, 83, 9, 0.45)',
                    backgroundColor: theme === 'dark' ? 'rgba(245, 158, 11, 0.14)' : 'rgba(245, 158, 11, 0.10)',
                    color: theme === 'dark' ? '#fde68a' : '#92400e',
                  }}
                >
                  Regency Active: Lord Regent {settlement.regentName}
                  {settlement.regentHouse ? ` of House ${settlement.regentHouse}` : ''}
                </div>
              )}
              <div className="mt-1 space-y-0.5 text-[11px]" style={{ color: 'var(--text-secondary)' }}>
                {settlement.marriedHouses && settlement.marriedHouses.length > 0 && (
                  <div>
                    Marriage Alliances:{' '}
                    <strong style={{ color: theme === 'dark' ? '#6ee7b7' : '#047857' }}>
                      {settlement.marriedHouses.map((h) => `House ${h}`).join(', ')}
                    </strong>
                  </div>
                )}
                {settlement.rivalHouses && settlement.rivalHouses.length > 0 && (
                  <div>
                    Rival Houses:{' '}
                    <strong style={{ color: theme === 'dark' ? '#fda4af' : '#be123c' }}>
                      {settlement.rivalHouses.map((h) => `House ${h}`).join(', ')}
                    </strong>
                  </div>
                )}
              </div>
            </div>
          )}
          {((settlement.diaspora && Object.keys(settlement.diaspora).length > 0) ||
            (settlement.culturalDiversity ?? 0) > 0 ||
            (settlement.refugeeStrainYears ?? 0) > 0) && (
            <div className="mt-2 border-t pt-1.5" style={{ borderColor: 'var(--border-subtle)' }}>
              <div className="flex items-center justify-between text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
                <span>Diaspora &amp; Cultural Exchange</span>
                <span
                  className="font-semibold tabular-nums"
                  style={{ color: theme === 'dark' ? '#5eead4' : '#0f766e' }}
                >
                  Diversity {Math.round((settlement.culturalDiversity ?? 0) * 100)}%
                </span>
              </div>
              {(settlement.refugeeStrainYears ?? 0) > 0 && (
                <div
                  className="mt-1 rounded border px-2 py-1 text-[11px] font-semibold"
                  style={{
                    borderColor: theme === 'dark' ? 'rgba(251, 146, 60, 0.50)' : 'rgba(194, 65, 12, 0.45)',
                    backgroundColor: theme === 'dark' ? 'rgba(249, 115, 22, 0.14)' : 'rgba(249, 115, 22, 0.08)',
                    color: theme === 'dark' ? '#fdba74' : '#9a3412',
                  }}
                >
                  Refugee Strain Active ({settlement.refugeeStrainYears}y remaining)
                </div>
              )}
              {settlement.diaspora && Object.keys(settlement.diaspora).length > 0 && (
                <div className="mt-1 flex flex-wrap gap-1.5">
                  {Object.entries(settlement.diaspora)
                    .sort((a, b) => b[1] - a[1])
                    .map(([raceName, cnt]) => (
                      <span
                        key={raceName}
                        className="rounded border px-1.5 py-0.5 text-[10px] font-medium tabular-nums"
                        style={{
                          borderColor: theme === 'dark' ? 'rgba(45, 212, 191, 0.38)' : 'rgba(15, 118, 110, 0.35)',
                          backgroundColor: theme === 'dark' ? 'rgba(20, 184, 166, 0.12)' : 'rgba(20, 184, 166, 0.08)',
                          color: theme === 'dark' ? '#99f6e4' : '#115e59',
                        }}
                      >
                        {raceName}: {cnt.toLocaleString()}
                      </span>
                    ))}
                </div>
              )}
            </div>
          )}
          {((settlement.ancientSecrets && settlement.ancientSecrets.length > 0) ||
            (settlement.decipheredLanguages && settlement.decipheredLanguages.length > 0)) && (
            <div className="mt-2 border-t pt-1.5" style={{ borderColor: 'var(--border-subtle)' }}>
              <div className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
                Ancient Lore &amp; Magical Secrets
              </div>
              {settlement.decipheredLanguages && settlement.decipheredLanguages.length > 0 && (
                <div className="mt-1 text-[11px]" style={{ color: 'var(--text-secondary)' }}>
                  Deciphered Tongues:{' '}
                  <strong style={{ color: theme === 'dark' ? '#fde047' : '#a16207' }}>
                    {settlement.decipheredLanguages.join(', ')}
                  </strong>
                </div>
              )}
              {settlement.ancientSecrets && settlement.ancientSecrets.length > 0 && (
                <div className="mt-1 space-y-1">
                  {settlement.ancientSecrets.map((sid) => {
                    const civ = secretById.get(sid);
                    return (
                      <div
                        key={sid}
                        className="rounded border px-2 py-1 text-[10px]"
                        style={{
                          borderColor: theme === 'dark' ? 'rgba(192, 132, 252, 0.45)' : 'rgba(126, 34, 206, 0.40)',
                          backgroundColor: theme === 'dark' ? 'rgba(109, 40, 217, 0.16)' : 'rgba(126, 34, 206, 0.08)',
                          color: theme === 'dark' ? '#e9d5ff' : '#581c87',
                        }}
                      >
                        <div className="font-semibold">
                          {civ ? civ.secretName : sid.replace(/_/g, ' ')}
                        </div>
                        {civ && (
                          <div style={{ color: 'var(--text-secondary)' }}>
                            {civ.secretEffect} ({civ.name})
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}
          {((settlement.civicTraditions && settlement.civicTraditions.length > 0) ||
            settlement.lastFestival) && (
            <div className="mt-2 border-t pt-1.5" style={{ borderColor: 'var(--border-subtle)' }}>
              <div className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
                Civic Traditions &amp; Festivals
              </div>
              {settlement.lastFestival && (
                <div className="mt-1 text-[11px]" style={{ color: 'var(--text-secondary)' }}>
                  Recent Observance:{' '}
                  <strong style={{ color: 'var(--text-primary)' }}>{settlement.lastFestival}</strong>
                </div>
              )}
              {settlement.civicTraditions && settlement.civicTraditions.length > 0 && (
                <div className="mt-1 flex flex-wrap gap-1.5">
                  {settlement.civicTraditions.map((tr) => (
                    <span
                      key={tr}
                      className="rounded border px-1.5 py-0.5 text-[10px] font-medium"
                      style={{
                        borderColor: tr.startsWith('Memorial ')
                          ? (theme === 'dark' ? 'rgba(148, 163, 184, 0.42)' : 'rgba(100, 116, 139, 0.40)')
                          : (theme === 'dark' ? 'rgba(251, 191, 36, 0.40)' : 'rgba(180, 83, 9, 0.35)'),
                        backgroundColor: tr.startsWith('Memorial ')
                          ? (theme === 'dark' ? 'rgba(148, 163, 184, 0.12)' : 'rgba(148, 163, 184, 0.10)')
                          : (theme === 'dark' ? 'rgba(251, 191, 36, 0.10)' : 'rgba(251, 191, 36, 0.08)'),
                        color: tr.startsWith('Memorial ')
                          ? (theme === 'dark' ? '#cbd5e1' : '#334155')
                          : (theme === 'dark' ? '#fde68a' : '#78350f'),
                      }}
                    >
                      {tr}
                    </span>
                  ))}
                </div>
              )}
            </div>
          )}
          {(cityCulture || settlement.cultureName) && (
            <div className="mt-2 border-t pt-1.5" style={{ borderColor: 'var(--border-subtle)' }}>
              <div className="flex items-center justify-between text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
                <span>Cultural Identity</span>
                {cityCulture?.isHybrid && (
                  <span
                    className="rounded px-1.5 py-0.5 text-[9px] font-bold"
                    style={{
                      backgroundColor: theme === 'dark' ? 'rgba(45, 212, 191, 0.16)' : 'rgba(13, 148, 136, 0.12)',
                      color: theme === 'dark' ? '#5eead4' : '#0f766e',
                    }}
                  >
                    SYNCRETIC HYBRID
                  </span>
                )}
              </div>
              <div className="mt-1 text-[11px]">
                <strong style={{ color: 'var(--text-primary)' }}>
                  {cityCulture ? cityCulture.name : settlement.cultureName}
                </strong>
                {cityCulture && (
                  <span className="text-[10px]" style={{ color: 'var(--text-secondary)' }}>
                    {' · '}{cityCulture.ethos}
                  </span>
                )}
              </div>
              {cityCulture && (
                <div className="mt-1 space-y-0.5 text-[11px]" style={{ color: 'var(--text-secondary)' }}>
                  <div>
                    Language:{' '}
                    <strong style={{ color: 'var(--text-primary)' }}>{cityCulture.nativeLanguage}</strong>{' '}
                    <span className="text-[10px]">({cityCulture.languageFamily})</span>
                  </div>
                  <div>
                    Legal System:{' '}
                    <strong style={{ color: 'var(--text-primary)' }}>{cityCulture.legalSystem}</strong>
                  </div>
                  <div>
                    Architecture:{' '}
                    <strong style={{ color: 'var(--text-primary)' }}>{cityCulture.architectureStyle}</strong>
                  </div>
                  <div>
                    Marriage / Funeral:{' '}
                    <strong style={{ color: 'var(--text-primary)' }}>{cityCulture.marriageCustom}</strong>
                    {' · '}
                    <strong style={{ color: 'var(--text-primary)' }}>{cityCulture.funeralTradition}</strong>
                  </div>
                  {cityCulture.socialValues.length > 0 && (
                    <div className="mt-1 flex flex-wrap gap-1">
                      {cityCulture.socialValues.map((v) => (
                        <span
                          key={v}
                          className="rounded border px-1.5 py-0.5 text-[9.5px] font-semibold"
                          style={{
                            borderColor: theme === 'dark' ? 'rgba(99, 102, 241, 0.42)' : 'rgba(67, 56, 202, 0.35)',
                            backgroundColor: theme === 'dark' ? 'rgba(99, 102, 241, 0.14)' : 'rgba(99, 102, 241, 0.08)',
                            color: theme === 'dark' ? '#c7d2fe' : '#3730a3',
                          }}
                        >
                          {v}
                        </span>
                      ))}
                    </div>
                  )}
                  {cityCulture.culturalTraditions.length > 0 && (
                    <div className="pt-0.5 text-[10px]">
                      Traditions:{' '}
                      <span style={{ color: 'var(--text-primary)' }}>
                        {cityCulture.culturalTraditions.join(' · ')}
                      </span>
                    </div>
                  )}
                  {cityCulture.parentCultureIds.length > 0 && (
                    <div className="text-[10px]">
                      Lineage:{' '}
                      <span>
                        {cityCulture.parentCultureIds
                          .map((pid) => cultureById.get(pid)?.name ?? pid)
                          .join(' × ')}
                      </span>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
          {((settlement.leyFlux ?? 0) >= 0.15 ||
            settlement.academyName ||
            settlement.arcaneOrderName ||
            settlement.hasMythal) && (
            <div className="mt-2 border-t pt-1.5" style={{ borderColor: 'var(--border-subtle)' }}>
              <div className="flex items-center justify-between text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
                <span>Magic Ecosystem</span>
                <span className="tabular-nums" style={{ color: theme === 'dark' ? '#a5b4fc' : '#4338ca' }}>
                  Ley Flux {Math.round((settlement.leyFlux ?? 0) * 100)}%
                </span>
              </div>
              <div className="mt-1 space-y-0.5 text-[11px]" style={{ color: 'var(--text-secondary)' }}>
                {settlement.academyName && (
                  <div>
                    Academy: <strong style={{ color: 'var(--text-primary)' }}>{settlement.academyName}</strong>
                  </div>
                )}
                {settlement.arcaneOrderName && (
                  <div>
                    Order: <strong style={{ color: theme === 'dark' ? '#c4b5fd' : '#6d28d9' }}>{settlement.arcaneOrderName}</strong>
                  </div>
                )}
                {settlement.hasMythal && (
                  <div className="font-semibold" style={{ color: theme === 'dark' ? '#7dd3fc' : '#0369a1' }}>
                    Mythal Active: {settlement.mythalName ?? 'Protective Arcane Dome'} (+3.0 Def)
                  </div>
                )}
              </div>
            </div>
          )}
          {(settlement.isApocalypticCult || settlement.dominantFaithId) && (
            <div className="mt-2 border-t pt-1.5" style={{ borderColor: 'var(--border-subtle)' }}>
              <div className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
                Pantheon &amp; Faith
              </div>
              {settlement.isApocalypticCult ? (
                <div
                  className="mt-1 rounded border px-2 py-1 text-[11px] font-semibold"
                  style={{
                    borderColor: theme === 'dark' ? 'rgba(244, 63, 94, 0.50)' : 'rgba(190, 18, 60, 0.45)',
                    backgroundColor: theme === 'dark' ? 'rgba(225, 29, 72, 0.14)' : 'rgba(225, 29, 72, 0.08)',
                    color: theme === 'dark' ? '#fda4af' : '#9f1239',
                  }}
                >
                  Apocalyptic Cult: {settlement.apocalypticCultName ?? 'Doomsday Sect'}
                </div>
              ) : (
                <div className="mt-1 text-[11px]">
                  <span className="font-semibold" style={{ color: 'var(--text-primary)' }}>
                    {deityInfo ? `${deityInfo.name}, ${deityInfo.epithet}` : settlement.dominantFaithId}
                  </span>{' '}
                  <span className="text-[10px]" style={{ color: 'var(--text-secondary)' }}>
                    ({settlement.dominantFaithId}
                    {deityInfo ? ` · ${deityInfo.alignment} · ${deityInfo.divineRank}` : ''})
                  </span>
                  <div className="mt-0.5 text-[10px]" style={{ color: 'var(--text-secondary)' }}>
                    Sect:{' '}
                    <strong
                      style={{
                        color: settlement.faithSect
                          ? (theme === 'dark' ? '#fbbf24' : '#b45309')
                          : 'var(--text-primary)',
                      }}
                    >
                      {settlement.faithSect ?? (deityInfo?.orthodoxSect ?? 'Orthodox')}
                      {settlement.faithSect ? ' (Schism)' : ''}
                    </strong>
                    {' · '}Devotion {Math.round((settlement.faithDevotion ?? 0.65) * 100)}%
                  </div>
                </div>
              )}
            </div>
          )}
          {settlement.shadowCells && settlement.shadowCells.length > 0 && (
            <div className="mt-2 border-t pt-1.5" style={{ borderColor: 'var(--border-subtle)' }}>
              <div className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
                Covert Shadow Cells
              </div>
              <div className="mt-1 flex flex-wrap gap-1.5">
                {settlement.shadowCells.map((cell) => (
                  <span
                    key={cell}
                    className="rounded border px-1.5 py-0.5 text-[10px] font-semibold"
                    style={{
                      borderColor: theme === 'dark' ? 'rgba(167, 139, 250, 0.45)' : 'rgba(109, 40, 217, 0.40)',
                      backgroundColor: theme === 'dark' ? 'rgba(139, 92, 246, 0.14)' : 'rgba(139, 92, 246, 0.10)',
                      color: theme === 'dark' ? '#ddd6fe' : '#5b21b6',
                    }}
                  >
                    {cell}
                  </span>
                ))}
              </div>
            </div>
          )}
          {((settlement.tradeImports && settlement.tradeImports.length > 0) ||
            (settlement.tradeExports && settlement.tradeExports.length > 0) ||
            (settlement.tradeShockYears ?? 0) > 0) && (
            <div className="mt-2 border-t pt-1.5" style={{ borderColor: 'var(--border-subtle)' }}>
              <div className="flex items-center justify-between text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
                <span>Trade Network</span>
                {(settlement.tradeShockYears ?? 0) > 0 && (
                  <span className="font-bold" style={{ color: theme === 'dark' ? '#fca5a5' : '#b91c1c' }}>
                    Supply Shock ({settlement.tradeShockYears}y · Unrest {Math.round(settlement.tradeUnrest ?? 0)}%)
                  </span>
                )}
              </div>
              <div className="mt-1 space-y-1 text-[10px]">
                {(settlement.tradeImports ?? []).map((imp) => {
                  const isSevered = imp.includes('[SEVERED]');
                  const isSmuggled = imp.includes('[SMUGGLED]');
                  return (
                    <div
                      key={`imp-${imp}`}
                      className="rounded px-1.5 py-0.5 font-medium"
                      style={{
                        backgroundColor: isSevered
                          ? (theme === 'dark' ? 'rgba(220, 38, 38, 0.16)' : 'rgba(220, 38, 38, 0.10)')
                          : isSmuggled
                            ? (theme === 'dark' ? 'rgba(139, 92, 246, 0.16)' : 'rgba(139, 92, 246, 0.10)')
                            : (theme === 'dark' ? 'rgba(14, 165, 233, 0.12)' : 'rgba(14, 165, 233, 0.08)'),
                        color: isSevered
                          ? (theme === 'dark' ? '#fca5a5' : '#991b1b')
                          : isSmuggled
                            ? (theme === 'dark' ? '#ddd6fe' : '#5b21b6')
                            : (theme === 'dark' ? '#bae6fd' : '#075985'),
                      }}
                    >
                      IN: {imp}
                    </div>
                  );
                })}
                {(settlement.tradeExports ?? []).map((exp) => (
                  <div
                    key={`exp-${exp}`}
                    className="rounded px-1.5 py-0.5 font-medium"
                    style={{
                      backgroundColor: theme === 'dark' ? 'rgba(245, 158, 11, 0.12)' : 'rgba(245, 158, 11, 0.08)',
                      color: theme === 'dark' ? '#fde68a' : '#92400e',
                    }}
                  >
                    OUT: {exp}
                  </div>
                ))}
              </div>
            </div>
          )}
          {settlement.guilds && settlement.guilds.length > 0 && (
            <div className="mt-2 border-t pt-1.5" style={{ borderColor: 'var(--border-subtle)' }}>
              <div className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
                Independent Guild Chapters
              </div>
              <div className="mt-1 space-y-1.5">
                {settlement.guilds.map((gb) => {
                  const prof = guildById.get(gb.id);
                  const isOpen = expandedGuildId === gb.id;
                  const visibleRecs = prof
                    ? prof.historicalRecords.filter((r) => r.year <= currentYear).slice(-6)
                    : [];
                  return (
                    <div
                      key={gb.id}
                      className="rounded border px-2 py-1"
                      style={{
                        borderColor: 'var(--border-subtle)',
                        backgroundColor: theme === 'dark' ? 'rgba(15, 23, 42, 0.45)' : 'rgba(255, 253, 248, 0.55)',
                      }}
                    >
                      <button
                        type="button"
                        onClick={() => setExpandedGuildId(isOpen ? null : gb.id)}
                        className="flex w-full items-center justify-between gap-1 text-left"
                      >
                        <span className="text-[11px] font-semibold" style={{ color: 'var(--text-primary)' }}>
                          {gb.name}
                          {gb.isHq ? ' (HQ)' : ''}
                        </span>
                        <span className="text-[10px]" style={{ color: 'var(--text-secondary)' }}>
                          {isOpen ? 'Hide' : gb.label}
                        </span>
                      </button>
                      {isOpen && prof && (
                        <div
                          className="mt-1 space-y-1 border-t pt-1 text-[10px]"
                          style={{ borderColor: 'var(--border-subtle)', color: 'var(--text-secondary)' }}
                        >
                          <div>
                            Leader: <strong style={{ color: 'var(--text-primary)' }}>{prof.leaderName}</strong> · Founded Y{prof.foundingYear.toLocaleString()}
                          </div>
                          <div>
                            Members: <strong style={{ color: 'var(--text-primary)' }}>{prof.membersCount}</strong> · Rep:{' '}
                            <strong style={{ color: prof.reputation >= 0 ? 'var(--accent-teal)' : 'var(--accent-crimson)' }}>
                              {prof.reputation >= 0 ? `+${prof.reputation}` : prof.reputation}
                            </strong>{' '}
                            · Resources: <strong style={{ color: 'var(--accent-gold)' }}>{Math.round(prof.resources)}</strong> ({prof.territoryCount} cities)
                          </div>
                          {(prof.alliedNames.length > 0 || prof.rivalNames.length > 0) && (
                            <div>
                              {prof.alliedNames.length > 0 && `Allies: ${prof.alliedNames.join(', ')}`}
                              {prof.alliedNames.length > 0 && prof.rivalNames.length > 0 ? ' · ' : ''}
                              {prof.rivalNames.length > 0 && `Rivals: ${prof.rivalNames.join(', ')}`}
                            </div>
                          )}
                          {visibleRecs.map((rec, idx) => (
                            <button
                              key={`${gb.id}-${rec.year}-${idx}`}
                              type="button"
                              onClick={() => onJumpYear(rec.year)}
                              className="block w-full rounded px-1 py-0.5 text-left hover:bg-black/15"
                            >
                              <span className="font-bold tabular-nums">Y{rec.year}</span>{' '}
                              <span className="uppercase" style={{ color: 'var(--accent-gold)' }}>[{rec.event}]</span>{' '}
                              <span>{rec.detail}</span>
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}
          {settlement.artifacts && settlement.artifacts.length > 0 && (
            <div className="mt-2 border-t pt-1.5" style={{ borderColor: 'var(--border-subtle)' }}>
              <div className="text-[10px] uppercase" style={{ color: 'var(--text-secondary)' }}>
                Vaulted Legendary Artifacts
              </div>
              <div className="mt-1 space-y-1.5">
                {settlement.artifacts.map((art) => {
                  const bio = artifactById.get(art.id);
                  const isOpen = expandedArtifactId === art.id;
                  const visibleHistory = bio
                    ? bio.history.filter((h) => h.year <= currentYear)
                    : [];
                  return (
                    <div
                      key={art.id}
                      className="rounded border px-2 py-1.5"
                      style={{
                        borderColor: art.isCursed
                          ? theme === 'dark' ? 'rgba(244, 63, 94, 0.45)' : 'rgba(190, 18, 60, 0.40)'
                          : theme === 'dark' ? 'rgba(251, 191, 36, 0.45)' : 'rgba(180, 83, 9, 0.40)',
                        backgroundColor: art.isCursed
                          ? theme === 'dark' ? 'rgba(225, 29, 72, 0.12)' : 'rgba(225, 29, 72, 0.08)'
                          : theme === 'dark' ? 'rgba(245, 158, 11, 0.12)' : 'rgba(245, 158, 11, 0.08)',
                      }}
                    >
                      <button
                        type="button"
                        onClick={() => setExpandedArtifactId(isOpen ? null : art.id)}
                        className="flex w-full items-center justify-between gap-1 text-left"
                      >
                        <span
                          className="text-[11px] font-bold"
                          style={{
                            color: art.isCursed
                              ? theme === 'dark' ? '#fda4af' : '#9f1239'
                              : theme === 'dark' ? '#fde68a' : '#92400e',
                          }}
                        >
                          {art.name} ({art.archetype}{art.isCursed ? ' · Cursed' : ''})
                        </span>
                        <span className="text-[10px]" style={{ color: 'var(--text-secondary)' }}>
                          {isOpen ? 'Hide' : 'Biography'}
                        </span>
                      </button>
                      <div className="mt-0.5 text-[10px]" style={{ color: 'var(--text-secondary)' }}>
                        {art.bonusSummary}
                      </div>
                      {isOpen && bio && (
                        <div
                          className="mt-1.5 space-y-1 border-t pt-1.5 text-[10px]"
                          style={{ borderColor: 'var(--border-subtle)' }}
                        >
                          <div style={{ color: 'var(--text-secondary)' }}>
                            Forged Yr {bio.originYear.toLocaleString()} by {bio.creatorName} ({bio.creatorRace})
                            {bio.longestBurialYears > 0 ? ` · Longest Burial: ${bio.longestBurialYears.toLocaleString()}y` : ''}
                          </div>
                          {visibleHistory.map((h, idx) => (
                            <button
                              key={`${art.id}-${h.year}-${idx}`}
                              type="button"
                              onClick={() => onJumpYear(h.year)}
                              className="block w-full rounded px-1 py-0.5 text-left hover:bg-black/15"
                            >
                              <span className="font-bold tabular-nums">Y{h.year}</span>{' '}
                              <span className="uppercase" style={{ color: 'var(--accent-gold)' }}>
                                [{h.event}]
                              </span>{' '}
                              <span style={{ color: 'var(--text-secondary)' }}>{h.detail}</span>
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Settlement Local History */}
      <div className="atlas-scroll flex-1 overflow-y-auto p-3.5">
        <h4 className="mb-2 text-[11px] font-semibold uppercase" style={{ color: 'var(--text-secondary)' }}>
          Local History ({settlementEvents.length} recorded to Yr {Math.round(currentYear)})
        </h4>
        {settlementEvents.length === 0 ? (
          <p className="text-xs" style={{ color: 'var(--text-muted)' }}>
            No major events recorded specifically for this settlement yet.
          </p>
        ) : (
          <ul className="space-y-2">
            {settlementEvents.map((ev) => (
              <li key={ev.id}>
                <button
                  type="button"
                  onClick={() => onJumpYear(ev.year)}
                  className="w-full rounded border p-2 text-left text-xs hover:brightness-110"
                  style={{
                    borderColor: 'var(--border-subtle)',
                    backgroundColor: 'var(--bg-elevated)',
                  }}
                >
                  <div className="flex items-center justify-between text-[10px]">
                    <span className="font-bold tabular-nums">Year {ev.year.toLocaleString()}</span>
                    <span style={{ color: getCategoryColor(ev.category, theme) }}>
                      {ev.eventType.replace(/_/g, ' ')}
                    </span>
                  </div>
                  <p className="mt-1 leading-snug" style={{ color: 'var(--text-secondary)' }}>
                    {ev.summary}
                  </p>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
