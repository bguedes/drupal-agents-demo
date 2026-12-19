import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { AssistantProvider } from '../components/assistant/AssistantContext'

export function renderWithProviders(ui: ReactElement, path = '/') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AssistantProvider>{ui}</AssistantProvider>
    </MemoryRouter>,
  )
}
