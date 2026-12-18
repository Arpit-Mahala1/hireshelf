export default function ScoreBar({ score }) {
  return (
    <div
      className="score"
      role="meter"
      aria-label="Match score"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={score}
      aria-valuetext={`${score} out of 100`}
    >
      <span className="score-number" aria-hidden="true">
        {score}
        <span className="score-of">/100</span>
      </span>
      <span className="score-track" aria-hidden="true">
        <span className="score-fill" style={{ width: `${score}%` }} />
      </span>
    </div>
  );
}
