import type { SVGProps } from 'react'

const PATHS = {
  search: <><circle cx="11" cy="11" r="7" /><path d="M16.5 16.5L21 21" /></>,
  user: <><circle cx="12" cy="8" r="4" /><path d="M4 21c1-4.5 4.3-7 8-7s7 2.5 8 7" /></>,
  menu: <path d="M3 6h18M3 12h18M3 18h18" />,
  close: <path d="M5 5l14 14M19 5L5 19" />,
  chat: <><path d="M21 12a8 8 0 01-11.6 7.1L4 20.5l1.4-4.7A8 8 0 1121 12z" /><path d="M8.5 12h.01M12 12h.01M15.5 12h.01" strokeWidth={3} /></>,
  pin: <><path d="M12 22s7-6.5 7-12a7 7 0 10-14 0c0 5.5 7 12 7 12z" /><circle cx="12" cy="10" r="2.5" /></>,
  send: <path d="M4 12l16-8-6 16-2.5-6.5L4 12z" />,
  family: <><circle cx="7.5" cy="6" r="2.5" /><circle cx="16.5" cy="6" r="2.5" /><circle cx="12" cy="13" r="2" /><path d="M3 20v-4a4.5 4.5 0 019 0M12 20v-4a4.5 4.5 0 019 0" /></>,
  id: <><rect x="2.5" y="5" width="19" height="14" rx="1.5" /><circle cx="8.5" cy="11" r="2.5" /><path d="M4.5 16.5c.8-1.8 2.3-2.5 4-2.5s3.2.7 4 2.5M14.5 9.5H19M14.5 12.5H19M14.5 15.5h3" /></>,
  alert: <><path d="M12 2.5c-3.9 0-7 3-7 6.8C5 14.5 12 21.5 12 21.5s7-7 7-12.2c0-3.8-3.1-6.8-7-6.8z" /><path d="M12 6v4.5M12 13v.3" /></>,
  trash: <path d="M4 6h16M9 6V3.5h6V6M6 6l1 14.5h10L18 6M10 9.5v7.5M14 9.5v7.5" />,
  book: <path d="M12 6c-2-1.5-5-2-8.5-1.5V19c3.5-.5 6.5 0 8.5 1.5 2-1.5 5-2 8.5-1.5V4.5C17 4 14 4.5 12 6zM12 6v14.5" />,
  job: <><rect x="2.5" y="7.5" width="19" height="12.5" rx="1.5" /><path d="M8.5 7.5V5h7v2.5M2.5 12.5h19M11 12.5v2h2v-2" /></>,
} as const

export type IconName = keyof typeof PATHS

interface IconProps extends SVGProps<SVGSVGElement> {
  name: IconName
  size?: number
}

export function Icon({ name, size = 24, ...rest }: IconProps) {
  return (
    <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth={2}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false" {...rest}>
      {PATHS[name]}
    </svg>
  )
}
