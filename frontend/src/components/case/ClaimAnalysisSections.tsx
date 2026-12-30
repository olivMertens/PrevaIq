'use client';

import { useState } from 'react';
import { useTranslations } from 'next-intl';
import { ANALYSIS_SECTIONS } from '@/lib/claimsWorkspace';
import type { DeepDiveTab } from './caseSignals';
import CaseTabs from './CaseTabs';

type AnalysisSection = (typeof ANALYSIS_SECTIONS)[number] | 'comparison';

interface AnalysisSectionsProps {
  focus?: DeepDiveTab;
  facts?: React.ReactNode;
  /** Sections shown, in order; every analysis section by default. */
  sections?: readonly AnalysisSection[];
  renderSection: (section: AnalysisSection) => React.ReactNode;
}

export default function ClaimAnalysisSections(props: AnalysisSectionsProps) {
  return <AnalysisTabs key={props.focus ?? 'summary'} {...props} />;
}

function AnalysisTabs({focus, facts, sections = ANALYSIS_SECTIONS, renderSection}: AnalysisSectionsProps) {
  const t = useTranslations('caseCockpit');
  const [active, setActive] = useState<AnalysisSection>(
    sections.find((section) => section === focus) ?? 'summary',
  );

  return (
    <div className="space-y-4">
      {facts}
      <CaseTabs idPrefix="claim-analysis" label={t('workspace.analysisSections')}
        tabs={sections.map(id => ({id, label: t(`drawer.tabs.${id}`)}))}
        active={active} onChange={setActive} />
      <section role="tabpanel" id={`claim-analysis-${active}-panel`}
        aria-labelledby={`claim-analysis-${active}-tab`} tabIndex={0}
        className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        {renderSection(active)}
      </section>
    </div>
  );
}
