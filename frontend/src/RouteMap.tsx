import { useEffect, useRef, useState } from 'react'
import type * as GeoJSON from 'geojson'
import * as maplibregl from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import type { Checkpoint, Plan, Route } from './api'
import { formatTime } from './format'
import { HeatRaster } from './heatRaster'
import { LEVEL_COLOR, LEVEL_NAME } from './risk'

maplibregl.setWorkerUrl(workerUrl)

const STYLE = 'https://tiles.openfreemap.org/styles/positron'
const EMPTY: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [] }
const levelColor = [
  'match', ['get', 'level'],
  ...Object.entries(LEVEL_COLOR).flat(),
  '#888',
] as unknown as maplibregl.ExpressionSpecification

type Props = {
  plan: Plan | null
  selectedId: string | null
  hour: number
  focus: Checkpoint | null
  onSelectRoute: (id: string) => void
  onFocus: (checkpoint: Checkpoint | null) => void
}

const collection = (features: GeoJSON.Feature[]): GeoJSON.FeatureCollection => ({ type: 'FeatureCollection', features })

function lines(routes: Route[]) {
  return collection(
    routes.flatMap((route) =>
      route.segments.map(({ level, line }) => ({
        type: 'Feature' as const,
        properties: { id: route.id, level },
        geometry: { type: 'LineString' as const, coordinates: line },
      })),
    ),
  )
}

/** Where the truck is a number of hours after departure. */
function truckAt(route: Route, departure: number, hour: number): [number, number] {
  const now = departure + hour * 3_600_000
  const points = route.checkpoints
  const next = points.findIndex((c) => Date.parse(c.eta) > now)
  if (next === -1) return [points.at(-1)!.lon, points.at(-1)!.lat]
  if (next === 0) return [points[0].lon, points[0].lat]
  const [a, b] = [points[next - 1], points[next]]
  const f = (now - Date.parse(a.eta)) / (Date.parse(b.eta) - Date.parse(a.eta))
  return [a.lon + f * (b.lon - a.lon), a.lat + f * (b.lat - a.lat)]
}

function popupContent(c: Checkpoint) {
  const box = document.createElement('div')
  const add = (text: string, className = '') => {
    const row = document.createElement('div')
    row.className = className
    row.textContent = text
    box.append(row)
  }
  add(`${LEVEL_NAME[c.level]} risk`, 'popup-title')
  add(`Mile ${Math.round(c.mile)}, arriving ${formatTime(c.eta)}`)
  add(`Wind ${c.windMph} mph`)
  add(`Rain ${c.rainInHr} in/hr`)
  add(`Snow ${c.snowInHr} in/hr`)
  if (c.loadRule) add('Raised by load weight', 'popup-note')
  return box
}

export default function RouteMap({ plan, selectedId, hour, focus, onSelectRoute, onFocus }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const [map, setMap] = useState<maplibregl.Map | null>(null)
  const raster = useRef<HeatRaster | null>(null)
  const truck = useRef<maplibregl.Marker | null>(null)
  const latest = useRef({ plan, selectedId, hour, onSelectRoute, onFocus })
  useEffect(() => {
    latest.current = { plan, selectedId, hour, onSelectRoute, onFocus }
  })

  // Create the map and its layers once.
  useEffect(() => {
    const instance = new maplibregl.Map({
      container: container.current!,
      style: STYLE,
      center: [-96, 39],
      zoom: 3.6,
      attributionControl: { compact: true },
    })
    instance.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    instance.addControl(new maplibregl.ScaleControl({ unit: 'imperial' }), 'bottom-right')
    instance.on('load', () => {
      for (const id of ['routes', 'checkpoints', 'ends']) instance.addSource(id, { type: 'geojson', data: EMPTY })
      const round = { 'line-cap': 'round', 'line-join': 'round' } as const
      instance.addLayer({ id: 'other-case', type: 'line', source: 'routes', layout: round, paint: { 'line-color': '#fff', 'line-width': 7 } })
      instance.addLayer({ id: 'other', type: 'line', source: 'routes', layout: round, paint: { 'line-color': levelColor, 'line-width': 4, 'line-opacity': 0.6 } })
      instance.addLayer({ id: 'main-case', type: 'line', source: 'routes', layout: round, paint: { 'line-color': '#17262a', 'line-width': 11 } })
      instance.addLayer({ id: 'main', type: 'line', source: 'routes', layout: round, paint: { 'line-color': levelColor, 'line-width': 6.5 } })
      instance.addLayer({ id: 'hit', type: 'line', source: 'routes', paint: { 'line-color': '#000', 'line-opacity': 0, 'line-width': 22 } })
      instance.addLayer({
        id: 'checkpoints', type: 'circle', source: 'checkpoints',
        paint: {
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 4, 3.5, 8, 7],
          'circle-color': levelColor, 'circle-stroke-color': '#fff', 'circle-stroke-width': 1.75,
        },
      })
      instance.addLayer({ id: 'ends', type: 'circle', source: 'ends', paint: { 'circle-radius': 8, 'circle-color': '#fff', 'circle-stroke-color': '#17262a', 'circle-stroke-width': 4 } })

      instance.on('click', (event) => {
        const box: [maplibregl.PointLike, maplibregl.PointLike] = [
          [event.point.x - 6, event.point.y - 6], [event.point.x + 6, event.point.y + 6],
        ]
        const { plan, selectedId, onFocus, onSelectRoute } = latest.current
        const point = instance.queryRenderedFeatures(box, { layers: ['checkpoints'] })[0]
        if (point) {
          onFocus(plan?.routes.find((r) => r.id === selectedId)?.checkpoints[point.properties.index] ?? null)
          return
        }
        onFocus(null)
        const line = instance.queryRenderedFeatures(event.point, { layers: ['hit'] })
        if (line.length && !line.some((l) => l.properties.id === selectedId)) onSelectRoute(line[0].properties.id)
      })
      instance.on('mousemove', (event) => {
        const over = instance.queryRenderedFeatures(event.point, { layers: ['checkpoints', 'hit'] }).length > 0
        instance.getCanvas().style.cursor = over ? 'pointer' : ''
      })
      setMap(instance)
    })
    return () => instance.remove()
  }, [])

  // A new plan: replace the heatmap, routes and view.
  useEffect(() => {
    if (!map) return
    if (map.getLayer('heat')) map.removeLayer('heat')
    if (map.getSource('heat')) map.removeSource('heat')
    raster.current = null
    map.getSource<maplibregl.GeoJSONSource>('routes')!.setData(plan ? lines(plan.routes) : EMPTY)
    if (!plan) return

    raster.current = new HeatRaster(plan.heatmap)
    raster.current.draw(latest.current.hour)
    map.addSource('heat', { type: 'canvas', canvas: raster.current.canvas, coordinates: raster.current.corners, animate: false })
    map.addLayer({ id: 'heat', type: 'raster', source: 'heat', paint: { 'raster-fade-duration': 0 } }, 'other-case')

    const bounds = new maplibregl.LngLatBounds()
    for (const route of plan.routes) for (const { line } of route.segments) for (const p of line) bounds.extend(p)
    map.fitBounds(bounds, { padding: { top: 50, right: 60, bottom: Math.min(210, map.getContainer().clientHeight * 0.3), left: 50 }, duration: 700 })
  }, [map, plan])

  // The selected route and its checkpoints.
  useEffect(() => {
    if (!map) return
    const route = plan?.routes.find((r) => r.id === selectedId)
    const chosen = ['==', ['get', 'id'], selectedId ?? ''] as maplibregl.FilterSpecification
    for (const id of ['main', 'main-case']) map.setFilter(id, chosen)
    for (const id of ['other', 'other-case']) map.setFilter(id, ['!', chosen] as maplibregl.FilterSpecification)
    const dot = (c: Checkpoint, index: number): GeoJSON.Feature => ({
      type: 'Feature',
      properties: { index, level: c.level },
      geometry: { type: 'Point', coordinates: [c.lon, c.lat] },
    })
    const points = route?.checkpoints ?? []
    map.getSource<maplibregl.GeoJSONSource>('checkpoints')!.setData(collection(points.map(dot)))
    map.getSource<maplibregl.GeoJSONSource>('ends')!.setData(
      collection(points.length ? [dot(points[0], 0), dot(points.at(-1)!, points.length - 1)] : []),
    )
    truck.current?.remove()
    truck.current = null
    if (route) {
      const element = document.createElement('div')
      element.className = 'truck'
      element.title = 'Truck position at the selected hour'
      truck.current = new maplibregl.Marker({ element })
        .setLngLat(truckAt(route, Date.parse(points[0].eta), latest.current.hour))
        .addTo(map)
    }
  }, [map, plan, selectedId])

  // The slider: redraw the heatmap and move the truck.
  useEffect(() => {
    const source = map?.getSource<maplibregl.CanvasSource>('heat')
    if (!map || !plan || !raster.current || !source) return
    raster.current.draw(hour)
    // Playing for one frame uploads the new picture without a permanent render loop.
    source.play()
    source.pause()
    const route = plan.routes.find((r) => r.id === selectedId)
    if (route) truck.current?.setLngLat(truckAt(route, Date.parse(route.checkpoints[0].eta), hour))
  }, [map, plan, selectedId, hour])

  useEffect(() => {
    if (!map || !focus) return
    const popup = new maplibregl.Popup({ closeButton: false, closeOnClick: false, offset: 12 })
      .setLngLat([focus.lon, focus.lat])
      .setDOMContent(popupContent(focus))
      .addTo(map)
    // Keep the point clear of the edges, the slider and room for its popup.
    const { x, y } = map.project([focus.lon, focus.lat])
    const { clientWidth: width, clientHeight: height } = map.getContainer()
    if (x < 20 || x > width - 20 || y < 20 || y > height - 230) {
      map.easeTo({ center: [focus.lon, focus.lat], offset: [0, Math.min(0, 160 - height / 2)] })
    }
    return () => {
      popup.remove()
    }
  }, [map, focus])

  return <div ref={container} className="map" aria-label="Map of routes and weather risk" />
}
