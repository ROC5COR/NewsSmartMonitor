import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from './api.js'
import Sidebar from './components/Sidebar.jsx'
import TopBar from './components/TopBar.jsx'
import FeedView from './views/FeedView.jsx'
import EventsView from './views/EventsView.jsx'
import TrendsView from './views/TrendsView.jsx'
import EntitiesView from './views/EntitiesView.jsx'
import styles from './App.module.css'

const VIEWS = { feed: FeedView, events: EventsView, trends: TrendsView, entities: EntitiesView }

const DEFAULT_FILTERS = { category: '', keyword: '', hours: '48', page: 1 }

export default function App() {
  const [view, setView] = useState('feed')
  const [filters, setFilters] = useState(DEFAULT_FILTERS)
  const [status, setStatus] = useState('')

  const qc = useQueryClient()

  const { mutate: refresh, isPending: refreshing } = useMutation({
    mutationFn: api.ingest,
    onSuccess: () => {
      qc.invalidateQueries()
      setStatus('Refreshed ✓')
      setTimeout(() => setStatus(''), 3000)
    },
    onError: () => setStatus('Refresh failed'),
  })

  const ActiveView = VIEWS[view]

  return (
    <div className={styles.layout}>
      <Sidebar view={view} setView={setView} onRefresh={refresh} refreshing={refreshing} />
      <div className={styles.main}>
        <TopBar filters={filters} setFilters={setFilters} status={status} />
        <ActiveView filters={filters} onStatusChange={setStatus} />
      </div>
    </div>
  )
}
