'use client';

import React, { useEffect, useState, useCallback } from 'react';
import Card, { CardContent } from '@/components/Card';
import Badge from '@/components/Badge';
import Button from '@/components/Button';
import { api } from '@/lib/api';
import { SEVERITY_COLORS, STATUS_COLORS } from '@/lib/constants';
import type { CasePaginatedResponse, CaseDetailResponse, CaseStatsResponse } from '@/lib/types';

export default function CasesPage() {
  const [data, setData] = useState<CasePaginatedResponse | null>(null);
  const [stats, setStats] = useState<CaseStatsResponse | null>(null);
  const [selected, setSelected] = useState<CaseDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState('');
  const [error, setError] = useState('');
  const [createForm, setCreateForm] = useState(false);
  const [newTitle, setNewTitle] = useState('');
  const [newSeverity, setNewSeverity] = useState('medium');

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [cases, caseStats] = await Promise.all([
        api.get<CasePaginatedResponse>(`/api/v1/cases?limit=20&page=${page}${statusFilter ? `&status=${statusFilter}` : ''}`),
        api.get<CaseStatsResponse>('/api/v1/cases/summary'),
      ]);
      setData(cases);
      setStats(caseStats);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to load cases');
    } finally {
      setLoading(false);
    }
  }, [page, statusFilter]);

  useEffect(() => { fetchData(); }, [fetchData]);

  const loadDetail = async (id: number) => {
    try {
      const detail = await api.get<CaseDetailResponse>(`/api/v1/cases/${id}`);
      setSelected(detail);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : `Failed to load case #${id}`);
    }
  };

  useEffect(() => {
    if (!selected) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setSelected(null);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [selected]);

  const createCase = async () => {
    if (!newTitle.trim()) return;
    try {
      await api.post('/api/v1/cases', { title: newTitle, severity: newSeverity });
      setCreateForm(false);
      setNewTitle('');
      fetchData();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to create case');
    }
  };

  const updateStatus = async (id: number, status: string) => {
    try {
      await api.patch(`/api/v1/cases/${id}`, { status });
      fetchData();
      loadDetail(id);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to update status');
    }
  };

  return (
    <div className="container py-8 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-cyberdark-900">Cases</h1>
          <p className="text-cyberdark-500 mt-1">Incident investigation management</p>
        </div>
        <div className="flex gap-2">
          <Button onClick={() => setCreateForm(true)}>New Case</Button>
          <Button onClick={() => { setSelected(null); setStatusFilter(''); setPage(1); }} variant="outline">Refresh</Button>
        </div>
      </div>

      {loading && (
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
      )}

      {!loading && createForm && (
        <Card>
          <CardContent className="flex gap-3 items-end">
            <div className="flex-1">
              <label htmlFor="case-new-title" className="block text-xs font-medium text-cyberdark-500 mb-1">Title</label>
              <input id="case-new-title" value={newTitle} onChange={e => setNewTitle(e.target.value)}
                className="w-full rounded-lg border border-cyberdark-200 px-3 py-2 text-sm" placeholder="Case title" />
            </div>
            <div>
              <label htmlFor="case-new-severity" className="block text-xs font-medium text-cyberdark-500 mb-1">Severity</label>
              <select id="case-new-severity" value={newSeverity} onChange={e => setNewSeverity(e.target.value)}
                className="rounded-lg border border-cyberdark-200 px-3 py-2 text-sm">
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>
            </div>
            <Button size="sm" onClick={createCase}>Create</Button>
            <Button size="sm" variant="outline" onClick={() => setCreateForm(false)}>Cancel</Button>
          </CardContent>
        </Card>
      )}

      {stats && (
        <div className="flex flex-wrap gap-2">
          <button onClick={() => { setStatusFilter(''); setPage(1); }}
            className={`rounded-full px-3 py-1 text-xs font-medium transition-colors ${!statusFilter ? 'bg-ghostforge-100 text-ghostforge-700' : 'bg-cyberdark-100 text-cyberdark-600 hover:bg-cyberdark-200'}`}>
            All ({stats.total})
          </button>
          {Object.entries(stats.by_status).map(([s, count]) => (
            <button key={s} onClick={() => { setStatusFilter(s); setPage(1); }}
              className={`rounded-full px-3 py-1 text-xs font-medium transition-colors ${statusFilter === s ? 'bg-ghostforge-100 text-ghostforge-700' : 'bg-cyberdark-100 text-cyberdark-600 hover:bg-cyberdark-200'}`}>
              {s} ({count})
            </button>
          ))}
        </div>
      )}

      {error && <div className="rounded-lg bg-cybered-50 p-4 text-sm text-cybered-700">{error}</div>}

      {loading ? (
        <div className="flex justify-center py-12">
          <div className="h-8 w-8 animate-spin rounded-full border-4 border-ghostforge-200 border-t-ghostforge-600" />
        </div>
      ) : data && data.cases.length > 0 ? (
        <>
          <Card>
            <CardContent className="p-0">
              <table className="w-full">
                <thead>
                  <tr className="border-b border-cyberdark-200 bg-cyberdark-50">
                    <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Severity</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Title</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Status</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Alerts</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Created</th>
                    <th className="px-4 py-3"></th>
                  </tr>
                </thead>
                <tbody>
                  {data.cases.map((c) => (
                    <tr key={c.id} className="border-b border-cyberdark-100 hover:bg-cyberdark-50">
                      <td className="px-4 py-3">
                        <Badge variant={SEVERITY_COLORS[c.severity] as 'error' | 'warning' | 'info' | 'default'}>{c.severity}</Badge>
                      </td>
                      <td className="px-4 py-3 text-sm font-medium text-cyberdark-900">{c.title}</td>
                      <td className="px-4 py-3">
                        <Badge variant={STATUS_COLORS[c.status] || 'default'} size="sm">{c.status}</Badge>
                      </td>
                      <td className="px-4 py-3 text-sm text-cyberdark-500">{c.alert_count}</td>
                      <td className="px-4 py-3 text-sm text-cyberdark-400">{new Date(c.created_at).toLocaleString()}</td>
                      <td className="px-4 py-3">
                        <button onClick={() => loadDetail(c.id)} className="text-xs text-ghostforge-600 hover:text-ghostforge-700">Detail</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
          {data.pages > 1 && (
            <div className="flex items-center justify-center gap-2">
              <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage(p => p - 1)}>Previous</Button>
              <span className="text-sm text-cyberdark-500">Page {data.page} of {data.pages}</span>
              <Button size="sm" variant="outline" disabled={page >= data.pages} onClick={() => setPage(p => p + 1)}>Next</Button>
            </div>
          )}
        </>
      ) : (
        <Card>
          <CardContent className="py-12 text-center text-cyberdark-400">
            <p className="text-lg">No cases found</p>
            <p className="text-sm mt-1">Create a case to start an investigation</p>
          </CardContent>
        </Card>
      )}

      {selected && (
        <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-label="Case detail">
          <div className="bg-black/30 flex-1" onClick={() => setSelected(null)} />
          <div className="w-full max-w-lg bg-white dark:bg-dark-card shadow-xl overflow-y-auto">
            <div className="border-b border-cyberdark-200 dark:border-dark-muted px-6 py-4 flex items-center justify-between">
              <h2 className="text-lg font-semibold text-cyberdark-900 dark:text-dark-primary">{selected.title}</h2>
              <button
                onClick={() => setSelected(null)}
                aria-label="Close case detail"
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
              <p className="text-sm text-cyberdark-500">{selected.description || 'No description'}</p>

              {/* Status transitions */}
              <div>
                <h4 className="text-sm font-semibold text-cyberdark-700 mb-2">Update Status</h4>
                <div className="flex flex-wrap gap-2">
                  {['investigating', 'contained', 'resolved'].map(s => (
                    <Button key={s} size="sm" variant="outline" onClick={() => updateStatus(selected.id, s)}
                      disabled={selected.status === s}>
                      {s}
                    </Button>
                  ))}
                </div>
              </div>

              {selected.alerts.length > 0 && (
                <div>
                  <h4 className="text-sm font-semibold text-cyberdark-700 mb-2">Linked Alerts ({selected.alerts.length})</h4>
                  <div className="space-y-1 text-sm text-cyberdark-600">
                    {selected.alerts.map(a => <div key={a.id}>Alert #{a.alert_id}</div>)}
                  </div>
                </div>
              )}

              {selected.timeline.length > 0 && (
                <div>
                  <h4 className="text-sm font-semibold text-cyberdark-700 mb-2">Timeline</h4>
                  <div className="space-y-2">
                    {selected.timeline.map(t => (
                      <div key={t.id} className="flex gap-2 text-sm">
                        <span className="text-cyberdark-400 w-32 shrink-0">{new Date(t.created_at).toLocaleString()}</span>
                        <span className="text-cyberdark-600">{t.description || t.action}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
