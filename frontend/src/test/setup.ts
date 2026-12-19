import '@testing-library/jest-dom/vitest'
import { afterEach } from 'vitest'
import { cleanup, configure } from '@testing-library/react'

// Les pages complètes (accueil : 6 sections chargées en parallèle) peuvent dépasser le délai par défaut de 1 s
// sur une machine chargée : on laisse 3 s aux findBy / waitFor.
configure({ asyncUtilTimeout: 3000 })

afterEach(() => cleanup())

// jsdom n'implémente pas le défilement. Chrome récent renvoie une promesse : on fait de même,
// pour détecter un effet React qui la renverrait par erreur (« destroy is not a function »).
window.scrollTo = (() => Promise.resolve()) as unknown as typeof window.scrollTo
Element.prototype.scrollTo = (() => Promise.resolve()) as unknown as typeof Element.prototype.scrollTo
