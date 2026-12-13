// Market order form: state, client-side validation (mirrors the API rules) and payloads.
// Field names match the API so server-side 422 errors map onto the same fields.
import type { Order, OrderInput, OrderSide, OrderUpdateInput } from '../types/api'

export const MAX_SHARE_DECIMALS = 6
export const MAX_PRICE_DECIMALS = 8

export interface OrderFormState {
  symbol: string | undefined
  side: OrderSide
  /** ISO `YYYY-MM-DD`. */
  date: string
  shares: number | null
  /** Per share, in the asset's currency. */
  price: number | null
  /** Units of the asset's currency per 1 EUR; 1 for EUR assets. */
  fx_rate: number | null
}

export type OrderField = 'symbol' | 'date' | 'shares' | 'price' | 'fx_rate'

/** `message` is an i18n key under `validation.*`. */
export interface OrderFormError {
  name: OrderField
  message: string
}

/** Today as ISO `YYYY-MM-DD`, in the user's time zone. */
export function today(now = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}

export function emptyOrderForm(side: OrderSide = 'buy', symbol?: string): OrderFormState {
  return {
    symbol,
    side,
    date: today(),
    shares: null,
    price: null,
    fx_rate: null,
  }
}

/** The form for editing `order`. */
export function orderToForm(order: Order): OrderFormState {
  return {
    symbol: order.symbol,
    side: order.side,
    date: order.date,
    shares: Number(order.shares),
    price: Number(order.price),
    fx_rate: Number(order.fx_rate),
  }
}

function decimals(value: number): number {
  const [, fraction = ''] = String(value).split('.')
  // Exponent notation (1e-7) always has too many decimals.
  return String(value).includes('e') ? Infinity : fraction.length
}

function checkPositive(
  errors: OrderFormError[],
  name: OrderField,
  value: number | null,
  maxDecimals: number,
  decimalsMessage: string,
) {
  if (value === null) errors.push({ name, message: 'validation.required' })
  else if (value <= 0) errors.push({ name, message: 'validation.positive' })
  else if (decimals(value) > maxDecimals) errors.push({ name, message: decimalsMessage })
}

/** `editing`: the asset can't change, so it isn't checked. */
export function validateOrderForm(
  state: OrderFormState,
  { editing = false, now = today() }: { editing?: boolean, now?: string } = {},
): OrderFormError[] {
  const errors: OrderFormError[] = []
  if (!editing && !state.symbol) errors.push({ name: 'symbol', message: 'validation.required' })
  if (!state.date) errors.push({ name: 'date', message: 'validation.required' })
  else if (state.date > now) errors.push({ name: 'date', message: 'validation.notFuture' })
  checkPositive(errors, 'price', state.price, MAX_PRICE_DECIMALS, 'validation.priceDecimals')
  checkPositive(errors, 'fx_rate', state.fx_rate, MAX_PRICE_DECIMALS, 'validation.priceDecimals')
  checkPositive(errors, 'shares', state.shares, MAX_SHARE_DECIMALS, 'validation.shareDecimals')
  return errors
}

/** The order's value in EUR, as a preview: shares · price / fx_rate. */
export function previewValue(state: OrderFormState): number | null {
  const { shares, price, fx_rate: rate } = state
  if (!shares || !price || !rate || shares <= 0 || price <= 0 || rate <= 0) return null
  return shares * price / rate
}

/** Build the update payload. Call only after `validateOrderForm` returned no errors. */
export function orderFormToUpdate(state: OrderFormState): OrderUpdateInput {
  return {
    date: state.date,
    price: String(state.price ?? 0),
    fx_rate: String(state.fx_rate ?? 0),
    shares: String(state.shares ?? 0),
  }
}

/** Build the create payload. Call only after `validateOrderForm` returned no errors. */
export function orderFormToPayload(state: OrderFormState): OrderInput {
  return { symbol: state.symbol ?? '', side: state.side, ...orderFormToUpdate(state) }
}
