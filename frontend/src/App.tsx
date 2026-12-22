import React, { useEffect, useState } from 'react';
import { Activity, BarChart3, Crosshair, Radio, Shield } from 'lucide-react';
import {
  analyzeDraftLive,
  checkBackendHealth,
  fetchAudit,
  fetchPresetDetail,
  fetchPresets,
  getLicenseNotice,
} from './api';
import { BacktestLab } from './components/BacktestLab';
import { CommandRoom } from './components/CommandRoom';
import { ScoutingBoard } from './components/ScoutingBoard';
import type { AuditSummary, PresetDetail, PresetMeta } from './types';

type Tab = 'command' | 'scouting' | 'audit';

export function App() {
  const [activeTab, setActiveTab] = useState<Tab>('command');
  const [backendMode, setBackendMode] = useState<'live' | 'demo'>('demo');
  const [presets, setPresets] = useState<PresetMeta[]>([]);
  const [activePresetId, setActivePresetId] = useState<string>('c9_fly_finals_2796222_g4_s9');
  const [presetDetail, setPresetDetail] = useState<PresetDetail | null>(null);
  const [audit, setAudit] = useState<AuditSummary | null>(null);

  useEffect(() => {
    (async () => {
      const mode = await checkBackendHealth();
      setBackendMode(mode);
      const [ps, aud] = await Promise.all([fetchPresets(), fetchAudit()]);
      setPresets(ps);
      setAudit(aud);
      const firstId = ps[0]?.id ?? 'c9_fly_finals_2796222_g4_s9';
      setActivePresetId(firstId);
      const det = await fetchPresetDetail(firstId);
      setPresetDetail(det);
    })();
  }, []);

  const handleSelectPreset = async (id: string) => {
    setActivePresetId(id);
    const det = await fetchPresetDetail(id);
    setPresetDetail(det);
  };

  const handleLiveRecompute = async (opts: {
    blueHasFirstPick: boolean;
    forcedOppResponse?: string[] | null;
    myPicksOverride?: Record<string, string>;
  }) => {
    if (!presetDetail) return null;
    return analyzeDraftLive({
      my_team_id: presetDetail.my_team.id,
      opp_team_id: presetDetail.opp_team.id,
      seq: presetDetail.preset.decision_seq,
      game_number: presetDetail.preset.game_number,
      my_wins: presetDetail.preset.c9_wins,
      opp_wins: presetDetail.preset.opp_wins,
      my_is_blue: presetDetail.my_team.side === 'blue',
      blue_has_first_pick: opts.blueHasFirstPick,
      locked_prior: presetDetail.locked_prior,
      bans_now: [...presetDetail.bans_my, ...presetDetail.bans_opp],
      my_picks_map: opts.myPicksOverride ?? presetDetail.my_picks_map,
      opp_picks_map: presetDetail.opp_picks_map,
      forced_opp_response: opts.forcedOppResponse ?? null,
      cutoff_date: presetDetail.preset.date,
      n_rollouts: 5000,
    });
  };

  return (
    <div className="min-h-screen bg-[#0B0F17] text-slate-100 flex flex-col">
      {/* TOP NAVIGATION HEADER */}
      <header className="sticky top-0 z-30 bg-[#0B0F17]/95 backdrop-blur border-b border-[#243044]">
        <div className="max-w-[1440px] mx-auto px-4 h-16 flex items-center justify-between gap-4">
          {/* Brand */}
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-lg bg-[#00AEEF]/15 border border-[#00AEEF]/50 flex items-center justify-center">
              <Shield className="w-5 h-5 text-[#00AEEF]" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="font-black tracking-tight text-base text-slate-100">FEARLESS COMMAND</span>
                <span className="hidden sm:inline text-[10px] font-bold px-2 py-0.5 rounded bg-[#131A26] border border-[#243044] text-slate-300">
                  GRID 728 Valid Series
                </span>
              </div>
              <div className="text-[11px] text-slate-400">Find the pick you can&apos;t afford to pass</div>
            </div>
          </div>

          {/* 3-Screen Navigation Tabs */}
          <nav className="flex items-center gap-1 bg-[#131A26] p-1 rounded-xl border border-[#243044]">
            <button
              onClick={() => setActiveTab('scouting')}
              className={`px-3 py-1.5 rounded-lg text-xs font-bold flex items-center gap-1.5 transition cursor-pointer ${
                activeTab === 'scouting' ? 'bg-[#00AEEF] text-[#0B0F17]' : 'text-slate-300 hover:text-white'
              }`}
            >
              <Crosshair className="w-3.5 h-3.5" /> Scouting Board
            </button>
            <button
              onClick={() => setActiveTab('command')}
              className={`px-3 py-1.5 rounded-lg text-xs font-bold flex items-center gap-1.5 transition cursor-pointer ${
                activeTab === 'command' ? 'bg-[#00AEEF] text-[#0B0F17]' : 'text-slate-300 hover:text-white'
              }`}
            >
              <Activity className="w-3.5 h-3.5" /> Fearless Command Room
            </button>
            <button
              onClick={() => setActiveTab('audit')}
              className={`px-3 py-1.5 rounded-lg text-xs font-bold flex items-center gap-1.5 transition cursor-pointer ${
                activeTab === 'audit' ? 'bg-[#00AEEF] text-[#0B0F17]' : 'text-slate-300 hover:text-white'
              }`}
            >
              <BarChart3 className="w-3.5 h-3.5" /> Backtest &amp; Audit Lab
            </button>
          </nav>

          {/* Runtime Mode Pill */}
          <div className="hidden md:flex items-center gap-2">
            <span
              className={`text-[11px] font-bold px-2.5 py-1 rounded-full border flex items-center gap-1.5 ${
                backendMode === 'live'
                  ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300'
                  : 'bg-sky-500/15 border-sky-500/40 text-sky-300'
              }`}
            >
              <Radio className="w-3 h-3" />
              {backendMode === 'live' ? 'LIVE LOCAL GRID ENGINE' : 'PUBLIC DEMO SNAPSHOT'}
            </span>
          </div>
        </div>
      </header>

      {/* MAIN VIEWPORT */}
      <main className="flex-1 max-w-[1440px] w-full mx-auto px-4 py-4">
        {!presetDetail || !audit ? (
          <div className="h-64 flex items-center justify-center text-sm text-slate-400">
            Loading FEARLESS COMMAND causal draft engine...
          </div>
        ) : activeTab === 'command' ? (
          <CommandRoom
            presetDetail={presetDetail}
            presets={presets}
            activePresetId={activePresetId}
            onSelectPreset={handleSelectPreset}
            backendMode={backendMode}
            onLiveRecompute={handleLiveRecompute}
          />
        ) : activeTab === 'scouting' ? (
          <ScoutingBoard
            scouting={presetDetail.scouting}
            presets={presets}
            activePresetId={activePresetId}
            onSelectPreset={handleSelectPreset}
            onLaunchDraft={() => setActiveTab('command')}
          />
        ) : (
          <BacktestLab audit={audit} />
        )}
      </main>

      {/* FOOTER: GRID License Notice */}
      <footer className="border-t border-[#243044] py-3 px-4 text-center text-[11px] text-slate-500">
        {getLicenseNotice()} · Cloud9 × JetBrains: Sky&apos;s The Limit Hackathon 2026 (Category 2: League of Legends) · Not endorsed by Riot Games.
      </footer>
    </div>
  );
}

export default App;
