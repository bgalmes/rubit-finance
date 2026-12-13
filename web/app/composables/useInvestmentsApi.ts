import type {
  AssetMatch,
  AssetQuote,
  FxRate,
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
  }
}
