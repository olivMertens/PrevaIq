'use client';

import { useLocale, useTranslations } from 'next-intl';
import { Inbox, PenLine } from 'lucide-react';
import type { ClaimIntake, IntakeItem } from '@/lib/types';
import { boxesToComplete, formatSentAt } from '@/lib/constaquickInbox';

/** Where the case came from: a simulated Constaquick send and what its report still lacked. */
export default function IntakeBanner({ intake }: { intake: ClaimIntake }) {
  const t = useTranslations('constaquick');
  const locale = useLocale();
  const boxes = boxesToComplete(intake.to_complete);
  return (
    <section aria-label={t('banner.title')} className="rounded-xl border border-teal-200 bg-white px-4 py-3 text-sm">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="inline-flex items-center gap-1.5 font-semibold text-teal-900">
          <Inbox className="h-4 w-4" aria-hidden />{t('banner.title')}
        </span>
        <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900">{t('banner.simulated')}</span>
        <span className="font-mono text-xs text-slate-700">{t('banner.reference', { reference: intake.reference })}</span>
        <span className="text-xs text-slate-500">{t('banner.sentAt', { date: formatSentAt(intake.sent_at, locale) })}</span>
        {intake.case_number && (
          <span className="text-xs text-slate-500">{t('banner.caseNumber', { caseNumber: intake.case_number })}</span>
        )}
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-1.5">
        <span className="text-xs text-slate-600">{boxes.length ? t('banner.incomplete') : t('banner.complete')}</span>
        <ConstatBoxes items={intake.to_complete} />
        {intake.signatures_on_site != null && (
          <span className="inline-flex items-center gap-1 text-xs text-slate-600">
            <PenLine className="h-3.5 w-3.5" aria-hidden />{t('signatures', { count: intake.signatures_on_site })}
          </span>
        )}
      </div>
    </section>
  );
}

/** Boxes of the joint accident report still to complete, named in the UI language. */
export function ConstatBoxes({ items }: { items: IntakeItem[] }) {
  const t = useTranslations('constaquick');
  return <>
    {boxesToComplete(items).map(({ section, vehicle }) => {
      const name = t(`boxes.${section}`);
      return (
        <span key={`${section}${vehicle ?? ''}`} className="rounded-md border border-amber-200 bg-amber-50 px-2 py-0.5 text-xs text-amber-900">
          {vehicle ? t('boxVehicle', { section, vehicle, name }) : t('box', { section, name })}
        </span>
      );
    })}
  </>;
}
