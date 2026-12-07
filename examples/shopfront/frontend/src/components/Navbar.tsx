import { Link } from 'react-router-dom'
import { useCart } from '../hooks/useCart'

export default function Navbar() {
  const { items } = useCart()
  return (
    <nav className="navbar">
      <Link to="/">Shop</Link>
      <Link to="/cart">Cart ({items.length})</Link>
    </nav>
  )
}
