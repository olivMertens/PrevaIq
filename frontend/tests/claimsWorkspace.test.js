const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const test = require('node:test');
const ts = require('typescript');
const React = require('react');
const { renderToStaticMarkup } = require('react-dom/server');
const { createTranslator } = require('use-intl/core');
const { load, srcDir } = require('./loadTs');
const { neutral, palettes, contrast } = require('../theme.cjs');

const libDir = path.join(srcDir, 'lib');
const workspace = load('claimsWorkspace.ts', libDir);
const urls = load('caseUrl.ts', libDir);
const decisions = load('decisionStyles.ts', path.join(srcDir, 'components', 'case'));
const messages = (locale) => JSON.parse(fs.readFileSync(path.join(srcDir, '..', 'messages', `${locale}.json`), 'utf8'));
const empty = () => null;

function component(relativePath, locale = 'en', stubs = {}) {
  const filename = path.join(srcDir, 'components', relativePath);
  const source = fs.readFileSync(filename, 'utf8');
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, target: ts.ScriptTarget.ES2020, esModuleInterop: true },
  });
  const testModule = { exports: {} };
  const requireComponent = (name) => {
    if (Object.hasOwn(stubs, name)) return stubs[name];
    if (name === 'next-intl') return {
      useLocale: () => locale,
      useTranslations: (namespace) => createTranslator({ locale, messages: messages(locale), namespace }),
    };
    if (name === '@/lib/ToastProvider') return { useToast: () => ({ addToast() {} }) };
    if (name === './decisionStyles') return decisions;
    if (name === './FraudDeclarationCheck' || name === '../FraudDeclarationCheck') {
      return component(path.join('claims', 'FraudDeclarationCheck.tsx'), locale, {
        './fraudDiscrepancy': load('fraudDiscrepancy.ts', path.join(srcDir, 'components', 'claims')),
      });
    }
    if (name === './VehicleOutline') return component(path.join('claims', 'VehicleOutline.tsx'), locale, { '@/lib/brand': load('brand.ts', libDir) });
    if (name === '../claims/sentimentTone') return load('sentimentTone.ts', path.join(srcDir, 'components', 'claims'));
    if (name === '@/lib/brand') return { brand: { primary: '#17395C' } };
    if (name.startsWith('@/lib/')) return load(`${name.slice('@/lib/'.length)}.ts`, libDir);
    return require(name);
  };
  vm.runInThisContext(`(function(module, exports, require) { ${outputText}\n})`, { filename })(testModule, testModule.exports, requireComponent);
  return testModule.exports.default;
}

function elements(node) {
  if (!React.isValidElement(node)) return [];
  return [node, ...React.Children.toArray(node.props.children).flatMap(elements),
    ...React.Children.toArray(node.props.aside).flatMap(elements)];
}

test('auto claims show Aurora and Web IQ only for a declared event, and explain a missing place', () => {
  assert.deepEqual(workspace.claimExternalChecks({ persona: 'automotive_claims' }), { aurora: false, web: false, place: null });
  assert.deepEqual(workspace.claimExternalChecks({ persona: 'habitation_claims' }), { aurora: true, web: true, place: null });
  assert.deepEqual(
    workspace.claimExternalChecks({ persona: 'automotive_claims', external_checks: { aurora: true, web: true, place: '' } }),
    { aurora: true, web: true, place: '' },
  );

  const WebCheckTab = component(path.join('claims', 'property', 'WebCheckTab.tsx'), 'fr');
  const missing = renderToStaticMarkup(React.createElement(WebCheckTab, { web: null, place: '', onRun() {} }));
  assert.match(missing, /Aucune commune du sinistre dans le dossier/);
  assert.doesNotMatch(missing, /<button/);
  const irrelevant = renderToStaticMarkup(React.createElement(WebCheckTab, { web: null, relevant: false, place: 'Issy-les-Moulineaux', onRun() {} }));
  assert.match(irrelevant, /ni événement climatique/);
  const ready = renderToStaticMarkup(React.createElement(WebCheckTab, { web: null, place: 'Issy-les-Moulineaux', onRun() {} }));
  assert.match(ready, /<button/);
});

test('fields read by the LLM fallback are marked AI-inferred instead of 0 % confidence', () => {
  const helpers = path.join(srcDir, 'components', 'claims', 'property');
  const DataTab = component(path.join('claims', 'property', 'DataTab.tsx'), 'fr', {
    '@/lib/api': { getAnalyzerSchema: async () => null },
    './propertyClaimHelpers': load('propertyClaimHelpers.ts', helpers),
  });
  const html = renderToStaticMarkup(React.createElement(DataTab, {
    persona: 'automotive_claims',
    derivedFields: [],
    extractedFields: {
      'llm_extracted:ConstatAmiable': { field_name: 'ConstatAmiable', value: 'non', confidence: 0, source: 'llm_markdown_fallback' },
      'doc.pdf:NumeroContrat': { field_name: 'NumeroContrat', value: 'HZ-2026-004512', confidence: 0.93 },
    },
  }));
  assert.match(html, /Déduit par IA/);
  assert.match(html, /93%/);
  assert.doesNotMatch(html, />0%</);
});

test('motor case facts distinguish the insured from the claimant and reuse translated claim references', () => {
  const { getFieldLabel } = load('propertyClaimHelpers.ts', path.join(srcDir, 'components', 'claims', 'property'));
  for (const locale of ['fr', 'en', 'de']) {
    const t = createTranslator({ locale, messages: messages(locale), namespace: 'claims',
      onError: error => assert.fail(error.message) });
    assert.equal(getFieldLabel('InsuredName', t), t('fields.NomAssure'));
    assert.notEqual(getFieldLabel('Claimant', t), getFieldLabel('InsuredName', t));
    assert.equal(getFieldLabel('NumeroSinistre', t), getFieldLabel('ClaimNumber', t));
    assert.equal(getFieldLabel('ReferenceDossier', t), t('formatLabels.refDossier'));
    assert.notEqual(getFieldLabel('CauseOfLoss', t), 'CauseOfLoss');
    assert.equal(getFieldLabel('ExtraField', t), 'ExtraField');
  }
});

test('auto damage labels cover the vehicle frame and repair codes in all locales', () => {
  const { damageLocation, damageSummary } = load('damageDisplay.ts', libDir);
  for (const [locale, rear, refinish, panel] of [
    ['fr', 'Arrière gauche', 'Remise en peinture', 'Remplacement de l’élément de carrosserie'],
    ['de', 'Hinten links', 'Neulackierung', 'Karosserieteil ersetzen'],
    ['en', 'Rear left', 'Refinish', 'Panel replacement'],
  ]) {
    const t = createTranslator({ locale, messages: messages(locale), namespace: 'damage' });
    assert.equal(damageLocation('rear_left', t), rear);
    assert.equal(damageLocation('Rear Left', t), rear);
    const prose = 'Scratches along the rear bumper';
    assert.equal(damageSummary({ description: prose, damage_types: ['scratch', 'Dent'], repair_method: 'Refinish' }, t),
      `${t('terms.scratch')}, ${t('terms.dent')} · ${refinish}`);
    assert.equal(damageSummary({ description: prose, repair_method: 'Panel Replacement' }, t), panel);
    assert.equal(damageSummary({ description: prose, repair_method: 'panel-replace' }, t), panel);
    // Without a known code the analysis prose is shown as written, never partly translated.
    assert.equal(damageSummary({ description: 'Accident - réparation récente', damage_types: ['éraflure'] }, t),
      'Accident - réparation récente');
  }
});

const repairLines = (locale) => component(path.join('claims', 'RepairLines.tsx'), locale);

test('damage map and cards share labels, and missing confidence is not displayed as a score', () => {
  const Viewer = component(path.join('claims', 'DamageViewer.tsx'), 'fr', {
    '@/lib/CurrencyProvider': { useReferenceCurrency: () => ({currency: 'EUR'}) },
    './RepairLines': repairLines('fr'),
  });
  const html = renderToStaticMarkup(React.createElement(Viewer, {
    damageAreas: [
      {area_id: '1', location: 'rear', severity: 'moderate', estimated_cost: 500, confidence: null},
      {area_id: '2', location: 'rear_left', severity: 'minor', estimated_cost: 250, confidence: 0},
    ],
    totalEstimate: 750, images: [], onOpenImage() {},
  }));
  assert.match(html, /title="Arrière: Modéré/);
  assert.match(html, /title="Arrière gauche: Mineur/);
  assert.match(html, />Arrière gauche</);
  assert.doesNotMatch(html, /rear_left/);
  assert.equal((html.match(/Confiance IA/g) || []).length, 1);
});

test('priced zones show their repair lines with VAT, included parts and unpriced zones', () => {
  const Lines = repairLines('fr');
  const lines = renderToStaticMarkup(React.createElement(Lines, {
    currency: 'EUR', vatRate: 0.2,
    lines: [
      {part: 'rear_bumper', operation: 'replace', labour_level: 'T1', labour_hours: 1.5, paint_hours: 2.5, total_excl_vat: 1000},
      {part: 'tail_light_right', operation: 'repair', labour_level: 'T2', labour_hours: 0.8, paint_hours: 0, total_excl_vat: 100},
    ],
  }));
  assert.match(lines, /Pare-chocs arrière/);
  assert.match(lines, /1,5 h T1 dépose-repose/);
  assert.match(lines, /peinture 2,5 h/);
  assert.match(lines, /1\s200\s€/);  // 1 000 excl. VAT + 20 % VAT
  assert.match(lines, /120\s€/);
  assert.doesNotMatch(lines, /repairParts|terms\./);

  const Viewer = component(path.join('claims', 'DamageViewer.tsx'), 'en', {
    '@/lib/CurrencyProvider': { useReferenceCurrency: () => ({currency: 'EUR'}) },
    './RepairLines': repairLines('en'),
  });
  const html = renderToStaticMarkup(React.createElement(Viewer, {
    damageAreas: [
      {area_id: 'bumper', location: 'rear_right', severity: 'moderate', estimated_cost: 900, priced: true},
      {area_id: 'rear', location: 'rear', severity: 'moderate', estimated_cost: 0, priced: true,
        included_parts: ['rear_bumper'], included_in: ['bumper']},
      {area_id: 'odd', location: 'left', severity: 'minor', estimated_cost: 0, priced: false},
      {area_id: 'partial', location: 'rear_left', severity: 'minor', estimated_cost: 250, priced: true,
        included_parts: ['rear_bumper'], included_in: ['bumper'], repair_lines: [{part: 'rear_panel'}]},
    ],
    totalEstimate: 1150, vatRate: 0.2, images: [], onOpenImage() {},
  }));
  assert.match(html, />Already included</);
  assert.match(html, />Not priced</);
  for (const attr of ['aria-label', 'title']) {
    assert.ok(html.includes(`${attr}="Rear: Moderate - Already included"`));
    assert.ok(html.includes(`${attr}="Left: Minor - Not priced"`));
    assert.match(html, new RegExp(`${attr}="Rear left: Minor - [^"]*250`));
  }
  assert.doesNotMatch(html, /zoneEstimate|€0\b/);
});

test('an unpriced claim does not display a monetary total or a settlement', () => {
  for (const locale of ['en', 'fr', 'de']) {
    const labels = messages(locale).damage;
    const Viewer = component(path.join('claims', 'DamageViewer.tsx'), locale, {
      '@/lib/CurrencyProvider': { useReferenceCurrency: () => ({ currency: 'EUR' }) },
      './RepairLines': repairLines(locale),
    });
    const Panel = component(path.join('claims', 'RepairEstimatePanel.tsx'), locale);
    const viewer = renderToStaticMarkup(React.createElement(Viewer, {
      damageAreas: [{area_id: 'x', location: 'rear', severity: 'severe', estimated_cost: 99999, priced: false}],
      totalEstimate: null, images: [], onOpenImage() {},
    }));
    const panel = renderToStaticMarkup(React.createElement(Panel, {
      estimate: { priced: false, settlement: null, unpriced_areas: ['x'] },
    }));
    assert.equal(viewer.split(`>${labels.zoneEstimate.notPriced}<`).length - 1, 2);
    assert.ok(panel.includes(labels.zoneEstimate.notPriced));
    assert.ok(panel.includes(labels.estimate.missingParts));
    assert.doesNotMatch(viewer + panel, /€|PAY-001/);
  }
});

test('a missing settlement and a zero payout both override old claim amounts', () => {
  const application = {
    llm_outputs: { payout: { analysis: { parsed: { recommended_amount: 8000 } } } },
    extracted_fields: { MontantReparation: { value: '9000 €' } },
  };
  for (const net of [null, 0, 1500]) {
    const state = [{
      repair_estimate: { priced: net !== null, settlement: net === null ? null : { net } },
      payout_recommendation: { recommended_amount: 7000 },
    }, application];
    const useClaim = component(path.join('claims', 'useAutomotiveClaimData.ts'), 'fr', {
      '@/lib/api': {},
      react: { useState: initial => [state.length ? state.shift() : initial, empty], useEffect: empty, useCallback: fn => fn },
    });
    function PayoutProbe() {
      const { estimatedAmount } = useClaim('demo-auto');
      return JSON.stringify(estimatedAmount);
    }
    assert.equal(renderToStaticMarkup(React.createElement(PayoutProbe)), JSON.stringify(net));
  }
});

test.describe('motor assessments', () => {
    const { motorClaimDisplay, motorVehicleName } = load('motorEstimate.ts', libDir);
    const { damageLocation, damagePoint, damageSummary } = load('damageDisplay.ts', libDir);
    const commonParts = ['fairing_left', 'fairing_right', 'mirror_left', 'mirror_right', 'fork', 'front_mudguard', 'headlight',
      'tail_light', 'wheel_front', 'wheel_rear', 'exhaust', 'front_fairing', 'rear_fairing', 'windshield'];
    const motorcycleParts = ['handlebar', 'lever_left', 'lever_right', 'footrest_left', 'footrest_right', 'engine_cover_left',
      'engine_cover_right', 'fuel_tank', 'pannier_left', 'pannier_right', 'frame'];
    const motorArea = (location, index) => ({
      area_id: `zone${index}`, location, severity: 'moderate', estimated_cost: 9999, source_media_id: 'photo', confidence: null,
    });
    const motorEstimate = {
      vehicle: { type: 'motorcycle', make: 'Honda', model: 'CB500F', generation: '2022–2023', source: 'document', year: 2023, tier: null },
      priced: true, garage: null, settlement: null, currency: 'EUR', vat_rate: 0.2, unpriced_areas: [],
      totals: { parts: 100, labour: 50, paint: 0, ingredients: 0, fees: 50, excl_vat: 200, vat: 40, total: 240 },
      fees: [{ code: 'towing', total_excl_vat: 30 }, { code: 'geometry', total_excl_vat: 20 }],
    };

    test('the displayed total includes fees and the catalogue does not repeat the model', () => {
      const Panel = component(path.join('claims', 'RepairEstimatePanel.tsx'), 'fr');
      const estimate = {
        ...motorEstimate, vehicle: { ...motorEstimate.vehicle, generation: 'CB500F' },
        totals: { ...motorEstimate.totals, damage: 180 }, settlement: { net: 90, basis: 'reference' },
      };
      const state = motorClaimDisplay({ repair_estimate: estimate });
      assert.equal(state.totalEstimate, 240);
      const html = renderToStaticMarkup(React.createElement(Panel, { estimate }));
      assert.equal(html.split('CB500F').length - 1, 1);
      assert.equal(motorVehicleName({ make: 'Renault', model: 'Clio', generation: 'Clio V' }), 'Renault Clio V');
      assert.equal(motorVehicleName({ make: 'BMW', model: '320d G20', generation: 'G20' }), 'BMW 320d G20');
    });

    test('an appraisal leaves the reference visible but does not label it as a payout', () => {
      const estimate = { ...motorEstimate, settlement: { net: 90, basis: 'reference' },
        quote: { amount: 480, variance: 1, status: 'independent_appraisal', rule: 'PAY-001-C' } };
      assert.equal(motorClaimDisplay({ repair_estimate: estimate }).needsReview, true);
      for (const locale of ['en', 'fr', 'de']) {
        const Panel = component(path.join('claims', 'RepairEstimatePanel.tsx'), locale);
        const html = renderToStaticMarkup(React.createElement(Panel, { estimate }));
        const labels = messages(locale).damage.estimate;
        assert.ok(html.includes(labels.referenceNet) && html.includes(labels.quoteStatus.independent_appraisal));
        assert.ok(!html.includes(labels.net));
      }
    });

    test('two-wheeler maps localise every priced part, preserve left/right, and link numbered controls to cards', () => {
      for (const locale of ['fr', 'en', 'de']) {
        const t = createTranslator({ locale, messages: messages(locale), namespace: 'damage' });
        const Viewer = component(path.join('claims', 'DamageViewer.tsx'), locale, {
          '@/lib/CurrencyProvider': { useReferenceCurrency: () => ({ currency: 'EUR' }) },
          './RepairLines': repairLines(locale),
        });
        const maps = [];
        for (const type of ['motorcycle', 'scooter']) {
          const parts = type === 'motorcycle' ? [...commonParts, ...motorcycleParts] : commonParts;
          const areas = [...parts, 'fairing_left'].map(motorArea);
          const html = renderToStaticMarkup(React.createElement(Viewer, {
            damageAreas: areas, vehicleType: type, totalEstimate: 0, images: [], onOpenImage() {},
          }));
          assert.ok(html.includes(t(`vehicleTypes.${type}`)));
          assert.equal((html.match(/aria-controls=/g) ?? []).length, areas.length);
          for (const [, id] of html.matchAll(/aria-controls="([^"]+)"/g)) assert.ok(html.includes(`id="${id}"`));
          const outline = html.match(/<svg aria-hidden="true" viewBox="0 0 240 440".*?<\/svg>/)?.[0];
          assert.ok(outline);
          maps.push(outline);
          for (const area of areas) {
            const part = area.location;
            const [x, y] = damagePoint(type, area);
            assert.ok(x > 0 && x < 240 && y > 0 && y < 440);
            if (part.endsWith('_left')) assert.ok(x < 120);
            if (part.endsWith('_right')) assert.ok(x > 120);
            assert.ok(t.has(`repairParts.${part}`));
            assert.ok(html.includes(`title="${damageLocation(part, t)}:`));
          }
          assert.doesNotMatch(html, /damage\.|repairParts\.|NaN/);
        }
        assert.notEqual(maps[0], maps[1]);
        for (const method of ['inspect', 'unknown']) assert.equal(damageSummary({ repair_method: method }, t), t(`terms.${method}`));
      }
      assert.equal(damagePoint('scooter', { location: 'fuel_tank' }), undefined);
      assert.equal(damagePoint('motorcycle', { location: 'rear_left_door' }), undefined);
      assert.deepEqual(damagePoint('motorcycle', { location: 'left', parts: ['lever_left'] }), damagePoint('motorcycle', { location: 'lever_left' }));
    });

    test('contact points keep vehicle-relative corners, refine door locations and withhold conflicting sides', () => {
      const [x, y] = damagePoint('scooter', { location: 'rear_right', parts: ['fairing_right'] });
      assert.ok(x > 120 && y > 220);
      assert.deepEqual(damagePoint('suv', { location: 'left_side', parts: ['front_door_left'] }),
        damagePoint('suv', { location: 'front_left_door' }));
      assert.equal(damagePoint('motorcycle', { location: 'right_side', parts: ['engine_cover_left'] }), undefined);
      assert.equal(damagePoint('car', { location: 'rear_right', parts: ['tail_light_left'] }), undefined);
      assert.deepEqual(damagePoint('car', { location: 'front', parts: ['headlight_left', 'headlight_right'] }),
        damagePoint('car', { location: 'front' }));
    });

    test('unknown or conflicting identity hides the model, tariffs, diagram, zone costs and stale payout', () => {
      const Panel = component(path.join('claims', 'RepairEstimatePanel.tsx'), 'fr');
      const Viewer = component(path.join('claims', 'DamageViewer.tsx'), 'fr', {
        '@/lib/CurrencyProvider': { useReferenceCurrency: () => ({ currency: 'EUR' }) },
        './RepairLines': repairLines('fr'),
      });
      for (const [type, reasons] of [['unknown', []], ['sedan', ['vehicle_conflict']], ['car', ['unknown_vehicle']]]) {
        const estimate = { ...motorEstimate, vehicle: { ...motorEstimate.vehicle, type }, priced: type !== 'unknown',
          review_reasons: reasons, settlement: { net: 9888 } };
        const state = motorClaimDisplay({ repair_estimate: estimate, total_estimated_damage: 9999,
          payout_recommendation: { recommended_amount: 7777 }, damage_areas: [motorArea('rear', 1)] });
        assert.equal(state.vehicleType, 'unknown');
        assert.equal(state.needsReview, true);
        assert.equal(state.estimatedAmount, null);
        assert.equal(state.totalEstimate, null);
        assert.equal(state.damageAreas[0].estimated_cost, null);
        const html = renderToStaticMarkup(React.createElement(Panel, { estimate })) +
          renderToStaticMarkup(React.createElement(Viewer, { ...state, images: [], onOpenImage() {} }));
        assert.ok(html.includes(messages('fr').damage.estimate.reason[reasons[0] ?? 'unknown_vehicle']));
        assert.doesNotMatch(html, /€|NaN|Honda|CB500F|aria-controls|T1|Berline/);
      }
    });

    test('partial estimates show only priced costs, no deductible, quote verdict, auto approval or net', () => {
      for (const locale of ['fr', 'en', 'de']) {
        const Panel = component(path.join('claims', 'RepairEstimatePanel.tsx'), locale);
        const labels = messages(locale).damage.estimate;
        for (const reason of [null, 'inspection_required', 'incompatible_parts', 'incomplete_damage', 'unassigned_vehicle', 'side_conflict']) {
          const estimate = { ...motorEstimate, review_reasons: reason ? [reason] : [],
            quote: { amount: 8888, status: 'aligned', variance: 0 }, zones: [
              { area_id: 'zone1', priced: false, total: 0 },
              { area_id: 'zone0', priced: true, total: 180, lines: [{ part: 'lever_left' }] },
            ] };
          const input = { repair_estimate: estimate, payout_recommendation: { recommended_amount: 9000 },
            damage_areas: ['left', 'frame'].map(motorArea) };
          const state = motorClaimDisplay(input);
          assert.equal(state.needsReview, true);
          assert.equal(state.estimatedAmount, null);
          assert.equal(state.damageAreas[0].estimated_cost, 180);
          assert.equal(state.damageAreas[0].source_media_id, 'photo');
          assert.equal(state.damageAreas[1].estimated_cost, null);
          if (reason) assert.equal(motorClaimDisplay({ ...input, repair_estimate: { ...estimate, settlement: { net: 800 } } }).estimatedAmount, null);
          const html = renderToStaticMarkup(React.createElement(Panel, { estimate }));
          for (const expected of ['240', '2022–2023', labels.source.document, labels.subtotal, labels.review, labels.feeCodes.geometry, labels.feeCodes.towing]) {
            assert.ok(html.includes(expected), expected);
          }
          assert.ok(!html.includes(labels.net) && !html.includes(labels.deductible) && !html.includes(labels.quoteStatus.aligned));
          assert.doesNotMatch(html, /NaN|T1 [0-9]|damage\.estimate/);
        }
      }
      const legacy = motorClaimDisplay({ payout_recommendation: { recommended_amount: 0 } });
      assert.equal(legacy.vehicleType, 'car');
      assert.equal(legacy.estimatedAmount, 0);
      assert.equal(legacy.needsReview, false);
      const approvedAmount = { payout_recommendation: { recommended_amount: 150 } };
      assert.equal(motorClaimDisplay(approvedAmount, { orchestration: { review: { status: 'needs_review' } } }).needsReview, true);
      assert.equal(motorClaimDisplay(approvedAmount, { extraction_provenance: { review_required: true } }).needsReview, true);
      assert.equal(motorClaimDisplay(approvedAmount, null, { siu_referral_recommended: true }).needsReview, true);
      assert.equal(motorClaimDisplay({ ...approvedAmount, fraud_indicators: [{ severity: 'high' }] }).needsReview, true);
    });

    test('a pending motor review blocks both forms of approval, even after selection', async () => {
      for (const decision of ['approve', 'approve_with_conditions']) {
        const submissions = [];
        const state = [decision];
        const Footer = component('UnderwritingDecisionFooter.tsx', 'en', {
          '@/lib/api': { submitApplicationDecision: (...args) => submissions.push(args) },
          react: { useState: initial => [state.length ? state.shift() : initial, empty] },
        });
        const labels = messages('en').decisions;
        const buttons = elements(Footer({ applicationId: 'motor', hasBlockingFindings: true, blockConditionalApproval: true }))
          .filter(node => node.type === 'button');
        const find = key => buttons.find(button => React.Children.toArray(button.props.children).includes(labels[key]));
        assert.equal(find(decision).props.disabled, true);
        assert.equal(find('defer').props.disabled, false);
        assert.equal(find('submitDecision').props.disabled, true);
        await find('submitDecision').props.onClick();
        assert.deepEqual(submissions, []);
      }
    });

    test('fraud report displays the damage to each vehicle separately', () => {
      const Panel = component(path.join('claims', 'FraudAnalysisPanel.tsx'), 'fr', {
        '@/lib/api': {}, '../ConfidenceIndicator': empty, './ProvenanceBadge': empty, './fraudDiscrepancy': {},
      });
      const html = renderToStaticMarkup(React.createElement(Panel, {
        applicationId: 'auto', variant: 'headless', open: true, savedResult: {
          application_id: 'auto', analysis_timestamp: '2026-07-07T09:40:00Z',
          image_analyses: [{ filename: 'scene.png', vehicle_observations: ['Moto : carter rayé', 'Fourgon : porte enfoncée'] }],
          declaration_verification: {
            overall_consistent: true, consistency_score: 0.85, discrepancies: [],
            visual_observations: { cause_indicators: 'Chute compatible. Côté droit non visible.' },
          },
        },
      }));
      assert.ok(html.includes(messages('fr').fraudAnalysis.vehicleObservations));
      assert.match(html, /<li>Moto : carter rayé<\/li><li>Fourgon : porte enfoncée<\/li>/);
      assert.ok(html.includes('Chute compatible. Côté droit non visible.'));
    });

    test('a question is not a 0% match and can coexist with an independent contradiction', () => {
      const Panel = component(path.join('claims', 'FraudAnalysisPanel.tsx'), 'fr', {
        '@/lib/api': {}, '../ConfidenceIndicator': empty, './ProvenanceBadge': empty, './fraudDiscrepancy': {},
      });
      const labels = messages('fr').fraudAnalysis;
      const question = 'De quel véhicule parlez-vous ?';
      const render = (consistent, discrepancies) => renderToStaticMarkup(React.createElement(Panel, {
        applicationId: 'auto', variant: 'headless', open: true, savedResult: {
          application_id: 'auto', analysis_timestamp: '2026-07-07T09:40:00Z', image_analyses: [],
          declaration_verification: {
            overall_consistent: consistent, consistency_score: null, discrepancies, clarification_questions: [question],
          },
        },
      }));
      const unresolved = render(null, []);
      assert.ok(unresolved.includes(labels.declarationUnresolved) && unresolved.includes(labels.clarificationQuestions));
      assert.ok(unresolved.includes(question) && !unresolved.includes(labels.declarationInconsistent));
      assert.doesNotMatch(unresolved, />0%/);
      const mixed = render(false, [{ field: 'location', declared: 'Portes intactes', observed: 'Porte enfoncée' }]);
      assert.ok(mixed.includes(labels.declarationInconsistent) && mixed.includes(question));
      assert.match(mixed, /Portes intactes.*Porte enfoncée/);
      assert.doesNotMatch(mixed, />0%/);
    });

    test('fraud findings depend on explicit web status, not apology words in evidence', () => {
      const Panel = component(path.join('claims', 'FraudAnalysisPanel.tsx'), 'en', {
        '@/lib/api': {}, '../ConfidenceIndicator': empty, './ProvenanceBadge': empty, './fraudDiscrepancy': {},
      });
      const render = (web) => renderToStaticMarkup(React.createElement(Panel, {
        applicationId: 'auto', variant: 'headless', open: true, savedResult: {
          application_id: 'auto', image_analyses: [], web_intelligence: web, analysis_timestamp: '2026-12-01T12:00:00Z',
        },
      }));
      const evidence = { overall_assessment: 'Witness said sorry after the collision.', event_verified: false, confidence: 0 };
      assert.match(render(evidence), /Witness said sorry/);
      assert.doesNotMatch(render({ ...evidence, skipped: 'not_relevant' }), /Witness said sorry/);
      const error = render({ ...evidence, error: 'service_error' });
      assert.ok(error.includes(messages('en').fraudAnalysis.webVerificationUnavailable));
      assert.doesNotMatch(error, /Witness said sorry/);
    });
});

test('claims use six ordered business views and every detail has one primary destination', () => {
  assert.deepEqual(workspace.CLAIM_VIEWS, ['overview', 'documents', 'analysis', 'customer', 'weather', 'timeline']);
  assert.deepEqual(workspace.ANALYSIS_SECTIONS, ['summary', 'cover', 'fraud', 'web']);
  const expected = {
    summary: 'analysis', cover: 'analysis', fraud: 'analysis', web: 'analysis', comparison: 'analysis',
    evidence: 'documents', customer: 'customer', timeline: 'timeline', data: 'data', pipeline: 'pipeline',
  };
  for (const [detail, view] of Object.entries(expected)) assert.equal(workspace.claimViewForDetail(detail), view);
  for (const persona of ['habitation_claims', 'property_casualty_claims', 'automotive_claims']) assert.equal(workspace.isClaimsWorkspace(persona), true);
  for (const persona of ['underwriting', 'life_health_claims', 'mortgage']) assert.equal(workspace.isClaimsWorkspace(persona), false);
  for (const view of [...workspace.CLAIM_VIEWS, 'data', 'pipeline', 'source']) {
    const query = urls.withCaseParams('?app=case-1&persona=habitation_claims', { view, page: view === 'source' ? 3 : null });
    const restored = urls.readCaseParams(query);
    assert.equal(restored.view, view);
    assert.equal(restored.app, 'case-1');
    assert.equal(restored.page, view === 'source' ? 3 : null);
  }
});

test('saved fraud is restored only from a completed, structurally usable result', () => {
  assert.equal(workspace.savedClaimFraud(null), null);
  assert.equal(workspace.savedClaimFraud({ fraud_analysis: {} }), null);
  const saved = { application_id: 'case-1', analysis_timestamp: '2026-11-06T12:00:00Z', image_analyses: [], overall_assessment: { overall_fraud_risk: 'HIGH' } };
  assert.equal(workspace.savedClaimFraud({ fraud_analysis: saved }), saved);
});

test('customer drafts follow the human decision, never completed tasks or an AI recommendation', () => {
  assert.equal(workspace.claimCommunicationStatus(null), 'pending');
  assert.equal(workspace.claimCommunicationStatus({ llm_outputs: { recommendation: { decision: 'approve' } } }), 'pending');
  for (const [decision, expected] of [['approve', 'approved'], ['decline', 'denied'], ['approve_with_conditions', 'pending'], ['defer', 'pending'], ['unknown', 'pending']]) {
    assert.equal(workspace.claimCommunicationStatus({ llm_outputs: { decision: { decision } } }), expected);
  }
});

test('fraud launch takes one action; viewing an existing report never starts another run', () => {
  const FraudTab = component(path.join('claims', 'property', 'FraudTab.tsx'), 'fr', {
    '@/components/case/caseUi': { SEVERITY_STYLE: {}, SeverityIcon: empty },
  });
  let runs = 0;
  let reports = 0;
  const props = { running: false, progress: 0, onRun: () => { runs++; }, onOpenReport: () => { reports++; } };
  const initial = elements(FraudTab({ ...props, result: null })).filter(node => node.type === 'button');
  assert.equal(initial.length, 1);
  initial[0].props.onClick();
  assert.equal(runs, 1);
  assert.equal(reports, 0);
  const saved = { overall_assessment: { overall_fraud_risk: 'HIGH', risk_score: 0.76 } };
  const actions = elements(FraudTab({ ...props, result: saved })).filter(node => node.type === 'button');
  actions[0].props.onClick();
  assert.equal(reports, 1);
  assert.equal(runs, 1);
  actions[1].props.onClick();
  assert.equal(runs, 2);
  const running = elements(FraudTab({ ...props, result: null, running: true })).find(node => node.type === 'button');
  assert.equal(running.props.disabled, true);
});

test('decision options are colored before selection and confirmation names the human decision in all locales', () => {
  for (const locale of ['en', 'fr', 'de']) {
    const DecisionDialog = component(path.join('case', 'DecisionDialog.tsx'), locale);
    const html = renderToStaticMarkup(React.createElement(DecisionDialog, {
      applicationId: 'case-1', open: true, onClose() {}, onSubmitted() {},
    }));
    for (const color of ['emerald', 'amber', 'slate', 'rose']) assert.ok(html.includes(`border-${color}-`));
    assert.equal((html.match(/role="radio"/g) || []).length, 4);
    assert.equal((html.match(/aria-checked="false"/g) || []).length, 4);
    const selected = renderToStaticMarkup(React.createElement(DecisionDialog, {
      applicationId: 'case-1', open: true, draft: { decision: 'decline' }, onClose() {}, onSubmitted() {},
    }));
    const t = createTranslator({ locale, messages: messages(locale), namespace: 'caseCockpit.decision' });
    assert.ok(selected.includes(t('confirm', { decision: messages(locale).decisions.decline })));
    assert.ok(selected.includes('bg-rose-700'));
    assert.equal((selected.match(/aria-checked="true"/g) || []).length, 1);
  }
});

test('overview routes coverage to cover, exposes Web IQ, and launches new fraud directly', () => {
  const VerdictBar = component(path.join('case', 'VerdictBar.tsx'));
  let target;
  let runs = 0;
  const tree = VerdictBar({
    identity: [], recommendation: null, criticalCount: 0, analysisRunning: false,
    amount: { label: '100 CHF', expertRequired: false }, fraud: { state: 'none' },
    cover: [], customer: { level: null }, onOpenTab: tab => { target = tab; },
    onRunFraud: () => { runs++; }, onValidate() {}, onOtherDecision() {}, onWhy() {}, onRunAnalysis() {},
  });
  const tiles = elements(tree).filter(node => typeof node.type === 'function' && node.type.name === 'Tile');
  assert.equal(tiles.length, 5);
  tiles.find(node => node.props.label === 'Cover').props.onClick();
  assert.equal(target, 'cover');
  tiles.find(node => node.props.label === 'Web IQ check').props.onClick();
  assert.equal(target, 'web');
  tiles.find(node => node.props.label === 'Fraud risk').props.onClick();
  assert.equal(runs, 1);
});

test('overview KPI backgrounds and icons follow urgency without treating source counts as coverage', () => {
  const VerdictBar = component(path.join('case', 'VerdictBar.tsx'));
  const defaults = {
    identity: [], recommendation: null, criticalCount: 0, analysisRunning: false,
    amount: { label: null, expertRequired: false, thresholdLabel: 'CHF 5’000' },
    fraud: { state: 'none' }, cover: [], customer: { level: null },
    onOpenTab() {}, onRunFraud() {}, onValidate() {}, onOtherDecision() {}, onWhy() {}, onRunAnalysis() {},
  };
  const scenarios = [
    [{}, ['neutral', 'neutral', 'neutral', 'neutral', 'neutral']],
    [{
      amount: { label: 'CHF 14’968’600', expertRequired: true, thresholdLabel: 'CHF 5’000' },
      fraud: { state: 'done', score: 76, band: 'HIGH', siu: true },
      cover: [{ label: 'Event confirmed', status: 'ok' }, { label: 'DDE', status: 'neutral' }],
      web: { source_urls: ['https://example.test/evidence'] },
      customer: { level: 'critical', score: 92 },
    }, ['warning', 'critical', 'info', 'info', 'critical']],
    [{
      amount: { label: 'CHF 100', expertRequired: false },
      fraud: { state: 'done', score: 12, band: 'LOW' },
      cover: [{ label: 'Event confirmed', status: 'ok' }],
      customer: { level: 'calm', score: 10 },
    }, ['info', 'success', 'info', 'neutral', 'success']],
    [{
      amount: { label: 'CHF 10’000', expertRequired: true, overclaimPercent: 20, thresholdLabel: 'CHF 5’000' },
      fraud: { state: 'done', score: 40, band: 'MODERATE' },
      cover: [{ label: 'Review needed', status: 'warning' }],
      web: { error: 'unavailable', source_urls: ['https://example.test/evidence'] },
      customer: { level: 'stressed', score: 55 },
    }, ['critical', 'warning', 'warning', 'warning', 'warning']],
    [{
      fraud: { state: 'running', progress: 30, band: 'HIGH' },
      cover: [{ label: 'Confirmed', status: 'ok' }, { label: 'Excluded', status: 'critical' }],
      customer: { level: 'moderate', score: 80 },
    }, ['neutral', 'running', 'critical', 'neutral', 'critical']],
    [{ fraud: { state: 'done', band: 'LOW', score: 10, siu: true } }, ['neutral', 'critical', 'neutral', 'neutral', 'neutral']],
    [{ customer: { level: null, score: 99 } }, ['neutral', 'neutral', 'neutral', 'neutral', 'neutral']],
  ];
  const colors = { critical: 'rose', warning: 'amber', success: 'emerald', info: 'sky', running: 'violet', neutral: 'slate' };
  for (const [overrides, expected] of scenarios) {
    const tree = VerdictBar({ ...defaults, ...overrides });
    const tiles = elements(tree).filter(node => typeof node.type === 'function' && node.type.name === 'Tile');
    assert.deepEqual(tiles.map(tile => tile.props.tone), expected);
    tiles.forEach((tile, index) => {
      const rendered = tile.type(tile.props);
      assert.match(rendered.props.className, new RegExp(`bg-${colors[expected[index]]}-50/`));
      assert.match(rendered.props.className, new RegExp(`border-${colors[expected[index]]}-`));
      const header = elements(rendered).find(node => node.type === 'span');
      assert.match(header.props.className, new RegExp(`text-${colors[expected[index]]}-`));
      assert.ok(renderToStaticMarkup(rendered).includes('<svg'), 'context icon must remain visible');
      const background = rendered.props.className.match(/\bbg-(\w+)-(\d+)\/(\d+)/);
      const hover = rendered.props.className.match(/\bhover:bg-(\w+)-(\d+)\/(\d+)/);
      const composite = (foreground, parent, opacity) => {
        const rgb = color => color.match(/[a-f\d]{2}/gi).map(channel => parseInt(channel, 16));
        const base = rgb(parent);
        return '#' + rgb(foreground).map((value, channel) =>
          Math.round(value * opacity + base[channel] * (1 - opacity)).toString(16).padStart(2, '0')
        ).join('');
      };
      for (const theme of ['light', 'dark']) {
        for (const match of [background, hover]) {
          const color = palettes[match[1]][match[2]];
          const surface = composite(theme === 'light' ? color.lightBackground : color.background, theme === 'light' ? '#ffffff' : neutral.surface, Number(match[3]) / 100);
          for (const node of elements(rendered)) {
            for (const text of (node.props.className || '').matchAll(/\btext-(slate|rose|amber|emerald|sky|violet|indigo|purple)-(\d+)\b/g)) {
              const textColor = palettes[text[1]][text[2]];
              assert.ok(contrast(theme === 'light' ? textColor.lightText : textColor.text, surface) >= 4.5, `${tile.props.label}: ${theme} ${text[0]} reading contrast`);
            }
          }
        }
      }
    });
  }
});

test('Aurora is visible when disabled or without a location, without a fabricated graph or enabled launch action', () => {
  for (const locale of ['en', 'fr', 'de']) {
    const AuroraRiskPanel = component(path.join('case', 'AuroraRiskPanel.tsx'), locale, {
      './useAuroraEvidence': { useAuroraEvidence: () => ({
        status: {enabled: false, configured: false}, forecast: null, context: null,
        error: null, initializing: false, setForecast() {},
      }) },
      './CaseTabs': empty,
      './AuroraClaimMetrics': empty,
      '@/lib/api': { APIError: Error },
      './caseUi': { CockpitCard: ({ title, children, aside }) => React.createElement('section', null, title, aside, children) },
      './AuroraForecastChart': () => { throw new Error('Disabled Aurora must not render a forecast chart'); },
      './AuroraStormTimeline': { default: () => { throw new Error('Disabled Aurora must not render a weather timeline'); }, AuroraResolvingState: empty, __esModule: true },
      '@/components/aurora/AuroraExpiryCountdown': empty,
    });

    const html = renderToStaticMarkup(React.createElement(AuroraRiskPanel, { applicationId: 'case-1' }));
    assert.ok(html.includes(messages(locale).caseCockpit.aurora.disabled));
    assert.ok(html.includes(messages(locale).caseCockpit.aurora.locationRequired));
    assert.ok(html.includes('role="status"'));
    const buttons = html.match(/<button\b[^>]*>/g) || [];
    assert.ok(buttons.every(button => button.includes('disabled=""')));
  }
});

test('claims demo guidance mirrors all six navigation labels and keeps Aurora availability explicit', () => {
  for (const locale of ['en', 'fr', 'de']) {
    const m = messages(locale);
    for (const view of workspace.CLAIM_VIEWS) assert.ok(m.demoGuide.claimsNavigation.includes(m.nav.claims[view]), `${locale}: ${view}`);
    for (const id of ['habitation-ch', 'habitation-ch-watch']) {
      assert.ok(m.demoGuide.scenarios[id].steps[2].detail.includes(m.nav.claims.documents));
    }
    assert.ok(m.demoGuide.scenarios.habitation.steps[3].detail.includes(m.nav.claims.weather));
  }
});

test('Aurora date alignment distinguishes a calendar day from a timezone-qualified instant', () => {
  const {parseAuroraClaimTime: parse} = load('auroraClaimTime.ts', libDir);
  for (const date of ['2026-08-28', '28/08/2026', '28.08.2026']) {
    const interval = parse(date);
    assert.equal(interval.precision, 'day');
    assert.ok(interval.end > interval.start);
    assert.ok(interval.marker >= interval.start && interval.marker <= interval.end);
  }
  assert.equal(parse('2026-08-28T09:00:00+02:00').start, Date.parse('2026-08-28T07:00:00Z'));
  for (const date of ['31/02/2026', '2026-02-31', '2026-08', '2026', '2026-08-28T07:00:00', 'unknown']) {
    assert.equal(parse(date), null, date);
  }
});

test('case analysis mounts just one section', () => {
  const CaseTabs = component(path.join('case', 'CaseTabs.tsx'));
  const Analysis = component(path.join('case', 'ClaimAnalysisSections.tsx'), 'en', {'./CaseTabs': CaseTabs});
  for (const focus of [undefined, 'cover', 'fraud', 'web']) {
    const rendered = [];
    const html = renderToStaticMarkup(React.createElement(Analysis, {
      focus, renderSection: section => { rendered.push(section); return React.createElement('p', null, section); },
    }));
    assert.deepEqual(rendered, [focus ?? 'summary']);
    assert.equal((html.match(/role="tabpanel"/g) || []).length, 1);
    assert.equal((html.match(/role="tab"/g) || []).length, 4);
  }
});

test('comparison offers only other ready motor claims and requires an explicit action', () => {
  const Compare = component(path.join('claims', 'MotorStatementComparison.tsx'), 'fr', {
    '@/lib/api': { compareClaimStatements: () => assert.fail('Unexpected comparison') },
  });
  const current = {id: 'clio', persona: 'automotive_claims', status: 'completed', file_count: 2};
  const rejected = [
    current, {...current, id: 'house', persona: 'habitation_claims'}, {...current, id: 'none', file_count: 0},
    {...current, id: 'wait', processing_status: 'analyzing'}, {...current, id: 'failed', status: 'error'},
  ];
  const render = applications => renderToStaticMarkup(React.createElement(Compare, {current, applications}));
  assert.ok(render(rejected).includes(messages('fr').caseCockpit.comparison.empty));
  const html = render([...rejected, {...current, id: '208', key_fields: {Claimant: 'Luc', NumeroSinistre: 'SIN-27'}}]);
  assert.deepEqual([...html.matchAll(/<option value="([^"]*)"/g)].map(match => match[1]), ['', '208']);
  assert.match(html, /Luc · SIN-27/);
  assert.match(html, /<button[^>]+disabled/);
});

test('changing drivers cancels stale comparisons and keeps quotes with the right author', async () => {
  const current = {id: 'clio', persona: 'automotive_claims', status: 'completed', key_fields: {InsuredName: 'Maëlle'}};
  const applications = [current, {...current, id: '208', key_fields: {DriverName: 'Luc'}},
    {...current, id: 'pcx', key_fields: {InsuredName: 'Léa'}}];
  const state = [], calls = [], request = {current: null};
  let index;
  const Compare = component(path.join('claims', 'MotorStatementComparison.tsx'), 'fr', {
    react: {
      ...React, useEffect: empty, useRef: () => request,
      useState(initial) {
        const key = index++;
        if (!(key in state)) state[key] = initial;
        return [state[key], value => { state[key] = value; }];
      },
    },
    '@/lib/api': {
      compareClaimStatements: (id, other, locale, signal) => new Promise(resolve => {
        calls.push({id, other, locale, signal, resolve});
      }),
    },
  });
  const view = () => {
    index = 0;
    return Compare({current, applications});
  };
  const control = tag => elements(view()).find(node => node.type === tag).props;
  const select = value => control('select').onChange({target: {value}});
  const observations = [{topic: 'movement', status: 'conflict', first: ['il etait arreté'],
    second: ['ma 208 avançait'], reading: 'À quel instant ?'}];
  const result = {match: 'possible', anchors: [], observations};
  select('208');
  assert.equal(calls.length, 0);
  const stale = control('button').onClick();
  assert.ok(control('button').disabled);
  select('pcx');
  assert.ok(calls[0].signal.aborted);
  const different = control('button').onClick();
  calls[1].resolve({...result, match: 'incompatible'});
  await different;
  calls[0].resolve(result);
  await stale;
  const unmatched = renderToStaticMarkup(view());
  assert.ok(unmatched.includes(messages('fr').caseCockpit.comparison.match.incompatible));
  assert.doesNotMatch(unmatched, /ma 208 avançait/);
  select('208');
  const compared = control('button').onClick();
  const {id, other, locale} = calls[2];
  assert.deepEqual([id, other, locale], ['clio', '208', 'fr']);
  calls[2].resolve(result);
  await compared;
  assert.match(renderToStaticMarkup(view()), /Maëlle<\/figcaption>.*il etait arreté.*Luc<\/figcaption>.*ma 208 avançait/);
  select('pcx');
  assert.doesNotMatch(renderToStaticMarkup(view()), /ma 208 avançait/);
});

test('case tabs support arrows, Home, End and roving focus', () => {
  const Tabs = component(path.join('case', 'CaseTabs.tsx'), 'en', {
    react: {...React, useRef: () => ({current: {}})},
  });
  const changed = [], focused = [];
  const tree = Tabs({tabs: ['aurora', 'location', 'web'].map(id => ({id, label: id})),
    active: 'aurora', idPrefix: 'test-tabs', label: 'test', onChange: id => changed.push(id)});
  const buttons = elements(tree).filter(node => node.type === 'button');
  buttons.forEach(button => button.props.ref({focus: () => focused.push(button.props.id)}));
  assert.deepEqual(buttons.map(button => button.props.tabIndex), [0, -1, -1]);
  for (const key of ['ArrowRight', 'End', 'Home', 'ArrowLeft']) {
    buttons[0].props.onKeyDown({key, preventDefault() {}});
  }
  assert.deepEqual(changed, ['location', 'web', 'aurora', 'web']);
  assert.deepEqual(focused, changed.map(id => `test-tabs-${id}-tab`));
});

test('saved summary shows model risks and review preparation even if availability lookup fails', () => {
  const Summary = component(path.join('case', 'AuroraEvidenceSummary.tsx'), 'en', {
    './useAuroraEvidence': {useAuroraEvidence: () => ({
      status: null, error: 'statusError', initializing: false,
      forecast: {
        forecast: {max_wind_gust_ms: 9.7, total_precipitation_mm: 3.359},
        decision_support: {severity: 'low', recommended_actions: ['verify_claim_evidence']},
      },
      context: {kind: 'historical_simulation', point_count: 2,
        window: {starts_at: '2026-08-28T07:00:00Z', ends_at: '2026-08-28T08:00:00Z'}},
    })},
  });
  const html = renderToStaticMarkup(React.createElement(Summary, {applicationId: 'saved-case'}));
  for (const text of ['role="alert"', 'Historical simulation', '9.7', '2026', 'Model weather signal', 'Prepare customer contact']) {
    assert.ok(html.includes(text), text);
  }
});

test('forecast failures show a localized toast and retain saved evidence', async () => {
  const toasts = [], writes = [];
  let requestCount = 0;
  const Panel = component(path.join('case', 'AuroraRiskPanel.tsx'), 'fr', {
    react: {...React, useState: initial => [initial, () => {}]},
    '@/lib/api': {APIError: class APIError extends Error {}, createAuroraForecast: async () => {
      requestCount++;
      throw new Error('PRIVATE_SERVER_ERROR_MUST_NOT_BE_SHOWN');
    }},
    '@/lib/ToastProvider': {useToast: () => ({addToast: (...args) => toasts.push(args)})},
    './useAuroraEvidence': {useAuroraEvidence: () => ({
      status: {enabled: true, configured: true, default_horizon_hours: 6},
      forecast: null, context: null, error: null, initializing: false, setForecast: value => writes.push(value),
    })},
    './caseUi': {CockpitCard: ({children}) => React.createElement('section', null, children)},
    './CaseTabs': empty, './AuroraForecastChart': empty, './AuroraClaimMetrics': empty,
    './AuroraStormTimeline': {default: empty, AuroraResolvingState: empty, __esModule: true},
    '@/components/aurora/AuroraExpiryCountdown': empty,
  });
  const tree = Panel({applicationId: 'saved-case', latitude: 46.2, longitude: 6.1});
  assert.equal(requestCount, 0);
  await elements(tree).find(node => node.type === 'button').props.onClick();
  assert.equal(requestCount, 1);
  assert.deepEqual(toasts, [['error', messages('fr').caseCockpit.aurora.error]]);
  assert.deepEqual(writes, []);
});

test('Web IQ action explicitly describes the coupled fraud run and surfaces failures', () => {
  const WebCheck = component(path.join('claims', 'property', 'WebCheckTab.tsx'));
  let runs = 0;
  const tree = WebCheck({ web: null, onRun: () => { runs++; } });
  const button = elements(tree).find(node => node.type === 'button');
  assert.ok(renderToStaticMarkup(tree).includes(messages('en').caseCockpit.webTab.integratedCheck));
  button.props.onClick();
  assert.equal(runs, 1);
  const failed = renderToStaticMarkup(WebCheck({ web: { error: 'unavailable' } }));
  assert.ok(failed.includes('role="alert"'));
  assert.ok(failed.includes(messages('en').caseCockpit.webTab.error));
});

test('customer message body and subject are editable drafts, not an automatic send action', () => {
  const state = ['email', 'empathetic', { type: 'email', tone: 'empathetic', subject: 'Initial subject', body: 'Initial draft' }, false, false, false, null];
  let index = 0;
  const CommunicationGenerator = component(path.join('claims', 'CommunicationGenerator.tsx'), 'en', {
    react: {
      ...React, useCallback: callback => callback,
      useEffect: () => {}, useRef: () => ({ current: null }),
      useState: () => {
        const key = index++;
        return [state[key], value => { state[key] = typeof value === 'function' ? value(state[key]) : value; }];
      },
    },
  });
  const composer = CommunicationGenerator({ applicationId: 'case-1', insuredName: 'Demo', claimReference: 'DEMO' });
  const tree = composer.type(composer.props);
  const nodes = elements(tree);
  const body = nodes.find(node => node.type === 'textarea');
  assert.equal(body.props['aria-label'], messages('en').communicationGenerator.draftBody);
  body.props.onChange({ target: { value: 'Reviewed draft' } });
  assert.equal(state[2].body, 'Reviewed draft');
  nodes.find(node => node.type === 'input').props.onChange({ target: { value: 'Reviewed subject' } });
  assert.equal(state[2].subject, 'Reviewed subject');
});

test('Constaquick inbox: live sends wait for the simulation and the two Niort drivers are matched', () => {
  const inbox = load('constaquickInbox.ts', libDir);
  const manifest = JSON.parse(fs.readFileSync(path.join(srcDir, '..', 'public', 'demo', 'constaquick', 'manifest.json'), 'utf8'));
  const byId = Object.fromEntries(manifest.declarations.map(d => [d.id, d]));
  const live = manifest.declarations.filter(d => d.arrival === 'live').map(d => d.id);
  assert.deepEqual(live, ['luc-gautier-niort']);
  assert.ok(!inbox.receivedDeclarations(manifest, new Set()).some(d => d.arrival === 'live'));
  assert.equal(inbox.nextLiveDeclaration(manifest, new Set()).id, 'luc-gautier-niort');
  const all = inbox.receivedDeclarations(manifest, new Set(live));
  assert.equal(all[0].id, 'luc-gautier-niort', 'the simulated arrival comes first');
  assert.deepEqual(all.slice(1).map(d => d.id), ['camille-durand-issy', 'maelle-verdier-niort']);
  assert.equal(inbox.nextLiveDeclaration(manifest, new Set(live)), undefined);
  assert.deepEqual(inbox.sameAccident(byId['maelle-verdier-niort'], all).map(d => d.id), ['luc-gautier-niort']);
  assert.deepEqual(inbox.sameAccident(byId['camille-durand-issy'], all), []);
  assert.equal(inbox.caseForReference([{ id: 'app-1', intake: { reference: byId['luc-gautier-niort'].reference } }], byId['luc-gautier-niort'].reference), 'app-1');
  for (const declaration of manifest.declarations) {
    for (const file of declaration.files) {
      const bytes = fs.readFileSync(path.join(srcDir, '..', 'public', 'demo', file.path));
      assert.equal(require('node:crypto').createHash('sha256').update(bytes).digest('hex'), file.sha256, file.path);
    }
    const intake = inbox.intakeFor(declaration);
    assert.match(intake.reference, /^CQ-\d{8}-[A-Z0-9]{6}$/);
    assert.ok(intake.to_complete.every(item => item.section >= 1 && item.section <= 15 && item.label));
  }
});

test('the intake banner names the constat boxes once in the UI language, at the Paris send time', () => {
  const IntakeBanner = component(path.join('claims', 'IntakeBanner.tsx'), 'fr');
  const intake = {
    channel: 'constaquick', simulated: true, reference: 'CQ-20260423-ABCDEF', sent_at: '2026-04-23T14:12:05Z',
    case_number: 'SIN-2026-123456', signatures_on_site: 2,
    to_complete: [
      { section: 9, vehicle: 'B', label: 'Conducteur : nom' },
      { section: 9, vehicle: 'B', label: 'Permis de conduire' },
      { section: 13, vehicle: null, label: 'Croquis : signaux' },
    ],
  };
  const html = renderToStaticMarkup(React.createElement(IntakeBanner, { intake }));
  assert.match(html, /Reçu via Constaquick/);
  assert.match(html, /Envoi simulé/);
  assert.match(html, /16:12/);
  assert.equal(html.split('Case 9 B · Conducteur').length - 1, 1);
  assert.match(html, /Case 13 · Croquis de l’accident/);
  assert.match(html, /2 signatures à recueillir sur place/);
  const en = renderToStaticMarkup(React.createElement(component(path.join('claims', 'IntakeBanner.tsx'), 'en'), { intake: { ...intake, to_complete: [] } }));
  assert.match(en, /No box flagged as incomplete when sent/);
});