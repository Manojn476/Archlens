import { useEffect, useState } from 'react'
import ProductCard from '../components/ProductCard'
import { listProducts, Product } from '../api/productsApi'
import { useCart } from '../hooks/useCart'

export default function ProductsPage() {
  const [products, setProducts] = useState<Product[]>([])
  const { add } = useCart()
  useEffect(() => { listProducts().then(setProducts) }, [])
  return (
    <main className="grid">
      {products.map(p => <ProductCard key={p.id} product={p} onAdd={() => add(p)} />)}
    </main>
  )
}
