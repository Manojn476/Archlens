import { formatPrice } from '../utils/format'

export default function CartItem({ item }: { item: { name: string; price: number; qty: number } }) {
  return <li className="cart-item">{item.qty} x {item.name} <span>{formatPrice(item.price * item.qty)}</span></li>
}
