'use client';

import React, { useEffect, useState } from 'react';
import Card, { CardContent, CardHeader } from '@/components/Card';
import Badge from '@/components/Badge';
import { api } from '@/lib/api';
import type { UserPermissionsResponse } from '@/lib/types';

interface OrgItem {
  id: number;
  name: string;
  slug: string;
  max_users: number;
  max_teams: number;
  max_projects: number;
}

export default function AdminPage() {
  const [stats, setStats] = useState<Record<string, any>>({});
  const [orgs, setOrgs] = useState<OrgItem[]>([]);
  const [perms, setPerms] = useState<UserPermissionsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      api.get<any>('/api/v1/organizations').catch(() => null),
      api.get<any>('/api/v1/audit/logs/summary').catch(() => null),
      api.getMyPermissions().catch(() => null),
    ]).then(([orgData, auditData, permData]) => {
      if (!orgData && !auditData) {
        setError('Unable to load admin data. Ensure the backend is running.');
      } else {
        setStats({
          users: orgData?.total_users ?? '—',
          orgs: orgData?.total ?? '—',
          audit_logs: auditData?.total_logs ?? '—',
        });
        if (Array.isArray(orgData?.organizations)) {
          setOrgs(orgData.organizations);
        }
        if (permData) {
          setPerms(permData);
        }
      }
      setLoading(false);
    }).catch(() => {
      setError('Unable to load admin data. Ensure the backend is running.');
      setLoading(false);
    });
  }, []);

  const hasAdminAccess = !perms
    || perms.is_superuser
    || perms.organizations.some(
      (o) =>
        o.permissions.includes('organizations:read') ||
        o.permissions.includes('organizations:view') ||
        o.permissions.includes('users:manage') ||
        o.permissions.includes('audit:view'),
    );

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
        <>
          {!hasAdminAccess && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800">
              Limited access: your current role has read-only visibility across your own organization memberships.
            </div>
          )}
          <div className="grid gap-6 md:grid-cols-3">
            <Card elevated>
              <CardHeader><h2 className="text-lg font-semibold text-cyberdark-900">Users</h2></CardHeader>
              <CardContent>
                <p className="text-3xl font-bold text-cyberdark-900">{stats.users}</p>
                <p className="text-sm text-cyberdark-500">Organization members</p>
              </CardContent>
            </Card>

            <Card elevated>
              <CardHeader><h2 className="text-lg font-semibold text-cyberdark-900">Organizations</h2></CardHeader>
              <CardContent>
                <p className="text-3xl font-bold text-cyberdark-900">{stats.orgs}</p>
                <p className="text-sm text-cyberdark-500">Accessible organizations</p>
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

          {orgs.length > 0 && (
            <Card>
              <CardHeader>
                <h2 className="text-lg font-semibold text-cyberdark-900">Organizations</h2>
              </CardHeader>
              <CardContent className="p-0">
                <table className="w-full">
                  <thead>
                    <tr className="border-b border-cyberdark-200 bg-cyberdark-50">
                      <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Name</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Slug</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Limits</th>
                    </tr>
                  </thead>
                  <tbody>
                    {orgs.map((org) => (
                      <tr key={org.id} className="border-b border-cyberdark-100">
                        <td className="px-4 py-3 text-sm font-medium text-cyberdark-900">{org.name}</td>
                        <td className="px-4 py-3 text-sm text-cyberdark-500"><Badge size="sm">{org.slug}</Badge></td>
                        <td className="px-4 py-3 text-xs text-cyberdark-500">
                          {org.max_users} users · {org.max_teams} teams · {org.max_projects} projects
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
