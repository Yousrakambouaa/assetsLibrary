import { useId } from 'react';
export function ArcadeCabinet() {
  const screen = useId();
  return (
    <svg
      viewBox="0 0 300 500"
      role="img"
      aria-label="Original ARCA Replay arcade cabinet, with a pixel landscape game"
      className="entrance-arcade"
    >
      <defs>
        <clipPath id={screen}>
          <rect x="51" y="112" width="171" height="139" rx="8" />
        </clipPath>
      </defs>
      <g stroke="var(--ink)" strokeWidth="4" strokeLinejoin="round">
        <path
          d="m28 18 212-9 35 29-8 80-17 26 4 120 29 37-13 176-33 14L24 474l-7-174 17-39 5-121-22-33Z"
          fill="var(--color-lavender)"
        />
        <path
          d="m240 9 35 29-8 80-17 26 4 120 29 37-13 176-33 14 4-182-26-35 9-137 17-30Z"
          fill="var(--color-hot-pink)"
        />
        <path d="m28 18 212-9 1 72-216 7Z" fill="var(--color-sunshine)" />
        <path d="m33 94 198-6-7 183-190-6Z" fill="var(--color-turquoise)" />
        <rect x="46" y="105" width="181" height="152" rx="11" fill="var(--ink)" />
        <g clipPath={`url(#${screen})`} stroke="none">
          <path d="M51 112h171v139H51Z" fill="var(--color-arcade-blue)" />
          <circle cx="175" cy="145" r="20" fill="var(--color-sunshine)" />
          <path
            d="M51 219v-21h18v-18h19v20h19v17h30v-28h22v-23h18v22h16v26h29v37H51"
            fill="var(--color-lavender)"
          />
          <path
            d="M51 227h27v-12h25v15h27v-10h36v-12h26v16h30v27H51Z"
            fill="var(--color-lime-pop)"
          />
          <path d="M122 195h7v-7h20v7h7v24h-7v7h-20v-7h-7Z" fill="var(--color-gallery-white)" />
          <path d="M130 202h5v6h-5m9-6h5v6h-5" fill="var(--ink)" />
          <path
            d="M65 134h6v6h6v6h-6v6h-6v-6h-6v-6h6m32-9h4v4h-4m89 56h5v5h-5"
            fill="var(--color-gallery-white)"
          />
          <path
            d="M51 121h171m-171 9h171m-171 9h171m-171 9h171m-171 9h171m-171 9h171m-171 9h171m-171 9h171m-171 9h171m-171 9h171m-171 9h171m-171 9h171m-171 9h171m-171 9h171"
            stroke="var(--ink)"
            strokeWidth="1"
            opacity=".13"
          />
        </g>
        <path d="m34 265 190 6 27 38-234-9Z" fill="var(--color-sunshine)" />
        <ellipse cx="78" cy="286" rx="18" ry="6" fill="var(--color-lavender)" />
        <path d="m78 282 2-24" />
        <circle cx="80" cy="253" r="11" fill="var(--color-cherry-red)" />
        <ellipse cx="177" cy="289" rx="10" ry="5" fill="var(--color-hot-pink)" />
        <ellipse cx="204" cy="290" rx="10" ry="5" fill="var(--color-comic-green)" />
        <path d="m17 300 234 9-14 182L24 474Z" fill="var(--color-turquoise)" />
        <path d="m35 326 190 7-9 122-175-8Z" fill="var(--color-lavender)" />
        <rect x="155" y="346" width="49" height="67" rx="5" fill="var(--ink)" />
        <rect
          x="168"
          y="358"
          width="21"
          height="5"
          fill="var(--color-gallery-white)"
          stroke="none"
        />
        <circle cx="179" cy="389" r="9" fill="var(--color-sunshine)" />
        <path d="m56 393 26-39 26 39-26 39Z" fill="var(--color-hot-pink)" />
        <path d="m68 393 14-20 14 20-14 20Z" fill="var(--color-lime-pop)" />
        <path d="m38 462 185 8m-173-7 2 17m154-12-1 18" />
      </g>
      <g fill="var(--ink)" textAnchor="middle" fontFamily="var(--font-pixel)">
        <text x="132" y="52" fontSize="29" fontWeight="700">
          ARCA! REPLAY
        </text>
        <text x="133" y="73" fontSize="12">
          NO GOOD IDEA LEFT BEHIND
        </text>
        <text x="134" y="131" fontSize="10" fill="var(--color-gallery-white)">
          HIGH SCORE: A NEW STORY
        </text>
      </g>
    </svg>
  );
}
