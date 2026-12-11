import { type ReactNode } from 'react';

export function PageFoundation({
  title,
  room,
  children,
}: {
  title: string;
  room: string;
  children: ReactNode;
}) {
  return (
    <section className="page-foundation" aria-labelledby="page-title">
      <p className="specimen-label">ARCA! / {room}</p>
      <h1 id="page-title">{title}</h1>
      <span className="foundation-status">Temporary page foundation</span>
      <div className="page-foundation__body">{children}</div>
    </section>
  );
}
