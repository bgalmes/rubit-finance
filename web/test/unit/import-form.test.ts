import { describe, expect, it } from 'vitest'
import {
  choicesPayload,
  effectiveAction,
  initialChoices,
  manualOrders,
  ordersToImport,
} from '../../app/utils/import-form'
import { importPreview } from '../fixtures'

describe('initialChoices', () => {
  it('imports each product with its proposed listing', () => {
    expect(initialChoices(importPreview)).toEqual({
      DE0007164600: { symbol: 'SAP.DE', action: 'import' },
      XS0000000001: { symbol: undefined, action: 'import' },
      US0378331005: { symbol: 'AAPL', action: 'import' },
    })
  })
})

describe('choicesPayload', () => {
  it('sends the products with something to do', () => {
    const choices = initialChoices(importPreview)
    // Apple is already imported and has no orders entered by hand.
    expect(choicesPayload(importPreview, choices)).toEqual([
      { key: 'DE0007164600', action: 'import', symbol: 'SAP.DE' },
      { key: 'XS0000000001', action: 'import', symbol: null },
    ])
    expect(ordersToImport(importPreview, choices)).toBe(3)
  })

  it('has nothing to send when only hand-entered orders are left to keep', () => {
    const preview = { ...importPreview, products: [{ ...importPreview.products[0]!, new_orders: 0 }] }
    const choices = initialChoices(preview)
    expect(choicesPayload(preview, choices)).toEqual([])
    choices.DE0007164600!.action = 'replace'
    expect(choicesPayload(preview, choices).map(c => c.action)).toEqual(['replace'])
  })

  it('leaves skipped products out', () => {
    const choices = initialChoices(importPreview)
    choices.DE0007164600!.action = 'skip'
    expect(choicesPayload(importPreview, choices).map(c => c.key)).toEqual(['XS0000000001'])
    expect(ordersToImport(importPreview, choices)).toBe(1)
  })
})

describe('hand-entered orders', () => {
  it('belong to the chosen listing', () => {
    expect(manualOrders(importPreview, { symbol: 'SAP.DE', action: 'import' })).toBe(1)
    expect(manualOrders(importPreview, { symbol: 'SAP.F', action: 'import' })).toBe(0)
  })

  it('are needed to replace', () => {
    expect(effectiveAction({ symbol: 'SAP.DE', action: 'replace' }, 1)).toBe('replace')
    expect(effectiveAction({ symbol: 'SAP.F', action: 'replace' }, 0)).toBe('import')
    expect(effectiveAction({ symbol: 'SAP.F', action: 'skip' }, 0)).toBe('skip')
  })
})
