// @vitest-environment jsdom

import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import App from './App'

describe('ExportSarthi workspace', () => {
  it('renders the readiness spine and six connected module destinations', () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    render(
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>,
    )

    expect(screen.getByRole('heading', { name: /exportSarthi/i })).toBeTruthy()
    expect(screen.getByText(/is this shipment ready to file/i)).toBeTruthy()
    expect(screen.getByRole('textbox', { name: 'Buyer name' })).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Create shipment' })).toBeTruthy()

    for (const name of [
      'Vachan',
      'Amendments',
      'Feasibility',
      'Tithi',
      'Exposure',
      'Impact Graph',
    ]) {
      expect(screen.getByText(name, { selector: 'span' })).toBeTruthy()
    }
  })
})
