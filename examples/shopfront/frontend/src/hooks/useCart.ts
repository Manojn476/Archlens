import { useState, useCallback } from 'react'
import type { Product } from '../api/productsApi'

export function useCart() {
  const [items, setItems] = useState<(Product & { qty: number })[]>([])
  const add = useCallback((p: Product) => setItems(prev => [...prev, { ...p, qty: 1 }]), [])
  const clear = useCallback(() => setItems([]), [])
  const total = items.reduce((s, i) => s + i.price * i.qty, 0)
  return { items, add, clear, total }
}
