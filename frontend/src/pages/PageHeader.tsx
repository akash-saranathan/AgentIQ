import type { ReactNode } from "react";

export function PageHeader({ eyebrow, title, description, meta }: {
  eyebrow?: string;
  title: string;
  description?: string;
  meta?: ReactNode;
}) {
  return (
    <header className="page-header">
      {eyebrow ? <div className="page-header__eyebrow">{eyebrow}</div> : null}
      <h1 className="page-header__title">{title}</h1>
      {description ? <p className="page-header__description">{description}</p> : null}
      {meta ? <div className="page-header__meta">{meta}</div> : null}
    </header>
  );
}
