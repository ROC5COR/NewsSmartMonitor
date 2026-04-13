import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { api, startOf } from '../api.js'
import EventCard from '../components/ui/EventCard.jsx'
import EventModal from '../components/ui/EventModal.jsx'
import Pagination from '../components/ui/Pagination.jsx'
import styles from './EventsView.module.css'

export default function EventsView({ filters, onStatusChange }) {
  const [page, setPage] = useState(1)
  const [selectedId, setSelectedId] = useState(null)

  const { data, isLoading, isError } = useQuery({
    queryKey: ['events', filters, page],
    queryFn: () => api.events({
      category: filters.category,
      keyword:  filters.keyword,
      start:    startOf(filters.hours),
      page,
      limit: 20,
    }),
    keepPreviousData: true,
    onSuccess: d => onStatusChange(`${d.length} events`),
  })

  if (isLoading) return <div className={styles.center}><span className="spinner" /></div>
  if (isError)   return <div className={styles.center} style={{ color: 'var(--red)' }}>Failed to load events.</div>

  return (
    <div className={styles.view}>
      <h2 className={styles.title}>Clustered Events</h2>
      {data?.length === 0 ? (
        <div className="empty-state">
          <span className="empty-icon">🗂</span>
          No events found. Try refreshing or changing filters.
        </div>
      ) : (
        <div className={styles.list}>
          {data.map(ev => (
            <EventCard key={ev.id} event={ev} onClick={() => setSelectedId(ev.id)} />
          ))}
        </div>
      )}
      <Pagination
        page={page}
        onPrev={() => setPage(p => Math.max(1, p - 1))}
        onNext={() => setPage(p => p + 1)}
        hasMore={data?.length === 20}
      />
      {selectedId && <EventModal eventId={selectedId} onClose={() => setSelectedId(null)} />}
    </div>
  )
}
