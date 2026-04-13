export default function Pagination({ page, onPrev, onNext, hasMore }) {
  return (
    <div className="pagination">
      <button className="btn btn-ghost" onClick={onPrev} disabled={page <= 1}>← Prev</button>
      <span>Page {page}</span>
      <button className="btn btn-ghost" onClick={onNext} disabled={!hasMore}>Next →</button>
    </div>
  )
}
