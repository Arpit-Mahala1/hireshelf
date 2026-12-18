/**
 * A row of skill tags. Matched skills are shaded and read "(matched)" to screen readers,
 * so the meaning does not depend on colour alone.
 */
export default function SkillList({ label, skills, have = [] }) {
  if (!skills.length) return null;
  const owned = new Set(have.map((name) => name.toLowerCase()));
  return (
    <ul className="skills" aria-label={label}>
      {skills.map((skill) => {
        const name = skill.name ?? skill;
        const years = skill.years ? ` ${skill.years} yr` : '';
        const matched = owned.has(name.toLowerCase());
        return (
          <li key={name} className={matched ? 'skill skill-have' : 'skill'}>
            {name}
            {years}
            {matched && <span className="visually-hidden"> (matched)</span>}
          </li>
        );
      })}
    </ul>
  );
}
