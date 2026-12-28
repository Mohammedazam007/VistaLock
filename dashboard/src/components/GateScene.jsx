// Original twilight illustration. Repeated windows and trees share a single SVG definition.
const buildings = [
  [-18, 149, 103], [82, 199, 83], [164, 98, 72], [236, 146, 48],
  [303, 104, 92], [431, 173, 74], [497, 211, 94], [585, 116, 53], [636, 158, 98],
]

export default function GateScene() {
  return (
    <svg className="gate-art" viewBox="0 0 720 530" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id="sky" x2="0" y2="1">
          <stop stopColor="#354da1" stopOpacity="0"/><stop offset=".54" stopColor="#637ce5"/>
          <stop offset=".87" stopColor="#e4a3be"/><stop offset="1" stopColor="#ffc6a2"/>
        </linearGradient>
        <linearGradient id="asphalt" x2="0" y2="1">
          <stop stopColor="#5368af"/><stop offset=".35" stopColor="#263c78"/><stop offset="1" stopColor="#0f1d43"/>
        </linearGradient>
        <linearGradient id="paint" x2="0" y2="1">
          <stop stopColor="#e1dcff"/><stop offset=".35" stopColor="#8c9de3"/><stop offset=".45" stopColor="#eff1ff"/>
          <stop offset=".75" stopColor="#8494c9"/><stop offset="1" stopColor="#334a91"/>
        </linearGradient>
        <linearGradient id="glass" x2=".3" y2="1">
          <stop stopColor="#7999eb"/><stop offset=".52" stopColor="#3b5097"/><stop offset="1" stopColor="#142752"/>
        </linearGradient>
        <linearGradient id="reflection" x2="0" y2="1">
          <stop stopColor="#ff557b" stopOpacity=".6"/><stop offset="1" stopColor="#ff5676" stopOpacity="0"/>
        </linearGradient>
        <pattern id="windows" width="19" height="23" patternUnits="userSpaceOnUse">
          <path d="M3 6h10v11H3Z" fill="#8ea5fe"/>
        </pattern>
        <pattern id="barrier" width="40" height="20" patternUnits="userSpaceOnUse" patternTransform="skewX(-30)">
          <rect width="40" height="20" fill="#e0e6ff"/><rect width="19" height="20" fill="#ff647f"/>
        </pattern>
        <g id="tree">
          <path d="M0 0q-37-4-25-47L0-111l25 66Q35 0 0 0" fill="#1d3468"/>
          <path d="M0-111l25 66Q35 0 0 0" fill="#152854"/>
          <path d="M0 20v-91M0-25l-15-16M0-42l10-14" stroke="#0d204b" strokeWidth="4" fill="none"/>
        </g>
        <filter id="neon" x="-70%" width="240%" y="-100%" height="300%"><feGaussianBlur stdDeviation="6"/></filter>
      </defs>
      <path fill="url(#sky)" d="M0 0h720v310H0z"/>
      <circle cx="421" cy="173" r="57" fill="#ffdcc1"/>
      <path d="M282 173h172l-50 5h-72Zm88 16h154l-95 6h-59ZM7 71h105l31 4h-91ZM442 53h99l33 5h-79Z" fill="#ffddf4" opacity=".45"/>
      <path d="m0 233 80-32 127 24 87-24 103 26 134-30 84 18 105-29v122H0Z" fill="#8585cd"/>
      {buildings.map(([x,h,w], i) => <g key={x} transform={`translate(${x} ${290-h})`}>
        <path d={`M0 0h${w}v${h}H0Z`} fill={i%2 ? '#425ba5' : '#576db7'} />
        <rect x={w*.12} y="-8" width={w*.6} height="9" fill="#455da2" />
        <rect x="5" y="5" width={w-11} height={h-7} fill="url(#windows)" opacity=".62" />
        <rect x={w*.71} width={w*.29} height={h} fill="#273f83" opacity=".67" />
        <path d="M3 6h10v11H3zM22 52h10v11H22zM3 75h10v11H3z" fill="#ffce9d" />
      </g>)}
      <path fill="#304b86" d="M0 260q39-54 92-8 51-41 84 0 24-38 69-3 52-27 79 0 32-27 61 2 27-40 77-5 24-23 59 0 65-50 117 5 57-44 82 0v72H0Z"/>
      <path d="M0 288h720v242H0z" fill="url(#asphalt)"/>
      <path d="M0 280h249L0 444Zm720 0H471l249 164Z" fill="#182958"/>
      <path d="M0 307h210L0 404Zm720 0H510l210 97Z" fill="#425690"/>
      <path d="M0 396 210 307 0 413Zm720 0-210-89 210 106Z" fill="#849aee"/>
      <path d="M255 300 11 530h27Zm210 0 244 230h-27Z" fill="#9eafee" opacity=".58"/>
      <g>
        <use href="#tree" transform="translate(208 274) scale(.65)"/>
        <use href="#tree" transform="translate(158 274) scale(1.1)"/>
        <use href="#tree" transform="translate(95 292) scale(1.5)"/>
        <use href="#tree" transform="translate(31 302) scale(1.1)"/>
        <use href="#tree" transform="translate(489 277) scale(.65)"/>
        <use href="#tree" transform="translate(690 291) scale(1.8)"/>
      </g>
      <path d="M527 180h137v152H527Z" fill="#202f62"/>
      <path d="m527 180 137-18v170l-137-22Z" fill="#536ebb"/>
      <path d="m538 199 113-9v72l-113-6Z" fill="url(#glass)"/>
      <path d="M572 195v67m40-69v69" stroke="#273a77" strokeWidth="7"/>
      <path d="m515 175 163-26v30l-163 13Z" fill="#142956"/>
      <path d="m528 186 128-11" stroke="#ffc9a2" strokeWidth="4"/>
      <path d="M130 338V128" stroke="#111e46" strokeWidth="12"/>
      <g transform="translate(118 95) rotate(22)">
        <path d="M25 27v31H8V24" fill="#152751"/>
        <rect x="-14" width="80" height="35" rx="6" fill="#becbff"/>
        <path d="M-14 18h74v17H-9Z" fill="#6c83cd"/>
        <rect x="45" y="2" width="23" height="32" rx="6" fill="#0d2049"/>
        <ellipse cx="57" cy="18" rx="7" ry="10" fill="#4364ae"/>
        <ellipse cx="58" cy="18" rx="3" ry="5" fill="#81f7fe"/>
        <path d="M-18-3h93l-7 8h-86Z" fill="#e8ebff"/>
      </g>
      <path d="M160 268H548v13H160z" fill="url(#barrier)"/>
      <rect x="135" y="250" width="41" height="95" rx="4" fill="#142549"/>
      <rect x="152" y="250" width="25" height="95" rx="3" fill="#637ad0"/>
      <rect x="156" y="257" width="17" height="9" rx="2" fill="#70ffde"/>
      <path d="m239 413-88 117h118l22-117Zm242 0 88 117H451l-22-117Z" fill="url(#reflection)" opacity=".52"/>
      <ellipse cx="360" cy="422" rx="179" ry="18" fill="#091633"/>
      {[false,true].map(right => <g key={String(right)} transform={right ? 'translate(720 0) scale(-1 1)' : ''}>
        <rect x="216" y="368" width="43" height="64" rx="9" fill="#091632"/>
        <path d="M230 312q-42 1-41-15t39-5l13 12Z" fill="#142856"/>
        <path d="M361 233Q299 232 273 240Q260 243 229 302L212 321Q201 342 211 392L222 411H361Z" fill="url(#paint)"/>
        <path d="M361 240Q301 239 279 245Q268 247 242 299L361 297Z" fill="url(#glass)" stroke="#233975" strokeWidth="4"/>
        <path d="M361 243h-35l-51 51h20Z" fill="white" opacity=".1"/>
        <path d="M361 325H248l-36-8-4 28 48 12h105Z" fill="#102047"/>
        <path d="M361 331h-95l-53-7 9 15 39 4" stroke="#ff3956" strokeWidth="9" fill="none" filter="url(#neon)"/>
        <path d="M361 331h-95l-53-7 9 15 39 4" stroke="#ff5268" strokeWidth="6" fill="none"/>
        <path d="m221 327 46 6" stroke="#ffd6cb" strokeWidth="2"/>
        <path d="M361 402h-94l-42-16-13 5 13 25h136Z" fill="#142449"/>
        <path d="M222 394l26 8" stroke="#ff5372" strokeWidth="4"/>
      </g>)}
      <rect x="335" y="242" width="50" height="4" rx="2" fill="#ff7384"/>
      <rect x="301" y="354" width="118" height="32" rx="4" fill="#f9fcff" stroke="#243768" strokeWidth="3"/>
      <text x="360" y="376" textAnchor="middle" fontWeight="bold" fontFamily="monospace" fontSize="16" fill="#14254d">TS 09 AB 1234</text>
      <path d="M309 345h-18v15m0 20v15h18m102-50h18v15m0 20v15h-18" fill="none" stroke="#61ffdc" strokeWidth="4" strokeLinecap="round"/>
    </svg>
  )
}
