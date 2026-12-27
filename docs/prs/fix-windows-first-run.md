# fix/windows-first-run — what the first run on a real Windows found

The first `bootstrap_windows.ps1` run on Windows (PowerShell 5.1, Docker 29.7.2,
Compose 5.5.0) stopped three times; each is fixed with a test that failed first.

1. **Port 5432 taken** by another Postgres container (a course database): compose failed
   with "port is already allocated". Now `POSTGRES_PORT` / `REDIS_PORT` in `.env` set the
   host ports, `make_env.py --postgres-port N` changes the port and `DATABASE_URL`
   together, and the bootstrap checks 5432, 6379, 8000 and 5173 before starting: for a
   foreign container it offers `docker stop`, otherwise the next free port 5433–5440.
2. **First start of the database:** `pg_isready` over the Unix socket said "healthy" while
   initdb's temporary server (no TCP) was still running; the api's first connection timed
   out (`couldn't get a connection after 3.00 sec`). The health check now uses
   `pg_isready -h 127.0.0.1` (dev and prod compose files).
3. **`seed.py` crashed after creating the host:** a captured stdout on Windows is cp1252,
   so printing «Демо-квіз» raised `UnicodeEncodeError` and the bootstrap reported a
   failure. `seed.py` writes UTF-8 itself and `_common.ps1` sets `PYTHONUTF8=1`.

Also: a PowerShell slip (`"$postgresPort?"` reads a variable named `postgresPort?`).
Docs: QUICKSTART_WINDOWS (port conflicts, encoding, what was verified on Windows).
