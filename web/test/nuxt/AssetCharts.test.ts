import { mountSuspended } from '@nuxt/test-utils/runtime'
import { describe, expect, it } from 'vitest'
import AssetProjectionChart from '~/components/AssetProjectionChart.vue'
import AssetValueChart from '~/components/AssetValueChart.vue'
import { appleProjection, appleValueHistory, noProjection } from '../fixtures'

describe('AssetValueChart', () => {
  it('draws the chart with its legend and table', async () => {
    const wrapper = await mountSuspended(AssetValueChart, {
      props: { history: appleValueHistory, range: 'max' },
    })
    expect(wrapper.find('.viz-root ul').text()).toContain('Invested')
    expect(wrapper.find('tbody tr').text()).toContain('€500.00')
  })

  it('asks for another period', async () => {
    const wrapper = await mountSuspended(AssetValueChart, {
      props: { history: appleValueHistory, range: 'max' },
    })
    await wrapper.findAll('button').find(button => button.text() === '1Y')!.trigger('click')
    expect(wrapper.emitted('update:range')).toEqual([['1y']])
  })

  it('says so when there is no history, or it failed to load', async () => {
    const empty = await mountSuspended(AssetValueChart, {
      props: { history: { range: 'max', weekly: false, points: [] }, range: 'max' },
    })
    expect(empty.text()).toContain('There isn\'t enough price history')
    const failed = await mountSuspended(AssetValueChart, {
      props: { error: new Error('offline'), range: 'max' },
    })
    expect(failed.text()).toContain('offline')
  })
})

describe('AssetProjectionChart', () => {
  it('draws the scenarios, saying what they come from and that they are capped', async () => {
    const wrapper = await mountSuspended(AssetProjectionChart, {
      props: { projection: appleProjection, years: 1, monthly: 0 },
    })
    const caption = wrapper.find('[data-testid="caption"]').text()
    expect(caption).toContain('+15.00% a year')
    expect(caption).toContain('The history shows +40.00% a year')
    const rows = wrapper.findAll('tbody tr')
    expect(rows).toHaveLength(2)
    expect(rows[1]!.text()).toContain('€650.00')
  })

  it('asks for another horizon', async () => {
    const wrapper = await mountSuspended(AssetProjectionChart, {
      props: { projection: appleProjection, years: 1, monthly: 0 },
    })
    await wrapper.findAll('button').find(button => button.text() === '20 years')!.trigger('click')
    expect(wrapper.emitted('update:years')).toEqual([[20]])
  })

  it('takes the monthly contribution as it is typed', async () => {
    const wrapper = await mountSuspended(AssetProjectionChart, {
      props: { projection: appleProjection, years: 1, monthly: null },
    })
    const field = wrapper.find('input[type="number"]')
    await field.setValue('250')
    await field.setValue('-5')
    await field.setValue('')
    expect(wrapper.emitted('update:monthly')).toEqual([[250], [0], [null]])
  })

  it.each([
    ['unlisted', 'no market data'],
    ['short_history', 'at least a year'],
    ['not_held', 'assets you hold'],
  ] as const)('explains why there are none: %s', async (reason, message) => {
    const wrapper = await mountSuspended(AssetProjectionChart, {
      props: { projection: { ...noProjection, reason }, years: 10, monthly: 0 },
    })
    expect(wrapper.find('[data-testid="reason"]').text()).toContain(message)
    expect(wrapper.find('table').exists()).toBe(false)
  })
})
