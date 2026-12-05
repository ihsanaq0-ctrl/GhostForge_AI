'use client';

import React from 'react';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { api } from '@/lib/api';
import { useTheme } from '@/components/ThemeProvider';

const NAV_LINKS = [
  { href: '/dashboard', label: 'Dashboard' },
  { href: '/chat', label: 'AI Chat' },
  { href: '/alerts', label: 'Alerts' },
  { href: '/cases', label: 'Cases' },
  { href: '/iocs', label: 'IOCs' },
  { href: '/approvals', label: 'Approvals' },
  { href: '/agents', label: 'Agents' },
  { href: '/knowledge-graph', label: 'Graph' },
  { href: '/orchestration', label: 'Tasks' },
  { href: '/red-team/campaigns', label: 'Red Team' },
  { href: '/browser', label: 'Browser' },
  { href: '/admin', label: 'Admin' },
];

const Header: React.FC = () => {
  const [isLoggedIn, setIsLoggedIn] = React.useState(false);
  const [loggingOut, setLoggingOut] = React.useState(false);
  const { theme, toggle } = useTheme();
  const pathname = usePathname();
  const router = useRouter();

  React.useEffect(() => {
    const syncAuth = () => {
      const token = api.getToken();
      setIsLoggedIn(Boolean(token && !api.isTokenExpired(token)));
    };
    syncAuth();
    window.addEventListener('ghostforge-auth-change', syncAuth);
    window.addEventListener('storage', syncAuth);
    return () => {
      window.removeEventListener('ghostforge-auth-change', syncAuth);
      window.removeEventListener('storage', syncAuth);
    };
  }, [pathname]);

  const handleLogout = async () => {
    setLoggingOut(true);
    try {
      await api.logout();
      router.push('/login');
    } finally {
      setLoggingOut(false);
    }
  };

  return (
    <header className="sticky top-0 z-50 border-b border-cyberdark-200 dark:border-dark-muted bg-white/95 dark:bg-dark-base/95 backdrop-blur supports-[backdrop-filter]:bg-white/60 supports-[backdrop-filter]:dark:bg-dark-base/60">
      <nav className="container flex flex-wrap items-center justify-between gap-4 py-3">
        <Link
          href={isLoggedIn ? '/dashboard' : '/'}
          className="flex items-center space-x-2 text-xl font-bold text-ghostforge-600 transition-colors duration-200 hover:text-ghostforge-700"
        >
          <span className="text-2xl">👻</span>
          <span>GhostForge</span>
        </Link>

        <div className="flex flex-wrap items-center gap-3">
          {isLoggedIn && (
            <>
              {NAV_LINKS.map((item) => {
                const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={`text-sm font-medium transition-colors ${
                      active
                        ? 'text-ghostforge-600'
                        : 'text-cyberdark-600 dark:text-dark-secondary hover:text-ghostforge-600'
                    }`}
                  >
                    {item.label}
                  </Link>
                );
              })}
              <button
                onClick={handleLogout}
                disabled={loggingOut}
                className="text-sm font-medium text-cybered-600 transition-colors hover:text-cybered-700 disabled:opacity-50"
              >
                {loggingOut ? 'Logging out...' : 'Logout'}
              </button>
            </>
          )}
          <button
            onClick={toggle}
            aria-label={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}
            className="rounded-lg border border-cyberdark-200 dark:border-dark-muted px-2 py-1 text-sm text-cyberdark-500 dark:text-dark-muted hover:bg-cyberdark-100 dark:hover:bg-dark-hover transition-colors"
            title={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}
          >
            {theme === 'light' ? '🌙' : '☀️'}
          </button>
        </div>
      </nav>
    </header>
  );
};

export default Header;
