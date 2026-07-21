const PRIVATE_SCORE_DETAIL = /raw|payload|hash|private|secret|credential|token/i;

function scoreDetail(value: unknown) {
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") return String(value);
  if (Array.isArray(value) && value.every((item) => typeof item === "string" || typeof item === "number" || typeof item === "boolean")) {
    return value.map(String).join("、");
  }
  return null;
}

export function ScoreComponents({ components }: { components: Record<string, unknown> }) {
  return <dl className="key-values">{Object.entries(components).map(([componentName, component]) => {
    const componentRecord = component && typeof component === "object" && !Array.isArray(component) ? component as Record<string, unknown> : null;
    const score = scoreDetail(componentRecord?.score ?? component) ?? "-";
    const details = componentRecord ? Object.entries(componentRecord)
      .filter(([key]) => key !== "score" && !PRIVATE_SCORE_DETAIL.test(key))
      .map(([key, value]) => [key, scoreDetail(value)] as const)
      .filter((entry): entry is readonly [string, string] => entry[1] !== null) : [];
    return <div key={componentName}><dt>{componentName}</dt><dd className="score-component"><strong>{score}</strong>{details.length ? <span className="score-component-details">{details.map(([key, value]) => <span key={key}>{key}: {value}</span>)}</span> : null}</dd></div>;
  })}</dl>;
}
