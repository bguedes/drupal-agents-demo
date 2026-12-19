import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import type { Teaser } from '../../api/types'

const SLIDE_DELAY_MS = 6000
const SCENES = [
  // Fleuve et pont
  <><defs><linearGradient id="hero-sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#1b3f8f" /><stop offset=".6" stopColor="#5fa3c4" /><stop offset="1" stopColor="#d7eef4" /></linearGradient></defs>
    <rect width="1600" height="620" fill="url(#hero-sky)" /><circle cx="1250" cy="170" r="60" fill="#fff" opacity=".85" />
    <path d="M0 400 L120 380 L160 300 L200 380 L360 370 L380 260 L400 250 L420 260 L440 370 L620 360 L660 330 L700 360 L900 350 L930 230 L960 190 L990 230 L1020 350 L1200 360 L1260 320 L1320 360 L1600 350 V620 H0Z" fill="#2c4a7a" opacity=".55" />
    <path d="M0 450 H1600 V620 H0Z" fill="#87becb" /><path d="M600 450 Q700 380 800 450 Q900 380 1000 450 Q1100 380 1200 450" fill="none" stroke="#e7e2d5" strokeWidth="18" /><path d="M560 430 H1240" stroke="#e7e2d5" strokeWidth="14" /></>,
  // Nuit d'hiver
  <><rect width="1600" height="620" fill="#0b1a5c" /><g fill="#00c1e0" opacity=".9"><circle cx="200" cy="120" r="4" /><circle cx="420" cy="80" r="3" /><circle cx="760" cy="140" r="5" /><circle cx="1080" cy="60" r="3" /><circle cx="1380" cy="130" r="4" /></g>
    <path d="M0 520 L200 360 L400 520Z M300 520 L520 300 L740 520Z M640 520 L880 330 L1120 520Z M1000 520 L1240 280 L1480 520Z M1350 520 L1500 400 L1650 520Z" fill="#1e3d7a" /><rect y="520" width="1600" height="100" fill="#efefef" /></>,
  // Rue et piste cyclable
  <><rect width="1600" height="620" fill="#5fa3c4" /><rect y="380" width="1600" height="240" fill="#4b5563" /><rect y="470" width="1600" height="60" fill="#00c1e0" />
    <path d="M0 500 H1600" stroke="#fff" strokeWidth="6" strokeDasharray="40 30" /><g fill="none" stroke="#030c36" strokeWidth="6"><circle cx="520" cy="500" r="28" /><circle cx="620" cy="500" r="28" /><path d="M520 500 L570 450 L620 500 M570 450 L560 430" /></g></>,
]

function useReducedMotion(): boolean {
  return typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
}

export function Hero({ items }: { items: readonly Teaser[] }) {
  const [current, setCurrent] = useState(0)
  const [paused, setPaused] = useState(false)
  const reduced = useReducedMotion()

  useEffect(() => {
    if (reduced || paused || items.length < 2) return
    const timer = window.setInterval(() => setCurrent((c) => (c + 1) % items.length), SLIDE_DELAY_MS)
    return () => window.clearInterval(timer)
  }, [items.length, paused, reduced])

  if (items.length === 0) return <section className="hero hero--empty" aria-hidden="true" />

  return (
    <section className="hero" aria-roledescription="carrousel" aria-label="À la une"
      onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)} onBlur={() => setPaused(false)}>
      {items.map((item, i) => (
        <div key={item.nid} className={`hero__slide${i === current ? ' is-active' : ''}`} aria-hidden={i !== current}
          aria-roledescription="diapositive" aria-label={`${i + 1} sur ${items.length}`}>
          <svg className="hero__bg" viewBox="0 0 1600 620" preserveAspectRatio="xMidYMid slice" aria-hidden="true">{SCENES[i % SCENES.length]}</svg>
          <div className="hero__caption"><div className="container">
            <span className="hero__tag">{item.category}</span>
            <p className="hero__title">{item.title}</p>
            {item.excerpt && <p className="hero__text">{item.excerpt}</p>}
            <Link className="btn btn--cyan" to={item.alias} tabIndex={i === current ? 0 : -1}>Lire l'article</Link>
          </div></div>
        </div>
      ))}
      {items.length > 1 && (
        <div className="hero__dots">
          {items.map((item, i) => (
            <button key={item.nid} type="button" className={i === current ? 'is-active' : ''}
              aria-label={`Afficher : ${item.title}`} aria-pressed={i === current} onClick={() => setCurrent(i)} />
          ))}
        </div>
      )}
      <svg className="hero__wave" viewBox="0 0 1600 90" preserveAspectRatio="none" aria-hidden="true"><path d="M0 60 C300 0 600 100 900 50 S1400 20 1600 60 V90 H0Z" fill="#fff" /></svg>
    </section>
  )
}
