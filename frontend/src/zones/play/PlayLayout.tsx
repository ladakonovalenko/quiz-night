import { Outlet } from 'react-router'

/** Team zone: mobile-first, narrow column. */
export function PlayLayout() {
  return (
    <div className="mx-auto flex min-h-dvh max-w-md flex-col px-4 pt-4 pb-[max(1rem,env(safe-area-inset-bottom))]">
      <Outlet />
    </div>
  )
}
