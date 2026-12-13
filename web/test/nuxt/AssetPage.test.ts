import { mountSuspended, registerEndpoint } from '@nuxt/test-utils/runtime'
import { describe, expect, it, vi } from 'vitest'
import AssetPage from '~/pages/investments/assets/[symbol].vue'
import { appleBuy, appleHolding, appleProjection, appleValueHistory, noProjection, santanderSell } from '../fixtures'

registerEndpoint('/api/investments', () => ({ holdings: [appleHolding] }))
registerEndpoint('/api/investments/orders', (event) => {
  const symbol = new URL(String(event.req.url), 'http://localhost').searchParams.get('symbol')
  return [appleBuy, santanderSell].filter(order => order.symbol === symbol)
})

registerEndpoint('/api/investments/assets/AAPL/history', () => appleValueHistory)
registerEndpoint('/api/investments/assets/AAPL/projection', () => appleProjection)
registerEndpoint('/api/investments/assets/SAN.MC/history', () => appleValueHistory)
registerEndpoint('/api/investments/assets/SAN.MC/projection', () => ({ ...noProjection, reason: 'not_held' }))

describe('Asset details page', () => {
  it('shows the figures and orders of the asset', async () => {
    const wrapper = await mountSuspended(AssetPage, { route: '/investments/assets/AAPL' })
    expect(wrapper.find('[data-testid="name"]').text()).toBe('Apple Inc.')
    expect(wrapper.find('[data-testid="symbol"]').text()).toBe('AAPL · NASDAQ')
    expect(wrapper.find('[data-testid="value"]').text()).toBe('€500.00')
    expect(wrapper.find('[data-testid="pnl"]').text()).toContain('+€40.00')
    // The charts load after the rest.
    await vi.waitFor(() => expect(wrapper.findAll('[data-testid="caption"]')).toHaveLength(1))
    expect(wrapper.text()).toContain('Investment value')
  })

  it('keeps the orders of an asset that is sold out, without figures', async () => {
    const wrapper = await mountSuspended(AssetPage, { route: '/investments/assets/SAN.MC' })
    expect(wrapper.find('[data-testid="name"]').text()).toBe('Banco Santander')
    expect(wrapper.text()).toContain('You don\'t hold this asset any more.')
    expect(wrapper.find('[data-testid="value"]').exists()).toBe(false)
    await vi.waitFor(() => expect(wrapper.find('[data-testid="reason"]').exists()).toBe(true))
  })
})
