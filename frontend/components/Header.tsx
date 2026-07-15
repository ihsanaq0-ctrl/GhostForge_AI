'use client';

import React from 'react';
import Link from 'next/link';
import { api } from '@/lib/api';

const Header: React.FC = () => {
  const token = api.getToken();
  const isLoggedIn = !!token;

  return (
    <header className="sticky top-0 z-50 border-b border-cyberdark-200 bg-white/95 backdrop-blur supports-[backdrop-filter]:bg-white/60">
      <nav className="container flex items-center justify-between py-4">
        <Link
          href={isLoggedIn ? '/dashboard' : '/'}
          className="flex items-center space-x-2 text-xl font-bold text-ghostforge-600 transition-colors duration-200 hover:text-ghostforge-700"
        >
          <span className="text-2xl">👻</span>
          <span>GhostForge</span>
        </Link>

        {isLoggedIn && (
          <div className="flex items-center space-x-6">
            <Link
              href="/dashboard"
              className="text-sm font-medium text-cyberdark-600 transition-colors duration-200 hover:text-ghostforge-600"
            >
              Dashboard
            </Link>
            <Link
              href="/chat"
              className="text-sm font-medium text-cyberdark-600 transition-colors duration-200 hover:text-ghostforge-600"
            >
              AI Chat
            </Link>
            <Link
              href="/alerts"
              className="text-sm font-medium text-cyberdark-600 transition-colors duration-200 hover:text-ghostforge-600"
            >
              Alerts
            </Link>
            <Link
              href="/cases"
              className="text-sm font-medium text-cyberdark-600 transition-colors duration-200 hover:text-ghostforge-600"
            >
              Cases
            </Link>
            <Link
              href="/iocs"
              className="text-sm font-medium text-cyberdark-600 transition-colors duration-200 hover:text-ghostforge-600"
            >
              IOCs
            </Link>
            <Link
              href="/approvals"
              className="text-sm font-medium text-cyberdark-600 transition-colors duration-200 hover:text-ghostforge-600"
            >
              Approvals
            </Link>
            <Link
              href="/browser"
              className="text-sm font-medium text-cyberdark-600 transition-colors duration-200 hover:text-ghostforge-600"
            >
              Browser
            </Link>
            <button
              onClick={() => {
                api.setToken(null);
                window.location.href = '/login';
              }}
              className="text-sm font-medium text-cybered-600 transition-colors duration-200 hover:text-cybered-700"
            >
              Logout
            </button>
          </div>
        )}
      </nav>
    </header>
  );
};

export default Header;
