import { useId, type ReactNode } from 'react';

function Illustration({ className, children }: { className: string; children: ReactNode }) {
  return (
    <svg
      className={`exhibit-illustration ${className}`}
      viewBox="0 0 360 255"
      aria-hidden="true"
      fill="none"
      stroke="var(--ink)"
      strokeWidth="5"
      strokeLinejoin="round"
      strokeLinecap="round"
    >
      {children}
    </svg>
  );
}

function Shadow() {
  return (
    <ellipse cx="180" cy="230" rx="143" ry="15" fill="var(--ink)" opacity=".17" stroke="none" />
  );
}

export function Collectible() {
  return (
    <Illustration className="collectible-figure">
      <Shadow />
      <g className="collectible-robot">
        <path d="M100 139 67 155l-12-22m151 15 27-16 11-25" strokeWidth="13" />
        <path d="M116 191v29H94v10h47v-36m26 0v36h49v-12h-23v-27" fill="#7657cb" />
        <path d="m96 138 17-15h76l18 17-9 49-22 13h-61l-18-17z" fill="#13c4cf" />
        <path d="m188 145 19-5-9 49-22 13 11-21z" fill="#008dc4" />
        <path d="m141 158 11-7 11 7v13l-11 7-11-7z" fill="#ffd23f" />
        <path d="M149 53V27m0 0 13-8" />
        <circle cx="170" cy="16" r="9" fill="#e52b91" />
        <path d="m92 72 13-21 72-6 30 19-3 53-20 16-75-2-19-18z" fill="#ffd23f" />
        <path d="m177 49 29 15-2 53-20 16 4-25z" fill="#ff633c" />
        <rect x="104" y="67" width="78" height="45" rx="17" fill="#252139" />
        <path
          d="M119 88q7-12 15 0m19 0q7-12 15 0m-30 9q7 7 13 0"
          stroke="#98ffe5"
          strokeWidth="4"
        />
        <path d="m55 132-11-12 5-11 13 10 8-10 6 12-7 12z" fill="#e52b91" />
        <path d="m236 114-6-12 8-5 6 5 6-15 9 5-2 12-8 10z" fill="#e52b91" />
      </g>
      <path
        d="M233 223q-9-14 5-30 10-10 12-23 9 10 9 16 39-7 48 28 5 19-33 19-31 0-41-10z"
        fill="#a9e85c"
      />
      <path d="M252 209h1m22-3h1" strokeWidth="8" />
      <path d="M259 216q6 6 12-1" strokeWidth="3" />
      <path d="m287 198 7 5" stroke="#fff" strokeWidth="3" />
    </Illustration>
  );
}

function Cottage() {
  return (
    <g>
      <path d="m95 103 68-45 58 42v91l-62 28-64-33z" fill="#ffe0a4" />
      <path d="m159 137 62-37v91l-62 28z" fill="#ff9a68" />
      <path d="m192 69 4-35 21 10v39" fill="#13c4cf" />
      <path d="m78 105 72-69 86 47-65 66z" fill="#e52b91" />
      <path d="m150 36 35 66 51-19-65 66z" fill="#9d3189" />
      <path d="m100 91 58 32m-39-50 36 21m35 21 23-22" stroke="#ffabc9" strokeWidth="3" />
      <path d="m117 196 1-48 25 13v48z" fill="#398873" />
      <path d="m193 143 16-8v23l-16 8z" fill="#a7f5f4" />
      <path d="m201 140v22m-8-8 16-8m-73 35h1" strokeWidth="3" />
      <path d="m186 162 31-16v10l-31 16z" fill="#7657cb" />
      <path d="m110 196 14 7-12 10-22-10z" fill="#e9d5cb" />
    </g>
  );
}

export function MiniatureHouse() {
  return (
    <Illustration className="miniature-house">
      <Shadow />
      <path d="m42 193 122-46 148 42v15l-126 33L42 207z" fill="#7657cb" />
      <path d="m42 193 122-46 148 42-126 34z" fill="#a9e85c" />
      <path d="m109 200 31 10-29 11-32-10z" fill="#ffe0a4" strokeWidth="3" />
      <g transform="translate(14 -9)">
        <Cottage />
      </g>
      <path d="M240 203v-16q-12-11-5-21 6-8 15 0 7-13 16-3 10 9 1 20v19z" fill="#42ad53" />
      <path d="m244 179 3 3m12-11 3 2" stroke="#ffd23f" strokeWidth="4" />
      <path d="m68 184 16-7m198 10 10-3" stroke="#398873" strokeWidth="3" />
    </Illustration>
  );
}

export function MotionDesk() {
  return (
    <Illustration className="motion-desk">
      <Shadow />
      <path d="M55 185v42h12l9-39m205 0 8 39h13v-49" fill="#8550aa" />
      <path d="m29 169 44-54h209l51 54v18H29z" fill="#ff633c" />
      <path d="m29 169 44-54h209l51 54z" fill="#ffd23f" />
      <path d="M87 127 67 96l25-36m-14 66h27" strokeWidth="8" />
      <path d="M76 60q14-22 37-7l14 12-44 14z" fill="#13c4cf" />
      <path d="m99 87-3 13m17-16 5 10m10-14 11 5" stroke="#ff633c" strokeWidth="3" />
      <path d="M250 74h47v59h-47z" fill="#e52b91" />
      <path d="m262 74-5-25m14 25 6-33m9 33 15-24" stroke="#7657cb" strokeWidth="7" />
      <path d="m112 135 18-51 104 8 14 47-19 23-97-2z" fill="#8550aa" />
      <path d="m112 127 18-49 52 7 51-2 15 48-20 21-97-3z" fill="#fff7ed" />
      <path d="m182 85-5 61m-49-28 33 3m-36 8 27 3" stroke="#aa91d7" strokeWidth="3" />
      <g className="motion-desk__pose">
        <path d="m192 123 9-11 11 4 8-10m-19 8 6 12 10 5m-12-5-13 6" strokeWidth="4" />
        <circle cx="204" cy="103" r="7" fill="#e52b91" strokeWidth="3" />
      </g>
      <path d="m125 110 9-9 7 5 9-10m-11 9 2 9 12-3m-12 3-10 3" stroke="#008dc4" strokeWidth="3" />
      <path d="m256 151 39-12 5 5-39 13-11-1z" fill="#13c4cf" strokeWidth="3" />
    </Illustration>
  );
}

export function MaterialTiles({ iridescent = false }: { iridescent?: boolean }) {
  const finish = useId();
  return (
    <Illustration className="material-tiles">
      <defs>
        <linearGradient id={finish} x2="1" y2="1">
          <stop stopColor={iridescent ? '#13c4cf' : '#ecfff6'} />
          <stop offset=".45" stopColor={iridescent ? '#e52b91' : '#42ad53'} />
          <stop offset=".68" stopColor={iridescent ? '#ffd23f' : '#238d72'} />
          <stop offset="1" stopColor="#6042aa" />
        </linearGradient>
      </defs>
      <Shadow />
      <path d="m40 126 71-36 75 40v19l-72 43-74-43z" fill="#7657cb" />
      <path d="m40 126 71-36 75 40-72 42z" fill="#fff0df" />
      <path
        d="m76 125 8-6 10 6-5 6zm26-16 10-5 8 6-7 5zm26 25 15-5 8 7-13 6zm-28 12 9-4 7 7-11 5z"
        fill="#e52b91"
        stroke="none"
      />
      <path d="m172 154 72-42 73 39v19l-74 46-71-41z" fill="#9c473b" />
      <path d="m172 154 72-42 73 39-74 45z" fill={iridescent ? '#bbb1e9' : '#ffac67'} />
      <path
        d="M191 156q45-15 58-33m-47 41q27-10 45-13t16-14m-41 37q25-15 55-23m-40 31 53-27"
        stroke={iridescent ? '#fff2fe' : '#b65d44'}
        strokeWidth="3"
      />
      <path d="m109 78 68-38 75 39v18l-71 45-72-43z" fill="#276c68" />
      <path d="m109 78 68-38 75 39-71 43z" fill={`url(#${finish})`} />
      <path d="m125 79 52-28 37 19m-58 26 16 9" stroke="#fff" strokeWidth="4" opacity=".7" />
    </Illustration>
  );
}

function Pine() {
  return (
    <g>
      <path d="M0 49v17" strokeWidth="8" />
      <path d="M0 0 19 33h-8l15 20q-25 15-52 0l15-20h-8z" fill="#42ad53" />
      <path d="m0 13-10 18m13 4-11 16" stroke="#cff486" strokeWidth="3" />
    </g>
  );
}

export function Diorama() {
  return (
    <Illustration className="world-diorama">
      <Shadow />
      <path d="m25 148 147-57 160 62-4 35-143 48-154-48z" fill="#955644" />
      <path d="m25 148 147-57 160 62-147 58z" fill="#a9e85c" />
      <path d="m185 211 147-58-4 35-143 48z" fill="#724a64" />
      <path d="m41 165 47 17m121 38 35-13m33-10 36-15" stroke="#dfa276" strokeWidth="3" />
      <path d="M69 152q49-24 90 2t71-1q22-20 54-14" stroke="#ffe0a4" strokeWidth="13" />
      <path d="M73 152q49-23 85 4" stroke="#f0ac71" strokeWidth="2" strokeDasharray="4 5" />
      <path d="M186 183q22-24 57-8 13 10-17 19-31 11-40-11z" fill="#13c4cf" strokeWidth="3" />
      <path d="M202 184q9-5 19-3m3 7 11-3" stroke="#e1fffb" strokeWidth="2" />
      <g transform="translate(29 17) scale(.6)">
        <Cottage />
      </g>
      <g transform="translate(111 20) scale(.51)">
        <Cottage />
      </g>
      <g transform="translate(247 74) scale(.9)">
        <Pine />
      </g>
      <g transform="translate(281 98) scale(.72)">
        <Pine />
      </g>
      <g transform="translate(59 101) scale(.63)">
        <Pine />
      </g>
      <path d="m93 171 8 3m31 3 8 3m163-25 7-3" stroke="#398873" strokeWidth="4" />
    </Illustration>
  );
}

export function FolderArchive() {
  return (
    <Illustration className="folder-archive">
      <Shadow />
      <path d="M47 118 63 96h232l17 20-21 101H65z" fill="#8550aa" />
      <path d="M67 120 55 69l59-14 18 12 82-17 17 83z" fill="#13c4cf" />
      <path d="m129 132-5-99 105-14 24 24 10 98z" fill="#fff7ed" />
      <path d="m229 19 3 27 21-3m-114 8 70-9m-67 27 82-10m-76 26 46-6" strokeWidth="3" />
      <path d="m209 128 23-62 68 22-18 59z" fill="#e52b91" />
      <path d="m241 82 42 14-9 25-41-14z" fill="#ffd23f" strokeWidth="3" />
      <path d="m242 105 12-8 7 11 9-4 4 10" strokeWidth="3" />
      <path d="m47 118 58 2 15 13 192-17-21 101-226 8z" fill="#ffd23f" />
      <path d="m69 209 216-9-4 16-216 9z" fill="#ff9a68" strokeWidth="3" />
      <rect x="110" y="157" width="139" height="34" rx="6" fill="#fff7ed" strokeWidth="3" />
      <text
        x="180"
        y="179"
        textAnchor="middle"
        fill="var(--ink)"
        stroke="none"
        fontFamily="var(--font-mono)"
        fontSize="15"
        fontWeight="700"
      >
        PROJECT DATA
      </text>
    </Illustration>
  );
}

export function Parcel() {
  return (
    <Illustration className="mystery-parcel">
      <Shadow />
      <path d="m71 124 70-38 145 24-65 49z" fill="#512b70" />
      <g className="mystery-parcel__surprise" strokeWidth="4">
        <path d="m155 52 9 16 19 3-13 13 2 19-17-9-17 9 3-19-14-13 19-3z" fill="#ffd23f" />
        <path d="m216 53 7-15m11 31 19-5m-127-7-15-11" stroke="#e52b91" />
      </g>
      <path d="m71 124 150 35v74L71 198z" fill="#ff633c" />
      <path d="m221 159 65-49v79l-65 44z" fill="#e52b91" />
      <path d="m99 149 24 5v57l-24-6zm143-6 16-12v76l-16 11z" fill="#ffd23f" strokeWidth="3" />
      <path d="m140 156 61 13v43l-61-15z" fill="#fff7ed" strokeWidth="3" />
      <path d="M162 173q1-8 10-5 10 3 4 10l-6 4v4m-1 7h1" />
      <g className="mystery-parcel__lid">
        <path d="m61 110 77-40 159 28-76 48z" fill="#13c4cf" />
        <path d="m61 110 160 36v21L61 131z" fill="#83e8df" />
        <path d="m221 146 76-48v22l-76 47z" fill="#008dc4" />
        <path d="m97 91 156 30v26l-18 11v-25L78 102z" fill="#ffd23f" strokeWidth="3" />
        <path d="m173 87 38 7-26 15-38-8z" fill="#fff7ed" strokeWidth="3" />
        <path d="m164 100 18 4m-9-10 19 4" strokeWidth="2" />
      </g>
    </Illustration>
  );
}
