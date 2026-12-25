import type { Level } from './risk'

export type Place = { label: string; lat: number; lon: number }

export type Checkpoint = {
  mile: number
  lat: number
  lon: number
  eta: string
  windMph: number
  rainInHr: number
  snowInHr: number
  level: Level
  score: number
  cause: 'wind' | 'rain' | 'snow' | 'none'
  loadRule: boolean
}

export type Route = {
  id: string
  recommended: boolean
  distanceMiles: number
  durationSeconds: number
  arrival: string
  milesByLevel: Record<Level, number>
  averageRisk: number
  worstLevel: Level
  checkpoints: Checkpoint[]
  segments: { level: Level; line: [number, number][] }[]
}

export type Heatmap = {
  cellDegrees: number
  points: [number, number][] // lon, lat
  hours: string[]
  scores: number[][] // [hour][point]
}

export type Plan = {
  routes: Route[]
  safeToTravel: boolean
  reason: string
  notice: string | null
  weatherGridMiles: number
  heatmap: Heatmap
}

export type TripInput = {
  origin: Place
  destination: Place
  departure: Date
  loadLb: number
  intervalMiles: number
}

async function read<T>(response: Response): Promise<T> {
  const data = await response.json().catch(() => null)
  if (!response.ok || !data) {
    throw new Error(data?.error ?? 'The server did not answer. Please try again.')
  }
  return data
}

export async function searchPlaces(query: string, signal: AbortSignal): Promise<Place[]> {
  const response = await fetch(`/api/geocode?q=${encodeURIComponent(query)}`, { signal })
  return (await read<{ places: Place[] }>(response)).places
}

export async function fetchPlan(trip: TripInput, signal: AbortSignal): Promise<Plan> {
  const point = ({ lat, lon }: Place) => ({ lat, lon })
  const response = await fetch('/api/plan', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    signal,
    body: JSON.stringify({
      origin: point(trip.origin),
      destination: point(trip.destination),
      departure: trip.departure.toISOString(),
      loadLb: trip.loadLb,
      intervalMiles: trip.intervalMiles,
    }),
  })
  return read<Plan>(response)
}
