'use client';

import { useCallback, useState } from 'react';
import { ArrowLeftRight, Globe, HeartHandshake, ShieldCheck } from 'lucide-react';
import { useLocale, useTranslations } from 'next-intl';
import type { ApplicationListItem, ApplicationMetadata } from '@/lib/types';
import type { CaseView } from '@/lib/caseUrl';
import { getApplication, type FraudAnalysisResponse } from '@/lib/api';
import { ANALYSIS_SECTIONS, claimCommunicationStatus, claimExternalChecks, claimViewForDetail, fraudResultIsStale, savedClaimFraud } from '@/lib/claimsWorkspace';
import { useToast } from '@/lib/ToastProvider';
import { formatAmount, isCurrencyCode } from '@/lib/currency';
import { useApplicationCurrency } from '@/lib/CurrencyProvider';
import { damageLocation, damageSummary } from '@/lib/damageDisplay';
import { PipelineDetails } from '@/components/case/PipelineStatusPill';
import type { DeepDiveTab } from '@/components/case/caseSignals';
import ClaimAnalysisSections from '@/components/case/ClaimAnalysisSections';
import WeatherEvidencePanel from '@/components/case/WeatherEvidencePanel';
import AuroraEvidenceSummary from '@/components/case/AuroraEvidenceSummary';
import ChronologicalOverview from '@/components/ChronologicalOverview';
import DocumentsPanel from '@/components/DocumentsPanel';
import { MotorOverview } from './AutomotiveClaimsOverview';
import useAutomotiveClaimData from './useAutomotiveClaimData';
import RepairEstimatePanel from './RepairEstimatePanel';
import FraudAnalysisPanel from './FraudAnalysisPanel';
import MotorStatementComparison from './MotorStatementComparison';
import IntakeBanner from './IntakeBanner';
import FraudTab from './property/FraudTab';
import WebCheckTab from './property/WebCheckTab';
import DataTab from './property/DataTab';
import CustomerTab from './property/CustomerTab';
import SummaryTab from './property/SummaryTab';
import { LabelSection } from './property/CoverTab';
import AnalysisLaunchDialog from './property/AnalysisLaunchDialog';
import { useAnalysisRun } from './property/useAnalysisRun';
import { getFieldValue } from './property/propertyClaimHelpers';

export default function AutomotiveClaimsWorkspace({
  application,
  applications,
  view,
  onChangeView,
  onApplicationUpdate,
}: {
  application: ApplicationMetadata;
  applications: ApplicationListItem[];
  view: CaseView;
  onChangeView: (view: CaseView) => void;
  onApplicationUpdate: (application: ApplicationMetadata) => void;
}) {
  const t = useTranslations('caseCockpit');
  const td = useTranslations('damage');
  const locale = useLocale();
  const { addToast } = useToast();
  const [result, setResult] = useState<FraudAnalysisResponse | null>(null);
  const saved = savedClaimFraud(application);
  const fraud = result ?? saved;
  const stale = fraudResultIsStale(application, fraud);
  const onCaseUpdate = useCallback((app: ApplicationMetadata) => {
    setResult(null); // the saved result, flagged when the new files make it stale
    onApplicationUpdate(app);
  }, [onApplicationUpdate]);
  const data = useAutomotiveClaimData(application.id, {
    fraud: fraud?.overall_assessment,
    analysisLanguage: application.analysis_language,
    onCaseUpdate,
  });
  const { assessment, fetchClaimData } = data;
  const estimate = assessment?.repair_estimate;
  const reference = useApplicationCurrency(application);
  const currency = isCurrencyCode(estimate?.currency) ? estimate.currency : reference;
  const field = (...keys: string[]) => getFieldValue(application.extracted_fields ?? {}, keys);
  const onAnalysis = useCallback((app: ApplicationMetadata) => {
    onApplicationUpdate(app);
    void fetchClaimData();
  }, [onApplicationUpdate, fetchClaimData]);
  const run = useAnalysisRun(application, onAnalysis, false);
  const [focus, setFocus] = useState<DeepDiveTab>('summary');
  const [fraudOpen, setFraudOpen] = useState(false);
  const [startRequest, setStartRequest] = useState(0);
  const [launchOpen, setLaunchOpen] = useState(false);
  const [status, setStatus] = useState<{ isLoading: boolean; progress: number; error: string | null }>({ isLoading: false, progress: 0, error: null });
  // Aurora and Web IQ only for a declared weather event (hail, storm…) or, for Web IQ, fire or theft.
  const checks = claimExternalChecks(application);
  const sections = [...ANALYSIS_SECTIONS.filter((section) => section !== 'web' || checks.web), 'comparison'] as const;
  const reviewPending = data.needsReview || run.loading || run.analyzing || status.isLoading;
  const applicationId = application.id;
  const refresh = useCallback(() => {
    getApplication(applicationId).then(onApplicationUpdate).catch(() => addToast('error', t('workspace.refreshError')));
  }, [applicationId, onApplicationUpdate, addToast, t]);
  const complete = useCallback((next: FraudAnalysisResponse) => {
    setResult(next);
    refresh();
  }, [refresh]);
  const open = (tab: DeepDiveTab) => {
    setFocus(tab);
    onChangeView(claimViewForDetail(tab));
  };
  const start = () => { if (!status.isLoading) setStartRequest((current) => current + 1); };
  // Reuse the analysis tabs, but never derive motor cover, damages or a payout from property markdown.
  const details = (tab: DeepDiveTab) => {
    const citations = assessment?.policy_citations ?? [];
    const payout = data.estimatedAmount == null ? '' : formatAmount(data.estimatedAmount, currency, locale);
    const decision = claimCommunicationStatus(application);
    switch (tab) {
      case 'summary': {
        const review = estimate && !data.settlement ? td('estimate.review') : '';
        const topics = {
          overview: review || data.claimSummaryText,
          damages: data.damageAreas.map(area => `${damageLocation(area.location, td)} · ${damageSummary(area, td)}`).join('\n\n'),
          risk: assessment?.fraud_indicators?.map(flag => flag.description).join('\n\n') ?? '',
          decision: [review, assessment?.liability?.liability_notes, ...citations.map(c => c.citation_text)].filter(Boolean).join('\n\n'),
        };
        return <>
          {checks.aurora && <AuroraEvidenceSummary applicationId={application.id} savedOnly />}
          <SummaryTab topics={topics} aiSummary={Object.values(topics).filter(Boolean).join('\n\n')} damages={[]}
            analyzing={run.analyzing} onRelaunch={() => setLaunchOpen(true)} />
        </>;
      }
      case 'cover':
        return <div className="space-y-4 text-sm">
          <LabelSection title={t('coverTab.checks')} labels={application.context_labels ?? []} />
          {citations.length === 0 && !application.context_labels?.length && <p>{t('coverTab.noCoverage')}</p>}
          {citations.map((citation, index) => (
            <blockquote key={index} className="border-l-2 border-[#2EC4B6] pl-3">
              <strong>{[citation.policy_name, citation.section].filter(Boolean).join(' · ')}</strong>
              <p>{citation.citation_text}</p>
            </blockquote>
          ))}
          {estimate && <RepairEstimatePanel estimate={estimate} />}
        </div>;
      case 'fraud':
        return <FraudTab result={fraud} running={status.isLoading} progress={status.progress} stale={stale} onOpenReport={() => setFraudOpen(true)} onRun={start} />;
      case 'comparison':
        return <MotorStatementComparison key={`${application.id}-${locale}`} current={application} applications={applications} />;
      case 'web':
        return <WebCheckTab web={fraud?.web_intelligence} relevant={checks.web} place={checks.place} running={status.isLoading} onRun={start} />;
      case 'customer':
        return <CustomerTab application={application} customerData={null} linkedCustomerId={application.external_reference ?? null}
          claimNature={field('NatureSinistre', 'CauseOfLoss')} estimatedAmount={data.estimatedAmount}
          insuredName={field('InsuredName', 'NomAssure', 'AssuréNom', 'NomSouscripteur', 'PolicyholderName', 'assure')}
          claimReference={field('ClaimNumber', 'NumeroSinistre', 'ReferenceDossier') || application.external_reference || application.id}
          settlementAmount={reviewPending ? '' : payout}
          decisionStatus={reviewPending && decision === 'approved' ? 'pending' : decision}
          suggestedAddress={field('AdresseAssure', 'LieuSinistre')} suggestedPhone={field('TelephoneAssure')}
          suggestedEmail={field('EmailAssure')} onAffiliated={refresh} />;
      case 'data':
        return <DataTab extractedFields={application.extracted_fields ?? {}} derivedFields={[]} persona="automotive_claims" />;
      case 'pipeline':
        return <PipelineDetails application={application} />;
    }
  };
  const controls = (
    <div className="flex flex-wrap gap-2">
      <button type="button" disabled={status.isLoading} onClick={fraud && !stale ? () => setFraudOpen(true) : start}
        className="inline-flex items-center gap-2 rounded-lg border border-purple-200 bg-purple-50 px-3 py-2 text-sm font-medium text-purple-900 disabled:opacity-50">
        <ShieldCheck className="h-4 w-4" aria-hidden />
        {status.isLoading ? t('kpi.analyzing', { progress: status.progress }) : stale ? t('fraudTab.rerun') : fraud ? t('fraudTab.openReport') : t('fraudTab.run')}
      </button>
      <button type="button" onClick={() => open('comparison')}
        className="inline-flex items-center gap-2 rounded-lg border border-teal-200 bg-teal-50 px-3 py-2 text-sm font-medium text-teal-900">
        <ArrowLeftRight className="h-4 w-4" aria-hidden />{t('drawer.tabs.comparison')}
      </button>
      {checks.web && (
        <button type="button" onClick={() => open('web')} className="inline-flex items-center gap-2 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-2 text-sm font-medium text-indigo-900">
          <Globe className="h-4 w-4" aria-hidden />{t('drawer.tabs.web')}
        </button>
      )}
      <button type="button" onClick={() => open('customer')} className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-medium text-slate-800">
        <HeartHandshake className="h-4 w-4" aria-hidden />{t('workspace.prepareReply')}
      </button>
    </div>
  );
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {status.error && <p role="alert" className="bg-rose-50 p-3 text-sm text-rose-900">{status.error}</p>}
      <div className={view === 'overview' ? 'min-h-0 flex-1 overflow-y-auto bg-slate-100 pb-24' : 'hidden'}>
        {view === 'overview' && application.intake && <div className="px-4 pt-3"><IntakeBanner intake={application.intake} /></div>}
        {view === 'overview' && checks.aurora && <div className="px-4 pt-3 empty:hidden"><AuroraEvidenceSummary key={application.id} savedOnly applicationId={application.id} onOpen={() => onChangeView('weather')} /></div>}
        <MotorOverview key={`${application.id}-${application.analysis_language ?? ''}`} applicationId={application.id}
          data={{ ...data, needsReview: reviewPending }} analysisControls={controls} />
      </div>
      {view !== 'overview' && view !== 'source' && (
        <div className="min-h-0 flex-1 overflow-y-auto bg-slate-100 p-4 pb-24">
          <div className="mx-auto max-w-[1600px] space-y-4">
            {status.isLoading && <p role="status" className="text-sm text-purple-900">{t('kpi.analyzing', { progress: status.progress })}</p>}
            {view === 'analysis' && <ClaimAnalysisSections focus={focus} sections={sections} facts={<details className="rounded-xl border bg-white p-4"><summary className="cursor-pointer font-semibold">{t('facts.title')}</summary>{details('data')}</details>} renderSection={details} />}
            {view === 'documents' && <DocumentsPanel files={application.files || []} applicationId={application.id} />}
            {view === 'customer' && <div className="rounded-xl border bg-white p-5">{details('customer')}</div>}
            {view === 'weather' && <WeatherEvidencePanel applicationId={application.id} claimDate={field('DateSinistre', 'ClaimDate')} showAurora={checks.aurora} webPanel={checks.web ? details('web') : undefined} />}
            {view === 'timeline' && <ChronologicalOverview application={application} persona="automotive_claims" fullWidth />}
            {view === 'data' && details('data')}
            {view === 'pipeline' && details('pipeline')}
          </div>
        </div>
      )}
      <FraudAnalysisPanel applicationId={application.id} variant="headless" open={fraudOpen} onOpenChange={setFraudOpen}
        savedResult={saved} startRequest={startRequest} onFraudComplete={complete} onStatusChange={setStatus} />
      <AnalysisLaunchDialog open={launchOpen} loading={run.loading} error={run.error} canLaunch={!!application.files?.length}
        onClose={() => setLaunchOpen(false)} onLaunch={async () => { if (await run.launch()) setLaunchOpen(false); }} />
      {run.error && !launchOpen && <p role="alert" className="bg-rose-50 p-3 text-sm text-rose-900">{run.error}</p>}
    </div>
  );
}
