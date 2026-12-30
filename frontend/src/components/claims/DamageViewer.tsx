'use client';

import React, { useId, useState } from 'react';
import { AlertTriangle, Banknote, ChevronDown, ChevronUp, ExternalLink } from 'lucide-react';
import type { DamageArea, MediaItem, VehicleType } from '@/lib/api';
import { useLocale, useTranslations } from 'next-intl';
import { formatAmount, type CurrencyCode } from '@/lib/currency';
import { useReferenceCurrency } from '@/lib/CurrencyProvider';
import { damageLocation, damagePoint, damageSummary, repairPartLabel } from '@/lib/damageDisplay';
import { isTwoWheeler } from '@/lib/motorEstimate';
import RepairLines from './RepairLines';
import VehicleOutline from './VehicleOutline';

interface DamageViewerProps {
  damageAreas: DamageArea[];
  totalEstimate: number | null;
  vehicleType?: VehicleType;
  partial?: boolean;
  currency?: CurrencyCode;
  /** VAT rate of the repair cost reference, when the zones were priced with it. */
  vatRate?: number;
  onDamageSelect?: (damage: DamageArea) => void;
  selectedDamageId?: string;
  images: MediaItem[];
  onOpenImage: (image: MediaItem) => void;
}

const severityConfig = {
  minor: {
    color: 'bg-yellow-100 text-yellow-800 border-yellow-300',
    barColor: 'bg-yellow-500',
    icon: '🟡',
    labelKey: 'minor' as const,
  },
  moderate: {
    color: 'bg-orange-100 text-orange-800 border-orange-300',
    barColor: 'bg-orange-500',
    icon: '🟠',
    labelKey: 'moderate' as const,
  },
  severe: {
    color: 'bg-red-100 text-red-800 border-red-300',
    barColor: 'bg-red-500',
    icon: '🔴',
    labelKey: 'severe' as const,
  },
  total_loss: {
    color: 'bg-gray-800 text-white border-gray-900',
    barColor: 'bg-gray-800',
    icon: '⚫',
    labelKey: 'totalLoss' as const,
  },
};

function zoneCost(damage: DamageArea, currency: CurrencyCode, locale: string, t: (key: string) => string) {
  if (damage.priced === false || damage.estimated_cost == null) return t('zoneEstimate.notPriced');
  if (damage.included_in?.length && !damage.repair_lines?.length && damage.estimated_cost === 0) {
    return t('zoneEstimate.included');
  }
  return formatAmount(damage.estimated_cost, currency, locale, { maximumFractionDigits: 0 });
}

interface DamageCardProps {
  id: string;
  number: number;
  currency: CurrencyCode;
  vatRate: number;
  damage: DamageArea;
  zoneLabel: (areaId: string) => string;
  isSelected: boolean;
  isExpanded: boolean;
  onToggleExpand: () => void;
  onOpenSource?: () => void;
  t: (key: string, values?: Record<string, string | number>) => string;
}

const DamageCard: React.FC<DamageCardProps> = ({
  id,
  number,
  currency,
  vatRate,
  damage,
  zoneLabel,
  isSelected,
  isExpanded,
  onToggleExpand,
  onOpenSource,
  t,
}) => {
  const config = severityConfig[damage.severity];
  const locale = useLocale();
  const lines = damage.repair_lines ?? [];
  const includedParts = damage.included_parts ?? [];
  const includedIn = damage.included_in ?? [];

  return (
    <div
      className={`border rounded-lg overflow-hidden transition-all duration-200 ${
        isSelected
          ? 'ring-2 ring-[#2EC4B6] border-[#17395C]'
          : 'border-gray-200 hover:border-gray-300'
      }`}
    >
      {/* Header */}
      <button
        id={id}
        type="button"
        className="w-full scroll-mt-32 p-3 flex flex-wrap items-center justify-between gap-3 text-left focus-visible:outline-offset-[-3px]"
        onClick={onToggleExpand}
        aria-expanded={isExpanded}
      >
        <span className="flex items-center gap-2 flex-1 min-w-36">
          <span className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold ${config.color}`}>
            {number}
          </span>
          <span className="flex-1 min-w-0">
            <span className="font-medium text-gray-900">{damageLocation(damage.location, t)}</span>
            <span className="flex flex-wrap items-center gap-2 mt-1">
              <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium ${config.color}`}>
                {t(config.labelKey)}
              </span>
              {damage.confidence != null && (
                <span className="text-sm text-gray-500">
                  {t('aiConfidence')} : {new Intl.NumberFormat(locale, {style: 'percent'}).format(damage.confidence)}
                </span>
              )}
            </span>
          </span>
        </span>
        <span className="ml-auto flex flex-col items-end gap-1 text-base font-semibold text-gray-900">
          {zoneCost(damage, currency, locale, t)}
          {isExpanded ? <ChevronUp className="w-5 h-5" /> : <ChevronDown className="w-5 h-5" />}
        </span>
      </button>

      {/* Expanded Details */}
      {isExpanded && (
        <div className="px-4 pb-4 pt-0 border-t border-gray-100">
          <p className="text-gray-600 text-sm mt-3">{damageSummary(damage, t)}</p>

          {lines.length > 0 && (
            <div className="mt-3">
              <h5 className="text-xs font-medium uppercase tracking-wider text-gray-500">{t('zoneEstimate.repairLines')}</h5>
              <RepairLines lines={lines} currency={currency} vatRate={vatRate} />
            </div>
          )}
          {includedParts.length > 0 && (
            <p className="mt-2 text-xs text-gray-500">
              {includedParts.map(part => repairPartLabel(part, t)).join(', ')} ·{' '}
              {t('zoneEstimate.includedIn', { zones: includedIn.map(zoneLabel).join(', ') })}
            </p>
          )}
          {damage.priced === false && <p className="mt-2 text-xs text-amber-700">{t('zoneEstimate.notPricedHint')}</p>}

          {/* Source Media Link */}
          {onOpenSource && (
            <button type="button" onClick={onOpenSource} className="mt-4 text-sm text-blue-600 hover:text-blue-700 flex items-center gap-1">
              <ExternalLink className="w-4 h-4" />
              {t('viewSourceEvidence')}
            </button>
          )}
        </div>
      )}
    </div>
  );
};

// Vehicle damage diagram component
interface VehicleDiagramProps {
  type: Exclude<VehicleType, 'unknown'>;
  cardId: (area: DamageArea) => string;
  currency: CurrencyCode;
  damageAreas: DamageArea[];
  onAreaClick?: (damage: DamageArea) => void;
  selectedDamageId?: string;
  t: (key: string) => string;
}

const VehicleDiagram: React.FC<VehicleDiagramProps> = ({
  type,
  cardId,
  currency,
  damageAreas,
  onAreaClick,
  selectedDamageId,
  t,
}) => {
  const locale = useLocale();
  const bike = isTwoWheeler(type);
  const [width, height, step] = bike ? [240, 440, 27] : [100, 100, 13];
  // Keep nearby observations independently reachable, with a leader back to the actual part.
  const occupied: { x: number; y: number }[] = [];
  const markers = damageAreas.flatMap((damage, index) => {
    const point = damagePoint(type, damage);
    if (!point) return [];
    const [cx, cy] = point;
    for (let r = 0; r <= height / step; r++) {
      for (let dx = -r; dx <= r; dx++) {
        for (const dy of new Set([r - Math.abs(dx), Math.abs(dx) - r])) {
          const x = cx + dx * step;
          const y = cy + dy * step;
          if (x < 0 || x > width || y < 0 || y > height) continue;
          if (occupied.some(p => Math.hypot(p.x - x, p.y - y) < step)) continue;
          occupied.push({ x, y });
          return [{ damage, index, x, y, cx, cy }];
        }
      }
    }
    return [];
  });

  return (
    <div className="relative bg-gray-50 rounded-xl p-3">
      <h4 className="text-sm font-medium text-gray-700 mb-4">{t('vehicleDamageMap')} · {t(`vehicleTypes.${type}`)}</h4>
      <div role="group" aria-label={`${t('vehicleDamageMap')} · ${t(`vehicleTypes.${type}`)}`}
        className={`relative mx-auto ${bike ? 'aspect-[240/440] max-w-[240px]' : 'aspect-square max-w-xs'}`}>
        <VehicleOutline type={type} />
        <svg viewBox={`0 0 ${width} ${height}`} aria-hidden="true" className="absolute inset-0 h-full w-full">
          {markers.map(({ damage, x, y, cx, cy }) => (x !== cx || y !== cy) && (
            <line key={damage.area_id} x1={cx} y1={cy} x2={x} y2={y} stroke="#2EC4B6" strokeWidth={bike ? 3 : 1.5} />
          ))}
        </svg>
        {markers.map(({ damage, index, x, y }) => {
          const config = severityConfig[damage.severity];
          const selected = damage.area_id === selectedDamageId;
          const label = `${damageLocation(damage.location, t)}: ${t(config.labelKey)} - ${zoneCost(damage, currency, locale, t)}`;
          return (
            <button
              key={damage.area_id}
              type="button"
              style={{ left: `${100 * x / width}%`, top: `${100 * y / height}%` }}
              className={`absolute h-6 w-6 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 shadow-md text-xs font-bold ${config.color}
                focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#17395C]
                ${selected ? 'z-10 ring-2 ring-[#2EC4B6] ring-offset-1' : 'hover:scale-110'}`}
              onClick={() => {
                onAreaClick?.(damage);
                if (!selected) document.getElementById(cardId(damage))?.focus();
              }}
              title={label}
              aria-label={bike ? `${index + 1} · ${label}` : label}
              aria-expanded={selected}
              aria-controls={cardId(damage)}
            >
              {index + 1}
            </button>
          );
        })}
      </div>

      {/* Legend */}
      <div className="flex justify-center gap-4 mt-6 flex-wrap">
        {Object.entries(severityConfig).map(([key, config]) => (
          <div key={key} className="flex items-center gap-1.5">
            <div className={`w-3 h-3 rounded-full ${config.barColor}`} />
            <span className="text-xs text-gray-600">{t(config.labelKey)}</span>
          </div>
        ))}
      </div>
    </div>
  );
};

const DamageViewer: React.FC<DamageViewerProps> = ({
  damageAreas,
  totalEstimate,
  vehicleType = 'car',
  partial = false,
  currency: explicitCurrency,
  vatRate = 0,
  images,
  onOpenImage,
  onDamageSelect,
  selectedDamageId,
}) => {
  const t = useTranslations('damage');
  const locale = useLocale();
  const { currency: referenceCurrency } = useReferenceCurrency();
  const currency = explicitCurrency ?? referenceCurrency;
  const prefix = useId();
  const cardId = (area: DamageArea) => `${prefix}-${area.area_id}`;
  const unidentified = vehicleType === 'unknown';
  const formattedTotal = unidentified || totalEstimate == null || damageAreas.every(area => area.priced === false)
    ? t('zoneEstimate.notPriced')
    : formatAmount(totalEstimate, currency, locale, { maximumFractionDigits: 0 });
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [sortBy, setSortBy] = useState<'severity' | 'cost'>('severity');
  const toggleDamage = (damage: DamageArea) => {
    setExpandedId(current => current === damage.area_id ? null : damage.area_id);
    onDamageSelect?.(damage);
  };

  const severityOrder = { total_loss: 0, severe: 1, moderate: 2, minor: 3 };
  const zoneLabel = (areaId: string) => {
    const zone = damageAreas.find(area => area.area_id === areaId);
    return zone ? damageLocation(zone.location, t) : areaId;
  };

  const sortedDamageAreas = [...damageAreas].sort((a, b) => {
    if (sortBy === 'severity') {
      return severityOrder[a.severity] - severityOrder[b.severity];
    }
    return (b.estimated_cost ?? -1) - (a.estimated_cost ?? -1);
  });

  const severityCounts = damageAreas.reduce(
    (acc, d) => {
      acc[d.severity] = (acc[d.severity] || 0) + 1;
      return acc;
    },
    {} as Record<string, number>
  );

  return (
    <div className="grid grid-cols-1 xl:grid-cols-[minmax(242px,1fr)_minmax(0,1.7fr)] gap-4">
      {/* Vehicle Diagram */}
      <div className="min-w-0">
        {unidentified ? (
          <p className="rounded-xl bg-amber-50 p-4 text-sm text-amber-900">{t('vehicleTypes.unknown')}</p>
        ) : <VehicleDiagram
          type={vehicleType}
          cardId={cardId}
          currency={currency}
          damageAreas={sortedDamageAreas}
          onAreaClick={toggleDamage}
          selectedDamageId={selectedDamageId ?? expandedId ?? undefined}
          t={t}
        />}

        {/* Summary Stats */}
        <div className={`mt-4 grid gap-2 ${partial || unidentified ? 'grid-cols-1' : 'grid-cols-[2fr_3fr]'}`}>
          <div className="bg-gray-50 rounded-lg p-2">
            <div className="flex items-center gap-2 text-gray-600 text-sm">
              <AlertTriangle className="w-4 h-4" />
              {t('damageAreas')}
            </div>
            <div className="text-2xl font-bold text-gray-900 mt-1">
              {damageAreas.length}
            </div>
          </div>
          {!partial && !unidentified && (
            <div className="bg-gray-50 rounded-lg p-2">
              <div className="flex items-center gap-2 text-gray-600 text-sm">
                <Banknote className="w-4 h-4" />
                {t('totalEstimate')}
              </div>
              <div className="text-lg font-bold text-gray-900 mt-1">
                {formattedTotal}
              </div>
            </div>
          )}
        </div>

        {/* Severity Breakdown */}
        <div className="mt-4 bg-gray-50 rounded-lg p-4">
          <h4 className="text-sm font-medium text-gray-700 mb-3">{t('bySeverity')}</h4>
          <div className="space-y-2">
            {Object.entries(severityConfig).map(([key, config]) => {
              const count = severityCounts[key] || 0;
              const percentage = damageAreas.length > 0 ? (count / damageAreas.length) * 100 : 0;
              return (
                <div key={key} className="flex items-center gap-2">
                  <span className="text-xs w-20 text-gray-600">{t(config.labelKey)}</span>
                  <div className="flex-1 h-2 bg-gray-200 rounded-full overflow-hidden">
                    <div
                      className={`h-full ${config.barColor} rounded-full`}
                      style={{ width: `${percentage}%` }}
                    />
                  </div>
                  <span className="text-xs text-gray-500 w-8 text-right">{count}</span>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Damage List */}
      <div className="min-w-0">
        <div className="flex flex-wrap gap-2 items-center justify-between mb-2">
          <h3 className="text-lg font-semibold text-gray-900">
            {t('detectedDamageAreas')}
          </h3>
          <select
            aria-label={t('detectedDamageAreas')}
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as 'severity' | 'cost')}
            className="text-sm border border-gray-300 rounded-lg px-3 py-1.5 bg-white focus:outline-none focus:ring-2 focus:ring-[#17395C]"
          >
            <option value="severity">{t('sortBySeverity')}</option>
            <option value="cost">{t('sortByCost')}</option>
          </select>
        </div>
        {!unidentified && <p className="mb-4 text-sm text-gray-600">{t('assessmentNote')}</p>}

        {damageAreas.length === 0 ? (
          <div className="text-center py-12 bg-gray-50 rounded-xl">
            <p className="text-gray-500">{t('noDamageAreas')}</p>
            <p className="text-sm text-gray-400 mt-1">
              {t('uploadVehicleMedia')}
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {sortedDamageAreas.map((damage, index) => {
              const source = damage.source_media_id && images.find(image => image.media_id === damage.source_media_id);
              return (
                <DamageCard
                  id={cardId(damage)}
                  number={index + 1}
                  currency={currency}
                  vatRate={vatRate}
                  zoneLabel={zoneLabel}
                  key={damage.area_id}
                  damage={unidentified ? { ...damage, priced: false, repair_lines: [], included_parts: [] } : damage}
                  isSelected={damage.area_id === (selectedDamageId ?? expandedId)}
                  isExpanded={expandedId === damage.area_id}
                  onToggleExpand={() => toggleDamage(damage)}
                  onOpenSource={source ? () => onOpenImage(source) : undefined}
                  t={t}
                />
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};

export default DamageViewer;
