'use client';

import React, { Suspense, useEffect, useState, useCallback } from 'react';
import { useSearchParams } from 'next/navigation';
import Card, { CardContent } from '@/components/Card';
import Badge from '@/components/Badge';
import Button from '@/components/Button';
import { api } from '@/lib/api';
import { SEVERITY_COLORS, STATUS_COLORS } from '@/lib/constants';
import type { AlertPaginatedResponse, AlertDetailResponse, AlertStatsResponse } from '@/lib/types';

function AlertsPageInner() {
  const searchParams = useSearchParams();
  const initialIdParam = searchParams.get('id');
  const [data, setData] = useState<AlertPaginatedResponse | null>(null);
  const [stats, setStats] = useState<AlertStatsResponse | null>(null);
  const [selected, setSelected] = useState<AlertDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [filter, setFilter] = useState('');
  const [error, setError] = useState('');

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [alerts, alertStats] = await Promise.all([
        api.get<AlertPaginatedResponse>(`/api/v1/alerts?limit=20&page=${page}${filter ? `&status=${filter}` : ''}`),
        api.get<AlertStatsResponse>('/api/v1/alerts/summary'),
      ]);
      setData(alerts);
      setStats(alertStats);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to load alerts');
    } finally {
      setLoading(false);
    }
  }, [page, filter]);

  useEffect(() => { fetchData(); }, [fetchData]);

  const loadDetail = useCallback(async (id: number) => {
    try {
      const detail = await api.get<AlertDetailResponse>(`/api/v1/alerts/${id}`);
      setSelected(detail);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : `Failed to load alert #${id}`);
    }
  }, []);

  useEffect(() => {
    if (initialIdParam) {
      const parsedId = Number(initialIdParam);
      if (Number.isInteger(parsedId) && parsedId > 0) {
        void loadDetail(parsedId);
      }
    }
  }, [initialIdParam, loadDetail]);

  useEffect(() => {
    if (!selected) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setSelected(null);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [selected]);

  return (
    <div className="container py-8 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-cyberdark-900">Alerts</h1>
          <p className="text-cyberdark-500 mt-1">Security event management</p>
        </div>
        <Button onClick={() => { setSelected(null); setFilter(''); setPage(1); }} variant="outline">Refresh</Button>
      </div>

      {loading ? (
        <div className="space-y-4">
          <div className="grid gap-4 md:grid-cols-4">
            {Array.from({length: 4}).map((_, i) => (
              <div key={i} className="h-24 animate-pulse rounded-xl bg-cyberdark-200" />
            ))}
          </div>
          {Array.from({length: 5}).map((_, i) => (
            <div key={i} className="h-16 animate-pulse rounded-lg bg-cyberdark-100" />
          ))}
        </div>
      ) : (
        <>
          {stats && (
            <div className="flex flex-wrap gap-2">
              <button onClick={() => { setFilter(''); setPage(1); }}
                className={`rounded-full px-3 py-1 text-xs font-medium transition-colors ${!filter ? 'bg-ghostforge-100 text-ghostforge-700' : 'bg-cyberdark-100 text-cyberdark-600 hover:bg-cyberdark-200'}`}>
                All ({stats.total})
              </button>
              {Object.entries(stats.by_status).map(([status, count]) => (
                <button key={status} onClick={() => { setFilter(status); setPage(1); }}
                  className={`rounded-full px-3 py-1 text-xs font-medium transition-colors ${filter === status ? 'bg-ghostforge-100 text-ghostforge-700' : 'bg-cyberdark-100 text-cyberdark-600 hover:bg-cyberdark-200'}`}>
                  {status} ({count})
                </button>
              ))}
            </div>
          )}

          {error && (
            <div className="rounded-lg bg-cybered-50 p-4 text-sm text-cybered-700">{error}</div>
          )}

          {data && data.alerts.length > 0 ? (
            <>
              <Card>
                <CardContent className="p-0">
                  <table className="w-full">
                    <thead>
                      <tr className="border-b border-cyberdark-200 bg-cyberdark-50">
                        <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Severity</th>
                        <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Title</th>
                        <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Source</th>
                        <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Status</th>
                        <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Time</th>
                        <th className="px-4 py-3"></th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.alerts.map((alert) => (
                        <tr key={alert.id} className="border-b border-cyberdark-100 hover:bg-cyberdark-50">
                          <td className="px-4 py-3">
                            <Badge variant={SEVERITY_COLORS[alert.severity] as 'error' | 'warning' | 'info' | 'default'}>
                              {alert.severity}
                            </Badge>
                          </td>
                          <td className="px-4 py-3 text-sm font-medium text-cyberdark-900">{alert.title}</td>
                          <td className="px-4 py-3 text-sm text-cyberdark-500">{alert.source}</td>
                          <td className="px-4 py-3">
                            <Badge variant={STATUS_COLORS[alert.status] || 'default'} size="sm">{alert.status}</Badge>
                          </td>
                          <td className="px-4 py-3 text-sm text-cyberdark-400">{new Date(alert.created_at).toLocaleString()}</td>
                          <td className="px-4 py-3">
                            <button onClick={() => loadDetail(alert.id)}
                              className="text-xs text-ghostforge-600 hover:text-ghostforge-700">
                              Detail
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </CardContent>
              </Card>

              {data.pages > 1 && (
                <div className="flex items-center justify-center gap-2">
                  <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage(p => p - 1)}>
                    Previous
                  </Button>
                  <span className="text-sm text-cyberdark-500">Page {data.page} of {data.pages}</span>
                  <Button size="sm" variant="outline" disabled={page >= data.pages} onClick={() => setPage(p => p + 1)}>
                    Next
                  </Button>
                </div>
              )}
            </>
          ) : (
            <Card>
              <CardContent className="py-12 text-center text-cyberdark-400">
                <p className="text-lg">No alerts found</p>
                <p className="text-sm mt-1">Ingest alerts via the API to populate this view</p>
              </CardContent>
            </Card>
          )}

          {selected && (
            <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-label="Alert detail">
              <div className="bg-black/30 flex-1" onClick={() => setSelected(null)} />
              <div className="w-full max-w-lg bg-white dark:bg-dark-card shadow-xl overflow-y-auto">
                <div className="border-b border-cyberdark-200 dark:border-dark-muted px-6 py-4 flex items-center justify-between">
                  <h2 className="text-lg font-semibold text-cyberdark-900 dark:text-dark-primary">Alert Detail</h2>
                  <button
                    onClick={() => setSelected(null)}
                    aria-label="Close alert detail"
                    className="text-cyberdark-400 hover:text-cyberdark-600 text-xl leading-none px-1"
                  >
                    &times;
                  </button>
                </div>
                <div className="p-6 space-y-4">
                  <div className="flex gap-2">
                    <Badge variant={SEVERITY_COLORS[selected.severity] as 'error' | 'warning' | 'info' | 'default'}>{selected.severity}</Badge>
                    <Badge variant={STATUS_COLORS[selected.status] || 'default'}>{selected.status}</Badge>
                  </div>
                  <div>
                    <h3 className="font-semibold text-cyberdark-900">{selected.title}</h3>
                    <p className="text-sm text-cyberdark-500 mt-1">{selected.description || 'No description'}</p>
                  </div>
                  <div className="grid grid-cols-2 gap-4 text-sm">
                    <div>
                      <span className="text-cyberdark-400">Source</span>
                      <p className="font-medium text-cyberdark-700">{selected.source}</p>
                    </div>
                    <div>
                      <span className="text-cyberdark-400">Confidence</span>
                      <p className="font-medium text-cyberdark-700">{selected.confidence}%</p>
                    </div>
                    <div>
                      <span className="text-cyberdark-400">Event Time</span>
                      <p className="font-medium text-cyberdark-700">{new Date(selected.event_timestamp).toLocaleString()}</p>
                    </div>
                    <div>
                      <span className="text-cyberdark-400">Created</span>
                      <p className="font-medium text-cyberdark-700">{new Date(selected.created_at).toLocaleString()}</p>
                    </div>
                  </div>
                  {selected.mitre_mappings.length > 0 && (
                    <div>
                      <h4 className="text-sm font-semibold text-cyberdark-700 mb-2">MITRE ATT&CK</h4>
                      <div className="space-y-1">
                        {selected.mitre_mappings.map((m, i) => (
                          <div key={i} className="text-sm">
                            <Badge variant="info" size="sm">{m.technique_id}</Badge>
                            <span className="ml-2 text-cyberdark-600">{m.technique_name}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}

export default function AlertsPage() {
  return (
    <Suspense
      fallback={
        <div className="container py-8 flex justify-center">
          <div className="h-8 w-8 animate-spin rounded-full border-4 border-ghostforge-200 border-t-ghostforge-600" />
        </div>
      }
    >
      <AlertsPageInner />
    </Suspense>
  );
}