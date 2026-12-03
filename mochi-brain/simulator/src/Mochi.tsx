import type { Expression } from './useDevice';

export type VisualExpression = Expression | 'pout' | 'shy' | 'proud' | 'sad';

export type EyeStyle = 'round' | 'arc' | 'soft_arc' | 'squint' | 'star' | 'heart' | 'wink' | 'tight' | 'dizzy' | 'flat';
export type MouthStyle = 'smile' | 'open_smile' | 'cat' | 'frown' | 'o' | 'wave' | 'flat' | 'tongue';
export type FaceEffect = 'none' | 'heart' | 'sparkle' | 'sweat' | 'tear' | 'question' | 'exclaim' | 'zzz' | 'anger' | 'music';

export type FaceRig = {
  eyeStyle: EyeStyle;
  mouthStyle: MouthStyle;
  browTilt: number;   // -1 (sad/worried) .. 0 (neutral) .. +1 (angry/determined)
  gazeX: number;      // -1 (left) .. +1 (right)
  gazeY: number;      // -1 (up) .. +1 (down)
  blush: number;      // 0 .. 1
  earDroop: number;   // -1 (perky) .. 0 (normal) .. +1 (droopy)
  effect: FaceEffect;
};

export const PRESET_RIGS: Record<VisualExpression, FaceRig> = {
  neutral:   { eyeStyle: 'round',    mouthStyle: 'smile',      browTilt: 0,     gazeX: 0,    gazeY: 0,    blush: 0.65, earDroop: 0,     effect: 'none' },
  smile:     { eyeStyle: 'arc',      mouthStyle: 'open_smile', browTilt: 0,     gazeX: 0,    gazeY: 0,    blush: 0.78, earDroop: -0.5,  effect: 'sparkle' },
  gentle:    { eyeStyle: 'soft_arc', mouthStyle: 'smile',      browTilt: -0.25, gazeX: 0,    gazeY: 0,    blush: 0.72, earDroop: 0.15,  effect: 'heart' },
  shy:       { eyeStyle: 'tight',    mouthStyle: 'wave',       browTilt: -0.2,  gazeX: 0,    gazeY: 0.2,  blush: 1.0,  earDroop: 0.25,  effect: 'heart' },
  playful:   { eyeStyle: 'wink',     mouthStyle: 'cat',        browTilt: 0.1,   gazeX: 0.2,  gazeY: 0,    blush: 0.75, earDroop: -0.45, effect: 'music' },
  proud:     { eyeStyle: 'star',     mouthStyle: 'cat',        browTilt: 0.2,   gazeX: 0,    gazeY: -0.1, blush: 0.8,  earDroop: -0.7,  effect: 'sparkle' },
  curious:   { eyeStyle: 'round',    mouthStyle: 'o',          browTilt: -0.15, gazeX: 0.35, gazeY: -0.3, blush: 0.55, earDroop: -0.4,  effect: 'question' },
  surprised: { eyeStyle: 'round',    mouthStyle: 'o',          browTilt: -0.35, gazeX: 0,    gazeY: -0.2, blush: 0.6,  earDroop: -0.8,  effect: 'exclaim' },
  thinking:  { eyeStyle: 'flat',     mouthStyle: 'flat',       browTilt: 0.15,  gazeX: 0.55, gazeY: -0.45,blush: 0.4,  earDroop: -0.1,  effect: 'question' },
  sleepy:    { eyeStyle: 'squint',   mouthStyle: 'smile',      browTilt: -0.1,  gazeX: 0,    gazeY: 0.3,  blush: 0.55, earDroop: 0.65,  effect: 'zzz' },
  pout:      { eyeStyle: 'round',    mouthStyle: 'frown',      browTilt: 0.85,  gazeX: -0.15,gazeY: 0.1,  blush: 0.45, earDroop: 0.55,  effect: 'anger' },
  sad:       { eyeStyle: 'round',    mouthStyle: 'frown',      browTilt: -0.85, gazeX: 0,    gazeY: 0.35, blush: 0.3,  earDroop: 0.9,   effect: 'tear' },
};

function renderEyes(r: FaceRig) {
  const gx = r.gazeX * 7;
  const gy = r.gazeY * 6;
  const browDy = r.browTilt * 9;
  const showBrow = Math.abs(r.browTilt) > 0.25;
  const brows = showBrow ? <g fill="none" stroke="#dab9ff" strokeWidth="6" strokeLinecap="round" opacity=".9">
    <path d={`M ${240} ${225 - browDy * 0.5} L ${278} ${225 + browDy * 0.6}`} />
    <path d={`M ${380} ${225 - browDy * 0.5} L ${342} ${225 + browDy * 0.6}`} />
  </g> : null;

  if (r.eyeStyle === 'arc') {
    return <>{brows}<g fill="none" stroke="url(#eye)" strokeWidth="14" strokeLinecap="round">
      <path d="M242 254 Q260 226 278 254" /><path d="M342 254 Q360 226 378 254" />
    </g></>;
  }
  if (r.eyeStyle === 'soft_arc') {
    return <>{brows}<g fill="none" stroke="url(#eye)" strokeWidth="11" strokeLinecap="round">
      <path d="M244 250 Q260 236 276 250" /><path d="M344 250 Q360 236 376 250" />
    </g></>;
  }
  if (r.eyeStyle === 'squint') {
    return <>{brows}<g fill="none" stroke="url(#eye)" strokeWidth="10" strokeLinecap="round">
      <path d="M244 254 Q260 264 276 254" /><path d="M344 254 Q360 264 376 254" />
    </g></>;
  }
  if (r.eyeStyle === 'tight') {
    return <>{brows}<g fill="none" stroke="url(#eye)" strokeWidth="10" strokeLinecap="round">
      <path d="M245 245 L274 254 M245 262 L274 254" />
      <path d="M375 245 L346 254 M375 262 L346 254" />
    </g></>;
  }
  if (r.eyeStyle === 'star') {
    return <>{brows}<g fill="url(#eye)" transform={`translate(${gx},${gy})`}>
      <path d="M260 226 l5 15 15 5 -15 5 -5 15 -5 -15 -15 -5 15 -5Z" />
      <path d="M360 226 l5 15 15 5 -15 5 -5 15 -5 -15 -15 -5 15 -5Z" />
    </g></>;
  }
  if (r.eyeStyle === 'heart') {
    return <>{brows}<g fill="#f3a6cf" transform={`translate(${gx},${gy})`}>
      <path d="M260 263 c-14 -9 -20 -18 -14 -26 c5 -6 12 -3 14 3 c2 -6 9 -9 14 -3 c6 8 0 17 -14 26Z" />
      <path d="M360 263 c-14 -9 -20 -18 -14 -26 c5 -6 12 -3 14 3 c2 -6 9 -9 14 -3 c6 8 0 17 -14 26Z" />
    </g></>;
  }
  if (r.eyeStyle === 'wink') {
    return <>{brows}<g stroke="url(#eye)" strokeWidth="11" strokeLinecap="round">
      <path d="M244 252 Q260 234 276 252" fill="none" />
      <g transform={`translate(${gx},${gy})`}>
        <rect x="346" y="230" width="26" height="40" rx="13" fill="url(#eye)" stroke="none" />
        <circle cx="354" cy="238" r="3.5" fill="#f8efff" stroke="none" opacity=".9" />
      </g>
    </g></>;
  }
  if (r.eyeStyle === 'dizzy') {
    return <>{brows}<g fill="none" stroke="url(#eye)" strokeWidth="5.5" strokeLinecap="round">
      <path d="M260 248 a4 4 0 1 1 4 4 a8 8 0 1 1 -8 -8 a13 13 0 1 1 14 13" />
      <path d="M360 248 a4 4 0 1 1 4 4 a8 8 0 1 1 -8 -8 a13 13 0 1 1 14 13" />
    </g></>;
  }
  if (r.eyeStyle === 'flat') {
    return <>{brows}<g className="eyes" fill="url(#eye)" transform={`translate(${gx},${gy})`}>
      <rect x="245" y="242" width="29" height="19" rx="9" />
      <rect x="345" y="242" width="29" height="19" rx="9" />
      <circle cx="254" cy="248" r="2.8" fill="#f8efff" opacity=".85" />
      <circle cx="354" cy="248" r="2.8" fill="#f8efff" opacity=".85" />
    </g></>;
  }
  // default: round
  const h = r.effect === 'exclaim' ? 50 : 40;
  const y = 249 - h / 2;
  return <>{brows}<g className="eyes" fill="url(#eye)" transform={`translate(${gx},${gy})`}>
    <rect x="246" y={y} width="27" height={h} rx="13.5" />
    <rect x="346" y={y} width="27" height={h} rx="13.5" />
    <circle cx="254" cy={y + 8} r="3.5" fill="#f8efff" opacity=".88" />
    <circle cx="354" cy={y + 8} r="3.5" fill="#f8efff" opacity=".88" />
  </g></>;
}

function renderMouth(style: MouthStyle) {
  switch (style) {
    case 'open_smile':
      return <path d="M297 279 Q310 298 323 279 Z" fill="#f3a6cf" stroke="#d5b9f2" strokeWidth="3" strokeLinejoin="round" />;
    case 'cat':
      return <path d="M295 282 Q302.5 291 310 282 Q317.5 291 325 282" fill="none" stroke="#d5b9f2" strokeWidth="4" strokeLinecap="round" />;
    case 'frown':
      return <path d="M298 290 Q310 279 322 290" fill="none" stroke="#c6addf" strokeWidth="4.5" strokeLinecap="round" />;
    case 'o':
      return <ellipse cx="310" cy="287" rx="7" ry="10" fill="#c6addf" />;
    case 'wave':
      return <path d="M300 286 Q305 280 310 286 Q315 280 320 286" fill="none" stroke="#f5aac3" strokeWidth="3.5" strokeLinecap="round" />;
    case 'flat':
      return <path d="M300 286 L320 284" fill="none" stroke="#c6addf" strokeWidth="4" strokeLinecap="round" />;
    case 'tongue':
      return <g>
        <path d="M297 281 Q310 291 323 281" fill="none" stroke="#d5b9f2" strokeWidth="4" strokeLinecap="round" />
        <path d="M305 286 Q310 301 316 286 Z" fill="#f59ab9" />
      </g>;
    default:
      return <path d="M300 281 Q310 291 320 281" fill="none" stroke="#c6addf" strokeWidth="4" strokeLinecap="round" />;
  }
}

function renderEffect(effect: FaceEffect) {
  switch (effect) {
    case 'heart':
      return <path d="M393 206 c2 -5 8 -5 10 0 c2 -5 8 -5 10 0 c0 6 -10 12 -10 12 s-10 -6 -10 -12Z" fill="#f5a4c7" opacity=".9" />;
    case 'sparkle':
      return <g fill="#e5d0ff" opacity=".92">
        <path d="M402 200 l2.5 7 7 2.5 -7 2.5 -2.5 7 -2.5 -7 -7 -2.5 7 -2.5Z" />
        <circle cx="218" cy="206" r="3.5" />
      </g>;
    case 'sweat':
      return <path d="M403 196 C408 205 411 212 403 216 C395 212 398 205 403 196Z" fill="#9bd8ff" opacity=".9" />;
    case 'tear':
      return <g fill="#9bd8ff" opacity=".88">
        <ellipse cx="276" cy="272" rx="4" ry="6.5" />
        <ellipse cx="344" cy="272" rx="3.5" ry="5.5" opacity=".65" />
      </g>;
    case 'question':
      return <text x="392" y="218" fill="#d8c1ff" fontSize="26" fontWeight="700">?</text>;
    case 'exclaim':
      return <text x="396" y="218" fill="#ffd29d" fontSize="26" fontWeight="700">!</text>;
    case 'zzz':
      return <g fill="#c9b4ec" fontWeight="700" opacity=".85">
        <text x="387" y="217" fontSize="16">z</text>
        <text x="398" y="205" fontSize="21">Z</text>
      </g>;
    case 'anger':
      return <g fill="none" stroke="#ff9db5" strokeWidth="3.5" strokeLinecap="round">
        <path d="M393 201 Q399 207 393 213 M409 201 Q403 207 409 213 M395 199 Q401 205 407 199 M395 215 Q401 209 407 215" />
      </g>;
    case 'music':
      return <text x="390" y="218" fill="#b7ebd2" fontSize="24" fontWeight="700">♪</text>;
    default:
      return null;
  }
}

export default function Mochi({ expression, rig, action, offline }: {
  expression: VisualExpression; rig?: FaceRig; action: string; offline: boolean;
}) {
  const face = rig || PRESET_RIGS[expression] || PRESET_RIGS.neutral;
  const earAngle = face.earDroop * 9;
  const blushRx = 13 + face.blush * 9;
  return <svg className={`mochi ${offline ? 'mochi-offline' : ''} ${action === 'wag_tail' ? 'wagging' : action === 'nod' ? 'nodding' : action === 'blink_request' ? 'blinking' : action === 'rest' ? 'resting' : ''}`}
    viewBox="0 0 620 490" role="img" aria-label={`奶油白麻薯小狗，当前表情 ${expression}`}>
    <defs>
      <radialGradient id="fur" cx="40%" cy="25%" r="80%"><stop stopColor="#fffef7" /><stop offset=".65" stopColor="#f6efdf" /><stop offset=".95" stopColor="#ded3be" /></radialGradient>
      <linearGradient id="ear" x1="0" x2=".8" y2="1"><stop stopColor="#c9a47d" /><stop offset="1" stopColor="#a77b54" /></linearGradient>
      <linearGradient id="screen" x2=".6" y2="1"><stop stopColor="#35333e" /><stop offset="1" stopColor="#191a24" /></linearGradient>
      <linearGradient id="mint" x2=".5" y2="1"><stop stopColor="#c4e6d4" /><stop offset="1" stopColor="#83b69c" /></linearGradient>
      <linearGradient id="eye" x2="0" y2="1"><stop stopColor="#dab9ff" /><stop offset="1" stopColor="#9f83ee" /></linearGradient>
      <filter id="shadow" x="-30%" y="-30%" width="160%" height="170%"><feDropShadow dx="0" dy="13" stdDeviation="13" floodColor="#6f6652" floodOpacity=".14" /></filter>
      <filter id="soft"><feGaussianBlur stdDeviation="9" /></filter>
      <filter id="blush"><feGaussianBlur stdDeviation="3" /></filter>
    </defs>
    <ellipse cx="310" cy="429" rx="166" ry="17" fill="#687a61" opacity=".14" filter="url(#soft)" />
    <g className="pet-body" filter="url(#shadow)">
      <path className="tail" d="M468 327 C558 297 556 387 498 374 C479 371 480 355 491 351 C514 356 519 335 504 332 C492 330 482 345 468 345" fill="url(#fur)" stroke="#ddd2be" strokeWidth="2" />
      <ellipse cx="309" cy="340" rx="179" ry="91" fill="url(#fur)" />
      <ellipse cx="213" cy="405" rx="45" ry="23" fill="#f4ecda" />
      <ellipse cx="403" cy="405" rx="45" ry="23" fill="#f4ecda" />
      <path d="M189 382 Q215 374 238 386 M381 385 Q404 375 430 383" fill="none" stroke="#ded4c0" strokeWidth="2" strokeLinecap="round" />
      <path d="M145 188 C141 105 218 71 309 77 C411 70 479 130 477 218 L471 285 C467 356 394 382 305 380 C211 379 142 352 140 285 Z" fill="url(#fur)" />
      <g transform={`rotate(${-earAngle} 170 155)`}>
        <path d="M177 124 C140 102 102 139 104 193 C103 241 115 283 143 291 C174 299 180 247 175 213 C169 179 195 145 177 124Z" fill="url(#ear)" />
        <path d="M128 160 Q115 216 133 257" fill="none" stroke="#d3af88" strokeWidth="7" strokeLinecap="round" opacity=".4" />
      </g>
      <g transform={`rotate(${earAngle} 450 155)`}>
        <path d="M443 124 C482 100 516 136 516 188 C521 234 509 284 481 291 C451 298 441 247 448 209 C451 175 427 146 443 124Z" fill="url(#ear)" />
        <path d="M492 160 Q505 216 488 257" fill="none" stroke="#d3af88" strokeWidth="7" strokeLinecap="round" opacity=".4" />
      </g>
      <path d="M207 108 Q231 91 257 100 M279 94 Q302 85 322 94 M350 99 Q372 89 392 109" fill="none" stroke="#fffef7" strokeWidth="10" strokeLinecap="round" opacity=".7" />
      <rect x="184" y="176" width="252" height="159" rx="57" fill="#d6cdba" />
      <rect x="186" y="174" width="248" height="154" rx="54" fill="url(#screen)" stroke="#49454c" strokeWidth="3" />
      <path d="M213 197 Q220 185 248 185 L368 185" fill="none" stroke="#6b656e" strokeWidth="3" strokeLinecap="round" opacity=".35" />
      <g className={`face face-${expression}`}>
        <ellipse cx="231" cy="281" rx={blushRx} ry="9" fill="#f5aac3" opacity={face.blush.toFixed(2)} filter="url(#blush)" />
        <ellipse cx="389" cy="281" rx={blushRx} ry="9" fill="#f5aac3" opacity={face.blush.toFixed(2)} filter="url(#blush)" />
        {renderEyes(face)}
        {renderMouth(face.mouthStyle)}
        {renderEffect(face.effect)}
      </g>
      <g className="bow" transform="translate(0,-258)">
        <path d="M306 349 Q270 321 260 344 Q252 367 282 368 L307 357 Z" fill="url(#mint)" stroke="#8fbaa3" strokeWidth="1.5" />
        <path d="M312 349 Q348 321 360 344 Q367 367 337 368 L311 357 Z" fill="url(#mint)" stroke="#8fbaa3" strokeWidth="1.5" />
        <path d="M303 356 L288 385 L309 377 L319 388 L322 355" fill="#9ac8af" />
        <rect x="301" y="341" width="20" height="24" rx="7" fill="#b2d9c2" stroke="#8fbaa3" />
        <path d="M272 348 L296 353 M326 353 L348 348" stroke="#e0f2e5" strokeWidth="2" fill="none" strokeLinecap="round" />
      </g>
      <path d="M174 311 Q179 331 195 337 M420 340 Q438 333 443 315" fill="none" stroke="#fffdf4" strokeWidth="8" strokeLinecap="round" opacity=".8" />
    </g>
    <g className="pet-sparkle" fill="#a9bf9c"><path d="M102 307 l4 10 10 4 -10 4 -4 10 -4 -10 -10 -4 10 -4Z" /><path d="M508 105 l3 7 7 3 -7 3 -3 7 -3 -7 -7 -3 7 -3Z" /></g>
  </svg>;
}
