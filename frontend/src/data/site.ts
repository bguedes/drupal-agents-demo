// Données de structure du site, en attente d'un équivalent Drupal :
//  - menus (principal, accès rapides, pied de page) -> à exposer par l'API depuis les menus Drupal
// L'agenda et le magazine viennent de Drupal (types « evenement » et « publication ») via l'API.
import type { IconName } from '../components/ui/Icon'

export interface MenuItem {
  label: string
  to: string
}

export interface QuickLink extends MenuItem {
  icon: IconName
}

export const SITE_NAME = 'Valmont-sur-Seine'

export const MAIN_MENU: readonly MenuItem[] = [
  { label: 'Ma ville', to: '/vie-municipale/conseil-municipal' },
  { label: 'Démarches', to: '/demarches' },
  { label: 'Actualités', to: '/actualites' },
  { label: 'Cadre de vie', to: '/cadre-de-vie/dechets' },
  { label: 'Solidarité', to: '/solidarite/ccas' },
  { label: 'Sortir', to: '/agenda' },
]

export const QUICK_LINKS: readonly QuickLink[] = [
  { label: 'Portail famille', to: '/education/restauration-scolaire', icon: 'family' },
  { label: "Carte d'identité, passeport", to: '/demarches/carte-identite-passeport', icon: 'id' },
  { label: 'Signaler un problème', to: '/cadre-de-vie/signaler-probleme', icon: 'alert' },
  { label: 'Déchets, encombrants', to: '/cadre-de-vie/dechets', icon: 'trash' },
  { label: 'Médiathèque', to: '/culture/mediatheque', icon: 'book' },
  { label: 'La ville recrute', to: '/emploi/offres', icon: 'job' },
]

// Repris de la page Drupal « Contacter la mairie » (nid 1)
export const CONTACT = {
  address: ['Place de la Mairie', '00000 Valmont-sur-Seine'],
  phone: '01 30 00 00 00',
  hours: ['Lun. au ven. : 8h30–12h et 13h30–17h30', 'Sam. : 9h–12h (état civil et titres d’identité)'],
  contactPage: '/mairie/contact',
} as const

export const FOOTER_LINKS: readonly { title: string; links: readonly MenuItem[] }[] = [
  {
    title: 'Services',
    links: [
      { label: 'CCAS', to: '/solidarite/ccas' },
      { label: 'Police municipale', to: '/securite/police-municipale' },
      { label: 'Médiathèque', to: '/culture/mediatheque' },
      { label: 'Piscine des Tilleuls', to: '/sport/piscine' },
      { label: 'Conservatoire', to: '/culture/conservatoire' },
    ],
  },
  {
    title: 'Vie municipale',
    links: [
      { label: 'Le conseil municipal', to: '/vie-municipale/conseil-municipal' },
      { label: 'Budget participatif', to: '/actualites/budget-participatif-2027' },
      { label: 'Subventions aux associations', to: '/vie-associative/subventions' },
      { label: 'La ville recrute', to: '/emploi/offres' },
    ],
  },
]

export const ASSISTANT_EXAMPLES: readonly string[] = [
  'Quels sont les horaires de la mairie le samedi ?',
  'Comment me débarrasser d’un vieux canapé ?',
  'Combien coûte la cantine pour un quotient familial de 1 500 euros ?',
]
