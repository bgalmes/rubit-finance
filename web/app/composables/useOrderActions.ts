import type { Order } from '~/types/api'
import { orderFormToUpdate, type OrderFormState } from '~/utils/order-form'

/** Editing and deleting orders from an orders table. `refresh` reloads what the page shows. */
export function useOrderActions(refresh: () => Promise<unknown>) {
  const { t } = useI18n()
  const api = useInvestmentsApi()
  const modalOpen = ref(false)
  const editing = ref<Order | null>(null)
  const actionError = ref<string | null>(null)

  function openEdit(order: Order) {
    editing.value = order
    modalOpen.value = true
  }

  async function save(state: OrderFormState) {
    if (!editing.value) return
    await api.updateOrder(editing.value.id, orderFormToUpdate(state))
    await refresh()
  }

  async function remove(order: Order) {
    const message = t(`investments.orders.deleteConfirm.${order.side}`, {
      shares: formatShares(order.shares),
      name: order.name,
      date: formatDate(order.date),
    })
    if (!window.confirm(message)) return
    actionError.value = null
    try {
      await api.removeOrder(order.id)
      await refresh()
    }
    catch (err) {
      actionError.value = apiErrorStatus(err) === 409
        ? apiErrorMessage(err)
        : t('common.error', { message: apiErrorMessage(err) })
    }
  }

  return { modalOpen, editing, actionError, openEdit, save, remove }
}
