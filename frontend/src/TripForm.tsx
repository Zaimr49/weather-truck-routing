import { useState } from 'react'
import type { Place, TripInput } from './api'
import { timeZone, toLocalInput } from './format'
import PlaceInput from './PlaceInput'

const nextHour = () => new Date(Math.ceil(Date.now() / 3_600_000) * 3_600_000)

export default function TripForm({ busy, onSubmit }: { busy: boolean; onSubmit: (trip: TripInput) => void }) {
  const [origin, setOrigin] = useState<Place | null>({ label: 'Chicago, Illinois, US', lat: 41.8756, lon: -87.6244 })
  const [destination, setDestination] = useState<Place | null>({ label: 'Denver, Colorado, US', lat: 39.7392, lon: -104.9849 })
  const [departure, setDeparture] = useState(toLocalInput(nextHour()))
  const [load, setLoad] = useState('42000')
  const [interval, setInterval] = useState(25)
  const [error, setError] = useState('')

  const submit = (event: React.FormEvent) => {
    event.preventDefault()
    if (!origin || !destination) {
      setError(`Pick the ${origin ? 'destination' : 'origin'} from the list of suggestions.`)
      return
    }
    setError('')
    onSubmit({ origin, destination, departure: new Date(departure), loadLb: Number(load), intervalMiles: interval })
  }

  return (
    <form className="trip" onSubmit={submit}>
      <PlaceInput label="Origin" value={origin} onChange={setOrigin} />
      <PlaceInput label="Destination" value={destination} onChange={setDestination} />
      <div className="pair">
        <div className="field">
          <label htmlFor="departure">Departure ({timeZone()})</label>
          <input id="departure" type="datetime-local" required value={departure} onChange={(e) => setDeparture(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="load">Load weight (lb)</label>
          <input id="load" type="number" min={0} max={80000} step="any" required value={load} onChange={(e) => setLoad(e.target.value)} />
        </div>
      </div>
      <fieldset>
        <legend>Check the weather every</legend>
        <div className="segmented">
          {[10, 25, 50].map((miles) => (
            <label key={miles}>
              <input type="radio" name="interval" checked={interval === miles} onChange={() => setInterval(miles)} />
              <span>{miles} mi</span>
            </label>
          ))}
        </div>
      </fieldset>
      {error && <p className="error" role="alert">{error}</p>}
      <button className="primary" disabled={busy}>{busy ? 'Checking routes and weather' : 'Find the safest route'}</button>
    </form>
  )
}
