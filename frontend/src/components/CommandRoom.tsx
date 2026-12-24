import React, { useEffect, useMemo, useState } from 'react';
import {
  ArrowRight,
  CheckCircle2,
  Clock,
  Equal,
  Eye,
  GitBranch,
  Info,
  Loader2,
  Lock,
  Play,
  RotateCcw,
  Sparkles,
} from 'lucide-react';
import { ChampPortrait, ChampSplashBg } from './ChampArt';
import type { DraftAnalysis, DraftBoardDetail, Recommendation, TurnTimelineItem } from '../types';

interface Props {
  presetDetail: DraftBoardDetail;
  analysis: DraftAnalysis;
  selectedChamp: string;
  onSelectChamp: (champ: string) => void;
  onLockDecision: (champ: string) => void;
  onOpenComparePaths: () => void;
  onSimulateReply: (champ: string) => Promise<void>;
  simulatingReply: boolean;
  blueFirstPick: boolean;
  onToggleFirstSelection?: () => void;
  backendMode: 'live' | 'demo';
  /** The board was typed in by the user rather than replayed from a recorded match. */
  isCustom?: boolean;
}

const ROLES = ['TOP', 'JGL', 'MID', 'BOT', 'SUP'] as const;

function parseChampRole(raw: string): { champion: string; role: string } {
  const match = raw.match(/^(.+?)\s*\(([^)]+)\)\s*$/);
  if (match) {
    return { champion: match[1].trim(), role: match[2].trim() };
  }
  return { champion: raw.trim(), role: '' };
}

function formatShortDate(isoDate: string): string {
  const parts = isoDate.split('-').map(Number);
  if (parts.length !== 3 || parts.some(Number.isNaN)) return isoDate;
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const [y, m, d] = parts;
  return `${d} ${months[(m - 1) % 12] ?? ''} ${y}`;
}

function formatEventMeta(title: string, date: string): string {
  const rawPrefix = title.split('—')[0]?.trim() || title;
  // Insert a crisp middle dot between league and stage if present (e.g. "LTA North Split 2 Finals")
  const formattedPrefix = rawPrefix.replace(/^(LTA North|LCK|LEC|MSI|Worlds)\s+/i, '$1 · ');
  return `${formattedPrefix} · ${formatShortDate(date)}`;
}

function joinNames(names: string[]): string {
  return names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
}

function shortTeamName(name: string): string {
  return name.replace(/\s+(Kia|Esports|Alienware|Gaming)$/i, '').trim() || name;
}

function buildFallbackTimeline(presetDetail: DraftBoardDetail, analysis: DraftAnalysis): TurnTimelineItem[] {
  const myAbbr = presetDetail.my_team.abbr || shortTeamName(presetDetail.my_team.name).slice(0, 3).toUpperCase();
  const oppAbbr = presetDetail.opp_team.abbr || shortTeamName(presetDetail.opp_team.name).slice(0, 3).toUpperCase();
  const oppFirst = Object.values(presetDetail.opp_picks_map)[0] ?? null;
  const myFirst = Object.values(presetDetail.my_picks_map)[0] ?? null;
  const myPrefix = presetDetail.my_team.side === 'blue' ? 'B' : 'R';
  const oppPrefix = presetDetail.opp_team.side === 'blue' ? 'B' : 'R';
  return [
    {
      seq: Math.max(1, analysis.seq - 2),
      slot_label: `${oppPrefix}1`,
      team_abbr: oppAbbr,
      header: `${oppAbbr} / ${oppPrefix}1`,
      detail: oppFirst ?? 'Locked',
      champion: oppFirst,
      status: 'done',
      is_my_turn: false,
    },
    {
      seq: Math.max(2, analysis.seq - 1),
      slot_label: `${myPrefix}1`,
      team_abbr: myAbbr,
      header: `${myAbbr} / ${myPrefix}1`,
      detail: myFirst ?? 'Locked',
      champion: myFirst,
      status: 'done',
      is_my_turn: true,
    },
    {
      seq: analysis.seq,
      slot_label: `${myPrefix}2`,
      team_abbr: myAbbr,
      header: `${myAbbr} / ${myPrefix}2`,
      detail: 'PREVIEW',
      champion: null,
      status: 'active',
      is_my_turn: true,
    },
    {
      seq: analysis.seq + 1,
      seq_end: analysis.seq + Math.max(1, analysis.intervening_opp_picks),
      slot_label: analysis.intervening_opp_picks >= 2 ? `${oppPrefix}2 + ${oppPrefix}3` : `${oppPrefix}2`,
      team_abbr: oppAbbr,
      header: `${oppAbbr} / ${analysis.intervening_opp_picks >= 2 ? `${oppPrefix}2 + ${oppPrefix}3` : `${oppPrefix}2`}`,
      detail: analysis.intervening_opp_picks >= 2 ? 'Two picks' : 'Opponent pick',
      champion: null,
      status: 'opp',
      is_my_turn: false,
    },
    {
      seq: analysis.seq + Math.max(2, analysis.intervening_opp_picks + 1),
      slot_label: `${myPrefix}3`,
      team_abbr: myAbbr,
      header: `${myAbbr} / ${myPrefix}3`,
      detail: 'Next turn',
      champion: null,
      status: 'next',
      is_my_turn: true,
    },
  ];
}

export const CommandRoom: React.FC<Props> = ({
  presetDetail,
  analysis,
  selectedChamp,
  onSelectChamp,
  onLockDecision,
  onOpenComparePaths,
  onSimulateReply,
  simulatingReply,
  blueFirstPick,
  backendMode,
  isCustom = false,
}) => {
  const [showAllCandidates, setShowAllCandidates] = useState(false);
  const [timerRunning, setTimerRunning] = useState(false);
  const [secondsLeft, setSecondsLeft] = useState(30);
  const [demoReplyHint, setDemoReplyHint] = useState<string | null>(null);

  // Reset stage timer and expanded toggle when switching scenarios
  useEffect(() => {
    setTimerRunning(false);
    setSecondsLeft(30);
    setShowAllCandidates(false);
    setDemoReplyHint(null);
  }, [presetDetail.preset.id]);

  // Clear local demo hint when switching previewed champion
  useEffect(() => {
    setDemoReplyHint(null);
  }, [selectedChamp]);

  useEffect(() => {
    if (!timerRunning) return;
    if (secondsLeft <= 0) {
      setTimerRunning(false);
      return;
    }
    const id = window.setInterval(() => {
      setSecondsLeft((prev) => Math.max(0, prev - 1));
    }, 1000);
    return () => window.clearInterval(id);
  }, [timerRunning, secondsLeft]);

  const topRec: Recommendation | undefined = analysis.recommendations[0];
  const activeChamp = selectedChamp || topRec?.champion || '';
  const selectedRec: Recommendation | undefined = useMemo(
    () => analysis.recommendations.find((r) => r.champion === activeChamp) ?? topRec,
    [analysis.recommendations, activeChamp, topRec],
  );

  const survivalBasis = analysis.survival_basis ?? 'model';
  const isLastPick = survivalBasis === 'last_pick';
  const isTopPick = Boolean(selectedRec && topRec && selectedRec.champion === topRec.champion);

  // Candidates the model cannot separate from the leader; empty when one pick clearly leads
  const similarChamps = useMemo(
    () => (analysis.close_call?.is_close ? analysis.close_call.champions : []),
    [analysis.close_call],
  );
  const isCloseCall = similarChamps.length > 1;
  const isSelectedSimilar = isCloseCall && Boolean(selectedRec?.is_close_call);

  const myDisplayName = shortTeamName(presetDetail.my_team.name);
  const oppDisplayName = shortTeamName(presetDetail.opp_team.name);
  const mySide = presetDetail.my_team.side.toUpperCase();
  const oppSide = presetDetail.opp_team.side.toUpperCase();

  // Single-source-of-truth revisit option
  const revisit = analysis.revisit_info ?? null;

  // Determine currently saved compare pair and whether selectedChamp matches it (Bug 03 fix)
  const firstBranch = analysis.response_branches[0];
  const savedBranchA = firstBranch ? parseChampRole(firstBranch.branch_a_pick).champion : '';
  const savedBranchB = firstBranch ? parseChampRole(firstBranch.branch_b_pick).champion : '';
  const isSyncedWithCompare = Boolean(
    firstBranch && activeChamp && activeChamp.toLowerCase() === savedBranchA.toLowerCase(),
  );

  // Determine whether the currently previewed champion has a freshly computed / saved opponent reply
  const computedFocus = (savedBranchA || analysis.focus_candidate || topRec?.champion || '').trim();
  const hasSavedReply =
    Boolean(activeChamp) &&
    activeChamp.toLowerCase() === computedFocus.toLowerCase() &&
    analysis.response_branches.length > 0;

  const primaryReplyBranch = hasSavedReply ? analysis.response_branches[0] : undefined;
  const replyChamps = useMemo(
    () => (primaryReplyBranch ? primaryReplyBranch.opp_response.map(parseChampRole) : []),
    [primaryReplyBranch],
  );
  const replyChampSet = useMemo(
    () => new Set(replyChamps.map((rc) => rc.champion.trim().toLowerCase())),
    [replyChamps],
  );

  // Next Cloud9 option shown on the right of the saved reply strip (Bug 01 fix: never show an opp-picked champ)
  const nextMyOption = useMemo(() => {
    const isBlockedByBranch = (champName: string) => {
      const lower = champName.trim().toLowerCase();
      return !lower || lower === activeChamp.toLowerCase() || replyChampSet.has(lower);
    };

    const branchOpt = primaryReplyBranch?.next_my_option;
    if (branchOpt && !isBlockedByBranch(branchOpt.champion)) {
      return {
        champion: branchOpt.champion,
        role: branchOpt.role,
        pSurvive: branchOpt.p_survive,
        reason: branchOpt.reason,
      };
    }

    if (revisit && !isBlockedByBranch(revisit.champion)) {
      return {
        champion: revisit.champion,
        role: revisit.role,
        pSurvive: revisit.p_survive,
        reason: undefined,
      };
    }

    const alt = analysis.recommendations.find((r) => !isBlockedByBranch(r.champion));
    if (alt) {
      return {
        champion: alt.champion,
        role: alt.role,
        pSurvive: alt.p_survive,
        reason: undefined,
      };
    }

    return null;
  }, [primaryReplyBranch, replyChampSet, revisit, analysis.recommendations, activeChamp]);

  // 3-Second Laptop Hero KPI targets (Bug 10 fix)
  const heroMetricTarget = selectedRec ?? topRec;
  const heroRevisitKpi = useMemo(() => {
    if (revisit && revisit.champion.toLowerCase() !== activeChamp.toLowerCase()) {
      return { champion: revisit.champion, pSurvive: revisit.p_survive };
    }
    const nextOpen = analysis.recommendations.find(
      (r) => r.champion.toLowerCase() !== activeChamp.toLowerCase(),
    );
    if (nextOpen) {
      return { champion: nextOpen.champion, pSurvive: nextOpen.p_survive };
    }
    return heroMetricTarget
      ? { champion: heroMetricTarget.champion, pSurvive: heroMetricTarget.p_survive }
      : null;
  }, [revisit, analysis.recommendations, activeChamp, heroMetricTarget]);

  const recordedBlueFirstPick = presetDetail.blue_has_first_pick ?? blueFirstPick;

  // Hero dynamic coach copy (strictly zero spoilers + single-source-of-truth revisit survival)
  const heroSubtitle = useMemo(() => {
    if (!selectedRec || !topRec) {
      return presetDetail.preset.practice_prompt || 'Select a candidate to inspect its draft impact.';
    }
    const oppPicksCount = analysis.intervening_opp_picks;
    const oppTurnPhrase =
      oppPicksCount === 2 ? 'picks twice' : oppPicksCount === 1 ? 'picks once' : `picks ${oppPicksCount} times`;

    if (isSelectedSimilar) {
      const others = similarChamps.filter((c) => c !== selectedRec.champion);
      return `Too close to call: the model can't clearly separate ${selectedRec.champion} from ${others.length > 4 ? `${others.length} other picks` : joinNames(others)}. Choose on comfort and game plan.`;
    }

    if (survivalBasis !== 'model' && topRec) {
      const why = isLastPick
        ? 'This is your last pick, so there is nothing to save for later.'
        : 'You pick again before the opponent does, so nothing is lost by waiting one turn.';
      return `${why} ${selectedRec.champion}: ${selectedRec.est_bo5_ev.toFixed(1)}% projected series win chance.`;
    }

    if (isTopPick) {
      if (revisit && revisit.champion.toLowerCase() !== topRec.champion.toLowerCase()) {
        if (topRec.p_lost > revisit.p_lost) {
          return `If you wait, ${oppDisplayName} is more likely to take ${topRec.champion} (${topRec.p_lost.toFixed(1)}%) than ${revisit.champion} (${revisit.p_lost.toFixed(1)}%). Take ${topRec.champion} first and revisit ${revisit.champion} (${revisit.p_survive.toFixed(1)}% open).`;
        }
        return `${oppDisplayName} ${oppTurnPhrase}. Take ${topRec.champion} first and revisit ${revisit.champion}, who has a ${revisit.p_survive.toFixed(1)}% chance to stay open.`;
      }
      return `${oppDisplayName} ${oppTurnPhrase} before your next turn. ${topRec.champion} carries a ${topRec.p_lost.toFixed(1)}% risk if delayed and leads projected series win chance at ${topRec.est_bo5_ev.toFixed(1)}%.`;
    }

    const evGap = topRec.est_bo5_ev - selectedRec.est_bo5_ev;
    if (evGap > 0.05) {
      return `Taking ${selectedRec.champion} leaves ${topRec.champion} open. The model puts this path ${evGap.toFixed(1)} points below the ${topRec.champion} pick.`;
    }
    return `Taking ${selectedRec.champion} leaves ${topRec.champion} open while holding ${selectedRec.est_bo5_ev.toFixed(1)}% projected series win chance.`;
  }, [selectedRec, topRec, isTopPick, isSelectedSimilar, similarChamps, survivalBasis, isLastPick, revisit, oppDisplayName, analysis.intervening_opp_picks, presetDetail.preset.practice_prompt]);

  const timelineItems = useMemo(() => {
    const raw = presetDetail.turn_timeline;
    return raw && raw.length > 0 ? raw : buildFallbackTimeline(presetDetail, analysis);
  }, [presetDetail, analysis]);

  const visibleCandidates = useMemo(() => {
    if (showAllCandidates) return analysis.recommendations;
    // Never hide part of a close call behind "Show all"
    const lead = analysis.recommendations.filter((r, i) => i < 3 || r.is_close_call);
    if (selectedRec && !lead.some((r) => r.champion === selectedRec.champion)) {
      return [...lead, selectedRec];
    }
    return lead;
  }, [analysis.recommendations, showAllCandidates, selectedRec]);

  const handleSimulateReplyClick = async () => {
    if (!activeChamp || simulatingReply) return;
    setDemoReplyHint(null);
    await onSimulateReply(activeChamp);
    if (backendMode === 'demo') {
      setDemoReplyHint(
        `Live CRN reply simulation runs on the local FastAPI engine (<15 ms). Demo snapshot holds precomputed replies for ${computedFocus}.`,
      );
    }
  };

  const handleTimerClick = () => {
    if (secondsLeft <= 0) {
      setSecondsLeft(30);
      setTimerRunning(true);
    } else {
      setTimerRunning((prev) => !prev);
    }
  };

  const formatTimelineHeader = (item: TurnTimelineItem) =>
    item.header.replace(/\//g, ' / ').replace(/\+/g, ' + ').replace(/\s+/g, ' ').trim();

  return (
    <div className="space-y-4">
      {/* 1. TOP CONTEXT & TIMER BAR */}
      <div className="bg-[#131A26] border border-[#243044] rounded-xl px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
          <div className="flex items-center gap-2 text-sm font-bold text-white tabular-nums">
            <span>{myDisplayName}</span>
            <span className="px-2 py-0.5 rounded bg-[#0B0F17] border border-[#243044] text-[#00AEEF] font-black">
              {presetDetail.preset.c9_wins} - {presetDetail.preset.opp_wins}
            </span>
            <span>{oppDisplayName}</span>
          </div>
          <span className="text-[11px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-[#00AEEF]/12 text-[#00AEEF] border border-[#00AEEF]/35">
            GAME {presetDetail.preset.game_number}
          </span>
          <span className="text-xs text-slate-400">
            {isCustom
              ? presetDetail.preset.title
              : formatEventMeta(presetDetail.preset.title, presetDetail.preset.date)}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 text-xs font-medium text-amber-300 bg-[#0B0F17] border border-[#243044] rounded-lg px-2.5 py-1.5 tabular-nums">
            <Lock className="w-3.5 h-3.5 text-amber-400" />
            {presetDetail.locked_prior.length} locked
          </span>

          <span className="text-xs font-semibold text-slate-200 bg-[#0B0F17] border border-[#243044] rounded-lg px-2.5 py-1.5 tabular-nums">
            TURN {String(analysis.seq).padStart(2, '0')} / 20
          </span>

          {/* Read-only 2026 First Selection pill in Recorded Time-Machine Replay (Bug 05 fix) */}
          <div
            title={
              isCustom
                ? 'Set in your draft setup.'
                : 'Locked to recorded match order in Time-Machine replay. Live custom drafts decouple Side and First Pick.'
            }
            className="inline-flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-lg bg-[#0B0F17] border border-[#243044] text-slate-300 select-none cursor-help"
          >
            <Lock className="w-3 h-3 text-slate-400 shrink-0" />
            <span className="text-slate-400 hidden sm:inline">2026 First Selection:</span>
            <span className="text-slate-400 sm:hidden">1st Sel.:</span>
            <span
              className={`font-bold ${
                recordedBlueFirstPick ? 'text-[#00AEEF]' : 'text-[#EF4444]'
              }`}
            >
              {recordedBlueFirstPick ? 'BLUE' : 'RED'} = 1st Pick
            </span>
            <span className="text-[10px] font-medium text-slate-500">({isCustom ? 'Your setup' : 'Recorded'})</span>
          </div>

          {/* Live clickable 00:30 countdown timer */}
          <div className="inline-flex items-center rounded-lg bg-[#0B0F17] border border-[#243044] overflow-hidden">
            <button
              type="button"
              onClick={handleTimerClick}
              title={timerRunning ? 'Pause 30s stage clock' : 'Start 30s stage clock'}
              className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-mono font-bold tabular-nums transition cursor-pointer ${
                secondsLeft <= 10
                  ? 'text-[#EF4444]'
                  : timerRunning
                    ? 'text-[#00AEEF]'
                    : 'text-slate-100 hover:text-[#00AEEF]'
              }`}
            >
              <Clock className={`w-3.5 h-3.5 ${secondsLeft <= 10 && timerRunning ? 'animate-pulse' : ''}`} />
              <span>00:{String(secondsLeft).padStart(2, '0')}</span>
            </button>
            {(secondsLeft < 30 || timerRunning) && (
              <button
                type="button"
                onClick={() => {
                  setTimerRunning(false);
                  setSecondsLeft(30);
                }}
                title="Reset 30s timer"
                className="px-2 py-1.5 border-l border-[#243044] text-slate-400 hover:text-white hover:bg-[#1B2434] transition cursor-pointer"
              >
                <RotateCcw className="w-3 h-3" />
              </button>
            )}
          </div>
        </div>
      </div>

      {/* 2. 5-STEP HORIZONTAL TURN TIMELINE */}
      <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
        {timelineItems.slice(0, 5).map((item) => {
          const status = String(item.status);
          const isActive = status === 'active' || status === 'current';
          const isDone = status === 'done' || status === 'completed';
          const isOpp = status === 'opp' || status === 'upcoming_opp';
          const headerText = formatTimelineHeader(item);

          return (
            <div
              key={`${item.seq}-${item.slot_label}`}
              className={`rounded-xl px-3.5 py-2.5 border transition ${
                isActive
                  ? 'bg-[#00AEEF]/10 border-[#00AEEF] shadow-[0_0_22px_rgba(0,174,239,0.16)]'
                  : isDone
                    ? 'bg-[#131A26] border-[#243044]'
                    : isOpp
                      ? 'bg-[#131A26]/85 border-amber-500/30'
                      : 'bg-[#131A26]/65 border-[#243044]/80 border-dashed'
              }`}
            >
              <div className="flex items-center justify-between gap-1">
                <span
                  className={`text-[10px] font-bold uppercase tracking-wider truncate ${
                    isActive
                      ? 'text-[#00AEEF]'
                      : isOpp
                        ? 'text-amber-300'
                        : 'text-slate-400'
                  }`}
                >
                  {isActive ? `${headerText} · PREVIEW` : headerText}
                </span>
                {isDone && <CheckCircle2 className="w-3 h-3 text-[#10B981] shrink-0" />}
              </div>

              <div className="mt-1.5 flex items-center gap-2 min-h-[24px]">
                {isActive && activeChamp ? (
                  <>
                    <ChampPortrait name={activeChamp} size="xs" className="border-[#00AEEF]/70" />
                    <span className="text-sm font-bold text-white truncate">{activeChamp}</span>
                  </>
                ) : isDone && item.champion ? (
                  <>
                    <ChampPortrait name={item.champion} size="xs" />
                    <span className="text-sm font-semibold text-slate-200 truncate">{item.champion}</span>
                  </>
                ) : (
                  <span className={`text-xs font-medium truncate ${isOpp ? 'text-amber-200/90' : 'text-slate-400'}`}>
                    {item.detail}
                  </span>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* 3. MAIN 3-COLUMN ARENA */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4 items-stretch">
        {/* LEFT COLUMN: CLOUD9 (3 cols) */}
        <section className="xl:col-span-3 bg-[#131A26] border border-[#243044] rounded-2xl p-4 flex flex-col justify-between gap-4">
          <div className="space-y-3">
            <div className="flex items-center justify-between pb-3 border-b border-[#243044]">
              <div>
                <h2 className="text-base font-bold text-white leading-tight">{myDisplayName}</h2>
                <p className="text-[11px] text-slate-400 mt-0.5">Your draft board</p>
              </div>
              <span
                className={`text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded border ${
                  mySide === 'BLUE'
                    ? 'bg-[#00AEEF]/12 text-[#00AEEF] border-[#00AEEF]/40'
                    : 'bg-[#EF4444]/12 text-[#EF4444] border-[#EF4444]/35'
                }`}
              >
                {mySide}
              </span>
            </div>

            <div className="space-y-2">
              {ROLES.map((role) => {
                const lockedChamp = presetDetail.my_picks_map[role];
                const playerName = presetDetail.my_team.roster_names[role] ?? '';
                const isPreviewSlot = !lockedChamp && selectedRec?.role === role;

                return (
                  <div
                    key={role}
                    className={`rounded-xl px-3 py-2.5 border transition ${
                      lockedChamp
                        ? 'bg-[#0B0F17] border-[#243044]'
                        : isPreviewSlot
                          ? 'bg-[#00AEEF]/12 border-[#00AEEF] shadow-[0_0_20px_rgba(0,174,239,0.2)]'
                          : 'bg-[#0B0F17]/55 border-[#243044]/75 border-dashed'
                    }`}
                  >
                    <div className="flex items-center gap-2.5">
                      {lockedChamp ? (
                        <ChampPortrait name={lockedChamp} size="sm" />
                      ) : isPreviewSlot && selectedRec ? (
                        <ChampPortrait
                          name={selectedRec.champion}
                          size="sm"
                          className="border-[#00AEEF] ring-[#00AEEF]/30"
                        />
                      ) : (
                        <div className="h-8 w-8 rounded-md border border-dashed border-[#243044] bg-[#131A26]/80 flex items-center justify-center text-[10px] font-bold text-slate-500 shrink-0">
                          {role}
                        </div>
                      )}

                      <div className="min-w-0 flex-1">
                        <div className="flex items-center justify-between gap-1.5">
                          <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400 truncate">
                            {role} · {playerName}
                          </span>
                          {lockedChamp ? (
                            <CheckCircle2 className="w-3.5 h-3.5 text-[#10B981] shrink-0" />
                          ) : isPreviewSlot ? (
                            <span className="inline-flex items-center gap-1 text-[10px] font-bold text-[#00AEEF] shrink-0">
                              <Eye className="w-3 h-3" /> PREVIEW
                            </span>
                          ) : null}
                        </div>
                        <div className="mt-0.5 truncate">
                          {lockedChamp ? (
                            <span className="text-sm font-bold text-slate-100">{lockedChamp}</span>
                          ) : isPreviewSlot && selectedRec ? (
                            <span className="text-sm font-bold text-[#00AEEF]">{selectedRec.champion}</span>
                          ) : (
                            <span className="text-xs text-slate-500">Open slot</span>
                          )}
                        </div>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Bans Row */}
          <div className="pt-3 border-t border-[#243044]">
            <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500 mb-2">
              BANS
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {presetDetail.bans_my.map((banChamp) => (
                <div
                  key={banChamp}
                  className="inline-flex items-center gap-1.5 pr-2 rounded-md bg-[#0B0F17] border border-[#243044]"
                  title={`Banned: ${banChamp}`}
                >
                  <ChampPortrait name={banChamp} size="xs" dimmed />
                  <span className="text-[11px] text-slate-400 line-through decoration-slate-500/70">
                    {banChamp}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* CENTER COLUMN: HERO DECISION CARD (6 cols) */}
        <section className="xl:col-span-6 bg-[#131A26] border border-[#243044] rounded-2xl overflow-hidden flex flex-col justify-between">
          <div>
            {/* Upper Splash Banner with High-Contrast 3-Second Laptop KPI Strip (Bug 10 fix) */}
            <div className="relative min-h-[208px] px-5 sm:px-6 py-5 border-b border-[#243044] flex flex-col justify-between overflow-hidden bg-[#0B0F17]">
              <ChampSplashBg
                name={activeChamp}
                overlayClassName="from-[#070B12] via-[#0B0F17]/82 to-[#0B0F17]/40"
              />

              <div>
                <div className="relative z-10 flex flex-wrap items-center gap-2">
                  {isSelectedSimilar ? (
                    <span className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider px-2.5 py-1 rounded-full bg-slate-950/80 text-violet-300 border border-violet-400/50 backdrop-blur-sm">
                      <Equal className="w-3 h-3" />
                      {similarChamps.length} SIMILAR PICKS · {selectedRec?.role ?? ''}
                    </span>
                  ) : isTopPick ? (
                    <span className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider px-2.5 py-1 rounded-full bg-slate-950/80 text-sky-300 border border-[#00AEEF]/50 backdrop-blur-sm">
                      <Sparkles className="w-3 h-3" />
                      RECOMMENDED · {selectedRec?.role ?? ''}
                    </span>
                  ) : (
                    <>
                      <span className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider px-2.5 py-1 rounded-full bg-slate-950/80 text-sky-300 border border-[#00AEEF]/45 backdrop-blur-sm">
                        <Eye className="w-3 h-3" />
                        PREVIEW · {selectedRec?.role ?? ''}
                      </span>
                      {topRec && (
                        <span className="text-[11px] font-bold uppercase tracking-wider px-2.5 py-1 rounded-full bg-slate-950/80 text-amber-300 border border-amber-500/40 backdrop-blur-sm">
                          {isCloseCall
                            ? `${similarChamps.length} similar picks lead`
                            : `${topRec.champion.toUpperCase()} LEADS`}
                        </span>
                      )}
                    </>
                  )}
                </div>

                <div className="relative z-10 mt-3">
                  <h1 className="text-2xl sm:text-3xl font-black tracking-tight text-white drop-shadow-[0_2px_8px_rgba(0,0,0,0.85)]">
                    {isSelectedSimilar ? 'CONSIDER' : isTopPick ? 'SECURE' : 'PREVIEW'} {activeChamp.toUpperCase()}
                  </h1>
                  <p className="mt-1.5 text-sm text-slate-100/95 leading-relaxed max-w-xl drop-shadow-[0_1px_6px_rgba(0,0,0,0.9)]">
                    {heroSubtitle}
                  </p>
                </div>
              </div>

              {/* Crisp Dark-Backed 3-Column KPI Strip */}
              {heroMetricTarget && (
                <div className="relative z-10 mt-4 grid grid-cols-3 gap-2.5 rounded-xl bg-slate-950/88 backdrop-blur-md border border-slate-700/70 px-3.5 py-2.5">
                  <div className="min-w-0">
                    <div className="text-lg sm:text-xl font-black text-emerald-300 tabular-nums leading-tight">
                      {heroRevisitKpi && !isLastPick ? `${heroRevisitKpi.pSurvive.toFixed(1)}%` : '—'}
                    </div>
                    <div className="mt-0.5 text-[11px] font-semibold text-slate-100 truncate">
                      {isLastPick
                        ? 'No later pick'
                        : heroRevisitKpi
                          ? `${heroRevisitKpi.champion} stays open`
                          : 'Revisit target'}
                    </div>
                  </div>

                  <div className="min-w-0 border-l border-slate-700/70 pl-3">
                    <div className="text-lg sm:text-xl font-black text-amber-300 tabular-nums leading-tight">
                      {isLastPick ? '—' : `${heroMetricTarget.p_lost.toFixed(1)}%`}
                    </div>
                    <div className="mt-0.5 text-[11px] font-semibold text-slate-100 truncate">
                      Risk of losing {heroMetricTarget.champion}
                    </div>
                  </div>

                  <div className="min-w-0 border-l border-slate-700/70 pl-3">
                    <div className="text-lg sm:text-xl font-black text-sky-300 tabular-nums leading-tight">
                      {isLastPick
                        ? '—'
                        : heroMetricTarget.loss_if_lost_ev > 0
                        ? `-${heroMetricTarget.loss_if_lost_ev.toFixed(1)} pp`
                        : '0.0 pp'}
                    </div>
                    <div className="mt-0.5 text-[11px] font-semibold text-slate-100 truncate">
                      Series win cost if lost
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* Priority Picks Table */}
            <div className="p-5">
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300">
                  Priority picks
                </h3>
                {analysis.recommendations.length > 3 && (
                  <button
                    type="button"
                    onClick={() => setShowAllCandidates((v) => !v)}
                    className="text-xs font-medium text-slate-400 hover:text-[#00AEEF] transition cursor-pointer"
                  >
                    {showAllCandidates
                      ? 'Show fewer'
                      : `Show all (${analysis.recommendations.length})`}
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
                    {visibleCandidates.map((rec) => {
                      const isRowTop = topRec?.champion === rec.champion;
                      const isSelected = activeChamp === rec.champion;

                      return (
                        <tr
                          key={`${rec.champion}-${rec.role}`}
                          onClick={() => onSelectChamp(rec.champion)}
                          className={`cursor-pointer transition ${
                            isSelected
                              ? 'bg-[#00AEEF]/12'
                              : 'hover:bg-[#1A2436]/80'
                          }`}
                        >
                          <td className="py-3 pr-3">
                            <div className="flex items-center gap-3">
                              <div
                                className={`w-1 h-8 rounded-full transition ${
                                  isSelected ? 'bg-[#00AEEF]' : 'bg-transparent'
                                }`}
                              />
                              <ChampPortrait
                                name={rec.champion}
                                size="sm"
                                className={isSelected ? 'border-[#00AEEF]' : ''}
                              />
                              <div className="min-w-0">
                                <div className="flex items-center gap-2">
                                  <span className="text-sm font-bold text-white truncate">
                                    {rec.champion}
                                  </span>
                                  {rec.is_close_call && (
                                    <span className="text-[10px] font-bold uppercase tracking-wider px-1.5 py-0.5 rounded bg-violet-500/15 text-violet-300 border border-violet-400/35">
                                      SIMILAR
                                    </span>
                                  )}
                                  {isRowTop && !isCloseCall && (
                                    <span className="text-[10px] font-bold uppercase tracking-wider px-1.5 py-0.5 rounded bg-[#00AEEF]/15 text-[#00AEEF] border border-[#00AEEF]/35">
                                      TOP PICK
                                    </span>
                                  )}
                                </div>
                                <div className="text-[11px] text-slate-400">
                                  {rec.role} · {rec.my_player}
                                </div>
                              </div>
                            </div>
                          </td>

                          <td className="py-3 px-3 text-right tabular-nums">
                            <span
                              className={`text-sm font-semibold ${
                                rec.p_lost >= 12
                                  ? 'text-[#EF4444]'
                                  : rec.p_lost >= 8
                                    ? 'text-[#F59E0B]'
                                    : 'text-slate-200'
                              }`}
                            >
                              {isLastPick ? '—' : `${rec.p_lost.toFixed(1)}%`}
                            </span>
                          </td>

                          <td className="py-3 px-3 text-right tabular-nums">
                            <span className="text-sm font-medium text-slate-300">
                              {isLastPick
                                ? '—'
                                : rec.loss_if_lost_ev > 0
                                ? `-${rec.loss_if_lost_ev.toFixed(1)} pp`
                                : '0.0 pp'}
                            </span>
                          </td>

                          <td className="py-3 pl-3 text-right tabular-nums">
                            <span
                              className={`text-sm font-bold ${
                                isSelected || (isRowTop && !isCloseCall) ? 'text-[#00AEEF]' : 'text-slate-100'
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
              {isCloseCall && analysis.close_call && (
                <p className="mt-3 text-[11px] leading-relaxed text-slate-400">
                  Similar = not clearly more than {analysis.close_call.margin_pp.toFixed(1)} point behind the
                  leader on series win plus delay risk. Their order is not a recommendation.
                  {analysis.close_call.method === 'estimated_se' &&
                    ' Saved analysis: simulation error is estimated.'}
                </p>
              )}
            </div>
          </div>

          {/* Action Footer inside Hero Card (Bug 03 explicit champion sync) */}
          <div className="px-5 py-3.5 border-t border-[#243044] bg-[#0E1420] space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div
                className="inline-flex items-center gap-1.5 text-xs text-slate-400"
                title={analysis.disclaimer}
              >
                <Info className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                <span>Model estimates</span>
              </div>

              <div className="flex flex-wrap items-center gap-2.5">
                {(firstBranch || !isCustom) && <button
                  type="button"
                  onClick={onOpenComparePaths}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg text-xs font-semibold text-slate-200 bg-[#131A26] border border-[#243044] hover:border-[#00AEEF]/60 hover:text-white transition cursor-pointer"
                >
                  <GitBranch className="w-3.5 h-3.5 text-[#00AEEF]" />
                  <span>
                    {firstBranch
                      ? isSyncedWithCompare
                        ? `Compare ${savedBranchA} vs ${savedBranchB}`
                        : `Compare saved: ${savedBranchA} vs ${savedBranchB}`
                      : 'Compare paths'}
                  </span>
                </button>}

                <button
                  type="button"
                  onClick={() => activeChamp && onLockDecision(activeChamp)}
                  disabled={!activeChamp}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs font-bold bg-[#00AEEF] hover:bg-[#1FC0FF] text-[#0B0F17] shadow-[0_0_20px_rgba(0,174,239,0.28)] transition cursor-pointer disabled:opacity-50"
                >
                  <span>Lock {activeChamp}</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            {firstBranch && !isSyncedWithCompare && !isCustom && (
              <div className="flex items-center gap-1.5 text-[11px] text-amber-300/90 pt-1 border-t border-[#243044]/60">
                <Info className="w-3.5 h-3.5 shrink-0 text-amber-400" />
                <span>
                  Live custom reply for <strong className="font-semibold text-amber-200">{activeChamp}</strong> requires clicking{' '}
                  <strong className="font-semibold text-amber-200">Simulate reply</strong> (Local Mode).
                </span>
              </div>
            )}
          </div>
        </section>

        {/* RIGHT COLUMN: OPPONENT (3 cols) */}
        <section className="xl:col-span-3 bg-[#131A26] border border-[#243044] rounded-2xl p-4 flex flex-col justify-between gap-4">
          <div className="space-y-3">
            <div className="flex items-center justify-between pb-3 border-b border-[#243044]">
              <div>
                <h2 className="text-base font-bold text-white leading-tight">{oppDisplayName}</h2>
                <p className="text-[11px] text-slate-400 mt-0.5">Opponent board</p>
              </div>
              <span
                className={`text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded border ${
                  oppSide === 'BLUE'
                    ? 'bg-[#00AEEF]/12 text-[#00AEEF] border-[#00AEEF]/40'
                    : 'bg-[#EF4444]/12 text-[#EF4444] border-[#EF4444]/35'
                }`}
              >
                {oppSide}
              </span>
            </div>

            <div className="space-y-2">
              {ROLES.map((role) => {
                const lockedChamp = presetDetail.opp_picks_map[role];
                const playerName = presetDetail.opp_team.roster_names[role] ?? '';

                return (
                  <div
                    key={role}
                    className={`rounded-xl px-3 py-2.5 border ${
                      lockedChamp
                        ? 'bg-[#0B0F17] border-[#243044]'
                        : 'bg-[#0B0F17]/55 border-[#243044]/75 border-dashed'
                    }`}
                  >
                    <div className="flex items-center gap-2.5">
                      {lockedChamp ? (
                        <ChampPortrait name={lockedChamp} size="sm" />
                      ) : (
                        <div className="h-8 w-8 rounded-md border border-dashed border-[#243044] bg-[#131A26]/80 flex items-center justify-center text-[10px] font-bold text-slate-500 shrink-0">
                          {role}
                        </div>
                      )}

                      <div className="min-w-0 flex-1">
                        <div className="flex items-center justify-between gap-1.5">
                          <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400 truncate">
                            {role} · {playerName}
                          </span>
                          {lockedChamp && (
                            <CheckCircle2 className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                          )}
                        </div>
                        <div className="mt-0.5 truncate">
                          {lockedChamp ? (
                            <span className="text-sm font-bold text-slate-100">{lockedChamp}</span>
                          ) : (
                            <span className="text-xs text-slate-500">Open slot</span>
                          )}
                        </div>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Opponent Bans Row */}
          <div className="pt-3 border-t border-[#243044]">
            <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500 mb-2">
              BANS
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {presetDetail.bans_opp.map((banChamp) => (
                <div
                  key={banChamp}
                  className="inline-flex items-center gap-1.5 pr-2 rounded-md bg-[#0B0F17] border border-[#243044]"
                  title={`Banned: ${banChamp}`}
                >
                  <ChampPortrait name={banChamp} size="xs" dimmed />
                  <span className="text-[11px] text-slate-400 line-through decoration-slate-500/70">
                    {banChamp}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </section>
      </div>

      {/* 4. BOTTOM FULL-WIDTH OPPONENT-REPLY STRIP (Synchronized to activeChamp — Bug #1 fix) */}
      {/* A completed draft has no opponent reply left to show */}
      {!(isCustom && !firstBranch) && <div className="bg-[#131A26] border border-[#243044] rounded-xl px-5 py-3.5">
        {hasSavedReply ? (
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-wrap items-center gap-3">
              <div className="text-xs text-slate-300">
                If we take <strong className="text-white font-bold">{activeChamp}</strong>
              </div>
              <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-[#0B0F17] border border-[#243044] text-slate-300">
                ONE POSSIBLE REPLY
              </span>

              <div className="flex flex-wrap items-center gap-2">
                {replyChamps.map((rc, idx) => (
                  <React.Fragment key={`${rc.champion}-${idx}`}>
                    {idx > 0 && <span className="text-xs font-bold text-slate-500">+</span>}
                    <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-lg bg-[#0B0F17] border border-[#243044]">
                      <ChampPortrait name={rc.champion} size="xs" />
                      <span className="text-xs font-semibold text-slate-100">{rc.champion}</span>
                    </div>
                  </React.Fragment>
                ))}
              </div>
            </div>

            {nextMyOption ? (
              <div
                className="flex items-center gap-2.5 pl-3 border-l border-[#243044]"
                title={nextMyOption.reason}
              >
                <span className="text-xs text-slate-400">Next {myDisplayName} option</span>
                <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-lg bg-[#00AEEF]/10 border border-[#00AEEF]/35">
                  <ChampPortrait name={nextMyOption.champion} size="xs" />
                  <span className="text-xs font-bold text-white">{nextMyOption.champion}</span>
                  <span className="text-[11px] font-semibold text-[#00AEEF] tabular-nums">
                    {nextMyOption.pSurvive.toFixed(1)}%
                  </span>
                </div>
              </div>
            ) : (
              <div className="flex items-center gap-2 pl-3 border-l border-[#243044] text-xs text-slate-400">
                <span>No saved follow-up — simulate custom reply</span>
              </div>
            )}
          </div>
        ) : (
          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div className="flex flex-wrap items-center gap-3">
                <div className="text-xs text-slate-300">
                  If we take <strong className="text-white font-bold">{activeChamp}</strong>
                </div>
                <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-amber-500/12 border border-amber-500/35 text-[#F59E0B]">
                  {isCustom ? 'REPLY NOT SIMULATED' : 'NO SAVED REPLY'}
                </span>

                {topRec && (
                  <div className="inline-flex items-center gap-2 text-xs text-slate-300">
                    <ChampPortrait name={topRec.champion} size="xs" />
                    <span>
                      <strong className="text-white font-semibold">{topRec.champion}</strong> remains
                      available to {oppDisplayName}.
                    </span>
                  </div>
                )}
              </div>

              <button
                type="button"
                onClick={handleSimulateReplyClick}
                disabled={simulatingReply}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold bg-[#0B0F17] border border-[#00AEEF]/50 text-[#00AEEF] hover:bg-[#00AEEF]/12 transition cursor-pointer disabled:opacity-60"
              >
                {simulatingReply ? (
                  <>
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    <span>Simulating…</span>
                  </>
                ) : (
                  <>
                    <span>Simulate reply</span>
                    <Play className="w-3 h-3 fill-current" />
                  </>
                )}
              </button>
            </div>

            {demoReplyHint && (
              <div className="text-[11px] text-slate-400 flex items-center gap-1.5 pt-1 border-t border-[#243044]/70">
                <Info className="w-3.5 h-3.5 text-[#00AEEF] shrink-0" />
                <span>{demoReplyHint}</span>
              </div>
            )}
          </div>
        )}
      </div>}
    </div>
  );
};
