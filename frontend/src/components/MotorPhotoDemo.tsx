'use client';

import { useState } from 'react';
import clsx from 'clsx';
import Image from 'next/image';
import { Download, FileText, Maximize2, MessageSquareText } from 'lucide-react';
import { useTranslations } from 'next-intl';
import { brand } from '@/lib/brand';
import { comparison, scenes } from '../../public/demo/motor/manifest.json';

function ScenePhoto({ image, label, alt }: { image: string; label: string; alt: string }) {
  return (
    <a href={image} target="_blank" rel="noopener noreferrer" aria-label={label}
      className="relative block aspect-[3/2] overflow-hidden rounded-xl bg-slate-900">
      <Image key={image} src={image} alt={alt} fill unoptimized className="object-contain" />
      <Maximize2 className="absolute bottom-2 right-2 h-8 w-8 rounded-md bg-black/70 p-2 text-white" aria-hidden />
    </a>
  );
}

export default function MotorPhotoDemo() {
  const t = useTranslations('demoGuide.scenarios.auto-pair');
  const [selected, setSelected] = useState(0);
  const [format, setFormat] = useState<'declaration' | 'message'>('declaration');
  const scene = scenes[selected];
  const folder = `/demo/motor/${scene.id}`;
  const image = `${folder}/scene.png`;
  const number = String(selected + 1).padStart(2, '0');
  const vehicles = t(`scenes.${scene.id}.vehicles`);
  const isMessage = format === 'message';
  const variants = isMessage ? scene.messageVariants : ['a', 'b'];

  return (
    <section aria-label={t('choose')} className="px-6 pt-4 text-sm">
      <div className="mb-3 flex flex-wrap gap-2" role="group" aria-label={t('choose')}>
        {scenes.map(({ id, city, postcode }, i) => (
          <button key={id} type="button" aria-pressed={selected === i} onClick={() => setSelected(i)}
            className="rounded-lg border border-slate-300 px-3 py-2 font-semibold"
            style={selected === i ? { backgroundColor: brand.primary, color: 'white' } : { color: brand.ink }}>
            {city} <span className="ml-1 font-normal tabular-nums">{postcode}</span>
          </button>
        ))}
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        <div>
          <ScenePhoto image={image} label={t('enlarge', { city: scene.city })} alt={vehicles} />
          {isMessage && (
            <figure className="mt-3 border-l-4 pl-3" style={{ borderColor: brand.secondary }}>
              <figcaption className="text-xs font-semibold text-slate-600">{t('preview')}</figcaption>
              <blockquote lang="fr" className="mt-1 text-slate-800">{scene.messagePreview}</blockquote>
            </figure>
          )}
        </div>
        <div aria-live="polite" className="min-w-0 space-y-3">
          <h3 className="text-base font-semibold text-slate-900">{vehicles}</h3>
          <fieldset className="grid grid-cols-2 gap-2">
            <legend className="sr-only">{t('formatLabel')}</legend>
            {(['declaration', 'message'] as const).map(value => {
              const Icon = value === 'message' ? MessageSquareText : FileText;
              return (
                <label key={value} className="cursor-pointer">
                  <input type="radio" name="motor-statement" value={value} checked={format === value}
                    onChange={() => setFormat(value)} className="peer sr-only" />
                  <span className="flex h-full items-center justify-center gap-2 rounded-lg border border-slate-300 px-2 py-2 font-medium text-slate-700 peer-checked:border-teal-700 peer-checked:bg-teal-50 peer-checked:text-teal-900 peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2">
                    <Icon size={16} className="shrink-0" aria-hidden />{t(value)}
                  </span>
                </label>
              );
            })}
          </fieldset>
          <p className="text-slate-700">{t('instructions')}</p>
          <div className="grid grid-cols-2 gap-2 font-medium">
            <a href={image} download={`scene-${number}.png`} style={{ backgroundColor: brand.primary }}
              className="col-span-2 flex items-center justify-center gap-2 rounded-lg px-3 py-2.5 text-white">
              <Download size={16} aria-hidden />{t('photo')}
            </a>
            {variants.map(variant => (
              <a key={variant} href={`${folder}/${format}-${variant}.pdf`} download={`${format}-${number}-${variant}.pdf`}
                className="flex items-center justify-center gap-2 rounded-lg border border-slate-300 px-2 py-2.5 text-slate-800 hover:bg-slate-50 last:even:col-span-2">
                <Download size={16} className="shrink-0" aria-hidden />{t(isMessage ? 'messagePdf' : 'pdf', { variant: variant.toUpperCase() })}
              </a>
            ))}
          </div>
        </div>
      </div>
      <details key={`${scene.id}-${format}`} className="mt-3 rounded-lg border border-slate-200 p-3 text-slate-700">
        <summary className="cursor-pointer font-semibold">{t('reveal')}</summary>
        <div className="mt-3 grid items-center gap-3 sm:grid-cols-[11rem_1fr]">
          <Image src={`/demo/motor/corrections/${scene.id}.svg`} width={256} height={210} alt="" unoptimized
            className="mx-auto w-44 rounded-lg bg-slate-50" />
          <div className="space-y-2">
            <p className="font-semibold text-slate-900">{t('expected', { variant: scene.consistent.toUpperCase() })}</p>
            <p>{t(`scenes.${scene.id}.check`)}</p>
            {variants.includes('c') && <p>{t('clarificationCase')}</p>}
            <p className="text-xs leading-5 text-slate-600">{t('sketch')}</p>
          </div>
        </div>
      </details>
    </section>
  );
}

export function MotorComparisonDemo() {
  const t = useTranslations('demoGuide.scenarios.auto-cross');
  const shared = useTranslations('demoGuide.scenarios.auto-pair');
  const image = `/demo/motor/${comparison.photo}`;
  return (
    <section aria-label={t('label')} className="space-y-4 px-6 pt-4 text-sm text-slate-800">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-[1.2fr_1fr_1fr]">
        <div className="flex flex-col gap-2 sm:col-span-2 sm:mx-auto sm:w-full sm:max-w-md lg:col-span-1">
          <ScenePhoto image={image} label={t('enlarge')} alt={shared('scenes.niort.vehicles')} />
          <p className="mb-auto text-xs leading-5 text-slate-600">{t('caption')}</p>
          <a href={image} download="scene-niort.png" className="flex items-center justify-center gap-2 rounded-lg bg-brand-primary px-2 py-2.5 font-medium text-white">
            <Download size={16} aria-hidden />{shared('photo')}
          </a>
        </div>
        {comparison.claims.map((claim, index) => (
          <div key={claim.reference} className={clsx('flex min-w-0 flex-col gap-3 border-t-[3px] pt-2',
            index === 0 ? 'border-primary-700' : 'border-teal-600')}>
            <header>
              <h3 className="text-base font-semibold">{claim.owner}</h3>
              <p className="font-mono text-xs text-slate-600">{claim.reference}</p>
            </header>
            <figure className="mb-auto">
              <figcaption className="mb-1 text-xs font-medium text-slate-600">{shared('preview')}</figcaption>
              <blockquote lang="fr" className="leading-relaxed">{claim.excerpt}</blockquote>
            </figure>
            <a href={`/demo/motor/${claim.pdf}`} download={`declaration-${claim.reference}.pdf`}
              className="flex items-center justify-center gap-2 rounded-lg border border-slate-300 px-2 py-2.5 font-medium hover:bg-slate-50">
              <Download size={16} className="shrink-0" aria-hidden />{t('download', { name: claim.owner })}
            </a>
          </div>
        ))}
      </div>
      <details className="rounded-lg border border-slate-200 p-3">
        <summary className="cursor-pointer font-semibold">{t('reveal')}</summary>
        <div className="mt-3 space-y-2 leading-relaxed">
          <p>{t('why')}</p>
          <p className="rounded-lg bg-amber-50 p-3 font-medium text-amber-900">{t('question')}</p>
          <p>{t('limit')}</p>
        </div>
      </details>
    </section>
  );
}
