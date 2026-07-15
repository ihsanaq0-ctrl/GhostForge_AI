'use client';

import React, { useEffect, useState } from 'react';
import Card, { CardContent, CardHeader } from '@/components/Card';
import { api } from '@/lib/api';

export default function AdminPage() {
  const [stats, setStats] = useState<Record<string, any>>({});
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api.get<any>('/api/v1/organizations').catch(() => null),
      api.get<any>('/api/v1/audit/logs/stats').catch(() => null),
    ]).then(([orgData, auditData]) => {
      setStats({
        users: orgData?.total_users ?? '—',
        orgs: orgData?.total ?? '—',
        audit_logs: auditData?.total_logs ?? '—',
      });
      setLoading(false);
    }).catch(() => setLoading(false));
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
