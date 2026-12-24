import React, { useEffect, useMemo, useState } from 'react';
import { ArrowRight, Info, SlidersHorizontal, Sparkles } from 'lucide-react';
import { ChampPortrait, ChampSplashBg } from './ChampArt';
import type { DraftAnalysis, DraftBoardDetail, ResponseBranch } from '../types';

interface Props {
  presetDetail: DraftBoardDetail;
  analysis: DraftAnalysis;
  onReturnToDraft: () => void;
  onSelectBranchOverride?: (branch: ResponseBranch) => void;
}

function parseChampRole(raw: string): { champion: string; role: string } {
  const match = raw.match(/^(.+?)\s*\(([^)]+)\)\s*$/);
  if (match) {
    return { champion: match[1].trim(), role: match[2].trim() };
  }
  return { champion: raw.trim(), role: '' };
}

function shortTeamName(name: string): string {
  return name.replace(/\s+(Kia|Esports|Alienware|Gaming)$/i, '').trim() || name;
}

function roleDisplayName(role: string): string {
  const map: Record<string, string> = {
    TOP: 'top lane',
    JGL: 'jungle',
    MID: 'mid lane',
    BOT: 'bot lane',
    SUP: 'support',
  };
  return map[role.toUpperCase()] ?? role.toLowerCase();
}

export const ComparePaths: React.FC<Props> = ({
  presetDetail,
  analysis,
  onReturnToDraft,
  onSelectBranchOverride,
}) => {
  const [selectedBranchId, setSelectedBranchId] = useState<string>(
    analysis.response_branches[0]?.id ?? '',
  );
  const [editingAssumptions, setEditingAssumptions] = useState(true);

  useEffect(() => {
    setSelectedBranchId(analysis.response_branches[0]?.id ?? '');
  }, [analysis.response_branches]);

  const activeBranch: ResponseBranch | undefined = useMemo(
    () =>
      analysis.response_branches.find((b) => b.id === selectedBranchId) ??
      analysis.response_branches[0],
    [analysis.response_branches, selectedBranchId],
  );

  const myDisplayName = shortTeamName(presetDetail.my_team.name);
  const oppDisplayName = shortTeamName(presetDetail.opp_team.name);
  const myAbbr = presetDetail.my_team.abbr || myDisplayName.slice(0, 3).toUpperCase();

  // Derive slot labels from turn timeline (e.g. R2 and B2 + B3)
  const { mySlotLabel, oppSlotsLabel } = useMemo(() => {
    const timeline = presetDetail.turn_timeline ?? [];
    const activeItem = timeline.find((t) => {
      const s = String(t.status);
      return s === 'active' || s === 'current';
    });
    const oppItem = timeline.find((t) => {
      const s = String(t.status);
      return s === 'opp' || s === 'upcoming_opp';
    });
    const myPrefix = presetDetail.my_team.side === 'blue' ? 'B' : 'R';
    const oppPrefix = presetDetail.opp_team.side === 'blue' ? 'B' : 'R';
    return {
      mySlotLabel: activeItem?.slot_label ?? `${myPrefix}2`,
      oppSlotsLabel: (oppItem?.slot_label ?? `${oppPrefix}2 + ${oppPrefix}3`).replace(/\+/g, ' + ').replace(/\s+/g, ' ').trim(),
    };
  }, [presetDetail]);

  const handleChooseBranch = (branch: ResponseBranch) => {
    setSelectedBranchId(branch.id);
    onSelectBranchOverride?.(branch);
  };

  if (!activeBranch) {
    return (
      <div className="bg-[#131A26] border border-[#243044] rounded-2xl p-8 text-center space-y-4">
        <p className="text-sm text-slate-300">
          No paired path simulations are available for this turn yet.
        </p>
        <button
          type="button"
          onClick={onReturnToDraft}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs font-bold bg-[#00AEEF] text-[#0B0F17] cursor-pointer"
        >
          <span>Return to draft</span>
          <ArrowRight className="w-3.5 h-3.5" />
        </button>
      </div>
    );
  }

  const pickA = parseChampRole(activeBranch.branch_a_pick);
  const pickB = parseChampRole(activeBranch.branch_b_pick);
  const oppRespA = activeBranch.opp_response.map(parseChampRole);

  const playerA =
    presetDetail.my_team.roster_names[pickA.role] ??
    analysis.recommendations.find((r) => r.champion === pickA.champion)?.my_player ??
    '';
  const playerB =
    presetDetail.my_team.roster_names[pickB.role] ??
    analysis.recommendations.find((r) => r.champion === pickB.champion)?.my_player ??
    '';
  const oppPlayerForA = presetDetail.opp_team.roster_names[pickA.role] ?? oppDisplayName;
  const oppTakeB = activeBranch.branch_b_opp_take ?? null;
  const pathBOppChamp = oppTakeB?.champion || pickA.champion;
  const pathBOppRole = oppTakeB?.role || pickA.role;
  const pathBOppPlayer =
    oppTakeB?.player ||
    (pathBOppRole ? presetDetail.opp_team.roster_names[pathBOppRole] : undefined) ||
    oppPlayerForA;
  const pathBOppSuffix = (oppTakeB ? oppTakeB.taken_branch_a : true)
    ? '(taken)'
    : '(open-role counter)';

  const delta = activeBranch.delta_bo5_ev;
  const isPositive = delta >= 0;
  const [ciLow, ciHigh] = activeBranch.ci95;

  const hasPositiveBranch = analysis.response_branches.some((b) => b.delta_bo5_ev > 0);
  const hasNegativeBranch = analysis.response_branches.some((b) => b.delta_bo5_ev < 0);
  const hasSignFlip = hasPositiveBranch && hasNegativeBranch;

  // Compute crisp visual interval scale bracketing 0 and [ciLow, ciHigh]
  let scaleMin = 0;
  let scaleMax = 1.5;
  if (!(ciLow >= 0 && ciHigh <= 1.45)) {
    const rawMin = Math.min(0, ciLow) - 0.25;
    const rawMax = Math.max(0, ciHigh) + 0.25;
    scaleMin = Math.floor(rawMin * 2) / 2;
    scaleMax = Math.max(Math.ceil(rawMax * 2) / 2, scaleMin + 1);
  }

  const toPct = (val: number) =>
    Math.min(100, Math.max(0, ((val - scaleMin) / (scaleMax - scaleMin)) * 100));

  const zeroPct = toPct(0);
  const lowPct = toPct(ciLow);
  const highPct = toPct(ciHigh);
  const pointPct = toPct(delta);

  const formatSignedPp = (v: number) => `${v >= 0 ? '+' : ''}${v.toFixed(2)} pp`;
  const formatAxisTick = (v: number) => (v === 0 ? '0' : `${v > 0 ? '+' : ''}${v.toFixed(1)} pp`);

  return (
    <div className="space-y-4">
      {/* 1. TOP CONTEXT BAR */}
      <div className="bg-[#131A26] border border-[#243044] rounded-xl px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="flex items-center gap-2 text-sm font-bold text-white tabular-nums">
            <span>{myDisplayName}</span>
            <span className="px-2 py-0.5 rounded bg-[#0B0F17] border border-[#243044] text-[#00AEEF] font-black">
              {presetDetail.preset.c9_wins} - {presetDetail.preset.opp_wins}
            </span>
            <span>{oppDisplayName}</span>
          </div>
          <span className="text-slate-600">·</span>
          <span className="text-xs font-bold uppercase tracking-wider text-slate-300">
            GAME {presetDetail.preset.game_number}
          </span>
          <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-amber-500/15 border border-amber-500/40 text-[#F59E0B]">
            SIMULATION
          </span>
        </div>

        <span className="text-xs font-semibold text-slate-200 bg-[#0B0F17] border border-[#243044] rounded-lg px-2.5 py-1 tabular-nums">
          TURN {String(analysis.seq).padStart(2, '0')} / 20
        </span>
      </div>

      {/* 2. HEADER ROW */}
      <div className="flex flex-wrap items-end justify-between gap-4 pt-1">
        <div>
          <h1 className="text-2xl sm:text-3xl font-black tracking-tight text-white">
            Compare {pickA.champion} vs {pickB.champion}
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Branch A: <span className="text-slate-200 font-semibold">{pickA.champion}</span> ({pickA.role || 'Pick A'}) vs Branch B:{' '}
            <span className="text-slate-200 font-semibold">{pickB.champion}</span> ({pickB.role || 'Pick B'}) — each branch assumes a specific {oppDisplayName} reply.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={() => setEditingAssumptions((v) => !v)}
            className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-semibold border transition cursor-pointer ${
              editingAssumptions
                ? 'bg-[#00AEEF]/12 border-[#00AEEF] text-[#00AEEF]'
                : 'bg-[#131A26] border-[#243044] text-slate-200 hover:border-[#00AEEF]/60 hover:text-white'
            }`}
          >
            <SlidersHorizontal className="w-3.5 h-3.5" />
            <span>{editingAssumptions ? 'Hide reply branches' : 'Edit assumptions'}</span>
          </button>

          <button
            type="button"
            onClick={onReturnToDraft}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs font-bold bg-[#00AEEF] hover:bg-[#1FC0FF] text-[#0B0F17] shadow-[0_0_20px_rgba(0,174,239,0.28)] transition cursor-pointer"
          >
            <span>Return to draft</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      {/* INTERACTIVE ASSUMPTION BRANCH SELECTOR */}
      {editingAssumptions && analysis.response_branches.length > 0 && (
        <div className="bg-[#131A26] border border-[#00AEEF]/40 rounded-xl p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-bold uppercase tracking-wider text-[#00AEEF]">
              Assumed {oppDisplayName} reply branches ({oppSlotsLabel}) · {pickA.champion} vs {pickB.champion}
            </span>
            <span className="text-[11px] text-slate-400">
              Select a paired CRN branch to update Path A vs Path B
            </span>
          </div>

          {hasSignFlip && (
            <div className="rounded-lg border border-amber-500/35 bg-amber-500/10 px-3.5 py-2.5 flex items-start gap-2.5 text-xs text-amber-100/95">
              <Info className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
              <span>
                <strong className="font-bold text-amber-300">Reply-dependent edge:</strong>{' '}
                The better path depends on which reply {oppDisplayName} chooses —{' '}
                <strong className="text-emerald-300">Positive (+) = {pickA.champion} leads</strong>;{' '}
                <strong className="text-rose-300">Negative (−) = {pickB.champion} leads</strong>.
              </span>
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
            {analysis.response_branches.map((branch) => {
              const isSelected = branch.id === activeBranch.id;
              const bPos = branch.delta_bo5_ev >= 0;
              const bPickA = parseChampRole(branch.branch_a_pick);
              const bPickB = parseChampRole(branch.branch_b_pick);
              const oppParsed = branch.opp_response.map(parseChampRole);
              return (
                <button
                  key={branch.id}
                  type="button"
                  onClick={() => handleChooseBranch(branch)}
                  className={`text-left rounded-xl p-3 border transition cursor-pointer space-y-2 ${
                    isSelected
                      ? 'bg-[#00AEEF]/12 border-[#00AEEF]'
                      : 'bg-[#0B0F17] border-[#243044] hover:border-slate-500'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-white truncate">{branch.label}</span>
                    <span
                      className={`text-xs font-bold tabular-nums shrink-0 ${
                        bPos ? 'text-[#10B981]' : 'text-[#EF4444]'
                      }`}
                    >
                      {formatSignedPp(branch.delta_bo5_ev)}
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-300 leading-snug">
                    <span className="font-semibold text-sky-300">Branch A: {bPickA.champion}</span>
                    <span className="text-slate-500"> vs </span>
                    <span className="font-semibold text-slate-200">Branch B: {bPickB.champion}</span>
                    <span className="text-slate-500"> | Opp replies: </span>
                    <span className="text-amber-200 font-medium">
                      {oppParsed.map((p) => p.champion).join(' + ')}
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-slate-300">
                    {oppParsed.map((parsed, i) => (
                      <React.Fragment key={`${parsed.champion}-${i}`}>
                        {i > 0 && <span className="text-slate-500">+</span>}
                        <span className="inline-flex items-center gap-1">
                          <ChampPortrait name={parsed.champion} size="xs" />
                          <span>{parsed.champion}</span>
                        </span>
                      </React.Fragment>
                    ))}
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* 3. TWO LARGE SIDE-BY-SIDE SPLASH CARDS */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {/* LEFT CARD: PATH A */}
        <article className="bg-[#131A26] border border-[#00AEEF]/65 rounded-2xl overflow-hidden flex flex-col justify-between shadow-[0_0_28px_rgba(0,174,239,0.08)]">
          <div>
            <div className="relative min-h-[156px] p-5 border-b border-[#243044] flex flex-col justify-between overflow-hidden bg-[#0B0F17]">
              <ChampSplashBg name={pickA.champion} />

              <div className="relative z-10 flex items-center justify-between gap-2">
                <span className="text-[11px] font-bold uppercase tracking-wider px-2.5 py-1 rounded-full bg-[#00AEEF]/18 text-[#00AEEF] border border-[#00AEEF]/45">
                  PATH A · {myAbbr} {mySlotLabel}
                </span>
                {isPositive && (
                  <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-emerald-500/15 text-[#10B981] border border-emerald-500/35">
                    <Sparkles className="w-3 h-3" /> Higher EV
                  </span>
                )}
              </div>

              <div className="relative z-10 mt-4">
                <h2 className="text-3xl font-black tracking-tight text-white">{pickA.champion}</h2>
                <p className="text-xs font-semibold text-slate-300 mt-1">
                  {pickA.role}
                  {playerA ? ` · ${playerA}` : ''}
                </p>
              </div>
            </div>

            <div className="p-5 space-y-4">
              <div>
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 mb-2.5">
                  ASSUMED {oppDisplayName.toUpperCase()} RESPONSE ({oppSlotsLabel})
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  {oppRespA.map((rc, idx) => {
                    const oppPlayer = presetDetail.opp_team.roster_names[rc.role] ?? '';
                    return (
                      <div
                        key={`${rc.champion}-${idx}`}
                        className="flex items-center gap-2.5 p-2.5 rounded-xl bg-[#0B0F17] border border-[#243044]"
                      >
                        <ChampPortrait name={rc.champion} size="sm" />
                        <div className="min-w-0">
                          <div className="text-sm font-bold text-slate-100 truncate">
                            {rc.champion}
                          </div>
                          <div className="text-[11px] text-slate-400 truncate">
                            {rc.role || 'Flex'}
                            {oppPlayer ? ` · ${oppPlayer}` : ''}
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            </div>
          </div>

          <div className="px-5 py-4 border-t border-[#243044] bg-[#0E1420] flex items-baseline justify-between gap-2">
            <span className="text-xs font-medium text-slate-400">
              Projected series win chance
            </span>
            <span className="text-2xl font-black text-[#00AEEF] tabular-nums">
              {activeBranch.branch_a_bo5_ev.toFixed(2)}%
            </span>
          </div>
        </article>

        {/* RIGHT CARD: PATH B */}
        <article className="bg-[#131A26] border border-[#243044] rounded-2xl overflow-hidden flex flex-col justify-between">
          <div>
            <div className="relative min-h-[156px] p-5 border-b border-[#243044] flex flex-col justify-between overflow-hidden bg-[#0B0F17]">
              <ChampSplashBg name={pickB.champion} />

              <div className="relative z-10 flex items-center justify-between gap-2">
                <span className="text-[11px] font-bold uppercase tracking-wider px-2.5 py-1 rounded-full bg-slate-800/80 text-slate-200 border border-slate-600/60">
                  PATH B · {myAbbr} {mySlotLabel}
                </span>
                {!isPositive && (
                  <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full bg-emerald-500/15 text-[#10B981] border border-emerald-500/35">
                    <Sparkles className="w-3 h-3" /> Higher EV
                  </span>
                )}
              </div>

              <div className="relative z-10 mt-4">
                <h2 className="text-3xl font-black tracking-tight text-white">{pickB.champion}</h2>
                <p className="text-xs font-semibold text-slate-300 mt-1">
                  {pickB.role}
                  {playerB ? ` · ${playerB}` : ''}
                </p>
              </div>
            </div>

            <div className="p-5 space-y-4">
              <div>
                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400 mb-2.5">
                  ASSUMED {oppDisplayName.toUpperCase()} RESPONSE ({oppSlotsLabel})
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  <div className="flex items-center gap-2.5 p-2.5 rounded-xl bg-[#0B0F17] border border-amber-500/35">
                    <ChampPortrait name={pathBOppChamp} size="sm" />
                    <div className="min-w-0">
                      <div className="text-sm font-bold text-slate-100 truncate">
                        {pathBOppChamp}
                      </div>
                      <div className="text-[11px] text-amber-300/90 truncate">
                        {pathBOppRole ? `${pathBOppRole} · ` : ''}
                        {pathBOppPlayer} {pathBOppSuffix}
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center gap-2.5 p-2.5 rounded-xl bg-[#0B0F17] border border-[#243044] border-dashed">
                    <div className="h-8 w-8 rounded-md border border-[#243044] bg-[#131A26] flex items-center justify-center text-[10px] font-bold text-slate-400 shrink-0">
                      AUTO
                    </div>
                    <div className="min-w-0">
                      <div className="text-sm font-semibold text-slate-200 truncate">Auto-fill</div>
                      <div className="text-[11px] text-slate-400 truncate">
                        Model-sampled follow-up
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="px-5 py-4 border-t border-[#243044] bg-[#0E1420] flex items-baseline justify-between gap-2">
            <span className="text-xs font-medium text-slate-400">
              Projected series win chance
            </span>
            <span className="text-2xl font-black text-slate-100 tabular-nums">
              {activeBranch.branch_b_bo5_ev.toFixed(2)}%
            </span>
          </div>
        </article>
      </div>

      {/* 4. BOTTOM DIFFERENCE & 95% SIMULATION INTERVAL CARD */}
      <section className="bg-[#131A26] border border-[#243044] rounded-2xl p-5 space-y-4">
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-center">
          {/* Left: Difference A minus B */}
          <div className="lg:col-span-3 space-y-1">
            <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
              DIFFERENCE · A MINUS B
            </div>
            <div
              className={`text-3xl font-black tracking-tight tabular-nums ${
                isPositive ? 'text-[#10B981]' : 'text-[#EF4444]'
              }`}
            >
              {formatSignedPp(delta)}
            </div>
            <div className="text-xs text-slate-400">
              {isPositive
                ? `Favors Path A (${pickA.champion})`
                : `Favors Path B (${pickB.champion})`}
            </div>
          </div>

          {/* Center: 95% simulation interval slider bar */}
          <div className="lg:col-span-5 space-y-2">
            <div className="flex items-baseline justify-between gap-2">
              <span className="text-xs font-bold text-slate-200">95% simulation interval</span>
              <span className="text-xs font-mono font-semibold text-[#00AEEF] tabular-nums">
                {ciLow >= 0 ? '+' : ''}
                {ciLow.toFixed(2)} to {ciHigh >= 0 ? '+' : ''}
                {ciHigh.toFixed(2)} pp
              </span>
            </div>

            {/* Visual horizontal range bar */}
            <div className="pt-1.5 pb-1">
              <div className="relative h-2.5 rounded-full bg-[#0B0F17] border border-[#243044]">
                {/* Zero baseline tick */}
                <div
                  className="absolute -top-1 -bottom-1 w-px bg-slate-500/70"
                  style={{ left: `${zeroPct}%` }}
                />

                {/* Glowing CI range bar */}
                <div
                  className="absolute top-0 bottom-0 rounded-full bg-[#00AEEF]/80 shadow-[0_0_12px_rgba(0,174,239,0.55)]"
                  style={{
                    left: `${lowPct}%`,
                    width: `${Math.max(2, highPct - lowPct)}%`,
                  }}
                />

                {/* Center point estimate dot */}
                <div
                  className="absolute top-1/2 -translate-y-1/2 -translate-x-1/2 h-3.5 w-3.5 rounded-full bg-white border-2 border-[#00AEEF] shadow-[0_0_10px_rgba(0,174,239,0.9)]"
                  style={{ left: `${pointPct}%` }}
                />
              </div>

              <div className="mt-1.5 flex items-center justify-between text-[10px] font-mono text-slate-500 tabular-nums">
                <span>{formatAxisTick(scaleMin)}</span>
                {scaleMin < 0 && scaleMax > 0 && <span>0</span>}
                <span>{formatAxisTick(scaleMax)}</span>
              </div>
            </div>

            <div className="text-[11px] font-mono text-slate-400 tabular-nums">
              CRN VRF {activeBranch.vrf}x · {activeBranch.runtime_ms}ms
            </div>
          </div>

          {/* Right: What changes? */}
          <div className="lg:col-span-4 lg:border-l lg:border-[#243044] lg:pl-5 space-y-1">
            <div className="text-xs font-bold text-slate-200">What changes?</div>
            <p className="text-xs text-slate-300 leading-relaxed">
              {oppTakeB && !oppTakeB.taken_branch_a
                ? `Path A secures ${pickA.champion} (${pickA.role}). Path B picks ${pickB.champion} while ${oppDisplayName} takes ${oppTakeB.champion} (${oppTakeB.role}) since ${oppDisplayName}'s ${pickA.role} slot is already filled.`
                : `Path A denies ${pickA.champion}. Path B secures ${roleDisplayName(pickB.role)} and lets ${oppDisplayName} take ${pickA.champion}.`}
            </p>
          </div>
        </div>

        {/* Explicit honest disclaimer */}
        <div className="pt-3.5 border-t border-[#243044] flex items-start gap-2 text-xs text-slate-400">
          <Info className="w-4 h-4 text-slate-500 shrink-0 mt-0.5" />
          <span>
            This interval measures simulation precision under the stated assumptions. It cannot
            establish what would have happened in the match.
          </span>
        </div>
      </section>
    </div>
  );
};
