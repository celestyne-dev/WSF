import { useState } from 'react'
import { fetchAdminLearningPrograms } from '../../api/learning'
import { fetchProductBundle } from '../../api/products'
import { fetchResources } from '../../api/resources'

// Shared Studio picker for courses, premium resources and bundles (used by
// discount codes (D5) and affiliate agreements (D6a)). Targets are
// [{ type, id, label? }].
const field = 'border border-taupe-300 px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none'

export default function TargetPicker({ targets, onChange }) {
  const [type, setType] = useState('course')
  const [query, setQuery] = useState('')
  const [results, setResults] = useState([])
  const [error, setError] = useState(null)

  async function search() {
    setError(null)
    try {
      if (type === 'course') {
        const r = await fetchAdminLearningPrograms({ query, pageSize: 10 })
        setResults((r.items || []).map((p) => ({ type, id: Number(p.id), label: p.title })))
      } else if (type === 'resource') {
        const r = await fetchResources({ q: query, pageSize: 10 })
        setResults((r.items || []).filter((x) => x.accessType === 'premium').map((x) => ({ type, id: Number(x.id), label: x.name })))
      } else {
        const b = await fetchProductBundle(query.trim())
        setResults(b?.configured ? [{ type, id: b.id, label: `Bundle: ${query.trim()}` }] : [])
        if (!b?.configured) setError('That product has no bundle.')
      }
    } catch {
      setResults([])
      setError('Nothing found.')
    }
  }

  return (
    <div className="space-y-2">
      <ul className="flex flex-wrap gap-1.5">
        {targets.map((t) => (
          <li key={`${t.type}:${t.id}`} className="bg-taupe-100 px-2 py-1 text-xs">
            {t.label || `${t.type} #${t.id}`}{' '}
            <button type="button" aria-label={`Remove ${t.type} ${t.id}`} onClick={() => onChange(targets.filter((x) => !(x.type === t.type && x.id === t.id)))}>×</button>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-2">
        <select className={field} value={type} onChange={(e) => setType(e.target.value)} aria-label="Item type">
          <option value="course">Course</option>
          <option value="resource">Premium resource</option>
          <option value="bundle">Bundle (product slug)</option>
        </select>
        <input className={`${field} flex-1`} value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search" aria-label="Search items" />
        <button type="button" className="btn-secondary !py-2 text-xs" onClick={search}>Find</button>
      </div>
      {error && <p className="text-xs text-burgundy-700">{error}</p>}
      {results.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {results.filter((r) => !targets.some((t) => t.type === r.type && t.id === r.id)).map((r) => (
            <button key={`${r.type}:${r.id}`} type="button" className="bg-white px-2 py-1 text-xs ring-1 ring-taupe-300 hover:bg-plum-600 hover:text-ivory"
              onClick={() => { onChange([...targets, r]); setResults([]) }}>{r.label}</button>
          ))}
        </div>
      )}
    </div>
  )
}
