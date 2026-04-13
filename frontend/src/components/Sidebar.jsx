import { useQuery } from '@tanstack/react-query'
import { api } from '../api.js'
import styles from './Sidebar.module.css'

const NAV = [
  { id: 'feed',     icon: '📰', label: 'News Feed'  },
  { id: 'events',   icon: '🗂',  label: 'Events'     },
  { id: 'trends',   icon: '📈', label: 'Trends'     },
  { id: 'entities', icon: '🔍', label: 'Entities'   },
]

export default function Sidebar({ view, setView, onRefresh, refreshing }) {
  const { data: stats } = useQuery({
    queryKey: ['stats'],
    queryFn: api.stats,
    refetchInterval: 60_000,
  })

  return (
    <aside className={styles.sidebar}>
      <div className={styles.brand}>
        <span className={styles.brandIcon}>⬡</span>
        <span className={styles.brandName}>NewsMonitor</span>
      </div>

      <nav className={styles.nav}>
        {NAV.map(n => (
          <button
            key={n.id}
            className={`${styles.navBtn} ${view === n.id ? styles.active : ''}`}
            onClick={() => setView(n.id)}
          >
            <span className={styles.navIcon}>{n.icon}</span>
            <span className={styles.navLabel}>{n.label}</span>
          </button>
        ))}
      </nav>

      {stats && (
        <div className={styles.stats}>
          <div className={styles.statRow}>
            <span>Articles</span>
            <span>{stats.total_articles.toLocaleString()}</span>
          </div>
          <div className={styles.statRow}>
            <span>Events</span>
            <span>{stats.total_events.toLocaleString()}</span>
          </div>
          <div className={styles.statRow}>
            <span>24h articles</span>
            <span>{stats.articles_last_24h}</span>
          </div>
          <div className={styles.statRow}>
            <span>24h events</span>
            <span>{stats.events_last_24h}</span>
          </div>
          {stats.llm_enabled && (
            <div className={styles.statRow}>
              <span>LLM</span>
              <span className={styles.llmBadge}>ON</span>
            </div>
          )}
        </div>
      )}

      <button
        className={styles.refreshBtn}
        onClick={onRefresh}
        disabled={refreshing}
      >
        {refreshing ? '⟳ Fetching…' : '⟳ Refresh Now'}
      </button>
    </aside>
  )
}
