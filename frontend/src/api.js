// Central API client — all fetch calls go through here

const BASE = '/api'

async function req(path, opts = {}) {
  const res = await fetch(BASE + path, opts)
  if (!res.ok) throw new Error(`HTTP ${res.status}: ${path}`)
  return res.json()
}

export const api = {
  stats: () => req('/stats'),

  articles: (params = {}) => {
    const q = new URLSearchParams()
    if (params.category) q.set('category', params.category)
    if (params.keyword)  q.set('keyword',  params.keyword)
    if (params.start)    q.set('start',    params.start)
    if (params.source)   q.set('source',   params.source)
    q.set('page',  params.page  || 1)
    q.set('limit', params.limit || 30)
    return req(`/articles?${q}`)
  },

  events: (params = {}) => {
    const q = new URLSearchParams()
    if (params.category) q.set('category', params.category)
    if (params.keyword)  q.set('keyword',  params.keyword)
    if (params.start)    q.set('start',    params.start)
    q.set('page',  params.page  || 1)
    q.set('limit', params.limit || 25)
    return req(`/events?${q}`)
  },

  event: (id) => req(`/events/${id}`),

  trends: (params = {}) => {
    const hours = typeof params === 'object' ? (params.hours || 24) : params
    return req(`/trends?hours=${hours}`)
  },

  entities: (type, limit = 100) => {
    const q = new URLSearchParams()
    if (type) q.set('type', type)
    q.set('limit', limit)
    return req(`/entities?${q}`)
  },

  ingest: () => req('/ingest', { method: 'POST' }),
}

export function timeAgo(isoStr) {
  if (!isoStr) return '—'
  const diff = Date.now() - new Date(isoStr)
  const m = Math.round(diff / 60000)
  if (m < 60)  return `${m}m ago`
  const h = Math.round(m / 60)
  if (h < 24)  return `${h}h ago`
  return new Date(isoStr).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}

export function startOf(hours) {
  if (!hours) return undefined
  return new Date(Date.now() - hours * 3_600_000).toISOString()
}
