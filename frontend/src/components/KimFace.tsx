import { forwardRef } from 'react';

// Original vector artwork. Only state and mouth attributes change during playback.
export const KimFace = forwardRef<SVGSVGElement>(function KimFace(_, ref) {
  return (
    <svg ref={ref} xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 460" aria-hidden="true"
      className="kim-face" fill="none" strokeLinecap="round" strokeLinejoin="round">
      <style>{`
        .kim-face .lip { display:none }
        .kim-face .rest { display:inline }
        .kim-face[data-mouth="open"] .open,.kim-face[data-mouth="round"] .round,
        .kim-face[data-mouth="narrow"] .narrow { display:inline }
        .kim-face[data-mouth]:not([data-mouth="rest"]) .rest { display:none }
        .kim-face[data-state="listening"] .brows { transform:translateY(-6px) }
        .kim-face[data-state="thinking"] .eyes { transform:translate(4px,-3px) }
        .kim-face[data-state="thinking"] .brows { transform:rotate(-4deg);transform-origin:200px 143px }
        .kim-face[data-state="speaking"] .signal { opacity:1 }
        .kim-face[data-state="idle"] .eyes { opacity:.55 }
      `}</style>
      <defs>
        <linearGradient id="kim-shell" x2=".85" y2="1">
          <stop stopColor="#cee4ea"/><stop offset=".4" stopColor="#72839b"/>
          <stop offset=".72" stopColor="#33435b"/><stop offset="1" stopColor="#111928"/>
        </linearGradient>
        <radialGradient id="kim-glass" cx=".4" cy=".2" r=".8">
          <stop stopColor="#253950"/><stop offset="1" stopColor="#050a14"/>
        </radialGradient>
        <linearGradient id="kim-fade" x2="0" y2="1">
          <stop stopColor="#44566d"/><stop offset="1" stopColor="#111827" stopOpacity="0"/>
        </linearGradient>
      </defs>
      <circle cx="200" cy="193" r="169" stroke="currentColor" opacity=".21"/>
      <circle cx="200" cy="193" r="158" stroke="currentColor" strokeDasharray="1 7" opacity=".57"/>
      <path d="M18 435 Q26 383 92 368 L158 345 V270 H242 V345 L308 368 Q374 383 382 435Z" fill="url(#kim-fade)"/>
      <path d="M151 310 Q200 353 249 310 L244 340 Q200 375 156 340Z" fill="#081222"/>
      <path d="M104 366 L165 396 H235 L296 366 M163 339 Q200 362 237 339" stroke="currentColor" opacity=".8"/>
      <rect x="75" y="147" width="250" height="82" rx="23" fill="#101928" stroke="currentColor"/>
      <path d="M94 163 Q88 51 200 48 Q312 51 306 163 L299 228 Q294 263 235 305 Q200 327 165 305 Q106 263 101 228Z"
        fill="url(#kim-shell)" stroke="#a6bdd2"/>
      <path d="M106 164 Q103 91 200 93 Q297 91 294 164 L285 222 Q280 251 230 287 Q200 307 170 287 Q120 251 115 222Z"
        fill="url(#kim-glass)" stroke="#071022" strokeWidth="3"/>
      <path d="M165 61 L186 79 H214 L235 61 M108 218 L131 245 M292 218 L269 245" stroke="#263446" strokeWidth="2"/>
      <path d="M184 69 H216 M84 167 V209 M316 167 V209" stroke="currentColor" strokeWidth="4"/>
      <g stroke="currentColor" className="brows" strokeWidth="4">
        <path d="M130 149 Q148 136 176 145 M224 145 Q252 136 270 149"/>
      </g>
      <g className="eyes">
        {[154,246].map(x => <g key={x}>
          <ellipse cx={x} cy="174" rx="23" ry="13" fill="#c9f5ff"/>
          <circle cx={x} cy="174" r="12" fill="currentColor"/>
          <circle cx={x} cy="174" r="7" fill="#06101e"/>
          <circle cx={x-3} cy="170" r="3" fill="white"/>
        </g>)}
      </g>
      <path d="M200 185 L193 209 L201 212 L207 209" stroke="#658197" strokeWidth="2"/>
      <path className="signal" d="M130 207 L145 213 M270 207 L255 213" stroke="currentColor" opacity=".35" strokeWidth="3"/>
      <g stroke="#bfefff" strokeWidth="3" fill="#040915">
        <path className="lip rest" d="M176 237 Q200 251 224 237" fill="none"/>
        <ellipse className="lip round" cx="200" cy="243" rx="10" ry="9"/>
        <ellipse className="lip narrow" cx="200" cy="241" rx="23" ry="3"/>
        <path className="lip open" d="M179 236 Q200 230 221 236 Q218 259 200 259 Q182 259 179 236Z"/>
      </g>
    </svg>
  );
});
