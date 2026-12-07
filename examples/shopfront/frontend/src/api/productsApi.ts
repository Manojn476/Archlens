import { client } from './client'

export interface Product { id: number; name: string; price: number }

export async function listProducts(): Promise<Product[]> {
  const res = await client.get('/products')
  return res.data
}
