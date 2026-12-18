import { useEffect, useId, useMemo, useState } from 'react';
import { reference } from '../api/endpoints';

let catalogPromise = null;

/** The skill list is the same for everyone and rarely changes, so it is fetched once. */
function loadCatalog() {
  catalogPromise ??= reference.skills().catch((error) => {
    catalogPromise = null;
    throw error;
  });
  return catalogPromise;
}

export function resetSkillCatalogCache() {
  catalogPromise = null;
}

const MAX_SUGGESTIONS = 8;

export default function SkillPicker({
  label,
  hint,
  selected,
  onChange,
  withYears = false,
  max = 50,
  exclude = [],
  error,
}) {
  const id = useId();
  const [catalog, setCatalog] = useState([]);
  const [loadError, setLoadError] = useState(null);
  const [query, setQuery] = useState('');

  useEffect(() => {
    let active = true;
    loadCatalog()
      .then((skills) => active && setCatalog(skills))
      .catch((failure) => active && setLoadError(failure));
    return () => {
      active = false;
    };
  }, []);

  const taken = useMemo(
    () => new Set([...selected.map((s) => s.name), ...exclude].map((n) => n.toLowerCase())),
    [selected, exclude],
  );
  const matches = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return [];
    return catalog
      .filter((s) => s.name.toLowerCase().includes(needle) && !taken.has(s.name.toLowerCase()))
      .slice(0, MAX_SUGGESTIONS);
  }, [catalog, query, taken]);

  const atLimit = selected.length >= max;

  function add(name) {
    if (atLimit) return;
    onChange([...selected, withYears ? { name, years: '' } : { name }]);
    setQuery('');
  }

  function setYears(name, years) {
    onChange(selected.map((s) => (s.name === name ? { ...s, years } : s)));
  }

  function onKeyDown(event) {
    if (event.key === 'Enter') {
      event.preventDefault(); // Enter picks the first suggestion, it does not submit the form
      if (matches[0]) add(matches[0].name);
    }
  }

  return (
    <div className={`field${error ? ' field-invalid' : ''}`}>
      <label htmlFor={id}>{label}</label>
      {hint && <p className="hint">{hint}</p>}
      <input
        id={id}
        type="text"
        autoComplete="off"
        value={query}
        disabled={atLimit}
        placeholder={atLimit ? `Limit of ${max} reached` : 'Type to search the skill list'}
        onChange={(event) => setQuery(event.target.value)}
        onKeyDown={onKeyDown}
        aria-describedby={`${id}-status`}
      />
      <p id={`${id}-status`} className="visually-hidden" aria-live="polite">
        {query.trim() ? `${matches.length} matching skills` : ''}
      </p>
      {loadError && <p className="field-error">Could not load the skill list.</p>}
      {matches.length > 0 && (
        <ul className="suggestions" aria-label={`Matching skills for ${label}`}>
          {matches.map((skill) => (
            <li key={skill.id}>
              <button type="button" className="suggestion" onClick={() => add(skill.name)}>
                Add {skill.name}
              </button>
            </li>
          ))}
        </ul>
      )}
      {query.trim() && catalog.length > 0 && matches.length === 0 && (
        <p className="hint">No skill in the list matches &quot;{query.trim()}&quot;.</p>
      )}
      {selected.length > 0 && (
        <ul className="chosen" aria-label={`Selected: ${label}`}>
          {selected.map((skill) => (
            <li key={skill.name} className="chosen-item">
              <span>{skill.name}</span>
              {withYears && (
                <label className="years">
                  <span className="visually-hidden">Years of {skill.name}</span>
                  <input
                    type="number"
                    min="0"
                    max="60"
                    step="0.5"
                    placeholder="yrs"
                    value={skill.years ?? ''}
                    onChange={(event) => setYears(skill.name, event.target.value)}
                  />
                </label>
              )}
              <button
                type="button"
                className="remove"
                aria-label={`Remove ${skill.name}`}
                onClick={() => onChange(selected.filter((s) => s.name !== skill.name))}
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
