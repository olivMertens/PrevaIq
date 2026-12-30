'use client';

import { useLocale, useTranslations } from 'next-intl';
import type { RepairLine } from '@/lib/api';
import { formatAmount, type CurrencyCode } from '@/lib/currency';
import { repairPartLabel } from '@/lib/damageDisplay';

interface RepairLinesProps {
  lines: RepairLine[];
  currency: CurrencyCode;
  /** VAT rate of the estimate: lines are shown with VAT so they add up to the zone cost. */
  vatRate: number;
}

/** Priced lines of a damage zone: part, operation, labour level and hours, cost. */
export default function RepairLines({ lines, currency, vatRate }: RepairLinesProps) {
  const t = useTranslations('damage');
  const locale = useLocale();
  const hours = (value: number) => new Intl.NumberFormat(locale, { maximumFractionDigits: 1 }).format(value);

  return (
    <ul className="mt-2 divide-y divide-gray-100 rounded-lg border border-gray-100 text-sm">
      {lines.map((line) => (
        <li key={line.part} className="flex flex-wrap items-baseline justify-between gap-2 px-3 py-2">
          <span className="min-w-0">
            <span className="font-medium text-gray-900">{repairPartLabel(line.part, t)}</span>
            <span className="text-gray-500"> · {t(`terms.${line.operation}`)}</span>
            <span className="block text-xs text-gray-500">
              {t('estimate.lineLabour', {
                hours: hours(line.labour_hours),
                level: t(`estimate.labourLevel.${line.labour_level}`),
              })}
              {line.paint_hours > 0 && <> · {t('estimate.linePaint', { hours: hours(line.paint_hours) })}</>}
            </span>
          </span>
          <span className="font-medium tabular-nums text-gray-900">
            {formatAmount(line.total_excl_vat * (1 + vatRate), currency, locale, { maximumFractionDigits: 0 })}
          </span>
        </li>
      ))}
    </ul>
  );
}
