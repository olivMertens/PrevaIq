'use client';

import { useEffect, useRef, useState } from 'react';
import clsx from 'clsx';
import { ArrowLeftRight, Check, CircleHelp, Loader2, MessageCircleQuestion, MessagesSquare } from 'lucide-react';
import { useLocale, useTranslations } from 'next-intl';
import { APIError, compareClaimStatements, type ComparisonFinding, type StatementComparison } from '@/lib/api';
import { compactApplicationTitle, getApplicationDisplayTitle, getInsuredName } from '@/lib/applicationDisplay';
import type { ApplicationListItem } from '@/lib/types';

const statuses = {
  conflict: { icon: MessagesSquare, color: 'bg-amber-100 text-amber-900' },
  unclear: { icon: CircleHelp, color: 'bg-slate-100 text-slate-700' },
  compatible: { icon: ArrowLeftRight, color: 'bg-sky-50 text-sky-900' },
  agreement: { icon: Check, color: 'bg-teal-50 text-teal-900' },
};

function source(claim: ApplicationListItem, locale: string) {
  const fields = claim.key_fields ?? {};
  const name = getInsuredName(fields) ?? compactApplicationTitle(getApplicationDisplayTitle(claim, locale)).holder;
  const vehicle = [fields.VehicleMake, fields.VehicleModel].filter(Boolean).join(' ');
  const reference = fields.ClaimNumber || fields.NumeroSinistre || fields.ReferenceDossier || claim.id;
  const date = fields.DateSinistre || fields.DateOfLoss;
  const title = vehicle && vehicle !== name ? `${name} · ${vehicle}` : name;
  return { title, label: [title, reference, date].filter(Boolean).join(' · ') };
}

function available(claim: ApplicationListItem) {
  return claim.persona === 'automotive_claims' && claim.file_count !== 0 &&
    ['extracted', 'completed', 'under_investigation', 'pending'].includes(claim.status) &&
    !claim.processing_status;
}

function errorKey(error: unknown) {
  const code = error instanceof APIError ? error.code : undefined;
  switch (code) {
    case 'same_claim':
    case 'statement_required':
    case 'claim_not_found':
    case 'unverified_comparison':
      return code;
    default:
      return 'comparison_unavailable';
  }
}

type RequestState =
  | { status: 'idle' | 'loading' }
  | { status: 'failed'; error: ReturnType<typeof errorKey> }
  | { status: 'ready'; result: StatementComparison };

export default function MotorStatementComparison({ current, applications }: {
  current: ApplicationListItem;
  applications: ApplicationListItem[];
}) {
  const t = useTranslations('caseCockpit.comparison');
  const locale = useLocale();
  const [otherId, setOtherId] = useState('');
  const [state, setState] = useState<RequestState>({ status: 'idle' });
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);

  const first = source(applications.find(item => item.id === current.id) ?? current, locale);
  const options = applications.filter(item => item.id !== current.id && available(item));
  const selected = options.find(item => item.id === otherId);
  const loading = state.status === 'loading';

  function changeClaim(id: string) {
    request.current?.abort();
    setState({ status: 'idle' });
    setOtherId(id);
  }

  async function compare() {
    if (!selected || loading) return;
    const controller = new AbortController();
    request.current = controller;
    setState({ status: 'loading' });
    try {
      const result = await compareClaimStatements(current.id, selected.id, locale, controller.signal);
      if (!controller.signal.aborted) setState({ status: 'ready', result });
    } catch (error) {
      if (!controller.signal.aborted) setState({ status: 'failed', error: errorKey(error) });
    }
  }

  return (
    <div className="space-y-4 text-sm text-slate-800 [overflow-wrap:anywhere]">
      <div>
        <h3 className="text-lg font-semibold text-slate-900">{t('title')}</h3>
        <p className="mt-1 text-slate-600">{t('scope')}</p>
      </div>
      {!available(current) ? <p role="status">{t('errors.statement_required')}</p>
        : !options.length ? <p role="status">{t('empty')}</p> : (
          <>
            <div className="grid items-end gap-3 lg:grid-cols-[1fr_1fr_auto]">
              <div className="min-w-0">
                <p className="mb-1 text-xs font-semibold text-primary-700">{t('current')}</p>
                <p className="rounded-lg bg-slate-50 px-3 py-2.5 font-medium">{first.label}</p>
              </div>
              <label className="block min-w-0">
                <span className="mb-1 block text-xs font-semibold text-teal-800">{t('other')}</span>
                <select value={otherId} onChange={event => changeClaim(event.target.value)} className="w-full min-w-0 text-sm">
                  <option value="">{t('choose')}</option>
                  {options.map(item => <option key={item.id} value={item.id}>{source(item, locale).label}</option>)}
                </select>
              </label>
              <button type="button" disabled={!selected || loading} onClick={compare}
                className="inline-flex items-center justify-center gap-2 rounded-lg bg-brand-primary px-4 py-2.5 font-semibold text-white hover:bg-brand-accent disabled:cursor-not-allowed disabled:opacity-50">
                {loading ? <Loader2 size={17} className="motion-safe:animate-spin" aria-hidden /> : <ArrowLeftRight size={17} aria-hidden />}
                {loading ? t('loading') : t('compare')}
              </button>
            </div>
            {loading && <p role="status" className="sr-only">{t('loading')}</p>}
            {state.status === 'failed' && <p role="alert" className="rounded-lg bg-amber-50 p-3 text-amber-900">{t(`errors.${state.error}`)}</p>}
            {state.status === 'ready' && selected && (
              <ComparisonReport result={state.result} first={first.title} second={source(selected, locale).title} />
            )}
          </>
        )}
    </div>
  );
}

type Drivers = { first: string; second: string };

function Finding({ item, drivers }: { item: ComparisonFinding; drivers: Drivers }) {
  const t = useTranslations('caseCockpit.comparison');
  const { icon: Icon, color } = statuses[item.status];
  const question = item.status === 'conflict' || item.status === 'unclear';
  return (
    <article className="space-y-3 py-4">
      <h5 className="flex flex-wrap items-center gap-2 font-semibold">
        <span className={clsx('inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs', color)}>
          <Icon size={14} aria-hidden />{t(`status.${item.status}`)}
        </span>
        {t(`topic.${item.topic}`)}
      </h5>
      <div className="grid gap-3 sm:grid-cols-2">
        {(['first', 'second'] as const).map(side => (
          <figure key={side} className={clsx('min-w-0 border-l-[3px] pl-3', side === 'first' ? 'border-primary-700' : 'border-teal-600')}>
            <figcaption className={clsx('mb-1 text-xs font-semibold', side === 'first' ? 'text-primary-700' : 'text-teal-800')}>
              {drivers[side]}
            </figcaption>
            {item[side].length ? item[side].map((quote, index) => <blockquote key={index} dir="auto" className="leading-relaxed">{quote}</blockquote>)
              : <p className="italic text-slate-500">{t('noQuote')}</p>}
          </figure>
        ))}
      </div>
      <p className={clsx('flex items-start gap-2 leading-relaxed', question ? 'rounded-lg bg-slate-50 px-3 py-2 font-medium' : 'text-slate-600')}>
        {question && <MessageCircleQuestion size={17} className="mt-0.5 shrink-0" aria-hidden />}
        {item.reading}
      </p>
    </article>
  );
}

function ComparisonReport({ result, ...drivers }: Drivers & { result: StatementComparison }) {
  const t = useTranslations('caseCockpit.comparison');
  const possible = result.match === 'possible';
  const observations = possible ? result.observations : [];
  const review = observations.filter(item => item.status === 'conflict');
  const unclear = observations.filter(item => item.status === 'unclear');
  const common = observations.filter(item => item.status === 'agreement' || item.status === 'compatible');

  return (
    <div className="space-y-4">
      <div role="status" className={clsx('rounded-lg px-4 py-3', possible ? 'bg-teal-50 text-teal-950' : 'bg-slate-100 text-slate-900')}>
        <h4 className="font-semibold">{t(`match.${result.match}`)}</h4>
        <p className="mt-0.5 text-sm">{possible ? t('review') : t('noComparison')}</p>
      </div>
      <details open={!possible} className="rounded-lg border border-slate-200 px-3">
        <summary className="cursor-pointer py-2.5 font-medium">
          {t('anchors')}
          {result.anchors.map(item => {
            const { icon: Icon, color } = statuses[item.status];
            return (
              <span key={item.topic} className={clsx('ml-2 inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs', color)}>
                <Icon size={14} aria-hidden />{t(`topic.${item.topic}`)}
                <span className="sr-only">{t(`status.${item.status}`)}</span>
              </span>
            );
          })}
        </summary>
        <div className="divide-y divide-slate-200 border-t">
          {result.anchors.map(item => <Finding key={item.topic} item={item} drivers={drivers} />)}
        </div>
      </details>
      {possible && !observations.length && <p>{t('noDetails')}</p>}
      {[[...review, ...unclear], common].map((rows, group) => rows.length > 0 && (
        <section key={group}>
          <h4 className="border-b border-slate-200 pb-2 text-base font-semibold text-slate-900">
            {group === 0 ? t('toCheck') : t('common')}
          </h4>
          <div className="divide-y divide-slate-200">
            {rows.map((item, index) => <Finding key={index} item={item} drivers={drivers} />)}
          </div>
        </section>
      ))}
    </div>
  );
}
