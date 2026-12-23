import React, { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, ArrowRight, ChevronDown, Info } from 'lucide-react';
import type { FamiliarPick, PresetDetail, PresetMeta, RosterRow } from '../types';
import { ChampPortrait, ChampSplashBg } from './ChampArt';

interface Props {
  presetDetail: PresetDetail;
  presets: PresetMeta[];
  activePresetId: string;
  onSelectPreset: (id: string) => void;
  onOpenDraftRoom: () => void;
}

function formatEventShort(title: string): string {
  return title.split('—')[0]?.trim() || title;
}

function formatOptionLabel(p: PresetMeta): string {
  const afterDash = p.title.includes('—') ? p.title.split('—')[1] : p.title;
  const matchup = (afterDash.split('(')[0]?.trim() || afterDash.trim())
    .replace(/Cloud9\s+Kia/gi, 'C9')
    .replace(/Cloud9/gi, 'C9');
  return `${matchup} · Game ${p.game_number} (${p.date})`;
}

function resolvePickStatus(
  champion: string,
  rawStatus: string | undefined,
  pickedNowSet: Set<string>,
  bannedNowSet: Set<string>,
): FamiliarPick['status'] {
  const lower = champion.trim().toLowerCase();
  if (rawStatus === 'PICKED' || pickedNowSet.has(lower)) return 'PICKED';
  if (rawStatus === 'BANNED' || bannedNowSet.has(lower)) return 'BANNED';
  if (rawStatus === 'LOCKED') return 'LOCKED';
  return 'AVAILABLE';
}

function getRowFamiliarPicks(
  row: RosterRow,
  pickedNowSet: Set<string>,
  bannedNowSet: Set<string>,
): FamiliarPick[] {
  if (row.familiar_picks && row.familiar_picks.length > 0) {
    return row.familiar_picks.map((p) => ({
      ...p,
      status: resolvePickStatus(p.champion, p.status, pickedNowSet, bannedNowSet),
    }));
  }
  return row.top_champions.map((ch) => ({
    champion: ch.champion,
    games: ch.games,
    recent_games: ch.recent_games,
    wr: ch.wr,
    role: ch.role,
    flex_entropy: ch.flex_entropy,
    status: resolvePickStatus(ch.champion, ch.status, pickedNowSet, bannedNowSet),
  }));
}

function getStatusBadgeClass(status: FamiliarPick['status']): string {
  switch (status) {
    case 'AVAILABLE':
      return 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30';
    case 'PICKED':
      return 'bg-sky-500/20 text-sky-300 border-sky-500/40';
    case 'BANNED':
      return 'bg-rose-500/15 text-rose-300 border-rose-500/30 line-through';
    case 'LOCKED':
      return 'bg-slate-800/80 text-slate-400 border-slate-700/60';
  }
}

function getDefaultSelectedRole(roster: RosterRow[]): string {
  if (roster.length === 0) return 'BOT';
  const botRow = roster.find((r) => r.role === 'BOT');
  if (botRow) {
    const botCount = botRow.familiar_picks ? botRow.familiar_picks.length : botRow.comfort_count;
    if (botCount <= 4) return 'BOT';
  }
  const sorted = [...roster].sort((a, b) => {
    if (a.comfort_count !== b.comfort_count) return a.comfort_count - b.comfort_count;
    const availA = a.available_comfort_count ?? a.comfort_count;
    const availB = b.available_comfort_count ?? b.comfort_count;
    if (availA !== availB) return availA - availB;
    return a.pool_depth_pct - b.pool_depth_pct;
  });
  return sorted[0]?.role ?? 'BOT';
}

function getDepthBadgeStyle(risk: RosterRow['risk_level']): string {
  if (risk === 'CRITICAL') {
    return 'bg-red-500/15 text-red-300 border-red-500/35';
  }
  if (risk === 'NARROW') {
    return 'bg-amber-500/15 text-amber-300 border-amber-500/35';
  }
  return 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35';
}

export const ScoutingBoard: React.FC<Props> = ({
  presetDetail,
  presets,
  activePresetId,
  onSelectPreset,
  onOpenDraftRoom,
}) => {
  const { preset, my_team, opp_team, locked_prior, scouting } = presetDetail;
  const roster = scouting.roster_matrix;

  const pickedNowSet = useMemo(() => {
    const s = new Set<string>();
    for (const c of scouting.picked_now ?? []) s.add(c.trim().toLowerCase());
    for (const c of Object.values(presetDetail.my_picks_map ?? {})) {
      if (c) s.add(c.trim().toLowerCase());
    }
    for (const c of Object.values(presetDetail.opp_picks_map ?? {})) {
      if (c) s.add(c.trim().toLowerCase());
    }
    return s;
  }, [scouting.picked_now, presetDetail.my_picks_map, presetDetail.opp_picks_map]);

  const bannedNowSet = useMemo(() => {
    const s = new Set<string>();
    for (const c of scouting.banned_now ?? []) s.add(c.trim().toLowerCase());
    for (const c of presetDetail.bans_my ?? []) s.add(c.trim().toLowerCase());
    for (const c of presetDetail.bans_opp ?? []) s.add(c.trim().toLowerCase());
    return s;
  }, [scouting.banned_now, presetDetail.bans_my, presetDetail.bans_opp]);

  const [selectedRole, setSelectedRole] = useState<string>(() => getDefaultSelectedRole(roster));

  useEffect(() => {
    setSelectedRole(getDefaultSelectedRole(roster));
  }, [activePresetId, roster]);

  const selectedRow = useMemo(
    () => roster.find((r) => r.role === selectedRole) ?? roster[0] ?? null,
    [roster, selectedRole],
  );

  const selectedPicks = useMemo(
    () => (selectedRow ? getRowFamiliarPicks(selectedRow, pickedNowSet, bannedNowSet) : []),
    [selectedRow, pickedNowSet, bannedNowSet],
  );

  const spotlightChamp = useMemo(() => {
    const firstAvail = selectedPicks.find((p) => p.status === 'AVAILABLE');
    return firstAvail ?? selectedPicks[0] ?? null;
  }, [selectedPicks]);

  const availablePicks = useMemo(
    () => selectedPicks.filter((p) => p.status === 'AVAILABLE'),
    [selectedPicks],
  );
  const pickedPicksCount = useMemo(
    () => selectedPicks.filter((p) => p.status === 'PICKED').length,
    [selectedPicks],
  );
  const bannedPicksCount = useMemo(
    () => selectedPicks.filter((p) => p.status === 'BANNED').length,
    [selectedPicks],
  );
  const lockedPicksCount = useMemo(
    () => selectedPicks.filter((p) => p.status === 'LOCKED').length,
    [selectedPicks],
  );

  const lockedCount = locked_prior?.length ?? Math.max(0, (preset.game_number - 1) * 10);
  const priorGamesRange =
    preset.game_number > 2
      ? `Games 1–${preset.game_number - 1}`
      : preset.game_number === 2
        ? 'Game 1'
        : 'pre-series';

  const remainingIfTopTaken = Math.max(0, availablePicks.length - 1);
  const isBotOrSup = selectedRow?.role === 'BOT' || selectedRow?.role === 'SUP';

  return (
    <div className="space-y-5">
      {/* Match Context Strip */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 px-4 py-2.5 rounded-xl bg-[#131A26] border border-[#243044]">
        <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs text-slate-300">
          <span className="font-bold text-slate-100 tabular-nums">
            {my_team.name}{' '}
            <span className="text-[#00AEEF]">
              {preset.c9_wins} - {preset.opp_wins}
            </span>{' '}
            {opp_team.name}
          </span>
          <span className="text-slate-600">·</span>
          <span className="px-2 py-0.5 rounded bg-[#0B0F17] border border-[#243044] text-[11px] font-bold tracking-wider text-slate-200 tabular-nums">
            GAME {preset.game_number}
          </span>
          <span className="text-slate-600">·</span>
          <span className="text-slate-400">
            {formatEventShort(preset.title)} · <span className="tabular-nums">{preset.date}</span>
          </span>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <label htmlFor="scouting-match-select" className="text-[11px] font-semibold text-slate-400">
            Change match
          </label>
          <div className="relative">
            <select
              id="scouting-match-select"
              value={activePresetId}
              onChange={(e) => onSelectPreset(e.target.value)}
              className="appearance-none pl-3 pr-8 py-1.5 rounded-lg bg-[#0B0F17] border border-[#243044] hover:border-[#00AEEF] focus:border-[#00AEEF] focus:outline-none text-xs font-semibold text-slate-100 cursor-pointer transition"
            >
              {presets.map((p) => (
                <option key={p.id} value={p.id} className="bg-[#0B0F17] text-slate-100">
                  {formatOptionLabel(p)}
                </option>
              ))}
            </select>
            <ChevronDown className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-slate-400" />
          </div>
        </div>
      </div>

      {/* Header Row */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-black tracking-tight text-slate-100">
            {opp_team.name} scouting
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Champion pools after {priorGamesRange}. The current draft is shown separately.
          </p>
        </div>

        <button
          type="button"
          onClick={onOpenDraftRoom}
          className="self-start sm:self-auto px-5 py-2.5 rounded-xl bg-[#00AEEF] hover:bg-sky-400 text-[#0B0F17] font-bold text-sm inline-flex items-center gap-2 shadow-lg shadow-[#00AEEF]/20 transition cursor-pointer shrink-0"
        >
          Open draft room
          <ArrowRight className="w-4 h-4" />
        </button>
      </div>

      {/* Main 2-Column Split */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        {/* Left Column (7-8 cols): Comfort picks by player */}
        <section className="lg:col-span-7 xl:col-span-8 bg-[#131A26] border border-[#243044] rounded-2xl overflow-hidden">
          <div className="px-5 py-4 border-b border-[#243044] flex flex-wrap items-center justify-between gap-2.5">
            <div className="flex flex-wrap items-center gap-3">
              <h2 className="text-base font-bold text-slate-100">Comfort picks by player</h2>
              <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-bold uppercase tracking-wider">
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded border bg-emerald-500/15 text-emerald-300 border-emerald-500/30">
                  Available
                </span>
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded border bg-sky-500/20 text-sky-300 border-sky-500/40">
                  Picked
                </span>
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded border bg-rose-500/15 text-rose-300 border-rose-500/30 line-through">
                  Banned
                </span>
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded border bg-slate-800/80 text-slate-400 border-slate-700/60">
                  Locked
                </span>
              </div>
            </div>
            <span className="px-2.5 py-1 rounded-full bg-[#0B0F17] border border-[#243044] text-xs font-semibold text-slate-300 tabular-nums">
              {lockedCount} prior picks excluded
            </span>
          </div>

          <div className="p-4 space-y-2">
            {/* Table Header */}
            <div className="hidden md:grid md:grid-cols-12 gap-3 px-3.5 pb-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">
              <div className="col-span-3">Player</div>
              <div className="col-span-6">Comfort pool (Game {preset.game_number} status)</div>
              <div className="col-span-1 text-right">Open</div>
              <div className="col-span-2 text-right">Depth</div>
            </div>

            {/* 5 Opponent Player Rows */}
            {roster.map((row) => {
              const isSelected = selectedRow?.role === row.role;
              const allRowPicks = getRowFamiliarPicks(row, pickedNowSet, bannedNowSet);
              const previewChamps = allRowPicks.slice(0, 4);
              const rowAvailableCount = allRowPicks.filter((p) => p.status === 'AVAILABLE').length;
              const rowPickedCount = allRowPicks.filter((p) => p.status === 'PICKED').length;

              return (
                <button
                  key={row.role}
                  type="button"
                  onClick={() => setSelectedRole(row.role)}
                  className={[
                    'w-full text-left rounded-xl border px-3.5 py-3 grid grid-cols-1 md:grid-cols-12 items-center gap-3 transition cursor-pointer',
                    isSelected
                      ? 'bg-[#00AEEF]/[0.08] border-[#00AEEF] ring-1 ring-[#00AEEF]/35'
                      : 'bg-[#0B0F17]/80 border-[#243044] hover:border-slate-500 hover:bg-[#0B0F17]',
                  ].join(' ')}
                >
                  {/* Role + Player */}
                  <div className="md:col-span-3 flex items-center gap-2.5 min-w-0">
                    <span
                      className={[
                        'inline-flex items-center justify-center w-10 py-0.5 rounded-md text-[11px] font-bold tracking-wider shrink-0 border',
                        isSelected
                          ? 'bg-[#00AEEF] text-[#0B0F17] border-[#00AEEF]'
                          : 'bg-[#131A26] text-[#00AEEF] border-[#243044]',
                      ].join(' ')}
                    >
                      {row.role}
                    </span>
                    <span className="font-bold text-sm text-slate-100 truncate">
                      {row.player_name}
                    </span>
                  </div>

                  {/* 4 Champion Portraits + 4-State Status */}
                  <div className="md:col-span-6 flex items-center flex-wrap gap-2">
                    {previewChamps.length === 0 ? (
                      <span className="text-xs font-semibold text-rose-400">
                        No comfort picks remaining
                      </span>
                    ) : (
                      previewChamps.map((ch) => {
                        const isPicked = ch.status === 'PICKED';
                        const isBanned = ch.status === 'BANNED';
                        const isLocked = ch.status === 'LOCKED';
                        const chipStyle = isPicked
                          ? 'border-sky-500/40 bg-sky-500/15'
                          : isBanned
                            ? 'border-rose-500/30 bg-rose-500/10 opacity-80'
                            : isLocked
                              ? 'border-slate-700/60 bg-slate-800/70 opacity-70'
                              : 'border-emerald-500/30 bg-[#131A26]';
                        return (
                          <div
                            key={ch.champion}
                            title={`${ch.champion} · ${ch.games}G · ${ch.status}`}
                            className={`inline-flex items-center gap-1.5 pr-2 pl-1 py-1 rounded-lg border ${chipStyle}`}
                          >
                            <ChampPortrait name={ch.champion} size="sm" dimmed={isBanned || isLocked} />
                            <span
                              className={[
                                'text-[11px] font-semibold tabular-nums',
                                isPicked
                                  ? 'text-sky-300'
                                  : isBanned
                                    ? 'text-rose-300 line-through'
                                    : isLocked
                                      ? 'text-slate-400'
                                      : 'text-emerald-200',
                              ].join(' ')}
                            >
                              {ch.games}G
                            </span>
                            {isPicked && (
                              <span className="text-[9px] font-bold uppercase tracking-wider px-1 py-0.2 rounded bg-sky-500/25 text-sky-200">
                                PICKED
                              </span>
                            )}
                            {isBanned && (
                              <span className="text-[9px] font-bold uppercase tracking-wider text-rose-300">
                                BAN
                              </span>
                            )}
                            {isLocked && (
                              <span className="text-[9px] font-bold uppercase tracking-wider text-slate-400">
                                LOCK
                              </span>
                            )}
                          </div>
                        );
                      })
                    )}
                  </div>

                  {/* Pool Count & Depth Pill */}
                  <div className="md:col-span-3 flex items-center justify-between md:justify-end gap-4">
                    <div
                      className="flex items-baseline gap-1.5 md:block md:text-right"
                      title={`${rowAvailableCount} available now${rowPickedCount > 0 ? ` · ${rowPickedCount} already picked in Game ${preset.game_number}` : ''} · ${row.comfort_count} pre-game comfort pool`}
                    >
                      <span className="md:hidden text-[10px] font-bold uppercase tracking-wider text-slate-400">
                        Open
                      </span>
                      <span className="text-base font-extrabold text-slate-100 tabular-nums">
                        {rowAvailableCount}
                      </span>
                      {rowAvailableCount !== row.comfort_count && (
                        <span className="text-[10px] text-slate-400 tabular-nums ml-1">
                          /{row.comfort_count}
                        </span>
                      )}
                    </div>

                    <div className="w-24 flex justify-end">
                      <span
                        className={`inline-flex items-center justify-center px-2.5 py-0.5 rounded-md border text-[10px] font-bold tracking-wider uppercase ${getDepthBadgeStyle(
                          row.risk_level,
                        )}`}
                      >
                        {row.risk_level}
                      </span>
                    </div>
                  </div>
                </button>
              );
            })}
          </div>

          {/* Footnote */}
          <div className="px-5 py-3 border-t border-[#243044] bg-[#0B0F17]/40 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
            <span>
              Open counts exclude champions already picked, banned, or Fearless-locked in Game {preset.game_number}.
            </span>
            <span className="text-[11px] text-slate-500">Select a player to inspect</span>
          </div>
        </section>

        {/* Right Column (4-5 cols): Selected Player Spotlight Card */}
        <aside className="lg:col-span-5 xl:col-span-4 bg-[#131A26] border border-[#243044] rounded-2xl overflow-hidden flex flex-col">
          {selectedRow ? (
            <>
              {/* Top Splash Header */}
              <div className="relative min-h-[176px] p-5 flex flex-col justify-between border-b border-[#243044] overflow-hidden bg-[#0B0F17]">
                <ChampSplashBg
                  name={spotlightChamp?.champion || 'Corki'}
                  overlayClassName="from-[#0B0F17] via-[#0B0F17]/80 to-[#0B0F17]/25"
                />

                <div className="relative z-10 flex items-center justify-between gap-2">
                  <span className="text-[11px] font-bold uppercase tracking-widest text-[#00AEEF]">
                    {selectedRow.role} · {selectedRow.player_name.toUpperCase()}
                  </span>
                  {spotlightChamp && (
                    <span className="px-2.5 py-0.5 rounded-full bg-[#0B0F17]/85 border border-[#243044] text-[11px] font-bold uppercase tracking-wider text-slate-200 tabular-nums backdrop-blur-sm">
                      {spotlightChamp.games} {spotlightChamp.games === 1 ? 'GAME' : 'GAMES'}
                    </span>
                  )}
                </div>

                <div className="relative z-10 pt-8">
                  <h3 className="text-3xl sm:text-4xl font-black tracking-tight text-white leading-none uppercase">
                    {spotlightChamp ? spotlightChamp.champion : 'NO COMFORT'}
                  </h3>
                  <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-300 tabular-nums">
                    <span className="text-emerald-300 font-semibold">
                      {availablePicks.length} available
                    </span>
                    {pickedPicksCount > 0 && (
                      <>
                        <span className="text-slate-600">·</span>
                        <span className="text-sky-300 font-semibold">
                          {pickedPicksCount} picked
                        </span>
                      </>
                    )}
                    {bannedPicksCount > 0 && (
                      <>
                        <span className="text-slate-600">·</span>
                        <span className="text-rose-300 font-semibold">
                          {bannedPicksCount} banned
                        </span>
                      </>
                    )}
                    {lockedPicksCount > 0 && (
                      <>
                        <span className="text-slate-600">·</span>
                        <span className="text-slate-400 font-semibold">
                          {lockedPicksCount} locked
                        </span>
                      </>
                    )}
                    <span className="text-slate-600">·</span>
                    <span
                      className={`text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded border ${getDepthBadgeStyle(
                        selectedRow.risk_level,
                      )}`}
                    >
                      {selectedRow.risk_level}
                    </span>
                  </div>
                </div>
              </div>

              {/* Familiar Picks List */}
              <div className="p-5 space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-bold uppercase tracking-wider text-slate-200">
                    Familiar picks
                  </span>
                  <span className="text-[11px] font-medium text-slate-400 tabular-nums">
                    Game {preset.game_number} status
                  </span>
                </div>

                {selectedPicks.length === 0 ? (
                  <div className="rounded-xl bg-[#0B0F17] border border-[#243044] p-4 text-xs text-slate-400">
                    No remaining familiar picks (≥2 pro games) outside Fearless locks.
                  </div>
                ) : (
                  <div className="space-y-2 max-h-[300px] overflow-y-auto pr-1">
                    {selectedPicks.map((pick) => {
                      const isPicked = pick.status === 'PICKED';
                      const isBanned = pick.status === 'BANNED';
                      const isLocked = pick.status === 'LOCKED';
                      const pillClass = getStatusBadgeClass(pick.status);

                      return (
                        <div
                          key={pick.champion}
                          className={`flex items-center justify-between gap-3 px-3 py-2 rounded-xl border ${
                            isPicked
                              ? 'bg-sky-500/[0.06] border-sky-500/30'
                              : isBanned
                                ? 'bg-rose-500/[0.05] border-rose-500/25'
                                : isLocked
                                  ? 'bg-[#0B0F17]/70 border-slate-700/60'
                                  : 'bg-[#0B0F17] border-[#243044]'
                          }`}
                        >
                          <div className="flex items-center gap-2.5 min-w-0">
                            <ChampPortrait name={pick.champion} size="sm" dimmed={isBanned || isLocked} />
                            <div className="min-w-0">
                              <div
                                className={[
                                  'text-sm font-semibold truncate',
                                  isBanned
                                    ? 'text-rose-300/80 line-through'
                                    : isLocked
                                      ? 'text-slate-400'
                                      : isPicked
                                        ? 'text-sky-200'
                                        : 'text-slate-100',
                                ].join(' ')}
                              >
                                {pick.champion}
                              </div>
                              <div className="text-[11px] text-slate-400 tabular-nums">
                                {pick.games} {pick.games === 1 ? 'game' : 'games'}
                                {isPicked ? ' · Already drafted in this game' : ''}
                              </div>
                            </div>
                          </div>

                          <span
                            className={`shrink-0 px-2.5 py-0.5 rounded-md border text-[10px] font-bold uppercase tracking-wider ${pillClass}`}
                          >
                            {pick.status}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                )}

                {selectedRow.locked_familiar_picks && selectedRow.locked_familiar_picks.length > 0 && (
                  <div className="pt-1 text-[11px] text-slate-400 leading-relaxed">
                    <span className="font-semibold text-slate-300">
                      Locked in {priorGamesRange}:
                    </span>{' '}
                    {selectedRow.locked_familiar_picks
                      .slice(0, 5)
                      .map((p) => p.champion)
                      .join(', ')}
                    {selectedRow.locked_familiar_picks.length > 5
                      ? ` +${selectedRow.locked_familiar_picks.length - 5} more`
                      : ''}
                  </div>
                )}
              </div>

              {/* Bottom Coach Insight Callout Box */}
              <div className="px-5 pb-5">
                <div
                  className={[
                    'rounded-xl p-3.5 border text-xs leading-relaxed space-y-1.5',
                    isBotOrSup && selectedRow.risk_level !== 'HEALTHY'
                      ? 'bg-amber-500/[0.06] border-amber-500/30 text-slate-200'
                      : 'bg-[#0B0F17] border-[#243044] text-slate-300',
                  ].join(' ')}
                >
                  <div className="flex items-start gap-2">
                    {isBotOrSup ? (
                      <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                    ) : (
                      <Info className="w-4 h-4 text-[#00AEEF] shrink-0 mt-0.5" />
                    )}
                    <div className="space-y-1">
                      <p className="font-semibold text-slate-100">
                        {spotlightChamp && spotlightChamp.status === 'AVAILABLE' ? (
                          <>
                            Taking {spotlightChamp.champion} leaves {selectedRow.player_name} with{' '}
                            <span className="text-[#00AEEF] tabular-nums">
                              {remainingIfTopTaken}
                            </span>{' '}
                            available comfort {remainingIfTopTaken === 1 ? 'pick' : 'picks'} in Game{' '}
                            {preset.game_number}.
                          </>
                        ) : (
                          <>
                            {selectedRow.player_name} has{' '}
                            <span className="text-red-300 tabular-nums">
                              {availablePicks.length}
                            </span>{' '}
                            available comfort picks remaining in Game {preset.game_number}.
                          </>
                        )}
                      </p>

                      {isBotOrSup ? (
                        <p className="text-[11px] text-slate-400">
                          Empirical note: SUP unfamiliar picks correlate with{' '}
                          <span className="text-amber-300 font-semibold tabular-nums">−1,848G</span>{' '}
                          in Games 3–5 (correlational risk signal, not a causal guarantee).
                        </p>
                      ) : (
                        <p className="text-[11px] text-slate-400">
                          {selectedRow.player_name} enters Game {preset.game_number} with{' '}
                          <span className="tabular-nums font-semibold text-slate-300">
                            {selectedRow.comfort_count}
                          </span>{' '}
                          comfort {selectedRow.comfort_count === 1 ? 'pick' : 'picks'} (
                          {selectedRow.risk_level.toLowerCase()} depth) outside prior Fearless locks.
                        </p>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            </>
          ) : (
            <div className="p-6 text-sm text-slate-400">No opponent roster data available.</div>
          )}
        </aside>
      </div>
    </div>
  );
};

export default ScoutingBoard;
