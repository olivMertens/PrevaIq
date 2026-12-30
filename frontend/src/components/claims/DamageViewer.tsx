'use client';

import React, { useState } from 'react';
import { AlertTriangle, Banknote, Car, ChevronDown, ChevronUp, ExternalLink } from 'lucide-react';
import type { DamageArea, MediaItem } from '@/lib/api';
import { useLocale, useTranslations } from 'next-intl';
import { formatAmount, type CurrencyCode } from '@/lib/currency';
import { useReferenceCurrency } from '@/lib/CurrencyProvider';
import { damageLocation, damageSummary, vehiclePart } from '@/lib/damageDisplay';
import RepairLines from './RepairLines';

interface DamageViewerProps {
  damageAreas: DamageArea[];
  totalEstimate: number | null;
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
  if (damage.priced === false) return t('zoneEstimate.notPriced');
  if (damage.included_in?.length && !damage.repair_lines?.length && damage.estimated_cost === 0) {
    return t('zoneEstimate.included');
  }
  return formatAmount(damage.estimated_cost, currency, locale, { maximumFractionDigits: 0 });
}

interface DamageCardProps {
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
          ? 'ring-2 ring-red-500 border-red-300'
          : 'border-gray-200 hover:border-gray-300'
      }`}
    >
      {/* Header */}
      <button
        type="button"
        className="w-full p-4 flex items-center justify-between gap-3 text-left focus-visible:outline-offset-[-3px]"
        onClick={onToggleExpand}
        aria-expanded={isExpanded}
      >
        <span className="flex items-center gap-3 flex-1 min-w-0">
          <span className={`hidden sm:block p-2 rounded-lg ${config.color}`}>
            <Car className="w-5 h-5" />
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
        <span className="flex flex-col items-end gap-1 text-lg font-semibold text-gray-900">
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
              {includedParts.map(part => t(`repairParts.${part}`)).join(', ')} ·{' '}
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
  currency: CurrencyCode;
  damageAreas: DamageArea[];
  onAreaClick?: (damage: DamageArea) => void;
  selectedDamageId?: string;
  t: (key: string) => string;
}

const positions: Record<string, [number, number]> = {
  front: [50, 10], frontBumper: [50, 10], frontLeft: [25, 16], frontRight: [75, 16],
  frontLeftFender: [20, 25], frontRightFender: [80, 25], hood: [50, 25],
  windshield: [50, 35], roof: [50, 50], frontLeftDoor: [15, 45], rearLeftDoor: [15, 60],
  frontRightDoor: [85, 45], rearRightDoor: [85, 60], rearBumper: [50, 90], trunk: [50, 80],
  rearLeftQuarter: [20, 75], rearRightQuarter: [80, 75], rearLeft: [25, 83], rearRight: [75, 83],
  rear: [50, 90], left: [20, 50], right: [80, 50], sideLeft: [20, 50], sideRight: [80, 50],
};

const VehicleDiagram: React.FC<VehicleDiagramProps> = ({
  currency,
  damageAreas,
  onAreaClick,
  selectedDamageId,
  t,
}) => {
  const locale = useLocale();
  // Several parts can share a point on the diagram (e.g. rear and rear bumper).
  const groups = new Map<string, { x: number; y: number; markers: { damage: DamageArea; index: number }[] }>();
  damageAreas.forEach((damage, index) => {
    const position = positions[vehiclePart(damage.location) ?? ''];
    if (!position) return;
    const [x, y] = position;
    const key = `${x},${y}`;
    const group = groups.get(key) ?? { x, y, markers: [] };
    group.markers.push({ damage, index });
    groups.set(key, group);
  });

  return (
    <div className="relative bg-gray-50 rounded-xl p-6">
      <h4 className="text-sm font-medium text-gray-700 mb-4">{t('vehicleDamageMap')}</h4>
      
      {/* Vehicle outline SVG */}
      <div className="relative aspect-square max-w-xs mx-auto">
        <svg viewBox="0 0 100 100" className="w-full h-full">
          {/* Simple car outline - top view */}
          <path
            d="M30 15 Q50 5 70 15 L75 30 L80 45 L80 75 L75 85 Q50 95 25 85 L20 75 L20 45 L25 30 Z"
            fill="none"
            stroke="#d1d5db"
            strokeWidth="2"
          />
          {/* Windshield */}
          <path
            d="M35 32 Q50 28 65 32 L62 40 Q50 38 38 40 Z"
            fill="none"
            stroke="#d1d5db"
            strokeWidth="1"
          />
          {/* Rear window */}
          <path
            d="M35 75 Q50 78 65 75 L62 68 Q50 70 38 68 Z"
            fill="none"
            stroke="#d1d5db"
            strokeWidth="1"
          />
        </svg>

        {/* Damage indicators */}
        {Array.from(groups, ([key, { x, y, markers }]) => (
          <div key={key} className="absolute flex w-max max-w-28 -translate-x-1/2 -translate-y-1/2 flex-wrap justify-center gap-1"
            style={{ left: `${x}%`, top: `${y}%` }}>
            {markers.map(({ damage, index }) => {
              const config = severityConfig[damage.severity];
              const isSelected = damage.area_id === selectedDamageId;
              const label = `${damageLocation(damage.location, t)}: ${t(config.labelKey)} - ${zoneCost(damage, currency, locale, t)}`;
              return (
                <button
                  type="button"
                  key={damage.area_id}
                  onClick={() => onAreaClick?.(damage)}
                  className={`h-6 w-6 rounded-full ${config.barColor} text-xs font-bold text-white shadow-lg motion-safe:transition-transform ${
                    isSelected ? 'z-10 ring-2 ring-red-500 ring-offset-2' : 'hover:scale-110'
                  }`}
                  title={label}
                  aria-label={label}
                  aria-expanded={isSelected}
                >
                  {index + 1}
                </button>
              );
            })}
          </div>
        ))}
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
  const formattedTotal = totalEstimate == null || damageAreas.every(area => area.priced === false)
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
    return b.estimated_cost - a.estimated_cost;
  });

  const severityCounts = damageAreas.reduce(
    (acc, d) => {
      acc[d.severity] = (acc[d.severity] || 0) + 1;
      return acc;
    },
    {} as Record<string, number>
  );

  return (
    <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
      {/* Vehicle Diagram */}
      <div className="min-w-0">
        <VehicleDiagram
          currency={currency}
          damageAreas={sortedDamageAreas}
          onAreaClick={toggleDamage}
          selectedDamageId={selectedDamageId ?? expandedId ?? undefined}
          t={t}
        />

        {/* Summary Stats */}
        <div className="mt-6 grid grid-cols-2 gap-4">
          <div className="bg-gray-50 rounded-lg p-4">
            <div className="flex items-center gap-2 text-gray-600 text-sm">
              <AlertTriangle className="w-4 h-4" />
              {t('damageAreas')}
            </div>
            <div className="text-2xl font-bold text-gray-900 mt-1">
              {damageAreas.length}
            </div>
          </div>
          <div className="bg-red-50 rounded-lg p-4">
            <div className="flex items-center gap-2 text-red-600 text-sm">
              <Banknote className="w-4 h-4" />
              {t('totalEstimate')}
            </div>
            <div className="text-2xl font-bold text-red-700 mt-1">
              {formattedTotal}
            </div>
          </div>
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
      <div className="min-w-0 xl:col-span-2">
        <div className="flex flex-wrap gap-2 items-center justify-between mb-2">
          <h3 className="text-lg font-semibold text-gray-900">
            {t('detectedDamageAreas')}
          </h3>
          <select
            aria-label={t('detectedDamageAreas')}
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as 'severity' | 'cost')}
            className="text-sm border border-gray-300 rounded-lg px-3 py-1.5 bg-white focus:outline-none focus:ring-2 focus:ring-red-500"
          >
            <option value="severity">{t('sortBySeverity')}</option>
            <option value="cost">{t('sortByCost')}</option>
          </select>
        </div>
        <p className="mb-4 text-sm text-gray-600">{t('assessmentNote')}</p>

        {damageAreas.length === 0 ? (
          <div className="text-center py-12 bg-gray-50 rounded-xl">
            <Car className="w-12 h-12 mx-auto mb-4 text-gray-300" />
            <p className="text-gray-500">{t('noDamageAreas')}</p>
            <p className="text-sm text-gray-400 mt-1">
              {t('uploadVehicleMedia')}
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {sortedDamageAreas.map((damage) => {
              const source = damage.source_media_id && images.find(image => image.media_id === damage.source_media_id);
              return (
                <DamageCard
                  currency={currency}
                  vatRate={vatRate}
                  zoneLabel={zoneLabel}
                  key={damage.area_id}
                  damage={damage}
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
