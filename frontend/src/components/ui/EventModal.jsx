import { useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api, timeAgo } from '../../api.js'
import CategoryBadge from './CategoryBadge.jsx'
import styles from './EventModal.module.css'

export default function EventModal({ eventId, onClose }) {
  const { data, isLoading, isError } = useQuery({
    queryKey: ['event', eventId],
    queryFn: () => api.event(eventId),
    enabled: !!eventId,
  })

  // Close on Escape
  useEffect(() => {
    const handler = (e) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('keydown', handler)
    return () => document.removeEventListener('keydown', handler)
  }, [onClose])

  return (
    <div className="modal-overlay" onClick={e => e.target === e.currentTarget && onClose()}>
      <div className="modal-box">
        <button className="modal-close-btn" onClick={onClose}>✕</button>

        {isLoading && (
          <div style={{ textAlign: 'center', padding: '40px' }}>
            <span className="spinner" />
          </div>
        )}

        {isError && (
          <p style={{ color: 'var(--red)', padding: '20px' }}>Failed to load event details.</p>
        )}

        {data && (
          <>
            <div className={styles.header}>
              <CategoryBadge category={data.category} />
              <span className={styles.count}>{data.article_count} articles</span>
            </div>

            <h2 className={styles.title}>{data.title || 'Event'}</h2>

            {data.summary && (
              <div className={styles.summary}>
                <div className={styles.summaryLabel}>🤖 AI Summary</div>
                <p>{data.summary}</p>
              </div>
            )}

            {Array.isArray(data.keywords) && data.keywords.length > 0 && (
              <div className={styles.keywords}>
                {data.keywords.map(k => (
                  <span key={k} className="kw-tag">{k}</span>
                ))}
              </div>
            )}

            <h4 className={styles.sectionTitle}>Related Articles ({data.articles?.length || 0})</h4>
            <div className={styles.articleList}>
              {(data.articles || []).map(a => (
                <div key={a.id} className={styles.articleRow}>
                  <a href={a.url} target="_blank" rel="noopener noreferrer">{a.title}</a>
                  <div className={styles.articleMeta}>
                    {a.source} · {timeAgo(a.published_at)}
                  </div>
                </div>
              ))}
            </div>
          </>
        )}
      </div>
    </div>
  )
}
