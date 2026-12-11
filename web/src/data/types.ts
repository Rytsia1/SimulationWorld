export type ThemeMode = 'dark' | 'parchment';

export type EventCategory =
  | 'CATASTROPHE'
  | 'WAR'
  | 'DISCOVERY'
  | 'DECISION'
  | 'SUCCESSION';

export const ALL_EVENT_CATEGORIES: readonly EventCategory[] = [
  'CATASTROPHE',
  'WAR',
  'DISCOVERY',
  'DECISION',
  'SUCCESSION',
] as const;

export interface ContinentInfo {
  id: number;
  name: string;
  tileCount: number;
  centroid: [number, number];
  isIslet: boolean;
}

export interface SeaLaneInfo {
  a: number;
  b: number;
  distance: number;
  portA: [number, number];
  portB: [number, number];
  waypoints: Array<[number, number]>;
}

export interface BiomeGridData {
  width: number;
  height: number;
  rows: string[];
  legend: Record<string, string>;
  /** One base-36 char per tile: continent id, '0' = ocean. */
  continentRows?: string[];
  continents?: ContinentInfo[];
  seaLanes?: SeaLaneInfo[];
  rivers?: RiverInfo[];
  lakes?: LakeInfo[];
  canonFeatures?: CanonFeatureInfo[];
  /** One base-36 char per tile: elevation quantized to 0..35. */
  elevationRows?: string[];
  /** One char per tile: O ocean, M mountain, H hill, P plain, V valley, T plateau, B basin. */
  landformRows?: string[];
}

export interface RiverInfo {
  id: number;
  name: string;
  discharge: number;
  hasDelta: boolean;
  points: Array<[number, number]>;
}

export interface LakeInfo {
  id: number;
  name: string;
  center: [number, number];
  tileCount: number;
}

export interface CanonFeatureInfo {
  id: string;
  name: string;
  x: number;
  y: number;
  radius: number;
  biome: string;
}

export interface RiftSite {
  id: number;
  x: number;
  y: number;
  openedYear: number;
  closedYear: number | null;
}

export interface DeadMagicZoneSite {
  id: number;
  x: number;
  y: number;
  radius: number;
  createdYear: number;
  expiresYear: number;
  originName: string;
}

export interface ArtifactHistoryEntry {
  year: number;
  event: string;
  race: string;
  detail: string;
}

export interface ArtifactBiography {
  id: number;
  name: string;
  archetype: string;
  isCursed: boolean;
  originYear: number;
  creatorName: string;
  creatorRace: string;
  originDeed: string;
  status: string;
  bonusSummary: string;
  timesLooted: number;
  timesBuried: number;
  timesRediscovered: number;
  longestBurialYears: number;
  planarOrigin?: string | null;
  history: ArtifactHistoryEntry[];
}

export interface ArtifactBadge {
  id: number;
  name: string;
  archetype: string;
  isCursed: boolean;
  bonusSummary: string;
}

export interface DeitySummary {
  id: string;
  name: string;
  epithet: string;
  domain: string;
  alignment: string;
  orthodoxSect: string;
  worshiperCount: number;
  worshiperShare: number;
  divineRank: string;
  schismSects: string[];
  fallenYear: number | null;
  ascendedFrom: string | null;
}

export interface HistoricalAgeHighlight {
  id: number;
  year: number;
  eventType: string;
  impactScore: number;
  summary: string;
  causeRelation?: string | null;
}

export interface HistoricalAgeStats {
  wars: number;
  battles: number;
  discoveries: number;
  disasters: number;
  majorEvents: number;
}

export interface HistoricalAge {
  index: number;
  roman: string;
  name: string;
  theme: string;
  color: string;
  startYear: number;
  endYear: number;
  eventCount: number;
  summary: string;
  narrative?: string;
  highlights?: HistoricalAgeHighlight[];
  stats?: HistoricalAgeStats;
  dominantRealms?: string[];
}

export interface AncientSettlementSite {
  id: number;
  name: string;
  ancientCivId: string;
  role: string;
  ruinType: string;
  biome: string;
  x: number;
  y: number;
  foundedYear: number;
  abandonedYear: number;
  peakPopulation: number;
  abandonmentCause: string;
}

export interface InstitutionInfo {
  id: string;
  kind: 'political' | 'religious' | 'arcane';
  name: string;
  institutionType: string;
  settlementId?: number | null;
  settlementName?: string | null;
  factionId?: number | null;
  factionName?: string | null;
  deityName?: string | null;
  sectName?: string | null;
  school?: string | null;
  leaderTitle?: string | null;
  influence?: number;
  prestige?: number;
  discoveriesCount?: number;
  foundedYear: number;
  active: boolean;
  summary?: string;
}

export interface MagicalDiscoveryInfo {
  id: number;
  name: string;
  category: string;
  school: string;
  tier: number;
  settlementId?: number | null;
  settlementName?: string | null;
  researcherName?: string;
  discoveredYear: number;
  effectSummary: string;
  isForbidden: boolean;
  backlashTriggered: boolean;
}

export interface HistoricalMemoryInfo {
  id: number;
  kind: string;
  subjectName: string;
  settlementId?: number | null;
  settlementName?: string | null;
  originYear: number;
  recordedYear: number;
  accuracy: number;
  distorted: boolean;
  narrative: string;
  misinterpretedVersion?: string | null;
  linkedEventId?: number | null;
}

export interface HistoricalConsequenceInfo {
  id: number;
  year: number;
  triggerEventId?: number | null;
  triggerEventType: string;
  category: string;
  settlementId?: number | null;
  settlementName?: string | null;
  factionId?: number | null;
  factionName?: string | null;
  summary: string;
  longTermEffect: string;
}

export interface UrbanDistrictInfo {
  settlementId: number;
  id: string;
  name: string;
  districtType: string;
  buildings: string[];
  populationShare: number;
  architectureStyle: string;
  damaged: boolean;
}

export interface LeyLineData {
  id: number;
  name: string;
  points: Array<[number, number]>;
  power: number;
}

export interface LeyNexusData {
  x: number;
  y: number;
  name: string;
}

export interface WildMagicZoneSite {
  id: number;
  x: number;
  y: number;
  radius: number;
  createdYear: number;
  expiresYear: number;
  originName: string;
  surgesCount?: number;
}

export interface ArcaneOrderSummary {
  id: string;
  name: string;
  school: string;
  foundedYear: number;
  active: boolean;
}

export interface GuildHistoryEntry {
  year: number;
  event: string;
  detail: string;
}

export interface GuildProfile {
  id: number;
  guildType: string;
  name: string;
  foundingYear: number;
  leaderName: string;
  membersCount: number;
  reputation: number;
  resources: number;
  territoryCount: number;
  alliedNames: string[];
  rivalNames: string[];
  historicalRecords: GuildHistoryEntry[];
  active: boolean;
}

export interface GuildBadge {
  id: number;
  name: string;
  guildType: string;
  label: string;
  isHq: boolean;
}

export interface PersonalityTraitBadge {
  id: string;
  label: string;
  tone: 'VIRTUE' | 'NEUTRAL' | 'VICE' | string;
  description: string;
}

export interface CharacterFlawBadge {
  id: string;
  label: string;
  category: 'COMPLEX' | 'FLAW' | string;
  description: string;
}

export interface CharacterAmbitionInfo {
  id: string;
  label: string;
  description: string;
  stage: number;
  stageLabel: string;
  progress: number;
  status: 'NONE' | 'ACTIVE' | 'FULFILLED' | 'FAILED' | 'ABANDONED' | string;
  history: string[];
}

/** An important person (top ~60 by renown) with a full D&D character sheet. */
export interface NotableInfo {
  id: number;
  name: string;
  title: string;
  house: string;
  race: string;
  subrace: string;
  role: string;
  cls: string;
  subclass: string | null;
  level: number;
  abilities: Record<string, number>;
  proficiencies: string[];
  saves: string[];
  profBonus: number;
  rulerSkills: Record<string, number>;
  birthYear: number;
  deathYear: number | null;
  deathCause: string | null;
  alive: boolean;
  settlementId: number | null;
  settlementName: string | null;
  renown: number;
  flags: string[];
  traits: Record<string, number>;
  personality: string;
  epithet?: string | null;
  personalityTraits?: PersonalityTraitBadge[];
  flaws?: CharacterFlawBadge[];
  goals?: string[];
  ambition?: CharacterAmbitionInfo | null;
  completedAmbitions?: string[];
  relicsCollected?: number;
  dragonsSlain?: number;
  planarMark?: string | null;
  planarPatron?: string | null;
  affliction?: string | null;
  afflictionVariant?: string | null;
  afflictionSire?: string | null;
  afflictionHidden?: boolean;
  eventIds: number[];
}

export interface PlanarLordInfo {
  id: number;
  name: string;
  epithet: string;
  plane: 'NINE_HELLS' | 'THE_ABYSS' | 'CELESTIAL_REALMS' | string;
  lordType: 'ARCHDEVIL' | 'DEMON_LORD' | 'ARCHANGEL' | string;
  factionAspect: string;
  rankOrder: number;
  personalityTraits: string[];
  flaws: string[];
  ambition: string;
  power: number;
  status: string;
  contractsBrokered: number;
  soulsClaimed: number;
  riftsOrDescentsLed: number;
  history: string[];
}

export interface SoulContractInfo {
  id: number;
  characterId: number;
  characterName: string;
  house: string;
  settlementId: number | null;
  settlementName: string | null;
  lordId: number;
  lordName: string;
  signedYear: number;
  dueYear: number;
  boonType: string;
  boonSummary: string;
  curseSummary: string;
  loopholeDifficulty: number;
  status: 'ACTIVE' | 'COLLECTED' | 'LOOPHOLE_BROKEN' | 'REDEEMED' | string;
  resolvedYear: number | null;
  resolutionNote: string | null;
}

export interface CelestialHostInfo {
  id: number;
  x: number;
  y: number;
  descendedYear: number;
  expiresYear: number;
  strength: number;
  riftsClosed: number;
  tilesPurified: number;
  vassalsLiberated: number;
  active: boolean;
  lordId?: number | null;
  lordName?: string | null;
  aspect?: string;
}

export interface InfernalPactInfo {
  id: number;
  factionId: number;
  factionName: string;
  signedYear: number;
  brokenYear: number | null;
  active: boolean;
  lordId?: number | null;
  lordName?: string | null;
}

export interface PirateHavenInfo {
  id: number;
  name: string;
  x: number;
  y: number;
  foundedYear: number;
  captainName: string;
  captainRace: string;
  captainTraits: string[];
  captainFlaws: string[];
  captainAmbition: string;
  fleetStrength: number;
  plunder: number;
  raidsConducted: number;
  sponsorFactionId: number | null;
  sponsorFactionName: string | null;
  sponsorUntilYear: number;
  status: 'ACTIVE' | 'PRIVATEER' | 'PIRATE_REPUBLIC' | 'PURGED' | string;
  resolvedYear: number | null;
  republicSettlementId: number | null;
  history: string[];
}

export interface MercenaryCompanyInfo {
  id: number;
  name: string;
  motto: string;
  foundedYear: number;
  homeSettlementName: string | null;
  captainName: string;
  captainRace: string;
  captainTraits: string[];
  captainFlaws: string[];
  captainAmbition: string;
  strength: number;
  reputation: number;
  treasury: number;
  hiredByFactionId: number | null;
  hiredByFactionName: string | null;
  hiredWarId: number | null;
  contractUntilYear: number;
  warsFought: number;
  betrayalsCount: number;
  status: 'IDLE' | 'HIRED' | 'MUTINOUS' | 'PRINCIPALITY' | 'DISBANDED' | string;
  principalityFactionName: string | null;
  history: string[];
}

export interface GreatWonderInfo {
  id: number;
  archetypeId: string;
  archetypeLabel: string;
  name: string;
  category: string;
  isForbidden: boolean;
  settlementId: number;
  settlementName: string;
  factionId: number;
  factionName: string;
  founderHouse: string;
  x: number;
  y: number;
  status: 'UNDER_CONSTRUCTION' | 'COMPLETED' | 'DAMAGED' | 'RUINED' | 'ABANDONED' | string;
  stage: number;
  stageLabel: string;
  progress: number;
  repairProgress: number;
  startedYear: number;
  completedYear: number | null;
  ruinedYear: number | null;
  ruinedBy: string | null;
  generationsSpan: number;
  builders: string[];
  timesCaptured: number;
  timesSabotaged: number;
  timesRestored: number;
  prestigeValue: number;
  bonusSummary: string;
  contestedRace: boolean;
  history: string[];
}

export interface WorldCouncilInfo {
  id: number;
  councilType: string;
  name: string;
  year: number;
  hostSettlementId: number;
  hostSettlementName: string;
  hostX: number;
  hostY: number;
  convenerFactionId: number;
  convenerFactionName: string;
  triggerReason: string;
  targetFactionId: number | null;
  targetFactionName: string | null;
  ayes: string[];
  nays: string[];
  abstains: string[];
  passed: boolean;
  treatyId: number | null;
  outcomeSummary: string;
}

export interface MultilateralTreatyInfo {
  id: number;
  councilId: number;
  treatyType: string;
  name: string;
  signedYear: number;
  expiresYear: number;
  hostSettlementId: number;
  hostSettlementName: string;
  targetFactionId: number | null;
  targetFactionName: string | null;
  signatoryFactionIds: number[];
  signatoryNames: string[];
  violatorFactionIds: number[];
  violatorNames: string[];
  effectSummary: string;
  active: boolean;
  enforcementWars: number;
  history: string[];
}

export interface VampireCovenInfo {
  id: number;
  name: string;
  bloodlineHouse: string;
  lordCharacterId: number;
  lordName: string;
  settlementId: number;
  settlementName: string;
  x: number;
  y: number;
  foundedYear: number;
  exposedYear: number | null;
  purgedYear: number | null;
  masqueradeSuspicion: number;
  power: number;
  memberNames: string[];
  feedingsCount: number;
  status: 'HIDDEN' | 'NIGHT_COURT' | 'PURGED' | string;
  history: string[];
}

export interface LycanPackInfo {
  id: number;
  name: string;
  variant: 'Werewolf' | 'Werebear' | 'Weretiger' | string;
  biome: string;
  x: number;
  y: number;
  foundedYear: number;
  purgedYear: number | null;
  alphaName: string;
  alphaRace: string;
  strength: number;
  rampagesCount: number;
  infectedCount: number;
  holdSettlementId: number | null;
  holdSettlementName: string | null;
  status: 'ROAMING' | 'HOLD_RULED' | 'PURGED' | string;
  history: string[];
}

export interface HunterOrderInfo {
  id: number;
  name: string;
  headquartersSettlementId: number;
  headquartersName: string;
  foundedYear: number;
  grandmasterName: string;
  zeal: number;
  vampiresSlain: number;
  lycansSlain: number;
  covensPurged: number;
  packsPurged: number;
  curesPerformed: number;
  active: boolean;
  history: string[];
}

export interface TerrainScarInfo {
  id: number;
  scarType: string;
  name: string;
  x: number;
  y: number;
  radius: number;
  createdYear: number;
  causeSummary: string;
  mutatedBiome: string | null;
  tilesMutated: number;
  casualties: number;
  healable: boolean;
  healedFraction: number;
  landmarkId: number | null;
}

export interface MapLandmarkInfo {
  id: number;
  kind: string;
  origin: 'NATURAL' | 'HISTORY' | string;
  name: string;
  x: number;
  y: number;
  createdYear: number;
  biome: string;
  description: string;
  localBonusSummary: string;
  leyBonus: number;
  mineralBonus: number;
  defenseBonus: number;
  prestigeBonus: number;
  scarId: number | null;
  relatedSettlementName: string | null;
}

export interface NobleHouseSummary {
  name: string;
  race: string;
  foundedYear: number;
  extinctYear: number | null;
  prestige: number;
  marriedHouses: string[];
  rivalHouses: string[];
  marriagesCount: number;
  assassinationsPlotted: number;
  claimsPressed: number;
}

export interface AncientCivilizationSummary {
  id: string;
  name: string;
  archetype: string;
  raceLabel: string;
  riseYear: number;
  fallYear: number;
  fallCause: string;
  ruinName: string;
  artifactName: string | null;
  languageName: string;
  secretId: string;
  secretName: string;
  secretEffect: string;
  decipherProgress: number;
  languageDeciphered: boolean;
  decipheredYear: number | null;
  decipheredByName: string | null;
  secretUnlocked: boolean;
  secretUnlockedYear: number | null;
  backfiresCount: number;
}

export interface CultureProfile {
  id: string;
  name: string;
  ethos: string;
  nativeLanguage: string;
  languageFamily: string;
  originRace: string;
  foundedYear: number;
  extinctYear: number | null;
  parentCultureIds: string[];
  socialValues: string[];
  legalSystem: string;
  architectureStyle: string;
  marriageCustom: string;
  funeralTradition: string;
  culturalTraditions: string[];
  isHybrid: boolean;
  shiftsCount: number;
}

export interface FactionInfo {
  id: number;
  name: string;
  tier: string;
  governmentType: string;
  race: string;
  subraceId: string;
  rulingHouse: string;
  capitalSettlementId: number;
  rulerId: number | null;
  ideology: string;
  foundedYear: number;
  collapsedYear: number | null;
  alive: boolean;
}

export interface WarInfo {
  id: number;
  attackerFactionId: number;
  defenderFactionId: number;
  attackerAllies: number[];
  defenderAllies: number[];
  startYear: number;
  endYear: number | null;
  outcome: string | null;
  casusBelli: string;
  casualties: number;
  active: boolean;
}

export interface LanguageInfo {
  id: string;
  name: string;
  familyName: string;
  parentLanguageId: string | null;
  secondaryParentId?: string | null;
  foundedYear: number;
  extinctYear: number | null;
  evolutionStage: string;
  evolutionGeneration: number;
  isCreole: boolean;
}

export interface WorldMetadata {
  width: number;
  height: number;
  seed: number;
  years: number;
  outcome: string;
  dangerCorridorX: number;
  sourceLabel: string;
  everBondedHouses: string[];
  biomeGrid?: BiomeGridData | null;
  rifts?: RiftSite[];
  deadMagicZones?: DeadMagicZoneSite[];
  artifacts?: ArtifactBiography[];
  pantheon?: DeitySummary[];
  leyLines?: LeyLineData[];
  leyNexuses?: LeyNexusData[];
  wildMagicZones?: WildMagicZoneSite[];
  arcaneOrders?: ArcaneOrderSummary[];
  guilds?: GuildProfile[];
  notables?: NotableInfo[];
  factions?: FactionInfo[];
  wars?: WarInfo[];
  languages?: LanguageInfo[];
  nobleHouses?: NobleHouseSummary[];
  ancientCivilizations?: AncientCivilizationSummary[];
  ancientSettlements?: AncientSettlementSite[];
  institutions?: InstitutionInfo[];
  discoveries?: MagicalDiscoveryInfo[];
  memories?: HistoricalMemoryInfo[];
  consequences?: HistoricalConsequenceInfo[];
  urbanDistricts?: UrbanDistrictInfo[];
  planarLords?: PlanarLordInfo[];
  soulContracts?: SoulContractInfo[];
  celestialHosts?: CelestialHostInfo[];
  infernalPacts?: InfernalPactInfo[];
  pirateHavens?: PirateHavenInfo[];
  mercenaryCompanies?: MercenaryCompanyInfo[];
  greatWonders?: GreatWonderInfo[];
  worldCouncils?: WorldCouncilInfo[];
  multilateralTreaties?: MultilateralTreatyInfo[];
  vampireCovens?: VampireCovenInfo[];
  lycanPacks?: LycanPackInfo[];
  hunterOrders?: HunterOrderInfo[];
  terrainScars?: TerrainScarInfo[];
  mapLandmarks?: MapLandmarkInfo[];
  cultures?: CultureProfile[];
  ages?: HistoricalAge[];
}

export interface RegionSite {
  id: number;
  name: string;
  biome: string;
  x: number;
  y: number;
  isDangerZone: boolean;
}

export interface PartyMemberInfo {
  name: string;
  race: string;
  cls: string;
  level: number;
}

export interface ActivePartyFrame {
  id: number;
  name: string;
  x: number;
  y: number;
  targetX: number;
  targetY: number;
  avgLevel: number;
  tier: number;
  questType: string;
  questLabel: string;
  questsCompleted: number;
  members: PartyMemberInfo[];
}

export interface ActiveQuestFrame {
  id: number;
  questType: string;
  title: string;
  x: number;
  y: number;
  status: 'OPEN' | 'CLAIMED' | string;
  minTier: number;
  failedAttempts: number;
}

export interface ActiveJourneyFrame {
  id: number;
  kind: 'EXPLORERS' | 'COLONISTS' | 'MIGRANTS' | 'ENVOY' | string;
  mode: 'LAND' | 'SEA' | string;
  factionId: number;
  departYear: number;
  arriveYear: number;
  destContinent: number;
  waypoints: Array<[number, number]>;
  proposal?: string | null;
}

export interface FactionRelationFrame {
  a: number;
  b: number;
  status: string;
  score: number;
  embargo: boolean;
  tradePact: boolean;
  embassy: boolean;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
}

export interface ActiveTradeRouteFrame {
  id: number;
  exporterId: number;
  exporterName: string;
  importerId: number;
  importerName: string;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  commodity: string;
  mode: 'LAND' | 'SEA' | string;
  status: 'ACTIVE' | 'DISRUPTED' | string;
  dependency: number;
  cause: string | null;
  smuggled?: boolean;
  overseas?: boolean;
}

export interface LivingDungeonFrame {
  id: number;
  name: string;
  originRace: string;
  biome: string;
  x: number;
  y: number;
  createdYear: number;
  fallCause: string;
  layersExplored: number;
  maxLayers: number;
  status: 'INTACT' | 'PARTIAL' | 'DEPLETED' | string;
  dangerTier: number;
  buriedTechsCount: number;
  sealedThreat: string | null;
  sealedThreatAwakened: boolean;
  isPrimordial?: boolean;
  ancientCivName?: string | null;
}

export interface ActiveMigrationFrame {
  id: number;
  year: number;
  cause: 'WAR' | 'DISASTER' | 'DISCRIMINATION' | 'ECONOMIC' | string;
  causeDetail: string;
  originName: string;
  destName: string;
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  race: string;
  count: number;
  accepted: boolean;
  culturalExchange: boolean;
}

export interface SettlementFrame {
  id: number;
  name: string;
  x: number;
  y: number;
  population: number;
  house: string;
  ruler: string;
  tech: number;
  biome: string;
  danger: boolean;
  shielded: boolean;
  status: 'active' | 'destroyed';
  faction?: string;
  hasArchive?: boolean;
  knownTechsCount?: number;
  race?: string;
  subrace?: string;
  isLichRuled?: boolean;
  undeadRatio?: number;
  shadowCells?: string[];
  rulerId?: number | null;
  rulerClass?: string;
  rulerLevel?: number;
  artifacts?: ArtifactBadge[];
  tradeImports?: string[];
  tradeExports?: string[];
  tradeShockYears?: number;
  tradeUnrest?: number;
  dominantFaithId?: string | null;
  faithSect?: string | null;
  faithDevotion?: number;
  isApocalypticCult?: boolean;
  apocalypticCultName?: string | null;
  arcaneLevel?: number;
  leyFlux?: number;
  academyName?: string | null;
  arcaneOrderName?: string | null;
  hasMythal?: boolean;
  mythalName?: string | null;
  guilds?: GuildBadge[];
  urbanTier?: string;
  buildings?: string[];
  regentName?: string | null;
  regentHouse?: string | null;
  marriedHouses?: string[];
  rivalHouses?: string[];
  claimsCount?: number;
  diaspora?: Record<string, number>;
  culturalDiversity?: number;
  refugeeStrainYears?: number;
  ancientSecrets?: string[];
  decipheredLanguages?: string[];
  civicTraditions?: string[];
  lastFestival?: string | null;
  cultureId?: string | null;
  cultureName?: string | null;
  rulerEpithet?: string | null;
  rulerPersonalityTraits?: string[];
  rulerAmbition?: string | null;
  rulerAmbitionProgress?: number;
  rulerFlaws?: string[];
  hasInfernalPact?: boolean;
  divineTyranny?: boolean;
  divineTyrannyLord?: string | null;
  angelicSanctuary?: boolean;
  rulerPlanarMark?: string | null;
  rulerPlanarPatron?: string | null;
  isPirateRepublic?: boolean;
  isMercenaryPrincipality?: boolean;
  pirateThreat?: boolean;
  hiredMercenaryName?: string | null;
  wonderName?: string | null;
  wonderArchetype?: string | null;
  wonderStatus?: string | null;
  wonderProgress?: number;
  activeTreatiesCount?: number;
  isRogueState?: boolean;
  hostedCouncilName?: string | null;
  isNightCourt?: boolean;
  lycanOutbreak?: boolean;
  isLycanHold?: boolean;
  hunterOrderName?: string | null;
  rulerAffliction?: string | null;
  rulerAfflictionHidden?: boolean;
}

export interface SnapshotFrame {
  year: number;
  totalPopulation: number;
  activeSettlements: number;
  avgTechLevel: number;
  dragonbondHouses: number;
  dragonPopulation: number;
  weaveStability?: number;
  spellplagueActive?: boolean;
  migrationYear: boolean;
  activeParties?: ActivePartyFrame[];
  activeQuests?: ActiveQuestFrame[];
  activeTradeRoutes?: ActiveTradeRouteFrame[];
  livingDungeons?: LivingDungeonFrame[];
  activeMigrations?: ActiveMigrationFrame[];
  activeJourneys?: ActiveJourneyFrame[];
  factionRelations?: FactionRelationFrame[];
  settlements: SettlementFrame[];
}

export interface HistoryEvent {
  id: number;
  year: number;
  eventType: string;
  category: EventCategory;
  impactScore: number;
  actorIds: number[];
  settlementId: number | null;
  houseHint: string | null;
  summary: string;
  x?: number;
  y?: number;
  causeEventId?: number | null;
  rootEventId?: number | null;
  causeRelation?: string | null;
}

export interface HouseInfo {
  name: string;
  dragonbound: boolean;
  firstYear: number;
  lastYear: number;
  peakSettlements: number;
  eventCount: number;
}

export interface SimulationDataset {
  metadata: WorldMetadata;
  regions: RegionSite[];
  snapshots: SnapshotFrame[];
  events: HistoryEvent[];
  houses: HouseInfo[];
  majorEvents: HistoryEvent[];
  ages: HistoricalAge[];
  settlementCoords: Record<number, { x: number; y: number; name: string }>;
}

export function mapRawEventTypeToCategory(rawType: string): EventCategory {
  const upper = rawType.toUpperCase();
  if (
    upper === 'CATASTROPHE' ||
    upper === 'WAR' ||
    upper === 'DISCOVERY' ||
    upper === 'DECISION' ||
    upper === 'SUCCESSION'
  ) {
    return upper as EventCategory;
  }
  if (
    upper === 'CONTINENT_DISCOVERED' ||
    upper === 'FIRST_CONTACT' ||
    upper === 'THALASSOCRACY_RISES' ||
    upper === 'OVERSEAS_COLONY_FOUNDED'
  ) {
    return 'DISCOVERY';
  }
  if (
    upper === 'TRADE_EMBARGO' ||
    upper === 'ENVOY_LOST' ||
    upper === 'COLONY_SHIP_LOST' ||
    upper.endsWith('_LOST_AT_SEA')
  ) {
    return 'CATASTROPHE';
  }
  if (
    upper === 'TRADE_PACT_SIGNED' ||
    upper === 'EMBASSY_ESTABLISHED' ||
    upper === 'ENVOY_REJECTED' ||
    upper === 'EMBARGO_LIFTED' ||
    upper === 'COLONY_SHIP_DEPARTED' ||
    upper === 'OVERSEAS_MIGRATION_DEPARTED' ||
    upper === 'AREAL_SOUND_SHIFT'
  ) {
    return 'DECISION';
  }
  if (
    upper.includes('MIGRATION_BURN') ||
    upper === 'DRAGON_MIGRATION' ||
    upper.includes('RAZED') ||
    upper.includes('SURGE') ||
    upper.includes('BLIGHT') ||
    upper.includes('FAMINE') ||
    upper.includes('EXTINCTION') ||
    upper === 'DRAGONBOND_LOST' ||
    upper === 'ARCHIVE_BURNED' ||
    upper === 'TECH_LOST' ||
    upper === 'FACTION_COLLAPSED' ||
    upper.includes('PLAGUE') ||
    upper === 'VOLCANIC_ERUPTION' ||
    upper === 'TUNDRA_BLIZZARD' ||
    upper === 'COASTAL_STORM' ||
    upper === 'ABYSSAL_RIFT_OPENED' ||
    upper === 'APEX_RAMPAGE' ||
    upper === 'TRADE_ROUTE_BLOCKED' ||
    upper === 'CORPSE_BOMB_OUTBREAK' ||
    upper === 'SPECIES_EXTINCT' ||
    upper === 'SPELLPLAGUE_TRIGGERED' ||
    upper === 'DEAD_MAGIC_ZONE_FORMED' ||
    upper === 'NECROPOLIS_RISEN' ||
    upper === 'CULT_WHISPER' ||
    upper === 'PARTY_TPK' ||
    upper === 'QUEST_ESCALATED' ||
    upper === 'QUEST_EXPIRED' ||
    upper === 'ARTIFACT_BURIED' ||
    upper === 'TRADE_ROUTE_DISRUPTED' ||
    upper === 'ANCIENT_CURSE_BACKFIRE' ||
    upper === 'TRADE_SUPPLY_SHOCK' ||
    upper === 'DUNGEON_THREAT_AWAKENED' ||
    upper === 'DEITY_FALLEN' ||
    upper === 'APOCALYPTIC_CULT_BORN' ||
    upper === 'MAGICAL_CATASTROPHE' ||
    upper === 'WILD_MAGIC_ZONE_FORMED' ||
    upper === 'MYTHAL_SHATTERED' ||
    upper === 'SETTLEMENT_DECLINED' ||
    upper === 'BUILDING_DESTROYED' ||
    upper === 'WONDER_RAZED' ||
    upper === 'WONDER_UNREST' ||
    upper === 'LUNAR_RAMPAGE' ||
    upper === 'LYCANTHROPE_OUTBREAK' ||
    upper === 'LYCAN_HOLD_CLAIMED' ||
    upper === 'NIGHT_COURT_PROCLAIMED' ||
    upper === 'TERRAIN_MUTATED'
  ) {
    return 'CATASTROPHE';
  }
  if (
    upper.includes('WAR') ||
    upper.includes('CONQUERED') ||
    upper.includes('RAID') ||
    upper.includes('BATTLE') ||
    upper.includes('SACKED') ||
    upper.includes('SECESSION') ||
    upper === 'DEMON_INFIGHTING' ||
    upper === 'HOLY_WAR_DECLARED' ||
    upper === 'ANTI_LICH_CRUSADE' ||
    upper === 'ZHENTARIM_MERCENARIES' ||
    upper === 'ZHENTARIM_SABOTAGE' ||
    upper === 'ARTIFACT_LOOTED' ||
    upper === 'TRADE_WAR_DECLARED' ||
    upper === 'FAITH_SCHISM' ||
    upper === 'GUILD_ASSASSINATION' ||
    upper === 'GUILD_WAR' ||
    upper === 'GUILD_DEFIANCE' ||
    upper === 'SUCCESSION_DISPUTE' ||
    upper === 'REGENT_USURPATION' ||
    upper === 'AMBITIOUS_USURPATION' ||
    upper === 'FLAW_CRISIS' ||
    upper === 'AMBITION_BACKFIRE' ||
    upper === 'ARCHDEVIL_COUP' ||
    upper === 'ABYSSAL_CIVIL_WAR' ||
    upper === 'ABYSSAL_MUTATION' ||
    upper === 'DEMON_CULT_AWAKENED' ||
    upper === 'CAMBION_WARLORD_BORN' ||
    upper === 'DIVINE_TYRANNY_IMPOSED' ||
    upper === 'FALLEN_ZEALOT_TYRANT' ||
    upper === 'ARCHANGEL_FALLEN' ||
    upper === 'SOUL_COLLECTED' ||
    upper === 'PIRATE_RAID' ||
    upper === 'PIRATE_HAVEN_PURGED' ||
    upper === 'MERCENARY_BETRAYAL' ||
    upper === 'MERCENARY_CITY_SEIZED' ||
    upper === 'WONDER_CAPTURED' ||
    upper === 'WONDER_SABOTAGED' ||
    upper === 'WONDER_RACE_LOST' ||
    upper === 'TREATY_VIOLATED' ||
    upper === 'COUNCIL_ENFORCEMENT_WAR' ||
    upper === 'VAMPIRE_EXPOSED' ||
    upper === 'VAMPIRE_SLAIN' ||
    upper === 'LYCAN_PACK_PURGED' ||
    upper === 'SUPERNATURAL_CLASH' ||
    upper === 'COURT_ASSASSINATION' ||
    upper === 'ASSASSINATION_FOILED' ||
    upper === 'HOUSE_RIVALRY' ||
    upper === 'REFUGEE_EXODUS' ||
    upper === 'PERSECUTION_EXODUS' ||
    upper === 'REFUGEES_TURNED_AWAY' ||
    upper === 'REFUGEE_STRAIN'
  ) {
    return 'WAR';
  }
  if (
    upper === 'DRAGONBOND_FORGED' ||
    upper === 'ARTIFACT_FORGED' ||
    upper === 'ARTIFACT_REDISCOVERED' ||
    upper === 'TRADE_ROUTE_ESTABLISHED' ||
    upper === 'TRADE_ROUTE_RESTORED' ||
    upper === 'DUNGEON_FORMED' ||
    upper === 'DUNGEON_DELVED' ||
    upper === 'MORTAL_ASCENSION' ||
    upper === 'FAITH_CONVERTED' ||
    upper === 'MAGE_MIGRATION' ||
    upper === 'MAGICAL_ACADEMY_FOUNDED' ||
    upper === 'ARCANE_ORDER_FOUNDED' ||
    upper === 'MYTHAL_WOVEN' ||
    upper === 'WILD_MAGIC_ZONE_CALMED' ||
    upper.includes('BREAKTHROUGH') ||
    upper.includes('RELIC') ||
    upper.includes('FOUNDED') ||
    upper === 'HUMAN_ARRIVAL' ||
    upper === 'TECH_REDISCOVERED' ||
    upper === 'ARCHIVE_BUILT' ||
    upper === 'EMERGENT_RACE_BORN' ||
    upper === 'HYBRID_SETTLEMENT_FOUNDED' ||
    upper === 'ABYSSAL_RIFT_CLOSED' ||
    upper === 'TIEFLING_STIGMA_CLEARED' ||
    upper === 'FAUNA_DOMESTICATED' ||
    upper === 'DIVINE_CHOSEN_ANOINTED' ||
    upper === 'CELESTIAL_HOST_DESCENDED' ||
    upper === 'CELESTIAL_HOST_ASCENDED' ||
    upper === 'LAND_PURIFIED' ||
    upper === 'FORBIDDEN_RITUAL_SUCCEEDED' ||
    upper === 'SPELLPLAGUE_ENDED' ||
    upper === 'DEAD_MAGIC_ZONE_HEALED' ||
    upper === 'LICH_DESTROYED' ||
    upper === 'HARPER_RESCUE' ||
    upper === 'ENCLAVE_INTERVENTION' ||
    upper === 'PARTY_FORMED' ||
    upper === 'QUEST_POSTED' ||
    upper === 'QUEST_COMPLETED' ||
    upper === 'HERO_RETIRED' ||
    upper === 'ECONOMIC_MIGRATION' ||
    upper === 'CULTURAL_EXCHANGE' ||
    upper === 'ANCIENT_INSCRIPTION_FOUND' ||
    upper === 'LANGUAGE_DECIPHERED' ||
    upper === 'ANCIENT_SECRET_UNLOCKED' ||
    upper === 'CULTURE_HYBRIDIZED' ||
    upper === 'CULTURE_DIVERGED' ||
    upper === 'CULTURE_SHIFTED' ||
    upper === 'AMBITION_FULFILLED' ||
    upper === 'AMBITION_MILESTONE' ||
    upper === 'DRAGON_SLAIN' ||
    upper === 'RELIC_HOARD_COMPLETED' ||
    upper === 'PLANAR_ARTIFACT_FORGED' ||
    upper === 'ANGELIC_CHAMPION_BLESSED' ||
    upper === 'ANGELIC_SANCTUARY' ||
    upper === 'SOUL_CONTRACT_LOOPHOLE' ||
    upper === 'SOUL_CONTRACT_REDEEMED' ||
    upper === 'PIRATE_HAVEN_FOUNDED' ||
    upper === 'PIRATE_REPUBLIC_FOUNDED' ||
    upper === 'PRIVATEER_COMMISSIONED' ||
    upper === 'MERCENARY_HIRED' ||
    upper === 'WONDER_STARTED' ||
    upper === 'WONDER_COMPLETED' ||
    upper === 'WONDER_REPAIRED' ||
    upper === 'WONDER_RESTORED' ||
    upper === 'COUNCIL_CONVENED' ||
    upper === 'TREATY_RATIFIED' ||
    upper === 'PARTITION_STATE_LIBERATED' ||
    upper === 'AFFLICTION_CURED' ||
    upper === 'HUNTER_ORDER_FOUNDED' ||
    upper === 'LANDMARK_FORGED' ||
    upper === 'TRAIT_EVENT' ||
    upper === 'CHARACTER_CHANGED'
  ) {
    return 'DISCOVERY';
  }
  if (
    upper.includes('SUCCESSION') ||
    upper.includes('DYNASTY') ||
    upper.includes('COUP') ||
    upper === 'REALM_ELEVATED' ||
    upper === 'INFERNAL_PACT_SIGNED' ||
    upper === 'SOUL_CONTRACT_SIGNED' ||
    upper === 'PACT_BROKEN' ||
    upper === 'LICH_ASCENDED' ||
    upper === 'LICH_REFORMED' ||
    upper === 'LICH_RITUAL_FAILED' ||
    upper === 'MARRIAGE_ALLIANCE' ||
    upper === 'REGENCY_BEGUN' ||
    upper === 'REGENCY_ENDED' ||
    upper === 'INHERITANCE_CLAIMED' ||
    upper === 'ROYAL_WEDDING' ||
    upper === 'ROYAL_CORONATION' ||
    upper === 'ROYAL_FUNERAL'
  ) {
    return 'SUCCESSION';
  }
  return 'DECISION';
}

export function extractHouseHint(summary: string): string | null {
  const match = summary.match(/House\s+([A-Za-z0-9-]+)/);
  return match ? match[1] : null;
}

const DARK_HOUSE_PALETTE = [
  '#56b4d3',
  '#e09f3e',
  '#68c49a',
  '#d96b6b',
  '#a98de3',
  '#e38252',
  '#7cc4d9',
  '#c7b552',
  '#5eb886',
  '#d97ea8',
];

const PARCHMENT_HOUSE_PALETTE = [
  '#1f6b85',
  '#9a6214',
  '#1f6e52',
  '#a8322d',
  '#66439e',
  '#a64e24',
  '#2d5f78',
  '#7a6d14',
  '#2d6a42',
  '#8c345d',
];

export function getHouseColor(house: string, theme: ThemeMode): string {
  let hash = 2166136261;
  for (let i = 0; i < house.length; i++) {
    hash ^= house.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  const palette = theme === 'dark' ? DARK_HOUSE_PALETTE : PARCHMENT_HOUSE_PALETTE;
  return palette[Math.abs(hash) % palette.length];
}

export function getCategoryColor(category: EventCategory, theme: ThemeMode): string {
  if (theme === 'dark') {
    switch (category) {
      case 'CATASTROPHE':
        return '#e04f47';
      case 'WAR':
        return '#e37744';
      case 'DISCOVERY':
        return '#d4a24c';
      case 'SUCCESSION':
        return '#9f82db';
      case 'DECISION':
        return '#48b39a';
    }
  }
  switch (category) {
    case 'CATASTROPHE':
      return '#b52b27';
    case 'WAR':
      return '#b84b1e';
    case 'DISCOVERY':
      return '#9a6518';
    case 'SUCCESSION':
      return '#6845a3';
    case 'DECISION':
      return '#1d6e5c';
  }
}
