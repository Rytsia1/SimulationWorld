import type { NotableInfo } from './types';

export const ABILITIES = ['STR', 'DEX', 'CON', 'INT', 'WIS', 'CHA'] as const;

export const ABILITY_NAMES: Record<string, string> = {
  STR: 'Strength',
  DEX: 'Dexterity',
  CON: 'Constitution',
  INT: 'Intelligence',
  WIS: 'Wisdom',
  CHA: 'Charisma',
};

/** The 18 D&D skills with their governing ability, grouped by ability for display. */
export const SKILLS: Array<[string, string]> = [
  ['Athletics', 'STR'],
  ['Acrobatics', 'DEX'],
  ['Sleight of Hand', 'DEX'],
  ['Stealth', 'DEX'],
  ['Arcana', 'INT'],
  ['History', 'INT'],
  ['Investigation', 'INT'],
  ['Nature', 'INT'],
  ['Religion', 'INT'],
  ['Animal Handling', 'WIS'],
  ['Insight', 'WIS'],
  ['Medicine', 'WIS'],
  ['Perception', 'WIS'],
  ['Survival', 'WIS'],
  ['Deception', 'CHA'],
  ['Intimidation', 'CHA'],
  ['Performance', 'CHA'],
  ['Persuasion', 'CHA'],
];

export const modifier = (score: number): number => Math.floor((score - 10) / 2);

export const signed = (n: number): string => (n >= 0 ? `+${n}` : `\u2212${Math.abs(n)}`);

export function skillBonus(n: NotableInfo, skill: string, ability: string): number {
  return modifier(n.abilities[ability] ?? 10) + (n.proficiencies.includes(skill) ? n.profBonus : 0);
}

export function saveBonus(n: NotableInfo, ability: string): number {
  return modifier(n.abilities[ability] ?? 10) + (n.saves.includes(ability) ? n.profBonus : 0);
}

/** Was this person alive in `year`? Dead people stay listed, but only living ones appear on the map. */
export function aliveIn(n: NotableInfo, year: number): boolean {
  return year >= n.birthYear && (n.deathYear === null || year <= n.deathYear);
}
