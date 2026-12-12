import type {
  AssetMatch,
  Holding,
  HoldingInput,
  HoldingUpdateInput,
  Portfolio,
} from '~/types/api'

const BASE = '/api/investments'

export function useInvestmentsApi() {
  return {
    portfolio: () => $fetch<Portfolio>(BASE),
    search: (q: string) => $fetch<AssetMatch[]>(`${BASE}/search`, { query: { q } }),
    create: (body: HoldingInput) =>
      $fetch<Holding>(`${BASE}/holdings`, { method: 'POST', body }),
    update: (id: number, body: HoldingUpdateInput) =>
      $fetch<Holding>(`${BASE}/holdings/${id}`, { method: 'PUT', body }),
    remove: (id: number) => $fetch(`${BASE}/holdings/${id}`, { method: 'DELETE' }),
  }
}
