'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { api } from '@/lib/api';

export function AuthGuard({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [authorized, setAuthorized] = useState(false);

  useEffect(() => {
    let cancelled = false;

    const verifyAuth = async () => {
      const token = api.getToken();
      if (token && !api.isTokenExpired(token)) {
        if (!cancelled) setAuthorized(true);
        return;
      }

      if (api.getRefreshToken()) {
        const refreshed = await api.refreshSession();
        if (refreshed && !api.isTokenExpired(refreshed)) {
          if (!cancelled) setAuthorized(true);
          return;
        }
      }

      api.setToken(null);
      if (!cancelled) {
        setAuthorized(false);
        router.replace('/login');
      }
    };

    void verifyAuth();
    return () => {
      cancelled = true;
    };
  }, [router]);

  if (!authorized) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center">
        <div className="h-8 w-8 animate-spin rounded-full border-4 border-cyberblue-200 border-t-cyberblue-600" />
      </div>
    );
  }

  return <>{children}</>;
}
