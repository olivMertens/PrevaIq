'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  CONSTAQUICK_MANIFEST,
  caseForReference,
  intakeFor,
  nextLiveDeclaration,
  receivedDeclarations,
  type ConstaquickDeclaration,
  type ConstaquickManifest,
} from '@/lib/constaquickInbox';
import type { ApplicationListItem, ClaimIntake } from '@/lib/types';

// Simulated sends that arrived in this browser session: a new session starts the demo again.
const ARRIVED_KEY = 'prevaiq-constaquick-arrived';
const RECEIVE_DELAY_MS = 1500;

function storedArrivals(): Set<string> {
  try {
    return new Set(JSON.parse(sessionStorage.getItem(ARRIVED_KEY) || '[]'));
  } catch {
    return new Set();
  }
}

async function downloadFiles(declaration: ConstaquickDeclaration): Promise<File[]> {
  return Promise.all(declaration.files.map(async ({ path, name }) => {
    const response = await fetch(`/demo/${path}`);
    if (!response.ok) throw new Error(`${response.status} ${path}`);
    const blob = await response.blob();
    return new File([blob], name, { type: blob.type });
  }));
}

export default function useConstaquickInbox(
  applications: Pick<ApplicationListItem, 'id' | 'intake'>[],
  onReceived: (declaration: ConstaquickDeclaration) => void,
) {
  const [manifest, setManifest] = useState<ConstaquickManifest | null>(null);
  const [failed, setFailed] = useState(false);
  // Read once on the client; nothing depending on it renders before the manifest is loaded.
  const [arrived, setArrived] = useState<Set<string>>(() =>
    typeof window === 'undefined' ? new Set() : storedArrivals());
  const [receiving, setReceiving] = useState(false);

  useEffect(() => {
    let active = true;
    fetch(CONSTAQUICK_MANIFEST)
      .then((response) => (response.ok ? response.json() : Promise.reject(response.status)))
      .then((data: ConstaquickManifest) => { if (active) setManifest(data); })
      .catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, []);

  // A live send whose case already exists has arrived, whatever this session remembers.
  const present = useMemo(() => {
    const ids = new Set(arrived);
    manifest?.declarations.forEach((d) => {
      if (caseForReference(applications, d.reference)) ids.add(d.id);
    });
    return ids;
  }, [arrived, applications, manifest]);

  const declarations = manifest ? receivedDeclarations(manifest, present) : [];
  const next = manifest ? nextLiveDeclaration(manifest, present) : undefined;

  const simulate = useCallback(() => {
    if (!next || receiving) return;
    setReceiving(true);
    window.setTimeout(() => {
      setArrived((current) => {
        const updated = new Set(current).add(next.id);
        sessionStorage.setItem(ARRIVED_KEY, JSON.stringify([...updated]));
        return updated;
      });
      setReceiving(false);
      onReceived(next);
    }, RECEIVE_DELAY_MS);
  }, [next, receiving, onReceived]);

  const prepare = useCallback(async (declaration: ConstaquickDeclaration): Promise<{
    files: File[];
    intake: Omit<ClaimIntake, 'simulated'>;
  }> => ({ files: await downloadFiles(declaration), intake: intakeFor(declaration) }), []);

  return {
    insurer: manifest?.insurer ?? '',
    declarations,
    next,
    receiving,
    failed,
    simulate,
    prepare,
    caseFor: (reference: string) => caseForReference(applications, reference),
    isNew: (declaration: ConstaquickDeclaration) =>
      declaration.arrival === 'live' && arrived.has(declaration.id),
  };
}
