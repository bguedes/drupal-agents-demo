import type { ReactNode } from 'react'

interface Props {
  id: string
  kicker: string
  title: string
  light?: boolean
  action?: ReactNode
}

export function SectionTitle({ id, kicker, title, light = false, action }: Props) {
  return (
    <div className={`section-title${light ? ' section-title--light' : ''}`}>
      <h2 id={id}><span>{kicker}</span>{title}</h2>
      {action}
    </div>
  )
}
