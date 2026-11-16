export type PlanView = 'edit' | 'compare';

export function PlanViews({ mode, onPick, className, label }: {
  mode: PlanView; onPick: (mode: PlanView) => void; className: string; label: string;
}) {
  return <nav className={className} aria-label={label}>
    <button type="button" aria-pressed={mode === 'edit'} onClick={() => onPick('edit')}>Spatial Studio</button>
    <button type="button" aria-pressed={mode === 'compare'} onClick={() => onPick('compare')}>Alternatives</button>
  </nav>;
}
