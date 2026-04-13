import { timeAgo } from '../../api.js'
import CategoryBadge from './CategoryBadge.jsx'
import styles from './EventCard.module.css'

export default function EventCard({ event, onClick }) {
  const { title, category, article_count, first_seen, last_seen, keywords } = event
  const kws = Array.isArray(keywords) ? keywords : []

  return (
    <div className={styles.card} onClick={onClick} role="button" tabIndex={0}
         onKeyDown={e => e.key === 'Enter' && onClick()}>
      <div className={styles.header}>
        <h3 className={styles.title}>{title || 'Untitled Event'}</h3>
        <span className={styles.count}>{article_count} art.</span>
      </div>

      <div className={styles.row}>
        <CategoryBadge category={category} />
        <span className={styles.time}>
          {timeAgo(first_seen)} → {timeAgo(last_seen)}
        </span>
      </div>

      {kws.length > 0 && (
        <div className={styles.keywords}>
          {kws.slice(0, 7).map(k => (
            <span key={k} className="kw-tag">{k}</span>
          ))}
        </div>
      )}
    </div>
  )
}
