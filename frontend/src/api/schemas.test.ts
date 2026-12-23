import { describe, expect, expectTypeOf, it } from 'vitest'
import type { z } from 'zod'

import type { components } from './generated'
import * as S from './schemas'

type O = components['schemas']
type Inferred<T extends z.ZodType> = z.infer<T>

describe('the runtime schemas say what the OpenAPI schema says', () => {
  it('match the generated types both ways (a drift breaks the type check)', () => {
    expectTypeOf<Inferred<typeof S.Host>>().toEqualTypeOf<{ -readonly [K in keyof O['Host']]: O['Host'][K] }>()
    expectTypeOf<Inferred<typeof S.SignedIn>['host']>().toEqualTypeOf<Inferred<typeof S.Host>>()
    expectTypeOf<Inferred<typeof S.QuizSummary>>().toEqualTypeOf<{ -readonly [K in keyof O['QuizSummary']]: O['QuizSummary'][K] }>()
    expectTypeOf<Inferred<typeof S.Question>>().toEqualTypeOf<{ -readonly [K in keyof O['Question']]: O['Question'][K] }>()
    expectTypeOf<Omit<Inferred<typeof S.Round>, 'questions'>>().toEqualTypeOf<
      Omit<{ -readonly [K in keyof O['Round']]: O['Round'][K] }, 'questions'>
    >()
    expectTypeOf<Omit<Inferred<typeof S.QuizDetail>, 'rounds'>>().toEqualTypeOf<
      Omit<{ -readonly [K in keyof O['QuizDetail']]: O['QuizDetail'][K] }, 'rounds'>
    >()
    expectTypeOf<Inferred<typeof S.Game>>().toEqualTypeOf<{ -readonly [K in keyof O['Game']]: O['Game'][K] }>()
    expectTypeOf<Inferred<typeof S.GameCreated>>().toEqualTypeOf<{ -readonly [K in keyof O['GameCreated']]: O['GameCreated'][K] }>()
    expectTypeOf<Inferred<typeof S.GamePublicInfo>>().toEqualTypeOf<O['GamePublicInfo']>()
    expectTypeOf<Inferred<typeof S.TeamJoinResponse>>().toEqualTypeOf<O['TeamJoinResponse']>()
    expectTypeOf<Inferred<typeof S.WsTicket>>().toEqualTypeOf<O['WsTicket']>()
    expectTypeOf<Inferred<typeof S.ScreenToken>>().toEqualTypeOf<O['ScreenToken']>()
  })

  it('accepts a real answer and refuses a broken one', () => {
    const game = {
      id: 1,
      quiz_id: 2,
      code: 'K7MP4Q',
      status: 'lobby',
      venue_name: null,
      created_at: '2026-12-23T10:00:00Z',
      started_at: null,
      finished_at: null,
    }
    expect(S.Game.safeParse(game).success).toBe(true)
    expect(S.Game.safeParse({ ...game, status: 'paused' }).success).toBe(false)
    expect(S.Game.safeParse({ ...game, code: undefined }).success).toBe(false)
  })
})
