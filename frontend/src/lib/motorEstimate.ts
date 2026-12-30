import type { ClaimAssessmentResponse, DamageArea, FraudOverallAssessment, MotorReviewReason, RepairEstimate, VehicleType } from './api';
import type { ApplicationMetadata } from './types';

export function isTwoWheeler(type: VehicleType): type is 'motorcycle' | 'scooter' {
  return type === 'motorcycle' || type === 'scooter';
}

export function motorVehicleName(vehicle: RepairEstimate['vehicle']) {
  const { make, model, generation } = vehicle;
  const name = generation && (!model || generation.startsWith(model))
    ? generation
    : [model, generation && !model.endsWith(generation) && generation].filter(Boolean).join(' ');
  return [make, name].filter(Boolean).join(' ');
}

/** Missing vehicle metadata is a legacy claim. An explicit unknown/conflict must never default to a car. */
export function motorEstimateState(estimate?: RepairEstimate | null) {
  const reasons = new Set<MotorReviewReason>(estimate?.review_reasons);
  const type = estimate?.vehicle?.type ?? 'car';
  if (!isTwoWheeler(type) && !['car', 'hatchback', 'sedan', 'suv'].includes(type) && !reasons.has('vehicle_conflict')) {
    reasons.add('unknown_vehicle');
  }
  const unidentified = reasons.has('vehicle_conflict') || reasons.has('unknown_vehicle');
  const priced = !unidentified && estimate?.priced !== false;
  const partial = !!estimate && priced && (
    estimate.settlement?.net == null || reasons.size > 0 || !!estimate.unpriced_areas?.length
    || estimate.zones?.some(zone => zone.priced === false) === true
  );
  const vehicleType: VehicleType = unidentified ? 'unknown' : type;
  const referenceOnly = estimate?.total_loss?.status === 'review' || estimate?.total_loss?.status === 'economic_total_loss'
    || estimate?.quote?.status === 'independent_appraisal' || estimate?.quote?.status === 'justification_required';
  return {
    vehicleType, unidentified, priced, partial, referenceOnly, reasons: [...reasons],
    settlement: priced && !partial ? estimate?.settlement ?? null : null,
  };
}

/** Join estimate zones by identity, not list order. Keep the observation and its evidence link. */
export function motorClaimDisplay(
  assessment: ClaimAssessmentResponse | null,
  application?: Pick<ApplicationMetadata, 'orchestration' | 'extraction_provenance'> | null,
  fraud?: FraudOverallAssessment,
) {
  const estimate = assessment?.repair_estimate;
  const state = motorEstimateState(estimate);
  const zones = new Map(estimate?.zones?.map(zone => [zone.area_id, zone]));
  const damageAreas = (assessment?.damage_areas ?? []).map((area): DamageArea => {
    const zone = zones.get(area.area_id);
    if (!state.priced || zone?.priced === false || area.priced === false || estimate?.unpriced_areas?.includes(area.area_id)) {
      return { ...area, priced: false, estimated_cost: null, repair_lines: [], included_parts: [], included_in: [] };
    }
    if (!zone) return area;
    return {
      ...area, priced: zone.priced, estimated_cost: zone.total, repair_lines: zone.lines,
      included_parts: zone.included_parts, included_in: zone.included_in,
    };
  });
  // Do not fall back to a previous recommendation when the reference explicitly withholds settlement.
  const estimatedAmount = estimate
    ? state.settlement?.net ?? null
    : assessment?.payout_recommendation?.recommended_amount ?? null;
  const totalEstimate = state.priced && !state.partial
    ? estimate?.totals?.total ?? assessment?.total_estimated_damage ?? null
    : null;
  const needsReview = estimatedAmount == null || !!assessment?.fraud_indicators?.length
    || !!fraud?.fraud_indicators?.length || fraud?.siu_referral_recommended === true
    || application?.extraction_provenance?.review_required === true
    || application?.orchestration?.review?.status === 'needs_review' || assessment?.status === 'needs_review'
    || state.referenceOnly;
  return { ...state, damageAreas, estimatedAmount, totalEstimate, needsReview };
}
