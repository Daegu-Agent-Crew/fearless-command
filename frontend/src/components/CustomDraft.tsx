import React, { useEffect, useMemo, useRef, useState } from 'react';
import { AlertTriangle, Loader2, Lock, Play, Search, Trash2, Undo2, X } from 'lucide-react';
import { analyzeCustomDraft, fetchTeams } from '../api';
import { CHAMPION_NAMES } from '../data/championNames';
import type { CustomDraftResponse, DraftBoardDetail, TeamSummary } from '../types';
import {
  blockedReason, DRAFT_LENGTH, draftSteps, EMPTY_DRAFT, gameNumber, loadDraft, lockLimit, sameName, saveDraft,
  usedChampions, type DraftInput, type Side,
} from '../utils/draftInput';
import { ChampPortrait } from './ChampArt';
import { CommandRoom } from './CommandRoom';
import { ComparePaths } from './ComparePaths';

const ROLES = ['TOP', 'JGL', 'MID', 'BOT', 'SUP'];
const CARD = 'bg-[#131A26] border border-[#243044] rounded-xl p-4';
const FIELD =
  'rounded-lg bg-[#0B0F17] border border-[#243044] px-2.5 py-2 text-sm text-slate-100 focus:outline-none focus:border-[#00AEEF]';
const SMALL_BUTTON =
  'inline-flex items-center gap-1.5 rounded-lg border border-[#243044] bg-[#0B0F17] px-2.5 py-1.5 text-xs font-semibold text-slate-200 hover:border-[#00AEEF]/60 disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed';

function Choice<T extends string | number>({ label, value, options, onChange }: {
  label: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
}) {
  return (
    <div role="group" aria-label={label}>
      <div className="mb-1 text-[11px] font-semibold text-slate-400">{label}</div>
      <div className="inline-flex overflow-hidden rounded-lg border border-[#243044]">
        {options.map((o) => (
          <button
            key={o.value}
            type="button"
            aria-pressed={o.value === value}
            onClick={() => onChange(o.value)}
            className={`px-3 py-2 text-xs font-bold cursor-pointer ${
              o.value === value ? 'bg-[#00AEEF]/20 text-[#00AEEF]' : 'bg-[#0B0F17] text-slate-400 hover:text-white'
            }`}
          >
            {o.label}
          </button>
        ))}
      </div>
    </div>
  );
}

const SIDES: { value: Side; label: string }[] = [{ value: 'blue', label: 'Blue' }, { value: 'red', label: 'Red' }];
const WINS = [0, 1, 2].map((n) => ({ value: n, label: String(n) }));

export const CustomDraft: React.FC<{ backendMode: 'live' | 'demo' }> = ({ backendMode }) => {
  const [draft, setDraft] = useState<DraftInput>(loadDraft);
  const [teams, setTeams] = useState<TeamSummary[]>([]);
  const [names, setNames] = useState<string[]>([...CHAMPION_NAMES]);
  const [target, setTarget] = useState<'locked' | 'draft'>('draft');
  const [query, setQuery] = useState('');
  const [paste, setPaste] = useState('');
  const [notice, setNotice] = useState<string | null>(null);
  const [result, setResult] = useState<CustomDraftResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState('');
  const [comparing, setComparing] = useState(false);
  const request = useRef<AbortController | null>(null);

  useEffect(() => saveDraft(draft), [draft]);
  useEffect(() => () => request.current?.abort(), []);
  useEffect(() => {
    if (backendMode !== 'live') return;
    fetchTeams().then((r) => {
      setTeams(r.teams);
      // A saved draft can name a team that this data no longer has
      const known = (id: string) => (r.teams.some((t) => t.id === id) ? id : '');
      setDraft((d) => ({ ...d, myTeamId: known(d.myTeamId), oppTeamId: known(d.oppTeamId) }));
      const seen = new Set(r.champions.map((c) => c.toLowerCase()));
      setNames([...r.champions, ...CHAMPION_NAMES.filter((c) => !seen.has(c.toLowerCase()))].sort());
    }).catch(() => setError('Could not load the team list from the local engine.'));
  }, [backendMode]);

  // Any edit makes the previous analysis stale, including one still on its way
  const change = (patch: Partial<DraftInput>) => {
    request.current?.abort();
    setLoading(false);
    setResult(null);
    setError(null);
    setNotice(null);
    setComparing(false);
    setDraft((d) => ({ ...d, ...patch }));
  };

  const steps = useMemo(() => draftSteps(draft), [draft]);
  const used = useMemo(() => usedChampions(draft), [draft]);
  const current = steps[draft.actions.length];
  const limit = lockLimit(draft);
  const game = gameNumber(draft);
  const blocked = blockedReason(draft);
  const filling = target === 'locked' && limit > 0 ? 'locked' : 'draft';
  const canAdd = filling === 'locked' ? draft.locked.length < limit : Boolean(current);

  const trimmed = query.trim();
  const matches = useMemo(() => {
    const key = (s: string) => s.toLowerCase().replace(/[^a-z0-9]/g, '');
    const q = key(trimmed);
    const hits = names.filter((n) => key(n).includes(q));
    return q ? hits.sort((a, b) => Number(key(b).startsWith(q)) - Number(key(a).startsWith(q))) : hits;
  }, [names, trimmed]);
  const available = matches.filter((n) => !used.has(n.toLowerCase()));
  const canUseTyped = trimmed.length > 0 && matches.length === 0 && !used.has(trimmed.toLowerCase());

  const add = (champ: string) => {
    if (!canAdd || used.has(champ.toLowerCase())) return;
    if (filling === 'locked') {
      change({ locked: [...draft.locked, champ] });
      if (draft.locked.length + 1 >= limit) setTarget('draft');
    } else {
      change({ actions: [...draft.actions, champ] });
    }
    setQuery('');
  };

  const undo = () => {
    const last = draft.actions[draft.actions.length - 1];
    const roles = { ...draft.roles };
    if (last) delete roles[last];
    change({ actions: draft.actions.slice(0, -1), roles });
  };

  const addPasted = () => {
    const taken = new Set(used);
    const added: string[] = [];
    const skipped: string[] = [];
    for (const raw of paste.split(/[,\n;]/).map((s) => s.trim()).filter(Boolean)) {
      const name = names.find((n) => sameName(n, raw));
      if (!name || taken.has(name.toLowerCase()) || draft.locked.length + added.length >= limit) {
        skipped.push(raw);
        continue;
      }
      taken.add(name.toLowerCase());
      added.push(name);
    }
    change({ locked: [...draft.locked, ...added] });
    setPaste(skipped.join(', '));
    if (skipped.length > 0) {
      setNotice(`Added ${added.length}. Not added (unknown, already used, or over the limit): ${skipped.join(', ')}.`);
    } else {
      setTarget('draft');
    }
  };

  const setRole = (champ: string, role: string) => {
    const roles = { ...draft.roles };
    if (role) roles[champ] = role;
    else delete roles[champ];
    change({ roles });
  };

  const analyze = async (focus?: string) => {
    request.current?.abort();
    const ctrl = new AbortController();
    request.current = ctrl;
    setLoading(true);
    setError(null);
    try {
      const res = await analyzeCustomDraft({
        my_team_id: draft.myTeamId, opp_team_id: draft.oppTeamId, my_side: draft.mySide,
        first_pick_side: draft.firstPickSide, my_wins: draft.myWins, opp_wins: draft.oppWins,
        locked_prior: draft.locked, actions: draft.actions, role_overrides: draft.roles, focus_candidate: focus ?? null,
      }, ctrl.signal);
      if (ctrl.signal.aborted) return;
      setResult(res);
      setSelected(focus ?? res.analysis.recommendations[0]?.champion ?? '');
    } catch (err) {
      if (!ctrl.signal.aborted) setError(err instanceof Error ? err.message : 'Analysis failed.');
    } finally {
      if (request.current === ctrl) setLoading(false);
    }
  };

  const board = useMemo<DraftBoardDetail | null>(() => result && {
    ...result,
    preset: {
      id: `custom-${result.analysis.seq}`, title: 'Your draft', date: '', game_number: result.analysis.game_number,
      c9_wins: draft.myWins, opp_wins: draft.oppWins,
    },
  }, [result, draft.myWins, draft.oppWins]);

  const picks = steps.slice(0, draft.actions.length).filter((s) => s.kind === 'pick');
  const teamLabel = (mine: boolean) =>
    teams.find((t) => t.id === (mine ? draft.myTeamId : draft.oppTeamId))?.name ?? (mine ? 'Your team' : 'Opponent');

  return (
    <div className="space-y-4">
      {backendMode !== 'live' && (
        <div role="status" className="flex items-start gap-2.5 rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-xs leading-relaxed text-amber-200">
          <AlertTriangle className="w-4 h-4 shrink-0 text-amber-400" />
          <span>
            You can fill in a draft here, but this public demo can&apos;t analyze it. Team choice and analysis need the local
            engine with GRID match data. See Quick Start in the project README.
          </span>
        </div>
      )}

      <section className={`${CARD} flex flex-wrap items-end gap-4`} aria-label="Match setup">
        {([['Your team', 'myTeamId', 'oppTeamId'], ['Opponent', 'oppTeamId', 'myTeamId']] as const).map(([label, key, otherKey]) => (
          <label key={key} className="block">
            <span className="mb-1 block text-[11px] font-semibold text-slate-400">{label}</span>
            <select
              className={`${FIELD} w-52 disabled:opacity-50`}
              value={draft[key]}
              disabled={teams.length === 0}
              onChange={(e) => change({ [key]: e.target.value })}
            >
              <option value="">{teams.length ? 'Choose a team' : 'Needs local engine'}</option>
              {teams.map((t) => (
                <option key={t.id} value={t.id} disabled={t.id === draft[otherKey]}>{t.name}</option>
              ))}
            </select>
          </label>
        ))}
        <Choice label="Your side" value={draft.mySide} options={SIDES} onChange={(mySide) => change({ mySide })} />
        <Choice label="First pick" value={draft.firstPickSide} options={SIDES} onChange={(firstPickSide) => change({ firstPickSide })} />
        <Choice label="Your wins" value={draft.myWins} options={WINS} onChange={(myWins) => change({ myWins })} />
        <Choice label="Opponent wins" value={draft.oppWins} options={WINS} onChange={(oppWins) => change({ oppWins })} />
        <span className="rounded bg-[#00AEEF]/12 border border-[#00AEEF]/35 px-2.5 py-2 text-xs font-bold text-[#00AEEF]">GAME {game}</span>
        <button type="button" className={`${SMALL_BUTTON} ml-auto`} onClick={() => { change(EMPTY_DRAFT); setPaste(''); setTarget('draft'); }}>
          <Trash2 className="w-3.5 h-3.5" /> Clear all
        </button>
      </section>

      <section className={CARD} aria-label="Draft order">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-bold text-white" aria-live="polite">
            {current
              ? `Step ${current.seq} of ${DRAFT_LENGTH}: ${teamLabel(current.mine)} ${current.kind === 'ban' ? 'ban' : `pick (${current.label})`}`
              : 'Draft complete'}
          </h2>
          <div className="flex gap-2">
            {current?.kind === 'ban' && (
              <button type="button" className={SMALL_BUTTON} onClick={() => change({ actions: [...draft.actions, null] })}>No ban</button>
            )}
            <button type="button" className={SMALL_BUTTON} onClick={undo} disabled={draft.actions.length === 0}>
              <Undo2 className="w-3.5 h-3.5" /> Undo
            </button>
          </div>
        </div>
        <ol className="grid grid-cols-5 gap-1.5 lg:grid-cols-10">
          {steps.map((s, i) => {
            const champ = draft.actions[i];
            const filled = i < draft.actions.length;
            return (
              <li
                key={s.seq}
                aria-current={s === current ? 'step' : undefined}
                className={`min-w-0 rounded-lg border px-2 py-1.5 ${
                  s === current ? 'border-[#00AEEF] bg-[#00AEEF]/10' : filled ? 'border-[#243044] bg-[#0B0F17]' : 'border-dashed border-[#243044]'
                }`}
              >
                <div className={`truncate text-[10px] font-bold ${s.mine ? 'text-[#00AEEF]' : 'text-amber-300'}`}>
                  {s.seq} · {s.mine ? 'You' : 'Opp'} · {s.label}
                </div>
                <div className="mt-1 flex h-6 items-center gap-1.5">
                  {champ && <ChampPortrait name={champ} size="xs" dimmed={s.kind === 'ban'} />}
                  <span className={`truncate text-xs ${s.kind === 'ban' ? 'text-slate-400' : 'font-semibold text-slate-100'}`}>
                    {champ ?? (filled ? 'No ban' : '')}
                  </span>
                </div>
              </li>
            );
          })}
        </ol>
        {picks.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-[#243044] pt-3">
            <span className="text-[11px] font-semibold text-slate-400">Roles</span>
            {picks.map((s) => {
              const champ = draft.actions[s.seq - 1] as string;
              const taken = picks
                .filter((p) => p.mine === s.mine && p !== s)
                .map((p) => draft.roles[draft.actions[p.seq - 1] as string]);
              return (
                <label key={s.seq} className="inline-flex items-center gap-1.5 text-xs text-slate-200">
                  <span className={s.mine ? 'text-[#00AEEF]' : 'text-amber-300'}>{champ}</span>
                  <select
                    className={`${FIELD} !px-1.5 !py-1 !text-xs`}
                    value={draft.roles[champ] ?? ''}
                    onChange={(e) => setRole(champ, e.target.value)}
                  >
                    <option value="">Auto</option>
                    {ROLES.map((r) => <option key={r} value={r} disabled={taken.includes(r)}>{r}</option>)}
                  </select>
                </label>
              );
            })}
          </div>
        )}
      </section>

      <div className="grid gap-4 lg:grid-cols-3">
        <section className={`${CARD} lg:col-span-2`} aria-label="Champions">
          <div className="mb-3 flex flex-wrap items-center gap-3">
            <Choice
              label="Add to"
              value={filling}
              options={limit > 0 ? [{ value: 'draft', label: 'This draft' }, { value: 'locked', label: 'Locked earlier' }] : [{ value: 'draft', label: 'This draft' }]}
              onChange={setTarget}
            />
            <label className="relative min-w-48 flex-1 self-end">
              <span className="sr-only">Search champions</span>
              <Search className="absolute left-2.5 top-2.5 w-4 h-4 text-slate-500" />
              <input
                className={`${FIELD} w-full pl-8`}
                placeholder="Search, then press Enter to add the first match"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key !== 'Enter' || e.nativeEvent.isComposing || !trimmed) return;
                  if (available[0]) add(available[0]);
                  else if (canUseTyped) add(trimmed);
                }}
              />
            </label>
          </div>
          <div className="grid max-h-72 grid-cols-2 gap-1.5 overflow-y-auto sm:grid-cols-4 xl:grid-cols-5">
            {matches.map((n) => (
              <button
                key={n}
                type="button"
                disabled={!canAdd || used.has(n.toLowerCase())}
                onClick={() => add(n)}
                className="flex min-w-0 items-center gap-2 rounded-lg border border-[#243044] bg-[#0B0F17] px-2 py-1.5 text-left text-xs text-slate-200 hover:border-[#00AEEF]/60 disabled:opacity-35 cursor-pointer disabled:cursor-not-allowed"
              >
                <ChampPortrait name={n} size="xs" />
                <span className="truncate">{n}</span>
              </button>
            ))}
            {canUseTyped && (
              <button type="button" disabled={!canAdd} onClick={() => add(trimmed)} className={`${SMALL_BUTTON} col-span-2`}>
                Use &quot;{trimmed}&quot; anyway
              </button>
            )}
          </div>
        </section>

        <section className={CARD} aria-label="Locked champions">
          <h2 className="flex items-center gap-1.5 text-sm font-bold text-white">
            <Lock className="w-3.5 h-3.5 text-amber-400" /> Locked earlier: {draft.locked.length} / {limit}
          </h2>
          {limit === 0 && draft.locked.length === 0 ? (
            <p className="mt-2 text-xs text-slate-400">Nothing is locked in Game 1. Set the wins above for a later game.</p>
          ) : (
            <>
              <div className="mt-3 flex max-h-40 flex-wrap gap-1.5 overflow-y-auto">
                {draft.locked.map((c) => (
                  <button
                    key={c}
                    type="button"
                    aria-label={`Remove ${c}`}
                    onClick={() => change({ locked: draft.locked.filter((x) => x !== c) })}
                    className="inline-flex items-center gap-1 rounded-md border border-[#243044] bg-[#0B0F17] px-1.5 py-1 text-[11px] text-slate-300 hover:border-red-400/60 cursor-pointer"
                  >
                    {c} <X className="w-3 h-3" />
                  </button>
                ))}
              </div>
              <textarea
                className={`${FIELD} mt-3 h-20 w-full text-xs`}
                aria-label="Paste locked champions"
                placeholder="Or paste a list: Corki, Aurora, Sejuani"
                value={paste}
                onChange={(e) => setPaste(e.target.value)}
              />
              <button type="button" className={`${SMALL_BUTTON} mt-1`} disabled={!paste.trim()} onClick={addPasted}>Add list</button>
            </>
          )}
          {notice && <p role="status" className="mt-2 text-xs text-amber-300">{notice}</p>}
        </section>
      </div>

      <div className={`${CARD} flex flex-wrap items-center gap-3`}>
        <button
          type="button"
          disabled={backendMode !== 'live' || Boolean(blocked) || loading}
          onClick={() => analyze()}
          className="inline-flex items-center gap-2 rounded-lg bg-[#00AEEF] px-4 py-2 text-sm font-bold text-[#0B0F17] hover:bg-[#1FC0FF] disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
        >
          {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />} Analyze this pick
        </button>
        <span className="text-xs text-slate-400">
          {backendMode !== 'live' ? 'Analysis needs the local engine.' : blocked ?? 'Ready.'}
        </span>
        {error && <span role="alert" className="text-xs font-semibold text-red-400">{error}</span>}
      </div>

      {result && board && (
        <div className="space-y-4">
          {result.warnings.map((w) => (
            <p key={w} role="status" className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200">{w}</p>
          ))}
          {comparing ? (
            <ComparePaths presetDetail={board} analysis={result.analysis} onReturnToDraft={() => setComparing(false)} />
          ) : (
            <CommandRoom
              isCustom
              presetDetail={board}
              analysis={result.analysis}
              selectedChamp={selected}
              onSelectChamp={setSelected}
              onLockDecision={(champ) => {
                const role = result.analysis.recommendations.find((r) => r.champion === champ)?.role;
                change({
                  actions: [...draft.actions, champ],
                  // Keep the role the analysis assumed, and pin the others so they don't move under it
                  roles: {
                    ...draft.roles,
                    ...Object.fromEntries(Object.entries(result.my_picks_map).map(([r, c]) => [c, r])),
                    ...(role ? { [champ]: role } : {}),
                  },
                });
                setTarget('draft');
              }}
              onOpenComparePaths={() => setComparing(true)}
              onSimulateReply={(champ) => analyze(champ)}
              simulatingReply={loading}
              blueFirstPick={result.blue_has_first_pick}
              backendMode={backendMode}
            />
          )}
        </div>
      )}
    </div>
  );
};
