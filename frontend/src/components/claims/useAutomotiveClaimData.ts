'use client';

import { useState, useEffect, useCallback } from 'react';
import { useLocale, useTranslations } from 'next-intl';
import {
  APIError,
  ClaimAssessmentResponse,
  type FraudOverallAssessment,
  MediaItem,
  Keyframe,
  AdjusterDecisionRequest,
  getClaimAssessment,
  getClaimMedia,
  getVideoKeyframes,
  updateAdjusterDecision,
  uploadClaimFiles,
  startProcessing,
  searchClaimsPolicies,
  ClaimsPolicySearchResult,
  getApplication,
} from '@/lib/api';
import type { ApplicationMetadata } from '@/lib/types';
import { useToast } from '@/lib/ToastProvider';
import { isWorkbenchSystem } from '@/lib/brand';
import { applicationCurrency, formatAmount, isCurrencyCode, parseAmount } from '@/lib/currency';
import { motorClaimDisplay, motorVehicleName } from '@/lib/motorEstimate';
import { parseTimelineDate } from '@/lib/timelineDates';

// Extraction of the added files and the new analysis of the whole claim.
const PROCESSING_TIMEOUT_MS = 300_000;

interface ClaimDataOptions {
  fraud?: FraudOverallAssessment;
  /** Language the case analysis is shown in: the assessment is reloaded when it changes. */
  analysisLanguage?: string | null;
  /** Receives the case once the files added from this view have been processed. */
  onCaseUpdate?: (application: ApplicationMetadata) => void;
}

export default function useAutomotiveClaimData(
  applicationId: string,
  { fraud, analysisLanguage, onCaseUpdate }: ClaimDataOptions = {},
) {
  const { addToast } = useToast();
  const t = useTranslations('claims');
  const locale = useLocale();
  const [assessment, setAssessment] = useState<ClaimAssessmentResponse | null>(null);
  const [application, setApplication] = useState<ApplicationMetadata | null>(null);
  const [mediaItems, setMediaItems] = useState<MediaItem[]>([]);
  const [keyframes, setKeyframes] = useState<Keyframe[]>([]);
  const [videoDuration, setVideoDuration] = useState(0);
  const [selectedVideoId, setSelectedVideoId] = useState<string | null>(null);
  const [policyResults, setPolicyResults] = useState<ClaimsPolicySearchResult[]>([]);
  const [policyQuery, setPolicyQuery] = useState('');
  const [isSearchingPolicies, setIsSearchingPolicies] = useState(false);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [decisionNotes, setDecisionNotes] = useState('');
  const [adjustedAmount, setAdjustedAmount] = useState<number | undefined>();
  const [error, setError] = useState<string | null>(null);
  const display = motorClaimDisplay(assessment, application, fraud);

  const fetchClaimData = useCallback(async () => {
    setIsRefreshing(true);
    setError(null);
    try {
      const [assessmentData, mediaData, appData] = await Promise.all([
        getClaimAssessment(applicationId, locale).catch((err: unknown) => {
          if (!(err instanceof APIError && err.status === 404)) {
            console.error('Failed to fetch claim assessment:', err);
            setError(t('automotive.loadFailed'));
          }
          return null;
        }),
        getClaimMedia(applicationId),
        getApplication(applicationId, locale),
      ]);
      setAssessment(assessmentData);
      setApplication(appData);
      setMediaItems(mediaData.media_items);

      const firstVideo = mediaData.media_items.find((m) => m.media_type === 'video');
      if (firstVideo) {
        setSelectedVideoId(firstVideo.media_id);
        const keyframeData = await getVideoKeyframes(applicationId, firstVideo.media_id);
        setKeyframes(keyframeData.keyframes);
        setVideoDuration(keyframeData.duration);
      }
    } catch (err) {
      console.error('Failed to fetch claim data:', err);
      setError(err instanceof Error ? err.message : t('automotive.loadFailed'));
    } finally {
      setIsRefreshing(false);
    }
    // analysisLanguage: reload once the analysis translation is ready.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [applicationId, t, locale, analysisLanguage]);

  useEffect(() => {
    fetchClaimData();
  }, [fetchClaimData]);

  const handleFileUpload = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const input = event.target;
    const files = Array.from(input.files ?? []);
    input.value = ''; // the same file can be chosen again
    if (files.length === 0) return;
    setIsUploading(true);
    setError(null);
    const fail = (message: string) => {
      setError(message);
      addToast('error', message);
    };
    try {
      const { added, duplicates } = await uploadClaimFiles(applicationId, files);
      if (duplicates.length > 0) {
        addToast('warning', t('automotive.uploadDuplicates', { files: duplicates.map((file) => file.filename).join(', ') }));
      }
      if (added.length === 0) return;
      await startProcessing(applicationId, undefined, locale);
      addToast('success', t('automotive.uploadSuccess', { count: added.length }));
      const deadline = Date.now() + PROCESSING_TIMEOUT_MS;
      let updated: ApplicationMetadata | null = null;
      while (Date.now() < deadline) {
        await new Promise((resolve) => setTimeout(resolve, 3000));
        const current = await getApplication(applicationId).catch(() => null);
        if (current && (!current.processing_status || current.processing_status === 'error')) {
          updated = current;
          break;
        }
      }
      if (updated?.processing_status === 'error') fail(t('automotive.uploadProcessingFailed'));
      if (updated) onCaseUpdate?.(updated);
      await fetchClaimData();
    } catch (err) {
      const status = err instanceof APIError ? err.status : 0;
      fail(status === 400 ? t('automotive.uploadUnsupported') : status === 409 ? t('automotive.uploadBusy') : t('automotive.uploadFailed'));
    } finally {
      setIsUploading(false);
    }
  };

  const handlePolicySearch = async () => {
    if (!policyQuery.trim()) return;
    setIsSearchingPolicies(true);
    try {
      const results = await searchClaimsPolicies({ query: policyQuery, top_k: 10 });
      setPolicyResults(results.results);
    } catch (err) {
      console.error('Failed to search policies:', err);
    } finally {
      setIsSearchingPolicies(false);
    }
  };

  const handleDecision = async (
    decision: 'approve' | 'adjust' | 'deny' | 'investigate',
    callbacks?: { onApprove?: () => void; onAdjust?: () => void; onDeny?: () => void; onInvestigate?: () => void }
  ) => {
    if (decision === 'approve' && display.needsReview) return;
    try {
      const request: AdjusterDecisionRequest = {
        decision,
        notes: decisionNotes || undefined,
        approved_amount: decision === 'adjust' ? adjustedAmount : undefined,
      };
      await updateAdjusterDecision(applicationId, request);
      await fetchClaimData();
      addToast('success', t('automotive.decisionSaved', { decision }));
      switch (decision) {
        case 'approve': callbacks?.onApprove?.(); break;
        case 'adjust': callbacks?.onAdjust?.(); break;
        case 'deny': callbacks?.onDeny?.(); break;
        case 'investigate': callbacks?.onInvestigate?.(); break;
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : t('automotive.decisionSaveFailed'));
      addToast('error', t('automotive.decisionSaveFailed'));
    }
  };

  const images = mediaItems.filter((m) => m.media_type === 'image');
  const videos = mediaItems.filter((m) => m.media_type === 'video');
  const documents = mediaItems.filter((m) => m.media_type === 'document');
  const selectedVideo = mediaItems.find((m) => m.media_id === selectedVideoId);

  // Build timeline events from application metadata
  const timelineEvents = (() => {
    if (!application) return [];
    const ef = application.extracted_fields || {};
    const getField = (names: string[]) => {
      for (const name of names) {
        const entry = ef[name] || Object.entries(ef).find(([k]) => k.endsWith(`:${name}`))?.[1];
        if (entry) return String(typeof entry === 'object' && entry !== null && 'value' in entry ? (entry as { value: unknown }).value : entry);
      }
      return '';
    };
    const fmtDate = (d: Date) => `${d.getDate().toString().padStart(2, '0')}/${(d.getMonth() + 1).toString().padStart(2, '0')}`;
    const dateSinistre = getField(['DateSinistre', 'date_sinistre', 'DateOfLoss']);
    const nature = getField(['NatureSinistre', 'CauseOfLoss']);
    const estimate = assessment?.repair_estimate;
    const vehicle = display.unidentified ? '' : (estimate?.vehicle && motorVehicleName(estimate.vehicle))
      || getField(['Vehicule', 'vehicule'])
      || [getField(['VehicleMake', 'MarqueVehicule']), getField(['VehicleModel', 'ModeleVehicule'])].filter(Boolean).join(' ');
    const dateDecl = getField(['DateDeclaration', 'DateReported']);
    const policy = getField(['PolicyNumber', 'NumeroContrat', 'NumeroPolice']);
    const dateClot = getField(['DateCloture']);

    const incidentDate = parseTimelineDate(dateSinistre);
    const createdDate = application.created_at ? new Date(application.created_at) : new Date();
    const events: { date: string; type: string; desc: string; impact: string; sort: number }[] = [];

    if (incidentDate) {
      events.push({ date: fmtDate(incidentDate), type: nature ? t('timeline.incident', { nature }) : t('timeline.incidentOnly'), desc: vehicle, impact: 'disputes', sort: incidentDate.getTime() });
    }

    const declaration = parseTimelineDate(dateDecl);
    if (declaration) {
      events.push({ date: fmtDate(declaration), type: t('timeline.declaration'), desc: policy ? t('timeline.declarationDesc', { contract: policy }) : t('timeline.declarationDescNoContract'), impact: 'supports', sort: declaration.getTime() });
    }

    const amount = estimate ? display.totalEstimate : parseAmount(getField(['MontantEstime', 'montant_facture', 'montant_devis', 'MontantTotal']));
    if (!display.partial && amount != null && Number.isFinite(amount)) {
      const currency = isCurrencyCode(estimate?.currency) ? estimate.currency : applicationCurrency(application);
      const formatted = formatAmount(amount, currency, locale, { maximumFractionDigits: 0 });
      const estimateDate = parseTimelineDate(getField(['EstimateReceivedDate'])) ?? createdDate;
      events.push({ date: fmtDate(estimateDate), type: t('timeline.estimation', { amount: formatted }), desc: t('timeline.estimationDesc'), impact: 'neutral', sort: estimateDate.getTime() });
    }

    events.push({ date: fmtDate(createdDate), type: t('timeline.reception'), desc: t('timeline.receptionDesc'), impact: 'supports', sort: createdDate.getTime() + 1 });

    const completedAt = application.orchestration?.stages?.analysis?.completed_at ?? assessment?.created_at;
    if (completedAt) {
      const completed = new Date(completedAt);
      events.push({ date: fmtDate(completed), type: t('timeline.analysisComplete'), desc: t('timeline.analysisCompleteDesc', { count: (application.files || []).length }), impact: 'supports', sort: completed.getTime() });
    }

    const closure = parseTimelineDate(dateClot);
    if (closure) {
      events.push({ date: fmtDate(closure), type: t('timeline.closure'), desc: t('timeline.closureDesc'), impact: 'supports', sort: closure.getTime() });
    }

    if (application.action_history) {
      for (const action of application.action_history) {
        const actionDate = new Date(action.at);
        const systems = (action.systems || []).filter((s: string) => s && !isWorkbenchSystem(s));
        const badges = systems.map((s: string) => {
          if (s === 'SIU') return '🔍 SIU';
          if (s === 'GED') return '📂 GED';
          if (s === 'Email') return '✉️ Email';
          return s;
        }).join(' · ');
        events.push({
          date: fmtDate(actionDate),
          type: action.decision && t.has(`timeline.decisions.${action.decision}`)
            ? t(`timeline.decisions.${action.decision}`) : action.label,
          desc: badges || action.performed || '',
          impact: action.performed === 'HITL' ? 'disputes' : 'supports',
          sort: actionDate.getTime(),
        });
      }
    }

    events.sort((a, b) => a.sort - b.sort);
    return events.length > 0 ? events : [{ date: '—', type: t('timeline.waiting'), desc: '', impact: 'neutral', sort: 0 }];
  })();

  const claimSummaryText = (() => {
    if (display.unidentified || display.partial || !display.priced) return '';
    const llm = (application as unknown as Record<string, unknown>)?.llm_outputs as
      | Record<string, Record<string, { parsed?: Record<string, unknown>; raw?: string }>>
      | undefined;
    if (llm) {
      for (const section of Object.values(llm)) {
        if (!section || typeof section !== 'object') continue;
        for (const sub of Object.values(section)) {
          const parsed = sub?.parsed;
          if (parsed && typeof parsed.summary === 'string' && parsed.summary.trim()) {
            return parsed.summary.trim();
          }
          if (parsed && typeof parsed.description === 'string' && parsed.description.trim()) {
            return parsed.description.trim();
          }
          if (sub?.raw && typeof sub.raw === 'string' && sub.raw.trim() && !sub.raw.includes('```')) {
            return sub.raw.trim().slice(0, 500);
          }
        }
      }
    }

    const ef = application?.extracted_fields || {};
    const getField = (names: string[]) => {
      for (const name of names) {
        const entry = ef[name] || Object.entries(ef).find(([k]) => k.endsWith(`:${name}`))?.[1];
        if (entry) return String(typeof entry === 'object' && entry !== null && 'value' in entry ? (entry as { value: unknown }).value : entry);
      }
      return '';
    };
    const description = getField(['IncidentDescription', 'DescriptionSinistre', 'NatureSinistre', 'CauseOfLoss']);
    const vehicle = getField(['vehicule', 'VehicleMake', 'MarqueVehicule', 'VehicleModel', 'ModeleVehicule']);
    const date = getField(['DateSinistre', 'date_sinistre']);
    if (description || vehicle || date) {
      return [
        description || t('automotive.declaredClaim'),
        vehicle ? t('automotive.vehicleSummary', { vehicle }) : '',
        date ? t('automotive.claimDateSummary', { date }) : '',
      ].filter(Boolean).join('. ');
    }

    return '';
  })();

  const getRiskLevel = (severity?: ClaimAssessmentResponse['overall_severity']) => {
    if (severity === 'total_loss' || severity === 'severe')
      return { label: t('automotive.riskHigh'), bgColor: 'bg-rose-50', textColor: 'text-rose-700', borderColor: 'border-rose-200' };
    if (severity === 'moderate')
      return { label: t('automotive.riskModerate'), bgColor: 'bg-amber-50', textColor: 'text-amber-700', borderColor: 'border-amber-200' };
    if (severity === 'minor')
      return { label: t('automotive.riskLow'), bgColor: 'bg-emerald-50', textColor: 'text-emerald-700', borderColor: 'border-emerald-200' };
    return { label: '—', bgColor: 'bg-slate-50', textColor: 'text-slate-700', borderColor: 'border-slate-200' };
  };

  return {
    assessment, application, mediaItems, keyframes, videoDuration, selectedVideoId, selectedVideo,
    policyResults, policyQuery, isSearchingPolicies, isRefreshing, isUploading,
    decisionNotes, adjustedAmount, error,
    images, videos, documents, ...display, timelineEvents, claimSummaryText,
    severityInfo: getRiskLevel(assessment?.overall_severity),
    setPolicyQuery, setDecisionNotes, setAdjustedAmount, setError,
    fetchClaimData, handleFileUpload, handlePolicySearch, handleDecision,
    setPolicyResults,
  };
}
