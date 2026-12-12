// @vitest-environment jsdom

import { render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import App from './App'

afterEach(() => {
  vi.unstubAllGlobals()
})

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

  it('displays database and private-storage health independently', async () => {
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      const body = url.includes('/health')
        ? {
            status: 'degraded',
            service: 'exportsarthi',
            version: '0.1.9',
            database: 'connected',
            storage: 'not_configured',
          }
        : { items: [] }
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      })
    }))
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })

    render(
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>,
    )

    await waitFor(() => {
      expect(screen.getByText('Database: connected')).toBeTruthy()
      expect(screen.getByText('Storage: not_configured')).toBeTruthy()
    })
  })
})
