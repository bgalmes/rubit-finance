// Holding form: state, client-side validation (mirrors the API rules) and payloads.
// Field names match the API so server-side 422 errors map onto the same fields.
import type { HoldingInput, HoldingUpdateInput } from '../types/api'

export const MAX_SHARE_DECIMALS = 6

export interface HoldingFormState {
  symbol: string | undefined
  shares: number | null
}

/** `message` is an i18n key under `validation.*`. */
export interface HoldingFormError {
  name: 'symbol' | 'shares'
  message: string
}

export function emptyHoldingForm(): HoldingFormState {
  return { symbol: undefined, shares: null }
}

function decimals(value: number): number {
  const [, fraction = ''] = String(value).split('.')
  // Exponent notation (1e-7) always has too many decimals for a share count.
  return String(value).includes('e') ? Infinity : fraction.length
}

/** `editing`: only the shares can change, so the asset isn't checked. */
export function validateHoldingForm(state: HoldingFormState, editing = false): HoldingFormError[] {
  const errors: HoldingFormError[] = []
  if (!editing && !state.symbol) errors.push({ name: 'symbol', message: 'validation.required' })
  if (state.shares === null) errors.push({ name: 'shares', message: 'validation.required' })
  else if (state.shares <= 0) errors.push({ name: 'shares', message: 'validation.positive' })
  else if (decimals(state.shares) > MAX_SHARE_DECIMALS) {
    errors.push({ name: 'shares', message: 'validation.shareDecimals' })
  }
  return errors
}

/** Build the create payload. Call only after `validateHoldingForm` returned no errors. */
export function holdingFormToPayload(state: HoldingFormState): HoldingInput {
  return { symbol: state.symbol ?? '', shares: String(state.shares ?? 0) }
}

export function holdingFormToUpdate(state: HoldingFormState): HoldingUpdateInput {
  return { shares: String(state.shares ?? 0) }
}
