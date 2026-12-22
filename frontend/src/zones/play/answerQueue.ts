// An answer typed while the phone had no connection waits here and is sent
// as soon as the socket is open again, if the question is still running.
import type { ConnectionStatus } from '../../realtime/GameSocket'
import type { Phase } from '../../realtime/protocol'

export interface QueuedAnswer {
  questionId: number
  text: string
}

export type QueueDecision = 'send' | 'wait' | 'drop'

interface ViewPart {
  synced: boolean
  connection: ConnectionStatus
  phase: Phase
  question: { id: number } | null
}

export function queueDecision(queued: QueuedAnswer | null, view: ViewPart): QueueDecision | null {
  if (!queued) return null
  // Right after a reconnect the view is the old one: wait for the fresh snapshot before deciding.
  if (!view.synced || view.connection !== 'open') return 'wait'
  // The question is over (or another one started): sending now would only be rejected.
  if (view.phase !== 'question_active' || view.question?.id !== queued.questionId) return 'drop'
  return 'send'
}
