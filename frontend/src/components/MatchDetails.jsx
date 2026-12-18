const percent = (fit) => `${Math.round(fit * 100)}%`;

function SkillLine({ label, skills }) {
  if (!skills.length) return null;
  return (
    <p className="why-skills">
      <strong>{label}:</strong> {skills.join(', ')}
    </p>
  );
}

/** The "why this score" panel: plain-English reasons first, then the numbers behind them. */
export default function MatchDetails({ match }) {
  return (
    <details className="why">
      <summary>Why this score</summary>
      <div className="why-body">
        <p className="why-summary">{match.summary}</p>
        <ul className="why-reasons">
          {match.reasons.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
        <SkillLine label="Matched required" skills={match.matched_required} />
        <SkillLine label="Missing required" skills={match.missing_required} />
        <SkillLine label="Matched nice-to-have" skills={match.matched_nice} />
        <table className="table table-compact">
          <caption className="visually-hidden">Score breakdown by component</caption>
          <thead>
            <tr>
              <th scope="col">Component</th>
              <th scope="col" className="num">
                Weight
              </th>
              <th scope="col" className="num">
                Fit
              </th>
              <th scope="col" className="num">
                Points
              </th>
            </tr>
          </thead>
          <tbody>
            {match.components.map((c) => (
              <tr key={c.key}>
                <th scope="row">{c.label}</th>
                <td className="num">{c.weight}</td>
                <td className="num">{percent(c.fit)}</td>
                <td className="num">{c.points}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
