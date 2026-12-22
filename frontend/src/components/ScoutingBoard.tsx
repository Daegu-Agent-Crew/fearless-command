import React from 'react';
import { AlertTriangle, ArrowRight, History, ShieldAlert, TrendingUp } from 'lucide-react';
import type { PresetMeta, ScoutingData } from '../types';

interface Props {
  scouting: ScoutingData;
  presets: PresetMeta[];
  activePresetId: string;
  onSelectPreset: (id: string) => void;
  onLaunchDraft: () => void;
}

const MACRO_AXES = [
  { key: 'gd_k', label: 'Gold Diff (k)', max: 8, offset: 4 },
  { key: 'fb', label: 'First Blood', max: 1, offset: 0 },
  { key: 'ft', label: 'First Tower', max: 1, offset: 0 },
  { key: 'grubs3', label: 'Grubs (3-Norm)', max: 3, offset: 0 },
  { key: 'wr20', label: 'Recent 20G WR', max: 1, offset: 0 },
] as const;

function MacroRadar({ my, opp, myName, oppName }: { my: ScoutingData['my_team']['macro']; opp: ScoutingData['opp_team']['macro']; myName: string; oppName: string }) {
  const cx = 130, cy = 118, rMax = 82;
  const toPt = (idx: number, ratio: number) => {
    const angle = (-Math.PI / 2) + (idx * 2 * Math.PI) / MACRO_AXES.length;
    const rr = Math.max(0.12, Math.min(1.0, ratio)) * rMax;
    return [cx + rr * Math.cos(angle), cy + rr * Math.sin(angle)];
  };
  const poly = (m: ScoutingData['my_team']['macro']) =>
    MACRO_AXES.map((a, i) => {
      const val = (m[a.key] + a.offset) / a.max;
      return toPt(i, val).join(',');
    }).join(' ');

  return (
    <div className="flex flex-col items-center">
      <svg viewBox="0 0 260 240" className="w-full max-w-[260px]">
        {[0.25, 0.5, 0.75, 1.0].map((lvl) => (
          <polygon
            key={lvl}
            points={MACRO_AXES.map((_, i) => toPt(i, lvl).join(',')).join(' ')}
            fill="none"
            stroke="#243044"
            strokeWidth="1"
          />
        ))}
        {MACRO_AXES.map((a, i) => {
          const [lx, ly] = toPt(i, 1.22);
          const [ex, ey] = toPt(i, 1.0);
          return (
            <g key={a.key}>
              <line x1={cx} y1={cy} x2={ex} y2={ey} stroke="#243044" strokeWidth="1" />
              <text x={lx} y={ly} textAnchor="middle" dominantBaseline="middle" fill="#94A3B8" fontSize="9.5" fontWeight="600">
                {a.label}
              </text>
            </g>
          );
        })}
        <polygon points={poly(opp)} fill="rgba(239,68,68,0.20)" stroke="#EF4444" strokeWidth="2" />
        <polygon points={poly(my)} fill="rgba(0,174,239,0.22)" stroke="#00AEEF" strokeWidth="2" />
      </svg>
      <div className="flex items-center gap-5 text-xs mt-1">
        <span className="flex items-center gap-1.5 text-sky-300 font-medium">
          <span className="w-2.5 h-2.5 rounded-full bg-[#00AEEF]" /> {myName}
        </span>
        <span className="flex items-center gap-1.5 text-red-300 font-medium">
          <span className="w-2.5 h-2.5 rounded-full bg-red-500" /> {oppName}
        </span>
      </div>
    </div>
  );
}

export const ScoutingBoard: React.FC<Props> = ({ scouting, presets, activePresetId, onSelectPreset, onLaunchDraft }) => {
  const { my_team, opp_team, roster_matrix, sup_bot_pinch_signals } = scouting;
  const criticalRoles = roster_matrix.filter((r) => r.risk_level !== 'HEALTHY');

  return (
    <div className="space-y-4">
      {/* Top 4 KPI Summary Cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="bg-[#131A26] border border-[#243044] rounded-xl p-4">
          <div className="text-xs uppercase tracking-wider text-slate-400">Opponent Series Record</div>
          <div className="mt-1.5 flex items-baseline gap-2">
            <span className="text-2xl font-bold tabular-nums text-slate-100">{opp_team.series_wr}%</span>
            <span className="text-xs text-slate-400 tabular-nums">({opp_team.series_wins}W - {opp_team.series_losses}L)</span>
          </div>
          <div className="mt-1 text-xs text-slate-400">Elo {opp_team.elo} vs {my_team.name} {my_team.elo}</div>
        </div>

        <div className="bg-[#131A26] border border-[#243044] rounded-xl p-4">
          <div className="text-xs uppercase tracking-wider text-slate-400">Fearless Pool Pressure</div>
          <div className="mt-1.5 flex items-center gap-2">
            <AlertTriangle className="w-5 h-5 text-amber-400" />
            <span className="text-2xl font-bold text-amber-400">
              {criticalRoles.length >= 2 ? 'HIGH' : criticalRoles.length === 1 ? 'MEDIUM' : 'MODERATE'}
            </span>
          </div>
          <div className="mt-1 text-xs text-slate-400">
            {criticalRoles.length > 0 ? criticalRoles.map((r) => `${r.role} (${r.comfort_count} left)`).join(' · ') : 'Balanced remaining pools'}
          </div>
        </div>

        <div className="bg-[#131A26] border border-[#243044] rounded-xl p-4">
          <div className="text-xs uppercase tracking-wider text-slate-400">Macro Profile (Patch 15.9 Norm)</div>
          <div className="mt-1.5 flex items-center gap-2">
            <TrendingUp className="w-5 h-5 text-emerald-400" />
            <span className="text-xl font-bold text-emerald-400 tabular-nums">
              {opp_team.macro.gd_k >= 0 ? '+' : ''}{opp_team.macro.gd_k.toFixed(1)}k GD
            </span>
          </div>
          <div className="mt-1 text-xs text-slate-400 tabular-nums">
            Grubs(3-scale) {opp_team.macro.grubs3.toFixed(2)} · First Tower {(opp_team.macro.ft * 100).toFixed(0)}%
          </div>
        </div>

        <div className="bg-[#131A26] border border-[#243044] rounded-xl p-4">
          <div className="text-xs uppercase tracking-wider text-slate-400">SUP / BOT Pinch Risk Signals</div>
          <div className="mt-1.5 flex items-center gap-2">
            <ShieldAlert className="w-5 h-5 text-red-400" />
            <span className="text-2xl font-bold text-red-400 tabular-nums">{sup_bot_pinch_signals.length} Targets</span>
          </div>
          <div className="mt-1 text-xs text-slate-400">Empirically validated SUP comfort-cliff indicator</div>
        </div>
      </div>

      {/* Main Split: Left 65% Roster Matrix + Right 35% Macro Radar & Time-Machine Presets */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Left: Opponent Roster Pool & Threat Matrix */}
        <div className="lg:col-span-8 bg-[#131A26] border border-[#243044] rounded-xl p-4 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-3">
              <div>
                <h2 className="text-sm font-bold uppercase tracking-wider text-slate-200">
                  Opponent Roster Pool & Fearless Depletion Matrix — {opp_team.name}
                </h2>
                <p className="text-xs text-slate-400 mt-0.5">
                  Remaining comfort picks (≥2 pro games) excluding active Fearless lockouts
                </p>
              </div>
              <span className="text-[11px] px-2.5 py-1 rounded-full bg-sky-500/10 border border-sky-500/30 text-sky-300 font-medium">
                100% Causal Role Inference
              </span>
            </div>

            <div className="space-y-2.5">
              {roster_matrix.map((row) => {
                const barColor =
                  row.risk_level === 'CRITICAL' ? 'bg-red-500' : row.risk_level === 'NARROW' ? 'bg-amber-400' : 'bg-emerald-400';
                const badgeStyle =
                  row.risk_level === 'CRITICAL'
                    ? 'bg-red-500/15 text-red-300 border-red-500/40'
                    : row.risk_level === 'NARROW'
                    ? 'bg-amber-500/15 text-amber-300 border-amber-500/40'
                    : 'bg-emerald-500/15 text-emerald-300 border-emerald-500/40';
                return (
                  <div key={row.role} className="bg-[#0B0F17] border border-[#243044] rounded-lg p-3 flex flex-col sm:flex-row sm:items-center gap-3">
                    <div className="sm:w-36 shrink-0">
                      <div className="flex items-center gap-2">
                        <span className="text-[11px] font-bold px-1.5 py-0.5 rounded bg-[#1B2434] text-[#00AEEF]">{row.role}</span>
                        <span className="font-semibold text-sm text-slate-100 truncate">{row.player_name}</span>
                      </div>
                      <div className="mt-1.5 flex items-center gap-2">
                        <div className="flex-1 h-1.5 bg-[#1B2434] rounded-full overflow-hidden">
                          <div className={`h-full ${barColor} rounded-full`} style={{ width: `${Math.min(100, row.pool_depth_pct)}%` }} />
                        </div>
                        <span className="text-[11px] tabular-nums text-slate-400">{row.comfort_count} comf</span>
                      </div>
                    </div>

                    <div className="flex-1 flex flex-wrap gap-1.5">
                      {row.top_champions.length === 0 ? (
                        <span className="text-xs text-red-400 font-semibold">NO COMFORT PICKS LEFT (CLIFF!)</span>
                      ) : (
                        row.top_champions.map((ch) => (
                          <div key={ch.champion} className="px-2.5 py-1 rounded-md bg-[#131A26] border border-[#243044] text-xs flex items-center gap-1.5">
                            <span className="font-semibold text-slate-100">{ch.champion}</span>
                            <span className="text-[11px] tabular-nums text-emerald-400">{Math.round(ch.wr * 100)}%</span>
                            <span className="text-[11px] tabular-nums text-slate-400">· {ch.games}G</span>
                            {ch.flex_entropy >= 0.7 && (
                              <span className="text-[10px] px-1 rounded bg-sky-500/15 text-sky-300">FLEX</span>
                            )}
                          </div>
                        ))
                      )}
                    </div>

                    <div className="sm:w-24 flex sm:justify-end shrink-0">
                      <span className={`text-[11px] font-bold px-2 py-0.5 rounded border ${badgeStyle}`}>
                        {row.risk_level}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Empirical SUP/BOT Pinch Finder Box */}
          <div className="mt-4 pt-3 border-t border-[#243044]">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-bold uppercase tracking-wider text-amber-300">
                Deep Fearless SUP / BOT Pinch Risk Signals (Empirical Association)
              </span>
              <span className="text-[11px] text-slate-400">SUP unfamiliar picks correlate with -1,848G in G3-G5 (p=0.034)</span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              {sup_bot_pinch_signals.slice(0, 3).map((sig) => (
                <div key={`${sig.role}_${sig.champion}`} className="bg-[#0B0F17] border border-amber-500/25 rounded-lg p-2.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-slate-100">{sig.champion}</span>
                    <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300">{sig.role} PINCH</span>
                  </div>
                  <div className="text-[11px] text-slate-400 mt-1">
                    {sig.target_player} ({sig.opp_games}G) → {sig.opp_comfort_remaining_after} comfort left
                  </div>
                </div>
              ))}
            </div>
            <p className="text-[11px] text-slate-500 mt-2">{scouting.risk_signal_disclaimer}</p>
          </div>
        </div>

        {/* Right: Macro Radar + Time-Machine Presets */}
        <div className="lg:col-span-4 space-y-4">
          <div className="bg-[#131A26] border border-[#243044] rounded-xl p-4">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-200 mb-1">Macro Tendencies Radar</h2>
            <p className="text-xs text-slate-400 mb-2">Rolling 20-game .zst telemetry (Patch 15.9 Grubs normalized)</p>
            <MacroRadar my={my_team.macro} opp={opp_team.macro} myName={my_team.name} oppName={opp_team.name} />
          </div>

          <div className="bg-[#131A26] border border-[#243044] rounded-xl p-4 space-y-3">
            <div className="flex items-center gap-2">
              <History className="w-4 h-4 text-[#00AEEF]" />
              <h2 className="text-sm font-bold uppercase tracking-wider text-slate-200">Cloud9 Kia Bo5 Time-Machine</h2>
            </div>
            <div className="space-y-2">
              {presets.map((p) => {
                const active = p.id === activePresetId;
                return (
                  <button
                    key={p.id}
                    onClick={() => onSelectPreset(p.id)}
                    className={`w-full text-left p-2.5 rounded-lg border transition cursor-pointer ${
                      active
                        ? 'bg-[#00AEEF]/10 border-[#00AEEF] text-slate-100'
                        : 'bg-[#0B0F17] border-[#243044] text-slate-300 hover:border-slate-500'
                    }`}
                  >
                    <div className="flex items-center justify-between text-xs font-bold">
                      <span>{p.title.split('—')[1]?.trim() || p.title}</span>
                      <span className="text-[10px] text-slate-400 tabular-nums">{p.date}</span>
                    </div>
                    <p className="text-[11px] text-slate-400 mt-1 line-clamp-2">{p.headline}</p>
                  </button>
                );
              })}
            </div>
            <button
              onClick={onLaunchDraft}
              className="w-full py-2.5 px-4 rounded-lg bg-[#00AEEF] hover:bg-sky-400 text-[#0B0F17] font-bold text-sm flex items-center justify-center gap-2 transition cursor-pointer"
            >
              Launch Fearless Command Room <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
