import { useEffect, useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { MAIN_MENU } from '../../data/site'
import { useAssistant } from '../assistant/AssistantContext'
import { Icon } from '../ui/Icon'
import { Logo } from '../ui/Logo'

export function Header() {
  const [menuOpen, setMenuOpen] = useState(false)
  const { open } = useAssistant()
  const { pathname } = useLocation()

  useEffect(() => {
    setMenuOpen(false)
  }, [pathname])

  return (
    <header className="header">
      <div className="container header__inner">
        <Logo />
        <nav className={`nav${menuOpen ? ' nav--open' : ''}`} id="main-nav" aria-label="Menu principal">
          <ul>
            {MAIN_MENU.map((item) => (
              <li key={item.to}><NavLink to={item.to}>{item.label}</NavLink></li>
            ))}
          </ul>
        </nav>
        <div className="tools">
          <button type="button" className="tool" aria-label="Poser une question à l'assistant" onClick={open}><Icon name="search" size={20} /></button>
          <button type="button" className="tool burger" aria-label={menuOpen ? 'Fermer le menu' : 'Ouvrir le menu'}
            aria-expanded={menuOpen} aria-controls="main-nav" onClick={() => setMenuOpen((v) => !v)}>
            <Icon name={menuOpen ? 'close' : 'menu'} size={20} />
          </button>
        </div>
      </div>
    </header>
  )
}
