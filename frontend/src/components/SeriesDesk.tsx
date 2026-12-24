import React, { useMemo, useState } from 'react';
import { ArrowRight, ArrowUpRight, Crosshair, Search, SlidersHorizontal, Sparkles, X } from 'lucide-react';
import type { PresetDetail, PresetMeta } from '../types';
import { ChampSplashBg } from './ChampArt';

interface Props {
  presets: PresetMeta[];
  activePresetId: string;
  activePresetDetail: PresetDetail;
  onSelectPreset: (id: string) => void;
  onResumeDraft: (id: string) => void;
  onScoutOpponent: (id: string) => void;
  onOpenCustomDraft: () => void;
}

function formatEventLabel(title: string): string {
  const beforeDash = title.split('—')[0]?.trim() || title;
  if (beforeDash.includes('Split')) {
    return beforeDash.replace(/\s+(Split\s+\d+)/i, ' · $1');
  }
  return beforeDash;
}

function formatMatchupTitle(title: string): string {
  const afterDash = title.includes('—') ? title.split('—')[1] : title;
  const withoutParen = afterDash.split('(')[0]?.trim() || afterDash.trim();
  return withoutParen.replace(/Cloud9\s+Kia/gi, 'C9').replace(/Cloud9/gi, 'C9');
}

function formatHeroTeamName(name: string): string {
  if (/cloud9/i.test(name)) return 'CLOUD9';
  return name.trim().toUpperCase();
}

function getScenarioSubtitle(preset: PresetMeta): string {
  if (preset.id.includes('2796222')) return 'Two picks before our next turn';
  if (preset.id.includes('2796218')) return 'Forty champions locked';
  if (preset.id.includes('2825047')) return 'Deciding game against 100T';
  return preset.practice_prompt || preset.headline;
}

function getCurrentPickSlot(detail: PresetDetail): string {
  const match = detail.turn_timeline?.find((t) => t.seq === detail.preset.decision_seq);
  if (match?.slot_label) return match.slot_label;
  const sideChar = detail.my_team.side?.toLowerCase() === 'blue' ? 'B' : 'R';
  if (detail.preset.decision_seq === 9) return `${sideChar}2`;
  if (detail.preset.decision_seq === 7) return `${sideChar}1`;
  return `P${detail.preset.decision_seq}`;
}

export const SeriesDesk: React.FC<Props> = ({
  presets,
  activePresetId,
  activePresetDetail,
  onSelectPreset,
  onResumeDraft,
  onScoutOpponent,
  onOpenCustomDraft,
}) => {
  const [searchQuery, setSearchQuery] = useState('');

  const filteredPresets = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return presets;
    return presets.filter((p) => {
      const searchable = [
        p.title,
        formatMatchupTitle(p.title),
        p.date,
        getScenarioSubtitle(p),
        `game ${p.game_number}`,
        `g${p.game_number}`,
      ]
        .join(' ')
        .toLowerCase();
      return searchable.includes(q);
    });
  }, [presets, searchQuery]);

  const activePreset = activePresetDetail.preset;
  const heroEvent = formatEventLabel(activePreset.title);
  const myHeroName = formatHeroTeamName(activePresetDetail.my_team.name);
  const oppHeroName = formatHeroTeamName(activePresetDetail.opp_team.name);
  const sideLabel =
    activePresetDetail.my_team.side?.toLowerCase() === 'blue' ? 'Blue side' : 'Red side';
  const pickSlot = getCurrentPickSlot(activePresetDetail);
  const lockedCount =
    activePresetDetail.locked_prior?.length ?? Math.max(0, (activePreset.game_number - 1) * 10);
  const heroPrompt =
    activePreset.practice_prompt ||
    activePreset.headline ||
    'Review the Fearless board before Cloud9 locks its pick.';

  return (
    <div className="space-y-6">
      {/* Header Row */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-black tracking-tight text-slate-100">
            Series desk
          </h1>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="relative flex-1 sm:flex-initial sm:w-64">
            <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Find a team"
              aria-label="Find a team"
              className="w-full pl-9 pr-8 py-2 rounded-xl bg-[#131A26] border border-[#243044] text-sm text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-[#00AEEF] transition"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => setSearchQuery('')}
                aria-label="Clear search"
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200 cursor-pointer"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          <button
            type="button"
            onClick={onOpenCustomDraft}
            className="px-4 py-2 rounded-xl bg-[#131A26] hover:bg-[#1A2436] border border-[#243044] hover:border-[#00AEEF]/60 text-slate-100 font-semibold text-sm inline-flex items-center gap-1.5 transition cursor-pointer"
          >
            <SlidersHorizontal className="w-4 h-4 text-[#00AEEF]" />
            Custom draft
          </button>

          <button
            type="button"
            onClick={() => onResumeDraft(activePresetId)}
            className="px-4 py-2 rounded-xl bg-[#00AEEF] hover:bg-sky-400 text-[#0B0F17] font-bold text-sm inline-flex items-center gap-1.5 shadow-sm shadow-[#00AEEF]/20 transition cursor-pointer"
          >
            Resume active
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Hero Featured Replay Banner */}
      <section className="rounded-2xl overflow-hidden border border-[#243044] bg-[#131A26] relative min-h-[280px] flex flex-col justify-between">
        <ChampSplashBg
          name={activePreset.featured_champ || 'Ashe'}
          overlayClassName="from-[#0B0F17] via-[#0B0F17]/90 to-[#0B0F17]/25"
        />

        <div className="relative z-10 p-6 sm:p-8 lg:p-10 max-w-2xl flex flex-col gap-5">
          {/* Eyebrow Pill */}
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#0B0F17]/80 border border-[#243044] text-[11px] font-bold uppercase tracking-wider text-slate-200 backdrop-blur-sm">
              <Sparkles className="w-3 h-3 text-[#00AEEF]" />
              FEATURED REPLAY · {heroEvent}
            </span>
          </div>

          {/* Matchup Title */}
          <div>
            <h2 className="text-3xl sm:text-5xl font-black tracking-tight leading-[1.02] flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <span className="text-white">{myHeroName}</span>
              <span className="text-[#00AEEF]">VS</span>
              <span className="text-white">{oppHeroName}</span>
            </h2>
            <p className="mt-3 text-sm sm:text-base text-slate-300 leading-relaxed max-w-xl">
              {heroPrompt}
            </p>
          </div>

          {/* Crisp Metadata Strip */}
          <div className="flex flex-wrap items-center gap-y-1.5 text-xs sm:text-sm font-semibold text-slate-200 tabular-nums">
            <span>Game {activePreset.game_number}</span>
            <span className="mx-2.5 text-[#243044]">|</span>
            <span>{sideLabel}</span>
            <span className="mx-2.5 text-[#243044]">|</span>
            <span className="text-[#00AEEF]">Pick {pickSlot}</span>
            <span className="mx-2.5 text-[#243044]">|</span>
            <span>{lockedCount} champions locked</span>
          </div>

          {/* Action Buttons */}
          <div className="flex flex-wrap items-center gap-3 pt-1">
            <button
              type="button"
              onClick={() => onResumeDraft(activePreset.id)}
              className="px-5 py-2.5 rounded-xl bg-[#00AEEF] hover:bg-sky-400 text-[#0B0F17] font-bold text-sm inline-flex items-center gap-2 shadow-lg shadow-[#00AEEF]/20 transition cursor-pointer"
            >
              Resume draft
              <ArrowRight className="w-4 h-4" />
            </button>

            <button
              type="button"
              onClick={() => onScoutOpponent(activePreset.id)}
              className="px-5 py-2.5 rounded-xl bg-[#0B0F17]/80 hover:bg-[#131A26] border border-[#243044] hover:border-slate-400 text-slate-100 font-semibold text-sm inline-flex items-center gap-2 backdrop-blur-sm transition cursor-pointer"
            >
              <Crosshair className="w-4 h-4 text-[#00AEEF]" />
              Scout {activePresetDetail.opp_team.name}
            </button>
          </div>
        </div>
      </section>

      {/* Practice Scenarios Section */}
      <section className="space-y-3.5">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-base font-bold tracking-tight text-slate-100">
            Practice scenarios
          </h3>
          <span className="text-xs font-medium text-slate-400 tabular-nums">
            {filteredPresets.length === presets.length
              ? `${presets.length} saved matches`
              : `${filteredPresets.length} of ${presets.length} matches`}
          </span>
        </div>

        {filteredPresets.length === 0 ? (
          <div className="rounded-2xl border border-[#243044] bg-[#131A26] p-8 text-center">
            <p className="text-sm text-slate-300">
              No saved scenarios match &ldquo;{searchQuery}&rdquo;.
            </p>
            <button
              type="button"
              onClick={() => setSearchQuery('')}
              className="mt-3 px-3.5 py-1.5 rounded-lg bg-[#0B0F17] border border-[#243044] hover:border-[#00AEEF] text-xs font-semibold text-slate-200 transition cursor-pointer"
            >
              Clear filter
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {filteredPresets.map((p) => {
              const isActive = p.id === activePresetId;
              const matchupTitle = formatMatchupTitle(p.title);
              const subtitle = getScenarioSubtitle(p);
              const turnLabel = `Turn ${String(p.decision_seq).padStart(2, '0')} / 20`;

              return (
                <div
                  key={p.id}
                  role="button"
                  tabIndex={0}
                  onClick={() => onResumeDraft(p.id)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      onResumeDraft(p.id);
                    }
                  }}
                  className={[
                    'group relative rounded-2xl overflow-hidden border min-h-[196px] p-5 flex flex-col justify-between text-left transition cursor-pointer bg-[#131A26]',
                    isActive
                      ? 'border-[#00AEEF] ring-1 ring-[#00AEEF]/35'
                      : 'border-[#243044] hover:border-slate-400/80',
                  ].join(' ')}
                >
                  <ChampSplashBg
                    name={p.featured_champ || 'Corki'}
                    overlayClassName="from-[#0B0F17] via-[#0B0F17]/85 to-[#0B0F17]/30"
                  />

                  {/* Top Pills */}
                  <div className="relative z-10 flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <span className="px-2 py-0.5 rounded-md bg-[#00AEEF]/15 border border-[#00AEEF]/40 text-[11px] font-bold text-[#00AEEF] tabular-nums">
                        G{p.game_number}
                      </span>
                      <span className="px-2 py-0.5 rounded-md bg-[#0B0F17]/80 border border-[#243044] text-[11px] font-medium text-slate-300 tabular-nums">
                        {p.date}
                      </span>
                    </div>

                    {isActive ? (
                      <span className="px-2 py-0.5 rounded-full bg-[#00AEEF]/15 border border-[#00AEEF]/40 text-[10px] font-bold uppercase tracking-wider text-[#00AEEF]">
                        Active
                      </span>
                    ) : (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onSelectPreset(p.id);
                        }}
                        className="opacity-0 group-hover:opacity-100 focus:opacity-100 px-2 py-0.5 rounded-md bg-[#0B0F17]/85 border border-[#243044] hover:border-[#00AEEF] text-[10px] font-semibold text-slate-200 transition cursor-pointer"
                      >
                        Preview
                      </button>
                    )}
                  </div>

                  {/* Title & Subtitle */}
                  <div className="relative z-10 my-4">
                    <h4 className="text-lg font-extrabold tracking-tight text-white group-hover:text-[#00AEEF] transition-colors">
                      {matchupTitle}
                    </h4>
                    <p className="mt-1 text-xs text-slate-300 line-clamp-2 leading-relaxed">
                      {subtitle}
                    </p>
                  </div>

                  {/* Bottom Footer */}
                  <div className="relative z-10 flex items-center justify-between pt-2.5 border-t border-white/10">
                    <span className="text-xs font-semibold text-slate-300 tabular-nums">
                      {turnLabel}
                    </span>
                    <span className="inline-flex items-center justify-center w-7 h-7 rounded-lg bg-[#0B0F17]/80 border border-[#243044] text-slate-300 group-hover:border-[#00AEEF] group-hover:text-[#00AEEF] transition">
                      <ArrowUpRight className="w-4 h-4" />
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Subtle Bottom Note */}
      <div className="pt-2 border-t border-[#243044]/70 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs text-slate-400">
        <p>
          Each scenario opens before Cloud9 makes its pick. Reveal the historical choice after you
          decide.
        </p>
        <span className="inline-flex items-center gap-1.5 self-start sm:self-auto px-2.5 py-0.5 rounded-full bg-[#131A26] border border-[#243044] text-[11px] font-semibold text-slate-300">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
          Practice mode
        </span>
      </div>
    </div>
  );
};

export default SeriesDesk;
