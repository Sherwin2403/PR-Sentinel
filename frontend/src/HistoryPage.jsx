import { useEffect, useState } from 'react'
import {
  AlertTriangle,
  ArrowUpRight,
  Clock3,
  GitPullRequest,
  History,
  LoaderCircle,
  Plus,
  RefreshCw,
  Trash2,
} from 'lucide-react'

import { apiRequest } from './api'

const capitalize = (text) =>
  text ? text.charAt(0).toUpperCase() + text.slice(1) : text

const riskClassFor = (level) =>
  ({ low: 'risk-low', medium: 'risk-medium', high: 'risk-high' })[(level || '').toLowerCase()] || ''

function formatWhen(iso) {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  const seconds = Math.round((Date.now() - date.getTime()) / 1000)
  if (seconds < 60) return 'just now'
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} h ago`
  return date.toLocaleString(undefined, {
    day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
  })
}

function HistoryPage({ onOpen, onNewAnalysis }) {
  const [items, setItems] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [openingId, setOpeningId] = useState(null)

  // Bumping reloadKey re-fetches the list (Refresh button).
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let cancelled = false
    apiRequest('/api/v1/history?limit=100')
      .then((data) => {
        if (cancelled) return
        setItems(data.items)
        setTotal(data.total)
        setError('')
      })
      .catch((err) => !cancelled && setError(err.message))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [reloadKey])

  const reload = () => {
    setLoading(true)
    setReloadKey((key) => key + 1)
  }

  const open = async (id) => {
    setOpeningId(id)
    setError('')
    try {
      onOpen(await apiRequest(`/api/v1/history/${id}`))
    } catch (err) {
      setError(err.message)
      setOpeningId(null)
    }
  }

  const remove = async (event, item) => {
    event.stopPropagation()
    if (!window.confirm(`Delete the report for "${item.title}" (PR #${item.pr_number})?`)) return
    try {
      await apiRequest(`/api/v1/history/${item.id}`, { method: 'DELETE' })
      setItems((previous) => previous.filter((i) => i.id !== item.id))
      setTotal((n) => n - 1)
    } catch (err) {
      setError(err.message)
    }
  }

  const clearAll = async () => {
    if (!window.confirm(`Delete all ${total} saved reports? This cannot be undone.`)) return
    try {
      await apiRequest('/api/v1/history', { method: 'DELETE' })
      setItems([])
      setTotal(0)
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <div className="history-page">
      <div className="history-heading">
        <div className="results-heading-icon">
          <History size={23} />
        </div>
        <div>
          <div className="eyebrow">
            <Clock3 size={13} />
            PAST REPORTS
          </div>
          <h1>Analysis History</h1>
          <p>Every pull request you analyze is saved here. Open one to see its full report.</p>
        </div>
        <div className="history-actions">
          <button type="button" className="cancel-button" onClick={reload} disabled={loading}>
            <RefreshCw size={15} />
            Refresh
          </button>
          {total > 0 && (
            <button type="button" className="cancel-button danger-button" onClick={clearAll}>
              <Trash2 size={15} />
              Clear history
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="form-error">
          <AlertTriangle size={17} />
          {error}
        </div>
      )}

      {loading && !items.length ? (
        <div className="panel history-empty">
          <LoaderCircle size={22} className="spin" />
          <p>Loading saved reports...</p>
        </div>
      ) : !items.length && !error ? (
        <div className="panel history-empty">
          <div className="placeholder-icon">
            <History size={28} />
          </div>
          <h3>No reports yet</h3>
          <p>Analyze a pull request and its report will appear here.</p>
          <button className="primary-button" onClick={onNewAnalysis}>
            <Plus size={17} />
            Analyze a PR
          </button>
        </div>
      ) : (
        <div className="panel">
          <div className="history-count">
            {total} saved report{total === 1 ? '' : 's'}
            {total > items.length && ` (showing the newest ${items.length})`}
          </div>
          <ul className="history-list">
            {items.map((item) => (
              <li key={item.id} className="history-item">
                <button
                  type="button"
                  className="history-row"
                  onClick={() => open(item.id)}
                  disabled={openingId !== null}
                >
                  <span className="pr-file-icon">
                    {openingId === item.id ? (
                      <LoaderCircle size={18} className="spin" />
                    ) : (
                      <GitPullRequest size={18} />
                    )}
                  </span>
                  <span className="history-main">
                    <strong>{item.title}</strong>
                    <span>
                      {item.repository} · PR #{item.pr_number}
                      {item.head_branch && ` · ${item.head_branch} → ${item.base_branch || 'main'}`}
                    </span>
                  </span>
                  <span className="history-meta">
                    <span>
                      {item.issue_count} issue{item.issue_count === 1 ? '' : 's'}
                      {typeof item.files_changed === 'number' &&
                        ` · ${item.files_changed} file${item.files_changed === 1 ? '' : 's'}`}
                    </span>
                    <span title={new Date(item.created_at).toLocaleString()}>
                      {formatWhen(item.created_at)}
                      {item.ai_status && item.ai_status !== 'ok' && ` · AI ${item.ai_status}`}
                    </span>
                  </span>
                  <span className={`risk-badge ${riskClassFor(item.risk_level)}`}>
                    {capitalize(item.risk_level || 'unknown')}
                    {typeof item.risk_score === 'number' && (
                      <span className="risk-score">{item.risk_score}</span>
                    )}
                  </span>
                  <ArrowUpRight size={17} className="history-open" />
                </button>
                <button
                  type="button"
                  className="row-arrow history-delete"
                  aria-label={`Delete report for ${item.title}`}
                  title="Delete this report"
                  onClick={(event) => remove(event, item)}
                >
                  <Trash2 size={16} />
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

export default HistoryPage
