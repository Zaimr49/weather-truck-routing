import { useEffect, useId, useState } from 'react'
import { searchPlaces, type Place } from './api'

type Props = { label: string; value: Place | null; onChange: (place: Place | null) => void }

export default function PlaceInput({ label, value, onChange }: Props) {
  const id = useId()
  const [text, setText] = useState(value?.label ?? '')
  const [places, setPlaces] = useState<Place[]>([])
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const [message, setMessage] = useState('')

  useEffect(() => {
    if (value || text.trim().length < 3) return
    const controller = new AbortController()
    const timer = setTimeout(async () => {
      try {
        const found = await searchPlaces(text.trim(), controller.signal)
        setPlaces(found)
        setActive(0)
        setMessage(found.length ? '' : 'No places found. Try a city and state.')
      } catch (error) {
        if (!controller.signal.aborted) setMessage((error as Error).message)
      }
    }, 250)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [text, value])

  const choose = (place: Place) => {
    setText(place.label)
    onChange(place)
    setOpen(false)
  }

  const onKeyDown = (event: React.KeyboardEvent) => {
    if (!open || !places.length) return
    if (event.key === 'ArrowDown') setActive((active + 1) % places.length)
    else if (event.key === 'ArrowUp') setActive((active + places.length - 1) % places.length)
    else if (event.key === 'Enter') choose(places[active])
    else if (event.key === 'Escape') setOpen(false)
    else return
    event.preventDefault()
  }

  const showList = open && places.length > 0
  return (
    <div className="field place">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        role="combobox"
        aria-expanded={showList}
        aria-controls={`${id}-list`}
        aria-activedescendant={showList ? `${id}-${active}` : undefined}
        autoComplete="off"
        placeholder="City or address"
        required
        value={text}
        onChange={(e) => {
          setText(e.target.value)
          setPlaces([])
          setMessage('')
          onChange(null)
          setOpen(true)
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={onKeyDown}
      />
      {showList && (
        <ul id={`${id}-list`} role="listbox">
          {places.map((place, i) => (
            <li
              key={place.label}
              id={`${id}-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => {
                e.preventDefault()
                choose(place)
              }}
            >
              {place.label}
            </li>
          ))}
        </ul>
      )}
      {open && message && <p className="hint">{message}</p>}
    </div>
  )
}
