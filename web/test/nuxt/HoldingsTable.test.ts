import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import type { VueWrapper } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import HoldingsTable from '~/components/HoldingsTable.vue'
import { appleHolding, santanderHolding, unpricedHolding } from '../fixtures'

const { navigate } = vi.hoisted(() => ({ navigate: vi.fn() }))
mockNuxtImport('navigateTo', () => navigate)

const rowsOf = (wrapper: VueWrapper): string[][] =>
  wrapper.findAll('tbody tr').map(tr => tr.findAll('td').map(td => td.text()))

describe('HoldingsTable', () => {
  it('sorts by value, largest first, with unpriced holdings last', async () => {
    const wrapper = await mountSuspended(HoldingsTable, {
      props: { holdings: [unpricedHolding, appleHolding, santanderHolding] },
    })
    const rows = rowsOf(wrapper)
    expect(rows.map(cells => cells[0])).toEqual([
      expect.stringContaining('Banco Santander'),
      expect.stringContaining('Apple Inc.'),
      expect.stringContaining('Gone Co'),
    ])
    expect(rows[1]!.slice(1, 9)).toEqual([
      '2.5',
      '$250.00',
      '$215.00',
      '€460.00',
      '€500.00',
      '-€12.50-2.44%',
      '+€40.00+8.70%',
      '33.33%',
    ])
    expect(rows[2]!.slice(1, 9)).toEqual(['1', '—', '£2.00', '€2.50', '—', '——', '——', '—'])
  })

  it('shows the asset details and badges', async () => {
    const wrapper = await mountSuspended(HoldingsTable, {
      props: { holdings: [santanderHolding] },
    })
    const cell = wrapper.find('tbody td')
    expect(cell.find('[data-cell="symbol"]').text()).toBe('SAN.MC · Madrid')
    expect(cell.text()).toContain('Stock')
    expect(cell.text()).toContain('Last known')
  })

  it('offers to set the symbol of an asset without market data', async () => {
    const unlisted = { ...santanderHolding, stale: false, unlisted: true }
    const wrapper = await mountSuspended(HoldingsTable, {
      props: { holdings: [unlisted, appleHolding] },
    })
    expect(wrapper.text()).toContain('No market data')
    const buttons = wrapper.findAll('button').filter(b => b.text() === 'Set symbol')
    expect(buttons).toHaveLength(1)
    await buttons[0]!.trigger('click')
    expect(wrapper.emitted('setSymbol')).toEqual([[unlisted]])
  })

  it('colours gains and losses', async () => {
    const wrapper = await mountSuspended(HoldingsTable, {
      props: { holdings: [appleHolding, santanderHolding] },
    })
    const changes = wrapper.findAll('[data-cell="change"]')
    expect(changes[0]!.classes()).toContain('text-success')
    expect(changes[1]!.classes()).toContain('text-error')
    const gains = wrapper.findAll('[data-cell="pnl"]')
    expect(gains[0]!.classes()).toContain('text-error')
    expect(gains[1]!.classes()).toContain('text-success')
  })

  it('emits sell and links to the asset orders', async () => {
    const wrapper = await mountSuspended(HoldingsTable, {
      props: { holdings: [appleHolding] },
    })
    const sell = wrapper.findAll('button').find(button => button.text() === 'Sell')
    await sell!.trigger('click')
    expect(wrapper.emitted('sell')).toEqual([[appleHolding]])
    const link = wrapper.find('a[aria-label="Orders of Apple Inc."]')
    expect(link.attributes('href')).toBe('/investments/orders?symbol=AAPL')
  })
})

describe('HoldingsTable rows', () => {
  it('opens the asset details on a row click, but not on the row buttons', async () => {
    navigate.mockClear()
    const wrapper = await mountSuspended(HoldingsTable, {
      props: { holdings: [appleHolding] },
    })
    await wrapper.find('tbody tr').findAll('button').find(b => b.text() === 'Sell')!.trigger('click')
    expect(navigate).not.toHaveBeenCalled()
    await wrapper.find('tbody tr td:nth-child(2)').trigger('click')
    expect(navigate).toHaveBeenCalledWith('/investments/assets/AAPL')
  })

  it('links the asset name to its details, for keyboard users', async () => {
    const wrapper = await mountSuspended(HoldingsTable, {
      props: { holdings: [appleHolding] },
    })
    expect(wrapper.find('[data-cell="name"] a').attributes('href')).toBe('/investments/assets/AAPL')
  })
})
