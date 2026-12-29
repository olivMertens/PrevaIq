type Translate = (key: string) => string;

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
};

const terms: Record<string, string> = {
  crack: 'crack', dent: 'dent', scratch: 'scratch', shattered: 'shattered',
  crushed: 'crushed', missing_part: 'missingPart', pdr: 'pdr', refinish: 'refinish',
  repair: 'repair', replace: 'replace', replacement: 'replace',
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
  return part ? t(`vehicleParts.${part}`) : location.replaceAll('_', ' ');
}

export function damageDescription(description: string, t: Translate) {
  // The assessment joins damage type, components and repair method with " - ".
  // Only translate complete terms, never substrings of source prose (e.g. "accident").
  return description.split(/(\s+[-–—]\s+|,\s*|\s*[+/]\s*)/).map(fragment => {
    const key = code(fragment);
    if (Object.hasOwn(terms, key)) return t(`terms.${terms[key]}`);
    const part = vehiclePart(fragment);
    return part ? t(`vehicleParts.${part}`) : fragment;
  }).join('');
}
