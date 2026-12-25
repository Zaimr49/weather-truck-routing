export const LEVELS = ['LOW', 'MODERATE', 'HIGH', 'SEVERE', 'NO_TRAVEL'] as const
export type Level = (typeof LEVELS)[number]

export const LEVEL_NAME: Record<Level, string> = {
  LOW: 'Low',
  MODERATE: 'Moderate',
  HIGH: 'High',
  SEVERE: 'Severe',
  NO_TRAVEL: 'No Travel',
}

export const LEVEL_COLOR: Record<Level, string> = {
  LOW: '#2f9e6e',
  MODERATE: '#e8b51f',
  HIGH: '#ee7a1b',
  SEVERE: '#cf2f35',
  NO_TRAVEL: '#5b1a6b',
}

/** Heatmap colour stops: score, red, green, blue, opacity. Whole scores are level boundaries. */
export const HEAT_STOPS: [number, number, number, number, number][] = [
  [0, 120, 196, 168, 0.1],
  [0.6, 80, 176, 136, 0.4],
  [1, 226, 200, 70, 0.55],
  [1.6, 232, 181, 31, 0.65],
  [2, 240, 145, 40, 0.68],
  [2.6, 238, 115, 27, 0.72],
  [3, 214, 60, 50, 0.74],
  [3.9, 190, 35, 60, 0.78],
  [4, 91, 26, 107, 0.82],
]
