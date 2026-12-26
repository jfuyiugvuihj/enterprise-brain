import { onMounted, shallowRef } from 'vue'
import { http } from '../lib/http'

export function useExpenseReviewAccess() {
  const canReview = shallowRef(false)
  const failed = shallowRef(false)
  const loading = shallowRef(true)
  async function checkAccess() {
    loading.value = true
    try {
      const { data } = await http.get('/expense-workflows/access')
      if (typeof data?.can_review !== 'boolean') throw new Error()
      canReview.value = data.can_review
      failed.value = false
    } catch {
      canReview.value = false
      failed.value = true
    } finally {
      loading.value = false
    }
  }
  onMounted(checkAccess)
  return { canReview, failed, loading, checkAccess }
}
