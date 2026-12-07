import { client } from './client'

export async function placeOrder(items: { id: number; qty: number }[]) {
  const res = await client.post('/orders', { items: items.map(i => ({ product_id: i.id, qty: i.qty })) })
  return res.data
}
