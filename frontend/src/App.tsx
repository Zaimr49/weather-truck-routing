import { useCallback, useRef, useState } from 'react'
import { fetchPlan, type Checkpoint, type Plan, type TripInput } from './api'
import ForecastSlider from './ForecastSlider'
import RiskGuide from './RiskGuide'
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
    <div className={plan ? 'app planned' : 'app'}>
      <header>
        <img src="/icon.svg" alt="" width="28" height="28" />
        <h1>Drymile</h1>
        <p>Weather-aware truck routing</p>
        <a href="https://github.com/Zaimr49/weather-truck-routing" target="_blank" rel="noopener">Source code</a>
      </header>
      <aside>
        <TripForm busy={busy} plan={plan} onSubmit={submit} />
        {error && <p className="error" role="alert">{error}</p>}
        {!plan && <RiskGuide />}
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
