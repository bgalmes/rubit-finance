import { mountSuspended } from '@nuxt/test-utils/runtime'
import { describe, expect, it } from 'vitest'
import OrdersTable from '~/components/OrdersTable.vue'
import { appleBuy, santanderSell } from '../fixtures'

describe('OrdersTable', () => {
  it('lists the orders as given', async () => {
    const wrapper = await mountSuspended(OrdersTable, {
      props: { orders: [santanderSell, appleBuy] },
    })
    const rows = wrapper.findAll('tbody tr').map(tr => tr.findAll('td').map(td => td.text()))
    expect(rows.map(cells => cells.slice(0, 7))).toEqual([
      ['15 Mar 2026', 'Sell', 'Banco SantanderSAN.MC', '10.5', '€6.00', '—', '€63.00'],
      ['10 Jan 2026', 'Buy', 'Apple Inc.AAPL', '2', '$200.00', '1.25', '€320.00'],
    ])
  })

  it('adds up fees and taxes', async () => {
    const wrapper = await mountSuspended(OrdersTable, {
      props: { orders: [santanderSell, { ...appleBuy, tax_eur: '0.1' }] },
    })
    const fees = wrapper.findAll('tbody tr').map(tr => tr.findAll('td')[7]!.text())
    expect(fees).toEqual(['—', '€1.10'])
  })

  it('shows an empty message', async () => {
    const wrapper = await mountSuspended(OrdersTable, { props: { orders: [] } })
    expect(wrapper.text()).toContain('No orders yet')
  })

  it('emits edit and remove', async () => {
    const wrapper = await mountSuspended(OrdersTable, { props: { orders: [appleBuy] } })
    await wrapper.find('button[aria-label="Edit"]').trigger('click')
    await wrapper.find('button[aria-label="Delete"]').trigger('click')
    expect(wrapper.emitted('edit')).toEqual([[appleBuy]])
    expect(wrapper.emitted('remove')).toEqual([[appleBuy]])
  })
})
