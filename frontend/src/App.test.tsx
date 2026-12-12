// @vitest-environment jsdom

import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import App from './App'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('ExportSarthi workspace', () => {
  it('introduces the product and opens the connected shipment workspace', async () => {
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    const user = userEvent.setup()
    render(
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>,
    )

    expect(screen.getByRole('heading', { name: /know what’s missing before the shipment is filed/i })).toBeTruthy()
    expect(screen.getByText(/illustrative interface only/i)).toBeTruthy()
    await user.click(screen.getByRole('button', { name: /open shipment workspace/i }))

    expect(screen.getByRole('heading', { name: /exportSarthi/i })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Is this shipment ready to file?' })).toBeTruthy()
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

    await user.click(screen.getByRole('button', { name: /exportsarthi home/i }))
    expect(screen.getByRole('heading', { name: /know what’s missing before the shipment is filed/i })).toBeTruthy()
  })

  it('displays database and private-storage health independently in the workspace', async () => {
    vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      const body = url.includes('/health')
        ? {
            status: 'degraded',
            service: 'exportsarthi',
            version: '0.2.0',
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

    await userEvent.setup().click(screen.getByRole('button', { name: /open shipment workspace/i }))
    await waitFor(() => {
      expect(screen.getByText('Database: connected')).toBeTruthy()
      expect(screen.getByText('Storage: not_configured')).toBeTruthy()
    })
  })
})
