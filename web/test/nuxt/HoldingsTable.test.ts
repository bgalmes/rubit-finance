import { mountSuspended } from '@nuxt/test-utils/runtime'
import type { VueWrapper } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import HoldingsTable from '~/components/HoldingsTable.vue'
import { appleHolding, santanderHolding, unpricedHolding } from '../fixtures'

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
    expect(rows[1]!.slice(1, 6)).toEqual(['2.5', '$250.00', '€500.00', '-€12.50-2.44%', '33.33%'])
    expect(rows[2]!.slice(1, 6)).toEqual(['1', '—', '—', '——', '—'])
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

  it('colours gains and losses', async () => {
    const wrapper = await mountSuspended(HoldingsTable, {
      props: { holdings: [appleHolding, santanderHolding] },
    })
    const changes = wrapper.findAll('[data-cell="change"]')
    expect(changes[0]!.classes()).toContain('text-success')
    expect(changes[1]!.classes()).toContain('text-error')
  })

  it('emits edit and remove', async () => {
    const wrapper = await mountSuspended(HoldingsTable, {
      props: { holdings: [appleHolding] },
    })
    await wrapper.find('button[aria-label="Edit"]').trigger('click')
    await wrapper.find('button[aria-label="Delete"]').trigger('click')
    expect(wrapper.emitted('edit')).toEqual([[appleHolding]])
    expect(wrapper.emitted('remove')).toEqual([[appleHolding]])
  })
})
