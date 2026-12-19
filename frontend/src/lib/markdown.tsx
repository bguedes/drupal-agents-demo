import { Fragment, type ReactNode } from 'react'
import { Link } from 'react-router-dom'

// Rendu Markdown minimal et sûr pour les réponses de l'assistant : paragraphes, listes, gras, liens.
// Aucun HTML n'est interprété : tout le texte passe par React, qui l'échappe.

const INLINE = /\*\*(.+?)\*\*|\[([^\]]+)\]\(([^)\s]+)\)|(?<![\w/])(\/[a-z0-9][a-z0-9/_-]*[a-z0-9])/gi

/** Chemin du site : « /x » mais pas « //hote » ni « /\\hote », que les navigateurs traitent comme des adresses externes. */
function isInternalPath(href: string): boolean {
  return /^\/(?![/\\])/.test(href)
}

function isSafeExternal(href: string): boolean {
  return /^https?:\/\//i.test(href)
}

function renderLink(label: string, href: string, key: string): ReactNode {
  if (isInternalPath(href)) return <Link key={key} to={href}>{label}</Link>
  if (isSafeExternal(href)) return <a key={key} href={href} target="_blank" rel="noopener noreferrer">{label}</a>
  return <Fragment key={key}>{label}</Fragment>
}

export function renderInline(text: string, keyPrefix = 'i'): ReactNode[] {
  const out: ReactNode[] = []
  let last = 0
  let n = 0
  for (const match of text.matchAll(INLINE)) {
    const index = match.index ?? 0
    if (index > last) out.push(text.slice(last, index))
    const key = `${keyPrefix}-${n++}`
    if (match[1] !== undefined) out.push(<strong key={key}>{match[1]}</strong>)
    else if (match[2] !== undefined) out.push(renderLink(match[2], match[3], key))
    else out.push(renderLink(match[4], match[4], key))
    last = index + match[0].length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

const LIST_ITEM = /^\s*([-*•]|\d+[.)])\s+/

interface Group {
  kind: 'p' | 'ul'
  lines: string[]
}

/** Regroupe les lignes d'un bloc : phrases consécutives = paragraphe, puces consécutives = liste. */
function groupLines(block: string): Group[] {
  const groups: Group[] = []
  for (const line of block.split('\n').filter((l) => l.trim())) {
    const kind = LIST_ITEM.test(line) ? 'ul' : 'p'
    const last = groups.at(-1)
    if (last && last.kind === kind) last.lines.push(line)
    else groups.push({ kind, lines: [line] })
  }
  return groups
}

export function Markdown({ text }: { text: string }) {
  const groups = text.trim().split(/\n{2,}/).flatMap(groupLines)
  return (
    <>
      {groups.map((g, b) => g.kind === 'ul' ? (
        <ul key={b}>
          {g.lines.map((l, i) => <li key={i}>{renderInline(l.replace(LIST_ITEM, ''), `${b}-${i}`)}</li>)}
        </ul>
      ) : (
        <p key={b}>
          {g.lines.map((l, i) => (
            <Fragment key={i}>{i > 0 && <br />}{renderInline(l.replace(/^#+\s*/, ''), `${b}-${i}`)}</Fragment>
          ))}
        </p>
      ))}
    </>
  )
}
