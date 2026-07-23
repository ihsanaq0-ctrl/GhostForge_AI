'use client';

import React, { useEffect, useState } from 'react';
import Card, { CardContent, CardHeader } from '@/components/Card';
import { api } from '@/lib/api';

export default function AdminPage() {
  const [stats, setStats] = useState<Record<string, any>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      api.get<any>('/api/v1/organizations').catch(() => null),
      api.get<any>('/api/v1/audit/logs/stats').catch(() => null),
    ]).then(([orgData, auditData]) => {
      if (!orgData && !auditData) {
        setError('Unable to load admin data. Ensure the backend is running.');
      } else {
        setStats({
          users: orgData?.total_users ?? '—',
          orgs: orgData?.total ?? '—',
          audit_logs: auditData?.total_logs ?? '—',
        });
      }
      setLoading(false);
    }).catch(() => {
      setError('Unable to load admin data. Ensure the backend is running.');
      setLoading(false);
    });
  }, []);

  return (
    <div className="container py-8 space-y-6">
      <div>
        <h1 className="text-3xl font-bold text-cyberdark-900">Administration</h1>
        <p className="text-cyberdark-500 mt-1">User, organization, and system management</p>
      </div>

      {loading ? (
        <div className="grid gap-6 md:grid-cols-3">
          {Array.from({length: 3}).map((_, i) => (
            <div key={i} className="h-32 animate-pulse rounded-lg bg-cyberdark-100" />
          ))}
        </div>
      ) : error ? (
        <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-center">
          <p className="text-lg font-medium text-red-800">Connection Error</p>
          <p className="mt-1 text-sm text-red-600">{error}</p>
          <button
            onClick={() => window.location.reload()}
            className="mt-4 rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700"
          >
            Retry
          </button>
        </div>
      ) : (
        <div className="grid gap-6 md:grid-cols-3">
          <Card elevated>
            <CardHeader><h2 className="text-lg font-semibold text-cyberdark-900">Users</h2></CardHeader>
            <CardContent>
              <p className="text-3xl font-bold text-cyberdark-900">{stats.users}</p>
              <p className="text-sm text-cyberdark-500">Active users</p>
            </CardContent>
          </Card>

          <Card elevated>
            <CardHeader><h2 className="text-lg font-semibold text-cyberdark-900">Organizations</h2></CardHeader>
            <CardContent>
              <p className="text-3xl font-bold text-cyberdark-900">{stats.orgs}</p>
              <p className="text-sm text-cyberdark-500">Active organizations</p>
            </CardContent>
          </Card>

          <Card elevated>
            <CardHeader><h2 className="text-lg font-semibold text-cyberdark-900">Audit Logs</h2></CardHeader>
            <CardContent>
              <p className="text-3xl font-bold text-cyberdark-900">{stats.audit_logs}</p>
              <p className="text-sm text-cyberdark-500">Total entries</p>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
