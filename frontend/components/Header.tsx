'use client';

import React from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';
import { useTheme } from '@/components/ThemeProvider';

const Header: React.FC = () => {
  const token = api.getToken();
  const isLoggedIn = !!token;
  const { theme, toggle } = useTheme();

  return (
    <header className="sticky top-0 z-50 border-b border-cyberdark-200 dark:border-dark-muted bg-white/95 dark:bg-dark-base/95 backdrop-blur supports-[backdrop-filter]:bg-white/60 supports-[backdrop-filter]:dark:bg-dark-base/60">
      <nav className="container flex items-center justify-between py-4">
        <Link
          href={isLoggedIn ? '/dashboard' : '/'}
          className="flex items-center space-x-2 text-xl font-bold text-ghostforge-600 transition-colors duration-200 hover:text-ghostforge-700"
        >
          <span className="text-2xl">👻</span>
          <span>GhostForge</span>
        </Link>

        {isLoggedIn && (
          <div className="flex items-center space-x-4">
            <Link href="/dashboard" className="text-sm font-medium text-cyberdark-600 dark:text-dark-secondary hover:text-ghostforge-600 transition-colors">Dashboard</Link>
            <Link href="/chat" className="text-sm font-medium text-cyberdark-600 dark:text-dark-secondary hover:text-ghostforge-600 transition-colors">AI Chat</Link>
            <Link href="/alerts" className="text-sm font-medium text-cyberdark-600 dark:text-dark-secondary hover:text-ghostforge-600 transition-colors">Alerts</Link>
            <Link href="/cases" className="text-sm font-medium text-cyberdark-600 dark:text-dark-secondary hover:text-ghostforge-600 transition-colors">Cases</Link>
            <Link href="/approvals" className="text-sm font-medium text-cyberdark-600 dark:text-dark-secondary hover:text-ghostforge-600 transition-colors">Approvals</Link>
            <Link href="/browser" className="text-sm font-medium text-cyberdark-600 dark:text-dark-secondary hover:text-ghostforge-600 transition-colors">Browser</Link>

            <button onClick={toggle}
              className="rounded-lg border border-cyberdark-200 dark:border-dark-muted px-2 py-1 text-sm text-cyberdark-500 dark:text-dark-muted hover:bg-cyberdark-100 dark:hover:bg-dark-hover transition-colors"
              title={`Switch to ${theme === 'light' ? 'dark' : 'light'} mode`}>
              {theme === 'light' ? '🌙' : '☀️'}
            </button>

            <button onClick={() => { api.setToken(null); window.location.href = '/login'; }}
              className="text-sm font-medium text-cybered-600 transition-colors hover:text-cybered-700">
              Logout
            </button>
          </div>
        )}
      </nav>
    </header>
  );
};

export default Header;
