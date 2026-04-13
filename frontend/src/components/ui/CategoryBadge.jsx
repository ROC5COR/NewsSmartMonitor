const CATEGORY_MAP = {
  'Geopolitics':          'geo',
  'Defense':              'def',
  'Cybersecurity':        'cyb',
  'Energy & Commodities': 'ene',
  'Financial Instability':'fin',
  'General News':         'gen',
}

export default function CategoryBadge({ category }) {
  const slug = CATEGORY_MAP[category] || 'gen'
  return <span className={`badge badge-${slug}`}>{category || 'General News'}</span>
}
