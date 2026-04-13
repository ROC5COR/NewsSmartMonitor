import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api, startOf } from '../api.js'
import ArticleCard from '../components/ui/ArticleCard.jsx'
import Pagination from '../components/ui/Pagination.jsx'
import styles from './FeedView.module.css'

export default function FeedView({ filters, onStatusChange }) {
  const [page, setPage] = useState(1)
  const qk = ['articles', filters, page]

  const { data, isLoading, isError } = useQuery({
    queryKey: qk,
    queryFn: () => api.articles({
      category: filters.category,
      keyword:  filters.keyword,
      start:    startOf(filters.hours),
      page,
      limit: 30,
    }),
    keepPreviousData: true,
    onSuccess: d => onStatusChange(`${d.length} articles`),
  })

  if (isLoading) return <div className={styles.center}><span className="spinner" /></div>
  if (isError)   return <div className={styles.center} style={{ color: 'var(--red)' }}>Failed to load articles.</div>

  return (
    <div className={styles.view}>
      <h2 className={styles.title}>News Feed</h2>
      {data?.length === 0 ? (
        <div className="empty-state">
          <span className="empty-icon">📭</span>
          No articles found. Try refreshing or changing filters.
        </div>
      ) : (
        <div className={styles.grid}>
          {data.map(a => <ArticleCard key={a.id} article={a} />)}
        </div>
      )}
      <Pagination
        page={page}
        onPrev={() => setPage(p => Math.max(1, p - 1))}
        onNext={() => setPage(p => p + 1)}
        hasMore={data?.length === 30}
      />
    </div>
  )
}
