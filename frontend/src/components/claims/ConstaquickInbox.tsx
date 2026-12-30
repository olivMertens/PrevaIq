'use client';

import { useCallback, useState } from 'react';
import { useLocale, useTranslations } from 'next-intl';
import { ArrowRight, FileText, Inbox, Link2, Loader2, PenLine, Send } from 'lucide-react';
import clsx from 'clsx';
import { brand, readableAccent } from '@/lib/brand';
import { useToast } from '@/lib/ToastProvider';
import type { ApplicationListItem, ClaimIntake } from '@/lib/types';
import {
  boxesToComplete,
  formatAccidentDate,
  formatSentAt,
  intakeFor,
  sameAccident,
  type ConstaquickDeclaration,
} from '@/lib/constaquickInbox';
import useConstaquickInbox from './useConstaquickInbox';
import { ConstatBoxes } from './IntakeBanner';

interface ConstaquickInboxProps {
  applications: Pick<ApplicationListItem, 'id' | 'intake'>[];
  busy: boolean;
  onCreate: (files: File[], intake: Omit<ClaimIntake, 'simulated'>) => Promise<void>;
  onSelectApp: (appId: string) => void;
}

/** Simulated Constaquick sends waiting on the Auto Claims home page. */
export default function ConstaquickInbox({ applications, busy, onCreate, onSelectApp }: ConstaquickInboxProps) {
  const t = useTranslations('constaquick');
  const { addToast } = useToast();
  const [creating, setCreating] = useState<string | null>(null);
  const onReceived = useCallback(
    (declaration: ConstaquickDeclaration) => addToast('info', t('received', { name: declaration.declarant.name })),
    [addToast, t],
  );
  const inbox = useConstaquickInbox(applications, onReceived);

  const create = async (declaration: ConstaquickDeclaration) => {
    setCreating(declaration.id);
    try {
      const { files, intake } = await inbox.prepare(declaration);
      await onCreate(files, intake);
    } catch {
      addToast('error', t('openError', { reference: declaration.reference }));
    } finally {
      setCreating(null);
    }
  };

  if (inbox.failed) {
    return <p role="alert" className="mx-auto px-6 pb-6 text-sm text-rose-700 lg:px-8">{t('loadError')}</p>;
  }
  if (!inbox.declarations.length) return null;

  return (
    <section aria-labelledby="constaquick-inbox" className="mx-auto px-6 pb-2 lg:px-8">
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
        <header className="flex flex-col gap-3 border-b border-slate-100 px-5 py-4 md:flex-row md:items-center md:justify-between">
          <div className="flex min-w-0 items-start gap-3">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg" style={{ backgroundColor: `${brand.secondary}1F` }}>
              <Inbox className="h-4 w-4" style={{ color: readableAccent(brand.secondary) }} aria-hidden />
            </span>
            <div className="min-w-0">
              <h2 id="constaquick-inbox" className="font-semibold text-slate-900">
                {t('title')} <span className="ml-1 text-2xl font-bold align-middle" style={{ color: brand.primary }}>{inbox.declarations.length}</span>
              </h2>
              <p className="text-xs font-medium text-amber-700">{t('source')}</p>
              <p className="mt-1 text-sm text-slate-500">{t('intro', { insurer: inbox.insurer })}</p>
            </div>
          </div>
          {inbox.next && (
            <button type="button" onClick={inbox.simulate} disabled={inbox.receiving}
              className="inline-flex shrink-0 items-center gap-2 rounded-lg border px-3 py-2 text-sm font-medium disabled:opacity-60"
              style={{ color: brand.ink, borderColor: `${brand.primary}33`, backgroundColor: `${brand.primary}0D` }}>
              {inbox.receiving ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <Send className="h-4 w-4" aria-hidden />}
              {inbox.receiving ? t('receiving') : t('simulate', { name: inbox.next.declarant.name })}
            </button>
          )}
        </header>
        <ul className="divide-y divide-slate-100" aria-live="polite">
          {inbox.declarations.map((declaration) => (
            <DeclarationRow key={declaration.id} declaration={declaration}
              matches={sameAccident(declaration, inbox.declarations)}
              isNew={inbox.isNew(declaration) && !inbox.caseFor(declaration.reference)}
              caseId={inbox.caseFor(declaration.reference)}
              creating={creating === declaration.id} disabled={busy || creating !== null}
              onCreate={() => create(declaration)} onOpen={onSelectApp} />
          ))}
        </ul>
      </div>
    </section>
  );
}

interface DeclarationRowProps {
  declaration: ConstaquickDeclaration;
  matches: ConstaquickDeclaration[];
  isNew: boolean;
  caseId?: string;
  creating: boolean;
  disabled: boolean;
  onCreate: () => void;
  onOpen: (appId: string) => void;
}

function DeclarationRow({ declaration, matches, isNew, caseId, creating, disabled, onCreate, onOpen }: DeclarationRowProps) {
  const t = useTranslations('constaquick');
  const locale = useLocale();
  const { declarant, otherParty, accident, acknowledgement } = declaration;
  const items = intakeFor(declaration).to_complete;
  const boxes = boxesToComplete(items);
  const pdf = declaration.files.find((file) => file.kind === 'declaration');
  const photos = declaration.files.filter((file) => file.kind === 'photo').length;

  return (
    <li className={clsx('grid gap-4 px-5 py-4 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1.4fr)_auto]', isNew && 'bg-teal-50/60')}>
      <div className="min-w-0">
        <p className="flex items-center gap-2 font-medium text-slate-900">
          {declarant.name}
          {isNew && <span className="rounded-full bg-teal-600 px-2 py-0.5 text-[11px] font-semibold text-white">{t('new')}</span>}
        </p>
        <p className="text-sm text-slate-600">{declarant.vehicle} · <span className="font-mono">{declarant.plate}</span></p>
        <p className="mt-1 text-sm text-slate-500">
          {t('accident', { date: formatAccidentDate(accident.date, locale), time: accident.time, place: accident.place })}
        </p>
        <p className="text-xs text-slate-500">
          {t('otherParty', { name: otherParty.name, vehicle: otherParty.vehicle, insurer: otherParty.insurer })}
        </p>
        {matches.map((match) => (
          <p key={match.id} className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-teal-800">
            <Link2 className="h-3.5 w-3.5" aria-hidden />{t('sameAccident', { name: match.declarant.name })}
          </p>
        ))}
      </div>
      <div className="min-w-0">
        {boxes.length > 0 && <>
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{t('toComplete')}</p>
          <div className="mt-1 flex flex-wrap gap-1.5"><ConstatBoxes items={items} /></div>
        </>}
        <p className="mt-2 inline-flex items-center gap-1 text-xs text-slate-600">
          <PenLine className="h-3.5 w-3.5" aria-hidden />{t('signatures', { count: acknowledgement.signaturesOnSite ?? 0 })}
        </p>
      </div>
      <div className="flex flex-col items-start gap-2 lg:items-end">
        <p className="font-mono text-xs text-slate-700">{declaration.reference}</p>
        <p className="text-xs text-slate-500">{t('sentAt', { date: formatSentAt(declaration.sentAt, locale) })}</p>
        <p className="text-xs text-slate-500">{t('content', { pages: declaration.pages, photos })}</p>
        <div className="flex flex-wrap gap-2">
          {pdf && (
            <a href={`/demo/${pdf.path}`} target="_blank" rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50">
              <FileText className="h-4 w-4" aria-hidden />{t('viewPdf')}
            </a>
          )}
          {caseId ? (
            <button type="button" onClick={() => onOpen(caseId)}
              className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-sm font-medium"
              style={{ color: brand.ink, borderColor: `${brand.primary}33` }}>
              {t('openCase')}<ArrowRight className="h-4 w-4" aria-hidden />
            </button>
          ) : (
            <button type="button" onClick={onCreate} disabled={disabled}
              className="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
              style={{ backgroundColor: brand.primary }}>
              {creating && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}
              {creating ? t('creating') : t('createCase')}
            </button>
          )}
        </div>
      </div>
    </li>
  );
}
