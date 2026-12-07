'use client';

import React, { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import Card, { CardContent, CardHeader } from '@/components/Card';
import Badge from '@/components/Badge';
import Button from '@/components/Button';
import { api } from '@/lib/api';
import { STATUS_COLORS, SEVERITY_COLORS } from '@/lib/constants';
import type {
  AgentInfo,
  AlertPaginatedResponse,
  AlertStatsResponse,
  ApprovalStatsResponse,
  CaseStatsResponse,
  IOCStatsResponse,
} from '@/lib/types';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

interface ServiceHealthItem {
  status: string;
  details?: string;
}

interface HealthSummary {
  status: string;
  version: string;
  services: Record<string, ServiceHealthItem>;
}

export default function DashboardPage() {
  const [alertStats, setAlertStats] = useState<AlertStatsResponse | null>(null);
  const [caseStats, setCaseStats] = useState<CaseStatsResponse | null>(null);
  const [iocStats, setIocStats] = useState<IOCStatsResponse | null>(null);
  const [approvalStats, setApprovalStats] = useState<ApprovalStatsResponse | null>(null);
  const [recentAlerts, setRecentAlerts] = useState<AlertPaginatedResponse | null>(null);
  const [health, setHealth] = useState<HealthSummary | null>(null);
  const [agents, setAgents] = useState<AgentInfo[]>([]);
  const [orchStats, setOrchStats] = useState<Record<string, number> | null>(null);
  const [loading, setLoading] = useState(true);
  const [simulating, setSimulating] = useState(false);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = useCallback(() => {
    setError(null);
    return Promise.all([
      api.get<AlertStatsResponse>('/api/v1/alerts/summary').catch(() => null),
      api.get<CaseStatsResponse>('/api/v1/cases/summary').catch(() => null),
      api.get<IOCStatsResponse>('/api/v1/iocs/summary').catch(() => null),
      api.get<ApprovalStatsResponse>('/api/v1/approvals/summary').catch(() => null),
      api.get<AlertPaginatedResponse>('/api/v1/alerts?limit=5').catch(() => null),
      api.get<HealthSummary>('/api/v1/health').catch(() => null),
      api.get<{ agents: AgentInfo[]; total: number }>('/api/v1/agents').catch(() => null),
      api.get<Record<string, number>>('/api/v1/orchestration/summary').catch(() => null),
    ])
      .then(([as, cs, is, ap, ra, hl, ag, os]) => {
        setAlertStats(as);
        setCaseStats(cs);
        setIocStats(is);
        setApprovalStats(ap);
        setRecentAlerts(ra);
        setHealth(hl);
        setAgents(ag?.agents ?? []);
        setOrchStats(os);
        if (!as && !cs && !is && !ap && !ra) {
          setError('Unable to load dashboard data. Ensure the backend is running.');
        }
      })
      .catch(() => {
        setError('Unable to load dashboard data. Ensure the backend is running.');
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  const handleIngestSample = async () => {
    setSimulating(true);
    setActionMsg(null);
    try {
      const sampleId = `demo-${Date.now()}`;
      await api.post('/api/v1/alerts/ingest', {
        alerts: [
          {
            source: 'wazuh',
            source_id: sampleId,
            timestamp: new Date().toISOString(),
            severity: 'high',
            title: 'Suspicious Encoded PowerShell Execution',
            description:
              'Detected powershell.exe invoked with -EncodedCommand from user workstation.',
            event_data: {
              host: 'workstation-01',
              process_name: 'powershell.exe',
              user: 'analyst',
            },
            mitre_tactics: ['Execution'],
            mitre_techniques: ['T1059.001'],
          },
        ],
      });
      setActionMsg('Sample Wazuh alert ingested cleanly.');
      await loadDashboard();
    } catch (err: any) {
      setActionMsg(err?.message || 'Failed to ingest sample alert.');
    } finally {
      setSimulating(false);
    }
  };

  if (loading) {
    return (
      <div className="container py-8">
        <div className="flex items-center justify-center py-20">
          <div className="h-8 w-8 animate-spin rounded-full border-4 border-ghostforge-200 border-t-ghostforge-600" />
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="container py-8">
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
      </div>
    );
  }

  const severityEntries = Object.entries(alertStats?.by_severity || {}).filter(([, v]) => v > 0);
  const caseStatusEntries = Object.entries(caseStats?.by_status || {}).filter(([, v]) => v > 0);
  const totalTasks = orchStats
    ? Number(orchStats.total_tasks ?? Object.values(orchStats).reduce((a, b) => a + Number(b || 0), 0))
    : 0;
  const healthyAgents = agents.filter((a) => a.healthy).length;

  return (
    <div className="container py-8 space-y-8">
      {/* Header + Quick Controls */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-3xl font-bold text-cyberdark-900">Security Operations Center</h1>
            {health && (
              <Badge variant={health.status === 'healthy' ? 'success' : 'warning'} size="sm">
                Platform: {health.status}
              </Badge>
            )}
          </div>
          <p className="text-cyberdark-500 mt-1">
            Real-time purple-team telemetry, AI agent readiness, and incident triage
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button onClick={handleIngestSample} disabled={simulating} variant="outline" size="sm">
            {simulating ? 'Ingesting…' : '+ Simulate Sample Alert'}
          </Button>
          <Link
            href="/chat"
            className="inline-flex items-center rounded-lg bg-ghostforge-600 px-4 py-2 text-sm font-medium text-white hover:bg-ghostforge-700 transition-colors"
          >
            Launch AI Assistant
          </Link>
        </div>
      </div>

      {actionMsg && (
        <div className="rounded-lg border border-ghostforge-300 dark:border-ghostforge-700 bg-ghostforge-50 dark:bg-ghostforge-950/40 px-4 py-2.5 text-sm text-ghostforge-800 dark:text-ghostforge-200 flex items-center justify-between">
          <span>{actionMsg}</span>
          <button
            onClick={() => setActionMsg(null)}
            className="text-xs underline opacity-80 hover:opacity-100"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Primary KPI Grid */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        <Link href="/alerts" className="block">
          <Card className="h-full">
            <CardContent>
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-xs font-medium uppercase tracking-wide text-cyberdark-500">Alerts</p>
                  <p className="mt-1 text-3xl font-bold text-cyberdark-900">{alertStats?.total ?? 0}</p>
                </div>
                <span className="text-2xl">🔔</span>
              </div>
              <p className="mt-2 text-xs text-cyberdark-400">
                {severityEntries.length > 0
                  ? `${severityEntries.length} active severities`
                  : 'Click to ingest or triage'}
              </p>
            </CardContent>
          </Card>
        </Link>

        <Link href="/cases" className="block">
          <Card className="h-full">
            <CardContent>
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-xs font-medium uppercase tracking-wide text-cyberdark-500">Active Cases</p>
                  <p className="mt-1 text-3xl font-bold text-cyberdark-900">{caseStats?.active_cases ?? 0}</p>
                </div>
                <span className="text-2xl">📋</span>
              </div>
              <p className="mt-2 text-xs text-cyberdark-400">{caseStats?.total ?? 0} total cases</p>
            </CardContent>
          </Card>
        </Link>

        <Link href="/iocs" className="block">
          <Card className="h-full">
            <CardContent>
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-xs font-medium uppercase tracking-wide text-cyberdark-500">Threat IOCs</p>
                  <p className="mt-1 text-3xl font-bold text-cyberdark-900">{iocStats?.total ?? 0}</p>
                </div>
                <span className="text-2xl">🎯</span>
              </div>
              <p className="mt-2 text-xs text-cyberdark-400">{iocStats?.total_correlations ?? 0} correlations</p>
            </CardContent>
          </Card>
        </Link>

        <Link href="/approvals" className="block">
          <Card className="h-full">
            <CardContent>
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-xs font-medium uppercase tracking-wide text-cyberdark-500">Approvals</p>
                  <p className="mt-1 text-3xl font-bold text-cyberdark-900">{approvalStats?.pending ?? 0}</p>
                </div>
                <span className="text-2xl">✅</span>
              </div>
              <p className="mt-2 text-xs text-cyberdark-400">
                {approvalStats?.approval_rate != null
                  ? `${approvalStats.approval_rate}% approval rate`
                  : 'Pending review'}
              </p>
            </CardContent>
          </Card>
        </Link>

        <Link href="/agents" className="block">
          <Card className="h-full">
            <CardContent>
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-xs font-medium uppercase tracking-wide text-cyberdark-500">AI Agents</p>
                  <p className="mt-1 text-3xl font-bold text-cyberdark-900">{agents.length}</p>
                </div>
                <span className="text-2xl">🤖</span>
              </div>
              <p className="mt-2 text-xs text-cyberdark-400">
                {agents.length > 0 ? `${healthyAgents} healthy online` : 'View agent registry'}
              </p>
            </CardContent>
          </Card>
        </Link>

        <Link href="/orchestration" className="block">
          <Card className="h-full">
            <CardContent>
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-xs font-medium uppercase tracking-wide text-cyberdark-500">Tasks</p>
                  <p className="mt-1 text-3xl font-bold text-cyberdark-900">{totalTasks}</p>
                </div>
                <span className="text-2xl">⚡</span>
              </div>
              <p className="mt-2 text-xs text-cyberdark-400">Orchestration runs</p>
            </CardContent>
          </Card>
        </Link>
      </div>

      {/* Infrastructure Health & Agent Readiness */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-cyberdark-900">Infrastructure Health</h2>
              {health && <span className="text-xs text-cyberdark-400">v{health.version}</span>}
            </div>
          </CardHeader>
          <CardContent>
            {health ? (
              <div className="grid gap-3 sm:grid-cols-3">
                {Object.entries(health.services).map(([svc, info]) => (
                  <div
                    key={svc}
                    className="rounded-lg border border-cyberdark-200 bg-cyberdark-50 p-3 flex flex-col justify-between"
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-medium capitalize text-cyberdark-900">{svc}</span>
                      <Badge variant={info.status === 'healthy' ? 'success' : 'error'} size="sm">
                        {info.status}
                      </Badge>
                    </div>
                    {info.details && (
                      <p className="mt-1.5 text-xs text-cyberdark-500 truncate">{info.details}</p>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-cyberdark-500">Health telemetry unavailable.</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-cyberdark-900">Registered AI Agents</h2>
              <Link href="/agents" className="text-sm text-ghostforge-500 hover:text-ghostforge-400">
                Manage &rarr;
              </Link>
            </div>
          </CardHeader>
          <CardContent>
            {agents.length > 0 ? (
              <div className="flex flex-wrap gap-2">
                {agents.map((ag) => (
                  <div
                    key={ag.name}
                    className="inline-flex items-center gap-2 rounded-lg border border-cyberdark-200 bg-cyberdark-50 px-3 py-1.5 text-xs"
                  >
                    <span
                      className={`h-2 w-2 rounded-full ${ag.healthy ? 'bg-green-500' : 'bg-red-500'}`}
                    />
                    <span className="font-medium text-cyberdark-900">{ag.name}</span>
                    <span className="text-cyberdark-400">({ag.agent_type})</span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-cyberdark-500">
                Agent status hidden or not loaded — check role permissions on <Link href="/agents" className="underline">Agents</Link>.
              </p>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Recent alerts */}
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold text-cyberdark-900">Recent Alerts</h2>
            <Link href="/alerts" className="text-sm text-ghostforge-500 hover:text-ghostforge-400">
              View all &rarr;
            </Link>
          </div>
        </CardHeader>
        <CardContent className="p-0">
          {recentAlerts && recentAlerts.alerts.length > 0 ? (
            <div className="overflow-x-auto">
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
                        <Link href={`/alerts?id=${alert.id}`} className="hover:text-ghostforge-500">
                          {alert.title}
                        </Link>
                      </td>
                      <td className="px-4 py-3 text-sm text-cyberdark-500">{alert.source}</td>
                      <td className="px-4 py-3">
                        <Badge variant={STATUS_COLORS[alert.status] || 'default'} size="sm">
                          {alert.status}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 text-sm text-cyberdark-400">
                        {new Date(alert.created_at).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="px-6 py-8 text-center">
              <p className="text-sm text-cyberdark-500">
                No security alerts in this workspace yet. Click <strong>+ Simulate Sample Alert</strong> above or ingest from your SIEM/EDR.
              </p>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Charts section */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <h2 className="text-lg font-semibold text-cyberdark-900">Alert Severity Distribution</h2>
          </CardHeader>
          <CardContent>
            {severityEntries.length > 0 ? (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={severityEntries.map(([name, value]) => ({ name, value }))}
                      cx="50%"
                      cy="50%"
                      innerRadius={60}
                      outerRadius={90}
                      paddingAngle={2}
                      dataKey="value"
                      label={({ name, value }) => `${name}: ${value}`}
                      labelLine={{ strokeWidth: 1 }}
                    >
                      {severityEntries.map(([sev]) => {
                        const colorMap: Record<string, string> = {
                          critical: '#ef4444',
                          high: '#f97316',
                          medium: '#eab308',
                          low: '#3b82f6',
                          info: '#8b5cf6',
                        };
                        return <Cell key={sev} fill={colorMap[sev] || '#9d5cff'} />;
                      })}
                    </Pie>
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#1a1a26',
                        borderColor: '#3a3a53',
                        borderRadius: '8px',
                        color: '#f3f4f8',
                      }}
                    />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <div className="flex h-52 flex-col items-center justify-center rounded-lg border border-dashed border-cyberdark-200 text-center px-4">
                <p className="text-sm font-medium text-cyberdark-700">No alert data to chart yet</p>
                <p className="mt-1 text-xs text-cyberdark-400">
                  Ingest an alert to visualize Critical / High / Medium / Low breakdown.
                </p>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <h2 className="text-lg font-semibold text-cyberdark-900">Case Status Breakdown</h2>
          </CardHeader>
          <CardContent>
            {caseStatusEntries.length > 0 ? (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={caseStatusEntries.map(([name, value]) => ({ name, value }))}
                    margin={{ top: 5, right: 20, left: 0, bottom: 5 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#3a3a53" strokeOpacity={0.35} />
                    <XAxis dataKey="name" tick={{ fontSize: 12, fill: '#969db8' }} />
                    <YAxis tick={{ fontSize: 12, fill: '#969db8' }} allowDecimals={false} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#1a1a26',
                        borderColor: '#3a3a53',
                        borderRadius: '8px',
                        color: '#f3f4f8',
                      }}
                    />
                    <Bar dataKey="value" radius={[4, 4, 0, 0]}>
                      {caseStatusEntries.map((_, idx) => (
                        <Cell key={idx} fill={['#9d5cff', '#22c55e', '#ef4444', '#eab308', '#3b82f6'][idx % 5]} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <div className="flex h-52 flex-col items-center justify-center rounded-lg border border-dashed border-cyberdark-200 text-center px-4">
                <p className="text-sm font-medium text-cyberdark-700">No investigation cases yet</p>
                <p className="mt-1 text-xs text-cyberdark-400">
                  Escalate an alert or <Link href="/cases" className="text-ghostforge-500 underline">create a case</Link> to track incident status.
                </p>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Quick actions */}
      <Card>
        <CardHeader>
          <h2 className="text-lg font-semibold text-cyberdark-900">Quick Actions</h2>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-3">
          <Link href="/alerts" className="rounded-lg border border-cyberdark-200 px-4 py-2 text-sm font-medium text-cyberdark-700 hover:border-ghostforge-500 hover:text-ghostforge-500 transition-colors">
            Browse Alerts
          </Link>
          <Link href="/cases" className="rounded-lg border border-cyberdark-200 px-4 py-2 text-sm font-medium text-cyberdark-700 hover:border-ghostforge-500 hover:text-ghostforge-500 transition-colors">
            View Cases
          </Link>
          <Link href="/iocs" className="rounded-lg border border-cyberdark-200 px-4 py-2 text-sm font-medium text-cyberdark-700 hover:border-ghostforge-500 hover:text-ghostforge-500 transition-colors">
            Threat Intel
          </Link>
          <Link href="/approvals" className="rounded-lg border border-cyberdark-200 px-4 py-2 text-sm font-medium text-cyberdark-700 hover:border-ghostforge-500 hover:text-ghostforge-500 transition-colors">
            Approvals
          </Link>
          <Link href="/knowledge-graph" className="rounded-lg border border-cyberdark-200 px-4 py-2 text-sm font-medium text-cyberdark-700 hover:border-ghostforge-500 hover:text-ghostforge-500 transition-colors">
            Knowledge Graph
          </Link>
          <Link href="/audit" className="rounded-lg border border-cyberdark-200 px-4 py-2 text-sm font-medium text-cyberdark-700 hover:border-ghostforge-500 hover:text-ghostforge-500 transition-colors">
            Audit Log
          </Link>
        </CardContent>
      </Card>
    </div>
  );
}
