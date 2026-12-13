import type {
  AssetMatch,
  AssetQuote,
  FxRate,
  ImportChoiceInput,
  ImportPreview,
  ImportResult,
  Order,
  OrderInput,
  OrderUpdateInput,
  Portfolio,
} from '~/types/api'

const BASE = '/api/investments'

export function useInvestmentsApi() {
  return {
    portfolio: () => $fetch<Portfolio>(BASE),
    search: (q: string) => $fetch<AssetMatch[]>(`${BASE}/search`, { query: { q } }),
    quote: (symbol: string) => $fetch<AssetQuote>(`${BASE}/quote`, { query: { symbol } }),
    fxRate: (currency: string, date: string) =>
      $fetch<FxRate>(`${BASE}/fx`, { query: { currency, date } }),
    orders: (symbol?: string) =>
      $fetch<Order[]>(`${BASE}/orders`, { query: symbol ? { symbol } : {} }),
    createOrder: (body: OrderInput) =>
      $fetch<Order>(`${BASE}/orders`, { method: 'POST', body }),
    updateOrder: (id: number, body: OrderUpdateInput) =>
      $fetch<Order>(`${BASE}/orders/${id}`, { method: 'PUT', body }),
    removeOrder: (id: number) => $fetch(`${BASE}/orders/${id}`, { method: 'DELETE' }),
    previewImport: (content: string) =>
      $fetch<ImportPreview>(`${BASE}/import/preview`, { method: 'POST', body: { content } }),
    runImport: (content: string, products: ImportChoiceInput[]) =>
      $fetch<ImportResult>(`${BASE}/import`, { method: 'POST', body: { content, products } }),
    setSymbol: (asset: string, symbol: string) =>
      $fetch<AssetMatch>(`${BASE}/assets/${encodeURIComponent(asset)}/symbol`, {
        method: 'PUT',
        body: { symbol },
      }),
  }
}
