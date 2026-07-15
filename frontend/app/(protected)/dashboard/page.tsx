'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import Card, { CardContent, CardHeader } from '@/components/Card';
import Badge from '@/components/Badge';
import { api } from '@/lib/api';
import { STATUS_COLORS, SEVERITY_COLORS } from '@/lib/constants';
import type { AlertStatsResponse, CaseStatsResponse, IOCStatsResponse, ApprovalStatsResponse, AlertPaginatedResponse } from '@/lib/types';

export default function DashboardPage() {
  const [alertStats, setAlertStats] = useState<AlertStatsResponse | null>(null);
  const [caseStats, setCaseStats] = useState<CaseStatsResponse | null>(null);
  const [iocStats, setIocStats] = useState<IOCStatsResponse | null>(null);
  const [approvalStats, setApprovalStats] = useState<ApprovalStatsResponse | null>(null);
  const [recentAlerts, setRecentAlerts] = useState<AlertPaginatedResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api.get<AlertStatsResponse>('/api/v1/alerts/stats/overview').catch(() => null),
      api.get<CaseStatsResponse>('/api/v1/cases/stats/overview').catch(() => null),
      api.get<IOCStatsResponse>('/api/v1/iocs/stats/overview').catch(() => null),
      api.get<ApprovalStatsResponse>('/api/v1/approvals/stats/overview').catch(() => null),
      api.get<AlertPaginatedResponse>('/api/v1/alerts?limit=5').catch(() => null),
    ]).then(([as, cs, is, ap, ra]) => {
      setAlertStats(as);
      setCaseStats(cs);
      setIocStats(is);
      setApprovalStats(ap);
      setRecentAlerts(ra);
    }).finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="container py-8">
        <div className="flex items-center justify-center py-20">
          <div className="h-8 w-8 animate-spin rounded-full border-4 border-ghostforge-200 border-t-ghostforge-600" />
        </div>
      </div>
    );
  }

  return (
    <div className="container py-8 space-y-8">
      <div>
        <h1 className="text-3xl font-bold text-cyberdark-900">Dashboard</h1>
        <p className="text-cyberdark-500 mt-1">Security operations overview</p>
      </div>

      {/* Stat cards row */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        <Link href="/alerts" className="block">
          <Card>
            <CardContent>
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm text-cyberdark-500">Total Alerts</p>
                  <p className="text-3xl font-bold text-cyberdark-900">{alertStats?.total ?? 0}</p>
                </div>
                <div className="text-3xl">🔔</div>
              </div>
              {alertStats && (
                <div className="mt-3 flex gap-2 text-xs">
                  {Object.entries(alertStats.by_severity).map(([sev, count]) => (
                    <Badge key={sev} variant={SEVERITY_COLORS[sev] as 'error' | 'warning' | 'info' | 'default'}>
                      {sev}: {count}
                    </Badge>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </Link>

        <Link href="/cases" className="block">
          <Card>
            <CardContent>
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm text-cyberdark-500">Active Cases</p>
                  <p className="text-3xl font-bold text-cyberdark-900">{caseStats?.active_cases ?? 0}</p>
                </div>
                <div className="text-3xl">📋</div>
              </div>
              <p className="mt-3 text-xs text-cyberdark-400">{caseStats?.total ?? 0} total cases</p>
            </CardContent>
          </Card>
        </Link>

        <Link href="/iocs" className="block">
          <Card>
            <CardContent>
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm text-cyberdark-500">Total IOCs</p>
                  <p className="text-3xl font-bold text-cyberdark-900">{iocStats?.total ?? 0}</p>
                </div>
                <div className="text-3xl">🎯</div>
              </div>
              <p className="mt-3 text-xs text-cyberdark-400">{iocStats?.total_correlations ?? 0} correlations</p>
            </CardContent>
          </Card>
        </Link>

        <Link href="/approvals" className="block">
          <Card>
            <CardContent>
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm text-cyberdark-500">Pending Approvals</p>
                  <p className="text-3xl font-bold text-cyberdark-900">{approvalStats?.pending ?? 0}</p>
                </div>
                <div className="text-3xl">✅</div>
              </div>
              {approvalStats?.approval_rate != null && (
                <p className="mt-3 text-xs text-cyberdark-400">{approvalStats.approval_rate}% approval rate</p>
              )}
            </CardContent>
          </Card>
        </Link>
      </div>

      {/* Status breakdowns */}
      <div className="grid gap-6 lg:grid-cols-2">
        {caseStats && (
          <Card>
            <CardHeader>
              <h2 className="text-lg font-semibold text-cyberdark-900">Case Status</h2>
            </CardHeader>
            <CardContent>
              <div className="space-y-3">
                {Object.entries(caseStats.by_status).map(([status, count]) => (
                  <div key={status} className="flex items-center justify-between">
                    <Badge variant={STATUS_COLORS[status] || 'default'}>{status}</Badge>
                    <span className="font-semibold text-cyberdark-900">{count}</span>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        )}

        {alertStats && (
          <Card>
            <CardHeader>
              <h2 className="text-lg font-semibold text-cyberdark-900">Alert Severity</h2>
            </CardHeader>
            <CardContent>
              <div className="space-y-3">
                {Object.entries(alertStats.by_severity).map(([sev, count]) => (
                  <div key={sev} className="flex items-center justify-between">
                    <Badge variant={SEVERITY_COLORS[sev] as 'error' | 'warning' | 'info' | 'default'}>{sev}</Badge>
                    <span className="font-semibold text-cyberdark-900">{count}</span>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        )}
      </div>

      {/* Recent alerts */}
      {recentAlerts && recentAlerts.alerts.length > 0 && (
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-cyberdark-900">Recent Alerts</h2>
              <Link href="/alerts" className="text-sm text-ghostforge-600 hover:text-ghostforge-700">
                View all &rarr;
              </Link>
            </div>
          </CardHeader>
          <CardContent className="p-0">
            <table className="w-full">
              <thead>
                <tr className="border-b border-cyberdark-200 bg-cyberdark-50">
                  <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Severity</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Title</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Source</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Status</th>
                  <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Time</th>
                </tr>
              </thead>
              <tbody>
                {recentAlerts.alerts.map((alert) => (
                  <tr key={alert.id} className="border-b border-cyberdark-100 hover:bg-cyberdark-50">
                    <td className="px-4 py-3">
                      <Badge variant={SEVERITY_COLORS[alert.severity] as 'error' | 'warning' | 'info' | 'default'}>
                        {alert.severity}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 text-sm font-medium text-cyberdark-900">
                      <Link href={`/alerts?id=${alert.id}`} className="hover:text-ghostforge-600">
                        {alert.title}
                      </Link>
                    </td>
                    <td className="px-4 py-3 text-sm text-cyberdark-500">{alert.source}</td>
                    <td className="px-4 py-3">
                      <Badge variant={STATUS_COLORS[alert.status] || 'default'} size="sm">{alert.status}</Badge>
                    </td>
                    <td className="px-4 py-3 text-sm text-cyberdark-400">
                      {new Date(alert.created_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}

      {/* Quick actions */}
      <Card>
        <CardHeader>
          <h2 className="text-lg font-semibold text-cyberdark-900">Quick Actions</h2>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-3">
          <Link href="/alerts" className="rounded-lg border border-cyberdark-200 px-4 py-2 text-sm font-medium text-cyberdark-700 hover:border-ghostforge-500 hover:text-ghostforge-600 transition-colors">
            Browse Alerts
          </Link>
          <Link href="/cases" className="rounded-lg border border-cyberdark-200 px-4 py-2 text-sm font-medium text-cyberdark-700 hover:border-ghostforge-500 hover:text-ghostforge-600 transition-colors">
            View Cases
          </Link>
          <Link href="/iocs" className="rounded-lg border border-cyberdark-200 px-4 py-2 text-sm font-medium text-cyberdark-700 hover:border-ghostforge-500 hover:text-ghostforge-600 transition-colors">
            Threat Intel
          </Link>
          <Link href="/approvals" className="rounded-lg border border-cyberdark-200 px-4 py-2 text-sm font-medium text-cyberdark-700 hover:border-ghostforge-500 hover:text-ghostforge-600 transition-colors">
            Approvals
          </Link>
        </CardContent>
      </Card>
    </div>
  );
}
