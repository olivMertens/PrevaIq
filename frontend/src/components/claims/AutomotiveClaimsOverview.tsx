/**
 * Automotive Claims Overview Component - Compact Layout
 *
 * Decision bar + fraud panel at top (like Sinistres Habitation),
 * then summary, risk analysis, evidence, damage assessment.
 */

'use client';

import React, { useState, useCallback, useRef } from 'react';
import {
  Car, FileText, AlertTriangle, XCircle, ScanSearch,
  Upload, RefreshCw, Shield, Sparkles, RotateCcw,
  Play, Clock, ChevronRight, Eye
} from 'lucide-react';
import PDFViewer from './PDFViewer';
import DamageViewer from './DamageViewer';
import RepairEstimatePanel from './RepairEstimatePanel';
import FraudAnalysisPanel from './FraudAnalysisPanel';
import CommunicationClientPanel from './CommunicationClientPanel';
import CustomerAffiliationBanner from './CustomerAffiliationBanner';
import { severityFromSentiment } from './sentimentTone';
import UnderwritingDecisionFooter from '@/components/UnderwritingDecisionFooter';
import { MediaItem, getMediaUrl, runUnderwritingAnalysis, getApplication } from '@/lib/api';
import { previewUrl } from '@/lib/media';
import { getApplicationDisplayTitle, textValue } from '@/lib/applicationDisplay';
import { damageLocation, damageSummary } from '@/lib/damageDisplay';
import { isTwoWheeler } from '@/lib/motorEstimate';
import useAutomotiveClaimData from './useAutomotiveClaimData';
import { useTranslations, useLocale } from 'next-intl';
import { formatAmount, isCurrencyCode } from '@/lib/currency';
import { useApplicationCurrency } from '@/lib/CurrencyProvider';

interface AutomotiveClaimsOverviewProps {
  applicationId: string;
  displayTitle?: string;
  isLoading?: boolean;
  onApprove?: () => void;
  onAdjust?: () => void;
  onDeny?: () => void;
  onInvestigate?: () => void;
  analysisControls?: React.ReactNode;
}

const INDICATOR_KEYS: Record<string, string> = {
  documentation: 'documentation', pattern: 'pattern', behavioral: 'behavioral',
  financial: 'financial', timeline: 'timeline', timing: 'timeline', general: 'general',
  damage: 'damage', estimate: 'estimate',
};
function indicatorLabel(value: string, t: (key: string) => string): string {
  const key = value.toLowerCase().trim();
  return Object.hasOwn(INDICATOR_KEYS, key) ? t(`automotive.indicator.${INDICATOR_KEYS[key]}`) : value;
}

function getExtractedText(extractedFields: Record<string, unknown>, keys: string[]): string {
  for (const key of keys) {
    const direct = extractedFields[key];
    const matched =
      direct ||
      Object.entries(extractedFields).find(([fieldKey]) => fieldKey.endsWith(`:${key}`))?.[1];
    if (matched && typeof matched === 'object' && 'value' in matched) {
      const value = textValue((matched as { value: unknown }).value);
      if (value) return value;
    }
    const value = textValue(matched);
    if (value) return value;
  }
  return '';
}

export function AutomotiveClaimsOverview(props: AutomotiveClaimsOverviewProps) {
  const data = useAutomotiveClaimData(props.applicationId);
  return <MotorOverview {...props} data={data} />;
}

export function MotorOverview({
  applicationId,
  data: d,
  displayTitle,
  isLoading = false,
  analysisControls,
}: AutomotiveClaimsOverviewProps & { data: ReturnType<typeof useAutomotiveClaimData> }) {
  const t = useTranslations('claimsModals');
  const td = useTranslations('damage');
  const tPersona = useTranslations('persona.labels');
  const locale = useLocale();
  const applicationCurrency = useApplicationCurrency(d.application);
  const estimate = d.assessment?.repair_estimate;
  const currency = isCurrencyCode(estimate?.currency) ? estimate.currency : applicationCurrency;
  const Icon = !d.assessment || d.unidentified || isTwoWheeler(d.vehicleType) ? ScanSearch : Car;
  const formatCurrency = (value: number | null) =>
    value == null ? td('zoneEstimate.notPriced') : formatAmount(value, currency, locale, { maximumFractionDigits: 0 });
  const payout = formatCurrency(d.estimatedAmount);

  const [selectedPDF, setSelectedPDF] = useState<MediaItem | null>(null);
  const [selectedImage, setSelectedImage] = useState<MediaItem | null>(null);
  const [showVideoModal, setShowVideoModal] = useState(false);
  const [aiAnalyzing, setAiAnalyzing] = useState(false);
  const needsReview = d.needsReview || d.isRefreshing || d.isUploading || aiAnalyzing;
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const resolvedDisplayTitle = d.unidentified ? undefined : d.application
    ? getApplicationDisplayTitle(d.application, locale)
    : displayTitle;

  const handleRelaunchAI = useCallback(async () => {
    if (aiAnalyzing) return;
    setAiAnalyzing(true);
    try {
      await runUnderwritingAnalysis(applicationId, undefined, true, locale);
      if (pollRef.current) clearInterval(pollRef.current);
      pollRef.current = setInterval(async () => {
        try {
          const app = await getApplication(applicationId);
          if (app.processing_status !== 'analyzing') {
            if (pollRef.current) clearInterval(pollRef.current);
            pollRef.current = null;
            setAiAnalyzing(false);
            d.fetchClaimData();
          }
        } catch { /* ignore polling errors */ }
      }, 3000);
      setTimeout(() => { if (pollRef.current) { clearInterval(pollRef.current); pollRef.current = null; setAiAnalyzing(false); } }, 120000);
    } catch (err) {
      setAiAnalyzing(false);
      const msg = err instanceof Error ? err.message : String(err);
      d.setError(msg || t('analysisFailed'));
    }
  }, [applicationId, aiAnalyzing, d, locale, t]);

  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-red-600" />
        <span className="ml-4 text-slate-600">{t('processingClaim')}</span>
      </div>
    );
  }

  return (
    <div className="bg-slate-100">
      {/* ── Header strip ── */}
      <div className="bg-white border-b border-slate-200 px-4 py-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex min-w-0 items-center gap-3 break-words">
            <div className="p-1.5 bg-slate-100 rounded-lg"><Icon className="h-5 w-5 text-slate-700" aria-hidden /></div>
            <div>
              <h1 className="text-lg font-semibold text-slate-900">{resolvedDisplayTitle || `${t('automotiveClaimTitle')}${applicationId}`}</h1>
              <p className="text-xs text-slate-500">{estimate && <>{td(`vehicleTypes.${d.vehicleType}`)} · </>}{d.mediaItems.length} {t('evidenceFiles').toLowerCase()}</p>
            </div>
          </div>
          {/* Payout KPI strip */}
          <div className="flex flex-wrap items-center gap-3 xl:gap-6">
            <div className="text-right">
              <p className="text-[10px] text-emerald-600 font-medium uppercase tracking-wider">{t('recommendedPayout')}</p>
              <p className={`font-bold ${needsReview ? 'text-base text-amber-700' : 'text-2xl text-emerald-700'}`}>{needsReview ? t('reviewRequired') : payout}</p>
            </div>
            <div className="h-10 w-px bg-slate-200" />
            <div className="flex gap-4 text-center text-xs text-slate-500">
              <div><p className="text-lg font-bold text-slate-900">{d.mediaItems.length}</p>{t('evidenceFiles')}</div>
              <div><p className="text-lg font-bold text-slate-900">{d.assessment?.damage_areas?.length || 0}</p>{t('damageAreas')}</div>
              <div><p className={`text-lg font-bold ${(d.assessment?.fraud_indicators?.length || 0) > 0 ? 'text-amber-600' : 'text-slate-900'}`}>{d.assessment?.fraud_indicators?.length || 0}</p>{t('fraudFlags')}</div>
            </div>
            <div className="h-10 w-px bg-slate-200" />
            <label className="flex items-center gap-1.5 px-3 py-1.5 text-sm bg-slate-100 text-slate-700 rounded-lg hover:bg-slate-200 cursor-pointer transition-colors">
              <Upload className="w-4 h-4" />{d.isUploading ? t('uploading') : t('uploadEvidence')}
              <input type="file" multiple accept="image/*,video/*,.pdf" onChange={d.handleFileUpload} className="hidden" disabled={d.isUploading} />
            </label>
            <button
              onClick={handleRelaunchAI}
              disabled={aiAnalyzing}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium text-indigo-600 bg-indigo-50 rounded-lg hover:bg-indigo-100 transition-colors disabled:opacity-50"
              title={t('reanalyzeAI')}
            >
              <RotateCcw className={`w-3.5 h-3.5 ${aiAnalyzing ? 'animate-spin' : ''}`} />
              {aiAnalyzing ? t('analyzing') : t('reanalyzeAI')}
            </button>
            <button onClick={d.fetchClaimData} disabled={d.isRefreshing} title={t('refreshFile')} aria-label={t('refreshFile')} className="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 transition-colors disabled:opacity-50">
              <RefreshCw className={`w-4 h-4 ${d.isRefreshing ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </div>
      </div>

      {/* ── Decision bar — sticky below header (like Habitation) ── */}
      <UnderwritingDecisionFooter applicationId={applicationId} position="top" hasBlockingFindings={needsReview} blockConditionalApproval />

      {/* ── Fraud analysis — surfaced right below the decision banner (like Habitation) ── */}
      <div className="mx-4 mt-2">
        {analysisControls ?? <FraudAnalysisPanel applicationId={applicationId} />}
      </div>
      {!analysisControls && (
        <>
          <CommunicationClientPanel
            applicationId={applicationId}
            insuredName={getExtractedText(d.application?.extracted_fields || {}, ['InsuredName', 'NomAssure', 'AssuréNom', 'NomSouscripteur', 'PolicyholderName', 'assure'])}
            claimReference={d.application?.external_reference || applicationId.slice(0, 8)}
            decisionStatus="pending"
            boardLabel={tPersona('automotive_claims')}
            severity={severityFromSentiment(d.application?.sentiment_analysis)}
          />
          {d.application && !d.application.external_reference && (
            <CustomerAffiliationBanner
              applicationId={applicationId}
              suggestedName={getExtractedText(d.application.extracted_fields || {}, ['InsuredName', 'NomAssure', 'AssuréNom', 'NomSouscripteur', 'PolicyholderName', 'assure'])}
              suggestedPhone={getExtractedText(d.application.extracted_fields || {}, ['TelephoneAssure'])}
              suggestedEmail={getExtractedText(d.application.extracted_fields || {}, ['EmailAssure'])}
              onAffiliated={() => d.fetchClaimData()}
            />
          )}
        </>
      )}

      {/* ── Error Banner ── */}
      {d.error && (
        <div className="mx-4 mt-2 bg-rose-50 border border-rose-200 rounded-lg px-4 py-2 flex items-center gap-3">
          <AlertTriangle className="w-4 h-4 text-rose-600 flex-shrink-0" />
          <p className="text-sm text-rose-700">{d.error}</p>
          <button onClick={() => d.setError(null)} title={t('closeError')} aria-label={t('closeError')} className="ml-auto text-rose-600 hover:text-rose-800"><XCircle className="w-4 h-4" /></button>
        </div>
      )}

      {/* ── Grid layout (like Habitation) ── */}
      <div className="bg-white border-t border-slate-200 [overflow-wrap:anywhere]">
        {/* ROW 1: Synthèse IA + Analyse des risques + Pièces */}
        <div className="grid divide-y divide-slate-200 lg:grid-cols-12 lg:divide-x lg:divide-y-0">
          {/* Synthèse IA — col 1-5 */}
          <div className="min-w-0 lg:col-span-5">
            <div className="px-3 py-2 border-b border-slate-100 flex flex-wrap items-center gap-2 bg-slate-50">
              <Icon className="w-4 h-4 text-slate-700" aria-hidden />
              <span className="font-semibold text-slate-900 text-sm">{t('claimSummary')}</span>
              <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full text-[10px] font-medium bg-indigo-50 text-indigo-600 border border-indigo-100"><Sparkles className="w-3 h-3" />{t('aiAnalysis')}</span>
              <span className={`ml-auto inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-xs font-medium ${d.severityInfo.bgColor} ${d.severityInfo.textColor} border ${d.severityInfo.borderColor}`}>
                {d.severityInfo.label || t('pendingAssessment')}
              </span>
            </div>
            <div className="p-3 text-xs text-slate-700 space-y-3">
              {estimate && !d.settlement ? (
                <div role="status" className="rounded-lg bg-amber-50 p-3 text-amber-900">
                  <strong>{td('estimate.review')}</strong>
                  {d.reasons.map(reason => <p key={reason}>{td(`estimate.reason.${reason}`)}</p>)}
                </div>
              ) : d.claimSummaryText ? (
                <p className="leading-relaxed">{d.claimSummaryText}</p>
              ) : d.assessment?.damage_areas && d.assessment.damage_areas.length > 0 ? (
                  <p className="leading-relaxed">
                    {t('claimDamageSummary', { zones: d.damageAreas.length, total: formatCurrency(d.totalEstimate) })}
                    {d.assessment.fraud_indicators && d.assessment.fraud_indicators.length > 0 && <> <span className="text-amber-600">⚠ {t('fraudIndicatorsDetected', { count: d.assessment.fraud_indicators.length })}</span></>}
                  </p>
                ) : (
                <p className="text-slate-500 italic">{t('processingEvidence')}</p>
              )}
              {/* Key Findings inline */}
              {(d.assessment?.damage_areas?.length || 0) > 0 && (
                <div className="space-y-1.5">
                  <div className="text-[10px] font-medium text-slate-500 uppercase tracking-wider">{t('keyFindings')}</div>
                  {d.assessment?.damage_areas?.slice(0, 4).map((area, idx) => (
                    <div key={idx} className="flex items-start gap-2 p-1.5 bg-slate-50 rounded-lg">
                      <span className={`px-1 py-0.5 text-[9px] font-medium rounded ${area.severity === 'severe' ? 'bg-rose-100 text-rose-700' : area.severity === 'moderate' ? 'bg-amber-100 text-amber-700' : 'bg-emerald-100 text-emerald-700'}`}>
                        {area.severity ? t(`automotive.severity.${area.severity.toLowerCase()}`) : ''}
                      </span>
                      <div className="flex-1 min-w-0">
                        <p className="text-[11px] font-medium text-slate-900">{damageLocation(area.location, td)}</p>
                        <p className="text-[11px] text-slate-600">{damageSummary(area, td)}</p>
                      </div>
                    </div>
                  ))}
                </div>
              )}
              {/* Fraud indicators */}
              {(d.assessment?.fraud_indicators?.length || 0) > 0 && (
                <div className="space-y-1.5">
                  <div className="text-[10px] font-medium text-amber-600 uppercase tracking-wider">{t('fraudAlerts')}</div>
                  {d.assessment?.fraud_indicators?.map((indicator, idx) => (
                    <div key={`fraud-${idx}`} className="flex items-start gap-2 p-1.5 bg-amber-50 rounded-lg border border-amber-200">
                      <AlertTriangle className="w-3 h-3 text-amber-600 mt-0.5 flex-shrink-0" />
                      <div className="flex-1 min-w-0">
                        <p className="text-[11px] font-medium text-amber-800">{indicatorLabel(indicator.indicator_type, t)}</p>
                        <p className="text-[11px] text-amber-700">{indicator.description}</p>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Analyse des risques — col 6-8 */}
          <div className="min-w-0 lg:col-span-3">
            <div className="px-3 py-2 border-b border-slate-100 flex items-center gap-2 bg-slate-50 flex-shrink-0">
              <Shield className="w-4 h-4 text-red-600" />
              <span className="font-semibold text-slate-900 text-sm">{t('claimRiskAnalysis')}</span>
              <span className={`ml-auto text-xs font-medium ${d.severityInfo.textColor}`}>{d.severityInfo.label}</span>
            </div>
            <div className="p-3 text-xs space-y-3">
              {d.assessment?.liability && (
                <p className="text-slate-700 leading-relaxed">
                  {d.assessment.liability.fault_determination === 'at_fault' ? t('claimantAtFault')
                    : d.assessment.liability.fault_determination === 'not_at_fault' ? t('claimantNotAtFault')
                    : ['shared', 'disputed', 'shared_fault'].includes(d.assessment.liability.fault_determination.toLowerCase())
                      ? t('liabilityShared') : t('liabilityPending')}
                  {d.assessment.liability.fault_percentage > 0 && (
                    <> {t('liabilityShare', { percentage: d.assessment.liability.fault_percentage })}</>
                  )}
                  {d.assessment.fraud_indicators && d.assessment.fraud_indicators.length > 0
                    ? ` ${t('fraudRequiresReview', { count: d.assessment.fraud_indicators.length })}`
                    : ` ${t('noFraudDetected')}`}
                </p>
              )}
              <div className="pt-2 border-t border-slate-100">
                <div className="text-[10px] font-medium text-slate-500 uppercase tracking-wider mb-1">{t('payoutRecommendation')}</div>
                <div className="flex items-center gap-2">
                  <span className={`text-sm font-semibold ${needsReview ? 'text-amber-600' : 'text-emerald-600'}`}>
                    {needsReview ? t('reviewRequired') : t('approve')}
                  </span>
                </div>
                {!needsReview && d.estimatedAmount != null && <p className="text-slate-600 mt-1">{t.rich('recommendedAmount', { amount: payout, strong: (chunks) => <strong className="text-slate-900">{chunks}</strong> })}</p>}
              </div>
            </div>
          </div>

          {/* Pièces justificatives — col 9-12 */}
          <div className="min-w-0 lg:col-span-4">
            <div className="px-3 py-2 border-b border-slate-100 flex items-center gap-2 bg-slate-50 flex-shrink-0">
              <FileText className="w-4 h-4 text-amber-600" />
              <span className="font-semibold text-slate-900 text-sm">{t('automotive.attachments', { count: d.mediaItems.length })}</span>
            </div>
            <div className="p-3 space-y-2">
              {/* Photos */}
              {d.images.length > 0 && (
                <div>
                  <div className="text-[10px] font-medium text-slate-500 uppercase tracking-wider mb-1">{t('photos')} ({d.images.length})</div>
                  {d.images.map((img) => (
                    <button type="button" key={img.media_id} className="flex w-full items-center gap-2 p-1 rounded text-left hover:bg-slate-50" onClick={() => setSelectedImage(img)}>
                      <span className="w-8 h-8 rounded overflow-hidden bg-slate-100 flex-shrink-0"><img src={previewUrl(getMediaUrl(img.url), 'thumb')} alt="" loading="lazy" decoding="async" className="w-full h-full object-cover" /></span>
                      <span className="text-[11px] text-slate-900 truncate flex-1">{img.filename}</span>
                      <Eye className="w-3 h-3 text-slate-400" />
                    </button>
                  ))}
                </div>
              )}
              {/* Documents */}
              {d.documents.length > 0 && (
                <div>
                  <div className="text-[10px] font-medium text-slate-500 uppercase tracking-wider mb-1">{t('documents')} ({d.documents.length})</div>
                  {d.documents.map((doc) => (
                    <button type="button" key={doc.media_id} className="flex w-full items-center gap-2 p-1 rounded text-left hover:bg-slate-50" onClick={() => setSelectedPDF(doc)}>
                      <span className="w-6 h-8 rounded bg-rose-50 border border-rose-200 flex items-center justify-center flex-shrink-0"><FileText className="w-3 h-3 text-rose-500" /></span>
                      <span className="text-[11px] text-slate-900 truncate flex-1">{doc.filename}</span>
                      <Eye className="w-3 h-3 text-slate-400" />
                    </button>
                  ))}
                </div>
              )}
              {/* Vidéos */}
              {d.videos.length > 0 && (
                <div>
                  <div className="text-[10px] font-medium text-slate-500 uppercase tracking-wider mb-1">{t('videos')} ({d.videos.length})</div>
                  {d.videos.map((vid) => (
                    <button type="button" key={vid.media_id} className="flex w-full items-center gap-2 p-1 rounded text-left hover:bg-slate-50" onClick={() => setShowVideoModal(true)}>
                      <span className="w-8 h-8 rounded bg-slate-800 flex items-center justify-center flex-shrink-0"><Play className="w-3 h-3 text-white" /></span>
                      <span className="text-[11px] text-slate-900 truncate flex-1">{vid.filename}</span>
                      <ChevronRight className="w-3 h-3 text-slate-400" />
                    </button>
                  ))}
                </div>
              )}
              {d.mediaItems.length === 0 && <p className="text-xs text-slate-500 italic text-center py-4">{t('noEvidenceItem')}</p>}
            </div>
          </div>
        </div>

        {/* ROW 2: Chronologie | Dommages */}
        <div className="grid divide-y divide-slate-200 border-t border-slate-200 lg:grid-cols-12 lg:divide-x lg:divide-y-0">
          <div className="min-w-0 lg:col-span-4">
            <div className="px-3 py-2 border-b border-slate-100 flex items-center gap-2 bg-slate-50 flex-shrink-0">
              <Clock className="w-4 h-4 text-indigo-600" />
              <span className="font-semibold text-slate-900 text-sm">{t('chronology')}</span>
            </div>
            <div className="p-3">
              <div className="space-y-2">
                {d.timelineEvents.map((e, i) => (
                  <div key={i} className="flex items-start gap-2 text-xs">
                    <div className="w-10 text-slate-400 flex-shrink-0 font-mono text-[10px]">{e.date}</div>
                    <div className={`w-1.5 h-1.5 rounded-full mt-1.5 flex-shrink-0 ${e.impact === 'supports' ? 'bg-emerald-500' : e.impact === 'disputes' ? 'bg-rose-500' : 'bg-slate-300'}`} />
                    <div className="min-w-0">
                      <div className="font-medium text-slate-900">{e.type}</div>
                      {e.desc && <div className="text-slate-500">{e.desc}</div>}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="min-w-0 lg:col-span-8">
            <div className="px-3 py-2 border-b border-slate-100 flex items-center gap-2 bg-slate-50 flex-shrink-0">
              <AlertTriangle className="w-4 h-4 text-amber-600" />
              <span className="font-semibold text-slate-900 text-sm">{t('damagesObserved')}</span>
              {d.damageAreas.length > 0 && (
                <span className="ml-auto text-xs text-slate-500">{t('damageZoneCount', { count: d.damageAreas.length })}</span>
              )}
            </div>
            <div className="p-3">
              {d.damageAreas.length > 0 ? (
                <DamageViewer damageAreas={d.damageAreas} totalEstimate={d.totalEstimate} vehicleType={d.vehicleType} partial={d.partial}
                  currency={currency} vatRate={estimate?.vat_rate} images={d.images} onOpenImage={setSelectedImage} />
              ) : !d.reasons.includes('unassigned_vehicle') && (
                <p className="text-xs text-slate-500 italic text-center py-4">{t('automotive.noDamage')}</p>
              )}
              {d.assessment?.repair_estimate && <RepairEstimatePanel estimate={d.assessment.repair_estimate} />}
            </div>
          </div>
        </div>
      </div>

      {/* ── Modals ── */}
      {selectedPDF && <PDFViewer url={selectedPDF.url} filename={selectedPDF.filename} onClose={() => setSelectedPDF(null)} />}

      {selectedImage && (
        <div className="fixed inset-0 z-50 bg-black/90 flex items-center justify-center" onClick={() => setSelectedImage(null)}>
          <button onClick={() => setSelectedImage(null)} title={t('closeImage')} aria-label={t('closeImage')} className="absolute top-4 right-4 p-2 rounded-full bg-white/10 hover:bg-white/20 transition-colors"><XCircle className="w-6 h-6 text-white" /></button>
          <img src={previewUrl(getMediaUrl(selectedImage.url), 'screen')} alt={selectedImage.filename} decoding="async" className="max-w-[90vw] max-h-[90vh] object-contain" />
          <div className="absolute bottom-4 left-1/2 -translate-x-1/2 bg-black/70 text-white px-4 py-2 rounded-lg">{selectedImage.filename}</div>
        </div>
      )}

      {showVideoModal && d.selectedVideo && (
        <div className="fixed inset-0 z-50 bg-black/90 flex items-center justify-center" onClick={() => setShowVideoModal(false)}>
          <button onClick={() => setShowVideoModal(false)} title={t('closeVideo')} aria-label={t('closeVideo')} className="absolute top-4 right-4 p-2 rounded-full bg-white/10 hover:bg-white/20 transition-colors"><XCircle className="w-6 h-6 text-white" /></button>
          <video src={getMediaUrl(d.selectedVideo.url)} controls autoPlay className="max-w-[90vw] max-h-[90vh]" onClick={(e) => e.stopPropagation()} />
        </div>
      )}

    </div>
  );
}

export default AutomotiveClaimsOverview;