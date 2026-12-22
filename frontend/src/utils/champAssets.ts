/**
 * Riot Data Dragon (DDragon) champion asset URL helpers.
 *
 * Portrait squares use a pinned DDragon patch with an automatic fallback
 * version (handled in <ChampPortrait />) so new champions and older patches
 * stay resilient. Splash art URLs are versionless in Riot's CDN.
 */

export const DDRAGON_VER = '15.23.1';
export const DDRAGON_FALLBACK_VER = '15.1.1';
export const DDRAGON_VERSION = DDRAGON_VER;

const DDRAGON_CDN_BASE = 'https://ddragon.leagueoflegends.com/cdn';

/**
 * Canonical Riot Data Dragon ID overrides for champions whose display name
 * does not match simple punctuation stripping.
 */
export const CHAMP_ID_MAP: Readonly<Record<string, string>> = {
  'Aurelion Sol': 'AurelionSol',
  "Bel'Veth": 'Belveth',
  "Cho'Gath": 'Chogath',
  'Dr. Mundo': 'DrMundo',
  'Jarvan IV': 'JarvanIV',
  "Kai'Sa": 'Kaisa',
  "Kha'Zix": 'Khazix',
  "Kog'Maw": 'KogMaw',
  "K'Sante": 'KSante',
  LeBlanc: 'Leblanc',
  'Lee Sin': 'LeeSin',
  'Master Yi': 'MasterYi',
  'Miss Fortune': 'MissFortune',
  'Nunu & Willump': 'Nunu',
  Nunu: 'Nunu',
  "Rek'Sai": 'RekSai',
  'Renata Glasc': 'Renata',
  Renata: 'Renata',
  'Tahm Kench': 'TahmKench',
  'Twisted Fate': 'TwistedFate',
  "Vel'Koz": 'Velkoz',
  Wukong: 'MonkeyKing',
  'Xin Zhao': 'XinZhao',
};

const LOWER_CHAMP_ID_MAP: Readonly<Record<string, string>> = Object.fromEntries(
  Object.entries(CHAMP_ID_MAP).map(([displayName, id]) => [displayName.toLowerCase(), id]),
);

/**
 * Convert a League of Legends champion display name into its Riot Data Dragon ID.
 */
export function getChampId(name: string): string {
  const trimmed = name.trim();
  if (!trimmed) return '';

  const exact = CHAMP_ID_MAP[trimmed];
  if (exact) return exact;

  const caseInsensitive = LOWER_CHAMP_ID_MAP[trimmed.toLowerCase()];
  if (caseInsensitive) return caseInsensitive;

  return trimmed.replace(/['\s.&]/g, '');
}

/**
 * Extract 1-2 uppercase initials for sleek monogram fallback badges.
 */
export function getChampInitials(name: string): string {
  const trimmed = name.trim();
  if (!trimmed) return '?';

  const words = trimmed
    .replace(/['.&]/g, ' ')
    .split(/\s+/)
    .filter(Boolean);

  if (words.length >= 2) {
    return `${words[0][0]}${words[1][0]}`.toUpperCase();
  }
  return trimmed.replace(/[^a-zA-Z0-9]/g, '').slice(0, 2).toUpperCase() || '?';
}

/**
 * Square champion portrait URL (versioned DDragon endpoint).
 */
export function getChampSquareUrl(name: string, ver: string = DDRAGON_VER): string {
  const id = getChampId(name);
  if (!id) return '';
  return `${DDRAGON_CDN_BASE}/${ver}/img/champion/${id}.png`;
}

/**
 * Full splash artwork URL (versionless Riot DDragon endpoint — never 404s on version mismatch).
 */
export function getChampSplashUrl(name: string): string {
  const id = getChampId(name);
  if (!id) return '';
  return `${DDRAGON_CDN_BASE}/img/champion/splash/${id}_0.jpg`;
}

/**
 * Centered/atmospheric splash artwork URL (versionless Riot DDragon endpoint).
 */
export function getChampCenteredSplashUrl(name: string): string {
  const id = getChampId(name);
  if (!id) return '';
  return `${DDRAGON_CDN_BASE}/img/champion/splash/${id}_0.jpg`;
}
