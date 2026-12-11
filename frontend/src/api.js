// Talking to the PR Sentinel backend.
//
// Empty in development: Vite proxies /api to the backend (see vite.config.js).
// Set VITE_API_URL=http://host:8000 for a production build served elsewhere.
const API_BASE = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '')

function describeError(status, result, text) {
  const detail = result?.detail
  if (Array.isArray(detail)) {
    // FastAPI validation errors: [{loc: ['body', 'pr_number'], msg: '...'}]
    return detail
      .map((d) => `${(d.loc || []).filter((p) => p !== 'body').join('.')}: ${d.msg}`)
      .join('; ')
  }
  if (typeof detail === 'string') return detail
  return `Request failed (HTTP ${status}). ${text?.slice(0, 200) || ''}`.trim()
}

/** Call the API and return the parsed JSON (null for empty replies); throws a readable Error. */
export async function apiRequest(path, { method = 'GET', body } = {}) {
  let response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new Error('Cannot reach the PR Sentinel backend. Is it running on port 8000?')
  }

  const text = await response.text()
  let result = null
  try {
    result = text ? JSON.parse(text) : null
  } catch {
    // not JSON (e.g. a proxy error page): describeError shows the text instead
  }

  if (!response.ok) {
    throw new Error(describeError(response.status, result, text))
  }
  return result
}
