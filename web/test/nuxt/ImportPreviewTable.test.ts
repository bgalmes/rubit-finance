import { mountSuspended } from '@nuxt/test-utils/runtime'
import { describe, expect, it } from 'vitest'
import ImportPreviewTable from '~/components/ImportPreviewTable.vue'
import { initialChoices } from '~/utils/import-form'
import { importPreview } from '../fixtures'

async function mount() {
  return mountSuspended(ImportPreviewTable, {
    props: {
      preview: importPreview,
      choices: initialChoices(importPreview),
      search: async () => [],
    },
  })
}

describe('ImportPreviewTable', () => {
  it('shows each product with its listing and notes', async () => {
    const rows = (await mount()).findAll('tbody tr')
    expect(rows.map(row => row.find('[data-cell="name"]').text())).toEqual(['SAP', 'Ghost', 'Apple'])
    const [sap, ghost, apple] = rows
    expect(sap!.text()).toContain('2 new')
    expect(sap!.text()).toContain('SAP SE')
    expect(sap!.find('[data-cell="listing"]').text()).toBe('SAP.DE · XETRA · €150.00')
    expect(ghost!.find('[data-cell="listing"]').exists()).toBe(false)
    expect(sap!.find('[data-cell="mismatch"]').text()).toContain('+25.00%')
    expect(sap!.find('[data-cell="manual"]').text()).toContain('1 order')
    expect(sap!.text()).toContain('Keep both')
    expect(ghost!.text()).toContain('No market data (last order price)')
    expect(apple!.find('[data-cell="asset"]').text()).toBe('AAPL')
    expect(apple!.text()).toContain('3 already imported')
    expect(apple!.find('button[aria-label="Action for Apple"]').exists()).toBe(false)
  })
})
