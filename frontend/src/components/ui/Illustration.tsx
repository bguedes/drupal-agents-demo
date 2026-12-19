// Visuels vectoriels de remplacement tant que les contenus Drupal n'ont pas de champ image.
// Le motif dépend de la rubrique, la couleur de fond varie selon le nid : chaque carte reste reconnaissable.

const BACKGROUNDS = ['#030c36', '#87becb', '#00c1e0', '#0b1a5c', '#e6f7fb'] as const

function motif(category: string, ink: string, accent: string) {
  switch (category) {
    case 'Travaux':
      return <><path d="M60 200h280" stroke={ink} strokeWidth="10" /><path d="M200 50l70 120H130z" fill={accent} /><path d="M200 95v40M200 150v5" stroke={ink} strokeWidth="10" strokeLinecap="round" /></>
    case 'Solidarité':
      return <><g stroke={accent} strokeWidth="6" strokeLinecap="round"><path d="M200 50v150M135 87l130 76M135 163l130-76" /></g><circle cx="200" cy="125" r="14" fill={ink} /></>
    case 'Enfance':
      return <><circle cx="200" cy="175" r="42" fill={ink} /><circle cx="200" cy="105" r="28" fill={ink} /><circle cx="120" cy="75" r="12" fill={accent} /><circle cx="285" cy="95" r="9" fill={accent} /></>
    case 'Vie municipale':
    case 'Démocratie locale':
      return <><g fill={accent}><circle cx="110" cy="100" r="20" /><circle cx="170" cy="100" r="20" /><circle cx="230" cy="100" r="20" /><circle cx="290" cy="100" r="20" /></g><g fill={ink}><rect x="88" y="128" width="44" height="72" rx="18" /><rect x="148" y="128" width="44" height="72" rx="18" /><rect x="208" y="128" width="44" height="72" rx="18" /><rect x="268" y="128" width="44" height="72" rx="18" /></g></>
    case 'Stationnement':
      return <><rect x="150" y="50" width="100" height="150" rx="12" fill={ink} /><text x="200" y="152" textAnchor="middle" fontFamily="Bebas Neue, Impact" fontSize="96" fill={accent}>P</text></>
    case 'Mobilités':
      return <><circle cx="150" cy="170" r="34" fill="none" stroke={ink} strokeWidth="9" /><circle cx="260" cy="170" r="34" fill="none" stroke={ink} strokeWidth="9" /><path d="M150 170l45-60h45l20 60M195 110l-12-22" stroke={accent} strokeWidth="9" fill="none" strokeLinejoin="round" /></>
    case 'Sortir':
      return <g fill={accent}><path d="M200 40l14 42h44l-36 26 14 42-36-26-36 26 14-42-36-26h44z" /><circle cx="110" cy="190" r="10" /><circle cx="300" cy="180" r="14" /></g>
    case 'Sport':
      return <><path d="M40 160q40-25 80 0t80 0 80 0 80 0" stroke={accent} strokeWidth="10" fill="none" /><path d="M40 195q40-25 80 0t80 0 80 0 80 0" stroke={ink} strokeWidth="10" fill="none" /></>
    default:
      return <><path d="M200 50c-30 45-50 75-50 100a50 50 0 00100 0c0-25-20-55-50-100z" fill={ink} /><path d="M60 215h280" stroke={accent} strokeWidth="10" /></>
  }
}

export function Illustration({ category, seed }: { category: string; seed: number }) {
  const bg = BACKGROUNDS[Math.abs(seed) % BACKGROUNDS.length]
  const darkBg = bg === '#030c36' || bg === '#0b1a5c'
  const ink = darkBg ? '#87becb' : '#030c36'
  const accent = bg === '#00c1e0' ? '#ffffff' : '#00c1e0'
  return (
    <svg viewBox="0 0 400 250" preserveAspectRatio="xMidYMid slice" aria-hidden="true" focusable="false">
      <rect width="400" height="250" fill={bg} />
      {motif(category, ink, accent)}
    </svg>
  )
}
