import React, { useMemo, useState } from 'react';
import { ArrowLeft, Flame, Lock, Search, ShieldAlert, X } from 'lucide-react';
import type { PresetDetail } from '../types';
import { ChampPortrait, ChampSplashBg } from './ChampArt';

const ROLES = ['TOP', 'JGL', 'MID', 'BOT', 'SUP'] as const;

interface Props {
  presetDetail: PresetDetail;
  selectedChamp: string;
  onCheckAnotherPick: () => void;
}

export const FearlessPool: React.FC<Props> = ({
  presetDetail,
  selectedChamp,
  onCheckAnotherPick,
}) => {
  const [searchQuery, setSearchQuery] = useState('');

  const gameNumber = presetDetail.preset.game_number;
  const isFinalGame = gameNumber >= 5;
  const nextGame = isFinalGame ? null : gameNumber + 1;
  const priorGamesEnd = Math.max(1, gameNumber - 1);
  const trimmedQuery = searchQuery.trim().toLowerCase();
  const hasSearch = trimmedQuery.length > 0;

  const openMyRoles = useMemo(
    () =>
      ROLES.filter((role) => !presetDetail.my_picks_map[role]).map((role) => ({
        role,
        player: presetDetail.my_team.roster_names[role] ?? '',
      })),
    [presetDetail.my_picks_map, presetDetail.my_team.roster_names],
  );

  const game5ClosingOptions = useMemo(() => {
    return presetDetail.analysis.recommendations.slice(0, 3);
  }, [presetDetail.analysis.recommendations]);

  const activeChamp =
    selectedChamp ||
    presetDetail.preset.featured_champ ||
    presetDetail.analysis.recommendations[0]?.champion ||
    presetDetail.preset.recommended_pick;

  const firstBan =
    presetDetail.bans_my[0] ||
    presetDetail.bans_opp[0] ||
    'Kalista';

  const totalCurrentBans =
    presetDetail.bans_my.length + presetDetail.bans_opp.length;

  const backupCandidate = useMemo(() => {
    const rec = presetDetail.analysis.recommendations.find(
      (r) => r.champion.toLowerCase() !== activeChamp.toLowerCase()
    );
    if (rec) {
      return {
        champion: rec.champion,
        detail: `${rec.role} · Open if left untouched`,
      };
    }
    const pinch = presetDetail.scouting.sup_bot_pinch_signals.find(
      (s) => s.champion.toLowerCase() !== activeChamp.toLowerCase()
    );
    if (pinch) {
      return {
        champion: pinch.champion,
        detail: `${pinch.role} · Open comfort threat`,
      };
    }
    return {
      champion: 'Jhin',
      detail: 'Open comfort threat',
    };
  }, [presetDetail, activeChamp]);

  const myAbbr = presetDetail.my_team.abbr || presetDetail.my_team.name;
  const oppAbbr = presetDetail.opp_team.abbr || presetDetail.opp_team.name;

  const matchCount = useMemo(() => {
    if (!hasSearch) return 0;
    return presetDetail.locked_by_game.reduce(
      (total, entry) =>
        total +
        entry.champions.filter((c) => c.toLowerCase().includes(trimmedQuery))
          .length,
      0
    );
  }, [presetDetail.locked_by_game, hasSearch, trimmedQuery]);

  const currentGameMatch = useMemo(() => {
    if (!hasSearch || matchCount > 0) return null;
    const oppPicked = Object.values(presetDetail.opp_picks_map).find((c) =>
      c.toLowerCase().includes(trimmedQuery)
    );
    if (oppPicked) {
      return {
        badge: `Picked by ${oppAbbr} in G${gameNumber}`,
        badgeClass: 'bg-amber-500/15 text-amber-300 border border-amber-500/35',
        alertClass: 'border-amber-500/35 bg-amber-500/10 text-amber-200',
        message: `${oppPicked} is not in prior-game locks, but is Already picked by ${oppAbbr} in Game ${gameNumber}.`,
      };
    }
    const myPicked = Object.values(presetDetail.my_picks_map).find((c) =>
      c.toLowerCase().includes(trimmedQuery)
    );
    if (myPicked) {
      return {
        badge: `Picked by ${myAbbr} in G${gameNumber}`,
        badgeClass: 'bg-[#00AEEF]/15 text-sky-300 border border-[#00AEEF]/35',
        alertClass: 'border-[#00AEEF]/35 bg-[#00AEEF]/10 text-sky-200',
        message: `${myPicked} is not in prior-game locks, but is Already picked by ${myAbbr} in Game ${gameNumber}.`,
      };
    }
    const banned = [...presetDetail.bans_my, ...presetDetail.bans_opp].find((c) =>
      c.toLowerCase().includes(trimmedQuery)
    );
    if (banned) {
      return {
        badge: `Banned in G${gameNumber}`,
        badgeClass: 'bg-rose-500/15 text-rose-300 border border-rose-500/35',
        alertClass: 'border-rose-500/35 bg-rose-500/10 text-rose-200',
        message: `${banned} is Banned in Game ${gameNumber} (single-game ban).`,
      };
    }
    return null;
  }, [
    hasSearch,
    matchCount,
    trimmedQuery,
    presetDetail.opp_picks_map,
    presetDetail.my_picks_map,
    presetDetail.bans_my,
    presetDetail.bans_opp,
    myAbbr,
    oppAbbr,
    gameNumber,
  ]);

  const gamesHeaderLabel =
    gameNumber <= 1
      ? 'No prior Fearless games'
      : gameNumber === 2
        ? 'Used in Game 1'
        : `Used in Games 1–${priorGamesEnd}`;

  return (
    <div className="space-y-4">
      {/* Header Row */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-100">
            Fearless pool
          </h1>
          <p className="mt-1 text-xs sm:text-sm text-slate-400">
            Prior picks are unavailable to both teams for the rest of this series.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {isFinalGame && (
            <div className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/40 bg-amber-500/15 px-3 py-2 text-xs font-bold tracking-wider text-amber-300">
              <Flame className="h-3.5 w-3.5 text-amber-400" />
              <span>DECIDING GAME 5 — Final {presetDetail.locked_prior.length} Locks Active (No Next Game)</span>
            </div>
          )}
          <div className="inline-flex items-center gap-1.5 rounded-lg border border-[#243044] bg-[#131A26] px-3 py-2 text-xs font-bold tracking-wider text-slate-200 tabular-nums">
            <Lock className="h-3.5 w-3.5 text-[#00AEEF]" />
            <span>{presetDetail.locked_prior.length} LOCKED</span>
          </div>

          <div className="relative flex-1 sm:w-60 sm:flex-initial">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search champions"
              aria-label="Search locked champions"
              className="w-full rounded-lg border border-[#243044] bg-[#131A26] py-2 pl-8 pr-8 text-xs text-slate-100 placeholder-slate-500 outline-none transition-colors focus:border-[#00AEEF]"
            />
            {hasSearch && (
              <button
                type="button"
                onClick={() => setSearchQuery('')}
                aria-label="Clear champion search"
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200 cursor-pointer"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Main 2-Column Split */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        {/* Left (8 cols): Locked champions grouped by game */}
        <div className="lg:col-span-8 rounded-xl border border-[#243044] bg-[#131A26] p-4 sm:p-5 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#243044] pb-3">
            <h2 className="text-sm font-bold tracking-tight text-slate-100">
              {gamesHeaderLabel}
            </h2>
            {hasSearch ? (
              <span
                className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold tabular-nums ${
                  matchCount > 0
                    ? 'bg-[#00AEEF]/15 text-[#00AEEF] border border-[#00AEEF]/30'
                    : currentGameMatch
                      ? currentGameMatch.badgeClass
                      : 'bg-[#10B981]/15 text-[#10B981] border border-[#10B981]/30'
                }`}
              >
                {matchCount > 0
                  ? `${matchCount} locked ${matchCount === 1 ? 'match' : 'matches'}`
                  : currentGameMatch
                    ? currentGameMatch.badge
                    : `Open in Game ${gameNumber}`}
              </span>
            ) : (
              <span className="text-xs text-slate-400 tabular-nums">
                {presetDetail.locked_by_game.length}{' '}
                {presetDetail.locked_by_game.length === 1 ? 'game' : 'games'} completed
              </span>
            )}
          </div>

          {presetDetail.locked_by_game.length === 0 ? (
            <div className="rounded-lg border border-[#243044] bg-[#0B0F17] p-6 text-center text-xs text-slate-400">
              No champions are Fearless-locked yet in Game 1.
            </div>
          ) : (
            <div className="space-y-5">
              {presetDetail.locked_by_game.map((entry) => (
                <div key={entry.game} className="space-y-2.5">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-bold uppercase tracking-wider text-slate-200">
                        Game {entry.game}
                      </span>
                      {entry.winner_abbr && (
                        <span className="rounded bg-[#0B0F17] border border-[#243044] px-1.5 py-0.5 text-[10px] font-semibold text-slate-400">
                          {entry.winner_abbr} win
                        </span>
                      )}
                    </div>
                    <span className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-400 tabular-nums">
                      <Lock className="h-3 w-3 text-slate-500" />
                      {entry.champions.length} unavailable
                    </span>
                  </div>

                  <div className="grid grid-cols-5 sm:grid-cols-10 gap-2">
                    {entry.champions.map((champ) => {
                      const isMatch =
                        hasSearch &&
                        champ.toLowerCase().includes(trimmedQuery);
                      const isDimmed = hasSearch && !isMatch;

                      return (
                        <div
                          key={`${entry.game}-${champ}`}
                          className={[
                            'flex flex-col items-center gap-1.5 rounded-lg p-1.5 transition-all',
                            isMatch
                              ? 'bg-[#00AEEF]/12 ring-1 ring-[#00AEEF]/75'
                              : 'bg-[#0B0F17]/60 border border-[#243044]/60',
                            isDimmed ? 'opacity-30' : '',
                          ]
                            .filter(Boolean)
                            .join(' ')}
                        >
                          <ChampPortrait
                            name={champ}
                            size="md"
                            dimmed={isDimmed}
                          />
                          <span
                            title={champ}
                            className={`w-full truncate text-center text-[11px] font-medium leading-tight ${
                              isMatch ? 'text-[#00AEEF] font-semibold' : 'text-slate-300'
                            }`}
                          >
                            {champ}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          )}

          {hasSearch && matchCount === 0 && (
            currentGameMatch ? (
              <div className={`rounded-lg border px-3.5 py-2.5 text-xs ${currentGameMatch.alertClass}`}>
                {currentGameMatch.message}
              </div>
            ) : (
              <div className="rounded-lg border border-[#10B981]/30 bg-[#10B981]/10 px-3.5 py-2.5 text-xs text-emerald-300">
                No prior locks, bans, or Game {gameNumber} picks match <span className="font-semibold">"{searchQuery.trim()}"</span> — currently open in Game {gameNumber}.
              </div>
            )
          )}

          {/* Footer rule reminder */}
          <div className="border-t border-[#243044] pt-3 text-xs text-slate-400 leading-relaxed">
            {isFinalGame ? (
              <>
                DECIDING GAME 5 — Final {presetDetail.locked_prior.length} Locks Active (No Next Game). No carry-over preservation is needed; maximize Game 5 win probability now.
              </>
            ) : (
              <>
                Only picks carry over. A ban applies to one game. Game {nextGame}{' '}
                availability still depends on the remaining picks.
              </>
            )}
          </div>
        </div>

        {/* Right (4 cols): Game 5 Closing Priorities OR Carry-over Preview for Games 1–4 */}
        <div className="lg:col-span-4 rounded-xl border border-[#243044] bg-[#131A26] overflow-hidden flex flex-col">
          {isFinalGame ? (
            <>
              {/* Top Splash Header — Deciding Game 5 */}
              <div className="relative h-36 sm:h-40 border-b border-[#243044] p-5 flex flex-col justify-end overflow-hidden">
                <ChampSplashBg
                  name={activeChamp}
                  overlayClassName="from-[#0B0F17]/95 via-[#0B0F17]/75 to-[#0B0F17]/20"
                />
                <div className="relative z-10 space-y-1">
                  <div className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-amber-300">
                    <Flame className="h-3.5 w-3.5" />
                    <span>DECIDING GAME 5 · NO NEXT GAME</span>
                  </div>
                  <h2 className="text-xl sm:text-2xl font-black uppercase tracking-tight text-white">
                    GAME 5 CLOSING PRIORITIES
                  </h2>
                </div>
              </div>

              {/* Game 5 Closing Body */}
              <div className="p-5 space-y-4">
                <div>
                  <div className="text-xs font-bold uppercase tracking-wider text-slate-200">
                    Open {presetDetail.my_team.name} slots ({openMyRoles.length})
                  </div>
                  <p className="mt-0.5 text-xs text-slate-400">
                    Final {presetDetail.locked_prior.length} locks active — zero carry-over preservation needed. Spend top comfort now.
                  </p>
                  {openMyRoles.length > 0 && (
                    <div className="mt-2.5 flex flex-wrap gap-1.5">
                      {openMyRoles.map((slot) => (
                        <span
                          key={slot.role}
                          className="inline-flex items-center gap-1.5 rounded-md border border-[#00AEEF]/35 bg-[#00AEEF]/10 px-2 py-1 text-[11px] font-semibold text-slate-100"
                        >
                          <span className="font-bold text-[#00AEEF]">{slot.role}</span>
                          {slot.player && <span className="text-slate-300">· {slot.player}</span>}
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                <div className="space-y-2.5">
                  <div className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                    Top available closing options
                  </div>
                  {game5ClosingOptions.map((rec, idx) => {
                    const isSelected = rec.champion.toLowerCase() === activeChamp.toLowerCase();
                    return (
                      <div
                        key={`${rec.champion}-${rec.role}`}
                        className={`flex items-center justify-between gap-3 rounded-lg border p-3 ${
                          isSelected
                            ? 'border-[#00AEEF]/60 bg-[#00AEEF]/10'
                            : 'border-[#243044] bg-[#0B0F17]'
                        }`}
                      >
                        <div className="flex items-center gap-2.5 min-w-0">
                          <ChampPortrait name={rec.champion} size="sm" />
                          <div className="min-w-0">
                            <div className="truncate text-xs font-bold text-slate-100">
                              {rec.champion}
                            </div>
                            <div className="truncate text-[11px] text-slate-400 tabular-nums">
                              {rec.role} · {rec.my_player} · {rec.est_bo5_ev.toFixed(1)}% win
                            </div>
                          </div>
                        </div>
                        <span
                          className={`shrink-0 rounded-md border px-2 py-1 text-[10px] font-bold uppercase tracking-wider ${
                            idx === 0
                              ? 'border-[#00AEEF]/45 bg-[#00AEEF]/15 text-[#00AEEF]'
                              : 'border-emerald-500/35 bg-emerald-500/15 text-emerald-300'
                          }`}
                        >
                          {idx === 0 ? 'TOP PRIORITY' : 'AVAILABLE'}
                        </span>
                      </div>
                    );
                  })}
                </div>

                <p className="text-[11px] text-slate-400 leading-relaxed">
                  All {totalCurrentBans} bans in Game 5 are single-map bans for the series decider. Commit every remaining comfort pick for maximum Game 5 win probability.
                </p>

                <button
                  type="button"
                  onClick={onCheckAnotherPick}
                  className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-[#00AEEF] px-4 py-2.5 text-xs font-bold text-[#0B0F17] transition-colors hover:bg-[#00AEEF]/90 cursor-pointer"
                >
                  <ArrowLeft className="h-3.5 w-3.5" />
                  <span>Check another pick</span>
                </button>
              </div>
            </>
          ) : (
            <>
              {/* Top Splash Header — Games 1–4 Carry-over */}
              <div className="relative h-36 sm:h-40 border-b border-[#243044] p-5 flex flex-col justify-end overflow-hidden">
                <ChampSplashBg
                  name={activeChamp}
                  overlayClassName="from-[#0B0F17]/95 via-[#0B0F17]/75 to-[#0B0F17]/20"
                />
                <div className="relative z-10 space-y-1">
                  <div className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#F59E0B]">
                    <ShieldAlert className="h-3.5 w-3.5" />
                    <span>IF GAME {nextGame} IS NEEDED</span>
                  </div>
                  <h2 className="text-xl sm:text-2xl font-black uppercase tracking-tight text-white">
                    SAVE A BACKUP
                  </h2>
                </div>
              </div>

              {/* Carryover Status Rows */}
              <div className="p-5 space-y-4">
                <div>
                  <div className="text-xs font-bold uppercase tracking-wider text-slate-200">
                    What carries over?
                  </div>
                  <p className="mt-0.5 text-xs text-slate-400">
                    With <span className="font-semibold text-slate-200">{activeChamp}</span> selected in Game {gameNumber}
                  </p>
                </div>

                <div className="space-y-2.5">
                  {/* Row 1: Previewed Pick -> OUT IN G{nextGame} */}
                  <div className="flex items-center justify-between gap-3 rounded-lg border border-[#243044] bg-[#0B0F17] p-3">
                    <div className="flex items-center gap-2.5 min-w-0">
                      <ChampPortrait name={activeChamp} size="sm" />
                      <div className="min-w-0">
                        <div className="truncate text-xs font-bold text-slate-100">
                          {activeChamp}
                        </div>
                        <div className="truncate text-[11px] text-slate-400">
                          Previewed Game {gameNumber} pick
                        </div>
                      </div>
                    </div>
                    <span className="shrink-0 rounded-md border border-[#EF4444]/35 bg-[#EF4444]/15 px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-[#EF4444] tabular-nums">
                      OUT IN G{nextGame}
                    </span>
                  </div>

                  {/* Row 2: Current-Game Ban -> BAN RESETS */}
                  <div className="flex items-center justify-between gap-3 rounded-lg border border-[#243044] bg-[#0B0F17] p-3">
                    <div className="flex items-center gap-2.5 min-w-0">
                      <ChampPortrait name={firstBan} size="sm" />
                      <div className="min-w-0">
                        <div className="truncate text-xs font-bold text-slate-100">
                          {firstBan}
                        </div>
                        <div className="truncate text-[11px] text-slate-400">
                          Game {gameNumber} ban · does not carry over
                        </div>
                      </div>
                    </div>
                    <span className="shrink-0 rounded-md border border-[#10B981]/35 bg-[#10B981]/15 px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-[#10B981]">
                      BAN RESETS
                    </span>
                  </div>

                  {/* Row 3: Top remaining open comfort threat -> IF UNPICKED */}
                  <div className="flex items-center justify-between gap-3 rounded-lg border border-[#243044] bg-[#0B0F17] p-3">
                    <div className="flex items-center gap-2.5 min-w-0">
                      <ChampPortrait name={backupCandidate.champion} size="sm" />
                      <div className="min-w-0">
                        <div className="truncate text-xs font-bold text-slate-100">
                          {backupCandidate.champion}
                        </div>
                        <div className="truncate text-[11px] text-slate-400">
                          {backupCandidate.detail}
                        </div>
                      </div>
                    </div>
                    <span className="shrink-0 rounded-md border border-[#00AEEF]/35 bg-[#00AEEF]/15 px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-[#00AEEF]">
                      IF UNPICKED
                    </span>
                  </div>
                </div>

                {totalCurrentBans > 1 && (
                  <p className="text-[11px] text-slate-500 leading-relaxed">
                    All {totalCurrentBans} bans from Game {gameNumber} reset if the series continues to Game {nextGame}.
                  </p>
                )}

                <button
                  type="button"
                  onClick={onCheckAnotherPick}
                  className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-[#00AEEF] px-4 py-2.5 text-xs font-bold text-[#0B0F17] transition-colors hover:bg-[#00AEEF]/90 cursor-pointer"
                >
                  <ArrowLeft className="h-3.5 w-3.5" />
                  <span>Check another pick</span>
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
