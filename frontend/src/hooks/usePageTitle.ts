import { useEffect } from 'react'
import { SITE_NAME } from '../data/site'

export function usePageTitle(title: string | null): void {
  useEffect(() => {
    document.title = title ? `${title} | Ville de ${SITE_NAME}` : `Ville de ${SITE_NAME}`
  }, [title])
}
