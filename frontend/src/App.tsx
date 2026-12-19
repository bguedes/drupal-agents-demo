import { Route, Routes } from 'react-router-dom'
import { AssistantProvider } from './components/assistant/AssistantContext'
import { Layout } from './components/layout/Layout'
import { AgendaPage } from './pages/AgendaPage'
import { ContentPage } from './pages/ContentPage'
import { DemarchesPage } from './pages/DemarchesPage'
import { HomePage } from './pages/HomePage'
import { NewsListPage } from './pages/NewsListPage'

export function App() {
  return (
    <AssistantProvider>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<HomePage />} />
          <Route path="actualites" element={<NewsListPage />} />
          <Route path="demarches" element={<DemarchesPage />} />
          <Route path="agenda" element={<AgendaPage />} />
          {/* Tout autre chemin = alias d'un contenu Drupal (/actualites/..., /sport/piscine...) */}
          <Route path="*" element={<ContentPage />} />
        </Route>
      </Routes>
    </AssistantProvider>
  )
}
