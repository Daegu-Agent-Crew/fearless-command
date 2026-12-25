import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Calculator,
  CheckCircle2,
  Database,
  Eye,
  GitBranch,
  Layers,
  Loader2,
  Lock,
  Play,
  Plus,
  Radio,
  RotateCcw,
  Scale,
  Search,
  Shield,
  SlidersHorizontal,
  Sparkles,
  Users,
  X,
} from 'lucide-react';
import { fetchTeams, runCustomDraft } from '../api';
import type {
  CustomDraftResponse,
  FamiliarPick,
  PresetDetail,
  Recommendation,
  RosterRow,
  TeamSummary,
} from '../types';
import { CHAMP_ID_MAP } from '../utils/champAssets';
import { ChampPortrait, ChampSplashBg } from './ChampArt';

interface Props {
  backendMode: 'live' | 'demo';
  presetDetail: PresetDetail | null;
  onOpenDraftRoom: () => void;
}

const ROLES = ['TOP', 'JGL', 'MID', 'BOT', 'SUP'] as const;
type RoleKey = (typeof ROLES)[number];

/**
 * Clean local fallback League champion names (Riot display names only; zero GRID data)
 * merged with CHAMP_ID_MAP keys so Demo mode lets coaches test every dropdown smoothly.
 */
const FALLBACK_UI_CHAMPIONS: readonly string[] = [
  'Aatrox', 'Ahri', 'Akali', 'Alistar', 'Ambessa', 'Amumu', 'Anivia', 'Annie', 'Aphelios',
  'Ashe', 'Aurora', 'Azir', 'Bard', 'Blitzcrank', 'Brand', 'Braum', 'Caitlyn', 'Camille',
  'Cassiopeia', 'Corki', 'Darius', 'Diana', 'Draven', 'Ekko', 'Elise', 'Ezreal', 'Fiora',
  'Galio', 'Gangplank', 'Gnar', 'Gragas', 'Graves', 'Gwen', 'Hecarim', 'Hwei', 'Irelia',
  'Ivern', 'Janna', 'Jax', 'Jayce', 'Jhin', 'Jinx', 'Kalista', 'Karma', 'Karthus', 'Kassadin',
  'Kennen', 'Kindred', 'Leona', 'Lillia', 'Lissandra', 'Lucian', 'Lulu', 'Lux', 'Malphite',
  'Maokai', 'Mel', 'Milio', 'Mordekaiser', 'Morgana', 'Naafiri', 'Nami', 'Nautilus', 'Neeko',
  'Nidalee', 'Nocturne', 'Olaf', 'Orianna', 'Ornn', 'Pantheon', 'Poppy', 'Pyke', 'Qiyana',
  'Rakan', 'Rell', 'Renekton', 'Rumble', 'Ryze', 'Sejuani', 'Senna', 'Seraphine', 'Sett',
  'Shen', 'Sion', 'Sivir', 'Skarner', 'Smolder', 'Sona', 'Swain', 'Sylas', 'Syndra',
  'Taliyah', 'Thresh', 'Tristana', 'Trundle', 'Udyr', 'Urgot', 'Varus', 'Vayne', 'Veigar',
  'Vi', 'Viego', 'Viktor', 'Vladimir', 'Volibear', 'Xayah', 'Xerath', 'Yasuo', 'Yone',
  'Yorick', 'Yuumi', 'Zac', 'Zed', 'Zeri', 'Ziggs', 'Zilean', 'Zoe', 'Zyra',
];

interface TurnOption {
  seq: number;
  slotLabel: string;
  label: string;
  phase: 'R1' | 'R2';
  index: number;
}

function getMyTurnOptions(myIsBlue: boolean, blueHasFirstPick: boolean): TurnOption[] {
  const sideChar = myIsBlue ? 'B' : 'R';
  const myHasFirstPick = myIsBlue === blueHasFirstPick;
  const seqs = myHasFirstPick ? [7, 10, 11, 18, 19] : [8, 9, 12, 17, 20];
  return seqs.map((seq, idx) => ({
    seq,
    slotLabel: `${sideChar}${idx + 1}`,
    label: `${sideChar}${idx + 1} (Turn ${seq})`,
    phase: seq <= 12 ? 'R1' : 'R2',
    index: idx,
  }));
}

function parseChampRole(raw: string): { champion: string; role: string } {
  const match = raw.match(/^(.+?)\s*\(([^)]+)\)\s*$/);
  if (match) return { champion: match[1].trim(), role: match[2].trim() };
  return { champion: raw.trim(), role: '' };
}

function formatTiedHeadlineNames(champs: string[]): string {
  if (champs.length === 0) return '';
  if (champs.length <= 3) return champs.map((c) => c.toUpperCase()).join(' OR ');
  return `${champs.slice(0, 3).map((c) => c.toUpperCase()).join(' OR ')} +${champs.length - 3} more`;
}

function getTiedTooltip(rec: Recommendation): string {
  const margin = rec.sim_margin_95_pp;
  const gap = rec.gap_vs_tier_anchor_pp;
  if (typeof margin === 'number' && typeof gap === 'number') {
    return `Within ±${margin.toFixed(2)} pp 95% paired CRN simulation error (gap ${gap.toFixed(2)} pp)`;
  }
  return 'Within 95% paired CRN simulation error — treat as similar value';
}

/* -------------------------------------------------------------------------- */
/* Searchable Champion Chip Picker (Locks & Bans)                             */
/* -------------------------------------------------------------------------- */

interface ChampChipPickerProps {
  label: string;
  items: string[];
  availableChampions: string[];
  maxItems?: number;
  placeholder: string;
  chipTone?: 'amber' | 'sky' | 'red';
  onAdd: (champ: string) => void;
  onRemove: (champ: string) => void;
}

const ChampChipPicker: React.FC<ChampChipPickerProps> = ({
  label,
  items,
  availableChampions,
  maxItems,
  placeholder,
  chipTone = 'sky',
  onAdd,
  onRemove,
}) => {
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const atLimit = typeof maxItems === 'number' && items.length >= maxItems;

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = q
      ? availableChampions.filter((c) => c.toLowerCase().includes(q))
      : availableChampions;
    return list.slice(0, 30);
  }, [availableChampions, query]);

  const chipStyle =
    chipTone === 'amber'
      ? 'bg-amber-500/12 border-amber-400/35 text-amber-100'
      : chipTone === 'red'
        ? 'bg-[#EF4444]/10 border-[#EF4444]/35 text-rose-100'
        : 'bg-[#00AEEF]/10 border-[#00AEEF]/35 text-sky-100';

  const selectChamp = (champ: string) => {
    if (atLimit) return;
    onAdd(champ);
    setQuery('');
    setOpen(false);
  };

  return (
    <div ref={containerRef} className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
          {label}
        </span>
        <span className="text-[11px] font-semibold text-slate-500 tabular-nums">
          {typeof maxItems === 'number' ? `${items.length} / ${maxItems}` : `${items.length} locked`}
        </span>
      </div>

      {items.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {items.map((champ) => (
            <span
              key={champ}
              className={`inline-flex items-center gap-1.5 pl-1 pr-1.5 py-0.5 rounded-md border text-xs font-medium ${chipStyle}`}
            >
              <ChampPortrait name={champ} size="xs" dimmed={chipTone !== 'sky'} />
              <span>{champ}</span>
              <button
                type="button"
                onClick={() => onRemove(champ)}
                aria-label={`Remove ${champ}`}
                className="p-0.5 rounded hover:bg-white/10 text-slate-300 hover:text-white transition cursor-pointer"
              >
                <X className="w-3 h-3" />
              </button>
            </span>
          ))}
        </div>
      )}

      {!atLimit && (
        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-slate-500" />
          <input
            type="text"
            value={query}
            onFocus={() => setOpen(true)}
            onChange={(e) => {
              setQuery(e.target.value);
              setOpen(true);
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && filtered.length > 0) {
                e.preventDefault();
                selectChamp(filtered[0]);
              } else if (e.key === 'Escape') {
                setOpen(false);
              }
            }}
            placeholder={placeholder}
            className="w-full pl-8 pr-3 py-1.5 rounded-lg bg-[#0B0F17] border border-[#243044] text-xs text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-[#00AEEF] transition"
          />

          {open && (
            <div className="absolute z-30 mt-1 w-full max-h-48 overflow-y-auto rounded-lg bg-[#0B0F17] border border-[#243044] shadow-2xl divide-y divide-[#1A2436]">
              {filtered.length === 0 ? (
                <div className="px-3 py-2 text-xs text-slate-500">No available champion matches</div>
              ) : (
                filtered.map((champ) => (
                  <button
                    key={champ}
                    type="button"
                    onMouseDown={(e) => {
                      e.preventDefault();
                      selectChamp(champ);
                    }}
                    className="w-full px-2.5 py-1.5 flex items-center justify-between gap-2 text-left text-xs text-slate-200 hover:bg-[#131A26] hover:text-white transition cursor-pointer"
                  >
                    <span className="inline-flex items-center gap-2 min-w-0">
                      <ChampPortrait name={champ} size="xs" />
                      <span className="truncate font-medium">{champ}</span>
                    </span>
                    <Plus className="w-3 h-3 text-[#00AEEF] shrink-0" />
                  </button>
                ))
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/* Role Slot Picker (5v5 Picks — Zero Duplicate Picks)                        */
/* -------------------------------------------------------------------------- */

interface RoleSlotPickerProps {
  role: RoleKey;
  playerName?: string;
  value?: string;
  availableChampions: string[];
  accentBlue?: boolean;
  onSelect: (champ: string) => void;
  onClear: () => void;
}

const RoleSlotPicker: React.FC<RoleSlotPickerProps> = ({
  role,
  playerName,
  value,
  availableChampions,
  accentBlue = true,
  onSelect,
  onClear,
}) => {
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = q
      ? availableChampions.filter((c) => c.toLowerCase().includes(q))
      : availableChampions;
    return list.slice(0, 25);
  }, [availableChampions, query]);

  if (value) {
    return (
      <div
        className={`rounded-lg px-2.5 py-1.5 border flex items-center justify-between gap-2 ${
          accentBlue
            ? 'bg-[#0B0F17] border-[#00AEEF]/40'
            : 'bg-[#0B0F17] border-[#243044]'
        }`}
      >
        <div className="flex items-center gap-2 min-w-0">
          <ChampPortrait name={value} size="xs" />
          <div className="min-w-0">
            <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 truncate">
              {role}
              {playerName ? ` · ${playerName}` : ''}
            </div>
            <div className="text-xs font-bold text-white truncate">{value}</div>
          </div>
        </div>
        <button
          type="button"
          onClick={onClear}
          title={`Clear ${role} pick`}
          aria-label={`Clear ${role} pick (${value})`}
          className="p-1 rounded text-slate-400 hover:text-white hover:bg-[#1A2436] transition cursor-pointer shrink-0"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      </div>
    );
  }

  return (
    <div ref={containerRef} className="relative">
      <div className="rounded-lg px-2.5 py-1.5 border border-dashed border-[#243044] bg-[#0B0F17]/60 focus-within:border-[#00AEEF] transition">
        <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500 truncate mb-0.5">
          {role}
          {playerName ? ` · ${playerName}` : ''}
        </div>
        <input
          type="text"
          value={query}
          onFocus={() => setOpen(true)}
          onChange={(e) => {
            setQuery(e.target.value);
            setOpen(true);
          }}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && filtered.length > 0) {
              e.preventDefault();
              onSelect(filtered[0]);
              setQuery('');
              setOpen(false);
            } else if (e.key === 'Escape') {
              setOpen(false);
            }
          }}
          placeholder="Open — search champ…"
          className="w-full bg-transparent text-xs text-slate-100 placeholder:text-slate-500 focus:outline-none"
        />
      </div>

      {open && (
        <div className="absolute z-30 mt-1 w-full max-h-44 overflow-y-auto rounded-lg bg-[#0B0F17] border border-[#243044] shadow-2xl divide-y divide-[#1A2436]">
          {filtered.length === 0 ? (
            <div className="px-2.5 py-2 text-xs text-slate-500">No match</div>
          ) : (
            filtered.map((champ) => (
              <button
                key={champ}
                type="button"
                onMouseDown={(e) => {
                  e.preventDefault();
                  onSelect(champ);
                  setQuery('');
                  setOpen(false);
                }}
                className="w-full px-2.5 py-1.5 flex items-center gap-2 text-left text-xs text-slate-200 hover:bg-[#131A26] hover:text-white transition cursor-pointer"
              >
                <ChampPortrait name={champ} size="xs" />
                <span className="truncate font-medium">{champ}</span>
              </button>
            ))
          )}
        </div>
      )}
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/* Searchable Team Select with Elo + Roster Preview                           */
/* -------------------------------------------------------------------------- */

interface TeamSelectorProps {
  label: string;
  teams: TeamSummary[];
  selectedId: string;
  onChange: (id: string) => void;
  accent?: 'sky' | 'amber';
}

const TeamSelector: React.FC<TeamSelectorProps> = ({
  label,
  teams,
  selectedId,
  onChange,
  accent = 'sky',
}) => {
  const [filter, setFilter] = useState('');

  const filteredTeams = useMemo(() => {
    const q = filter.trim().toLowerCase();
    if (!q) return teams;
    const matches = teams.filter((t) => t.name.toLowerCase().includes(q));
    // Always keep the currently selected team in the <select> options
    const current = teams.find((t) => t.id === selectedId);
    if (current && !matches.some((t) => t.id === current.id)) {
      return [current, ...matches];
    }
    return matches;
  }, [teams, filter, selectedId]);

  const selectedTeam = useMemo(
    () => teams.find((t) => t.id === selectedId) ?? null,
    [teams, selectedId],
  );

  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between gap-2">
        <label className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
          {label}
        </label>
        {selectedTeam && (
          <span
            className={`text-[10px] font-bold px-1.5 py-0.5 rounded border tabular-nums ${
              accent === 'sky'
                ? 'bg-[#00AEEF]/12 border-[#00AEEF]/35 text-[#00AEEF]'
                : 'bg-amber-500/12 border-amber-400/35 text-amber-200'
            }`}
          >
            Elo {Math.round(selectedTeam.elo)}
          </span>
        )}
      </div>

      {teams.length > 8 && (
        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 w-3 h-3 text-slate-500" />
          <input
            type="text"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder={`Filter ${label.toLowerCase()}…`}
            className="w-full pl-7 pr-2.5 py-1 rounded-md bg-[#0B0F17]/80 border border-[#243044] text-[11px] text-slate-200 placeholder:text-slate-500 focus:outline-none focus:border-[#00AEEF] transition"
          />
        </div>
      )}

      <select
        value={selectedId}
        onChange={(e) => onChange(e.target.value)}
        aria-label={label}
        className="w-full px-2.5 py-2 rounded-lg bg-[#0B0F17] border border-[#243044] text-xs font-semibold text-slate-100 focus:outline-none focus:border-[#00AEEF] transition cursor-pointer"
      >
        {filteredTeams.map((t) => (
          <option key={t.id} value={t.id} className="bg-[#0B0F17] text-slate-100">
            {t.name} (Elo {Math.round(t.elo)})
          </option>
        ))}
      </select>

      {selectedTeam?.roster && (
        <div className="flex flex-wrap gap-1 pt-0.5">
          {ROLES.map((r) => {
            const pName = selectedTeam.roster[r];
            if (!pName) return null;
            return (
              <span
                key={r}
                className="text-[10px] px-1.5 py-0.5 rounded bg-[#0B0F17] border border-[#243044] text-slate-300"
              >
                <span className="text-slate-500 font-bold mr-1">{r}</span>
                {pName}
              </span>
            );
          })}
        </div>
      )}
    </div>
  );
};

/* -------------------------------------------------------------------------- */
/* Status badge helper for Opponent Fearless Pool Pressure                    */
/* -------------------------------------------------------------------------- */

function getStatusPillClass(status?: string): string {
  switch ((status ?? 'AVAILABLE').toUpperCase()) {
    case 'PICKED':
      return 'bg-[#00AEEF]/15 border-[#00AEEF]/40 text-[#00AEEF]';
    case 'BANNED':
      return 'bg-[#EF4444]/15 border-[#EF4444]/40 text-rose-300';
    case 'LOCKED':
      return 'bg-amber-500/15 border-amber-400/40 text-amber-200';
    default:
      return 'bg-emerald-500/12 border-emerald-500/35 text-emerald-300';
  }
}

/* -------------------------------------------------------------------------- */
/* Draft input persistence (localStorage)                                     */
/* -------------------------------------------------------------------------- */

const CUSTOM_DRAFT_STORAGE_KEY = 'fc.customDraft.inputs.v1';

interface PersistedDraftInputs {
  myTeamId: string;
  oppTeamId: string;
  gameNumber: number;
  myWins: number;
  oppWins: number;
  myIsBlue: boolean;
  blueHasFirstPick: boolean;
  seq: number;
  lockedPrior: string[];
  bansMy: string[];
  bansOpp: string[];
  myPicksMap: Record<string, string>;
  oppPicksMap: Record<string, string>;
}

const DEFAULT_DRAFT_INPUTS: PersistedDraftInputs = {
  myTeamId: '',
  oppTeamId: '',
  gameNumber: 1,
  myWins: 0,
  oppWins: 0,
  myIsBlue: true,
  blueHasFirstPick: true,
  seq: 7,
  lockedPrior: [],
  bansMy: [],
  bansOpp: [],
  myPicksMap: {},
  oppPicksMap: {},
};

function sanitizeChampionList(value: unknown, max: number): string[] {
  if (!Array.isArray(value)) return [];
  return value
    .filter((v): v is string => typeof v === 'string' && v.trim().length > 0)
    .slice(0, max);
}

function sanitizePickMap(value: unknown): Record<string, string> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return {};
  const out: Record<string, string> = {};
  for (const role of ROLES) {
    const v = (value as Record<string, unknown>)[role];
    if (typeof v === 'string' && v.trim().length > 0) out[role] = v;
  }
  return out;
}

function sanitizeInt(value: unknown, fallback: number, min: number, max: number): number {
  if (typeof value !== 'number' || !Number.isFinite(value)) return fallback;
  const n = Math.trunc(value);
  return n < min || n > max ? fallback : n;
}

/**
 * Reads saved builder inputs. Any missing, malformed or inaccessible storage
 * silently falls back to defaults so the builder never crashes.
 */
function loadPersistedDraftInputs(): PersistedDraftInputs {
  try {
    if (typeof window === 'undefined' || !window.localStorage) {
      return { ...DEFAULT_DRAFT_INPUTS };
    }
    const raw = window.localStorage.getItem(CUSTOM_DRAFT_STORAGE_KEY);
    if (!raw) return { ...DEFAULT_DRAFT_INPUTS };
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      return { ...DEFAULT_DRAFT_INPUTS };
    }
    const data = parsed as Record<string, unknown>;
    const myIsBlue = typeof data.myIsBlue === 'boolean' ? data.myIsBlue : true;
    const blueHasFirstPick =
      typeof data.blueHasFirstPick === 'boolean' ? data.blueHasFirstPick : true;
    const validSeqs = getMyTurnOptions(myIsBlue, blueHasFirstPick).map((o) => o.seq);
    const candidateSeq = sanitizeInt(data.seq, validSeqs[0], 1, 20);
    const seq = validSeqs.includes(candidateSeq) ? candidateSeq : validSeqs[0];
    const gameNumber = sanitizeInt(data.gameNumber, 1, 1, 5);
    const myTeamId = typeof data.myTeamId === 'string' ? data.myTeamId : '';
    const storedOppTeamId = typeof data.oppTeamId === 'string' ? data.oppTeamId : '';
    const oppTeamId = storedOppTeamId && storedOppTeamId === myTeamId ? '' : storedOppTeamId;
    return {
      myTeamId,
      oppTeamId,
      gameNumber,
      myWins: sanitizeInt(data.myWins, 0, 0, 3),
      oppWins: sanitizeInt(data.oppWins, 0, 0, 3),
      myIsBlue,
      blueHasFirstPick,
      seq,
      lockedPrior: gameNumber >= 2 ? sanitizeChampionList(data.lockedPrior, 20) : [],
      bansMy: sanitizeChampionList(data.bansMy, 5),
      bansOpp: sanitizeChampionList(data.bansOpp, 5),
      myPicksMap: sanitizePickMap(data.myPicksMap),
      oppPicksMap: sanitizePickMap(data.oppPicksMap),
    };
  } catch {
    return { ...DEFAULT_DRAFT_INPUTS };
  }
}

/* -------------------------------------------------------------------------- */
/* Main CustomDraftBuilder Component                                          */
/* -------------------------------------------------------------------------- */

export const CustomDraftBuilder: React.FC<Props> = ({
  backendMode,
  presetDetail,
  onOpenDraftRoom,
}) => {
  const [teams, setTeams] = useState<TeamSummary[]>([]);
  const [champions, setChampions] = useState<string[]>([]);
  const [teamsLoaded, setTeamsLoaded] = useState(false);

  // Builder state — seeded once from localStorage so tab switches & reloads keep inputs
  const [savedInputs] = useState<PersistedDraftInputs>(loadPersistedDraftInputs);
  const [myTeamId, setMyTeamId] = useState(savedInputs.myTeamId);
  const [oppTeamId, setOppTeamId] = useState(savedInputs.oppTeamId);
  const [gameNumber, setGameNumber] = useState<number>(savedInputs.gameNumber);
  const [myWins, setMyWins] = useState<number>(savedInputs.myWins);
  const [oppWins, setOppWins] = useState<number>(savedInputs.oppWins);
  const [myIsBlue, setMyIsBlue] = useState<boolean>(savedInputs.myIsBlue);
  const [blueHasFirstPick, setBlueHasFirstPick] = useState<boolean>(savedInputs.blueHasFirstPick);
  const [seq, setSeq] = useState<number>(savedInputs.seq);
  const [lockedPrior, setLockedPrior] = useState<string[]>(savedInputs.lockedPrior);
  const [bansMy, setBansMy] = useState<string[]>(savedInputs.bansMy);
  const [bansOpp, setBansOpp] = useState<string[]>(savedInputs.bansOpp);
  const [myPicksMap, setMyPicksMap] = useState<Record<string, string>>(savedInputs.myPicksMap);
  const [oppPicksMap, setOppPicksMap] = useState<Record<string, string>>(savedInputs.oppPicksMap);
  const demoBannerRef = useRef<HTMLDivElement | null>(null);
  const demoPulseTimerRef = useRef<number | null>(null);
  const [demoBannerPulse, setDemoBannerPulse] = useState(false);

  // Calculation state
  const [calculating, setCalculating] = useState(false);
  const [simulatingChamp, setSimulatingChamp] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [result, setResult] = useState<CustomDraftResponse | null>(null);
  const [selectedCustomChamp, setSelectedCustomChamp] = useState<string>('');
  const [showAllRecs, setShowAllRecs] = useState(false);

  // Auto-save every builder input change (best-effort; storage failures are ignored)
  useEffect(() => {
    try {
      const payload: PersistedDraftInputs = {
        myTeamId,
        oppTeamId,
        gameNumber,
        myWins,
        oppWins,
        myIsBlue,
        blueHasFirstPick,
        seq,
        lockedPrior,
        bansMy,
        bansOpp,
        myPicksMap,
        oppPicksMap,
      };
      window.localStorage.setItem(CUSTOM_DRAFT_STORAGE_KEY, JSON.stringify(payload));
    } catch {
      /* localStorage unavailable or quota exceeded — keep working in memory */
    }
  }, [
    myTeamId,
    oppTeamId,
    gameNumber,
    myWins,
    oppWins,
    myIsBlue,
    blueHasFirstPick,
    seq,
    lockedPrior,
    bansMy,
    bansOpp,
    myPicksMap,
    oppPicksMap,
  ]);

  useEffect(() => {
    return () => {
      if (demoPulseTimerRef.current !== null) {
        window.clearTimeout(demoPulseTimerRef.current);
      }
    };
  }, []);

  // Load teams & champions on mount
  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const data = await fetchTeams();
        if (!active) return;

        let loadedTeams = data.teams ?? [];
        if (loadedTeams.length === 0 && presetDetail) {
          loadedTeams = [
            {
              id: presetDetail.my_team.id,
              name: presetDetail.my_team.name,
              elo: presetDetail.my_team.elo,
              series_wins: 0,
              series_losses: 0,
              roster: presetDetail.my_team.roster_names,
            },
            {
              id: presetDetail.opp_team.id,
              name: presetDetail.opp_team.name,
              elo: presetDetail.opp_team.elo,
              series_wins: 0,
              series_losses: 0,
              roster: presetDetail.opp_team.roster_names,
            },
          ];
        }

        // Merge fetched champions with clean Riot UI display names (zero GRID IDs)
        const mergedChamps = new Set<string>(data.champions ?? []);
        if (backendMode === 'demo' || mergedChamps.size < 40) {
          Object.keys(CHAMP_ID_MAP).forEach((c) => mergedChamps.add(c));
          FALLBACK_UI_CHAMPIONS.forEach((c) => mergedChamps.add(c));
        }
        const sortedChamps = Array.from(mergedChamps).sort((a, b) => a.localeCompare(b));

        setTeams(loadedTeams);
        setChampions(sortedChamps);

        const defaultMy =
          loadedTeams.find((t) => /cloud9/i.test(t.name)) ?? loadedTeams[0];
        const defaultOpp =
          loadedTeams.find((t) => /flyquest/i.test(t.name) && t.id !== defaultMy?.id) ??
          loadedTeams.find((t) => t.id !== defaultMy?.id) ??
          loadedTeams[1] ??
          defaultMy;

        // Keep restored team selections when they exist in the loaded team list
        const resolvedMy = loadedTeams.some((t) => t.id === myTeamId)
          ? myTeamId
          : defaultMy?.id ?? '';
        const resolvedOpp =
          loadedTeams.some((t) => t.id === oppTeamId) && oppTeamId !== resolvedMy
            ? oppTeamId
            : (loadedTeams.find((t) => t.id !== resolvedMy) ?? defaultOpp ?? defaultMy)?.id ?? '';
        setMyTeamId(resolvedMy);
        setOppTeamId(resolvedOpp);
      } finally {
        if (active) setTeamsLoaded(true);
      }
    })();
    return () => {
      active = false;
    };
  }, [backendMode, presetDetail]);

  const turnOptions = useMemo(
    () => getMyTurnOptions(myIsBlue, blueHasFirstPick),
    [myIsBlue, blueHasFirstPick],
  );

  // Keep seq aligned with valid slots whenever side or first pick changes
  const handleChangeSide = (nextMyIsBlue: boolean) => {
    const oldIdx = Math.max(0, turnOptions.findIndex((o) => o.seq === seq));
    const nextOptions = getMyTurnOptions(nextMyIsBlue, blueHasFirstPick);
    setMyIsBlue(nextMyIsBlue);
    setSeq(nextOptions[oldIdx]?.seq ?? nextOptions[0].seq);
  };

  const handleChangeFirstPick = (nextBlueFirstPick: boolean) => {
    const oldIdx = Math.max(0, turnOptions.findIndex((o) => o.seq === seq));
    const nextOptions = getMyTurnOptions(myIsBlue, nextBlueFirstPick);
    setBlueHasFirstPick(nextBlueFirstPick);
    setSeq(nextOptions[oldIdx]?.seq ?? nextOptions[0].seq);
  };

  const handleGameNumberChange = (g: number) => {
    setGameNumber(g);
    if (g === 1) {
      setMyWins(0);
      setOppWins(0);
      setLockedPrior([]);
    }
  };

  const myTeam = useMemo(() => teams.find((t) => t.id === myTeamId) ?? null, [teams, myTeamId]);
  const oppTeam = useMemo(() => teams.find((t) => t.id === oppTeamId) ?? null, [teams, oppTeamId]);

  // Zero-duplicate global used champion set
  const usedChampions = useMemo(() => {
    const set = new Set<string>();
    for (const c of lockedPrior) set.add(c.toLowerCase());
    for (const c of bansMy) set.add(c.toLowerCase());
    for (const c of bansOpp) set.add(c.toLowerCase());
    for (const c of Object.values(myPicksMap)) if (c) set.add(c.toLowerCase());
    for (const c of Object.values(oppPicksMap)) if (c) set.add(c.toLowerCase());
    return set;
  }, [lockedPrior, bansMy, bansOpp, myPicksMap, oppPicksMap]);

  const availableChampions = useMemo(
    () => champions.filter((c) => !usedChampions.has(c.toLowerCase())),
    [champions, usedChampions],
  );

  // Safe mutators enforcing zero duplicates
  const addLocked = (champ: string) => {
    if (usedChampions.has(champ.toLowerCase())) return;
    setLockedPrior((prev) => [...prev, champ]);
  };
  const addBanMy = (champ: string) => {
    if (bansMy.length >= 5 || usedChampions.has(champ.toLowerCase())) return;
    setBansMy((prev) => [...prev, champ]);
  };
  const addBanOpp = (champ: string) => {
    if (bansOpp.length >= 5 || usedChampions.has(champ.toLowerCase())) return;
    setBansOpp((prev) => [...prev, champ]);
  };
  const setMyPick = (role: RoleKey, champ: string) => {
    if (usedChampions.has(champ.toLowerCase())) return;
    setMyPicksMap((prev) => ({ ...prev, [role]: champ }));
  };
  const clearMyPick = (role: RoleKey) => {
    setMyPicksMap((prev) => {
      const next = { ...prev };
      delete next[role];
      return next;
    });
  };
  const setOppPick = (role: RoleKey, champ: string) => {
    if (usedChampions.has(champ.toLowerCase())) return;
    setOppPicksMap((prev) => ({ ...prev, [role]: champ }));
  };
  const clearOppPick = (role: RoleKey) => {
    setOppPicksMap((prev) => {
      const next = { ...prev };
      delete next[role];
      return next;
    });
  };

  // Quick Fork Templates
  const applyBlankGame = (g: 1 | 5) => {
    setGameNumber(g);
    setMyWins(g === 5 ? 2 : 0);
    setOppWins(g === 5 ? 2 : 0);
    setMyIsBlue(true);
    setBlueHasFirstPick(true);
    setSeq(7);
    setLockedPrior([]);
    setBansMy([]);
    setBansOpp([]);
    setMyPicksMap({});
    setOppPicksMap({});
    setErrorMsg(null);
    setResult(null);
    setSelectedCustomChamp('');
  };

  const applyCurrentReplayBoard = () => {
    if (!presetDetail) return;
    const matchTeamId = (targetId: string, targetName: string): string => {
      const byId = teams.find((t) => t.id === targetId);
      if (byId) return byId.id;
      const byName = teams.find((t) => t.name.toLowerCase() === targetName.toLowerCase());
      if (byName) return byName.id;
      const byPartial = teams.find((t) =>
        t.name.toLowerCase().includes(targetName.split(' ')[0].toLowerCase()),
      );
      return byPartial?.id ?? targetId;
    };

    const nextMyId = matchTeamId(presetDetail.my_team.id, presetDetail.my_team.name);
    const nextOppId = matchTeamId(presetDetail.opp_team.id, presetDetail.opp_team.name);
    const nextMyIsBlue = presetDetail.my_team.side.toLowerCase() === 'blue';
    const nextBlueFP = Boolean(presetDetail.blue_has_first_pick);
    const validOpts = getMyTurnOptions(nextMyIsBlue, nextBlueFP);
    const desiredSeq = presetDetail.preset.decision_seq;
    const resolvedSeq = validOpts.some((o) => o.seq === desiredSeq) ? desiredSeq : validOpts[0].seq;

    setMyTeamId(nextMyId);
    setOppTeamId(nextOppId);
    setGameNumber(presetDetail.preset.game_number);
    setMyWins(presetDetail.preset.c9_wins);
    setOppWins(presetDetail.preset.opp_wins);
    setMyIsBlue(nextMyIsBlue);
    setBlueHasFirstPick(nextBlueFP);
    setSeq(resolvedSeq);
    setLockedPrior([...presetDetail.locked_prior]);
    setBansMy([...presetDetail.bans_my]);
    setBansOpp([...presetDetail.bans_opp]);
    setMyPicksMap({ ...presetDetail.my_picks_map });
    setOppPicksMap({ ...presetDetail.opp_picks_map });
    setErrorMsg(null);
    setResult(null);
    setSelectedCustomChamp('');
  };

  const handleReset = () => {
    applyBlankGame(1);
  };

  const validateBeforeCalculate = (): string | null => {
    if (!myTeamId || !oppTeamId) {
      return 'Select both Your Team and Opponent Team before calculating.';
    }
    if (myTeamId === oppTeamId) {
      return 'Your Team and Opponent Team must be different teams.';
    }
    const filledMyRoles = Object.values(myPicksMap).filter(Boolean).length;
    if (filledMyRoles >= 5) {
      return 'All 5 of your roles are already filled. Clear at least one role to request a recommendation.';
    }
    return null;
  };

  const executeCalculation = async (focusCandidate?: string | null) => {
    if (backendMode !== 'live') {
      // Saved snapshot mode: there is one notice at the top of the screen.
      // Point the user back to it instead of stacking another copy of the same warning.
      setErrorMsg(null);
      setDemoBannerPulse(true);
      demoBannerRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      if (demoPulseTimerRef.current !== null) {
        window.clearTimeout(demoPulseTimerRef.current);
      }
      demoPulseTimerRef.current = window.setTimeout(() => {
        setDemoBannerPulse(false);
        demoPulseTimerRef.current = null;
      }, 2000);
      return;
    }
    const validationErr = validateBeforeCalculate();
    if (validationErr) {
      setErrorMsg(validationErr);
      return;
    }

    setErrorMsg(null);
    if (focusCandidate) {
      setSimulatingChamp(focusCandidate);
    } else {
      setCalculating(true);
    }

    try {
      const res = await runCustomDraft({
        my_team_id: myTeamId,
        opp_team_id: oppTeamId,
        seq,
        game_number: gameNumber,
        my_wins: myWins,
        opp_wins: oppWins,
        my_is_blue: myIsBlue,
        blue_has_first_pick: blueHasFirstPick,
        locked_prior: gameNumber >= 2 ? lockedPrior : [],
        bans_my: bansMy,
        bans_opp: bansOpp,
        my_picks_map: myPicksMap,
        opp_picks_map: oppPicksMap,
        focus_candidate: focusCandidate ?? null,
        n_rollouts: 5000,
      });
      setResult(res);
      setShowAllRecs(false);
      const nextSelected =
        focusCandidate ||
        res.analysis.recommendations[0]?.champion ||
        '';
      setSelectedCustomChamp(nextSelected);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : 'Custom draft calculation failed.',
      );
    } finally {
      setCalculating(false);
      setSimulatingChamp(null);
    }
  };

  // Result derived metrics
  const analysis = result?.analysis ?? null;
  const topRec = analysis?.recommendations[0] ?? null;
  const activeChamp = selectedCustomChamp || topRec?.champion || '';
  const selectedRec = useMemo(
    () => analysis?.recommendations.find((r) => r.champion === activeChamp) ?? topRec ?? null,
    [analysis, activeChamp, topRec],
  );
  const closeCall = analysis?.close_call_summary ?? null;
  const isTopCloseCall = Boolean(closeCall?.is_top_close_call);
  const tiedTopChamps = closeCall?.tied_top_champions ?? [];
  const isSelectedTopTier = Boolean(
    selectedRec &&
      (selectedRec.champion === topRec?.champion ||
        selectedRec.rank_group === 1 ||
        (isTopCloseCall &&
          tiedTopChamps.some((c) => c.toLowerCase() === selectedRec.champion.toLowerCase()))),
  );
  const showCloseCallHero = isTopCloseCall && isSelectedTopTier;

  const revisitTarget = useMemo(() => {
    if (!analysis) return null;
    if (
      analysis.revisit_info &&
      analysis.revisit_info.champion.toLowerCase() !== activeChamp.toLowerCase()
    ) {
      return {
        champion: analysis.revisit_info.champion,
        pSurvive: analysis.revisit_info.p_survive,
      };
    }
    const nextOpen = analysis.recommendations.find(
      (r) => r.champion.toLowerCase() !== activeChamp.toLowerCase(),
    );
    if (nextOpen) {
      return { champion: nextOpen.champion, pSurvive: nextOpen.p_survive };
    }
    return selectedRec ? { champion: selectedRec.champion, pSurvive: selectedRec.p_survive } : null;
  }, [analysis, activeChamp, selectedRec]);

  const visibleRecs = useMemo(() => {
    if (!analysis) return [];
    if (showAllRecs) return analysis.recommendations;
    const base = analysis.recommendations.slice(0, 5);
    const seen = new Set(base.map((r) => r.champion));
    const extras: Recommendation[] = [];
    for (const r of analysis.recommendations) {
      if (r.rank_group === 1 && r.is_tied && !seen.has(r.champion)) {
        extras.push(r);
        seen.add(r.champion);
      }
    }
    if (selectedRec && !seen.has(selectedRec.champion)) {
      extras.push(selectedRec);
    }
    return [...base, ...extras];
  }, [analysis, showAllRecs, selectedRec]);

  const currentFocusBranchChamp = useMemo(() => {
    if (!analysis?.response_branches?.length) return '';
    return parseChampRole(analysis.response_branches[0].branch_a_pick).champion;
  }, [analysis]);

  const activeTurnOption = turnOptions.find((o) => o.seq === seq) ?? turnOptions[0];
  const totalPicksCount =
    Object.values(myPicksMap).filter(Boolean).length +
    Object.values(oppPicksMap).filter(Boolean).length;

  return (
    <div className="space-y-4">
      {/* TOP HEADER + LIVE/DEMO MODE BANNER */}
      <div className="bg-[#131A26] border border-[#243044] rounded-2xl px-5 py-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <SlidersHorizontal className="w-4 h-4 text-[#00AEEF]" />
            <h1 className="text-lg sm:text-xl font-black tracking-tight text-white">
              Custom Fearless Draft Builder
            </h1>
            {backendMode === 'live' ? (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-500/15 border border-emerald-500/40 text-[10px] font-bold uppercase tracking-wider text-emerald-300">
                <Radio className="w-3 h-3" />
                LIVE CUSTOM ENGINE
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-amber-500/15 border border-amber-400/40 text-[10px] font-bold uppercase tracking-wider text-amber-200">
                <Database className="w-3 h-3" />
                SAVED SNAPSHOT MODE
              </span>
            )}
          </div>
          <p className="text-xs text-slate-400">
            Configure any Bo5 matchup, 2026 First Selection side/pick split, Fearless locks, bans, and current board to run live Pick Survival &amp; paired CRN rollouts.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-[11px] font-semibold text-slate-300 tabular-nums shrink-0">
          <span className="px-2.5 py-1 rounded-lg bg-[#0B0F17] border border-[#243044]">
            Game {gameNumber} ({myWins}-{oppWins})
          </span>
          <span className="px-2.5 py-1 rounded-lg bg-[#0B0F17] border border-[#243044] text-[#00AEEF]">
            {activeTurnOption?.label}
          </span>
          <span className="px-2.5 py-1 rounded-lg bg-[#0B0F17] border border-[#243044] text-amber-300">
            {gameNumber >= 2 ? lockedPrior.length : 0} locked
          </span>
        </div>
      </div>

      {/* DEMO MODE HONEST BANNER — the single, canonical notice for saved snapshot mode */}
      {backendMode === 'demo' && (
        <div
          ref={demoBannerRef}
          role="status"
          aria-live="polite"
          className={`rounded-xl border border-amber-400/40 bg-amber-500/10 px-4 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3 transition-shadow duration-300 ${
            demoBannerPulse
              ? 'ring-2 ring-amber-300 shadow-[0_0_28px_rgba(245,158,11,0.35)]'
              : 'ring-0'
          }`}
        >
          <div className="flex items-start gap-2.5 text-xs text-amber-100">
            <AlertTriangle className="w-4 h-4 text-amber-300 shrink-0 mt-0.5" />
            <p className="leading-relaxed">
              Custom live calculation requires the local FastAPI backend (GRID data cannot be hosted on public servers). You can still test the draft inputs here or inspect the 3 saved scenarios.
            </p>
          </div>
          <button
            type="button"
            onClick={onOpenDraftRoom}
            className="px-3.5 py-1.5 rounded-lg bg-[#00AEEF] hover:bg-sky-400 text-[#0B0F17] text-xs font-bold inline-flex items-center gap-1.5 transition cursor-pointer shrink-0 self-start sm:self-auto"
          >
            <span>Open saved Draft room</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* MAIN 12-COL SPLIT: LEFT BUILDER (5 COLS) + RIGHT RESULTS (7 COLS) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        {/* LEFT PANEL — DRAFT STATE BUILDER */}
        <section className="lg:col-span-5 bg-[#131A26] border border-[#243044] rounded-2xl p-4 sm:p-5 space-y-5">
          {/* Quick Fork Templates Bar */}
          <div className="space-y-2 pb-4 border-b border-[#243044]">
            <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
              Quick fork templates
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => applyBlankGame(1)}
                className="px-2.5 py-1.5 rounded-lg bg-[#0B0F17] border border-[#243044] hover:border-[#00AEEF]/60 text-xs font-semibold text-slate-200 hover:text-white transition cursor-pointer"
              >
                Blank Game 1
              </button>
              <button
                type="button"
                onClick={() => applyBlankGame(5)}
                className="px-2.5 py-1.5 rounded-lg bg-[#0B0F17] border border-[#243044] hover:border-[#00AEEF]/60 text-xs font-semibold text-slate-200 hover:text-white transition cursor-pointer"
              >
                Blank Game 5
              </button>
              <button
                type="button"
                onClick={applyCurrentReplayBoard}
                disabled={!presetDetail}
                className="px-2.5 py-1.5 rounded-lg bg-[#00AEEF]/12 border border-[#00AEEF]/40 hover:bg-[#00AEEF]/20 text-xs font-semibold text-[#00AEEF] transition cursor-pointer disabled:opacity-40"
              >
                Load current replay board
              </button>
            </div>
          </div>

          {/* 1. MATCHUP & SERIES CONTEXT */}
          <div className="space-y-4">
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-200">
              <Users className="w-3.5 h-3.5 text-[#00AEEF]" />
              <span>1. Matchup &amp; Series Context</span>
            </div>

            {!teamsLoaded ? (
              <div className="text-xs text-slate-400 flex items-center gap-2">
                <Loader2 className="w-3.5 h-3.5 animate-spin text-[#00AEEF]" />
                Loading teams &amp; rosters…
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <TeamSelector
                  label="Your Team"
                  teams={teams}
                  selectedId={myTeamId}
                  onChange={setMyTeamId}
                  accent="sky"
                />
                <TeamSelector
                  label="Opponent Team"
                  teams={teams}
                  selectedId={oppTeamId}
                  onChange={setOppTeamId}
                  accent="amber"
                />
              </div>
            )}

            {/* Game 1..5 & Series Score */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
              <div className="space-y-1.5">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                  Game Number
                </span>
                <div className="grid grid-cols-5 gap-1">
                  {[1, 2, 3, 4, 5].map((g) => (
                    <button
                      key={g}
                      type="button"
                      onClick={() => handleGameNumberChange(g)}
                      className={`py-1.5 rounded-lg text-xs font-bold border transition cursor-pointer tabular-nums ${
                        gameNumber === g
                          ? 'bg-[#00AEEF] border-[#00AEEF] text-[#0B0F17]'
                          : 'bg-[#0B0F17] border-[#243044] text-slate-300 hover:border-slate-400'
                      }`}
                    >
                      G{g}
                    </button>
                  ))}
                </div>
              </div>

              <div className="space-y-1.5">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                  Series Score (My - Opp)
                </span>
                <div className="flex items-center gap-2">
                  <div className="flex items-center gap-1 flex-1">
                    {[0, 1, 2].map((w) => (
                      <button
                        key={`my-${w}`}
                        type="button"
                        onClick={() => setMyWins(w)}
                        className={`flex-1 py-1.5 rounded-lg text-xs font-bold border transition cursor-pointer tabular-nums ${
                          myWins === w
                            ? 'bg-[#00AEEF]/20 border-[#00AEEF] text-[#00AEEF]'
                            : 'bg-[#0B0F17] border-[#243044] text-slate-400 hover:text-slate-200'
                        }`}
                      >
                        {w}
                      </button>
                    ))}
                  </div>
                  <span className="text-xs font-black text-slate-500">-</span>
                  <div className="flex items-center gap-1 flex-1">
                    {[0, 1, 2].map((w) => (
                      <button
                        key={`opp-${w}`}
                        type="button"
                        onClick={() => setOppWins(w)}
                        className={`flex-1 py-1.5 rounded-lg text-xs font-bold border transition cursor-pointer tabular-nums ${
                          oppWins === w
                            ? 'bg-amber-500/20 border-amber-400 text-amber-200'
                            : 'bg-[#0B0F17] border-[#243044] text-slate-400 hover:text-slate-200'
                        }`}
                      >
                        {w}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            </div>

            {/* 2026 Interactive First Selection Controls */}
            <div className="rounded-xl bg-[#0B0F17] border border-[#243044] p-3 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[10px] font-bold uppercase tracking-wider text-[#00AEEF]">
                  2026 First Selection (Decoupled Side &amp; Pick Order)
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                <div className="space-y-1">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                    Your Side
                  </span>
                  <div className="grid grid-cols-2 gap-1.5">
                    <button
                      type="button"
                      onClick={() => handleChangeSide(true)}
                      className={`py-1.5 rounded-lg text-xs font-bold border transition cursor-pointer ${
                        myIsBlue
                          ? 'bg-[#00AEEF]/20 border-[#00AEEF] text-[#00AEEF]'
                          : 'bg-[#131A26] border-[#243044] text-slate-400 hover:text-slate-200'
                      }`}
                    >
                      BLUE
                    </button>
                    <button
                      type="button"
                      onClick={() => handleChangeSide(false)}
                      className={`py-1.5 rounded-lg text-xs font-bold border transition cursor-pointer ${
                        !myIsBlue
                          ? 'bg-[#EF4444]/15 border-[#EF4444]/70 text-rose-300'
                          : 'bg-[#131A26] border-[#243044] text-slate-400 hover:text-slate-200'
                      }`}
                    >
                      RED
                    </button>
                  </div>
                </div>

                <div className="space-y-1">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                    First Pick
                  </span>
                  <div className="grid grid-cols-2 gap-1.5">
                    <button
                      type="button"
                      onClick={() => handleChangeFirstPick(true)}
                      className={`py-1.5 rounded-lg text-xs font-bold border transition cursor-pointer ${
                        blueHasFirstPick
                          ? 'bg-[#00AEEF]/20 border-[#00AEEF] text-[#00AEEF]'
                          : 'bg-[#131A26] border-[#243044] text-slate-400 hover:text-slate-200'
                      }`}
                    >
                      BLUE = 1st Pick
                    </button>
                    <button
                      type="button"
                      onClick={() => handleChangeFirstPick(false)}
                      className={`py-1.5 rounded-lg text-xs font-bold border transition cursor-pointer ${
                        !blueHasFirstPick
                          ? 'bg-[#EF4444]/15 border-[#EF4444]/70 text-rose-300'
                          : 'bg-[#131A26] border-[#243044] text-slate-400 hover:text-slate-200'
                      }`}
                    >
                      RED = 1st Pick
                    </button>
                  </div>
                </div>
              </div>

              {/* Current Decision Turn */}
              <div className="space-y-1">
                <label className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  Current Decision Turn ({myIsBlue === blueHasFirstPick ? 'First-Pick Order' : 'Second-Pick Order'})
                </label>
                <div className="grid grid-cols-5 gap-1">
                  {turnOptions.map((opt) => (
                    <button
                      key={opt.seq}
                      type="button"
                      onClick={() => setSeq(opt.seq)}
                      className={`px-1 py-1.5 rounded-lg border text-center transition cursor-pointer ${
                        seq === opt.seq
                          ? 'bg-[#00AEEF] border-[#00AEEF] text-[#0B0F17]'
                          : 'bg-[#131A26] border-[#243044] text-slate-300 hover:border-slate-400'
                      }`}
                    >
                      <div className="text-[11px] font-black leading-tight">{opt.slotLabel}</div>
                      <div
                        className={`text-[9px] font-semibold tabular-nums ${
                          seq === opt.seq ? 'text-[#0B0F17]/80' : 'text-slate-500'
                        }`}
                      >
                        T{opt.seq}
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>

          {/* 2. PRIOR FEARLESS LOCKS (Game >= 2) */}
          {gameNumber >= 2 && (
            <div className="pt-4 border-t border-[#243044] space-y-2">
              <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-amber-300">
                <Lock className="w-3.5 h-3.5" />
                <span>2. Prior Fearless Locks (Games 1–{gameNumber - 1})</span>
              </div>
              <ChampChipPicker
                label="Permanently locked champions"
                items={lockedPrior}
                availableChampions={availableChampions}
                placeholder="Search to lock prior-game champion…"
                chipTone="amber"
                onAdd={addLocked}
                onRemove={(c) => setLockedPrior((prev) => prev.filter((x) => x !== c))}
              />
            </div>
          )}

          {/* 3. CURRENT GAME BANS */}
          <div className="pt-4 border-t border-[#243044] space-y-3">
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-200">
              <Shield className="w-3.5 h-3.5 text-[#00AEEF]" />
              <span>{gameNumber >= 2 ? '3.' : '2.'} Current Game Bans</span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <ChampChipPicker
                label="My Bans"
                items={bansMy}
                availableChampions={availableChampions}
                maxItems={5}
                placeholder="Add my ban…"
                chipTone="sky"
                onAdd={addBanMy}
                onRemove={(c) => setBansMy((prev) => prev.filter((x) => x !== c))}
              />
              <ChampChipPicker
                label="Opp Bans"
                items={bansOpp}
                availableChampions={availableChampions}
                maxItems={5}
                placeholder="Add opp ban…"
                chipTone="red"
                onAdd={addBanOpp}
                onRemove={(c) => setBansOpp((prev) => prev.filter((x) => x !== c))}
              />
            </div>
          </div>

          {/* 4. CURRENT GAME 5v5 PICKS */}
          <div className="pt-4 border-t border-[#243044] space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-200">
                <Layers className="w-3.5 h-3.5 text-[#00AEEF]" />
                <span>{gameNumber >= 2 ? '4.' : '3.'} Current Game 5v5 Picks</span>
              </div>
              <span className="text-[11px] text-slate-500 tabular-nums">
                {totalPicksCount} / 10 picked
              </span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {/* Your Board */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-bold uppercase tracking-wider text-[#00AEEF]">
                    Your Board ({myIsBlue ? 'BLUE' : 'RED'})
                  </span>
                </div>
                <div className="space-y-1.5">
                  {ROLES.map((role) => (
                    <RoleSlotPicker
                      key={`my-${role}`}
                      role={role}
                      playerName={myTeam?.roster?.[role]}
                      value={myPicksMap[role]}
                      availableChampions={availableChampions}
                      accentBlue
                      onSelect={(c) => setMyPick(role, c)}
                      onClear={() => clearMyPick(role)}
                    />
                  ))}
                </div>
              </div>

              {/* Opponent Board */}
              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-bold uppercase tracking-wider text-amber-300">
                    Opponent Board ({myIsBlue ? 'RED' : 'BLUE'})
                  </span>
                </div>
                <div className="space-y-1.5">
                  {ROLES.map((role) => (
                    <RoleSlotPicker
                      key={`opp-${role}`}
                      role={role}
                      playerName={oppTeam?.roster?.[role]}
                      value={oppPicksMap[role]}
                      availableChampions={availableChampions}
                      accentBlue={false}
                      onSelect={(c) => setOppPick(role, c)}
                      onClear={() => clearOppPick(role)}
                    />
                  ))}
                </div>
              </div>
            </div>
          </div>

          {/* 5. ACTION BAR + VALIDATION */}
          <div className="pt-4 border-t border-[#243044] space-y-2.5">
            {errorMsg && (
              <div
                role="alert"
                className="rounded-lg border border-amber-400/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-200 flex items-start gap-2"
              >
                <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                <span className="leading-snug">{errorMsg}</span>
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                onClick={() => executeCalculation(null)}
                disabled={calculating || simulatingChamp !== null}
                className="flex-1 px-4 py-2.5 rounded-xl bg-[#00AEEF] hover:bg-[#1FC0FF] text-[#0B0F17] text-xs sm:text-sm font-bold inline-flex items-center justify-center gap-2 shadow-[0_0_20px_rgba(0,174,239,0.25)] transition cursor-pointer disabled:opacity-55"
              >
                {calculating ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    <span>Calculating…</span>
                  </>
                ) : (
                  <>
                    <Calculator className="w-4 h-4" />
                    <span>Calculate recommendations</span>
                  </>
                )}
              </button>

              <button
                type="button"
                onClick={handleReset}
                disabled={calculating || simulatingChamp !== null}
                className="px-3.5 py-2.5 rounded-xl bg-[#0B0F17] border border-[#243044] hover:border-slate-400 text-xs font-semibold text-slate-300 hover:text-white inline-flex items-center gap-1.5 transition cursor-pointer disabled:opacity-50"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Reset</span>
              </button>
            </div>

          </div>
        </section>

        {/* RIGHT PANEL — LIVE CUSTOM RESULTS (7 COLS) */}
        <section className="lg:col-span-7 space-y-4">
          {!result && !calculating ? (
            <div className="bg-[#131A26] border border-[#243044] rounded-2xl p-6 sm:p-8 space-y-6">
              <div className="space-y-2">
                <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#00AEEF]/12 border border-[#00AEEF]/35 text-[11px] font-bold uppercase tracking-wider text-[#00AEEF]">
                  <Sparkles className="w-3 h-3" />
                  Coach Sandbox Ready
                </span>
                <h2 className="text-xl sm:text-2xl font-black tracking-tight text-white">
                  Run custom Fearless Bo5 draft simulations
                </h2>
                <p className="text-sm text-slate-400 max-w-xl leading-relaxed">
                  Build any live scrim or stage draft state on the left—or fork a saved match in one click—to evaluate Pick Survival, statistical Close-Call tiers, and paired CRN response branches.
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div className="rounded-xl bg-[#0B0F17] border border-[#243044] p-4 space-y-1.5">
                  <div className="text-xs font-black text-[#00AEEF]">STEP 1</div>
                  <div className="text-sm font-bold text-white">Choose teams &amp; 2026 First Selection</div>
                  <p className="text-xs text-slate-400 leading-relaxed">
                    Decouple Blue/Red side from First Pick and select your exact turn slot.
                  </p>
                </div>
                <div className="rounded-xl bg-[#0B0F17] border border-[#243044] p-4 space-y-1.5">
                  <div className="text-xs font-black text-amber-300">STEP 2</div>
                  <div className="text-sm font-bold text-white">Add Fearless locks, bans &amp; picks</div>
                  <p className="text-xs text-slate-400 leading-relaxed">
                    Duplicate champions across locks, bans, and both 5v5 boards are blocked automatically.
                  </p>
                </div>
                <div className="rounded-xl bg-[#0B0F17] border border-[#243044] p-4 space-y-1.5">
                  <div className="text-xs font-black text-emerald-300">STEP 3</div>
                  <div className="text-sm font-bold text-white">Inspect tiers &amp; CRN branches</div>
                  <p className="text-xs text-slate-400 leading-relaxed">
                    See clear leads vs close-call equivalence tiers, opponent replies, and pool pressure.
                  </p>
                </div>
              </div>

              <div className="rounded-xl bg-[#0B0F17]/70 border border-[#243044] px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-300">
                <span>
                  Current board: <strong className="text-white">{myTeam?.name ?? 'Team A'}</strong> vs{' '}
                  <strong className="text-white">{oppTeam?.name ?? 'Team B'}</strong> · Game {gameNumber} ·{' '}
                  {activeTurnOption?.label}
                </span>
                <span className="text-slate-400 tabular-nums">
                  {bansMy.length + bansOpp.length} bans · {totalPicksCount} picks
                </span>
              </div>
            </div>
          ) : calculating && !result ? (
            <div className="bg-[#131A26] border border-[#243044] rounded-2xl p-10 flex flex-col items-center justify-center text-center gap-3">
              <Loader2 className="w-8 h-8 animate-spin text-[#00AEEF]" />
              <div className="text-sm font-bold text-white">
                Running 5,000 paired CRN rollouts &amp; Pick Survival model…
              </div>
              <p className="text-xs text-slate-400 max-w-md">
                Evaluating candidate Bo5 win probabilities, statistical close-call ties, and opponent Fearless comfort pressure.
              </p>
            </div>
          ) : result && analysis ? (
            <>
              {/* 1. CLOSE-CALL-AWARE HERO CARD */}
              <div className="bg-[#131A26] border border-[#243044] rounded-2xl overflow-hidden">
                <div className="relative min-h-[200px] px-5 sm:px-6 py-5 border-b border-[#243044] flex flex-col justify-between overflow-hidden bg-[#0B0F17]">
                  <ChampSplashBg
                    name={activeChamp}
                    overlayClassName="from-[#070B12] via-[#0B0F17]/82 to-[#0B0F17]/40"
                  />

                  <div className="relative z-10 space-y-2.5">
                    <div className="flex flex-wrap items-center gap-2">
                      {showCloseCallHero ? (
                        <>
                          <span
                            title={
                              closeCall
                                ? `Top gap ${closeCall.top_gap_pp.toFixed(2)} pp vs ±${closeCall.top_margin_95_pp.toFixed(2)} pp 95% simulation margin`
                                : undefined
                            }
                            className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider px-2.5 py-1 rounded-full border border-amber-400/40 bg-amber-500/15 text-amber-200 backdrop-blur-sm"
                          >
                            <Scale className="w-3 h-3 text-amber-300" />
                            CLOSE CALL · SIMILAR VALUE
                          </span>
                          {selectedRec && (
                            <span className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider px-2.5 py-1 rounded-full bg-slate-950/80 text-sky-300 border border-[#00AEEF]/40 backdrop-blur-sm">
                              <Eye className="w-3 h-3" />
                              INSPECTING {selectedRec.champion.toUpperCase()} · {selectedRec.role}
                            </span>
                          )}
                        </>
                      ) : selectedRec && topRec && selectedRec.champion === topRec.champion ? (
                        <>
                          <span className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider px-2.5 py-1 rounded-full bg-slate-950/80 text-sky-300 border border-[#00AEEF]/50 backdrop-blur-sm">
                            <Sparkles className="w-3 h-3" />
                            RECOMMENDED · {selectedRec.role}
                          </span>
                          {closeCall && !closeCall.is_top_close_call && (
                            <span className="text-[11px] font-bold uppercase tracking-wider px-2.5 py-1 rounded-full bg-emerald-500/15 text-emerald-200 border border-emerald-400/35 backdrop-blur-sm tabular-nums">
                              CLEAR LEAD (+{closeCall.top_gap_pp.toFixed(2)} pp vs ±{closeCall.top_margin_95_pp.toFixed(2)} pp)
                            </span>
                          )}
                        </>
                      ) : (
                        <>
                          <span className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider px-2.5 py-1 rounded-full bg-slate-950/80 text-sky-300 border border-[#00AEEF]/45 backdrop-blur-sm">
                            <Eye className="w-3 h-3" />
                            PREVIEW · {selectedRec?.role ?? ''}
                          </span>
                          {isTopCloseCall && tiedTopChamps.length >= 2 ? (
                            <span className="text-[11px] font-bold uppercase tracking-wider px-2.5 py-1 rounded-full bg-amber-500/15 text-amber-200 border border-amber-400/40 backdrop-blur-sm">
                              {formatTiedHeadlineNames(tiedTopChamps)} TIED #1
                            </span>
                          ) : topRec ? (
                            <span className="text-[11px] font-bold uppercase tracking-wider px-2.5 py-1 rounded-full bg-slate-950/80 text-amber-300 border border-amber-500/40 backdrop-blur-sm">
                              {topRec.champion.toUpperCase()} LEADS
                            </span>
                          ) : null}
                        </>
                      )}

                      <span className="ml-auto text-[11px] font-semibold text-slate-300 bg-slate-950/75 border border-[#243044] rounded-full px-2.5 py-0.5 tabular-nums">
                        {result.my_team.name} vs {result.opp_team.name} · G{result.game_number} T{result.seq}
                      </span>
                    </div>

                    <div>
                      <h2 className="text-2xl sm:text-3xl font-black tracking-tight text-white drop-shadow-[0_2px_8px_rgba(0,0,0,0.85)]">
                        {showCloseCallHero
                          ? `CLOSE CALL: ${formatTiedHeadlineNames(tiedTopChamps) || activeChamp.toUpperCase()}`
                          : `${selectedRec && topRec && selectedRec.champion === topRec.champion ? 'SECURE' : 'PREVIEW'} ${activeChamp.toUpperCase()}`}
                      </h2>
                      <p className="mt-1 text-sm text-slate-100/95 leading-relaxed max-w-2xl drop-shadow-[0_1px_6px_rgba(0,0,0,0.9)]">
                        {showCloseCallHero && closeCall?.explanation
                          ? closeCall.explanation
                          : selectedRec
                            ? `Projected ${selectedRec.est_bo5_ev.toFixed(1)}% Bo5 series win chance (${selectedRec.est_game_wr.toFixed(1)}% game win). ${analysis.intervening_opp_picks} opponent pick${analysis.intervening_opp_picks === 1 ? '' : 's'} before your next turn.`
                            : analysis.disclaimer}
                      </p>
                    </div>
                  </div>

                  {/* 3-Column KPI Strip */}
                  {selectedRec && (
                    <div className="relative z-10 mt-4 grid grid-cols-3 gap-2.5 rounded-xl bg-slate-950/88 backdrop-blur-md border border-slate-700/70 px-3.5 py-2.5">
                      <div className="min-w-0">
                        <div className="text-lg sm:text-xl font-black text-emerald-300 tabular-nums leading-tight">
                          {revisitTarget ? `${revisitTarget.pSurvive.toFixed(1)}%` : '—'}
                        </div>
                        <div className="mt-0.5 text-[11px] font-semibold text-slate-100 truncate">
                          {revisitTarget ? `${revisitTarget.champion} stays open` : 'Revisit survival'}
                        </div>
                      </div>
                      <div className="min-w-0 border-l border-slate-700/70 pl-3">
                        <div className="text-lg sm:text-xl font-black text-amber-300 tabular-nums leading-tight">
                          {selectedRec.p_lost.toFixed(1)}%
                        </div>
                        <div className="mt-0.5 text-[11px] font-semibold text-slate-100 truncate">
                          Risk of losing {selectedRec.champion}
                        </div>
                      </div>
                      <div className="min-w-0 border-l border-slate-700/70 pl-3">
                        <div className="text-lg sm:text-xl font-black text-sky-300 tabular-nums leading-tight">
                          {selectedRec.loss_if_lost_ev > 0
                            ? `-${selectedRec.loss_if_lost_ev.toFixed(1)} pp`
                            : '0.0 pp'}
                        </div>
                        <div className="mt-0.5 text-[11px] font-semibold text-slate-100 truncate">
                          Series win cost if lost
                        </div>
                      </div>
                    </div>
                  )}
                </div>

                {/* 2. PRIORITY RECOMMENDATIONS TABLE */}
                <div className="p-5 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300">
                        Priority recommendations
                      </h3>
                      {analysis.recommendations.length > 5 && (
                        <button
                          type="button"
                          onClick={() => setShowAllRecs((v) => !v)}
                          className="text-xs font-medium text-slate-400 hover:text-[#00AEEF] transition cursor-pointer"
                        >
                          {showAllRecs ? 'Show top 5' : `Show all (${analysis.recommendations.length})`}
                        </button>
                      )}
                    </div>

                    {selectedRec && (
                      <button
                        type="button"
                        onClick={() => executeCalculation(selectedRec.champion)}
                        disabled={simulatingChamp !== null || calculating}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-[#0B0F17] border border-[#00AEEF]/50 text-[#00AEEF] hover:bg-[#00AEEF]/12 transition cursor-pointer disabled:opacity-60"
                      >
                        {simulatingChamp === selectedRec.champion ? (
                          <>
                            <Loader2 className="w-3.5 h-3.5 animate-spin" />
                            <span>Simulating reply for {selectedRec.champion}…</span>
                          </>
                        ) : (
                          <>
                            <Play className="w-3 h-3 fill-current" />
                            <span>Simulate reply for {selectedRec.champion}</span>
                          </>
                        )}
                      </button>
                    )}
                  </div>

                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse">
                      <thead>
                        <tr className="border-b border-[#243044] text-[11px] font-semibold text-slate-400">
                          <th className="pb-2.5 pr-3 font-medium">Candidate</th>
                          <th className="pb-2.5 px-3 text-right font-medium">Risk if delayed</th>
                          <th className="pb-2.5 px-3 text-right font-medium">Cost if lost</th>
                          <th className="pb-2.5 pl-3 text-right font-medium">Series win</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#1C2637]">
                        {visibleRecs.map((rec, idx) => {
                          const isSelected = activeChamp === rec.champion;
                          const isTied = Boolean(rec.is_tied);
                          const rankGroup = rec.rank_group ?? idx + 1;
                          const isTiedTier1 = isTied && rankGroup === 1;
                          const isTiedLower = isTied && rankGroup > 1;
                          const isClearTop = !isTied && rankGroup === 1;
                          const tiedTooltip = getTiedTooltip(rec);
                          const rowAccentClass = isTiedTier1
                            ? 'border-l-2 border-amber-400/60'
                            : isTiedLower
                              ? 'border-l-2 border-sky-400/40'
                              : 'border-l-2 border-transparent';

                          return (
                            <tr
                              key={`${rec.champion}-${rec.role}`}
                              onClick={() => setSelectedCustomChamp(rec.champion)}
                              className={`cursor-pointer transition ${
                                isSelected
                                  ? 'bg-[#00AEEF]/12'
                                  : isTiedTier1
                                    ? 'bg-amber-500/[0.04] hover:bg-amber-500/[0.09]'
                                    : 'hover:bg-[#1A2436]/80'
                              }`}
                            >
                              <td className={`py-2.5 pl-2 pr-3 ${rowAccentClass}`}>
                                <div className="flex items-center gap-2.5">
                                  <ChampPortrait
                                    name={rec.champion}
                                    size="sm"
                                    className={
                                      isSelected
                                        ? 'border-[#00AEEF]'
                                        : isTiedTier1
                                          ? 'border-amber-400/50'
                                          : ''
                                    }
                                  />
                                  <div className="min-w-0">
                                    <div className="flex flex-wrap items-center gap-1.5">
                                      <span className="text-sm font-bold text-white truncate">
                                        {rec.champion}
                                      </span>
                                      {isTiedTier1 ? (
                                        <span
                                          title={tiedTooltip}
                                          className="text-[10px] font-bold uppercase tracking-wider px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-200 border border-amber-400/40 cursor-help"
                                        >
                                          SIMILAR · TIED #1
                                        </span>
                                      ) : isTiedLower ? (
                                        <span
                                          title={tiedTooltip}
                                          className="text-[10px] font-bold uppercase tracking-wider px-1.5 py-0.5 rounded bg-sky-500/12 text-sky-200 border border-sky-400/35 cursor-help"
                                        >
                                          SIMILAR · TIED #{rankGroup}
                                        </span>
                                      ) : isClearTop ? (
                                        <span className="text-[10px] font-bold uppercase tracking-wider px-1.5 py-0.5 rounded bg-[#00AEEF]/20 text-[#00AEEF] border border-[#00AEEF]/35">
                                          TOP PICK
                                        </span>
                                      ) : (
                                        <span className="text-[10px] font-semibold uppercase tracking-wider px-1.5 py-0.5 rounded bg-[#0B0F17] text-slate-400 border border-[#243044] tabular-nums">
                                          #{rankGroup}
                                        </span>
                                      )}
                                    </div>
                                    <div className="text-[11px] text-slate-400">
                                      {rec.role} · {rec.my_player}
                                    </div>
                                  </div>
                                </div>
                              </td>
                              <td className="py-2.5 px-3 text-right tabular-nums">
                                <span
                                  className={`text-sm font-semibold ${
                                    rec.p_lost >= 12
                                      ? 'text-[#EF4444]'
                                      : rec.p_lost >= 8
                                        ? 'text-[#F59E0B]'
                                        : 'text-slate-200'
                                  }`}
                                >
                                  {rec.p_lost.toFixed(1)}%
                                </span>
                              </td>
                              <td className="py-2.5 px-3 text-right tabular-nums text-sm text-slate-300">
                                {rec.loss_if_lost_ev > 0
                                  ? `-${rec.loss_if_lost_ev.toFixed(1)} pp`
                                  : '0.0 pp'}
                              </td>
                              <td className="py-2.5 pl-3 text-right tabular-nums">
                                <span
                                  className={`text-sm font-bold ${
                                    isSelected || isClearTop
                                      ? 'text-[#00AEEF]'
                                      : isTiedTier1
                                        ? 'text-amber-200'
                                        : 'text-slate-100'
                                  }`}
                                >
                                  {rec.est_bo5_ev.toFixed(1)}%
                                </span>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>

              {/* 3. OPPONENT RESPONSE BRANCHES (PAIRED CRN) */}
              {analysis.response_branches.length > 0 && (
                <div className="bg-[#131A26] border border-[#243044] rounded-2xl p-5 space-y-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <GitBranch className="w-4 h-4 text-[#00AEEF]" />
                      <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">
                        Opponent Response Branches (Paired CRN)
                      </h3>
                    </div>
                    {currentFocusBranchChamp && (
                      <span className="text-[11px] font-semibold text-slate-400">
                        Focused on <strong className="text-slate-100">{currentFocusBranchChamp}</strong>
                      </span>
                    )}
                  </div>

                  <div className="grid grid-cols-1 gap-3">
                    {analysis.response_branches.map((branch) => {
                      const deltaPositive = branch.delta_bo5_ev >= 0;
                      const margin95 = 1.96 * branch.crn_paired_se;
                      const oppChamps = branch.opp_response.map(parseChampRole);

                      return (
                        <div
                          key={branch.id}
                          className="rounded-xl bg-[#0B0F17] border border-[#243044] p-4 space-y-3"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-[#131A26] border border-[#243044] text-[#00AEEF]">
                                {branch.label}
                              </span>
                              <span className="text-xs font-bold text-white">
                                {branch.branch_a_pick}{' '}
                                <span className="text-slate-500 font-normal">vs</span>{' '}
                                {branch.branch_b_pick}
                              </span>
                            </div>

                            <div className="flex items-center gap-2 tabular-nums">
                              <span
                                className={`text-sm font-black ${
                                  Math.abs(branch.delta_bo5_ev) <= margin95
                                    ? 'text-amber-200'
                                    : deltaPositive
                                      ? 'text-emerald-300'
                                      : 'text-rose-300'
                                }`}
                              >
                                {branch.delta_bo5_ev >= 0 ? '+' : ''}
                                {branch.delta_bo5_ev.toFixed(2)} pp
                              </span>
                              <span className="text-[11px] text-slate-400 bg-[#131A26] border border-[#243044] rounded px-2 py-0.5">
                                95% CI [{branch.ci95[0].toFixed(2)}, {branch.ci95[1].toFixed(2)}] · ±{margin95.toFixed(2)} pp
                              </span>
                            </div>
                          </div>

                          <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5 text-xs">
                            {/* Opponent Reply */}
                            <div className="rounded-lg bg-[#131A26] border border-[#243044] p-2.5 space-y-1.5">
                              <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                                Opponent reply (Branch A)
                              </div>
                              <div className="flex flex-wrap gap-1.5">
                                {oppChamps.map((oc, i) => (
                                  <span
                                    key={`${oc.champion}-${i}`}
                                    className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-[#0B0F17] border border-[#243044] text-slate-100 font-semibold"
                                  >
                                    <ChampPortrait name={oc.champion} size="xs" />
                                    <span>{oc.champion}</span>
                                  </span>
                                ))}
                              </div>
                            </div>

                            {/* Branch B Opp Take */}
                            <div className="rounded-lg bg-[#131A26] border border-[#243044] p-2.5 space-y-1.5">
                              <div className="text-[10px] font-bold uppercase tracking-wider text-amber-300/90">
                                If you delay (Branch B opp take)
                              </div>
                              {branch.branch_b_opp_take ? (
                                <div className="flex items-center gap-2">
                                  <ChampPortrait name={branch.branch_b_opp_take.champion} size="xs" />
                                  <div className="min-w-0">
                                    <div className="font-bold text-white truncate">
                                      {branch.branch_b_opp_take.champion}
                                    </div>
                                    <div className="text-[10px] text-slate-400 truncate">
                                      {branch.branch_b_opp_take.role} · {branch.branch_b_opp_take.player}
                                    </div>
                                  </div>
                                </div>
                              ) : (
                                <span className="text-slate-500">No contested steal flagged</span>
                              )}
                            </div>

                            {/* Next My Option */}
                            <div className="rounded-lg bg-[#131A26] border border-[#243044] p-2.5 space-y-1.5">
                              <div className="text-[10px] font-bold uppercase tracking-wider text-[#00AEEF]">
                                Best follow-up (Next turn)
                              </div>
                              {branch.next_my_option ? (
                                <div className="flex items-center justify-between gap-2">
                                  <div className="flex items-center gap-2 min-w-0">
                                    <ChampPortrait name={branch.next_my_option.champion} size="xs" />
                                    <div className="min-w-0">
                                      <div className="font-bold text-white truncate">
                                        {branch.next_my_option.champion}
                                      </div>
                                      <div className="text-[10px] text-slate-400">
                                        {branch.next_my_option.role}
                                      </div>
                                    </div>
                                  </div>
                                  <span className="text-xs font-bold text-emerald-300 tabular-nums shrink-0">
                                    {branch.next_my_option.p_survive.toFixed(1)}% open
                                  </span>
                                </div>
                              ) : (
                                <span className="text-slate-500">N/A</span>
                              )}
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

              {/* 4. OPPONENT FEARLESS POOL PRESSURE SUMMARY */}
              {result.scouting?.roster_matrix?.length > 0 && (
                <div className="bg-[#131A26] border border-[#243044] rounded-2xl p-5 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <CheckCircle2 className="w-4 h-4 text-amber-300" />
                      <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">
                        Opponent Fearless Pool Pressure ({result.opp_team.name})
                      </h3>
                    </div>
                    <span className="text-[11px] text-slate-400">
                      Live availability on this custom board
                    </span>
                  </div>

                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse">
                      <thead>
                        <tr className="border-b border-[#243044] text-[11px] font-semibold text-slate-400">
                          <th className="pb-2 pr-3 font-medium">Role · Player</th>
                          <th className="pb-2 px-3 font-medium text-center">Open Comfort</th>
                          <th className="pb-2 pl-3 font-medium">Key Champions (Status)</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#1C2637]">
                        {result.scouting.roster_matrix.map((row: RosterRow) => {
                          const champs: FamiliarPick[] =
                            row.familiar_picks && row.familiar_picks.length > 0
                              ? row.familiar_picks.slice(0, 5)
                              : row.top_champions.slice(0, 5).map((tc) => ({
                                  champion: tc.champion,
                                  games: tc.games,
                                  wr: tc.wr,
                                  role: tc.role,
                                  status: (tc.status as FamiliarPick['status']) ?? 'AVAILABLE',
                                }));
                          const openComfort = row.available_comfort_count ?? row.comfort_count;
                          const riskBadgeClass =
                            row.risk_level === 'CRITICAL'
                              ? 'bg-[#EF4444]/15 border-[#EF4444]/40 text-rose-300'
                              : row.risk_level === 'NARROW'
                                ? 'bg-amber-500/15 border-amber-400/40 text-amber-200'
                                : 'bg-emerald-500/12 border-emerald-500/35 text-emerald-300';

                          return (
                            <tr key={`${row.role}-${row.player_id}`}>
                              <td className="py-2.5 pr-3 whitespace-nowrap">
                                <div className="flex items-center gap-2">
                                  <span className="text-[10px] font-bold uppercase px-1.5 py-0.5 rounded bg-[#0B0F17] border border-[#243044] text-slate-400">
                                    {row.role}
                                  </span>
                                  <span className="text-xs font-bold text-white">
                                    {row.player_name}
                                  </span>
                                </div>
                              </td>
                              <td className="py-2.5 px-3 text-center whitespace-nowrap">
                                <span
                                  className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-[10px] font-bold tabular-nums ${riskBadgeClass}`}
                                >
                                  {openComfort} open · {row.risk_level}
                                </span>
                              </td>
                              <td className="py-2.5 pl-3">
                                <div className="flex flex-wrap gap-1.5">
                                  {champs.map((ch) => (
                                    <span
                                      key={ch.champion}
                                      className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded border text-[10px] font-semibold ${getStatusPillClass(
                                        ch.status,
                                      )}`}
                                    >
                                      <ChampPortrait
                                        name={ch.champion}
                                        size="xs"
                                        dimmed={ch.status !== 'AVAILABLE'}
                                      />
                                      <span>{ch.champion}</span>
                                      <span className="opacity-75 text-[9px] uppercase">
                                        {ch.status}
                                      </span>
                                    </span>
                                  ))}
                                </div>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </>
          ) : null}
        </section>
      </div>
    </div>
  );
};

export default CustomDraftBuilder;
