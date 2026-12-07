import { Product } from '../api/productsApi'
import { formatPrice } from '../utils/format'

export default function ProductCard({ product, onAdd }: { product: Product; onAdd: () => void }) {
  return (
    <article className="card">
      <h3>{product.name}</h3>
      <p>{formatPrice(product.price)}</p>
      <button onClick={onAdd}>Add to cart</button>
    </article>
  )
}
