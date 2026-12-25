import { useCallback, useRef, useState } from 'react'
import { fetchPlan, type Checkpoint, type Plan, type TripInput } from './api'
import ForecastSlider from './ForecastSlider'
import RouteList from './RouteList'
import RouteMap from './RouteMap'
import TripForm from './TripForm'

export default function App() {
  const [plan, setPlan] = useState<Plan | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [focus, setFocus] = useState<Checkpoint | null>(null)
  const [hour, setHour] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const request = useRef<AbortController | null>(null)

  const submit = async (trip: TripInput) => {
    request.current?.abort()
    const controller = new AbortController()
    request.current = controller
    setBusy(true)
    setError('')
    try {
      const next = await fetchPlan(trip, controller.signal)
      setPlan(next)
      setSelectedId(next.routes[0].id)
      setFocus(null)
      setHour(0)
    } catch (cause) {
      if (!controller.signal.aborted) setError((cause as Error).message)
    } finally {
      if (request.current === controller) setBusy(false)
    }
  }

  const selectRoute = useCallback((id: string) => {
    setSelectedId(id)
    setFocus(null)
  }, [])

  const selected = plan?.routes.find((r) => r.id === selectedId)
  return (
    <div className="app">
      <aside>
        <header><h1>Weather-Aware Truck Routing</h1></header>
        <TripForm busy={busy} onSubmit={submit} />
        {error && <p className="error" role="alert">{error}</p>}
        {plan && selected && (
          <RouteList plan={plan} selected={selected} focus={focus} onSelectRoute={selectRoute} onFocus={setFocus} />
        )}
      </aside>
      <main>
        <RouteMap plan={plan} selectedId={selectedId} hour={hour} focus={focus} onSelectRoute={selectRoute} onFocus={setFocus} />
        {plan && <ForecastSlider hours={plan.heatmap.hours} hour={hour} onChange={setHour} />}
      </main>
    </div>
  )
}
