'use client';

import { useId, type ReactNode } from 'react';
import { Calculator, Wrench } from 'lucide-react';
import { useLocale, useTranslations } from 'next-intl';
import type { RepairEstimate } from '@/lib/api';
import { formatAmount, isCurrencyCode } from '@/lib/currency';
import { motorEstimateState, motorVehicleName } from '@/lib/motorEstimate';

const QUOTE_TONE = {
  aligned: 'border-emerald-200 bg-emerald-50 text-emerald-900',
  justification_required: 'border-amber-200 bg-amber-50 text-amber-900',
  independent_appraisal: 'border-rose-200 bg-rose-50 text-rose-900',
} as const;

const TOTAL_LOSS_TONE = {
  repairable: 'text-emerald-700',
  review: 'text-amber-700',
  economic_total_loss: 'text-rose-700',
} as const;

function Row({ label, value, strong = false }: { label: ReactNode; value: string; strong?: boolean }) {
  return (
    <div className={`flex items-baseline justify-between gap-3 py-1 ${strong ? 'font-semibold text-slate-900' : 'text-slate-700'}`}>
      <dt className="min-w-0">{label}</dt>
      <dd className="shrink-0 whitespace-nowrap tabular-nums">{value}</dd>
    </div>
  );
}

/** Simulated repair cost reference of a motor claim: vehicle, garage rates, totals, quote check and payout. */
export default function RepairEstimatePanel({ estimate }: { estimate: RepairEstimate }) {
  const titleId = useId();
  const t = useTranslations('damage.estimate');
  const zone = useTranslations('damage.zoneEstimate');
  const locale = useLocale();
  const damage = useTranslations('damage');
  const { vehicle, garage, totals, quote, total_loss: totalLoss } = estimate;
  const { unidentified, priced, partial, reasons, vehicleType, settlement, referenceOnly } = motorEstimateState(estimate);
  const vehicleName = !unidentified && vehicle ? motorVehicleName(vehicle) : '';
  const identity = vehicle && (
    <div className="rounded-lg bg-slate-50 p-3">
      <p className="font-medium text-slate-900">
        {damage(`vehicleTypes.${vehicleType}`)}
        {vehicleName && ` · ${vehicleName}`}
        {!unidentified && <span className="font-normal text-slate-500"> · {vehicle.year ?? t('yearUnknown')}</span>}
      </p>
      {!unidentified && vehicle.source && <p className="mt-1 text-xs text-slate-600">{t(`source.${vehicle.source}`)}</p>}
      {priced && vehicle.tier && <p className="mt-1 text-xs text-slate-600">{vehicle.brand_known ? t(`tier.${vehicle.tier}`) : t('vehicleUnknown')}</p>}
    </div>
  );
  const warning = (
    <div role="status" className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
      <p className="font-semibold">{t('review')}</p>
      {reasons.map(reason => <p key={reason}>{t(`reason.${reason}`)}</p>)}
      {!priced && !reasons.length && <p>{t('missingParts')}</p>}
    </div>
  );
  if (!priced) {
    return (
      <section aria-labelledby={titleId} className="mt-4 space-y-2 rounded-xl border border-amber-200 px-4 py-3 text-sm text-amber-900">
        <h3 id={titleId} className="font-semibold">{t('title')} · {zone('notPriced')}</h3>
        {identity}
        {warning}
      </section>
    );
  }
  const currency = isCurrencyCode(estimate.currency) ? estimate.currency : 'EUR';
  const money = (value: number, digits = 0) => formatAmount(value, currency, locale, { maximumFractionDigits: digits });
  const percent = (value: number, sign = false) =>
    new Intl.NumberFormat(locale, { style: 'percent', maximumFractionDigits: 1, signDisplay: sign ? 'exceptZero' : 'auto' }).format(value);
  const hours = (value: number) => new Intl.NumberFormat(locale, { maximumFractionDigits: 1 }).format(value);
  return (
    <section aria-labelledby={titleId} className="mt-4 rounded-xl border border-slate-200 bg-white">
      <header className="flex flex-wrap items-center gap-2 border-b border-slate-100 bg-slate-50 px-4 py-3">
        <Calculator className="h-4 w-4 text-indigo-600" aria-hidden />
        <h3 id={titleId} className="text-sm font-semibold text-slate-900">{t('title')}</h3>
        <span className="rounded-full border border-indigo-100 bg-indigo-50 px-2 py-0.5 text-[10px] font-medium text-indigo-700">{t('simulatedBadge')}</span>
        {settlement && !referenceOnly && (
          <span className="ml-auto text-right">
            <span className="block text-[10px] font-medium uppercase tracking-wider text-emerald-700">{t('net')}</span>
            <span className="text-xl font-bold text-emerald-700">{money(settlement.net)}</span>
          </span>
        )}
      </header>

      <div className="space-y-4 p-4 text-sm">
        {partial && warning}
        <p className="text-xs text-slate-600">{t('intro', { vat: percent(estimate.vat_rate) })}</p>

        <div className="grid gap-4 md:grid-cols-2">
          <div className="space-y-3">
            {identity}
            {garage?.rates && <div className="rounded-lg bg-slate-50 p-3">
              <div className="flex items-center gap-2 font-medium text-slate-900">
                <Wrench className="h-4 w-4 text-slate-500" aria-hidden />
                {t(`garage.${garage.type}`)}
              </div>
              <p className="mt-1 text-xs text-slate-600">
                {t('rates', {
                  t1: money(garage.rates.T1, 2), t2: money(garage.rates.T2, 2), t3: money(garage.rates.T3, 2),
                  paint: money(garage.rates.paint, 2), ingredients: money(garage.rates.ingredients, 2),
                })}
              </p>
              <p className="mt-1 text-xs text-slate-600">
                {t('workload', { labour: hours(estimate.labour_hours), paint: hours(estimate.paint_hours), days: estimate.immobilisation_days })}
              </p>
            </div>}
            {settlement && totalLoss && totalLoss.ratio != null && (
              <p className="text-xs text-slate-600">
                {t('totalLoss', { value: money(totalLoss.vehicle_value), ratio: percent(totalLoss.ratio) })}{' '}
                <strong className={TOTAL_LOSS_TONE[totalLoss.status]}>{t(`totalLossStatus.${totalLoss.status}`)}</strong>
              </p>
            )}
          </div>

          <dl className="divide-y divide-slate-100 rounded-lg border border-slate-100 px-3">
            <Row label={t('parts')} value={money(totals.parts)} />
            <Row label={t('labour')} value={money(totals.labour)} />
            <Row label={t('paint')} value={money(totals.paint)} />
            <Row label={t('ingredients')} value={money(totals.ingredients)} />
            {estimate.fees.map(fee => (
              <Row key={fee.code} label={t(`feeCodes.${fee.code}`)} value={money(fee.total_excl_vat)} />
            ))}
            <Row label={t('exclVat')} value={money(totals.excl_vat)} strong />
            <Row label={t('vat', { rate: percent(estimate.vat_rate) })} value={money(totals.vat)} />
            <Row label={t(partial ? 'subtotal' : 'total')} value={money(totals.total)} strong />
            {settlement && (
              <>
                <Row
                  label={settlement.deductible_known ? t('deductible') : t('deductibleUnknown')}
                  value={settlement.deductible_known ? money(-settlement.deductible || 0) : '—'}
                />
                <Row label={<>{t(referenceOnly ? 'referenceNet' : 'net')}<span className="block text-xs font-normal text-slate-500">{t(`basis.${settlement.basis}`)}</span></>} value={money(settlement.net)} strong />
              </>
            )}
          </dl>
        </div>

        {settlement && (quote ? (
          <div className={`rounded-lg border px-3 py-2 text-xs ${QUOTE_TONE[quote.status]}`}>
            <p>{t('quote', { amount: money(quote.amount), variance: percent(quote.variance, true) })}</p>
            <p className="mt-0.5 font-semibold">{t(`quoteStatus.${quote.status}`)} · {quote.rule}</p>
          </div>
        ) : (
          <p className="text-xs text-slate-500">{t('noQuote')}</p>
        ))}
        {estimate.unpriced_areas.length > 0 && (
          <p className="text-xs text-amber-700">{t('unpriced', { count: estimate.unpriced_areas.length })}</p>
        )}
      </div>
    </section>
  );
}
