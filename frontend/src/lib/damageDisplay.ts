import type { DamageArea, VehicleType } from './api';

type Translate = ((key: string) => string) & { has?: (key: string) => boolean };

const locations: Record<string, string> = {
  front: 'front', rear: 'rear', left: 'left', right: 'right',
  front_left: 'frontLeft', front_right: 'frontRight', rear_left: 'rearLeft', rear_right: 'rearRight',
  side_left: 'sideLeft', left_side: 'sideLeft', side_right: 'sideRight', right_side: 'sideRight',
  driver_side: 'driverSide', passenger_side: 'passengerSide', unknown: 'unknown',
  roof: 'roof', hood: 'hood', trunk: 'trunk', bumper: 'bumper', windshield: 'windshield',
  front_bumper: 'frontBumper', rear_bumper: 'rearBumper', door: 'door', fender: 'fender',
  quarter_panel: 'quarterPanel', front_left_fender: 'frontLeftFender', front_right_fender: 'frontRightFender',
  front_left_door: 'frontLeftDoor', left_door_front: 'frontLeftDoor',
  rear_left_door: 'rearLeftDoor', left_door_rear: 'rearLeftDoor',
  front_right_door: 'frontRightDoor', right_door_front: 'frontRightDoor',
  rear_right_door: 'rearRightDoor', right_door_rear: 'rearRightDoor',
  rear_left_quarter: 'rearLeftQuarter', rear_right_quarter: 'rearRightQuarter',
  rear_left_quarter_panel: 'rearLeftQuarter', rear_right_quarter_panel: 'rearRightQuarter',
  front_door_left: 'frontLeftDoor', front_door_right: 'frontRightDoor',
  rear_door_left: 'rearLeftDoor', rear_door_right: 'rearRightDoor',
  front_fender_left: 'frontLeftFender', front_fender_right: 'frontRightFender',
  rear_quarter_left: 'rearLeftQuarter', rear_quarter_right: 'rearRightQuarter',
};

const terms: Record<string, string> = {
  crack: 'crack', dent: 'dent', scratch: 'scratch', shattered: 'shattered',
  crushed: 'crushed', missing_part: 'missingPart', pdr: 'pdr', refinish: 'refinish',
  repair: 'repair', replace: 'replace', replacement: 'replace', inspect: 'inspect', unknown: 'unknown',
  panel_repair: 'panelRepair', panel_replace: 'panelReplace', panel_replacement: 'panelReplace',
  panel_repair_or_replace: 'panelEither', panel_repair_or_replacement: 'panelEither',
};

function code(text: string) {
  return text.trim().toLowerCase().replace(/[\s-]+/g, '_');
}

export function vehiclePart(location: string) {
  const key = code(location);
  return Object.hasOwn(locations, key) ? locations[key] : undefined;
}

export function damageLocation(location: string, t: Translate) {
  const part = vehiclePart(location);
  const key = `repairParts.${code(location)}`;
  if (!part && t.has?.(key)) return t(key);
  return part ? t(`vehicleParts.${part}`) : location.replaceAll('_', ' ');
}

export function repairPartLabel(part: string, t: Translate) {
  const key = `repairParts.${part}`;
  return t.has?.(key) === false ? part.replaceAll('_', ' ') : t(key);
}

type Point = readonly [number, number];
// Top view, front up. All coordinates are in the matching SVG viewBox, not screen pixels.
const car: Record<string, Point> = {
  front: [50, 10], frontBumper: [50, 10], frontLeft: [25, 16], frontRight: [75, 16],
  frontLeftFender: [20, 25], frontRightFender: [80, 25], hood: [50, 25],
  windshield: [50, 35], roof: [50, 50], frontLeftDoor: [15, 45], rearLeftDoor: [15, 60],
  frontRightDoor: [85, 45], rearRightDoor: [85, 60], rearBumper: [50, 90], trunk: [50, 80],
  rearLeftQuarter: [20, 75], rearRightQuarter: [80, 75], rearLeft: [25, 83], rearRight: [75, 83],
  rear: [50, 90], left: [20, 50], right: [80, 50], sideLeft: [20, 50], sideRight: [80, 50],
  mirror_left: [14, 36], mirror_right: [86, 36],
  headlight_left: [32, 19], headlight_right: [68, 19],
  tail_light_left: [31, 83], tail_light_right: [69, 83],
};

const scooter: Record<string, Point> = {
  wheel_front: [120, 18], front_mudguard: [120, 46], fork: [98, 66],
  headlight: [120, 89], front_fairing: [165, 111], windshield: [120, 117],
  mirror_left: [30, 85], mirror_right: [210, 85],
  fairing_left: [70, 181], fairing_right: [170, 181],
  rear_fairing: [120, 355], exhaust: [176, 369], tail_light: [120, 388], wheel_rear: [120, 419],
  front: [120, 89], frontLeft: [76, 110], frontRight: [164, 110],
  sideLeft: [70, 212], sideRight: [170, 212], left: [70, 212], right: [170, 212],
  rear: [120, 388], rearLeft: [79, 337], rearRight: [161, 337],
};

const motorcycle: Record<string, Point> = {
  ...scooter,
  front_fairing: [151, 103], fairing_left: [79, 184], fairing_right: [161, 184],
  lever_left: [34, 131], lever_right: [206, 131], handlebar: [120, 149],
  fuel_tank: [120, 208], frame: [113, 263],
  engine_cover_left: [77, 240], engine_cover_right: [163, 240],
  footrest_left: [51, 275], footrest_right: [189, 275],
  pannier_left: [57, 333], pannier_right: [183, 333],
};

export function damagePoint(type: VehicleType, area: DamageArea): Point | undefined {
  if (type === 'unknown') return;
  const points = type === 'motorcycle' ? motorcycle : type === 'scooter' ? scooter : car;
  const location = vehiclePart(area.location) ?? code(area.location);
  const point = Object.hasOwn(points, location) ? points[location] : undefined;
  const parts = [...(area.parts ?? []), ...(area.repair_lines ?? []).map(line => line.part), ...(area.included_parts ?? [])];
  const tokens = code(area.location).split('_');
  const left = tokens.includes('left') || location === 'driverSide';
  const right = tokens.includes('right') || location === 'passengerSide';
  if (parts.some(part => (left && part.endsWith('_right')) || (right && part.endsWith('_left')))) return;
  // Keep a specific corner: a generic fairing or bumper must not pull it to the centre.
  if (point && !['front', 'rear', 'left', 'right', 'sideLeft', 'sideRight'].includes(location)) return point;
  const known = [...new Set(parts.map(part => vehiclePart(part) ?? part).filter(part => Object.hasOwn(points, part)))];
  return known.length === 1 ? points[known[0]] : point;
}

export interface DamageCodes {
  description: string;
  damage_types?: string[];
  repair_method?: string | null;
}

function term(value: string, t: Translate) {
  const key = code(value);
  return Object.hasOwn(terms, key) ? t(`terms.${terms[key]}`) : undefined;
}

/**
 * Damage types and repair method of an area, in the UI language. The analysis prose is
 * written in the model's language, so it is shown only for an area without known codes.
 */
export function damageSummary(area: DamageCodes, t: Translate) {
  const types = (area.damage_types ?? []).map(value => term(value, t)).filter(Boolean);
  const repair = area.repair_method ? term(area.repair_method, t) : undefined;
  return [types.join(', '), repair].filter(Boolean).join(' · ') || area.description;
}
