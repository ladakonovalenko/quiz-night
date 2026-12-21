import { Outlet } from 'react-router'

/** Team zone: mobile-first, narrow column. */
export function PlayLayout() {
  return (
    <div className="mx-auto flex min-h-screen max-w-md flex-col p-4">
      <Outlet />
    </div>
  )
}
