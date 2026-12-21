import { Link } from 'react-router'

import { t } from '../i18n/uk'

export function NotFoundPage() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-4 p-6">
      <h1 className="text-2xl font-bold">{t.notFound.title}</h1>
      <Link to="/" className="text-primary underline">
        {t.notFound.backHome}
      </Link>
    </main>
  )
}
