import CartItem from '../components/CartItem'
import { useCart } from '../hooks/useCart'
import { placeOrder } from '../api/ordersApi'
import { formatPrice } from '../utils/format'

export default function CartPage() {
  const { items, total, clear } = useCart()
  const checkout = async () => { await placeOrder(items); clear() }
  return (
    <section>
      {items.map(i => <CartItem key={i.id} item={i} />)}
      <p>Total: {formatPrice(total)}</p>
      <button onClick={checkout}>Checkout</button>
    </section>
  )
}
