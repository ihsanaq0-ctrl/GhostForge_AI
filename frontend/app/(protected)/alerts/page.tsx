'use client';

import React, { Suspense, useEffect, useState, useCallback } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import Card, { CardContent } from '@/components/Card';
import Badge from '@/components/Badge';
import Button from '@/components/Button';
import { api } from '@/lib/api';
import { SEVERITY_COLORS, STATUS_COLORS } from '@/lib/constants';
import type {
  AlertPaginatedResponse,
  AlertDetailResponse,
  AlertStatsResponse,
  CaseDetailResponse,
} from '@/lib/types';

const ALLOWED_TRANSITIONS: Record<string, string[]> = {
  new: ['investigating', 'escalated', 'dismissed'],
  investigating: ['escalated', 'resolved', 'dismissed'],
  dismissed: ['investigating'],
  escalated: ['investigating', 'resolved'],
  resolved: [],
};

const TRANSITION_LABELS: Record<string, string> = {
  investigating: 'Investigate',
  escalated: 'Escalate',
  resolved: 'Resolve',
  dismissed: 'Dismiss',
};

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
  const [actionBusy, setActionBusy] = useState(false);
  const [actionError, setActionError] = useState('');
  const [actionNotice, setActionNotice] = useState('');
  const [noteContent, setNoteContent] = useState('');
  const [noteType, setNoteType] = useState<'investigation' | 'technical' | 'action'>('investigation');
  const [showFpForm, setShowFpForm] = useState(false);
  const [fpReason, setFpReason] = useState('');
  const [fpFeedback, setFpFeedback] = useState('');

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
      setActionError('');
      setActionNotice('');
      setNoteContent('');
      setShowFpForm(false);
      setFpReason('');
      setFpFeedback('');
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : `Failed to load alert #${id}`);
    }
  }, []);

  const handleStatusChange = async (newStatus: string) => {
    if (!selected) return;
    setActionBusy(true);
    setActionError('');
    setActionNotice('');
    try {
      const updated = await api.patch<AlertDetailResponse>(
        `/api/v1/alerts/${selected.id}`,
        { status: newStatus },
      );
      setSelected(updated);
      setActionNotice(`Status updated to "${newStatus}".`);
      await fetchData();
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : 'Failed to update status');
    } finally {
      setActionBusy(false);
    }
  };

  const handleAddNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected || !noteContent.trim()) return;
    setActionBusy(true);
    setActionError('');
    setActionNotice('');
    try {
      const updated = await api.post<AlertDetailResponse>(
        `/api/v1/alerts/${selected.id}/notes`,
        { content: noteContent.trim(), note_type: noteType },
      );
      setSelected(updated);
      setNoteContent('');
      setActionNotice('Investigation note saved.');
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : 'Failed to add note');
    } finally {
      setActionBusy(false);
    }
  };

  const handleMarkFalsePositive = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected || !fpReason.trim()) return;
    setActionBusy(true);
    setActionError('');
    setActionNotice('');
    try {
      const updated = await api.post<AlertDetailResponse>(
        `/api/v1/alerts/${selected.id}/false-positive`,
        {
          reason: fpReason.trim(),
          feedback: fpFeedback.trim() || undefined,
        },
      );
      setSelected(updated);
      setShowFpForm(false);
      setFpReason('');
      setFpFeedback('');
      setActionNotice('Alert marked as false positive and dismissed.');
      await fetchData();
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : 'Failed to mark false positive');
    } finally {
      setActionBusy(false);
    }
  };

  const handleEscalateToCase = async () => {
    if (!selected) return;
    setActionBusy(true);
    setActionError('');
    setActionNotice('');
    try {
      const caseSeverity = ['low', 'medium', 'high', 'critical'].includes(selected.severity)
        ? selected.severity
        : 'medium';
      const tactics = Array.from(
        new Set(
          (selected.mitre_mappings || [])
            .map(m => m.tactic)
            .filter((t): t is string => Boolean(t)),
        ),
      );
      const techniques = Array.from(
        new Set(
          (selected.mitre_mappings || [])
            .map(m => m.technique_id)
            .filter(Boolean),
        ),
      );

      const createdCase = await api.post<CaseDetailResponse>('/api/v1/cases', {
        title: selected.title,
        description:
          selected.description || `Escalated from Alert #${selected.id} (${selected.source})`,
        severity: caseSeverity,
        mitre_tactics: tactics.length > 0 ? tactics : undefined,
        mitre_techniques: techniques.length > 0 ? techniques : undefined,
      });

      await api.post(`/api/v1/cases/${createdCase.id}/alerts`, {
        alert_id: selected.id,
        link_reason: 'Escalated from alert triage',
      });

      if (selected.status === 'dismissed') {
        await api.patch(`/api/v1/alerts/${selected.id}`, { status: 'investigating' });
        await api.patch(`/api/v1/alerts/${selected.id}`, { status: 'escalated' });
      } else if (selected.status !== 'escalated' && selected.status !== 'resolved') {
        await api.patch(`/api/v1/alerts/${selected.id}`, { status: 'escalated' });
      }

      const refreshed = await api.get<AlertDetailResponse>(`/api/v1/alerts/${selected.id}`);
      setSelected(refreshed);
      setActionNotice(`Escalated to Case #${createdCase.id}.`);
      await fetchData();
    } catch (err: unknown) {
      setActionError(err instanceof Error ? err.message : 'Failed to escalate alert to case');
    } finally {
      setActionBusy(false);
    }
  };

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

                  {actionError && (
                    <div className="rounded-lg bg-cybered-50 p-3 text-xs text-cybered-700 border border-cybered-200">
                      {actionError}
                    </div>
                  )}

                  {actionNotice && (
                    <div className="rounded-lg bg-emerald-500/10 p-3 text-xs text-emerald-700 dark:text-emerald-300 border border-emerald-500/30">
                      {actionNotice}
                    </div>
                  )}

                  {/* Triage & Case Escalation */}
                  <div className="border-t border-cyberdark-200 dark:border-dark-muted pt-4 space-y-3">
                    <h4 className="text-sm font-semibold text-cyberdark-700">Triage &amp; Response</h4>

                    <div className="flex flex-wrap gap-2">
                      {(ALLOWED_TRANSITIONS[selected.status] || []).map((nextStatus) => (
                        <Button
                          key={nextStatus}
                          size="sm"
                          variant={nextStatus === 'escalated' ? 'primary' : 'outline'}
                          disabled={actionBusy}
                          onClick={() => handleStatusChange(nextStatus)}
                        >
                          {TRANSITION_LABELS[nextStatus] || nextStatus}
                        </Button>
                      ))}
                      {(ALLOWED_TRANSITIONS[selected.status] || []).length === 0 && (
                        <span className="text-xs text-cyberdark-400">
                          Alert is in terminal &ldquo;{selected.status}&rdquo; state.
                        </span>
                      )}
                    </div>

                    {selected.case_id ? (
                      <div className="flex items-center justify-between rounded-lg bg-ghostforge-50 dark:bg-ghostforge-950/30 border border-ghostforge-200 dark:border-ghostforge-800 px-3 py-2 text-xs">
                        <span className="font-medium text-cyberdark-700">
                          Linked to Case #{selected.case_id}
                        </span>
                        <Link
                          href={`/cases?id=${selected.case_id}`}
                          className="font-semibold text-ghostforge-600 hover:text-ghostforge-700 underline"
                        >
                          View Case #{selected.case_id} &rarr;
                        </Link>
                      </div>
                    ) : (
                      <div className="flex flex-wrap gap-2">
                        <Button
                          size="sm"
                          variant="primary"
                          disabled={actionBusy}
                          onClick={handleEscalateToCase}
                        >
                          Escalate to Case
                        </Button>
                        {!selected.is_false_positive && selected.status !== 'resolved' && (
                          <Button
                            size="sm"
                            variant="secondary"
                            disabled={actionBusy}
                            onClick={() => setShowFpForm((v) => !v)}
                          >
                            {showFpForm ? 'Cancel False Positive' : 'Mark False Positive'}
                          </Button>
                        )}
                      </div>
                    )}

                    {selected.is_false_positive && (
                      <div className="rounded-lg bg-cyberdark-50 border border-cyberdark-200 p-3 text-xs space-y-1">
                        <div className="font-semibold text-cyberdark-700">Marked as False Positive</div>
                        {selected.fp_reason && (
                          <p className="text-cyberdark-500">Reason: {selected.fp_reason}</p>
                        )}
                        {selected.fp_feedback && (
                          <p className="text-cyberdark-400">Feedback: {selected.fp_feedback}</p>
                        )}
                      </div>
                    )}

                    {showFpForm && !selected.is_false_positive && (
                      <form
                        onSubmit={handleMarkFalsePositive}
                        className="rounded-lg border border-cyberdark-200 p-3 space-y-2 bg-cyberdark-50"
                      >
                        <div>
                          <label htmlFor="alert-fp-reason" className="block text-xs font-medium text-cyberdark-600 mb-1">
                            False Positive Reason *
                          </label>
                          <input
                            id="alert-fp-reason"
                            required
                            maxLength={255}
                            value={fpReason}
                            onChange={(e) => setFpReason(e.target.value)}
                            placeholder="e.g., Authorized admin maintenance script"
                            className="w-full rounded-lg border border-cyberdark-200 px-3 py-1.5 text-sm"
                          />
                        </div>
                        <div>
                          <label htmlFor="alert-fp-feedback" className="block text-xs font-medium text-cyberdark-600 mb-1">
                            Training Feedback (optional)
                          </label>
                          <input
                            id="alert-fp-feedback"
                            maxLength={1000}
                            value={fpFeedback}
                            onChange={(e) => setFpFeedback(e.target.value)}
                            placeholder="Context for tuning detection rules"
                            className="w-full rounded-lg border border-cyberdark-200 px-3 py-1.5 text-sm"
                          />
                        </div>
                        <div className="flex justify-end gap-2">
                          <Button
                            type="submit"
                            size="sm"
                            variant="danger"
                            isLoading={actionBusy}
                            disabled={!fpReason.trim()}
                          >
                            Confirm False Positive
                          </Button>
                        </div>
                      </form>
                    )}
                  </div>

                  {/* Investigation Notes */}
                  <div className="border-t border-cyberdark-200 dark:border-dark-muted pt-4 space-y-3">
                    <h4 className="text-sm font-semibold text-cyberdark-700">
                      Investigation Notes ({selected.notes?.length || 0})
                    </h4>

                    <form onSubmit={handleAddNote} className="space-y-2">
                      <div className="flex items-center gap-2">
                        <label htmlFor="alert-note-type" className="text-xs text-cyberdark-500">
                          Type:
                        </label>
                        <select
                          id="alert-note-type"
                          value={noteType}
                          onChange={(e) =>
                            setNoteType(e.target.value as 'investigation' | 'technical' | 'action')
                          }
                          className="rounded-lg border border-cyberdark-200 px-2.5 py-1 text-xs"
                        >
                          <option value="investigation">Investigation</option>
                          <option value="technical">Technical</option>
                          <option value="action">Action</option>
                        </select>
                      </div>
                      <textarea
                        rows={3}
                        maxLength={2000}
                        value={noteContent}
                        onChange={(e) => setNoteContent(e.target.value)}
                        placeholder="Add investigation findings, host context, or next steps..."
                        className="w-full rounded-lg border border-cyberdark-200 px-3 py-2 text-sm"
                      />
                      <div className="flex justify-end">
                        <Button
                          type="submit"
                          size="sm"
                          variant="outline"
                          isLoading={actionBusy}
                          disabled={!noteContent.trim()}
                        >
                          Add Note
                        </Button>
                      </div>
                    </form>

                    {selected.notes && selected.notes.length > 0 ? (
                      <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
                        {[...selected.notes]
                          .sort(
                            (a, b) =>
                              new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
                          )
                          .map((note) => (
                            <div
                              key={note.id}
                              className="rounded-lg border border-cyberdark-200 bg-cyberdark-50 p-3 text-sm space-y-1"
                            >
                              <div className="flex items-center justify-between text-xs text-cyberdark-400">
                                <Badge variant="default" size="sm">
                                  {note.note_type}
                                </Badge>
                                <span>{new Date(note.created_at).toLocaleString()}</span>
                              </div>
                              <p className="text-cyberdark-700 whitespace-pre-wrap">{note.content}</p>
                            </div>
                          ))}
                      </div>
                    ) : (
                      <p className="text-xs text-cyberdark-400">
                        No investigation notes yet.
                      </p>
                    )}
                  </div>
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