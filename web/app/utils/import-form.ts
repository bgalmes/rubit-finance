// The choices made on the import preview: a listing and an action per product.
import type { ImportAction, ImportChoiceInput, ImportPreview, ImportProduct } from '../types/api'

export interface ImportChoice {
  /** `undefined`: import without market data. */
  symbol: string | undefined
  action: ImportAction
}

export type ImportChoices = Record<string, ImportChoice>

export function initialChoices(preview: ImportPreview): ImportChoices {
  return Object.fromEntries(preview.products.map(product => [
    product.key,
    { symbol: product.symbol ?? undefined, action: 'import' },
  ]))
}

/** Orders entered by hand for the asset the product would be imported into. */
export function manualOrders(preview: ImportPreview, choice: ImportChoice): number {
  return (choice.symbol && preview.manual_orders[choice.symbol]) || 0
}

/** Whether there's anything to do for the product: orders to add or to replace. */
export function hasWork(product: ImportProduct, manual: number): boolean {
  return product.new_orders > 0 || manual > 0
}

/** `replace` only means something when there are hand-entered orders. */
export function effectiveAction(choice: ImportChoice, manual: number): ImportAction {
  return choice.action === 'replace' && manual === 0 ? 'import' : choice.action
}

function selected(preview: ImportPreview, choices: ImportChoices) {
  return preview.products.flatMap((product) => {
    const choice = choices[product.key]
    if (!choice) return []
    const manual = manualOrders(preview, choice)
    const action = effectiveAction(choice, manual)
    // Keeping both adds only new orders; replacing also deletes, even with none to add.
    const changes = action === 'replace' || (action === 'import' && product.new_orders > 0)
    return changes ? [{ product, choice, action }] : []
  })
}

export function choicesPayload(preview: ImportPreview, choices: ImportChoices): ImportChoiceInput[] {
  return selected(preview, choices).map(({ product, choice, action }) => ({
    key: product.key,
    action,
    symbol: choice.symbol ?? null,
  }))
}

/** How many orders the current choices would add. */
export function ordersToImport(preview: ImportPreview, choices: ImportChoices): number {
  return selected(preview, choices).reduce((total, { product }) => total + product.new_orders, 0)
}
