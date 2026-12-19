export function Loader({ label = 'Chargement…' }: { label?: string }) {
  return <p className="status status--loading" role="status">{label}</p>
}

export function ErrorMessage({ error }: { error: Error }) {
  return <p className="status status--error" role="alert">{error.message}</p>
}
