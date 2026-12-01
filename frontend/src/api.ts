export type Evidence = { clause_id: string; quote: string }
export type Term = { name: string; value: unknown; evidence: Evidence | null }
export type Clause = { id: string; number: string | null; heading: string; text: string; types: string[] }
export type Risk = {
  rule: string
  severity: 'high' | 'medium' | 'low'
  title: string
  explanation: string
  evidence: Evidence | null
}
export type Analysis = { title: string; clauses: Clause[]; terms: Record<string, Term>; risks: Risk[] }
export type Contract = { id: string; filename: string; analysis: Analysis }
export type ContractSummary = {
  id: string
  filename: string
  title: string
  parties: string[]
  risk_counts: { high: number; medium: number; low: number }
}
export type SearchHit = { contract_id: string | null; clause_id: string; heading: string; score: number; snippet: string }
export type Answer = { answer: string; citations: Evidence[]; mode: 'extractive' | 'llm'; grounded: boolean }

const BASE = import.meta.env.VITE_API_URL ?? ''

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, init)
  if (!res.ok) {
    let detail = res.statusText
    try {
      detail = (await res.json()).detail ?? detail
    } catch {
      /* non-JSON error body */
    }
    throw new Error(typeof detail === 'string' ? detail : 'Request failed')
  }
  return (res.status === 204 ? undefined : await res.json()) as T
}

const json = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const api = {
  list: () => request<ContractSummary[]>('/api/contracts'),
  get: (id: string) => request<Contract>(`/api/contracts/${id}`),
  upload: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<Contract>('/api/contracts', { method: 'POST', body: form })
  },
  remove: (id: string) => request<void>(`/api/contracts/${id}`, { method: 'DELETE' }),
  search: (id: string, query: string) => request<SearchHit[]>(`/api/contracts/${id}/search`, json({ query })),
  ask: (id: string, question: string) => request<Answer>(`/api/contracts/${id}/ask`, json({ question })),
}

const LABELS: Record<string, string> = {
  parties: 'Parties',
  effective_date: 'Effective date',
  governing_law: 'Governing law',
  initial_term_months: 'Initial term',
  auto_renewal: 'Auto-renewal',
  renewal_notice_days: 'Non-renewal notice',
  payment_net_days: 'Payment terms',
  convenience_notice_days: 'Exit for convenience',
  liability_cap: 'Liability cap',
}

export const TERM_ORDER = Object.keys(LABELS)
export const termLabel = (name: string) => LABELS[name] ?? name

export function formatTerm(name: string, value: unknown): string {
  if (value === null || value === undefined) return 'Not found'
  switch (name) {
    case 'parties':
      return (value as string[]).join(' · ')
    case 'initial_term_months': {
      const m = value as number
      return m % 12 === 0 ? `${m / 12} year${m === 12 ? '' : 's'}` : `${m} months`
    }
    case 'auto_renewal':
      return value ? 'Yes' : 'No'
    case 'renewal_notice_days':
    case 'convenience_notice_days':
      return `${value} days`
    case 'payment_net_days':
      return `Net ${value}`
    case 'liability_cap': {
      const cap = value as { kind: string; amount?: number; multiple?: number; months?: number }
      if (cap.kind === 'uncapped') return 'Uncapped'
      if (cap.kind === 'amount') return `$${cap.amount?.toLocaleString('en-US')}`
      return `${cap.multiple}× fees (${cap.months} mo)`
    }
    default:
      return String(value)
  }
}
