import type { ReactNode } from "react";

export function PageHeader({ title, actions }: { title: string; actions?: ReactNode }) {
  return (
    <header className="workspace-header">
      <div>
        <p className="eyebrow">LOCAL WORKBENCH</p>
        <h1>{title}</h1>
      </div>
      {actions}
    </header>
  );
}
