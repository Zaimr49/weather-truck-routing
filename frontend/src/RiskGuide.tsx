import Icon from './Icon'
import { LEVEL_COLOR, LEVEL_NAME, LEVELS } from './risk'

/** The same limits as backend/routing/services/risk.py, from Low to No Travel. */
const LIMITS = [
  ['under 25', 'under 0.10', 'under 0.5'],
  ['25 to 34', '0.10 to 0.24', '0.5 to 0.9'],
  ['35 to 44', '0.25 to 0.49', '1.0 to 1.9'],
  ['45 to 54', '0.50 to 1.00', '2.0 to 3.0'],
  ['55 or more', 'over 1.00', 'over 3.0'],
]

/** Shown before the first search: how a stretch of road gets its colour. */
export default function RiskGuide() {
  return (
    <section className="guide">
      <h2>How risk is rated</h2>
      <p className="hint">Each checkpoint is rated on the weather at the time the truck gets there. The worst condition decides.</p>
      <table>
        <thead>
          <tr>
            <th>Risk</th>
            <th><Icon name="wind" />Wind<small>mph</small></th>
            <th><Icon name="rain" />Rain<small>in/hr</small></th>
            <th><Icon name="snow" />Snow<small>in/hr</small></th>
          </tr>
        </thead>
        <tbody>
          {LEVELS.map((level, i) => (
            <tr key={level}>
              <td><span className="level"><i style={{ background: LEVEL_COLOR[level] }} />{LEVEL_NAME[level]}</span></td>
              {LIMITS[i].map((limit, column) => <td key={column}>{limit}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="hint">Heavy loads are stricter in wind. Over 30,000 lb, Severe wind becomes No Travel. Over 40,000 lb, High wind becomes Severe.</p>
    </section>
  )
}
