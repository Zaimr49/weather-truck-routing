import { memo } from 'react'
import type { Checkpoint, Plan, Route } from './api'
import { formatDuration, formatMiles, formatTime } from './format'
import { LEVEL_COLOR, LEVEL_NAME, LEVELS, type Level } from './risk'

export function LevelTag({ level }: { level: Level }) {
  return (
    <span className="level">
      <i style={{ background: LEVEL_COLOR[level] }} />
      {LEVEL_NAME[level]}
    </span>
  )
}

/** The trip from start to finish, coloured by the risk at each arrival time. */
function RiskStrip({ route }: { route: Route }) {
  const points = route.checkpoints
  const edges = [0, ...points.slice(1).map((c, i) => (c.mile + points[i].mile) / 2), route.distanceMiles]
  return (
    <div className="strip" aria-hidden="true">
      {points.map((c, i) => (
        <i key={c.mile} style={{ flexGrow: edges[i + 1] - edges[i], background: LEVEL_COLOR[c.level] }} />
      ))}
    </div>
  )
}

function RouteCard({ route, selected, onSelect }: { route: Route; selected: boolean; onSelect: () => void }) {
  const miles = LEVELS.filter((l) => route.milesByLevel[l] >= 0.5).reverse()
  return (
    <button className="route" aria-pressed={selected} onClick={onSelect}>
      <span className="route-head">
        <b className="shield">{route.id}</b>
        <strong>{formatDuration(route.durationSeconds)}</strong>
        <span>{formatMiles(route.distanceMiles)}</span>
        {route.recommended && <em>Recommended</em>}
      </span>
      <RiskStrip route={route} />
      <span className="route-miles">
        {miles.map((level) => (
          <span key={level}>
            <LevelTag level={level} /> {formatMiles(route.milesByLevel[level])}
          </span>
        ))}
      </span>
      <span className="route-foot">
        Arrives {formatTime(route.arrival)}. Average risk {route.averageRisk.toFixed(1)} of 4.
      </span>
    </button>
  )
}

type Props = {
  plan: Plan
  selected: Route
  focus: Checkpoint | null
  onSelectRoute: (id: string) => void
  onFocus: (checkpoint: Checkpoint) => void
}

/** Memoised because the slider re-renders the app on every frame. */
export default memo(function RouteList({ plan, selected, focus, onSelectRoute, onFocus }: Props) {
  return (
    <>
      <section className={plan.safeToTravel ? 'verdict' : 'verdict stop'} aria-live="polite">
        <h2>{plan.safeToTravel ? `Take route ${plan.routes[0].id}` : 'Do not depart at this time'}</h2>
        <p>{plan.reason}</p>
        {plan.notice && <p>{plan.notice}</p>}
      </section>
      <section className="routes" aria-label="Route options">
        {plan.routes.map((route) => (
          <RouteCard key={route.id} route={route} selected={route.id === selected.id} onSelect={() => onSelectRoute(route.id)} />
        ))}
      </section>
      <section className="checkpoints">
        <h2>Checkpoints on route {selected.id}</h2>
        <table>
          <thead>
            <tr><th>Mile</th><th>Arrival</th><th>Wind</th><th>Rain</th><th>Snow</th><th>Risk</th></tr>
          </thead>
          <tbody>
            {selected.checkpoints.map((c) => (
              <tr key={c.mile} className={c === focus ? 'on' : ''} onClick={() => onFocus(c)}>
                <td><button onClick={() => onFocus(c)}>{Math.round(c.mile)}</button></td>
                <td>{formatTime(c.eta)}</td>
                <td>{c.windMph.toFixed(1)}</td>
                <td>{c.rainInHr.toFixed(2)}</td>
                <td>{c.snowInHr.toFixed(2)}</td>
                <td><LevelTag level={c.level} />{c.loadRule && <small> by load</small>}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="hint">Wind in mph. Rain and snow in inches per hour. {plan.weatherGridMiles < 2 ? 'Weather is read at each checkpoint.' : `This is a long trip, so weather is read from a grid about ${plan.weatherGridMiles} miles wide.`}</p>
      </section>
    </>
  )
})
