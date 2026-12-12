import { describe, expect, it } from 'vitest'
import {
  emptyHoldingForm,
  holdingFormToPayload,
  holdingFormToUpdate,
  validateHoldingForm,
  type HoldingFormState,
} from '../../app/utils/holding-form'

function form(changes: Partial<HoldingFormState> = {}): HoldingFormState {
  return { ...emptyHoldingForm(), symbol: 'AAPL', shares: 2.5, ...changes }
}

const errorsOf = (state: HoldingFormState, editing = false) =>
  validateHoldingForm(state, editing).map(e => `${e.name}:${e.message}`)

describe('validateHoldingForm', () => {
  it('accepts valid forms', () => {
    expect(errorsOf(form())).toEqual([])
    expect(errorsOf(form({ shares: 0.000001 }))).toEqual([])
    expect(errorsOf(form({ shares: 1200 }))).toEqual([])
  })

  it('requires an asset when adding', () => {
    expect(errorsOf(form({ symbol: undefined }))).toEqual(['symbol:validation.required'])
    expect(errorsOf(form({ symbol: '' }))).toEqual(['symbol:validation.required'])
  })

  it('ignores the asset when editing', () => {
    expect(errorsOf(form({ symbol: undefined }), true)).toEqual([])
  })

  it('checks the shares', () => {
    expect(errorsOf(form({ shares: null }))).toEqual(['shares:validation.required'])
    expect(errorsOf(form({ shares: 0 }))).toEqual(['shares:validation.positive'])
    expect(errorsOf(form({ shares: -1 }))).toEqual(['shares:validation.positive'])
    expect(errorsOf(form({ shares: 1.1234567 }))).toEqual(['shares:validation.shareDecimals'])
    expect(errorsOf(form({ shares: 1e-7 }))).toEqual(['shares:validation.shareDecimals'])
  })

  it('reports every missing field', () => {
    expect(errorsOf(emptyHoldingForm())).toEqual([
      'symbol:validation.required',
      'shares:validation.required',
    ])
  })
})

describe('payloads', () => {
  it('sends the shares as a decimal string', () => {
    expect(holdingFormToPayload(form())).toEqual({ symbol: 'AAPL', shares: '2.5' })
    expect(holdingFormToUpdate(form({ shares: 10 }))).toEqual({ shares: '10' })
  })
})
