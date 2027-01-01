import { readonly, ref } from 'vue'

export interface Toast {
  id: number
  text: string
}
const SHOWN_MS = 6_000

// Shared by the whole app: any page can say that something worked, and ToastHost shows it.
const toasts = ref<Toast[]>([])
let lastId = 0

export function useToast() {
  const dismiss = (id: number) => {
    toasts.value = toasts.value.filter((toast) => toast.id !== id)
  }
  return {
    toasts: readonly(toasts),
    dismiss,
    say(text: string) {
      const id = ++lastId
      toasts.value = [...toasts.value.slice(-2), { id, text }]
      setTimeout(() => dismiss(id), SHOWN_MS)
    },
  }
}
