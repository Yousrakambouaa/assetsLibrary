import type { CSSProperties } from 'react';

const palettes = [
  ['var(--color-turquoise)', 'var(--color-sunshine)', 'var(--color-hot-pink)'],
  ['var(--color-lavender)', 'var(--color-lime-pop)', 'var(--color-hot-pink)'],
  ['var(--color-sunshine)', 'var(--color-turquoise)', 'var(--color-lavender)'],
  ['var(--color-hot-pink)', 'var(--color-sunshine)', 'var(--color-lavender)'],
  ['var(--color-lime-pop)', 'var(--color-lavender)', 'var(--color-turquoise)'],
  ['var(--color-tangerine)', 'var(--color-lavender)', 'var(--color-sunshine)'],
] as const;

function coverSeed(id: string) {
  let hash = 2166136261;
  for (const character of id) hash = Math.imul(hash ^ character.charCodeAt(0), 16777619);
  return hash >>> 0;
}

const motifs = [
  <g key="moonbase">
    <circle cx="134" cy="70" r="35" fill="var(--cover-spot)" />
    <path d="m32 142 37-55 25 33 25-24 54 46z" fill="var(--cover-accent)" />
    <path d="m69 87 14 20-14-2-9 5z" fill="#fff9ef" />
    <path d="M99 143v-22l22-16 25 16v22z" fill="#fff9ef" />
    <path d="M115 143v-17h13v17m32 2h22m-144 8h143" />
    <path d="M47 59h18m-9-9v18" />
  </g>,
  <g key="flight">
    <ellipse
      cx="107"
      cy="100"
      rx="76"
      ry="36"
      fill="var(--cover-accent)"
      transform="rotate(-21 107 100)"
    />
    <path d="M61 126q19-60 97-68-16 67-72 71z" fill="#fff9ef" />
    <path d="m61 126-21 14 10-25 22-10m14 24 8 17 28-24" fill="var(--cover-spot)" />
    <circle cx="124" cy="87" r="12" fill="var(--cover-spot)" />
    <path d="m59 136-16 24m34-24-12 17m103-41h18m-9-9v18M50 67h9m-4-5v10" />
  </g>,
  <g key="cartridge">
    <path d="m62 65 94-12 13 86-95 13z" fill="var(--cover-accent)" />
    <path d="M50 56h94l12 17v73H50z" fill="#fff9ef" />
    <rect x="64" y="77" width="76" height="40" rx="4" fill="var(--cover-spot)" />
    <path d="m76 105 14-15 11 10 14-14 14 19z" fill="var(--cover-accent)" />
    <path d="M70 131h23m9 0h10m8 0h13m-39 17v8m9-8v8m9-8v8m9-8v8m41-130h16m-8-8v16" />
  </g>,
  <g key="robot">
    <path d="M106 57V37m0 0 12-5" />
    <circle cx="123" cy="29" r="7" fill="var(--cover-spot)" />
    <rect x="59" y="56" width="95" height="63" rx="15" fill="#fff9ef" />
    <path d="M73 119v26h65v-26m-68 16-26-5v-22m97 27 28-11v-20" fill="var(--cover-accent)" />
    <rect x="73" y="71" width="67" height="29" rx="10" fill="var(--cover-spot)" />
    <path d="M87 86q5-10 11 0m18 0q5-10 11 0m-36 45h30m-40 15v11h17m20-11v11h17" />
    <path d="M44 52h13m-7-7v13m119 6h13m-7-6v13" />
  </g>,
];

export function VaultCover({ id, project = false }: { id: string; project?: boolean }) {
  const hash = coverSeed(id);
  const [color, spot, accent] = palettes[hash % palettes.length];
  const colors = {
    '--cover-color': color,
    '--cover-spot': spot,
    '--cover-accent': accent,
  } as CSSProperties;
  return (
    <div
      className="vault-cover"
      data-project={project || undefined}
      style={colors}
      aria-hidden="true"
    >
      <svg
        viewBox="0 0 210 180"
        fill="none"
        stroke="var(--ink)"
        strokeWidth="3"
        strokeLinejoin="round"
        strokeLinecap="round"
      >
        <path d="M28 28h32m86 130h38M25 143v15h17M188 42V28h-15" />
        {project ? (
          <g>
            <path d="m40 85 10-22h48l15 12h57l10 12-12 57H45z" fill="var(--cover-spot)" />
            <path d="m66 58 35-24 40 8 9 60-69 13z" fill="#fff9ef" />
            <path d="m91 62 36-7m-34 18 31-6m-29 16 20-4" />
            <path d="m36 94 49 1 13 10 78-8-8 47H45z" fill="var(--cover-accent)" />
            <path d="M67 120h64v15H67z" fill="#fff9ef" />
            <path d="M77 128h42" />
          </g>
        ) : (
          motifs[(hash >>> 7) % motifs.length]
        )}
        <path d="M21 168h168" strokeDasharray="3 5" />
      </svg>
      <span>{project ? 'Source archive' : 'Illustrated cover'}</span>
    </div>
  );
}
