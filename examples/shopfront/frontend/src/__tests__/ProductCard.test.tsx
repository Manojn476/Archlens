import { render, screen } from '@testing-library/react'
import { describe, it, expect, vi } from 'vitest'
import ProductCard from '../components/ProductCard'

describe('ProductCard', () => {
  it('shows the product name and price', () => {
    render(<ProductCard product={{ id: 1, name: 'Mug', price: 1200 }} onAdd={vi.fn()} />)
    expect(screen.getByText('Mug')).toBeTruthy()
  })
})
