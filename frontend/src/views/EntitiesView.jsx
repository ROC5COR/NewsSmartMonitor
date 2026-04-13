import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../api.js'
import styles from './EntitiesView.module.css'

const TABS = [
  { id: '',             label: 'All' },
  { id: 'country',      label: '🌍 Countries' },
  { id: 'organization', label: '🏢 Orgs' },
  { id: 'person',       label: '👤 People' },
  { id: 'weapon',       label: '⚔️ Weapons' },
]

export default function EntitiesView() {
  const [type, setType] = useState('')

  const { data, isLoading, isError } = useQuery({
    queryKey: ['entities', type],
    queryFn: () => api.entities(type || undefined),
    keepPreviousData: true,
  })

  if (isLoading) return <div className={styles.center}><span className="spinner" /></div>
  if (isError)   return <div className={styles.center} style={{ color: 'var(--red)' }}>Failed to load entities.</div>

  return (
    <div className={styles.view}>
      <h2 className={styles.title}>Entities</h2>

      <div className={styles.tabs}>
        {TABS.map(t => (
          <button
            key={t.id}
            className={`${styles.tab} ${type === t.id ? styles.active : ''}`}
            onClick={() => setType(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {!data || data.length === 0 ? (
        <div className="empty-state">
          <span className="empty-icon">🔍</span>
          No entities found. Enable LLM to extract entities automatically.
        </div>
      ) : (
        <div className={styles.grid}>
          {data.map(e => (
            <div key={`${e.name}-${e.type}`} className={styles.card}>
              <div className={styles.cardName}>{e.name}</div>
              <div className={styles.cardMeta}>
                <span className={`badge badge-${typeClass(e.type)}`}>{e.type}</span>
                <span className={styles.freq}>{e.frequency}×</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function typeClass(t) {
  const map = { country: 'geo', organization: 'def', person: 'fin', weapon: 'ene', default: 'gen' }
  return map[t] || map.default
}
