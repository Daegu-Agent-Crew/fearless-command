import React, { useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, Clock, Cpu, GitBranch, Info, Lock, Play, RotateCcw, ShieldAlert, Zap } from 'lucide-react';
import type { DraftAnalysis, PresetDetail, PresetMeta, Recommendation, ResponseBranch } from '../types';

interface Props {
  presetDetail: PresetDetail;
  presets: PresetMeta[];
  activePresetId: string;
  onSelectPreset: (id: string) => void;
  backendMode: 'live' | 'demo';
  onLiveRecompute: (opts: {
    blueHasFirstPick: boolean;
    forcedOppResponse?: string[] | null;
    myPicksOverride?: Record<string, string>;
  }) => Promise<DraftAnalysis | null>;
}

const ROLES = ['TOP', 'JGL', 'MID', 'BOT', 'SUP'] as const;

export const CommandRoom: React.FC<Props> = ({
  presetDetail,
  presets,
  activePresetId,
  onSelectPreset,
  backendMode,
  onLiveRecompute,
}) => {
  const [analysis, setAnalysis] = useState<DraftAnalysis>(presetDetail.analysis);
  const [blueFirstPick, setBlueFirstPick] = useState<boolean>(presetDetail.blue_has_first_pick);
  const [selectedBranchId, setSelectedBranchId] = useState<string>(presetDetail.analysis.response_branches[0]?.id ?? '');
  const [selectedChamp, setSelectedChamp] = useState<string | null>(null);
  const [loadingLive, setLoadingLive] = useState(false);

  // 30-second real pro stage draft timer
  const [timerRunning, setTimerRunning] = useState(false);
  const [secondsLeft, setSecondsLeft] = useState(30);

  // Reset local state whenever preset changes
  useEffect(() => {
    setAnalysis(presetDetail.analysis);
    setBlueFirstPick(presetDetail.blue_has_first_pick);
    setSelectedBranchId(presetDetail.analysis.response_branches[0]?.id ?? '');
    setSelectedChamp(presetDetail.analysis.recommendations[0]?.champion ?? null);
    setTimerRunning(false);
    setSecondsLeft(30);
  }, [presetDetail]);

  useEffect(() => {
    if (!timerRunning) return;
    if (secondsLeft <= 0) {
      setTimerRunning(false);
      return;
    }
    const id = window.setInterval(() => setSecondsLeft((s) => Math.max(0, s - 1)), 1000);
    return () => window.clearInterval(id);
  }, [timerRunning, secondsLeft]);

  const activeBranch: ResponseBranch | undefined =
    analysis.response_branches.find((b) => b.id === selectedBranchId) ?? analysis.response_branches[0];

  const handleToggleFirstSelection = async () => {
    const nextVal = !blueFirstPick;
    setBlueFirstPick(nextVal);
    if (backendMode === 'live') {
      setLoadingLive(true);
      const updated = await onLiveRecompute({ blueHasFirstPick: nextVal });
      if (updated) {
        setAnalysis(updated);
        setSelectedBranchId(updated.response_branches[0]?.id ?? '');
      }
      setLoadingLive(false);
    }
  };

  const handleSelectBranch = async (b: ResponseBranch) => {
    setSelectedBranchId(b.id);
    if (backendMode === 'live' && b.opp_response.length > 0) {
      setLoadingLive(true);
      const cleanChamps = b.opp_response.map((s) => s.split(' (')[0].trim());
      const updated = await onLiveRecompute({ blueHasFirstPick: blueFirstPick, forcedOppResponse: cleanChamps });
      if (updated) {
        setAnalysis((prev) => ({ ...prev, recommendations: updated.recommendations }));
      }
      setLoadingLive(false);
    }
  };

  const urgencyBadge = (u: Recommendation['urgency']) => {
    if (u === 'LOCK NOW') return 'bg-red-500/20 text-red-300 border-red-500/50';
    if (u === 'CONTESTED') return 'bg-amber-500/20 text-amber-300 border-amber-500/50';
    return 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40';
  };

  const mySideColor = presetDetail.my_team.side === 'blue' ? 'text-[#00AEEF]' : 'text-red-400';
  const oppSideColor = presetDetail.opp_team.side === 'blue' ? 'text-[#00AEEF]' : 'text-red-400';
  const myBorderColor = presetDetail.my_team.side === 'blue' ? 'border-[#00AEEF]/40' : 'border-red-500/40';
  const oppBorderColor = presetDetail.opp_team.side === 'blue' ? 'border-[#00AEEF]/40' : 'border-red-500/40';

  const topRec = analysis.recommendations[0];
  const oppRemainingByRole: Record<string, number> = {};
  presetDetail.scouting.roster_matrix.forEach((r) => {
    oppRemainingByRole[r.role] = r.comfort_count;
  });

  return (
    <div className="space-y-3">
      {/* TOP BAR: 5-Second Situation Strip (Time-Machine Selector + 2026 First Selection + 30s Stage Timer) */}
      <div className="bg-[#131A26] border border-[#243044] rounded-xl p-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-bold uppercase tracking-wider text-[#00AEEF] px-2 py-1 rounded bg-[#00AEEF]/10 border border-[#00AEEF]/30">
            Time-Machine Scenario
          </span>
          <div className="flex flex-wrap gap-1.5">
            {presets.map((p) => (
              <button
                key={p.id}
                onClick={() => onSelectPreset(p.id)}
                className={`text-xs px-2.5 py-1 rounded-lg border font-medium transition cursor-pointer ${
                  p.id === activePresetId
                    ? 'bg-[#00AEEF] text-[#0B0F17] border-[#00AEEF] font-bold'
                    : 'bg-[#0B0F17] text-slate-300 border-[#243044] hover:border-slate-500'
                }`}
              >
                {p.series_id} · G{p.game_number} seq {p.decision_seq}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {/* 2026 Riot First Selection Toggle */}
          <button
            onClick={handleToggleFirstSelection}
            title="2026 Riot First Selection decouples Side (Blue/Red) from Pick Order (First/Second Pick)"
            className="text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0F17] border border-[#243044] hover:border-[#00AEEF] flex items-center gap-2 transition cursor-pointer"
          >
            <span className="text-slate-400">2026 First Selection:</span>
            <span className={`font-bold ${blueFirstPick ? 'text-[#00AEEF]' : 'text-red-400'}`}>
              {blueFirstPick ? 'BLUE = 1st Pick' : 'RED = 1st Pick'}
            </span>
          </button>

          {/* Live 30s Stage Timer */}
          <div className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-[#0B0F17] border border-[#243044]">
            <Clock className={`w-3.5 h-3.5 ${secondsLeft <= 10 ? 'text-red-400 animate-pulse' : 'text-[#00AEEF]'}`} />
            <span className={`font-mono text-sm font-bold tabular-nums ${secondsLeft <= 10 ? 'text-red-400' : 'text-slate-100'}`}>
              00:{secondsLeft.toString().padStart(2, '0')}
            </span>
            <button
              onClick={() => setTimerRunning((r) => !r)}
              className="ml-1 text-[11px] px-1.5 py-0.5 rounded bg-[#1B2434] hover:bg-[#243044] text-slate-200 cursor-pointer flex items-center gap-0.5"
            >
              <Play className="w-3 h-3" /> {timerRunning ? 'Pause' : '30s'}
            </button>
            <button
              onClick={() => { setTimerRunning(false); setSecondsLeft(30); }}
              className="text-[11px] p-1 rounded hover:bg-[#1B2434] text-slate-400 cursor-pointer"
              title="Reset 30s timer"
            >
              <RotateCcw className="w-3 h-3" />
            </button>
          </div>
        </div>
      </div>

      {/* FEARLESS LOCKOUT RIBBON */}
      <div className="bg-[#131A26] border border-[#243044] rounded-xl px-3.5 py-2.5 flex flex-col md:flex-row md:items-center gap-2.5">
        <div className="flex items-center gap-1.5 shrink-0">
          {[1, 2, 3, 4, 5].map((gn) => {
            const isDone = gn < presetDetail.preset.game_number;
            const isLive = gn === presetDetail.preset.game_number;
            return (
              <span
                key={gn}
                className={`text-xs font-bold px-2.5 py-1 rounded-md border tabular-nums ${
                  isLive
                    ? 'bg-[#00AEEF] text-[#0B0F17] border-[#00AEEF]'
                    : isDone
                    ? 'bg-[#1B2434] text-slate-300 border-[#243044]'
                    : 'bg-[#0B0F17] text-slate-500 border-[#1B2434]'
                }`}
              >
                G{gn} {isLive ? '(LIVE)' : isDone ? '✓' : ''}
              </span>
            );
          })}
          <span className="ml-2 text-xs font-semibold text-amber-400 flex items-center gap-1">
            <Lock className="w-3.5 h-3.5" /> {presetDetail.locked_prior.length} Fearless Locked
          </span>
        </div>

        <div className="flex-1 flex flex-wrap gap-1 max-h-14 overflow-y-auto">
          {presetDetail.locked_prior.map((ch) => (
            <span
              key={ch}
              className="text-[11px] px-2 py-0.5 rounded bg-[#0B0F17] border border-amber-500/20 text-slate-400 line-through decoration-amber-500/60"
            >
              {ch}
            </span>
          ))}
        </div>
      </div>

      {/* 3-COLUMN TACTICAL DRAFT ARENA */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-3.5">
        {/* LEFT COLUMN: CLOUD9 KIA (22%) */}
        <div className={`xl:col-span-3 bg-[#131A26] border ${myBorderColor} rounded-xl p-3.5 flex flex-col justify-between`}>
          <div>
            <div className="flex items-center justify-between pb-2.5 border-b border-[#243044]">
              <div>
                <div className={`text-xs font-bold uppercase tracking-wider ${mySideColor}`}>
                  {presetDetail.my_team.side.toUpperCase()} SIDE · {presetDetail.my_team.name}
                </div>
                <div className="text-[11px] text-slate-400 tabular-nums">
                  Series Score: {presetDetail.preset.c9_wins} · Pre-Series Elo {presetDetail.my_team.elo}
                </div>
              </div>
              <span className="text-lg font-black tabular-nums text-slate-100">{presetDetail.preset.c9_wins}</span>
            </div>

            {/* Bans */}
            <div className="mt-2.5">
              <div className="text-[10px] uppercase tracking-wider text-slate-500 mb-1">Bans</div>
              <div className="flex flex-wrap gap-1.5">
                {presetDetail.bans_my.map((b) => (
                  <span key={b} className="text-[11px] px-2 py-0.5 rounded bg-red-950/40 border border-red-500/30 text-red-300 line-through">
                    {b}
                  </span>
                ))}
              </div>
            </div>

            {/* 5 Role Slots */}
            <div className="mt-3 space-y-2">
              {ROLES.map((r) => {
                const lockedChamp = presetDetail.my_picks_map[r];
                const previewRec = !lockedChamp && selectedChamp
                  ? analysis.recommendations.find((rec) => rec.champion === selectedChamp && rec.role === r)
                  : undefined;
                return (
                  <div
                    key={r}
                    className={`rounded-lg p-2.5 border transition ${
                      lockedChamp
                        ? 'bg-[#0B0F17] border-[#243044]'
                        : previewRec
                        ? 'bg-[#00AEEF]/12 border-[#00AEEF] shadow-[0_0_16px_rgba(0,174,239,0.2)]'
                        : 'bg-[#0B0F17]/60 border-dashed border-[#243044]'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-[#1B2434] text-[#00AEEF]">{r}</span>
                      <span className="text-[11px] text-slate-400">{presetDetail.my_team.roster_names[r]}</span>
                    </div>
                    <div className="mt-1 flex items-center justify-between">
                      {lockedChamp ? (
                        <span className="text-sm font-bold text-slate-100 flex items-center gap-1.5">
                          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" /> {lockedChamp}
                        </span>
                      ) : previewRec ? (
                        <span className="text-sm font-bold text-[#00AEEF] flex items-center gap-1.5">
                          <Zap className="w-3.5 h-3.5" /> {previewRec.champion} <span className="text-[10px] font-normal">(Preview seq {analysis.seq})</span>
                        </span>
                      ) : (
                        <span className="text-xs text-slate-500">OPEN SLOT · seq {analysis.seq}+</span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="mt-3 pt-2.5 border-t border-[#243044] text-[11px] text-slate-400">
            <span className="text-slate-200 font-semibold">Actual Historical seq {presetDetail.preset.decision_seq}:</span>{' '}
            {presetDetail.preset.actual_c9_pick}
          </div>
        </div>

        {/* CENTER COLUMN: AI DECISION ENGINE — DELAY RISK + INTERACTIVE CRN BRANCHING TREE (56%) */}
        <div className="xl:col-span-6 space-y-3.5">
          {/* 1. Scenario Context & Top Headline */}
          <div className="bg-[#131A26] border border-[#00AEEF]/40 rounded-xl p-3.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Cpu className="w-4 h-4 text-[#00AEEF]" />
                <h2 className="text-sm font-bold uppercase tracking-wider text-slate-100">
                  AI Delay-Risk & Bo5 Series EV Engine — Turn seq {analysis.seq}
                </h2>
              </div>
              <div className="flex items-center gap-2 text-[11px]">
                <span className="px-2 py-0.5 rounded bg-amber-500/15 border border-amber-500/30 text-amber-300 font-semibold">
                  MODEL-ESTIMATED COUNTERFACTUAL
                </span>
                {loadingLive && <span className="text-[#00AEEF] animate-pulse font-semibold">Simulating CRN...</span>}
              </div>
            </div>
            <p className="text-xs text-slate-300 mt-1.5 leading-relaxed">{presetDetail.preset.headline}</p>

            {/* Quick Win Prob & Delay Risk Formula Strip */}
            {topRec && (
              <div className="mt-3 grid grid-cols-3 gap-2">
                <div className="bg-[#0B0F17] border border-[#243044] rounded-lg p-2.5">
                  <div className="text-[10px] uppercase text-slate-400">Top Priority Lock</div>
                  <div className="text-base font-black text-[#00AEEF] mt-0.5">{topRec.champion} <span className="text-xs text-slate-400">({topRec.role})</span></div>
                  <div className="text-[11px] text-slate-400 tabular-nums">Est Bo5 EV: <strong className="text-emerald-400">{topRec.est_bo5_ev}%</strong></div>
                </div>
                <div className="bg-[#0B0F17] border border-[#243044] rounded-lg p-2.5">
                  <div className="text-[10px] uppercase text-slate-400">Delay Risk Formula</div>
                  <div className="text-xs font-mono font-bold text-amber-300 mt-1 tabular-nums">
                    {topRec.p_lost}% × {topRec.loss_if_lost_ev}% = {topRec.delay_risk_ev}
                  </div>
                  <div className="text-[10px] text-slate-500 mt-0.5">P(Lost) × Model Loss if Lost</div>
                </div>
                <div className="bg-[#0B0F17] border border-[#243044] rounded-lg p-2.5">
                  <div className="text-[10px] uppercase text-slate-400">Opponent Intervening</div>
                  <div className="text-base font-bold text-slate-100 mt-0.5 tabular-nums">
                    {analysis.intervening_opp_picks} Picks · {analysis.intervening_opp_bans} Bans
                  </div>
                  <div className="text-[10px] text-slate-400">Before our next pick turn</div>
                </div>
              </div>
            )}
          </div>

          {/* 2. 15-SECOND COMPARISON: DELAY RISK & SURVIVAL TABLE */}
          <div className="bg-[#131A26] border border-[#243044] rounded-xl p-3.5">
            <div className="flex items-center justify-between mb-2.5">
              <div>
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">
                  Candidate Comparison — Survival × Delay Risk × Bo5 Series EV
                </h3>
                <p className="text-[11px] text-slate-400">
                  Click any champion to preview locking it on the draft board (sorted by Bo5 EV + Delay Risk urgency)
                </p>
              </div>
              <span className="text-[11px] font-mono text-slate-400 tabular-nums">
                CRN 5k: {topRec?.runtime_ms ?? 8} ms
              </span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-[#243044] text-[10px] uppercase tracking-wider text-slate-400">
                    <th className="py-1.5 pr-2">Candidate</th>
                    <th className="py-1.5 px-2 text-right">P(Survive)</th>
                    <th className="py-1.5 px-2 text-right">Loss if Lost</th>
                    <th className="py-1.5 px-2 text-right">Delay Risk</th>
                    <th className="py-1.5 px-2 text-right">Est Bo5 EV</th>
                    <th className="py-1.5 pl-2 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1B2434] text-xs">
                  {analysis.recommendations.slice(0, 6).map((rec, idx) => {
                    const isSel = selectedChamp === rec.champion;
                    return (
                      <tr
                        key={`${rec.champion}_${rec.role}`}
                        onClick={() => setSelectedChamp(rec.champion)}
                        className={`cursor-pointer transition ${
                          isSel ? 'bg-[#00AEEF]/12' : 'hover:bg-[#1B2434]/60'
                        }`}
                      >
                        <td className="py-2 pr-2">
                          <div className="flex items-center gap-1.5">
                            <span className="text-[10px] font-mono text-slate-500 w-4">#{idx + 1}</span>
                            <span className="font-bold text-slate-100">{rec.champion}</span>
                            <span className="text-[10px] px-1.5 py-0.5 rounded bg-[#1B2434] text-sky-300 font-semibold">{rec.role}</span>
                            {rec.sup_bot_risk_signal && (
                              <span title="Opponent SUP/BOT comfort-cliff risk signal" className="text-[9px] px-1 py-0.5 rounded bg-amber-500/20 text-amber-300 font-bold">
                                PINCH
                              </span>
                            )}
                          </div>
                          <div className="text-[10px] text-slate-400 pl-5">
                            {rec.my_player} ({rec.my_games}G) vs {rec.opp_player} ({rec.opp_games}G → {rec.opp_comfort_left_after} left)
                          </div>
                        </td>
                        <td className="py-2 px-2 text-right tabular-nums">
                          <div className="font-semibold text-slate-200">{rec.p_survive}%</div>
                          <div className="text-[10px] text-slate-500">{rec.p_lost}% lost</div>
                        </td>
                        <td className="py-2 px-2 text-right tabular-nums font-medium text-amber-300">
                          {rec.loss_if_lost_ev > 0 ? `-${rec.loss_if_lost_ev.toFixed(2)}%` : '0.00%'}
                        </td>
                        <td className="py-2 px-2 text-right tabular-nums">
                          <span className={`font-bold ${rec.delay_risk_ev >= 0.12 ? 'text-red-300' : 'text-slate-300'}`}>
                            {rec.delay_risk_ev.toFixed(3)}
                          </span>
                        </td>
                        <td className="py-2 px-2 text-right tabular-nums">
                          <span className="font-bold text-emerald-400">{rec.est_bo5_ev.toFixed(1)}%</span>
                        </td>
                        <td className="py-2 pl-2 text-right">
                          <span className={`text-[10px] font-bold px-2 py-0.5 rounded border ${urgencyBadge(rec.urgency)}`}>
                            {rec.urgency}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* 3. 30-SECOND DECISION: INTERACTIVE OPPONENT-RESPONSE BRANCHING TREE (CRN) */}
          <div className="bg-[#131A26] border border-[#243044] rounded-xl p-3.5">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5">
              <div className="flex items-center gap-2">
                <GitBranch className="w-4 h-4 text-[#00AEEF]" />
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-200">
                  Interactive Opponent-Response Branching (CRN Paired Simulation)
                </h3>
              </div>
              {activeBranch && (
                <span className="text-[11px] font-mono text-emerald-300 bg-emerald-500/10 border border-emerald-500/30 px-2 py-0.5 rounded tabular-nums">
                  CRN VRF: {activeBranch.vrf}x · SE {activeBranch.crn_paired_se}% · {activeBranch.runtime_ms}ms
                </span>
              )}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              {analysis.response_branches.map((b) => {
                const isSelected = b.id === activeBranch?.id;
                const pos = b.delta_bo5_ev >= 0;
                return (
                  <button
                    key={b.id}
                    onClick={() => handleSelectBranch(b)}
                    className={`text-left p-2.5 rounded-lg border transition cursor-pointer ${
                      isSelected
                        ? 'bg-[#00AEEF]/12 border-[#00AEEF]'
                        : 'bg-[#0B0F17] border-[#243044] hover:border-slate-500'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-slate-100">{b.label}</span>
                      <span className={`text-xs font-black tabular-nums ${pos ? 'text-emerald-400' : 'text-red-400'}`}>
                        {pos ? '+' : ''}{b.delta_bo5_ev.toFixed(2)}%
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-400 mt-1">
                      If Opp responds: <span className="text-slate-200 font-medium">{b.opp_response.join(' + ')}</span>
                    </div>
                    <div className="mt-1.5 text-[10px] font-mono text-slate-400 tabular-nums">
                      MC 95% CI: [{b.ci95[0] >= 0 ? '+' : ''}{b.ci95[0]}%, {b.ci95[1] >= 0 ? '+' : ''}{b.ci95[1]}%]
                    </div>
                  </button>
                );
              })}
            </div>

            {activeBranch && (
              <div className="mt-2.5 p-2.5 rounded-lg bg-[#0B0F17] border border-[#243044] flex flex-wrap items-center justify-between gap-2 text-xs">
                <div>
                  <span className="text-slate-400">Branch A</span>{' '}
                  <strong className="text-[#00AEEF]">{activeBranch.branch_a_pick}</strong>{' '}
                  <span className="tabular-nums font-bold text-slate-100">({activeBranch.branch_a_bo5_ev}%)</span>
                  <span className="mx-2 text-slate-500">vs</span>
                  <span className="text-slate-400">Branch B</span>{' '}
                  <strong className="text-slate-200">{activeBranch.branch_b_pick}</strong>{' '}
                  <span className="tabular-nums text-slate-300">({activeBranch.branch_b_bo5_ev}%)</span>
                </div>
                <div className="text-[11px] text-slate-400 flex items-center gap-1">
                  <Info className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                  <span>95% CI = Monte Carlo precision under model assumptions (not total real-world uncertainty)</span>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* RIGHT COLUMN: OPPONENT (22%) */}
        <div className={`xl:col-span-3 bg-[#131A26] border ${oppBorderColor} rounded-xl p-3.5 flex flex-col justify-between`}>
          <div>
            <div className="flex items-center justify-between pb-2.5 border-b border-[#243044]">
              <div>
                <div className={`text-xs font-bold uppercase tracking-wider ${oppSideColor}`}>
                  {presetDetail.opp_team.side.toUpperCase()} SIDE · {presetDetail.opp_team.name}
                </div>
                <div className="text-[11px] text-slate-400 tabular-nums">
                  Series Score: {presetDetail.preset.opp_wins} · Pre-Series Elo {presetDetail.opp_team.elo}
                </div>
              </div>
              <span className="text-lg font-black tabular-nums text-slate-100">{presetDetail.preset.opp_wins}</span>
            </div>

            {/* Opponent Bans */}
            <div className="mt-2.5">
              <div className="text-[10px] uppercase tracking-wider text-slate-500 mb-1">Bans</div>
              <div className="flex flex-wrap gap-1.5">
                {presetDetail.bans_opp.map((b) => (
                  <span key={b} className="text-[11px] px-2 py-0.5 rounded bg-red-950/40 border border-red-500/30 text-red-300 line-through">
                    {b}
                  </span>
                ))}
              </div>
            </div>

            {/* 5 Opponent Role Slots */}
            <div className="mt-3 space-y-2">
              {ROLES.map((r) => {
                const lockedChamp = presetDetail.opp_picks_map[r];
                const remComf = oppRemainingByRole[r] ?? 0;
                const danger = !lockedChamp && remComf <= 2;
                return (
                  <div
                    key={r}
                    className={`rounded-lg p-2.5 border ${
                      lockedChamp
                        ? 'bg-[#0B0F17] border-[#243044]'
                        : danger
                        ? 'bg-amber-950/20 border-amber-500/40'
                        : 'bg-[#0B0F17]/60 border-dashed border-[#243044]'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-[#1B2434] text-red-300">{r}</span>
                      <span className="text-[11px] text-slate-400">{presetDetail.opp_team.roster_names[r]}</span>
                    </div>
                    <div className="mt-1 flex items-center justify-between">
                      {lockedChamp ? (
                        <span className="text-sm font-bold text-slate-100">{lockedChamp}</span>
                      ) : (
                        <span className={`text-xs font-semibold flex items-center gap-1 ${danger ? 'text-amber-300' : 'text-slate-500'}`}>
                          {danger && <AlertTriangle className="w-3.5 h-3.5" />}
                          OPEN · {remComf} comfort left
                        </span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="mt-3 pt-2.5 border-t border-[#243044]">
            <div className="text-[10px] uppercase tracking-wider text-slate-500 mb-1.5 flex items-center gap-1">
              <ShieldAlert className="w-3 h-3 text-amber-400" /> Remaining Opponent Comfort Pool
            </div>
            <div className="grid grid-cols-5 gap-1 text-center">
              {ROLES.map((r) => {
                const cnt = oppRemainingByRole[r] ?? 0;
                const hot = cnt <= 2;
                return (
                  <div
                    key={r}
                    className={`py-1 rounded border text-[10px] tabular-nums ${
                      hot ? 'bg-red-500/15 border-red-500/40 text-red-300 font-bold' : 'bg-[#0B0F17] border-[#243044] text-slate-300'
                    }`}
                  >
                    <div>{r}</div>
                    <div className="text-xs">{cnt}</div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
