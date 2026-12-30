// Simulated Constaquick sends listed in public/demo/constaquick/manifest.json
// (written by scripts/generate_constaquick_envois.py from Constaquick's own /api/envoi).
import type { ClaimIntake, IntakeItem } from './types';

export const CONSTAQUICK_MANIFEST = '/demo/constaquick/manifest.json';

interface Party {
  name: string;
  vehicle: string;
  plate: string;
}

export interface ConstaquickDeclaration {
  id: string;
  reference: string;
  sentAt: string;
  /** "inbox": received before the demo; "live": arrives when the presenter simulates the send. */
  arrival: 'inbox' | 'live';
  declarant: Party & { contract: string };
  otherParty: Party & { insurer: string };
  accident: { date: string; time: string; place: string };
  acknowledgement: {
    caseNumber: string | null;
    toComplete: Array<{ section: number; vehicule?: string | null; libelle: string }>;
    signaturesOnSite: number | null;
  };
  pages: number;
  files: Array<{ path: string; name: string; kind: 'declaration' | 'photo' }>;
}

export interface ConstaquickManifest {
  insurer: string;
  declarations: ConstaquickDeclaration[];
}

/** Received declarations: simulated live arrivals first, then the inbox by send time, newest first. */
export function receivedDeclarations(
  manifest: ConstaquickManifest,
  arrived: ReadonlySet<string>,
): ConstaquickDeclaration[] {
  const order = (d: ConstaquickDeclaration) =>
    d.arrival === 'live' ? Number.POSITIVE_INFINITY : Date.parse(d.sentAt);
  return manifest.declarations
    .filter((d) => d.arrival === 'inbox' || arrived.has(d.id))
    .sort((a, b) => order(b) - order(a));
}

/** Next declaration whose send the presenter can simulate, if any. */
export function nextLiveDeclaration(
  manifest: ConstaquickManifest,
  arrived: ReadonlySet<string>,
): ConstaquickDeclaration | undefined {
  return manifest.declarations.find((d) => d.arrival === 'live' && !arrived.has(d.id));
}

const plate = (value: string) => value.replace(/[^A-Z0-9]/gi, '').toUpperCase();

/** Declarations of the same accident by the other driver: same date and each names the other's plate. */
export function sameAccident(
  declaration: ConstaquickDeclaration,
  others: ConstaquickDeclaration[],
): ConstaquickDeclaration[] {
  return others.filter(
    (other) =>
      other.id !== declaration.id &&
      other.accident.date === declaration.accident.date &&
      plate(other.declarant.plate) === plate(declaration.otherParty.plate) &&
      plate(other.otherParty.plate) === plate(declaration.declarant.plate),
  );
}

/** Constat boxes still to complete, once per box and vehicle, in the acknowledgement order. */
export function boxesToComplete(items: IntakeItem[]): Array<{ section: number; vehicle: string | null }> {
  const seen = new Set<string>();
  return items.flatMap(({ section, vehicle }) => {
    const key = `${section}-${vehicle ?? ''}`;
    if (seen.has(key)) return [];
    seen.add(key);
    return [{ section, vehicle }];
  });
}

/** The intake record sent with the case creation (validated again by the API). */
export function intakeFor(declaration: ConstaquickDeclaration): Omit<ClaimIntake, 'simulated'> {
  const { caseNumber, toComplete, signaturesOnSite } = declaration.acknowledgement;
  return {
    channel: 'constaquick',
    reference: declaration.reference,
    sent_at: declaration.sentAt,
    case_number: caseNumber,
    to_complete: toComplete.map((item) => ({
      section: item.section,
      vehicle: item.vehicule ?? null,
      label: item.libelle,
    })),
    signatures_on_site: signaturesOnSite,
  };
}

/** Case already opened from a send, by its Constaquick reference. */
export function caseForReference(
  applications: Array<{ id: string; intake?: { reference: string } | null }>,
  reference: string,
): string | undefined {
  return applications.find((app) => app.intake?.reference === reference)?.id;
}

/** Sent time shown in the insurer's time zone, whatever the reader's browser zone. */
export function formatSentAt(iso: string, locale: string): string {
  return new Intl.DateTimeFormat(locale, {
    dateStyle: 'short',
    timeStyle: 'short',
    timeZone: 'Europe/Paris',
  }).format(new Date(iso));
}

/** Accident date (YYYY-MM-DD) in the reader's locale, without a time-zone shift. */
export function formatAccidentDate(date: string, locale: string): string {
  const [year, month, day] = date.split('-').map(Number);
  return new Intl.DateTimeFormat(locale, { dateStyle: 'short', timeZone: 'UTC' }).format(
    new Date(Date.UTC(year, month - 1, day)),
  );
}
