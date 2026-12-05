'use client';

import React, { useEffect, useState, useCallback } from 'react';
import Card, { CardContent } from '@/components/Card';
import Badge from '@/components/Badge';
import Button from '@/components/Button';
import { api } from '@/lib/api';
import { STATUS_COLORS } from '@/lib/constants';
import type {
  ApprovalPaginatedResponse,
  ApprovalDetailResponse,
  ApprovalStatsResponse,
  UserPermissionsResponse,
} from '@/lib/types';

export default function ApprovalsPage() {
  const [data, setData] = useState<ApprovalPaginatedResponse | null>(null);
  const [stats, setStats] = useState<ApprovalStatsResponse | null>(null);
  const [selected, setSelected] = useState<ApprovalDetailResponse | null>(null);
  const [perms, setPerms] = useState<UserPermissionsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [filter, setFilter] = useState('');
  const [voteReason, setVoteReason] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    api.getMyPermissions().then(setPerms).catch(() => null);
  }, []);

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [approvals, approvalStats] = await Promise.all([
        api.get<ApprovalPaginatedResponse>(`/api/v1/approvals?limit=20&page=${page}${filter ? `&status=${filter}` : ''}`),
        api.get<ApprovalStatsResponse>('/api/v1/approvals/summary'),
      ]);
      setData(approvals);
      setStats(approvalStats);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to load approvals');
    } finally {
      setLoading(false);
    }
  }, [page, filter]);

  useEffect(() => { fetchData(); }, [fetchData]);

  const loadDetail = async (id: number) => {
    try {
      const detail = await api.get<ApprovalDetailResponse>(`/api/v1/approvals/${id}`);
      setSelected(detail);
      setVoteReason('');
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to load approval detail');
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

  const castVote = async (vote: 'approve' | 'deny') => {
    if (!selected) return;
    try {
      await api.post(`/api/v1/approvals/${selected.id}/${vote}`, { vote, reason: voteReason || undefined });
      loadDetail(selected.id);
      fetchData();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : `Failed to ${vote}`);
    }
  };

  return (
    <div className="container py-8 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-cyberdark-900">Approvals</h1>
          <p className="text-cyberdark-500 mt-1">High-risk action governance</p>
        </div>
        <Button onClick={() => { setSelected(null); setFilter(''); setPage(1); }} variant="outline">Refresh</Button>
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

      {stats && (
        <div className="flex flex-wrap gap-2">
          <button onClick={() => { setFilter(''); setPage(1); }}
            className={`rounded-full px-3 py-1 text-xs font-medium transition-colors ${!filter ? 'bg-ghostforge-100 text-ghostforge-700' : 'bg-cyberdark-100 text-cyberdark-600 hover:bg-cyberdark-200'}`}>
            All ({stats.total})
          </button>
          {Object.entries({ pending: stats.pending, approved: stats.approved, denied: stats.denied, expired: stats.expired })
            .filter(([, count]) => count > 0)
            .map(([s, count]) => (
              <button key={s} onClick={() => { setFilter(s); setPage(1); }}
                className={`rounded-full px-3 py-1 text-xs font-medium transition-colors ${filter === s ? 'bg-ghostforge-100 text-ghostforge-700' : 'bg-cyberdark-100 text-cyberdark-600 hover:bg-cyberdark-200'}`}>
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
      ) : data && data.approvals.length > 0 ? (
        <>
          <Card>
            <CardContent className="p-0">
              <table className="w-full">
                <thead>
                  <tr className="border-b border-cyberdark-200 bg-cyberdark-50">
                    <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Title</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Action</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Status</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Votes</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Expires</th>
                    <th className="px-4 py-3"></th>
                  </tr>
                </thead>
                <tbody>
                  {data.approvals.map((a) => (
                    <tr key={a.id} className="border-b border-cyberdark-100 hover:bg-cyberdark-50">
                      <td className="px-4 py-3 text-sm font-medium text-cyberdark-900">{a.title}</td>
                      <td className="px-4 py-3">
                        <Badge size="sm">{a.action_type.replace(/_/g, ' ')}</Badge>
                      </td>
                      <td className="px-4 py-3">
                        <Badge variant={STATUS_COLORS[a.status] || 'default'} size="sm">{a.status}</Badge>
                      </td>
                      <td className="px-4 py-3 text-sm text-cyberdark-500">
                        {a.approved_votes}/{a.required_votes} approved
                      </td>
                      <td className="px-4 py-3 text-sm text-cyberdark-400">
                        {a.expires_at ? new Date(a.expires_at).toLocaleString() : '—'}
                      </td>
                      <td className="px-4 py-3">
                        <button onClick={() => loadDetail(a.id)} className="text-xs text-ghostforge-600 hover:text-ghostforge-700">
                          {a.status === 'pending' ? 'Vote' : 'Detail'}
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
              <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage(p => p - 1)}>Previous</Button>
              <span className="text-sm text-cyberdark-500">Page {data.page} of {data.pages}</span>
              <Button size="sm" variant="outline" disabled={page >= data.pages} onClick={() => setPage(p => p + 1)}>Next</Button>
            </div>
          )}
        </>
      ) : (
        <Card>
          <CardContent className="py-12 text-center text-cyberdark-400">
            <p className="text-lg">No approvals found</p>
            <p className="text-sm mt-1">High-risk actions require approval via the API</p>
          </CardContent>
        </Card>
      )}

      {selected && (
        <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-label="Approval detail">
          <div className="bg-black/30 flex-1" onClick={() => setSelected(null)} />
          <div className="w-full max-w-lg bg-white dark:bg-dark-card shadow-xl overflow-y-auto">
            <div className="border-b border-cyberdark-200 dark:border-dark-muted px-6 py-4 flex items-center justify-between">
              <h2 className="text-lg font-semibold text-cyberdark-900 dark:text-dark-primary">{selected.title}</h2>
              <button
                onClick={() => setSelected(null)}
                aria-label="Close approval detail"
                className="text-cyberdark-400 hover:text-cyberdark-600 text-xl leading-none px-1"
              >
                &times;
              </button>
            </div>
            <div className="p-6 space-y-4">
              <div className="flex gap-2">
                <Badge>{selected.action_type.replace(/_/g, ' ')}</Badge>
                <Badge variant={STATUS_COLORS[selected.status] || 'default'}>{selected.status}</Badge>
              </div>
              <p className="text-sm text-cyberdark-500">{selected.description}</p>
              {selected.risk_justification && (
                <div className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800">
                  <strong>Risk:</strong> {selected.risk_justification}
                </div>
              )}

              <div className="grid grid-cols-2 gap-4 text-sm">
                <div>
                  <span className="text-cyberdark-400">Required Votes</span>
                  <p className="font-medium text-cyberdark-700">{selected.required_votes}</p>
                </div>
                <div>
                  <span className="text-cyberdark-400">Current</span>
                  <p className="font-medium text-cyberdark-700">{selected.approved_votes} approve / {selected.denied_votes} deny</p>
                </div>
                {selected.expires_at && (
                  <div>
                    <span className="text-cyberdark-400">Expires</span>
                    <p className="font-medium text-cyberdark-700">{new Date(selected.expires_at).toLocaleString()}</p>
                  </div>
                )}
              </div>

              {selected.votes.length > 0 && (
                <div>
                  <h4 className="text-sm font-semibold text-cyberdark-700 mb-2">Votes ({selected.votes.length})</h4>
                  <div className="space-y-2">
                    {selected.votes.map(v => (
                      <div key={v.id} className="rounded-lg border border-cyberdark-200 p-3">
                        <div className="flex items-center gap-2">
                          <Badge variant={v.vote === 'approve' ? 'success' : 'error'} size="sm">{v.vote}</Badge>
                          <span className="text-xs text-cyberdark-400">{v.voter_role}</span>
                        </div>
                        {v.reason && <p className="mt-1 text-xs text-cyberdark-500">{v.reason}</p>}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {selected.status === 'pending' && (() => {
                const isSelf = perms != null && selected.requested_by === perms.user_id;
                const alreadyVoted = perms != null && selected.votes.some(v => v.voter_id === perms.user_id);
                const orgEntry = perms?.organizations.find(o => o.organization_id === selected.organization_id)
                  ?? perms?.organizations[0];
                const hasVotePerm = !perms
                  || perms.is_superuser
                  || Boolean(orgEntry?.permissions.includes('approvals:approve'));
                const voteBlockedReason = isSelf
                  ? 'You requested this action — another authorized reviewer must vote (separation of duties).'
                  : alreadyVoted
                    ? 'You have already voted on this approval request.'
                    : !hasVotePerm
                      ? 'Your role lacks approval voting permission in this organization.'
                      : null;

                return (
                  <div className="space-y-3 border-t border-cyberdark-200 pt-4">
                    <h4 className="text-sm font-semibold text-cyberdark-700">Cast Your Vote</h4>
                    {voteBlockedReason ? (
                      <p className="rounded-lg bg-cyberdark-50 p-3 text-xs text-cyberdark-600">
                        {voteBlockedReason}
                      </p>
                    ) : (
                      <>
                        <label htmlFor="vote-reason" className="sr-only">Reason for your vote</label>
                        <textarea id="vote-reason" value={voteReason} onChange={e => setVoteReason(e.target.value)}
                          className="w-full rounded-lg border border-cyberdark-200 px-3 py-2 text-sm" rows={2}
                          placeholder="Reason for your vote (optional)" />
                        <div className="flex gap-2">
                          <Button onClick={() => castVote('approve')} variant="primary">Approve</Button>
                          <Button onClick={() => castVote('deny')} variant="danger">Deny</Button>
                        </div>
                      </>
                    )}
                  </div>
                );
              })()}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
