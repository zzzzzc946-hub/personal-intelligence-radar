export function RadarSkeleton() {
  return (
    <div className="radar-skeleton" aria-live="polite" aria-busy="true">
      <p>正在读取本地情报...</p>
      <div className="radar-skeleton-featured" />
      <div className="radar-skeleton-grid">{Array.from({ length: 4 }, (_, index) => <div key={index} />)}</div>
      <div className="radar-skeleton-pulse">{Array.from({ length: 8 }, (_, index) => <div key={index} />)}</div>
    </div>
  );
}
