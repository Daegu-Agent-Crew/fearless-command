/** User-entered draft state and the rules that derive turns from it. */

export type Side = 'blue' | 'red';

export interface DraftInput {
  myTeamId: string;
  oppTeamId: string;
  mySide: Side;
  firstPickSide: Side;
  myWins: number;
  oppWins: number;
  locked: string[];
  /** actions[i] is draft step i + 1; null means the ban was skipped */
  actions: (string | null)[];
  roles: Record<string, string>;
}

export interface DraftStep {
  seq: number;
  kind: 'ban' | 'pick';
  mine: boolean;
  side: Side;
  /** Pick slot such as B1 or R3; bans are labelled "Ban" */
  label: string;
}

export const EMPTY_DRAFT: DraftInput = {
  myTeamId: '', oppTeamId: '', mySide: 'blue', firstPickSide: 'blue',
  myWins: 0, oppWins: 0, locked: [], actions: [], roles: {},
};

export const DRAFT_LENGTH = 20;
// F = team with first pick, S = the other team; lower case marks bans
const ORDER = 'fsfsfsFSSFFSsfsfSFFS';
const STORAGE_KEY = 'fearless-command.custom-draft.v1';

export const sameName = (a: string, b: string) => a.toLowerCase() === b.toLowerCase();
export const gameNumber = (d: DraftInput) => d.myWins + d.oppWins + 1;
export const lockLimit = (d: DraftInput) => 10 * (gameNumber(d) - 1);

export function draftSteps(d: DraftInput): DraftStep[] {
  const other: Side = d.firstPickSide === 'blue' ? 'red' : 'blue';
  const picks = { blue: 0, red: 0 };
  return [...ORDER].map((ch, i) => {
    const side = ch.toLowerCase() === 'f' ? d.firstPickSide : other;
    const kind = ch === ch.toLowerCase() ? 'ban' : 'pick';
    if (kind === 'pick') picks[side] += 1;
    return {
      seq: i + 1, kind, side, mine: side === d.mySide,
      label: kind === 'pick' ? `${side === 'blue' ? 'B' : 'R'}${picks[side]}` : 'Ban',
    };
  });
}

export function usedChampions(d: DraftInput): Set<string> {
  return new Set([...d.locked, ...d.actions.filter((a) => a !== null)].map((c) => c.toLowerCase()));
}

/** Why the draft can't be analyzed yet, or null when it can. */
export function blockedReason(d: DraftInput): string | null {
  if (!d.myTeamId || !d.oppTeamId) return 'Choose both teams.';
  if (d.myTeamId === d.oppTeamId) return 'Choose two different teams.';
  if (d.locked.length > lockLimit(d)) {
    return `Game ${gameNumber(d)} can have at most ${lockLimit(d)} locked champions. Remove ${d.locked.length - lockLimit(d)}.`;
  }
  const step = draftSteps(d)[d.actions.length];
  if (!step) return 'The draft is complete.';
  if (step.kind !== 'pick' || !step.mine) {
    return `Step ${step.seq} is ${step.mine ? 'your' : "the opponent's"} ${step.kind}. Fill it in to reach your next pick.`;
  }
  return null;
}

export function loadDraft(): DraftInput {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? 'null');
    if (saved && Array.isArray(saved.locked) && Array.isArray(saved.actions)) return { ...EMPTY_DRAFT, ...saved };
  } catch {
    // Unreadable or blocked storage: start empty
  }
  return EMPTY_DRAFT;
}

export function saveDraft(d: DraftInput): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(d));
  } catch {
    // Storage can be full or blocked; the draft still works for this visit
  }
}
