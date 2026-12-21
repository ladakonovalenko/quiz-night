import { Outlet } from 'react-router'

/** Projector zone: full viewport, content kept inside a 16:9 frame. */
export function ScreenLayout() {
  return (
    <div className="flex h-screen w-screen items-center justify-center overflow-hidden bg-black">
      <div className="flex aspect-video max-h-full w-full max-w-[calc(100vh*16/9)] flex-col items-center justify-center bg-bg p-[4vh]">
        <Outlet />
      </div>
    </div>
  )
}
