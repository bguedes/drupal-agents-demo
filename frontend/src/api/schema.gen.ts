// Fichier généré par scripts/export_openapi.py à partir des modèles Pydantic de l'API : ne pas le modifier
// à la main. Après une modification d'un modèle : python scripts/export_openapi.py

/** Réponse finale. `trace_url` n'est renseigné que pour la console interne. */
export interface AnswerEvent {
  answer: string
  thread_id: string
  trace_id: string | null
  trace_url: string | null
}

export interface ChatRequest {
  question: string
  mode?: "citoyen" | "editorial"
  thread_id?: string | null
}

/** Une demande citoyenne du CRM simulé. */
export interface Demande {
  numero: string
  categorie: "voirie" | "proprete" | "encombrants" | "etat_civil" | "education" | "urbanisme" | "autre"
  description: string
  nom: string
  email: string
  statut: string
  cree_le: string
  delai_cible: string
}

export interface DetailOut {
  nid: number
  bundle: "page" | "article" | "faq" | "evenement" | "publication"
  title: string
  alias: string
  changed: string
  category: string
  body_html: string
  tags: string[]
  service: string
  horaires: string
  meta_description: string
  date_start: string | null
  date_end: string | null
  place: string
  issue_number: number | null
  period: string
  published: string | null
}

/** Échec du tour (message générique, le détail est dans les journaux du serveur). */
export interface ErrorEvent {
  message: string
}

export interface EventOut {
  nid: number
  title: string
  alias: string
  category: string
  excerpt: string
  date_start: string
  date_end: string | null
  place: string
}

export interface EventPage {
  items: EventOut[]
  total: number
  limit: number
  offset: number
}

export interface FeedbackRequest {
  trace_id: string
  positive: boolean
  comment?: string
}

export interface FeedbackResponse {
  recorded: boolean
}

/** Garde-fou du harness déclenché. `details` : explication, ou liste des liens ou filtres retirés, ou des actualités ajoutées. */
export interface GuardrailEvent {
  node: string
  name: "recherche_de_repli" | "liens_retires" | "routage_de_secours" | "email_non_fourni" | "filtre_non_demande" | "actualite_plus_recente" | "appel_outil_repare" | "donnee_non_sourcee" | "telephone_corrige" | "date_corrigee" | "bloc_outil_retire" | "lien_repare"
  details: string | string[]
}

export interface HTTPValidationError {
  detail?: ValidationError[]
}

export interface Page {
  items: TeaserOut[]
  total: number
  limit: number
  offset: number
}

export interface PublicationOut {
  nid: number
  title: string
  alias: string
  number: number | null
  period: string
  published: string
  excerpt: string
}

export interface ReindexResponse {
  chunks: number
}

/** Décision du routeur. */
export interface RouteEvent {
  node: string
  route: "info" | "demarche" | "hors_sujet"
}

/** Début du tour. */
export interface StartEvent {
  thread_id: string
  mode: "citoyen" | "editorial"
}

export interface TeaserOut {
  nid: number
  bundle: "page" | "article" | "faq" | "evenement" | "publication"
  title: string
  alias: string
  changed: string
  category: string
  excerpt: string
  tags: string[]
}

/** Un agent appelle un outil. */
export interface ToolCallEvent {
  node: string
  name: string
  args: Record<string, unknown>
}

/** Résultat d'un outil. `content` (tronqué) n'est envoyé qu'à la console interne. */
export interface ToolResultEvent {
  node: string
  name: string
  content?: string | null
}

export interface ValidationError {
  loc: (string | number)[]
  msg: string
  type: string
  input?: unknown
  ctx?: Record<string, unknown>
}
