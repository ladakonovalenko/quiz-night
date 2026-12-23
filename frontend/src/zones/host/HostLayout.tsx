import { Link, Outlet } from "react-router";

import { useAuth } from "../../auth/context";
import { LanguageSwitch } from "../../components/LanguageSwitch";
import { t } from "../../i18n";

/** Host zone: laptop-first layout. */
export function HostLayout() {
  const { host, signOut } = useAuth();
  return (
    <div className="min-h-screen">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 p-4">
          <Link
            to="/host"
            className="font-display text-xl font-bold text-primary"
          >
            {t.appName}
          </Link>
          <div className="flex items-center gap-4">
            <LanguageSwitch />
            {host && (
              <div className="flex items-center gap-4 text-sm">
                <span className="text-muted">{host?.display_name}</span>
                <button
                  type="button"
                  className="text-muted hover:text-text"
                  onClick={() => void signOut()}
                >
                  {t.auth.logout}
                </button>
              </div>
            )}
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-5xl p-4">
        <Outlet />
      </main>
    </div>
  );
}
