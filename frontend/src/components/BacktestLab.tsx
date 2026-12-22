import React, { useState } from 'react';
import { CheckCircle2, ChevronDown, ChevronRight, Database, ShieldCheck } from 'lucide-react';
import type { AuditSummary } from '../types';

interface Props {
  audit: AuditSummary;
}

export const BacktestLab: React.FC<Props> = ({ audit }) => {
  const [openSection, setOpenSection] = useState<'ablation' | 'reconciliation' | 'survival' | 'caveats'>('ablation');
  const surv = audit.pick_survival;

  const toggle = (k: typeof openSection) => setOpenSection(k);

  return (
    <div className="space-y-4">
      {/* Top 4 Verified Audit KPI Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="bg-[#131A26] border border-[#243044] rounded-xl p-4">
          <div className="text-xs uppercase tracking-wider text-slate-400">Pick Survival ROC-AUC</div>
          <div className="mt-1.5 text-2xl font-bold text-[#00AEEF] tabular-nums">{surv.ensemble_auc.toFixed(4)}</div>
          <div className="mt-1 text-xs text-emerald-400 tabular-nums">
            +{surv.delta_auc.toFixed(4)} vs Meta [95% CI {surv.delta_auc_ci95[0]}, {surv.delta_auc_ci95[1]}]
          </div>
        </div>

        <div className="bg-[#131A26] border border-[#243044] rounded-xl p-4">
          <div className="text-xs uppercase tracking-wider text-slate-400">Deep Fearless G3–5 AUC</div>
          <div className="mt-1.5 text-2xl font-bold text-emerald-400 tabular-nums">0.6580</div>
          <div className="mt-1 text-xs text-emerald-400 tabular-nums">+0.0503 vs Elo [95% CI +0.0094, +0.0998]</div>
        </div>

        <div className="bg-[#131A26] border border-[#243044] rounded-xl p-4">
          <div className="text-xs uppercase tracking-wider text-slate-400">Survival Mean ECE (10-Bin)</div>
          <div className="mt-1.5 text-2xl font-bold text-slate-100 tabular-nums">{surv.ece_10bin.toFixed(4)}</div>
          <div className="mt-1 text-xs text-slate-400">Mean calibration error across {surv.n_test_rows.toLocaleString()} OOS turns</div>
        </div>

        <div className="bg-[#131A26] border border-[#243044] rounded-xl p-4">
          <div className="text-xs uppercase tracking-wider text-slate-400">Causal Integrity & 2026 Rule</div>
          <div className="mt-1.5 flex items-center gap-1.5 text-2xl font-bold text-emerald-400 tabular-nums">
            <ShieldCheck className="w-5 h-5" /> 100.0%
          </div>
          <div className="mt-1 text-xs text-slate-400">
            4,400/4,400 pre-game roles · 2026 Red 1st Pick: {audit.first_selection_2026.y2026_red_fp_pct}%
          </div>
        </div>
      </div>

      {/* Collapsible Scientific Audit Panels */}
      <div className="space-y-3">
        {/* Panel 1: Pruned Model Ablation & Series Timepoints */}
        <div className="bg-[#131A26] border border-[#243044] rounded-xl overflow-hidden">
          <button
            onClick={() => toggle('ablation')}
            className="w-full px-4 py-3 flex items-center justify-between text-left hover:bg-[#1B2434]/50 cursor-pointer"
          >
            <div className="flex items-center gap-2">
              {openSection === 'ablation' ? <ChevronDown className="w-4 h-4 text-[#00AEEF]" /> : <ChevronRight className="w-4 h-4 text-slate-400" />}
              <span className="text-sm font-bold text-slate-100">
                1. Strict Zero-Leakage Win-Prob Ablation & Time-Point Series Prediction (2025 → 2026 OOS)
              </span>
            </div>
            <span className="text-xs text-slate-400">2,000-resample series-clustered bootstrap 95% CIs</span>
          </button>

          {openSection === 'ablation' && (
            <div className="px-4 pb-4 space-y-4 border-t border-[#243044] pt-3">
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left border-collapse">
                  <thead>
                    <tr className="border-b border-[#243044] text-[10px] uppercase text-slate-400">
                      <th className="py-2 pr-3">Model</th>
                      <th className="py-2 px-2 text-right">All AUC</th>
                      <th className="py-2 px-2 text-right">ΔAUC [95% CI]</th>
                      <th className="py-2 px-2 text-right">Accuracy</th>
                      <th className="py-2 px-2 text-right">LogLoss</th>
                      <th className="py-2 px-2 text-right">G3–5 AUC</th>
                      <th className="py-2 pl-2 text-right">G3–5 ΔAUC [95% CI]</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#1B2434] tabular-nums">
                    {audit.win_prob_ablation.map((row) => (
                      <tr key={row.model} className={row.model.includes('Pruned Combined') ? 'bg-[#00AEEF]/8' : ''}>
                        <td className="py-2 pr-3 font-medium text-slate-100">{row.model}</td>
                        <td className="py-2 px-2 text-right font-bold">{row.auc.toFixed(4)}</td>
                        <td className={`py-2 px-2 text-right ${row.sig_all ? 'text-emerald-400 font-bold' : 'text-slate-400'}`}>
                          {row.delta_auc === 0 ? '(ref)' : `${row.delta_auc >= 0 ? '+' : ''}${row.delta_auc.toFixed(4)} [${row.ci95[0].toFixed(4)}, ${row.ci95[1].toFixed(4)}]`}
                        </td>
                        <td className="py-2 px-2 text-right">{row.acc.toFixed(2)}% ({row.hits})</td>
                        <td className="py-2 px-2 text-right">{row.logloss.toFixed(4)}</td>
                        <td className="py-2 px-2 text-right font-bold">{row.g35_auc.toFixed(4)}</td>
                        <td className={`py-2 pl-2 text-right ${row.sig_g35 ? 'text-emerald-400 font-bold' : 'text-slate-400'}`}>
                          {row.g35_delta === 0 ? '(ref)' : `${row.g35_delta >= 0 ? '+' : ''}${row.g35_delta.toFixed(4)} [${row.g35_ci95[0].toFixed(4)}, ${row.g35_ci95[1].toFixed(4)}]`}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-4 gap-2 pt-2">
                {audit.series_timepoints.map((tp) => (
                  <div key={tp.point} className="bg-[#0B0F17] border border-[#243044] rounded-lg p-3">
                    <div className="text-[11px] font-semibold text-slate-300">{tp.point}</div>
                    <div className="mt-1 text-lg font-bold text-[#00AEEF] tabular-nums">{tp.acc.toFixed(1)}% <span className="text-xs text-slate-400">({tp.hits})</span></div>
                    <div className="text-[11px] text-slate-400 tabular-nums">AUC {tp.auc.toFixed(4)} · LogL {tp.logloss.toFixed(4)}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Panel 2: Pick Survival Calibration & Subgroups */}
        <div className="bg-[#131A26] border border-[#243044] rounded-xl overflow-hidden">
          <button
            onClick={() => toggle('survival')}
            className="w-full px-4 py-3 flex items-center justify-between text-left hover:bg-[#1B2434]/50 cursor-pointer"
          >
            <div className="flex items-center gap-2">
              {openSection === 'survival' ? <ChevronDown className="w-4 h-4 text-[#00AEEF]" /> : <ChevronRight className="w-4 h-4 text-slate-400" />}
              <span className="text-sm font-bold text-slate-100">
                2. Pick Survival Probability — Subgroup Benchmarks & 10-Bin Calibration ({surv.n_test_rows.toLocaleString()} OOS Turns)
              </span>
            </div>
            <span className="text-xs text-emerald-400 font-semibold">AUC 0.7665 (+0.1895 vs Baseline)</span>
          </button>

          {openSection === 'survival' && (
            <div className="px-4 pb-4 border-t border-[#243044] pt-3 grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div>
                <h4 className="text-xs font-bold uppercase text-slate-300 mb-2">Subgroup ROC-AUC (2026 Out-of-Sample)</h4>
                <div className="space-y-2">
                  {surv.subgroups.map((sg) => (
                    <div key={sg.name} className="bg-[#0B0F17] border border-[#243044] rounded-lg p-2.5">
                      <div className="flex justify-between text-xs mb-1">
                        <span className="font-semibold text-slate-200">{sg.name} <span className="text-slate-500">({sg.n.toLocaleString()})</span></span>
                        <span className="font-mono font-bold text-[#00AEEF] tabular-nums">{sg.ens_auc.toFixed(4)} <span className="text-emerald-400">(+{sg.delta.toFixed(4)})</span></span>
                      </div>
                      <div className="h-2 bg-[#1B2434] rounded-full overflow-hidden flex">
                        <div className="h-full bg-slate-600" style={{ width: `${sg.base_auc * 100}%` }} title={`Baseline ${sg.base_auc}`} />
                        <div className="h-full bg-[#00AEEF]" style={{ width: `${sg.delta * 100}%` }} title={`Gain +${sg.delta}`} />
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div>
                <h4 className="text-xs font-bold uppercase text-slate-300 mb-2">Probability Calibration Bins (Mean ECE = {surv.ece_10bin})</h4>
                <div className="space-y-1.5">
                  {surv.calibration_bins.map((b) => (
                    <div key={b.bin} className="flex items-center gap-2 text-xs tabular-nums bg-[#0B0F17] px-2.5 py-1.5 rounded border border-[#243044]">
                      <span className="w-14 font-mono text-slate-400">{b.bin}</span>
                      <div className="flex-1 h-2 bg-[#1B2434] rounded-full overflow-hidden relative">
                        <div className="h-full bg-[#00AEEF]/60 rounded-full" style={{ width: `${b.emp * 100}%` }} />
                      </div>
                      <span className="w-24 text-right text-slate-300">Pred {(b.pred * 100).toFixed(1)}%</span>
                      <span className="w-24 text-right font-bold text-emerald-400">Emp {(b.emp * 100).toFixed(1)}%</span>
                      <span className="w-14 text-right text-slate-500">n={b.n}</span>
                    </div>
                  ))}
                </div>
                <p className="text-[11px] text-slate-500 mt-2">{surv.ece_note}</p>
              </div>
            </div>
          )}
        </div>

        {/* Panel 3: Data Reconciliation (1,741 -> 1,602) */}
        <div className="bg-[#131A26] border border-[#243044] rounded-xl overflow-hidden">
          <button
            onClick={() => toggle('reconciliation')}
            className="w-full px-4 py-3 flex items-center justify-between text-left hover:bg-[#1B2434]/50 cursor-pointer"
          >
            <div className="flex items-center gap-2">
              {openSection === 'reconciliation' ? <ChevronDown className="w-4 h-4 text-[#00AEEF]" /> : <ChevronRight className="w-4 h-4 text-slate-400" />}
              <Database className="w-4 h-4 text-slate-400" />
              <span className="text-sm font-bold text-slate-100">
                3. Complete GRID Data Reconciliation Audit (1,741 Official Games → 1,602 Modeled Games)
              </span>
            </div>
          </button>

          {openSection === 'reconciliation' && (
            <div className="px-4 pb-4 border-t border-[#243044] pt-3 overflow-x-auto">
              <table className="w-full text-xs text-left border-collapse tabular-nums">
                <thead>
                  <tr className="border-b border-[#243044] text-[10px] uppercase text-slate-400">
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
                    <tr key={r.stage} className={r.stage.includes('Final') ? 'bg-emerald-500/10 font-bold' : ''}>
                      <td className="py-2 pr-3 text-slate-100">{r.stage}</td>
                      <td className="py-2 px-2 text-right">{r.series}</td>
                      <td className="py-2 px-2 text-right">{r.games_total}</td>
                      <td className="py-2 px-2 text-right text-slate-400">{r.games_2025 ?? '—'}</td>
                      <td className="py-2 px-2 text-right text-slate-400">{r.games_2026 ?? '—'}</td>
                      <td className="py-2 pl-3 text-slate-400 font-normal">{r.note}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Panel 4: Honest Scientific Caveats & License Compliance */}
        <div className="bg-[#131A26] border border-[#243044] rounded-xl overflow-hidden">
          <button
            onClick={() => toggle('caveats')}
            className="w-full px-4 py-3 flex items-center justify-between text-left hover:bg-[#1B2434]/50 cursor-pointer"
          >
            <div className="flex items-center gap-2">
              {openSection === 'caveats' ? <ChevronDown className="w-4 h-4 text-[#00AEEF]" /> : <ChevronRight className="w-4 h-4 text-slate-400" />}
              <span className="text-sm font-bold text-slate-100">4. Scientific Methodology Caveats & GRID Data Compliance</span>
            </div>
          </button>

          {openSection === 'caveats' && (
            <div className="px-4 pb-4 border-t border-[#243044] pt-3 space-y-2">
              {audit.scientific_caveats.map((c, i) => (
                <div key={i} className="flex items-start gap-2 text-xs text-slate-300 bg-[#0B0F17] p-2.5 rounded-lg border border-[#243044]">
                  <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                  <span>{c}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
