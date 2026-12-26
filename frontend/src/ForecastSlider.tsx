import { useEffect, useState } from 'react'
import { formatTime } from './format'
import Icon from './Icon'
import { LEVEL_COLOR, LEVEL_NAME, LEVELS } from './risk'

const HOURS_PER_SECOND = 4

type Props = { hours: string[]; hour: number; onChange: (hour: number) => void }

export default function ForecastSlider({ hours, hour, onChange }: Props) {
  const last = hours.length - 1
  const [playing, setPlaying] = useState(false)

  useEffect(() => {
    if (!playing) return
    let frame = 0
    let position = hour >= last ? 0 : hour
    let before = performance.now()
    const tick = (now: number) => {
      // A frame's timestamp can be slightly earlier than the click, so never step backwards past 0.
      position = Math.min(last, position + (Math.max(0, now - before) / 1000) * HOURS_PER_SECOND)
      before = now
      onChange(position)
      if (position >= last) setPlaying(false)
      else frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
    // Only starting and stopping restarts the loop; it keeps its own position.
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [playing])

  const shown = new Date(Date.parse(hours[0]) + hour * 3_600_000)
  return (
    <div className="slider">
      <button aria-label={playing ? 'Pause' : 'Play the forecast'} onClick={() => setPlaying(!playing)}><Icon name={playing ? 'pause' : 'play'} /></button>
      <div className="slider-main">
        <div className="slider-label">
          <strong>{formatTime(shown)}</strong>
          <span>{Math.round(hour)} h after departure</span>
        </div>
        <input
          type="range"
          min={0}
          max={last}
          step={0.1}
          value={hour}
          aria-label="Forecast hours after departure"
          aria-valuetext={`${Math.round(hour)} hours, ${formatTime(shown)}`}
          onChange={(e) => {
            setPlaying(false)
            onChange(Number(e.target.value))
          }}
        />
        <div className="ticks"><span>0</span><span>12</span><span>24</span><span>36</span><span>48 h</span></div>
      </div>
      <ul className="legend" aria-label="Risk levels">
        {LEVELS.map((level) => (
          <li key={level}><i style={{ background: LEVEL_COLOR[level] }} />{LEVEL_NAME[level]}</li>
        ))}
      </ul>
    </div>
  )
}
