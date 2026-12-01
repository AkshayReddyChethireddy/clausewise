import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { ContractView, Highlight } from './App'
import { formatTerm } from './api'
import type { Contract } from './api'

const contract: Contract = {
  id: 'abc',
  filename: 'vendor.txt',
  analysis: {
    title: 'MASTER SERVICES AGREEMENT',
    clauses: [
      { id: 'C1', number: '2', heading: 'COMPENSATION', text: 'Payment is due within sixty (60) days of receipt.', types: ['payment'] },
      { id: 'C2', number: '6', heading: 'LIABILITY', text: 'Client shall be liable for all damages, without limitation.', types: ['liability'] },
    ],
    terms: {
      payment_net_days: {
        name: 'payment_net_days',
        value: 60,
        evidence: { clause_id: 'C1', quote: 'Payment is due within sixty (60) days of receipt.' },
      },
      liability_cap: {
        name: 'liability_cap',
        value: { kind: 'uncapped' },
        evidence: { clause_id: 'C2', quote: 'Client shall be liable for all damages, without limitation.' },
      },
    },
    risks: [
      {
        rule: 'UNCAPPED_LIABILITY',
        severity: 'high',
        title: 'Uncapped liability',
        explanation: 'A party has unlimited liability.',
        evidence: { clause_id: 'C2', quote: 'Client shall be liable for all damages, without limitation.' },
      },
    ],
  },
}

describe('formatTerm', () => {
  it('formats the main term types', () => {
    expect(formatTerm('payment_net_days', 30)).toBe('Net 30')
    expect(formatTerm('initial_term_months', 36)).toBe('3 years')
    expect(formatTerm('initial_term_months', 12)).toBe('1 year')
    expect(formatTerm('initial_term_months', 9)).toBe('9 months')
    expect(formatTerm('liability_cap', { kind: 'amount', amount: 150000 })).toBe('$150,000')
    expect(formatTerm('liability_cap', { kind: 'fees', multiple: 2, months: 12 })).toBe('2× fees (12 mo)')
    expect(formatTerm('auto_renewal', false)).toBe('No')
    expect(formatTerm('governing_law', null)).toBe('Not found')
  })
})

describe('Highlight', () => {
  it('marks the quoted span', () => {
    const { container } = render(<Highlight text="Alpha beta gamma." quote="beta" />)
    expect(container.querySelector('mark')?.textContent).toBe('beta')
  })

  it('renders plain text when the quote is absent', () => {
    const { container } = render(<Highlight text="Alpha beta gamma." quote="delta" />)
    expect(container.querySelector('mark')).toBeNull()
  })
})

describe('ContractView', () => {
  it('shows terms and risks, and jumps to the source clause', () => {
    Element.prototype.scrollIntoView = vi.fn()
    const { container } = render(<ContractView contract={contract} />)

    expect(screen.getByText('Net 60')).toBeTruthy()
    expect(screen.getByText('Uncapped')).toBeTruthy()
    expect(screen.getByText('Uncapped liability')).toBeTruthy()
    expect(screen.getByText('Governing law').nextSibling?.textContent).toBe('Not found')

    fireEvent.click(screen.getByText('Net 60'))
    expect(container.querySelector('mark')?.textContent).toBe('Payment is due within sixty (60) days of receipt.')
    expect(Element.prototype.scrollIntoView).toHaveBeenCalled()
  })
})
