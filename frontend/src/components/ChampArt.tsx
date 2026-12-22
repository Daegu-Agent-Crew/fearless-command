import { useEffect, useState } from 'react';
import {
  DDRAGON_FALLBACK_VER,
  DDRAGON_VER,
  getChampInitials,
  getChampSplashUrl,
  getChampSquareUrl,
} from '../utils/champAssets';

export type ChampPortraitSize = 'xs' | 'sm' | 'md' | 'lg';

export interface ChampPortraitProps {
  name: string;
  size?: ChampPortraitSize;
  className?: string;
  dimmed?: boolean;
}

const SIZE_CLASSES: Record<ChampPortraitSize, string> = {
  xs: 'h-6 w-6 rounded text-[9px]',
  sm: 'h-8 w-8 rounded-md text-[10px]',
  md: 'h-10 w-10 rounded-lg text-xs',
  lg: 'h-14 w-14 rounded-xl text-sm',
};

/**
 * Crisp rounded champion square portrait with automatic 3-stage fallback:
 *   1. Primary DDragon version (15.23.1)
 *   2. Guaranteed fallback DDragon version (15.1.1)
 *   3. Sleek dark-slate monogram badge with champion initials
 */
export function ChampPortrait({
  name,
  size = 'md',
  className = '',
  dimmed = false,
}: ChampPortraitProps) {
  const hasName = name.trim().length > 0;
  const [stage, setStage] = useState<0 | 1 | 2>(hasName ? 0 : 2);

  useEffect(() => {
    setStage(name.trim().length > 0 ? 0 : 2);
  }, [name]);

  const imgSrc =
    stage === 0
      ? getChampSquareUrl(name, DDRAGON_VER)
      : stage === 1
        ? getChampSquareUrl(name, DDRAGON_FALLBACK_VER)
        : '';

  const handleError = () => {
    setStage((prev) => (prev === 0 ? 1 : 2));
  };

  return (
    <span
      title={name || undefined}
      className={[
        'relative inline-flex shrink-0 items-center justify-center overflow-hidden select-none',
        'border border-slate-700/80 bg-slate-900 shadow-sm ring-1 ring-inset ring-white/5',
        SIZE_CLASSES[size],
        dimmed ? 'opacity-45 grayscale' : '',
        className,
      ]
        .filter(Boolean)
        .join(' ')}
    >
      {stage < 2 && imgSrc ? (
        <img
          src={imgSrc}
          alt={name}
          loading="lazy"
          decoding="async"
          onError={handleError}
          className="h-full w-full object-cover object-center scale-[1.06]"
        />
      ) : (
        <span
          aria-label={name || 'Unknown champion'}
          className="flex h-full w-full items-center justify-center bg-gradient-to-br from-slate-700/90 via-slate-800 to-slate-950 font-semibold tracking-tight text-slate-200"
        >
          {getChampInitials(name)}
        </span>
      )}
    </span>
  );
}

export interface ChampSplashBgProps {
  name: string;
  className?: string;
  overlayClassName?: string;
}

/**
 * Atmospheric right-aligned champion splash backdrop using Riot's versionless
 * splash CDN, masked from the left with a smooth dark gradient so left-aligned
 * typography and data remain 100% legible.
 */
export function ChampSplashBg({
  name,
  className = '',
  overlayClassName = '',
}: ChampSplashBgProps) {
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setFailed(false);
  }, [name]);

  const splashUrl = getChampSplashUrl(name);

  return (
    <div
      aria-hidden="true"
      className={[
        'pointer-events-none absolute inset-0 overflow-hidden select-none',
        className,
      ]
        .filter(Boolean)
        .join(' ')}
    >
      {splashUrl && !failed && (
        <img
          src={splashUrl}
          alt=""
          loading="lazy"
          decoding="async"
          onError={() => setFailed(true)}
          className="absolute inset-y-0 right-0 h-full w-full sm:w-[78%] lg:w-[68%] object-cover object-[72%_20%] opacity-40"
        />
      )}
      <div
        className={[
          'absolute inset-0 bg-gradient-to-r from-[#0b0f17] via-[#0b0f17]/85 to-[#0b0f17]/20',
          overlayClassName,
        ]
          .filter(Boolean)
          .join(' ')}
      />
      <div className="absolute inset-0 bg-gradient-to-t from-[#0b0f17] via-transparent to-[#0b0f17]/55" />
    </div>
  );
}
