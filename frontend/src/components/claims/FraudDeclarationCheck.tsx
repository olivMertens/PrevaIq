'use client';

import clsx from 'clsx';
import { AlertTriangle, CheckCircle, MessageCircleQuestion } from 'lucide-react';
import { useTranslations } from 'next-intl';
import type { DeclarationVerification } from '@/lib/api';
import { discrepancyLabel } from './fraudDiscrepancy';

interface Props {
  declaration: DeclarationVerification;
  cause?: string;
  expanded?: boolean;
}

export default function FraudDeclarationCheck({ declaration, cause, expanded }: Props) {
  const t = useTranslations('fraudAnalysis');
  const { overall_consistent: consistent, consistency_score: score, clarification_questions: questions } = declaration;
  const status = consistent == null
    ? { label: t('declarationUnresolved'), Icon: MessageCircleQuestion, color: 'bg-slate-50 border-slate-200 text-slate-800' }
    : consistent
      ? { label: t('declarationConsistent'), Icon: CheckCircle, color: 'bg-emerald-50 border-emerald-200 text-emerald-800' }
      : { label: t('declarationInconsistent'), Icon: AlertTriangle, color: 'bg-amber-50 border-amber-200 text-amber-800' };

  return (
    <div className={clsx('space-y-3 rounded-lg border p-4 text-sm', status.color)}>
      <div className={clsx('flex items-center gap-2 font-semibold', expanded && 'text-lg')}>
        <status.Icon size={expanded ? 20 : 16} className="shrink-0" aria-hidden />
        {status.label}
        {consistent != null && score != null && (
          <span className="ml-auto tabular-nums">{Math.round(score * 100)}%</span>
        )}
      </div>
      {cause && <p className="text-slate-700"><strong>{t('causeIndicators')}</strong> · {cause}</p>}
      {declaration.discrepancies?.map((d, i) => (
        <div key={i} className={clsx('rounded border border-amber-200 bg-white p-3 text-slate-700', !expanded && 'text-xs')}>
          <p className="mb-1 font-semibold">{discrepancyLabel(d, t)}</p>
          <div className={clsx('grid gap-1', expanded && 'sm:grid-cols-2 sm:gap-3')}>
            <p><span className="font-medium text-rose-700">{t('declared')}: </span>{d.declared}</p>
            <p><span className="font-medium text-emerald-700">{t('observed')}: </span>{d.observed}</p>
          </div>
        </div>
      ))}
      {!!questions?.length && (
        <div className="rounded-lg border border-slate-200 bg-white p-3 text-slate-800">
          <h4 className="font-semibold">{t('clarificationQuestions')}</h4>
          <ul className="mt-1 list-disc space-y-1 pl-5">
            {questions.map((question, i) => <li key={i}>{question}</li>)}
          </ul>
        </div>
      )}
    </div>
  );
}
