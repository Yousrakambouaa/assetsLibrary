export function ReusePrint() {
  return (
    <svg
      viewBox="0 0 240 310"
      role="img"
      aria-label="Original Second Life print: a winding ribbon through a pixel sun and a checkerboard landscape"
    >
      <rect width="240" height="310" fill="var(--color-hot-pink)" />
      <g fill="var(--ink-deep)" fontFamily="var(--font-pixel)" textAnchor="middle">
        <text x="120" y="25" fontSize="13">
          ARCA EDITIONS / PRINT 001
        </text>
      </g>
      <g stroke="var(--ink)" strokeWidth="3">
        <circle cx="161" cy="92" r="45" fill="var(--color-sunshine)" />
        <path d="m15 132 45-56 44 56-19 25H29Z" fill="var(--color-lavender)" />
        <path d="m4 198 111-44 121 36v61L4 258Z" fill="var(--color-turquoise)" />
        <path
          d="M28 166c83-61 15-85 77-101 91-23 79 84 15 105-65 22-28 64 56 38"
          fill="none"
          strokeWidth="18"
          stroke="var(--ink)"
        />
        <path
          d="M28 166c83-61 15-85 77-101 91-23 79 84 15 105-65 22-28 64 56 38"
          fill="none"
          strokeWidth="11"
          stroke="var(--color-lime-pop)"
        />
        <path d="m169 196 20 7-11 16" fill="none" strokeWidth="8" stroke="var(--color-lime-pop)" />
      </g>
      <g fill="var(--ink-deep)">
        {Array.from({ length: 12 }, (_, i) => (
          <rect
            key={i}
            x={(i % 6) * 40}
            y={235 + Math.floor(i / 6) * 20}
            width="40"
            height="20"
            opacity={i % 2 === Math.floor(i / 6) % 2 ? 1 : 0}
          />
        ))}
      </g>
      <text
        x="120"
        y="295"
        fill="var(--ink-deep)"
        textAnchor="middle"
        fontFamily="var(--font-artistic)"
        fontSize="25"
      >
        SECOND LIFE.
      </text>
    </svg>
  );
}
export function PixelFlower() {
  return (
    <svg viewBox="0 0 100 100" aria-hidden="true" focusable="false">
      <path
        d="M35 0h30v25h10V15h15v20H75v10h25v20H75v10h15v15H65v10H35V75H25v15H10V65H0V35h25V25H15V10h20Z"
        fill="var(--color-sunshine)"
        stroke="var(--ink)"
        strokeWidth="2"
      />
      <path d="M35 35h30v30H35Z" fill="var(--color-hot-pink)" stroke="var(--ink)" strokeWidth="2" />
      <path d="M40 42h5v7h-5m15-7h5v7h-5M43 55h14v5H43" fill="var(--ink-deep)" />
    </svg>
  );
}
