import { useEffect } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import { AssistantPanel, ChatFab } from '../assistant/AssistantPanel'
import { FlashInfo } from './FlashInfo'
import { Footer } from './Footer'
import { Header } from './Header'

export function Layout() {
  const { pathname } = useLocation()
  useEffect(() => {
    window.scrollTo?.(0, 0)
  }, [pathname])

  return (
    <>
      <a className="skip-link" href="#contenu">Aller au contenu</a>
      <FlashInfo />
      <Header />
      <main id="contenu" tabIndex={-1}><Outlet /></main>
      <Footer />
      <ChatFab />
      <AssistantPanel />
    </>
  )
}
