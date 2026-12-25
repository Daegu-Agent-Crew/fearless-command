import React, { useEffect, useMemo, useState } from 'react';
import {
  ChevronLeft,
  Eye,
  EyeOff,
  Info,
  RotateCcw,
} from 'lucide-react';
import type { PresetDetail, RiskItem } from '../types';
import { ChampPortrait, ChampSplashBg } from './ChampArt';

interface Props {
  presetDetail: PresetDetail;
  practicePick: string | null;
  hasDecided: boolean;
  onReplayFromTurn: () => void;
  onGoToDraft: () => void;
}

const formatDelayRisk = (v: number | null | undefined) =>
  typeof v === 'number' && Number.isFinite(v) ? `Delay risk ${v.toFixed(2)} pp` : 'Delay risk N/A';

const formatPct = (v: number | null | undefined) =>
  typeof v === 'number' && Number.isFinite(v) ? `${v.toFixed(1)}%` : 'N/A';

export const ReviewScreen: React.FC<Props> = ({
  presetDetail,
  practicePick,
  hasDecided,
  onReplayFromTurn,
  onGoToDraft,
}) => {
  const [revealAnyway, setRevealAnyway] = useState(false);

  useEffect(() => {
    setRevealAnyway(false);
  }, [presetDetail.preset.id]);

  const reviewSeq = presetDetail.review_sequence;
  const turns = reviewSeq?.turns ?? [];
  const decSeq = presetDetail.preset.decision_seq;

  const decisionSlotLabel = useMemo(() => {
    if (turns.length > 0 && turns[0].slot_label) return turns[0].slot_label;
    const tl = presetDetail.turn_timeline?.find((t) => t.seq === decSeq);
    return tl?.slot_label || 'R2';
  }, [turns, presetDetail.turn_timeline, decSeq]);

  const lastReviewedSeq =
    turns.length > 0 ? turns[turns.length - 1].seq : Math.min(20, decSeq + 3);

  const myAbbr = presetDetail.my_team.abbr || 'C9';
  const oppAbbr = presetDetail.opp_team.abbr || 'OPP';

  const war = reviewSeq?.what_was_at_risk;
  const modelTop = war?.model_top_pick ?? war?.recommended_pick ?? null;
  const actualPick = war?.actual_c9_pick ?? null;
  const closeCall = presetDetail.analysis.close_call_summary ?? null;
  const isTopCloseCall = Boolean(closeCall?.is_top_close_call);
  const tiedTopChamps = closeCall?.tied_top_champions ?? [];
  const otherTiedChamps = useMemo(() => {
    if (!isTopCloseCall || !modelTop) return [];
    return tiedTopChamps.filter((c) => c.toLowerCase() !== modelTop.champion.toLowerCase());
  }, [isTopCloseCall, modelTop, tiedTopChamps]);
  const modelMatchesRecorded = Boolean(
    modelTop &&
      actualPick &&
      modelTop.champion.toLowerCase() === actualPick.champion.toLowerCase() &&
      war?.model_matches_recorded !== false,
  );

  const chosen =
    practicePick ||
    modelTop?.champion ||
    presetDetail.analysis.recommendations[0]?.champion ||
    presetDetail.preset.recommended_pick ||
    'Corki';

  const turnsBySeq = useMemo(() => {
    const map = new Map<number, (typeof turns)[number]>();
    for (const t of turns) {
      map.set(t.seq, t);
    }
    return map;
  }, [turns]);

  interface RiskDisplayRow {
    item: RiskItem;
    badges: { label: string; className: string }[];
    subtitle: string;
  }

  const riskRows = useMemo<RiskDisplayRow[]>(() => {
    if (!war) return [];
    const items: RiskDisplayRow[] = [];
    const practiceLower = practicePick ? practicePick.trim().toLowerCase() : null;
    const matchedPractice = { done: false };

    if (modelTop && modelMatchesRecorded) {
      const isPractice = Boolean(practiceLower && modelTop.champion.toLowerCase() === practiceLower);
      if (isPractice) matchedPractice.done = true;
      const badges: { label: string; className: string }[] = isTopCloseCall
        ? [
            {
              label: 'MODEL TIED #1 (CLOSE CALL)',
              className: 'bg-amber-500/15 text-amber-200 border-amber-400/40',
            },
            {
              label: 'Recorded C9 Pick',
              className: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
            },
          ]
        : [
            {
              label: 'Model #1 & Recorded C9 Pick',
              className: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
            },
          ];
      if (isPractice) {
        badges.push({
          label: 'Your Practice Pick',
          className: 'bg-[#00AEEF]/18 text-[#00AEEF] border-[#00AEEF]/40',
        });
      }
      const tiedPrefix =
        isTopCloseCall && otherTiedChamps.length > 0
          ? `Tied #1 with ${otherTiedChamps.join(', ')}`
          : 'Model Rank #1';
      items.push({
        item: modelTop,
        badges,
        subtitle: `${tiedPrefix} · ${formatPct(modelTop.p_survive)} chance to stay open · ${formatDelayRisk(modelTop.delay_risk_ev)}`,
      });
    } else {
      if (modelTop) {
        const isPractice = Boolean(practiceLower && modelTop.champion.toLowerCase() === practiceLower);
        if (isPractice) matchedPractice.done = true;
        const badges: { label: string; className: string }[] = [
          isTopCloseCall
            ? {
                label: 'MODEL TIED #1 (CLOSE CALL)',
                className: 'bg-amber-500/15 text-amber-200 border-amber-400/40',
              }
            : {
                label: 'Model #1 Top Pick',
                className: 'bg-[#00AEEF]/15 text-sky-300 border-[#00AEEF]/40',
              },
        ];
        if (isPractice) {
          badges.push({
            label: 'Your Practice Pick',
            className: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
          });
        }
        const tiedPrefix =
          isTopCloseCall && otherTiedChamps.length > 0
            ? `Tied #1 with ${otherTiedChamps.join(', ')}`
            : 'Rank #1';
        items.push({
          item: modelTop,
          badges,
          subtitle: `${tiedPrefix} · ${formatPct(modelTop.p_survive)} survival · ${formatDelayRisk(modelTop.delay_risk_ev)}`,
        });
      }

      if (actualPick) {
        const isPractice = Boolean(practiceLower && actualPick.champion.toLowerCase() === practiceLower);
        if (isPractice) matchedPractice.done = true;
        const isActualInTiedTop =
          isTopCloseCall &&
          tiedTopChamps.some((c) => c.toLowerCase() === actualPick.champion.toLowerCase());
        const rankLabel = isActualInTiedTop
          ? 'Tied #1 (Close Call)'
          : actualPick.model_rank != null
            ? `Model Rank #${actualPick.model_rank}`
            : 'Outside top candidates';
        const badges: { label: string; className: string }[] = [
          {
            label: 'Recorded C9 Pick',
            className: 'bg-amber-500/15 text-amber-300 border-amber-500/35',
          },
          {
            label: rankLabel,
            className: isActualInTiedTop
              ? 'bg-amber-500/15 text-amber-200 border-amber-400/40'
              : 'bg-[#131A26] text-slate-300 border-[#243044]',
          },
        ];
        if (isPractice) {
          badges.push({
            label: 'Your Practice Pick',
            className: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
          });
        }
        items.push({
          item: actualPick,
          badges,
          subtitle: `${rankLabel} · ${formatPct(actualPick.p_survive)} survival · ${formatDelayRisk(actualPick.delay_risk_ev)}`,
        });
      }
    }

    if (practicePick && !matchedPractice.done) {
      const recIndex = presetDetail.analysis.recommendations.findIndex(
        (r) => r.champion.toLowerCase() === practiceLower,
      );
      const rec = recIndex >= 0 ? presetDetail.analysis.recommendations[recIndex] : undefined;
      const practiceItem: RiskItem = rec
        ? {
            champion: rec.champion,
            role: rec.role,
            p_survive: rec.p_survive,
            p_lost: rec.p_lost,
            urgency: rec.urgency,
            delay_risk_ev: rec.delay_risk_ev,
            loss_if_lost_ev: rec.loss_if_lost_ev,
            est_bo5_ev: rec.est_bo5_ev,
            est_game_wr: rec.est_game_wr,
            model_rank: recIndex + 1,
          }
        : {
            champion: practicePick,
            role: 'FLEX',
            p_survive: 0,
            p_lost: 0,
            urgency: 'DELAYABLE',
            delay_risk_ev: null,
            loss_if_lost_ev: null,
            est_bo5_ev: null,
            est_game_wr: null,
            model_rank: null,
          };
      const isPracticeTiedTop =
        isTopCloseCall &&
        tiedTopChamps.some((c) => c.toLowerCase() === practiceItem.champion.toLowerCase());
      const rankLabel = isPracticeTiedTop
        ? 'MODEL TIED #1 (CLOSE CALL)'
        : practiceItem.model_rank != null
          ? `Model Rank #${practiceItem.model_rank}`
          : 'Custom practice pick';
      items.push({
        item: practiceItem,
        badges: [
          {
            label: 'Your Practice Pick',
            className: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
          },
          {
            label: rankLabel,
            className: isPracticeTiedTop
              ? 'bg-amber-500/15 text-amber-200 border-amber-400/40'
              : 'bg-[#131A26] text-slate-300 border-[#243044]',
          },
        ],
        subtitle: rec
          ? `${isPracticeTiedTop ? `Tied #1 (${tiedTopChamps.join(' / ')})` : rankLabel} · ${formatPct(rec.p_survive)} survival · ${formatDelayRisk(rec.delay_risk_ev)}`
          : `Unobserved counterfactual practice choice · ${formatDelayRisk(practiceItem.delay_risk_ev)}`,
      });
    }

    return items;
  }, [
    war,
    modelTop,
    actualPick,
    modelMatchesRecorded,
    practicePick,
    presetDetail.analysis.recommendations,
    isTopCloseCall,
    otherTiedChamps,
    tiedTopChamps,
  ]);

  const getActualOutcome = (champ: string) => {
    const matchedTurn = turns.find(
      (t) => t.champion.toLowerCase() === champ.toLowerCase()
    );
    if (!matchedTurn) {
      return {
        label: 'STAYED OPEN',
        className:
          'border-[#243044] bg-[#1B2434] text-slate-300',
      };
    }
    if (matchedTurn.is_my_team) {
      return {
        label: `PICKED BY ${myAbbr}`,
        className:
          'border-[#00AEEF]/40 bg-[#00AEEF]/15 text-[#00AEEF]',
      };
    }
    return {
      label: `TAKEN BY ${oppAbbr}`,
      className:
        'border-[#F59E0B]/40 bg-[#F59E0B]/15 text-[#F59E0B]',
    };
  };

  const isRevealed = hasDecided || revealAnyway;

  return (
    <div className="space-y-4">
      {/* Spoiler Guard Banner */}
      {!hasDecided && (
        <div
          className={`rounded-xl border p-4 sm:p-5 ${
            revealAnyway
              ? 'border-[#243044] bg-[#131A26]/80'
              : 'border-[#F59E0B]/40 bg-[#131A26]'
          }`}
        >
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-3">
              <div
                className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border ${
                  revealAnyway
                    ? 'border-[#243044] bg-[#0B0F17] text-slate-400'
                    : 'border-[#F59E0B]/40 bg-[#F59E0B]/15 text-[#F59E0B]'
                }`}
              >
                {revealAnyway ? (
                  <Eye className="h-4 w-4" />
                ) : (
                  <EyeOff className="h-4 w-4" />
                )}
              </div>
              <div>
                <h2 className="text-sm font-bold text-slate-100">
                  {revealAnyway
                    ? 'Spoiler guard bypassed — previewing recorded draft'
                    : `Recorded picks after ${decisionSlotLabel} are hidden until you decide`}
                </h2>
                <p className="mt-0.5 text-xs text-slate-400">
                  {revealAnyway
                    ? 'You have not locked a practice choice in the Draft room yet.'
                    : 'Lock a practice pick in the Draft room to test your read without spoilers, or reveal the recorded turns now.'}
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={onGoToDraft}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#00AEEF] px-3.5 py-2 text-xs font-bold text-[#0B0F17] transition-colors hover:bg-[#00AEEF]/90 cursor-pointer"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
                <span>Return to Draft room to decide first</span>
              </button>
              {!revealAnyway && (
                <button
                  type="button"
                  onClick={() => setRevealAnyway(true)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#243044] bg-[#0B0F17] px-3.5 py-2 text-xs font-semibold text-slate-200 transition-colors hover:border-slate-500 hover:text-white cursor-pointer"
                >
                  <Eye className="h-3.5 w-3.5" />
                  <span>Reveal recorded draft anyway</span>
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {isRevealed && (
        <>
          {/* Header Row */}
          <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <div className="text-[11px] font-bold uppercase tracking-wider text-[#00AEEF]">
                Review · Game {presetDetail.preset.game_number} · {presetDetail.my_team.name} vs {presetDetail.opp_team.name}
              </div>
              <h1 className="mt-1 text-xl sm:text-2xl font-bold tracking-tight text-slate-100">
                What happened after {decisionSlotLabel}?
              </h1>
              <p className="mt-1 text-xs sm:text-sm text-slate-400">
                {reviewSeq?.post_review_summary || presetDetail.preset.comparison_note}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={onGoToDraft}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#243044] bg-[#131A26] px-3.5 py-2 text-xs font-semibold text-slate-200 transition-colors hover:border-slate-500 hover:text-white cursor-pointer"
              >
                <span>Previous turn</span>
                <ChevronLeft className="h-3.5 w-3.5" />
              </button>

              <button
                type="button"
                onClick={onReplayFromTurn}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#00AEEF] px-3.5 py-2 text-xs font-bold text-[#0B0F17] transition-colors hover:bg-[#00AEEF]/90 cursor-pointer"
              >
                <span>Replay from {decisionSlotLabel}</span>
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          {/* 4 Large Horizontal Recorded-Turn Splash Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
            {turns.map((turn) => (
              <div
                key={`${turn.seq}-${turn.champion}`}
                className={[
                  'relative h-48 rounded-xl overflow-hidden border bg-[#131A26] flex flex-col justify-between p-4 transition-colors',
                  turn.is_my_team
                    ? 'border-[#00AEEF]/80 ring-1 ring-[#00AEEF]/25'
                    : 'border-[#243044]',
                ].join(' ')}
              >
                <ChampSplashBg
                  name={turn.champion}
                  overlayClassName="from-[#0B0F17]/92 via-[#0B0F17]/65 to-[#0B0F17]/15"
                />

                {/* Top Pills */}
                <div className="relative z-10 flex items-center justify-between gap-2">
                  <span className="rounded-md border border-white/15 bg-[#0B0F17]/80 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-slate-200 tabular-nums backdrop-blur-sm">
                    TURN {turn.seq}
                  </span>
                  <span
                    className={`rounded-md border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider tabular-nums ${
                      turn.is_my_team
                        ? 'border-[#00AEEF]/45 bg-[#00AEEF]/20 text-[#00AEEF]'
                        : 'border-[#F59E0B]/35 bg-[#F59E0B]/15 text-[#F59E0B]'
                    }`}
                  >
                    {turn.slot_label}
                  </span>
                </div>

                {/* Bottom Champion + Team / Role */}
                <div className="relative z-10 space-y-1.5">
                  <div className="text-xl font-black uppercase tracking-tight text-white drop-shadow-sm">
                    {turn.champion.toUpperCase()}
                  </div>
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <span
                      className={`truncate font-semibold ${
                        turn.is_my_team ? 'text-[#00AEEF]' : 'text-slate-300'
                      }`}
                    >
                      {turn.team_name}
                    </span>
                    <span className="shrink-0 rounded border border-white/10 bg-[#0B0F17]/80 px-1.5 py-0.5 text-[10px] font-bold uppercase text-slate-300">
                      {turn.role}
                    </span>
                  </div>
                </div>
              </div>
            ))}
          </div>

          {/* 20-Step Draft History Progress Bar */}
          <div className="rounded-xl border border-[#243044] bg-[#131A26] px-4 py-3.5 space-y-2.5">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-slate-300">
                Draft sequence progress
              </span>
              <span className="font-bold text-[#00AEEF] tabular-nums">
                {lastReviewedSeq} / 20
              </span>
            </div>

            <div
              className="grid gap-1"
              style={{ gridTemplateColumns: 'repeat(20, minmax(0, 1fr))' }}
              role="img"
              aria-label={`Draft history progress: ${lastReviewedSeq} of 20 turns`}
            >
              {Array.from({ length: 20 }, (_, idx) => {
                const step = idx + 1;
                const revTurn = turnsBySeq.get(step);
                const isBanPhase = step <= 6 || (step >= 13 && step <= 16);
                let pillClass = 'bg-[#1B2434] border-[#243044]';
                let title = `Turn ${step} (${isBanPhase ? 'Ban' : 'Pick'})`;

                if (revTurn) {
                  pillClass = revTurn.is_my_team
                    ? 'bg-[#00AEEF] border-[#00AEEF]'
                    : 'bg-[#F59E0B] border-[#F59E0B]';
                  title = `Turn ${step} · ${revTurn.slot_label} · ${revTurn.team_abbr} ${revTurn.champion}`;
                } else if (step < decSeq) {
                  pillClass = isBanPhase
                    ? 'bg-slate-600/75 border-slate-600'
                    : 'bg-slate-400/80 border-slate-400';
                  title = `Turn ${step} · Completed ${isBanPhase ? 'ban' : 'pick'}`;
                }

                return (
                  <div
                    key={step}
                    title={title}
                    className={`h-2.5 rounded-sm border transition-colors ${pillClass}`}
                  />
                );
              })}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500 tabular-nums">
              <div className="flex items-center gap-3">
                <span>1–6 Bans</span>
                <span>7–12 Round 1 Picks</span>
                <span>13–16 Bans</span>
                <span>17–20 Round 2 Picks</span>
              </div>
              <div className="flex items-center gap-3">
                <span className="inline-flex items-center gap-1.5 text-slate-300">
                  <span className="h-2 w-2 rounded-xs bg-[#00AEEF]" />
                  {myAbbr} reviewed
                </span>
                <span className="inline-flex items-center gap-1.5 text-slate-300">
                  <span className="h-2 w-2 rounded-xs bg-[#F59E0B]" />
                  {oppAbbr} reviewed
                </span>
              </div>
            </div>
          </div>

          {/* Bottom 2-Column Split */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            {/* Left (6 cols): YOUR PRACTICE PICK Splash Card */}
            <div className="lg:col-span-6 relative min-h-[210px] rounded-xl border border-[#243044] bg-[#131A26] overflow-hidden p-5 flex flex-col justify-between">
              <ChampSplashBg
                name={chosen}
                overlayClassName="from-[#0B0F17]/95 via-[#0B0F17]/80 to-[#0B0F17]/20"
              />

              <div className="relative z-10 flex flex-wrap items-center justify-between gap-2">
                <span className="text-[11px] font-bold uppercase tracking-wider text-[#00AEEF]">
                  {practicePick
                    ? 'YOUR PRACTICE PICK'
                    : isTopCloseCall
                      ? 'MODEL TIED #1 PREVIEW (NO PRACTICE LOCK)'
                      : 'MODEL #1 PREVIEW (NO PRACTICE LOCK)'}
                </span>
                {practicePick ? (
                  <div className="flex flex-wrap items-center gap-1.5">
                    {isTopCloseCall &&
                    tiedTopChamps.some((c) => c.toLowerCase() === practicePick.toLowerCase()) ? (
                      <span className="rounded border border-amber-400/40 bg-amber-500/15 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-amber-200">
                        Matches Model Tied #1
                      </span>
                    ) : modelTop && practicePick.toLowerCase() === modelTop.champion.toLowerCase() ? (
                      <span className="rounded border border-[#00AEEF]/40 bg-[#00AEEF]/15 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-sky-300">
                        Matches Model #1
                      </span>
                    ) : null}
                    {actualPick && practicePick.toLowerCase() === actualPick.champion.toLowerCase() && (
                      <span className="rounded border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-amber-300">
                        Matches Recorded C9
                      </span>
                    )}
                  </div>
                ) : (
                  <span className="rounded border border-[#243044] bg-[#0B0F17]/80 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                    Top preview
                  </span>
                )}
              </div>

              <div className="relative z-10 mt-6 space-y-2 max-w-md">
                <div className="flex items-center gap-3">
                  <ChampPortrait name={chosen} size="md" />
                  <h2 className="text-2xl sm:text-3xl font-black uppercase tracking-tight text-white">
                    {chosen.toUpperCase()} FIRST
                  </h2>
                </div>
                <p className="text-xs sm:text-sm text-slate-300 leading-relaxed">
                  Opponent would need a different response. Their next choices and
                  final match outcome are unobserved in the recorded game.
                </p>
              </div>
            </div>

            {/* Right (6 cols): What was at risk? */}
            <div className="lg:col-span-6 rounded-xl border border-[#243044] bg-[#131A26] p-5 flex flex-col justify-between space-y-4">
              <div>
                <h2 className="text-base font-bold tracking-tight text-slate-100">
                  What was at risk?
                </h2>
                <p className="mt-0.5 text-xs text-slate-400">
                  Chance of losing each pick before {presetDetail.my_team.name}&apos;s next turn
                </p>
              </div>

              <div className="space-y-2.5">
                {riskRows.map(({ item, badges, subtitle }, idx) => {
                  const outcome = getActualOutcome(item.champion);
                  return (
                    <div
                      key={`${item.champion}-${idx}`}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#243044] bg-[#0B0F17] px-3.5 py-3"
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        <ChampPortrait name={item.champion} size="sm" />
                        <div className="min-w-0 space-y-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="truncate text-sm font-bold text-slate-100">
                              {item.champion}
                            </span>
                            <span className="rounded bg-[#131A26] border border-[#243044] px-1.5 py-0.5 text-[10px] font-semibold text-slate-400">
                              {item.role}
                            </span>
                            {badges.map((b) => (
                              <span
                                key={b.label}
                                className={`rounded border px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider ${b.className}`}
                              >
                                {b.label}
                              </span>
                            ))}
                          </div>
                          <div className="text-[11px] text-slate-400 tabular-nums">
                            {subtitle}
                          </div>
                        </div>
                      </div>

                      <div className="flex items-center gap-3 ml-auto">
                        <div className="text-right tabular-nums">
                          <div className="text-base font-extrabold text-slate-100">
                            {formatPct(item.p_lost)}
                          </div>
                          <div className="text-[10px] text-slate-500">
                            loss risk
                          </div>
                        </div>

                        <span
                          className={`rounded-md border px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider ${outcome.className}`}
                        >
                          {outcome.label}
                        </span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Bottom Honest Epistemic Note */}
          <div className="flex items-center gap-2 rounded-lg border border-[#243044] bg-[#131A26]/60 px-4 py-2.5 text-xs text-slate-400">
            <Info className="h-3.5 w-3.5 shrink-0 text-slate-500" />
            <span>
              Only the recorded sequence is observable. The practice choice has no
              known match outcome.
            </span>
          </div>
        </>
      )}
    </div>
  );
};
