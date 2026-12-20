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

const MAX_SUGGESTIONS = 20;

/** Lower is better: the exact name, then names that start with the text, then words that do. */
function rank(name, needle) {
  if (name === needle) return 0;
  if (name.startsWith(needle)) return 1;
  if (name.split(/[\s./()&-]+/).some((word) => word.startsWith(needle))) return 2;
  return 3;
}

function findMatches(catalog, needle) {
  return catalog
    .map((skill) => ({ skill, lower: skill.name.toLowerCase() }))
    .filter(({ lower }) => lower.includes(needle))
    .map((entry) => ({ ...entry, rank: rank(entry.lower, needle) }))
    .sort((a, b) => a.rank - b.rank || a.lower.localeCompare(b.lower))
    .map(({ skill }) => skill);
}

function BrowseSkills({ catalog, isTaken, onAdd, disabled }) {
  const id = useId();
  const [category, setCategory] = useState('');
  const categories = [...new Set(catalog.map((s) => s.category))].sort((a, b) =>
    a.localeCompare(b),
  );
  const inCategory = catalog.filter((s) => s.category === category && !isTaken(s.name));

  return (
    <div className="browse">
      <label htmlFor={id}>Category</label>
      <select id={id} value={category} onChange={(event) => setCategory(event.target.value)}>
        <option value="">Choose a category</option>
        {categories.map((name) => (
          <option key={name} value={name}>
            {name}
          </option>
        ))}
      </select>
      {category && (
        <ul className="browse-list" aria-label={`Skills in ${category}`}>
          {inCategory.map((skill) => (
            <li key={skill.id}>
              <button
                type="button"
                className="browse-skill"
                aria-label={`Add ${skill.name}`}
                disabled={disabled}
                onClick={() => onAdd(skill.name)}
              >
                {skill.name}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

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
  const [browsing, setBrowsing] = useState(false);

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
  const isTaken = (name) => taken.has(name.toLowerCase());
  const found = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return [];
    return findMatches(catalog, needle).filter((s) => !taken.has(s.name.toLowerCase()));
  }, [catalog, query, taken]);
  const matches = found.slice(0, MAX_SUGGESTIONS);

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
        {query.trim() ? `${found.length} matching skills` : ''}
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
      {found.length > matches.length && (
        <p className="hint">
          Showing {matches.length} of {found.length}. Keep typing to narrow the list.
        </p>
      )}
      {query.trim() && catalog.length > 0 && matches.length === 0 && (
        <p className="hint">No skill in the list matches &quot;{query.trim()}&quot;.</p>
      )}
      {catalog.length > 0 && (
        <button
          type="button"
          className="browse-toggle"
          aria-expanded={browsing}
          onClick={() => setBrowsing((open) => !open)}
        >
          {browsing ? 'Close the skill list' : `Browse all ${catalog.length} skills`}
        </button>
      )}
      {browsing && (
        <BrowseSkills catalog={catalog} isTaken={isTaken} onAdd={add} disabled={atLimit} />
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
