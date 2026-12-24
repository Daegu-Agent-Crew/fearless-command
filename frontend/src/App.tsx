import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  BarChart3,
  Crosshair,
  Database,
  History,
  Layers,
  LayoutGrid,
  Radio,
  Shield,
  SlidersHorizontal,
  Swords,
  X,
} from 'lucide-react';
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
import { ComparePaths } from './components/ComparePaths';
import { CustomDraftBuilder } from './components/CustomDraftBuilder';
import { FearlessPool } from './components/FearlessPool';
import { ReviewScreen } from './components/ReviewScreen';
import { ScoutingBoard } from './components/ScoutingBoard';
import { SeriesDesk } from './components/SeriesDesk';
import type { AuditSummary, DraftAnalysis, PresetDetail, PresetMeta } from './types';

type Tab = 'desk' | 'custom' | 'scouting' | 'draft' | 'pool' | 'review' | 'checks';

export function App() {
  const [activeTab, setActiveTab] = useState<Tab>('draft');
  const [showComparePaths, setShowComparePaths] = useState(false);
  const [backendMode, setBackendMode] = useState<'live' | 'demo'>('demo');
  const [presets, setPresets] = useState<PresetMeta[]>([]);
  const [activePresetId, setActivePresetId] = useState<string>('c9_fly_finals_2796222_g4_s9');
  const [presetDetail, setPresetDetail] = useState<PresetDetail | null>(null);
  const [analysis, setAnalysis] = useState<DraftAnalysis | null>(null);
  const [audit, setAudit] = useState<AuditSummary | null>(null);

  // Synchronized practice state across Draft room, Fearless pool, and Review
  const [selectedChamp, setSelectedChamp] = useState<string>('Corki');
  const [practicePick, setPracticePick] = useState<string | null>(null);
  const [hasDecided, setHasDecided] = useState<boolean>(false);
  const [blueFirstPick, setBlueFirstPick] = useState<boolean>(true);
  const [simulatingReply, setSimulatingReply] = useState<boolean>(false);
  const [simError, setSimError] = useState<string | null>(null);

  const hydratePreset = (det: PresetDetail) => {
    setPresetDetail(det);
    setAnalysis(det.analysis);
    setSelectedChamp(det.analysis.recommendations[0]?.champion ?? det.preset.recommended_pick);
    setPracticePick(null);
    setHasDecided(false);
    setBlueFirstPick(det.blue_has_first_pick);
    setShowComparePaths(false);
    setSimError(null);
  };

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
      hydratePreset(det);
    })();
  }, []);

  const handleSelectPreset = async (id: string) => {
    setActivePresetId(id);
    const det = await fetchPresetDetail(id);
    hydratePreset(det);
  };

  const handleResumeDraft = async (id: string) => {
    if (id !== activePresetId) {
      await handleSelectPreset(id);
    }
    setShowComparePaths(false);
    setActiveTab('draft');
  };

  const handleScoutOpponent = async (id: string) => {
    if (id !== activePresetId) {
      await handleSelectPreset(id);
    }
    setActiveTab('scouting');
  };

  const runLiveAnalyze = async (opts: {
    blueHasFirstPick: boolean;
    focusCandidate?: string | null;
    forcedOppResponse?: string[] | null;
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
      my_picks_map: presetDetail.my_picks_map,
      opp_picks_map: presetDetail.opp_picks_map,
      forced_opp_response: opts.forcedOppResponse ?? null,
      focus_candidate: opts.focusCandidate ?? null,
      revisit_champion: presetDetail.preset.revisit_champion ?? null,
      cutoff_date: presetDetail.preset.date,
      n_rollouts: 5000,
    });
  };

  const handleToggleFirstSelection = async () => {
    const nextVal = !blueFirstPick;
    setBlueFirstPick(nextVal);
    if (backendMode === 'live') {
      setSimulatingReply(true);
      setSimError(null);
      try {
        const updated = await runLiveAnalyze({ blueHasFirstPick: nextVal, focusCandidate: selectedChamp });
        if (updated) setAnalysis(updated);
      } catch (err) {
        setSimError(
          err instanceof Error
            ? err.message
            : 'Live simulation requires local GRID cache (python backend/build_cache.py). Showing saved analysis.',
        );
      } finally {
        setSimulatingReply(false);
      }
    }
  };

  const handleSimulateReply = async (champ: string) => {
    if (backendMode !== 'live') {
      setSimError(
        'Live simulation requires local GRID cache (python backend/build_cache.py). Showing saved analysis.',
      );
      return;
    }
    setSimulatingReply(true);
    setSimError(null);
    try {
      const updated = await runLiveAnalyze({ blueHasFirstPick: blueFirstPick, focusCandidate: champ });
      if (updated) setAnalysis(updated);
    } catch (err) {
      setSimError(
        err instanceof Error
          ? err.message
          : 'Live simulation requires local GRID cache (python backend/build_cache.py). Showing saved analysis.',
      );
    } finally {
      setSimulatingReply(false);
    }
  };

  const handleLockDecision = (champ: string) => {
    setPracticePick(champ);
    setHasDecided(true);
    setShowComparePaths(false);
    setActiveTab('review');
  };

  const navItems: { id: Tab; label: string; icon: React.ReactNode }[] = [
    { id: 'desk', label: 'Series desk', icon: <LayoutGrid className="w-3.5 h-3.5" /> },
    { id: 'custom', label: 'Custom draft', icon: <SlidersHorizontal className="w-3.5 h-3.5" /> },
    { id: 'scouting', label: 'Scouting', icon: <Crosshair className="w-3.5 h-3.5" /> },
    { id: 'draft', label: 'Draft room', icon: <Swords className="w-3.5 h-3.5" /> },
    { id: 'pool', label: 'Fearless pool', icon: <Layers className="w-3.5 h-3.5" /> },
    { id: 'review', label: 'Review', icon: <History className="w-3.5 h-3.5" /> },
    { id: 'checks', label: 'Model checks', icon: <BarChart3 className="w-3.5 h-3.5" /> },
  ];

  return (
    <div className="min-h-screen bg-[#0B0F17] text-slate-100 flex flex-col">
      {/* SLEEK 6-TAB TOP NAVIGATION BAR (Matches PDF 1920x1080 Design System) */}
      <header className="sticky top-0 z-30 bg-[#0B0F17]/95 backdrop-blur border-b border-[#243044]">
        <div className="max-w-[1440px] mx-auto px-4 h-15 flex items-center justify-between gap-3">
          {/* Brand */}
          <button
            onClick={() => { setShowComparePaths(false); setActiveTab('desk'); }}
            className="flex items-center gap-2.5 cursor-pointer shrink-0"
          >
            <div className="w-8 h-8 rounded-lg bg-[#00AEEF]/15 border border-[#00AEEF]/50 flex items-center justify-center">
              <Shield className="w-4 h-4 text-[#00AEEF]" />
            </div>
            <span className="font-black tracking-tight text-sm sm:text-base text-slate-100">
              FEARLESS <span className="text-[#00AEEF]">COMMAND</span>
            </span>
          </button>

          {/* 6 Tabs */}
          <nav className="flex items-center gap-0.5 overflow-x-auto no-scrollbar">
            {navItems.map((item) => {
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => {
                    setShowComparePaths(false);
                    setActiveTab(item.id);
                  }}
                  className={`px-3 py-2 text-xs font-semibold flex items-center gap-1.5 border-b-2 transition whitespace-nowrap cursor-pointer ${
                    active
                      ? 'border-[#00AEEF] text-[#00AEEF] bg-[#00AEEF]/8'
                      : 'border-transparent text-slate-400 hover:text-slate-100'
                  }`}
                >
                  {item.icon}
                  {item.label}
                </button>
              );
            })}
          </nav>

          {/* Right Runtime Mode Badge */}
          <div className="hidden lg:flex items-center shrink-0">
            <span
              className={`text-[11px] font-bold px-2.5 py-1 rounded-lg border flex items-center gap-1.5 ${
                backendMode === 'live'
                  ? 'bg-emerald-500/12 border-emerald-500/40 text-emerald-300'
                  : 'bg-[#131A26] border-[#243044] text-slate-300'
              }`}
            >
              {backendMode === 'live' ? <Radio className="w-3 h-3" /> : <Database className="w-3 h-3 text-slate-400" />}
              {backendMode === 'live' ? 'LIVE GRID ENGINE' : 'SAVED ANALYSIS'}
            </span>
          </div>
        </div>
      </header>

      {/* MAIN VIEWPORT */}
      <main className="flex-1 max-w-[1440px] w-full mx-auto px-4 py-4">
        {simError && (
          <div
            role="alert"
            className="mb-4 flex items-center justify-between gap-3 rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200"
          >
            <div className="flex items-center gap-2.5 min-w-0">
              <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
              <span className="leading-snug">{simError}</span>
            </div>
            <button
              type="button"
              onClick={() => setSimError(null)}
              aria-label="Dismiss simulation notice"
              className="rounded-md p-1 text-amber-300/80 hover:bg-amber-500/20 hover:text-amber-100 transition cursor-pointer shrink-0"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        )}
        {!presetDetail || !analysis || !audit ? (
          <div className="h-64 flex items-center justify-center text-sm text-slate-400">
            Loading FEARLESS COMMAND causal draft workbench...
          </div>
        ) : activeTab === 'desk' ? (
          <SeriesDesk
            presets={presets}
            activePresetId={activePresetId}
            activePresetDetail={presetDetail}
            onSelectPreset={handleSelectPreset}
            onResumeDraft={handleResumeDraft}
            onScoutOpponent={handleScoutOpponent}
            onOpenCustomDraft={() => {
              setShowComparePaths(false);
              setActiveTab('custom');
            }}
          />
        ) : activeTab === 'custom' ? (
          <CustomDraftBuilder
            backendMode={backendMode}
            presetDetail={presetDetail}
            onOpenDraftRoom={() => {
              setShowComparePaths(false);
              setActiveTab('draft');
            }}
          />
        ) : activeTab === 'scouting' ? (
          <ScoutingBoard
            presetDetail={presetDetail}
            presets={presets}
            activePresetId={activePresetId}
            onSelectPreset={handleSelectPreset}
            onOpenDraftRoom={() => { setShowComparePaths(false); setActiveTab('draft'); }}
          />
        ) : activeTab === 'draft' ? (
          showComparePaths ? (
            <ComparePaths
              presetDetail={presetDetail}
              analysis={analysis}
              onReturnToDraft={() => setShowComparePaths(false)}
            />
          ) : (
            <CommandRoom
              presetDetail={presetDetail}
              analysis={analysis}
              selectedChamp={selectedChamp}
              onSelectChamp={setSelectedChamp}
              onLockDecision={handleLockDecision}
              onOpenComparePaths={() => setShowComparePaths(true)}
              onSimulateReply={handleSimulateReply}
              simulatingReply={simulatingReply}
              blueFirstPick={blueFirstPick}
              onToggleFirstSelection={handleToggleFirstSelection}
              backendMode={backendMode}
            />
          )
        ) : activeTab === 'pool' ? (
          <FearlessPool
            presetDetail={presetDetail}
            selectedChamp={selectedChamp}
            onCheckAnotherPick={() => { setShowComparePaths(false); setActiveTab('draft'); }}
          />
        ) : activeTab === 'review' ? (
          <ReviewScreen
            presetDetail={presetDetail}
            practicePick={practicePick}
            hasDecided={hasDecided}
            onReplayFromTurn={() => {
              setHasDecided(false);
              setPracticePick(null);
              setShowComparePaths(false);
              setActiveTab('draft');
            }}
            onGoToDraft={() => { setShowComparePaths(false); setActiveTab('draft'); }}
          />
        ) : (
          <BacktestLab audit={audit} />
        )}
      </main>

      {/* FOOTER */}
      <footer className="border-t border-[#243044] py-3 px-4 text-center text-[11px] text-slate-500">
        {getLicenseNotice()} · Cloud9 × JetBrains: Sky&apos;s The Limit Hackathon 2026 (Category 2: League of Legends) · Champion assets © Riot Games · Not endorsed by Riot Games.
      </footer>
    </div>
  );
}

export default App;
