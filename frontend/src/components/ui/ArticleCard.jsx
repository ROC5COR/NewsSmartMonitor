import { timeAgo } from '../../api.js'
import CategoryBadge from './CategoryBadge.jsx'
import styles from './ArticleCard.module.css'

export default function ArticleCard({ article }) {
  const { url, title, source, published_at, category, content_clean } = article
  const excerpt = content_clean?.slice(0, 180)

  return (
    <div className={styles.card}>
      <div className={styles.meta}>
        <span className={styles.source}>{source || 'Unknown'}</span>
        <span className={styles.time}>{timeAgo(published_at)}</span>
      </div>
      <h3 className={styles.title}>
        <a href={url} target="_blank" rel="noopener noreferrer">{title}</a>
      </h3>
      {excerpt && <p className={styles.excerpt}>{excerpt}…</p>}
      <div><CategoryBadge category={category} /></div>
    </div>
  )
}
