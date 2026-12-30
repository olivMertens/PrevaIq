import type { VehicleType } from '@/lib/api';
import { brand } from '@/lib/brand';
import { isTwoWheeler } from '@/lib/motorEstimate';

const { primary: navy, secondary: teal, accent: ink } = brand;
const metal = '#c6d7e4';
const shell = '#f2f7fb';
const glass = '#a7e4e3';

function RunningGear({ scooter }: { scooter: boolean }) {
  const width = scooter ? 30 : 42;
  return (
    <>
      {/* Exposed tyres, tread, fork legs, front mudguard and swingarm */}
      <rect x="105" y="8" width="30" height="96" rx="14" fill={ink} />
      <rect x={120 - width / 2} y="316" width={width} height="116" rx="15" fill={ink} />
      {[18, 26, 34, 394, 402, 410, 418].map(y => (
        <path key={y} d={`M109 ${y}l8 5m6 0 8-5`} stroke="#70899e" fill="none" />
      ))}
      <path d="M92 120V61l6-9h5v62m34 0V52h5l6 9v59" fill={metal} />
      <path d="M102 87V52q0-19 18-19t18 19v35" fill={shell} />
      <path d="M110 69V51l10-12 10 12v18" fill={teal} stroke="none" />
      <path d="M91 297v89l8 16h5v-88m32 0v88h5l8-16v-89" fill={metal} />
      <path d="M113 304h14v94h-14z" fill={navy} />
      {/* Exhaust is on the rider's right */}
      <path d="M158 234q24 35 9 83l8 31" fill="none" strokeWidth="9" />
      <path d="M159 332l15-6 16 16-5 50-18 2-8-11z" fill={navy} />
      <path d="M167 340l13 6-2 37-10-5z" fill={metal} />
      <path d="M170 395h12v6h-12z" fill={ink} />
    </>
  );
}

function ScooterBody() {
  return (
    <>
      {/* Broad front apron, shield, recessed floorboards and central tunnel */}
      <path d="M120 73C78 73 53 107 56 143l12 58-7 80 59 38 59-38-7-80 12-58c3-36-22-70-64-70Z" fill={shell} />
      <path d="M59 132l27 24 14 37-7 66-24 9 6-69zm122 0-27 24-14 37 7 66 24 9-6-69Z" fill={navy} />
      <path d="M70 163l12 31-6 62m94-93-12 31 6 62" stroke={teal} strokeWidth="4" fill="none" />
      <path d="M82 152q38 18 76 0l-21 52 5 46h-44l5-46Z" fill={metal} />
      <path d="M111 195h18v42h-18z" fill={shell} />
      {[207, 217, 227, 237, 247].map(y => (
        <path key={y} d={`M77 ${y}h13m60 0h13`} stroke={metal} />
      ))}
      <path d="M75 98q45-41 90 0l-31 6h-28Z" fill={glass} />
      <path d="M82 108q38-21 76 0l-9 31H91Z" fill={glass} />
      <path d="M94 111l-3 12m13-15-4 18" stroke="white" strokeWidth="3" />
      {/* Full rear cowl, tandem saddle, grab rail and tail lamp */}
      <path d="M65 266q55-70 110 0l-7 86q-5 41-48 43-43-2-48-43Z" fill={shell} />
      <path d="M75 287l11 56 34 31 34-31 11-56-20 43H95Z" fill={teal} />
      <path d="M84 268q36-49 72 0l3 59q-39 39-78 0Z" fill={navy} />
      <path d="M84 303q36 19 72 0m-64-29q28-34 56 0" stroke={metal} fill="none" />
      <path d="M73 331q4 45 47 45t47-45" strokeWidth="6" stroke={navy} fill="none" />
      <path d="M92 377q28 8 56 0l-13 14h-30Z" fill="#f68b83" />
    </>
  );
}

function MotorcycleBody() {
  return (
    <>
      {/* Compact nose, fly screen, radiator, trellis and exposed engine cases */}
      <path d="M120 75l-30 9-12 30 18 25h48l18-25-12-30Z" fill={shell} />
      <path d="M96 86l24-7 24 7-10 13h-28Z" fill={glass} />
      <path d="M92 105q28-8 56 0l-7 23H99Z" fill={glass} />
      <path d="M85 177h70l17 54-25 59H93l-25-59Z" fill={ink} />
      {[195, 202, 209, 216].map(y => (
        <path key={y} d={`M74 ${y}h92`} stroke={metal} strokeWidth="3" />
      ))}
      <path d="M79 207l33 66-16 26-19-56m84-36-33 66 16 26 19-56" stroke={teal} strokeWidth="5" fill="none" />
      {[1, -1].map(side => (
        <g key={side} transform={side === 1 ? undefined : 'translate(240 0) scale(-1 1)'}>
          <circle cx="78" cy="239" r="17" fill={metal} />
          <circle cx="78" cy="239" r="10" fill={navy} />
          <path d="M86 268H46l-5 9h45Zm-4 8 21 21" fill={metal} />
          <path d="M50 270v5m6-5v5m6-5v5m6-5v5" />
          <path d="M97 154l-32 20 7 32 34-16Z" fill={shell} />
          <path d="M72 179l23-16-19 32Z" fill={teal} stroke="none" />
          {/* Slim detachable pannier with latch */}
          <path d="M82 306H53l-12 14 4 36 25 6 12-19Z" fill={metal} />
          <path d="M50 323l10-9h13l-6 38-15-5Z" fill={navy} />
          <path d="M50 330h21" stroke={teal} strokeWidth="4" />
        </g>
      ))}
      {/* Sculpted fuel tank and filler cap */}
      <path d="M120 155q-33 0-39 43l8 30 19 21h24l19-21 8-30q-6-43-39-43Z" fill={shell} />
      <path d="M87 197l25 34-13-8Zm66 0-25 34 13-8Z" fill={teal} />
      <circle cx="120" cy="187" r="12" fill={metal} />
      <circle cx="120" cy="187" r="7" fill={navy} />
      <path d="M116 187h8" stroke={shell} />
      {/* Narrow waist and split saddle taper into the tail */}
      <path d="M101 252q19 8 38 0l23 63-17 57-25 23-25-23-17-57Z" fill={shell} />
      <path d="M103 248q17 6 34 0l13 55-30 11-30-11Zm-12 66 29 8 29-8-8 32-21 10-21-10Z" fill={navy} />
      <path d="M87 321l15 39 18 13 18-13 15-39" fill="none" stroke={teal} strokeWidth="4" />
      <path d="M99 373l21 6 21-6-21 22Z" fill="#f68b83" />
    </>
  );
}

function Controls({ scooter }: { scooter: boolean }) {
  return (
    <>
      {[1, -1].map(side => (
        <g key={side} transform={side === 1 ? undefined : 'translate(240 0) scale(-1 1)'}>
          <path d="M62 147 42 94" strokeWidth="4" />
          <path d="M16 77q13-11 35 10l-7 14q-30-1-28-24Z" fill={glass} strokeWidth="4" />
          <path d="M120 142H88l-28 12-36-4" strokeWidth="8" fill="none" />
          <path d="M20 142l37 5-2 15-37-6Z" fill={ink} />
          <path d="M29 146l-1 9m9-8-1 9m9-8-1 9" stroke={metal} />
          <path d="M64 150l-7-13-35-8" strokeWidth="4" fill="none" />
          <circle cx="22" cy="129" r="3" fill={metal} />
        </g>
      ))}
      <path d={scooter ? 'M55 139l65-14 65 14-2 16-63 14-63-14Z' : 'M90 132h60l-9 23H99Z'} fill={scooter ? shell : metal} />
      <rect x="99" y="134" width="42" height="19" rx="6" fill={ink} />
      <path d="M107 146v-5h12m5 2h10" stroke={teal} strokeWidth="3" fill="none" />
    </>
  );
}

/** Decorative layer only. Each observed zone has its own labelled HTML control above it. */
export default function VehicleOutline({ type }: { type: Exclude<VehicleType, 'unknown'> }) {
  const scooter = type === 'scooter';
  return isTwoWheeler(type) ? (
    <svg aria-hidden="true" viewBox="0 0 240 440" className="h-full w-full" stroke={navy} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round">
      <RunningGear scooter={scooter} />
      {scooter ? <ScooterBody /> : <MotorcycleBody />}
      <Controls scooter={scooter} />
    </svg>
  ) : (
    <svg aria-hidden="true" viewBox="0 0 100 100" className="h-full w-full" stroke={navy} strokeLinejoin="round">
      <path d="M30 15Q50 5 70 15L75 30 80 45V75L75 85Q50 95 25 85L20 75V45L25 30Z" fill={shell} />
      <path d="M29 32Q50 26 71 32L65 42Q50 39 35 42ZM31 75Q50 80 69 75L65 68Q50 70 35 68Z" fill={glass} />
      <path d="M25 38l6 6v23l-6 6Zm50 0-6 6v23l6 6ZM22 36l-7 2v3h8Zm56 0 7 2v3h-8Z" fill={metal} />
      <path d="M27 21l12-4m34 4-12-4M26 81l10 3m38-3-10 3" stroke={teal} strokeWidth="2" />
    </svg>
  );
}
