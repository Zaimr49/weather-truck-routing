import type { Heatmap } from './api'
import { HEAT_STOPS } from './risk'

/**
 * Draws the risk grid onto a canvas that the map stretches over the corridor.
 *
 * A normal density heatmap adds nearby points together, so two calm points close
 * to each other would look dangerous. This interpolates between forecast points
 * instead, so a colour always means the same risk score.
 *
 * Which forecast points affect each pixel never changes, so that part is worked
 * out once. A frame is then only a weighted sum and a colour lookup.
 */
const WIDTH = 320
const STEPS = 100 // palette entries per whole risk score

const mercatorY = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360))
const latitude = (y: number) => (Math.atan(Math.exp(y)) * 360) / Math.PI - 90

const palette = buildPalette()

function buildPalette() {
  const colors = new Uint8ClampedArray((4 * STEPS + 1) * 4)
  for (let i = 0; i <= 4 * STEPS; i++) {
    const score = i / STEPS
    const upper = Math.max(HEAT_STOPS.findIndex(([s]) => s >= score), 1)
    const [low, high] = [HEAT_STOPS[upper - 1], HEAT_STOPS[upper]]
    const f = (score - low[0]) / (high[0] - low[0])
    for (let c = 0; c < 4; c++) {
      const value = low[c + 1] + f * (high[c + 1] - low[c + 1])
      colors[i * 4 + c] = c === 3 ? value * 255 : value
    }
  }
  return colors
}

export class HeatRaster {
  readonly canvas = document.createElement('canvas')
  readonly corners: [[number, number], [number, number], [number, number], [number, number]]
  private readonly context: CanvasRenderingContext2D
  private readonly image: ImageData
  private readonly pixels: Uint32Array // pixels that have any forecast nearby
  private readonly cells: Uint16Array // four forecast points per pixel
  private readonly weights: Float32Array // and how much each one counts
  private readonly heatmap: Heatmap
  private readonly coverage: Float32Array // fades out at the corridor's edge

  constructor(heatmap: Heatmap) {
    this.heatmap = heatmap
    const { points, cellDegrees: size } = heatmap
    const index = new Map(points.map(([lon, lat], i) => [`${Math.round(lat / size)}:${Math.round(lon / size)}`, i]))
    const lons = points.map((p) => p[0])
    const lats = points.map((p) => p[1])
    const west = Math.min(...lons) - size
    const east = Math.max(...lons) + size
    const south = Math.min(...lats) - size
    const north = Math.max(...lats) + size
    const [bottom, top] = [mercatorY(south), mercatorY(north)]
    const aspect = (top - bottom) / (((east - west) * Math.PI) / 180)
    const height = Math.max(40, Math.min(480, Math.round(WIDTH * aspect)))

    this.corners = [[west, north], [east, north], [east, south], [west, south]]
    this.canvas.width = WIDTH
    this.canvas.height = height
    this.context = this.canvas.getContext('2d')!
    this.image = this.context.createImageData(WIDTH, height)

    const pixels: number[] = []
    const cells: number[] = []
    const weights: number[] = []
    const coverage: number[] = []
    // Halfway between straight and S-shaped blending: hides both creases and flat patches.
    const smooth = (t: number) => (t + t * t * (3 - 2 * t)) / 2
    for (let y = 0; y < height; y++) {
      // The map is Mercator, so equal steps down the canvas are not equal steps in latitude.
      const row = latitude(top - ((y + 0.5) / height) * (top - bottom)) / size
      const row0 = Math.floor(row)
      for (let x = 0; x < WIDTH; x++) {
        const col = (west + ((x + 0.5) / WIDTH) * (east - west)) / size
        const col0 = Math.floor(col)
        const [fy, fx] = [smooth(row - row0), smooth(col - col0)]
        const corners = [
          [index.get(`${row0}:${col0}`), (1 - fy) * (1 - fx)],
          [index.get(`${row0}:${col0 + 1}`), (1 - fy) * fx],
          [index.get(`${row0 + 1}:${col0}`), fy * (1 - fx)],
          [index.get(`${row0 + 1}:${col0 + 1}`), fy * fx],
        ] as const
        const total = corners.reduce((sum, [cell, w]) => sum + (cell === undefined ? 0 : w), 0)
        if (total < 0.02) continue
        pixels.push(y * WIDTH + x)
        coverage.push(Math.min(1, total * 1.4))
        for (const [cell, w] of corners) {
          cells.push(cell ?? 0)
          weights.push(cell === undefined ? 0 : w / total)
        }
      }
    }
    this.pixels = Uint32Array.from(pixels)
    this.cells = Uint16Array.from(cells)
    this.weights = Float32Array.from(weights)
    this.coverage = Float32Array.from(coverage)
  }

  /** Draw a moment, in hours after departure. Fractions blend the two nearest hours. */
  draw(hour: number) {
    const { scores } = this.heatmap
    const h = Math.min(Math.floor(hour), scores.length - 2)
    const [now, next, f] = [scores[h], scores[h + 1], hour - h]
    const blended = now.map((score, i) => score + f * (next[i] - score))
    const { data } = this.image
    for (let i = 0; i < this.pixels.length; i++) {
      const c = i * 4
      const score =
        blended[this.cells[c]] * this.weights[c] +
        blended[this.cells[c + 1]] * this.weights[c + 1] +
        blended[this.cells[c + 2]] * this.weights[c + 2] +
        blended[this.cells[c + 3]] * this.weights[c + 3]
      const from = Math.min(4 * STEPS, Math.floor(score * STEPS + 1e-4)) * 4
      const to = this.pixels[i] * 4
      data[to] = palette[from]
      data[to + 1] = palette[from + 1]
      data[to + 2] = palette[from + 2]
      data[to + 3] = palette[from + 3] * this.coverage[i]
    }
    this.context.putImageData(this.image, 0, 0)
  }
}
