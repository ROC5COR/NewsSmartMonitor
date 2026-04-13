import styles from './TopBar.module.css'

const CATEGORIES = [
  '', 'Geopolitics', 'Defense', 'Cybersecurity',
  'Energy & Commodities', 'Financial Instability', 'General News',
]
const TIME_RANGES = [
  { label: 'Last 24h', value: '24' },
  { label: 'Last 48h', value: '48' },
  { label: 'Last 7d',  value: '168' },
  { label: 'All time', value: '' },
]

export default function TopBar({ filters, setFilters, status }) {
  const apply = (patch) => setFilters(f => ({ ...f, ...patch, page: 1 }))

  return (
    <header className={styles.topbar}>
      <div className={styles.filters}>
        <select
          className={styles.select}
          value={filters.category}
          onChange={e => apply({ category: e.target.value })}
        >
          {CATEGORIES.map(c => (
            <option key={c} value={c}>{c || 'All Categories'}</option>
          ))}
        </select>

        <input
          className={styles.input}
          type="text"
          placeholder="Search keyword…"
          value={filters.keyword}
          onChange={e => apply({ keyword: e.target.value })}
          onKeyDown={e => e.key === 'Enter' && apply({})}
        />

        <select
          className={styles.select}
          value={filters.hours}
          onChange={e => apply({ hours: e.target.value })}
        >
          {TIME_RANGES.map(r => (
            <option key={r.value} value={r.value}>{r.label}</option>
          ))}
        </select>
      </div>

      <div className={styles.status}>{status}</div>
    </header>
  )
}
