import { createBrowserRouter, Outlet } from 'react-router'

import { AuthProvider, RequireHost } from './auth/AuthProvider'
import { HomePage } from './pages/HomePage'
import { NotFoundPage } from './pages/NotFoundPage'
import { AuthPage } from './zones/host/AuthPage'
import { HostGamePage } from './zones/host/HostGamePage'
import { HostHomePage } from './zones/host/HostHomePage'
import { HostLayout } from './zones/host/HostLayout'
import { QuizEditorPage } from './zones/host/QuizEditorPage'
import { PlayGamePage } from './zones/play/PlayGamePage'
import { PlayJoinPage } from './zones/play/PlayJoinPage'
import { PlayLayout } from './zones/play/PlayLayout'
import { ScreenLayout } from './zones/screen/ScreenLayout'
import { ScreenPage } from './zones/screen/ScreenPage'

// One app, three zones. Each zone has its own layout (laptop / phone / projector).
export const router = createBrowserRouter([
  { path: '/', element: <HomePage /> },
  {
    path: '/host',
    element: (
      <AuthProvider>
        <HostLayout />
      </AuthProvider>
    ),
    children: [
      { path: 'login', element: <AuthPage mode="login" /> },
      { path: 'register', element: <AuthPage mode="register" /> },
      {
        element: (
          <RequireHost>
            <Outlet />
          </RequireHost>
        ),
        children: [
          { index: true, element: <HostHomePage /> },
          { path: 'quizzes/:quizId', element: <QuizEditorPage /> },
          { path: 'games/:gameId', element: <HostGamePage /> },
        ],
      },
    ],
  },
  {
    path: '/play',
    element: <PlayLayout />,
    children: [
      { index: true, element: <PlayJoinPage /> },
      { path: ':code', element: <PlayJoinPage /> },
      { path: ':code/game', element: <PlayGamePage /> },
    ],
  },
  {
    path: '/screen',
    element: <ScreenLayout />,
    children: [
      { index: true, element: <ScreenPage /> },
      { path: ':code', element: <ScreenPage /> },
    ],
  },
  { path: '*', element: <NotFoundPage /> },
])
