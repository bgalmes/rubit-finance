import { describe, expect, it } from 'vitest'
import {
  emptyOrderForm,
  orderFormToPayload,
  orderFormToUpdate,
  orderToForm,
  previewValue,
  today,
  validateOrderForm,
  type OrderFormState,
} from '../../app/utils/order-form'
import { appleBuy } from '../fixtures'

const NOW = '2026-12-13'

function form(changes: Partial<OrderFormState> = {}): OrderFormState {
  return {
    ...emptyOrderForm(),
    symbol: 'AAPL',
    date: '2026-03-01',
    shares: 2.5,
    price: 200,
    fx_rate: 1.25,
    ...changes,
  }
}

const errorsOf = (state: OrderFormState, editing = false) =>
  validateOrderForm(state, { editing, now: NOW }).map(e => `${e.name}:${e.message}`)

describe('today', () => {
  it('is the local date', () => {
    expect(today(new Date(2026, 0, 5, 23, 30))).toBe('2026-01-05')
  })
})

describe('emptyOrderForm', () => {
  it('starts today, in shares', () => {
    expect(emptyOrderForm('sell', 'AAPL')).toMatchObject({
      symbol: 'AAPL',
      side: 'sell',
      date: today(),
    })
  })
})

describe('validateOrderForm', () => {
  it('accepts valid forms', () => {
    expect(errorsOf(form())).toEqual([])
    expect(errorsOf(form({ shares: 0.000001, date: NOW }))).toEqual([])
  })

  it('requires an asset unless it is fixed', () => {
    expect(errorsOf(form({ symbol: undefined }))).toEqual(['symbol:validation.required'])
    expect(errorsOf(form({ symbol: undefined }), true)).toEqual([])
  })

  it('checks the date', () => {
    expect(errorsOf(form({ date: '' }))).toEqual(['date:validation.required'])
    expect(errorsOf(form({ date: '2026-12-14' }))).toEqual(['date:validation.notFuture'])
  })

  it('checks price and rate', () => {
    expect(errorsOf(form({ price: null, fx_rate: 0 }))).toEqual([
      'price:validation.required',
      'fx_rate:validation.positive',
    ])
    expect(errorsOf(form({ price: 0.000000001 }))).toEqual(['price:validation.priceDecimals'])
  })

  it('checks the shares', () => {
    expect(errorsOf(form({ shares: null }))).toEqual(['shares:validation.required'])
    expect(errorsOf(form({ shares: -1 }))).toEqual(['shares:validation.positive'])
    expect(errorsOf(form({ shares: 0.0000001 }))).toEqual(['shares:validation.shareDecimals'])
  })
})

describe('previewValue', () => {
  it('works out the value of shares', () => {
    expect(previewValue(form())).toBe(400)
    expect(previewValue(form({ fx_rate: null }))).toBeNull()
  })
})

describe('payloads', () => {
  it('sends shares', () => {
    expect(orderFormToPayload(form())).toEqual({
      symbol: 'AAPL',
      side: 'buy',
      date: '2026-03-01',
      price: '200',
      fx_rate: '1.25',
      shares: '2.5',
    })
  })

  it('builds the update', () => {
    expect(orderFormToUpdate(form({ side: 'sell' }))).toEqual({
      date: '2026-03-01',
      price: '200',
      fx_rate: '1.25',
      shares: '2.5',
    })
  })

  it('edits an order', () => {
    expect(orderToForm(appleBuy)).toEqual({
      symbol: 'AAPL',
      side: 'buy',
      date: '2026-01-10',
      shares: 2,
      price: 200,
      fx_rate: 1.25,
    })
  })
})
