import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api, formatTerm, TERM_ORDER, termLabel } from './api'
import type { Answer, Contract, ContractSummary, Evidence, SearchHit } from './api'

export default function App() {
  const [contracts, setContracts] = useState<ContractSummary[]>([])
  const [selected, setSelected] = useState<Contract | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [uploading, setUploading] = useState(false)

  const refresh = useCallback(async (selectId: string) => {
    setContracts(await api.list())
    setSelected(await api.get(selectId))
  }, [])

  useEffect(() => {
    let cancelled = false
    api
      .list()
      .then(async (rows) => {
        if (cancelled) return
        setContracts(rows)
        if (rows[0]) {
          const first = await api.get(rows[0].id)
          if (!cancelled) setSelected(first)
        }
      })
      .catch((e: Error) => !cancelled && setError(e.message))
    return () => {
      cancelled = true
    }
  }, [])

  async function onUpload(file: File) {
    setUploading(true)
    setError(null)
    try {
      const created = await api.upload(file)
      await refresh(created.id)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setUploading(false)
    }
  }

  return (
    <div className="layout">
      <aside className="sidebar">
        <h1 className="brand">ClauseWise</h1>
        <UploadButton busy={uploading} onFile={onUpload} />
        {error && <p className="error" role="alert">{error}</p>}
        <nav aria-label="Contracts">
          {contracts.map((c) => (
            <button
              key={c.id}
              className={`contract-item ${selected?.id === c.id ? 'active' : ''}`}
              onClick={async () => setSelected(await api.get(c.id))}
            >
              <span className="contract-title">{c.title}</span>
              <span className="contract-parties">{c.parties.join(' · ') || c.filename}</span>
              <RiskCounts counts={c.risk_counts} />
            </button>
          ))}
          {contracts.length === 0 && <p className="muted">Upload a .txt, .pdf or .docx contract to begin.</p>}
        </nav>
      </aside>
      <main className="main">{selected ? <ContractView key={selected.id} contract={selected} /> : null}</main>
    </div>
  )
}

function UploadButton({ busy, onFile }: { busy: boolean; onFile: (f: File) => void }) {
  const input = useRef<HTMLInputElement>(null)
  return (
    <>
      <button className="primary" disabled={busy} onClick={() => input.current?.click()}>
        {busy ? 'Analyzing…' : 'Upload contract'}
      </button>
      <input
        ref={input}
        type="file"
        accept=".txt,.md,.pdf,.docx"
        hidden
        aria-label="Contract file"
        onChange={(e) => {
          const f = e.target.files?.[0]
          if (f) onFile(f)
          e.target.value = ''
        }}
      />
    </>
  )
}

function RiskCounts({ counts }: { counts: ContractSummary['risk_counts'] }) {
  const total = counts.high + counts.medium + counts.low
  if (total === 0) return <span className="badge ok">No flags</span>
  return (
    <span className="risk-counts">
      {counts.high > 0 && <span className="badge high">{counts.high} high</span>}
      {counts.medium > 0 && <span className="badge medium">{counts.medium} medium</span>}
      {counts.low > 0 && <span className="badge low">{counts.low} low</span>}
    </span>
  )
}

export function ContractView({ contract }: { contract: Contract }) {
  const { analysis } = contract
  const [focus, setFocus] = useState<Evidence | null>(null)
  const clauseRefs = useRef<Record<string, HTMLElement | null>>({})

  const showEvidence = (ev: Evidence | null) => {
    if (!ev) return
    setFocus(ev)
    clauseRefs.current[ev.clause_id]?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }

  return (
    <div className="contract">
      <header>
        <h2>{analysis.title}</h2>
        <p className="muted">{contract.filename}</p>
      </header>

      <section className="panel" aria-labelledby="terms-h">
        <h3 id="terms-h">Key terms</h3>
        <dl className="terms">
          {TERM_ORDER.map((name) => {
            const term = analysis.terms[name]
            return (
              <div key={name} className="term">
                <dt>{termLabel(name)}</dt>
                <dd>
                  {term?.evidence ? (
                    <button className="link" onClick={() => showEvidence(term.evidence)} title="Show source">
                      {formatTerm(name, term.value)}
                    </button>
                  ) : (
                    <span className={term ? '' : 'muted'}>{formatTerm(name, term?.value ?? null)}</span>
                  )}
                </dd>
              </div>
            )
          })}
        </dl>
      </section>

      <section className="panel" aria-labelledby="risks-h">
        <h3 id="risks-h">Risk flags</h3>
        {analysis.risks.length === 0 ? (
          <p className="muted">No risk rules triggered.</p>
        ) : (
          <ul className="risks">
            {analysis.risks.map((r) => (
              <li key={r.rule} className={`risk ${r.severity}`}>
                <div className="risk-head">
                  <span className={`badge ${r.severity}`}>{r.severity}</span>
                  <strong>{r.title}</strong>
                </div>
                <p>{r.explanation}</p>
                {r.evidence && (
                  <button className="link" onClick={() => showEvidence(r.evidence)}>
                    “{r.evidence.quote}”
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      <AskPanel contractId={contract.id} onCite={showEvidence} />

      <section className="panel" aria-labelledby="clauses-h">
        <h3 id="clauses-h">Clauses</h3>
        {analysis.clauses.map((c) => (
          <article
            key={c.id}
            ref={(el) => {
              clauseRefs.current[c.id] = el
            }}
            className={`clause ${focus?.clause_id === c.id ? 'focused' : ''}`}
          >
            <h4>
              {c.number ? `${c.number}. ` : ''}
              {c.heading}
              {c.types
                .filter((t) => t !== 'general')
                .map((t) => (
                  <span key={t} className="tag">
                    {t.replace('_', ' ')}
                  </span>
                ))}
            </h4>
            <p className="clause-text">
              <Highlight text={c.text} quote={focus?.clause_id === c.id ? focus.quote : null} />
            </p>
          </article>
        ))}
      </section>
    </div>
  )
}

export function Highlight({ text, quote }: { text: string; quote: string | null }) {
  const parts = useMemo(() => {
    if (!quote) return [text]
    const i = text.indexOf(quote)
    return i < 0 ? [text] : [text.slice(0, i), quote, text.slice(i + quote.length)]
  }, [text, quote])
  return parts.length === 3 ? (
    <>
      {parts[0]}
      <mark>{parts[1]}</mark>
      {parts[2]}
    </>
  ) : (
    <>{text}</>
  )
}

function AskPanel({ contractId, onCite }: { contractId: string; onCite: (e: Evidence) => void }) {
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState<Answer | null>(null)
  const [hits, setHits] = useState<SearchHit[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    if (question.trim().length < 3) return
    setBusy(true)
    setError(null)
    try {
      const [a, h] = await Promise.all([api.ask(contractId, question), api.search(contractId, question)])
      setAnswer(a)
      setHits(h)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="panel" aria-labelledby="ask-h">
      <h3 id="ask-h">Ask this contract</h3>
      <form className="ask" onSubmit={submit}>
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="e.g. How much notice do we need to cancel?"
          aria-label="Question"
        />
        <button className="primary" disabled={busy}>
          {busy ? 'Searching…' : 'Ask'}
        </button>
      </form>
      {error && <p className="error">{error}</p>}
      {answer && (
        <div className="answer">
          <p>{answer.answer}</p>
          <p className="muted small">
            {answer.mode === 'llm' ? 'Model answer, citations verified' : 'Quoted directly from the contract'}
          </p>
          <ul className="citations">
            {answer.citations.map((c, i) => (
              <li key={i}>
                <button className="link" onClick={() => onCite(c)}>
                  [{c.clause_id}] {c.quote}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {hits.length > 1 && (
        <details>
          <summary className="muted small">Other matching clauses</summary>
          <ul className="citations">
            {hits.slice(1).map((h) => (
              <li key={h.clause_id}>
                <button className="link" onClick={() => onCite({ clause_id: h.clause_id, quote: h.snippet })}>
                  {h.heading}: {h.snippet}
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  )
}
