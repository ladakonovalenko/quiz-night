# stack/01-sql — EXPLAIN on real data, two indexes, the leaderboard in SQL

- `manage.py bench_seed`: deterministic data in ~15 s (1 200 games, 24 000 teams,
  715 200 answers); refuses a database with hosts.
- `manage.py explain_queries [--only] [--timing N]`: SQL and EXPLAIN (ANALYZE, BUFFERS) of
  the app's own querysets (join, team limit, host history, a game's answers and teams,
  clean-up, SQL leaderboard), rolled back.
- **Found:** the hourly clean-up joined every answer of every game to find the last one of
  ~20 open games (Seq Scan, 100.5 ms). Now a subquery per open game +
  `ix_answers_game_submitted`: 0.16 ms (median of 7, same data).
- Host's games: `ix_games_host_created (host_id, created_at DESC, id DESC)` instead of the
  plain FK index; no sort step (0.245 → 0.040 ms).
- `games/sql.py`: the leaderboard with a CTE, `RANK()` and `MAX() OVER ()`; equal to the
  engine row for row (`tests/test_sql_leaderboard.py`).
- `tests/test_query_plans.py`: real plans on a seeded copy; the two plan tests failed on
  the old code first.
- `docs/SQL_GUIDE.md`, D-72.
