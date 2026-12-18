import { useEffect, useId, useState } from 'react';
import { reference } from '../api/endpoints';
import { useDebounce } from '../hooks/useDebounce';

export default function LocationPicker({
  label,
  hint,
  selected,
  onChange,
  max = 10,
  error,
  disabled = false,
}) {
  const id = useId();
  const [query, setQuery] = useState('');
  const [found, setFound] = useState({ query: '', places: [] });
  const [failed, setFailed] = useState(false);
  const debounced = useDebounce(query.trim());
  const atLimit = selected.length >= max;
  // Results belong to the query that fetched them; anything else is stale and hidden.
  const matches =
    found.query === debounced && debounced
      ? found.places.filter((p) => !selected.some((s) => s.id === p.id))
      : [];

  useEffect(() => {
    if (!debounced) return undefined;
    const controller = new AbortController();
    reference
      .locations(debounced, { signal: controller.signal })
      .then((places) => {
        setFailed(false);
        setFound({ query: debounced, places });
      })
      .catch(() => !controller.signal.aborted && setFailed(true));
    return () => controller.abort();
  }, [debounced]);

  function add(place) {
    onChange([...selected, place]);
    setQuery('');
  }

  return (
    <div className={`field${error ? ' field-invalid' : ''}`}>
      <label htmlFor={id}>{label}</label>
      {hint && <p className="hint">{hint}</p>}
      {!atLimit && (
        <input
          id={id}
          type="text"
          autoComplete="off"
          disabled={disabled}
          value={query}
          placeholder="Type a city"
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter') {
              event.preventDefault();
              if (matches[0]) add(matches[0]);
            }
          }}
        />
      )}
      {failed && <p className="field-error">Could not look up locations.</p>}
      {matches.length > 0 && (
        <ul className="suggestions" aria-label={`Matching places for ${label}`}>
          {matches.map((place) => (
            <li key={place.id}>
              <button type="button" className="suggestion" onClick={() => add(place)}>
                Add {place.label}, {place.country}
              </button>
            </li>
          ))}
        </ul>
      )}
      {selected.length > 0 && (
        <ul className="chosen" aria-label={`Selected: ${label}`}>
          {selected.map((place) => (
            <li key={place.id} className="chosen-item">
              <span>{place.label}</span>
              <button
                type="button"
                className="remove"
                aria-label={`Remove ${place.label}`}
                onClick={() => onChange(selected.filter((s) => s.id !== place.id))}
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
      {error && <p className="field-error">{error}</p>}
    </div>
  );
}
