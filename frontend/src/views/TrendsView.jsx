import { useQuery } from '@tanstack/react-query'
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, Legend,
} from 'recharts'
import { api } from '../api.js'
import styles from './TrendsView.module.css'

const COLORS = ['#3b82f6','#ef4444','#f59e0b','#10b981','#8b5cf6','#06b6d4']

export default function TrendsView({ filters }) {
  const hours = filters.hours || '48'
  const { data, isLoading, isError } = useQuery({
    queryKey: ['trends', hours],
    queryFn: () => api.trends({ hours: parseInt(hours, 10) || 48 }),
    refetchInterval: 300_000,
  })

  if (isLoading) return <div className={styles.center}><span className="spinner" /></div>
  if (isError)   return <div className={styles.center} style={{ color: 'var(--red)' }}>Failed to load trends.</div>
  if (!data)     return null

  const topKeywords = (data.trending_keywords || []).slice(0, 20)
  const catData = Object.entries(data.category_distribution || {})
    .map(([name, value]) => ({ name, value }))
  const spikes = data.spikes || []

  return (
    <div className={styles.view}>
      <h2 className={styles.title}>Trends & Analysis</h2>

      {data.narrative && (
        <div className={styles.narrative}>
          <div className={styles.narrativeLabel}>🤖 LLM Insight</div>
          <p>{data.narrative}</p>
        </div>
      )}

      {spikes.length > 0 && (
        <div className={styles.spikes}>
          <div className={styles.sectionTitle}>⚠️ Keyword Spikes</div>
          {spikes.map(s => (
            <div key={s.keyword} className={styles.spikeRow}>
              <span className={styles.spikeKw}>{s.keyword}</span>
              <span className={styles.spikeMeta}>×{s.z_score?.toFixed(1)}σ — {s.count} articles</span>
            </div>
          ))}
        </div>
      )}

      <div className={styles.charts}>
        {topKeywords.length > 0 && (
          <div className={styles.chartBox}>
            <div className={styles.sectionTitle}>Top Keywords (last {hours}h)</div>
            <ResponsiveContainer width="100%" height={320}>
              <BarChart data={topKeywords} layout="vertical" margin={{ left: 80, right: 20 }}>
                <XAxis type="number" hide />
                <YAxis type="category" dataKey="keyword" tick={{ fontSize: 12, fill: '#94a3b8' }} width={80} />
                <Tooltip
                  contentStyle={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 6 }}
                  labelStyle={{ color: '#e2e8f0' }}
                  itemStyle={{ color: '#60a5fa' }}
                />
                <Bar dataKey="count" fill="#3b82f6" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}

        {catData.length > 0 && (
          <div className={styles.chartBox}>
            <div className={styles.sectionTitle}>Category Distribution</div>
            <ResponsiveContainer width="100%" height={280}>
              <PieChart>
                <Pie data={catData} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={100} label>
                  {catData.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
                </Pie>
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Tooltip
                  contentStyle={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 6 }}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {data.cooccurrences?.length > 0 && (
        <div className={styles.cooc}>
          <div className={styles.sectionTitle}>Co-occurring Keywords</div>
          <div className={styles.coocGrid}>
            {data.cooccurrences.map(c => (
              <div key={`${c.a}-${c.b}`} className={styles.coocPair}>
                <span className="kw-tag">{c.a}</span>
                <span className={styles.coocPlus}>+</span>
                <span className="kw-tag">{c.b}</span>
                <span className={styles.coocCount}>{c.count}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
