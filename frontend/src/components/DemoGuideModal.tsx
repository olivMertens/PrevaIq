'use client';

import BrandMark from './BrandMark';
import MotorPhotoDemo, { MotorComparisonDemo } from './MotorPhotoDemo';

import { useState } from 'react';
import { useTranslations } from 'next-intl';
import { HelpCircle, X, ChevronDown, ChevronRight, Upload, MessageSquare, CheckCircle, Search, CloudRain, CloudHail, Watch, FileText, ClipboardList, Car, Home, Shield, Users, Stethoscope, Inbox, Send } from 'lucide-react';
import clsx from 'clsx';
import { brand, readableAccent } from '@/lib/brand';

interface Step {
  icon: typeof Upload;
}

interface Scenario {
  id: string;
  icon: typeof CloudRain;
  color: string;
  demoPdf: string;
  steps: Step[];
}

interface ScenarioContent {
  label: string;
  summary: string;
  emptyDemo: string;
  steps: Array<{ title: string; detail: string; tip?: string }>;
}

const DEMO_DIR = brand.demoAssetsDir;

const SCENARIOS: Scenario[] = [
  {
    id: "habitation",
    icon: CloudRain,
    color: "#2563eb",
    demoPdf: `${DEMO_DIR}/property-claims/wine-cellar/declaration-sinistre-habitation.pdf`,
    steps: [
      { icon: CloudRain },
      { icon: Upload },
      { icon: FileText },
      { icon: Shield },
      { icon: MessageSquare },
      { icon: CheckCircle },
    ],
  },
  {
    id: "habitation-ch",
    icon: CloudHail,
    color: "#92400e",
    demoPdf: `${DEMO_DIR}/property-claims/swiss-chocolate-storm/schadenmeldung-geschaeftsversicherung.pdf`,
    steps: [
      { icon: CloudHail },
      { icon: Upload },
      { icon: FileText },
      { icon: Shield },
      { icon: MessageSquare },
      { icon: CheckCircle },
    ],
  },
  {
    id: "habitation-ch-watch",
    icon: Watch,
    color: "#17395c",
    demoPdf: `${DEMO_DIR}/property-claims/swiss-watch-storm/schadenmeldung-geschaeftsversicherung.pdf`,
    steps: [
      { icon: Watch },
      { icon: Upload },
      { icon: FileText },
      { icon: Shield },
      { icon: MessageSquare },
      { icon: CheckCircle },
    ],
  },
  {
    id: "auto",
    icon: Car,
    color: brand.primary,
    demoPdf: `${DEMO_DIR}/automotive-claims/parking-impact/thread2-01-client-accident-auto.pdf`,
    steps: [
      { icon: Car },
      { icon: Upload },
      { icon: FileText },
      { icon: Search },
      { icon: MessageSquare },
      { icon: CheckCircle },
    ],
  },
  {
    id: "auto-pair",
    icon: Search,
    color: brand.primary,
    demoPdf: "frontend/public/demo/motor/",
    steps: [{ icon: Upload }, { icon: Search }, { icon: MessageSquare }],
  },
  {
    id: "auto-cross",
    icon: Users,
    color: brand.primary,
    demoPdf: "frontend/public/demo/motor/niort/",
    steps: [{ icon: Upload }, { icon: Search }, { icon: MessageSquare }],
  },
  {
    id: "auto-constaquick",
    icon: Inbox,
    color: brand.primary,
    demoPdf: "frontend/public/demo/constaquick/",
    steps: [{ icon: Inbox }, { icon: FileText }, { icon: Send }, { icon: Search }],
  },
  {
    id: "sante",
    icon: ClipboardList,
    color: brand.ink,
    demoPdf: `${DEMO_DIR}/health-underwriting/souscription-sante-lefevre.pdf`,
    steps: [
      { icon: ClipboardList },
      { icon: Upload },
      { icon: FileText },
      { icon: Search },
      { icon: MessageSquare },
      { icon: CheckCircle },
    ],
  },
  {
    id: "sante-sinistre",
    icon: Stethoscope,
    color: "#059669",
    demoPdf: `${DEMO_DIR}/health-claims/dental/`,
    steps: [
      { icon: Stethoscope },
      { icon: Upload },
      { icon: FileText },
      { icon: Search },
      { icon: MessageSquare },
      { icon: CheckCircle },
    ],
  },
  {
    id: "hypothecaire",
    icon: Home,
    color: "#059669",
    demoPdf: `${DEMO_DIR}/mortgage-underwriting/primo-accedant/app-mtg-004/`,
    steps: [
      { icon: Home },
      { icon: Upload },
      { icon: FileText },
      { icon: Search },
      { icon: MessageSquare },
      { icon: CheckCircle },
    ],
  },
  {
    id: "client360",
    icon: Users,
    color: "#0ea5e9",
    demoPdf: ``,
    steps: [
      { icon: Users },
      { icon: Search },
      { icon: FileText },
      { icon: ClipboardList },
      { icon: MessageSquare },
      { icon: CheckCircle },
    ],
  },
];

interface DemoGuideModalProps {
  /** Controlled visibility, e.g. opened from the user menu (the trigger button is then hidden). */
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
}

export default function DemoGuideModal({ open, onOpenChange }: DemoGuideModalProps = {}) {
  const t = useTranslations('demoGuide');
  const [internalOpen, setInternalOpen] = useState(false);
  const controlled = open !== undefined;
  const isOpen = controlled ? open : internalOpen;
  const setIsOpen = (value: boolean) => (onOpenChange ? onOpenChange(value) : setInternalOpen(value));
  const [expandedStep, setExpandedStep] = useState<number | null>(0);
  const [scenarioIdx, setScenarioIdx] = useState(0);
  const scenario = SCENARIOS[scenarioIdx];
  const scenarioContent = t.raw(`scenarios.${scenario.id}`) as ScenarioContent;

  if (!isOpen) {
    if (controlled) return null;
    return (
      <button
        onClick={() => setIsOpen(true)}
        className="flex items-center gap-1.5 px-3 py-2 text-sm border rounded-lg transition-colors"
        style={{ color: brand.ink, backgroundColor: `${brand.primary}0D`, borderColor: `${brand.primary}33` }}
        title={t('openTitle')}
        aria-label={t('openTitle')}
      >
        <HelpCircle className="w-4 h-4" aria-hidden />
        <span className="hidden 2xl:inline">{t('openBadge')}</span>
      </button>
    );
  }

  return (
    <>
      {/* Backdrop */}
      <div className="fixed inset-0 bg-black/40 z-50" onClick={() => setIsOpen(false)} />

      {/* Modal */}
      <div role="dialog" aria-label={t('title')} className="fixed top-1/2 left-1/2 z-50 max-h-[92vh] w-[96vw] max-w-6xl -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-2xl bg-white shadow-2xl">
        {/* Header */}
        <div
          className="flex items-center justify-between px-6 py-4 border-b border-slate-200 rounded-t-2xl"
          style={{ background: `linear-gradient(90deg, ${brand.gradientStart}, ${brand.gradientEnd})` }}
        >
          <div className="flex min-w-0 items-center gap-3">
            <div data-theme-static className="flex items-center gap-2 rounded-xl bg-white px-3 py-2 shadow-sm">
              <img src={brand.favicon} alt="" className="h-9 w-9 rounded-lg" />
              <span className="text-sm font-bold tracking-tight" style={{ color: brand.primary }}>
                {brand.name}
              </span>
            </div>
            <div className="min-w-0">
              <h2 className="text-lg font-semibold text-white">
                {t('title')}
              </h2>
              <p className="truncate text-sm font-medium text-white">
                {t('subtitle', { company: brand.companyName, scenario: scenarioContent.label })}
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setIsOpen(false)}
              aria-label={t('close')}
              className="p-1 text-white/70 hover:text-white rounded-lg hover:bg-white/15"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Scenario Tabs */}
        <div className="flex flex-wrap gap-1.5 border-b border-slate-200 bg-slate-50/50 px-4 pt-3">
          {SCENARIOS.map((s, i) => {
            const Icon = s.icon;
            const active = scenarioIdx === i;
            const content = t.raw(`scenarios.${s.id}`) as ScenarioContent;
            return (
              <button
                key={s.id}
                aria-pressed={active}
                onClick={() => { setScenarioIdx(i); setExpandedStep(0); }}
                className={clsx(
                  'flex max-w-full items-center gap-2 rounded-t-xl border-b-2 px-4 py-3 text-left text-sm font-semibold transition-colors',
                  active
                    ? 'bg-white border-current shadow-sm'
                    : 'border-transparent text-slate-600 hover:text-slate-900 hover:bg-white/60'
                )}
                style={active ? { color: readableAccent(s.color) } : {}}
              >
                <Icon className="h-[18px] w-[18px]" />
                {content.label}
              </button>
            );
          })}
        </div>

        {/* Scenario summary */}
        <div className="px-6 py-3 bg-amber-50 border-b border-amber-100 text-sm">
          <p className="font-medium text-amber-800">
            {t('scenarioLabel')}
          </p>
          <p className="text-amber-700">
            {scenarioContent.summary}
          </p>
          {['habitation', 'habitation-ch', 'habitation-ch-watch', 'auto'].includes(scenario.id) && (
            <div className="mt-2 space-y-2 text-sm text-slate-700">
              <p>{t('claimsNavigation')}</p>
              <p>{t('claimsWorkflow')}</p>
              <p>{t('chatHistoryHelp')}</p>
              <details className="text-sm">
                <summary className="cursor-pointer font-medium">{t('displayHelpTitle')}</summary>
                <p className="mt-2">{t('displayHelp')}</p>
                <p className="mt-2">{t('photoTextHelp')}</p>
              </details>
              {['habitation', 'habitation-ch', 'habitation-ch-watch'].includes(scenario.id) && (
                <p>{t('claimsKpiColors')}</p>
              )}
            </div>
          )}
        </div>

        {scenario.id === 'auto-pair' && <MotorPhotoDemo />}
        {scenario.id === 'auto-cross' && <MotorComparisonDemo />}

        {/* Steps */}
        <div className="px-6 py-4 space-y-2">
          {scenario.steps.map((step, i) => {
            const isExpanded = expandedStep === i;
            const Icon = step.icon;
            const content = scenarioContent.steps[i];
            return (
              <div key={i} className="border border-slate-200 rounded-lg overflow-hidden">
                <button
                  aria-expanded={isExpanded}
                  onClick={() => setExpandedStep(isExpanded ? null : i)}
                  className={clsx(
                    'w-full flex items-center gap-3 px-4 py-3 text-left transition-colors',
                    isExpanded ? '' : 'bg-white hover:bg-slate-50'
                  )}
                  style={isExpanded ? { backgroundColor: `${brand.primary}0D` } : undefined}
                >
                  <Icon
                    className={clsx('w-5 h-5 flex-shrink-0', isExpanded ? '' : 'text-slate-400')}
                    style={isExpanded ? { color: brand.ink } : undefined}
                  />
                  <span
                    className={clsx('text-sm font-medium flex-1', isExpanded ? '' : 'text-slate-700')}
                    style={isExpanded ? { color: brand.ink } : undefined}
                  >
                    {content.title}
                  </span>
                  {isExpanded
                    ? <ChevronDown className="w-4 h-4" style={{ color: brand.secondary }} />
                    : <ChevronRight className="w-4 h-4 text-slate-400" />}
                </button>
                {isExpanded && (
                  <div className="px-4 pb-4 pt-1" style={{ backgroundColor: `${brand.primary}08` }}>
                    <p className="text-sm text-slate-600 whitespace-pre-line">
                      {content.detail}
                    </p>
                    {content.tip && (
                      <p className="mt-2 text-xs text-amber-700 bg-amber-50 px-3 py-2 rounded-lg border border-amber-100">
                        💡 {content.tip}
                      </p>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>

        {/* Footer */}
        <div className="flex min-h-[88px] flex-wrap items-center justify-between gap-5 rounded-b-2xl border-t border-slate-200 bg-slate-50 px-6 py-4">
          <div className="flex flex-shrink-0 items-center gap-3">
            <div data-theme-static className="flex h-14 items-center rounded-xl bg-white px-4 shadow-sm ring-1 ring-slate-200">
              <img src="/microsoft-logo-gray.avif" alt="Microsoft" className="h-10 w-auto opacity-100" />
            </div>
            <span className="text-lg font-bold text-slate-700">×</span>
            <div data-theme-static className="flex h-14 items-center rounded-xl bg-white px-4 shadow-sm ring-1 ring-slate-200">
              <BrandMark surface="light" />
            </div>
          </div>
          <p className="min-w-0 flex-1 basis-44 text-center text-xs font-medium text-slate-700 [overflow-wrap:anywhere]">
            {scenario.demoPdf
              ? t('fileLabel', { path: scenario.demoPdf })
              : t('demoLabel', { name: scenarioContent.emptyDemo })}
          </p>
          <button
            onClick={() => setIsOpen(false)}
            className="flex-shrink-0 rounded-lg px-5 py-2.5 text-sm font-semibold text-white"
            style={{ backgroundColor: brand.primary }}
          >
            {t('close')}
          </button>
        </div>
      </div>
    </>
  );
}
