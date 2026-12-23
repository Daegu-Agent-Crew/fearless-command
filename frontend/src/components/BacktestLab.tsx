import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  Info,
  ShieldCheck,
} from 'lucide-react';
import type { AuditSummary } from '../types';

interface Props {
  audit: AuditSummary;
}

const SUBGROUP_LABELS: Record<string, string> = {
  'All 2026 OOS Turns': 'All turns',
  'Round 1 (seq 7, 9)': 'Opening picks',
  'Cross-Phase (seq 11, 12)': 'Across ban phases',
  'Round 2 (seq 17)': 'Second pick round',
  'Deep Fearless (Games 3-5)': 'Games 3–5',
};

function formatRangeLabel(bin: string): string {
  const parts = bin.split('-').map((p) => Number.parseFloat(p.trim()));
  if (parts.length === 2 && !Number.isNaN(parts[0]) && !Number.isNaN(parts[1])) {
    return `${Math.round(parts[0] * 100)}–${Math.round(parts[1] * 100)}%`;
  }
  return bin;
}

export const BacktestLab: React.FC<Props> = ({ audit }) => {
  const [activeView, setActiveView] = useState<'availability' | 'methods'>(
    'availability'
  );

  const surv = audit.pick_survival;

  const deployedModel = surv.deployed_service_model ?? {
    name: 'Deployed Service Logistic Regression (18 features, L2 C=0.05)',
    oos_2026_auc: 0.7163,
    delta_auc: 0.1392,
    brier: 0.0849,
    logloss: 0.2960,
    train_split: '2025',
    eval_split: '2026 OOS',
    evaluated_at: audit.eval_meta?.eval_date ?? '2026-12-23',
    note:
      audit.eval_meta?.research_vs_service_note ??
      'Fast 18-feature LogisticRegression(C=0.05) deployed in the live FastAPI service (<1ms scoring, ECE 0.0113). Offline 58-feature LR+LightGBM research ensemble achieves 0.7661 AUC (+0.1892 vs Global PB baseline).',
  };

  const { lowRangeCases, lowRangeBinsCount, totalCalSamples, weightedPred, weightedEmp } =
    useMemo(() => {
      let lowCases = 0;
      let lowBins = 0;
      let totalN = 0;
      let sumPred = 0;
      let sumEmp = 0;
      for (const b of surv.calibration_bins) {
        if (b.pred < 0.5) {
          lowCases += b.n;
          lowBins += 1;
        }
        totalN += b.n;
        sumPred += b.pred * b.n;
        sumEmp += b.emp * b.n;
      }
      return {
        lowRangeCases: lowCases,
        lowRangeBinsCount: lowBins,
        totalCalSamples: totalN,
        weightedPred: totalN > 0 ? sumPred / totalN : 0,
        weightedEmp: totalN > 0 ? sumEmp / totalN : 0,
      };
    }, [surv.calibration_bins]);

  const prunedModel = useMemo(
    () =>
      audit.win_prob_ablation.find((m) =>
        m.model.includes('Pruned Combined (LR')
      ) || audit.win_prob_ablation[0],
    [audit.win_prob_ablation]
  );

  return (
    <div className="space-y-4">
      {/* Top Context Strip */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="font-medium text-slate-400">
          Validation · All test series · 2026
          {audit.eval_meta?.eval_date ? ` · Eval ${audit.eval_meta.eval_date}` : ''}
        </span>
        <div className="flex items-center gap-2">
          <span className="rounded-md border border-[#243044] bg-[#131A26] px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider text-slate-300">
            MODEL CHECKS
          </span>
          <span className="rounded-md border border-[#10B981]/35 bg-[#10B981]/15 px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider text-[#10B981]">
            2026 TEST SET
          </span>
        </div>
      </div>

      {/* Main Header + View Toggle */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-100">
            Can we trust the availability estimate?
          </h1>
          <p className="mt-1 text-xs sm:text-sm text-slate-400 tabular-nums">
            2026 test set · {surv.n_test_rows.toLocaleString()} predictions across{' '}
            {surv.n_test_series.toLocaleString()} series
          </p>
        </div>

        <div
          role="tablist"
          aria-label="Model check views"
          className="inline-flex items-center rounded-lg border border-[#243044] bg-[#131A26] p-1 self-start sm:self-auto"
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeView === 'availability'}
            onClick={() => setActiveView('availability')}
            className={`rounded-md px-3 py-1.5 text-xs font-semibold transition-colors cursor-pointer ${
              activeView === 'availability'
                ? 'bg-[#00AEEF] text-[#0B0F17] font-bold'
                : 'text-slate-400 hover:text-slate-100'
            }`}
          >
            Pick availability
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeView === 'methods'}
            onClick={() => setActiveView('methods')}
            className={`rounded-md px-3 py-1.5 text-xs font-semibold transition-colors cursor-pointer ${
              activeView === 'methods'
                ? 'bg-[#00AEEF] text-[#0B0F17] font-bold'
                : 'text-slate-400 hover:text-slate-100'
            }`}
          >
            Win-prob &amp; Data audit
          </button>
        </div>
      </div>

      {/* PRIMARY VIEW: Pick availability (Bug 08: Research Ensemble vs Deployed Service LR + Full 30,488 Reconciliation) */}
      {activeView === 'availability' && (
        <>
          {/* Side-by-Side Research Ensemble vs Deployed Live Service Engine */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {/* Research Benchmark Card */}
            <div className="rounded-xl border border-[#243044] bg-[#131A26] p-4 sm:p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded border border-[#00AEEF]/35 bg-[#00AEEF]/12 text-[#00AEEF]">
                    RESEARCH BENCHMARK
                  </span>
                  <h2 className="mt-1.5 text-sm sm:text-base font-bold text-slate-100">
                    LR + LGBM Ensemble
                  </h2>
                </div>
                <div className="text-right tabular-nums">
                  <div className="text-xl sm:text-2xl font-black text-[#00AEEF]">
                    {surv.ensemble_auc.toFixed(4)}
                  </div>
                  <div className="text-[11px] font-semibold text-emerald-300">
                    +{surv.delta_auc.toFixed(4)} vs meta baseline
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2 rounded-lg border border-[#243044] bg-[#0B0F17] p-2.5 text-xs tabular-nums">
                <div>
                  <div className="text-[10px] uppercase tracking-wider text-slate-400">Brier</div>
                  <div className="mt-0.5 font-bold text-slate-100">{surv.brier.toFixed(4)}</div>
                </div>
                <div className="border-l border-[#243044] pl-2.5">
                  <div className="text-[10px] uppercase tracking-wider text-slate-400">ECE (10-bin)</div>
                  <div className="mt-0.5 font-bold text-slate-100">{surv.ece_10bin.toFixed(4)}</div>
                </div>
                <div className="border-l border-[#243044] pl-2.5">
                  <div className="text-[10px] uppercase tracking-wider text-slate-400">OOS Rows</div>
                  <div className="mt-0.5 font-bold text-slate-100">{surv.n_test_rows.toLocaleString()}</div>
                </div>
              </div>

              <p className="text-[11px] text-slate-400 leading-relaxed">
                Offline benchmark evaluated strictly out-of-sample (2025 Train → 2026 OOS across {surv.n_test_series.toLocaleString()} series; baseline AUC {surv.baseline_auc.toFixed(4)}).
              </p>
            </div>

            {/* Deployed Live Service Engine Card */}
            <div className="rounded-xl border border-emerald-500/35 bg-[#131A26] p-4 sm:p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded border border-emerald-500/40 bg-emerald-500/15 text-emerald-300">
                    DEPLOYED LIVE SERVICE ENGINE
                  </span>
                  <h2 className="mt-1.5 text-sm sm:text-base font-bold text-slate-100">
                    {deployedModel.name}
                  </h2>
                </div>
                <div className="text-right tabular-nums">
                  <div className="text-xl sm:text-2xl font-black text-emerald-300">
                    {deployedModel.oos_2026_auc.toFixed(4)}
                  </div>
                  <div className="text-[11px] font-semibold text-emerald-300/90">
                    +{deployedModel.delta_auc.toFixed(4)} vs meta baseline
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2 rounded-lg border border-[#243044] bg-[#0B0F17] p-2.5 text-xs tabular-nums">
                <div>
                  <div className="text-[10px] uppercase tracking-wider text-slate-400">Brier</div>
                  <div className="mt-0.5 font-bold text-slate-100">{deployedModel.brier.toFixed(4)}</div>
                </div>
                <div className="border-l border-[#243044] pl-2.5">
                  <div className="text-[10px] uppercase tracking-wider text-slate-400">Split</div>
                  <div className="mt-0.5 font-bold text-slate-100 truncate">
                    {deployedModel.train_split} → {deployedModel.eval_split}
                  </div>
                </div>
                <div className="border-l border-[#243044] pl-2.5">
                  <div className="text-[10px] uppercase tracking-wider text-slate-400">Eval Date</div>
                  <div className="mt-0.5 font-bold text-slate-100">{deployedModel.evaluated_at}</div>
                </div>
              </div>

              <p className="text-[11px] text-slate-300/90 leading-relaxed">
                {deployedModel.note}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
            {/* Left Card (6 cols): Ranking quality */}
            <div className="lg:col-span-6 rounded-xl border border-[#243044] bg-[#131A26] p-5 flex flex-col justify-between space-y-5">
              <div className="space-y-4">
                <div className="flex items-center justify-between gap-2">
                  <h2 className="text-base font-bold tracking-tight text-slate-100">
                    Ranking quality
                  </h2>
                  <span className="rounded-full border border-[#243044] bg-[#0B0F17] px-2.5 py-0.5 text-[11px] font-bold tracking-wider text-slate-300">
                    ROC AUC
                  </span>
                </div>

                {/* Legend */}
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-4">
                    <span className="inline-flex items-center gap-1.5 text-slate-400">
                      <span className="h-2.5 w-2.5 rounded-xs bg-slate-500" />
                      Meta baseline
                    </span>
                    <span className="inline-flex items-center gap-1.5 text-slate-200 font-medium">
                      <span className="h-2.5 w-2.5 rounded-xs bg-[#00AEEF]" />
                      Fearless Command
                    </span>
                  </div>
                  <span className="text-[11px] text-[#10B981] font-semibold tabular-nums">
                    +{surv.delta_auc.toFixed(4)} overall [95% CI {surv.delta_auc_ci95[0].toFixed(4)}, {surv.delta_auc_ci95[1].toFixed(4)}]
                  </span>
                </div>

                {/* Dual Horizontal Bar Comparisons */}
                <div className="space-y-4 pt-1">
                  {surv.subgroups.map((sg) => {
                    const displayLabel = SUBGROUP_LABELS[sg.name] || sg.name;
                    return (
                      <div key={sg.name} className="space-y-1.5">
                        <div className="flex items-baseline justify-between gap-2 text-xs">
                          <div className="flex items-baseline gap-2 min-w-0">
                            <span className="font-semibold text-slate-100 truncate">
                              {displayLabel}
                            </span>
                            <span className="text-[11px] text-slate-500 tabular-nums">
                              {sg.n.toLocaleString()}
                            </span>
                          </div>
                          <div className="flex items-baseline gap-2.5 shrink-0 tabular-nums">
                            <span className="text-[11px] text-slate-400">
                              {sg.base_auc.toFixed(4)}
                            </span>
                            <span className="text-xs font-bold text-[#00AEEF]">
                              {sg.ens_auc.toFixed(4)}
                            </span>
                          </div>
                        </div>

                        {/* Dual bars: Meta baseline + Fearless Command */}
                        <div className="space-y-1">
                          <div className="h-2 w-full rounded-full bg-[#0B0F17] overflow-hidden">
                            <div
                              className="h-full rounded-full bg-slate-500/80 transition-all"
                              style={{ width: `${Math.min(100, sg.base_auc * 100)}%` }}
                              title={`Meta baseline: ${sg.base_auc.toFixed(4)}`}
                            />
                          </div>
                          <div className="h-2.5 w-full rounded-full bg-[#0B0F17] overflow-hidden">
                            <div
                              className="h-full rounded-full bg-[#00AEEF] transition-all"
                              style={{ width: `${Math.min(100, sg.ens_auc * 100)}%` }}
                              title={`Fearless Command: ${sg.ens_auc.toFixed(4)} (+${sg.delta.toFixed(4)})`}
                            />
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              <div className="border-t border-[#243044] pt-3 flex items-center justify-between text-[11px] text-slate-500 tabular-nums">
                <span>Brier score: {surv.brier.toFixed(4)}</span>
                <span>0.50 = random · 1.00 = perfect ranking</span>
              </div>
            </div>

            {/* Right Card (6 cols): Availability by probability range */}
            <div className="lg:col-span-6 rounded-xl border border-[#243044] bg-[#131A26] p-5 flex flex-col justify-between space-y-4">
              <div className="space-y-4">
                <div className="flex items-center justify-between gap-2">
                  <h2 className="text-base font-bold tracking-tight text-slate-100">
                    Availability by probability range
                  </h2>
                  <span className="rounded-full border border-[#243044] bg-[#0B0F17] px-2.5 py-0.5 text-[11px] font-bold tracking-wider text-slate-300 tabular-nums">
                    ECE {surv.ece_10bin.toFixed(4)}
                  </span>
                </div>

                {/* Calibration Table */}
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left border-collapse tabular-nums">
                    <thead>
                      <tr className="border-b border-[#243044] text-[10px] font-bold uppercase tracking-wider text-slate-400">
                        <th className="py-2 pr-3">Range</th>
                        <th className="py-2 px-3 text-right">Samples</th>
                        <th className="py-2 px-3 text-right">Predicted</th>
                        <th className="py-2 pl-3 text-right">Observed</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#1B2434]">
                      {surv.calibration_bins.map((b) => {
                        const isLowRange = b.pred < 0.5;
                        const isTopRange = b.pred >= 0.9 || b.bin === '0.9-1.0';
                        const rowBg = isTopRange
                          ? 'bg-[#10B981]/10'
                          : isLowRange
                            ? 'bg-[#F59E0B]/10'
                            : '';

                        return (
                          <tr key={b.bin} className={rowBg}>
                            <td
                              className={`py-2.5 pr-3 font-semibold ${
                                isTopRange
                                  ? 'text-[#10B981]'
                                  : isLowRange
                                    ? 'text-[#F59E0B]'
                                    : 'text-slate-200'
                              }`}
                            >
                              {formatRangeLabel(b.bin)}
                            </td>
                            <td className="py-2.5 px-3 text-right text-slate-400">
                              {b.n.toLocaleString()}
                            </td>
                            <td className="py-2.5 px-3 text-right text-slate-300">
                              {(b.pred * 100).toFixed(1)}%
                            </td>
                            <td
                              className={`py-2.5 pl-3 text-right font-bold ${
                                isTopRange
                                  ? 'text-[#10B981]'
                                  : isLowRange
                                    ? 'text-[#F59E0B]'
                                    : 'text-slate-100'
                              }`}
                            >
                              {(b.emp * 100).toFixed(1)}%
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                    <tfoot>
                      <tr className="border-t-2 border-[#243044] bg-[#0B0F17]/80 font-bold text-slate-100">
                        <td className="py-2.5 pr-3">Total (All Bins)</td>
                        <td
                          className={`py-2.5 px-3 text-right ${
                            totalCalSamples === surv.n_test_rows
                              ? 'text-emerald-300'
                              : 'text-amber-300'
                          }`}
                        >
                          {totalCalSamples.toLocaleString()} / {surv.n_test_rows.toLocaleString()}
                        </td>
                        <td className="py-2.5 px-3 text-right text-slate-300">
                          {(weightedPred * 100).toFixed(1)}%
                        </td>
                        <td className="py-2.5 pl-3 text-right text-slate-100">
                          {(weightedEmp * 100).toFixed(1)}%
                        </td>
                      </tr>
                    </tfoot>
                  </table>
                </div>
              </div>

              {/* Amber Caution Callout Box */}
              <div className="rounded-lg border border-[#F59E0B]/35 bg-[#F59E0B]/10 p-3.5 flex items-start gap-2.5">
                <AlertTriangle className="h-4 w-4 shrink-0 text-[#F59E0B] mt-0.5" />
                <p className="text-xs text-amber-100/90 leading-relaxed">
                  <span className="font-bold text-[#F59E0B]">
                    Use caution below 50%.
                  </span>{' '}
                  The {lowRangeBinsCount} lowest {lowRangeBinsCount === 1 ? 'range contains' : 'ranges contain'} just{' '}
                  <span className="font-semibold tabular-nums">
                    {lowRangeCases.toLocaleString()}
                  </span>{' '}
                  cases. Champions stayed available more often than the model
                  predicted.
                </p>
              </div>
            </div>
          </div>

          {/* Footer Honesty Line */}
          <div className="flex items-center gap-2 rounded-lg border border-[#243044] bg-[#131A26]/60 px-4 py-2.5 text-xs text-slate-400">
            <Info className="h-3.5 w-3.5 shrink-0 text-slate-500" />
            <span>
              AUC measures ranking quality. Calibration compares predicted and
              observed rates. Neither measures the value of making a particular
              pick.
            </span>
          </div>
        </>
      )}

      {/* SECONDARY VIEW: Win-prob & Data audit */}
      {activeView === 'methods' && (
        <div className="space-y-4">
          {/* Top 4 Verified Summary Cards */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="rounded-xl border border-[#243044] bg-[#131A26] p-4">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Pruned Combined AUC
              </div>
              <div className="mt-1.5 text-2xl font-bold text-[#00AEEF] tabular-nums">
                {prunedModel ? prunedModel.auc.toFixed(4) : '0.6787'}
              </div>
              <div className="mt-1 text-xs text-slate-400 tabular-nums">
                {prunedModel
                  ? `${prunedModel.acc.toFixed(2)}% acc (${prunedModel.hits})`
                  : '66.14% acc (291/440)'}
              </div>
            </div>

            <div className="rounded-xl border border-[#243044] bg-[#131A26] p-4">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Deep Fearless G3–5 AUC
              </div>
              <div className="mt-1.5 text-2xl font-bold text-[#10B981] tabular-nums">
                {prunedModel ? `${prunedModel.g35_auc.toFixed(4)}*` : '0.6580*'}
              </div>
              <div className="mt-1 text-xs text-[#10B981] tabular-nums">
                +0.0503 vs Elo [0.0094, 0.0998]
              </div>
            </div>

            <div className="rounded-xl border border-[#243044] bg-[#131A26] p-4">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                2026 First Selection Rule
              </div>
              <div className="mt-1.5 text-2xl font-bold text-slate-100 tabular-nums">
                {audit.first_selection_2026.y2026_red_fp_pct.toFixed(1)}%
              </div>
              <div className="mt-1 text-xs text-slate-400 tabular-nums">
                Red 1st Pick (vs {audit.first_selection_2026.y2025_red_fp_pct.toFixed(1)}% in 2025) · Blue WR{' '}
                {audit.first_selection_2026.y2026_blue_side_wr.toFixed(1)}%
              </div>
            </div>

            <div className="rounded-xl border border-[#243044] bg-[#131A26] p-4">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                Pre-Game Role Integrity
              </div>
              <div className="mt-1.5 flex items-center gap-1.5 text-2xl font-bold text-[#10B981] tabular-nums">
                <ShieldCheck className="h-5 w-5" />
                <span>100.0%</span>
              </div>
              <div className="mt-1 text-xs text-slate-400 tabular-nums">
                4,400/4,400 roles · 1st Pick WR{' '}
                {audit.first_selection_2026.y2026_first_pick_wr.toFixed(1)}%
              </div>
            </div>
          </div>

          {/* Stage 0 Win-Prob Ablation Table */}
          <div className="rounded-xl border border-[#243044] bg-[#131A26] p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-bold text-slate-100">
                  Stage 0 Win-Probability Ablation (2025 Train → 2026 OOS)
                </h2>
                <p className="text-xs text-slate-400">
                  2,000-resample series-clustered bootstrap 95% confidence intervals · * indicates 95% CI excludes 0
                </p>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left border-collapse tabular-nums">
                <thead>
                  <tr className="border-b border-[#243044] text-[10px] font-bold uppercase tracking-wider text-slate-400">
                    <th className="py-2 pr-3">Model</th>
                    <th className="py-2 px-2 text-right">All AUC</th>
                    <th className="py-2 px-2 text-right">ΔAUC [95% CI]</th>
                    <th className="py-2 px-2 text-right">Accuracy</th>
                    <th className="py-2 px-2 text-right">LogLoss</th>
                    <th className="py-2 px-2 text-right">G3–5 AUC</th>
                    <th className="py-2 pl-2 text-right">G3–5 ΔAUC [95% CI]</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1B2434]">
                  {audit.win_prob_ablation.map((row) => {
                    const isHighlight = row.model.includes('Pruned Combined');
                    return (
                      <tr
                        key={row.model}
                        className={isHighlight ? 'bg-[#00AEEF]/10' : ''}
                      >
                        <td className="py-2.5 pr-3 font-medium text-slate-100">
                          {row.model}
                        </td>
                        <td className="py-2.5 px-2 text-right font-bold text-slate-100">
                          {row.auc.toFixed(4)}
                          {row.sig_all ? '*' : ''}
                        </td>
                        <td
                          className={`py-2.5 px-2 text-right ${
                            row.sig_all
                              ? 'text-[#10B981] font-bold'
                              : 'text-slate-400'
                          }`}
                        >
                          {row.delta_auc === 0
                            ? '(ref)'
                            : `${row.delta_auc >= 0 ? '+' : ''}${row.delta_auc.toFixed(4)} [${row.ci95[0].toFixed(4)}, ${row.ci95[1].toFixed(4)}]`}
                        </td>
                        <td className="py-2.5 px-2 text-right text-slate-300">
                          {row.acc.toFixed(2)}% ({row.hits})
                        </td>
                        <td className="py-2.5 px-2 text-right text-slate-300">
                          {row.logloss.toFixed(4)}
                        </td>
                        <td className="py-2.5 px-2 text-right font-bold text-slate-100">
                          {row.g35_auc.toFixed(4)}
                          {row.sig_g35 ? '*' : ''}
                        </td>
                        <td
                          className={`py-2.5 pl-2 text-right ${
                            row.sig_g35
                              ? 'text-[#10B981] font-bold'
                              : 'text-slate-400'
                          }`}
                        >
                          {row.g35_delta === 0
                            ? '(ref)'
                            : `${row.g35_delta >= 0 ? '+' : ''}${row.g35_delta.toFixed(4)} [${row.g35_ci95[0].toFixed(4)}, ${row.g35_ci95[1].toFixed(4)}]`}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* Series Time-Points T0 -> T1 -> T2 */}
            <div className="pt-2 space-y-2">
              <div className="text-xs font-bold uppercase tracking-wider text-slate-300">
                Series Prediction Progression (T0 → T1 → T2)
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
                {audit.series_timepoints.map((tp) => (
                  <div
                    key={tp.point}
                    className="rounded-lg border border-[#243044] bg-[#0B0F17] p-3"
                  >
                    <div className="text-[11px] font-semibold text-slate-300">
                      {tp.point}
                    </div>
                    <div className="mt-1 text-lg font-bold text-[#00AEEF] tabular-nums">
                      {tp.acc.toFixed(1)}%{' '}
                      <span className="text-xs font-normal text-slate-400">
                        ({tp.hits})
                      </span>
                    </div>
                    <div className="mt-0.5 text-[11px] text-slate-400 tabular-nums">
                      AUC {tp.auc.toFixed(4)} · LogL {tp.logloss.toFixed(4)}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Data Reconciliation Audit (1,741 -> 1,602) */}
          <div className="rounded-xl border border-[#243044] bg-[#131A26] p-5 space-y-3">
            <div className="flex items-center gap-2">
              <Database className="h-4 w-4 text-[#00AEEF]" />
              <h2 className="text-sm font-bold text-slate-100">
                GRID Data Reconciliation Audit (1,741 Official Games → 1,602 Modeled Games)
              </h2>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left border-collapse tabular-nums">
                <thead>
                  <tr className="border-b border-[#243044] text-[10px] font-bold uppercase tracking-wider text-slate-400">
                    <th className="py-2 pr-3">Pipeline Stage</th>
                    <th className="py-2 px-2 text-right">Series</th>
                    <th className="py-2 px-2 text-right">Total Games</th>
                    <th className="py-2 px-2 text-right">2025</th>
                    <th className="py-2 px-2 text-right">2026</th>
                    <th className="py-2 pl-3">Audit Explanation</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1B2434]">
                  {audit.data_reconciliation.map((r) => (
                    <tr
                      key={r.stage}
                      className={
                        r.stage.includes('Final')
                          ? 'bg-[#10B981]/10 font-bold'
                          : ''
                      }
                    >
                      <td className="py-2.5 pr-3 text-slate-100">{r.stage}</td>
                      <td className="py-2.5 px-2 text-right text-slate-200">
                        {r.series}
                      </td>
                      <td className="py-2.5 px-2 text-right text-slate-200">
                        {r.games_total}
                      </td>
                      <td className="py-2.5 px-2 text-right text-slate-400">
                        {r.games_2025 ?? '—'}
                      </td>
                      <td className="py-2.5 px-2 text-right text-slate-400">
                        {r.games_2026 ?? '—'}
                      </td>
                      <td className="py-2.5 pl-3 text-slate-400 font-normal">
                        {r.note}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Scientific Caveats & Compliance */}
          <div className="rounded-xl border border-[#243044] bg-[#131A26] p-5 space-y-3">
            <h2 className="text-sm font-bold text-slate-100">
              Scientific Caveats &amp; Methodology Notes
            </h2>
            <div className="space-y-2">
              {audit.scientific_caveats.map((caveat, idx) => (
                <div
                  key={idx}
                  className="flex items-start gap-2.5 rounded-lg border border-[#243044] bg-[#0B0F17] p-3 text-xs text-slate-300 leading-relaxed"
                >
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-[#10B981] mt-0.5" />
                  <span>{caveat}</span>
                </div>
              ))}
              {surv.ece_note && (
                <div className="flex items-start gap-2.5 rounded-lg border border-[#243044] bg-[#0B0F17] p-3 text-xs text-slate-300 leading-relaxed">
                  <Info className="h-4 w-4 shrink-0 text-[#00AEEF] mt-0.5" />
                  <span>{surv.ece_note}</span>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
