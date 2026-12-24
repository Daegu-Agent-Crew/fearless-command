import demoSnapshotRaw from './data/demoSnapshot.json';
import type {
  AuditSummary,
  CustomDraftRequest,
  CustomDraftResponse,
  DraftAnalysis,
  PresetDetail,
  PresetMeta,
  ScoutingData,
  TeamSummary,
} from './types';

interface DemoSnapshot {
  mode: string;
  license_notice: string;
  teams: TeamSummary[];
  champions: string[];
  presets: PresetMeta[];
  preset_details: Record<string, PresetDetail>;
  audit: AuditSummary;
}

const snapshot = demoSnapshotRaw as unknown as DemoSnapshot;

let liveApiAvailable: boolean | null = null;

export async function checkBackendHealth(): Promise<'live' | 'demo'> {
  if (liveApiAvailable !== null) return liveApiAvailable ? 'live' : 'demo';
  try {
    const res = await fetch('/api/health', { signal: AbortSignal.timeout(20000) });
    if (res.ok) {
      const data = await res.json().catch(() => null);
      liveApiAvailable = data?.mode === 'local_full_grid';
    } else {
      liveApiAvailable = false;
    }
  } catch {
    liveApiAvailable = false;
  }
  return liveApiAvailable ? 'live' : 'demo';
}

export async function fetchTeams(): Promise<{ teams: TeamSummary[]; champions: string[] }> {
  if (await checkBackendHealth() === 'live') {
    const res = await fetch('/api/teams');
    if (res.ok) return res.json();
  }
  return { teams: snapshot.teams ?? [], champions: snapshot.champions ?? [] };
}

export async function fetchPresets(): Promise<PresetMeta[]> {
  if (await checkBackendHealth() === 'live') {
    const res = await fetch('/api/presets');
    if (res.ok) {
      const data = await res.json();
      return data.presets;
    }
  }
  return snapshot.presets;
}

export async function fetchPresetDetail(presetId: string): Promise<PresetDetail> {
  if (await checkBackendHealth() === 'live') {
    const res = await fetch(`/api/preset/${presetId}?n_rollouts=5000`);
    if (res.ok) return res.json();
  }
  return snapshot.preset_details[presetId] ?? Object.values(snapshot.preset_details)[0];
}

export async function fetchScouting(
  myTeamId: string,
  oppTeamId: string,
  locked: string[] = [],
  banned: string[] = [],
  picked: string[] = [],
): Promise<ScoutingData> {
  if (await checkBackendHealth() === 'live') {
    const params = new URLSearchParams({ my_team_id: myTeamId, opp_team_id: oppTeamId, locked: locked.join(',') });
    if (banned.length > 0) params.set('banned', banned.join(','));
    if (picked.length > 0) params.set('picked', picked.join(','));
    const res = await fetch(`/api/scouting?${params.toString()}`);
    if (res.ok) return res.json();
  }
  // Fallback to default FlyQuest preset scouting in static demo mode
  return snapshot.preset_details['c9_fly_finals_2796222_g4_s9'].scouting;
}

export async function analyzeDraftLive(payload: {
  my_team_id: string;
  opp_team_id: string;
  seq: number;
  game_number: number;
  my_wins: number;
  opp_wins: number;
  my_is_blue: boolean;
  blue_has_first_pick: boolean;
  locked_prior: string[];
  bans_now: string[];
  my_picks_map: Record<string, string>;
  opp_picks_map: Record<string, string>;
  forced_opp_response?: string[] | null;
  focus_candidate?: string | null;
  revisit_champion?: string | null;
  cutoff_date?: string | null;
  n_rollouts?: number;
}): Promise<DraftAnalysis> {
  if (await checkBackendHealth() !== 'live') {
    throw new Error(
      'Live simulation requires local GRID cache (python backend/build_cache.py). Showing saved analysis.',
    );
  }
  const res = await fetch('/api/draft/analyze', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    let detail = '';
    try {
      const errBody = await res.json();
      if (typeof errBody?.detail === 'string') {
        detail = errBody.detail;
      }
    } catch {
      // Ignore non-JSON error responses
    }
    throw new Error(detail || 'Live simulation requires local GRID cache mode.');
  }
  return res.json();
}

export async function runCustomDraft(payload: CustomDraftRequest): Promise<CustomDraftResponse> {
  if ((await checkBackendHealth()) !== 'live') {
    throw new Error(
      'Custom live calculation requires the local FastAPI backend (python backend/build_cache.py).',
    );
  }
  const res = await fetch('/api/draft/custom', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    let detail = '';
    try {
      const errBody = await res.json();
      if (typeof errBody?.detail === 'string') {
        detail = errBody.detail;
      } else if (Array.isArray(errBody?.detail)) {
        detail = errBody.detail
          .map((item: { msg?: string; loc?: unknown[] }) => {
            const field = Array.isArray(item?.loc) ? item.loc[item.loc.length - 1] : '';
            return field ? `${String(field)}: ${item?.msg ?? 'Invalid value'}` : (item?.msg ?? 'Invalid input');
          })
          .join('; ');
      }
    } catch {
      // Ignore non-JSON error responses
    }
    throw new Error(detail || `Custom draft calculation failed (HTTP ${res.status}).`);
  }
  return res.json();
}

export async function fetchAudit(): Promise<AuditSummary> {
  if (await checkBackendHealth() === 'live') {
    const res = await fetch('/api/audit');
    if (res.ok) return res.json();
  }
  return snapshot.audit;
}

export function getLicenseNotice(): string {
  return snapshot.license_notice;
}
