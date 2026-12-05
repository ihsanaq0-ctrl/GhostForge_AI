'use client';

import React, { useEffect, useState, useCallback } from 'react';
import Card, { CardContent } from '@/components/Card';
import Badge from '@/components/Badge';
import Button from '@/components/Button';
import { api } from '@/lib/api';
import { SEVERITY_COLORS, STATUS_COLORS } from '@/lib/constants';
import type { IOCPaginatedResponse, IOCDetailResponse, IOCStatsResponse } from '@/lib/types';

import type { BadgeVariant } from '@/lib/constants';

const TLP_COLORS: Record<string, BadgeVariant> = {
  red: 'error',
  amber: 'warning',
  green: 'success',
  white: 'info',
};

export default function IOCsPage() {
  const [data, setData] = useState<IOCPaginatedResponse | null>(null);
  const [stats, setStats] = useState<IOCStatsResponse | null>(null);
  const [selected, setSelected] = useState<IOCDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [typeFilter, setTypeFilter] = useState('');
  const [error, setError] = useState('');

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [iocs, iocStats] = await Promise.all([
        api.get<IOCPaginatedResponse>(`/api/v1/iocs?limit=20&page=${page}${typeFilter ? `&type=${typeFilter}` : ''}`),
        api.get<IOCStatsResponse>('/api/v1/iocs/summary'),
      ]);
      setData(iocs);
      setStats(iocStats);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to load IOCs');
    } finally {
      setLoading(false);
    }
  }, [page, typeFilter]);

  useEffect(() => { fetchData(); }, [fetchData]);

  const loadDetail = async (id: number) => {
    try {
      const detail = await api.get<IOCDetailResponse>(`/api/v1/iocs/${id}`);
      setSelected(detail);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : `Failed to load IOC #${id}`);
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

  return (
    <div className="container py-8 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-cyberdark-900">Threat Intelligence</h1>
          <p className="text-cyberdark-500 mt-1">Indicators of Compromise (IOCs)</p>
        </div>
        <Button onClick={() => { setSelected(null); setTypeFilter(''); setPage(1); }} variant="outline">Refresh</Button>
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
              <button onClick={() => { setTypeFilter(''); setPage(1); }}
                className={`rounded-full px-3 py-1 text-xs font-medium transition-colors ${!typeFilter ? 'bg-ghostforge-100 text-ghostforge-700' : 'bg-cyberdark-100 text-cyberdark-600 hover:bg-cyberdark-200'}`}>
                All ({stats.total})
              </button>
              {Object.entries(stats.by_type).map(([t, count]) => (
                <button key={t} onClick={() => { setTypeFilter(t); setPage(1); }}
                  className={`rounded-full px-3 py-1 text-xs font-medium transition-colors ${typeFilter === t ? 'bg-ghostforge-100 text-ghostforge-700' : 'bg-cyberdark-100 text-cyberdark-600 hover:bg-cyberdark-200'}`}>
                  {t} ({count})
                </button>
              ))}
            </div>
          )}

          {error && <div className="rounded-lg bg-cybered-50 p-4 text-sm text-cybered-700">{error}</div>}

          {data && data.iocs.length > 0 ? (
        <>
          <Card>
            <CardContent className="p-0">
              <table className="w-full">
                <thead>
                  <tr className="border-b border-cyberdark-200 bg-cyberdark-50">
                    <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Type</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Value</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Severity</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">TLP</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Status</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Confidence</th>
                    <th className="px-4 py-3"></th>
                  </tr>
                </thead>
                <tbody>
                  {data.iocs.map((ioc) => (
                    <tr key={ioc.id} className="border-b border-cyberdark-100 hover:bg-cyberdark-50">
                      <td className="px-4 py-3">
                        <Badge size="sm">{ioc.ioc_type}</Badge>
                      </td>
                      <td className="px-4 py-3 text-sm font-mono text-cyberdark-900 max-w-xs truncate">{ioc.ioc_value}</td>
                      <td className="px-4 py-3">
                        <Badge variant={SEVERITY_COLORS[ioc.severity] as 'error' | 'warning' | 'info' | 'default'} size="sm">
                          {ioc.severity}
                        </Badge>
                      </td>
                      <td className="px-4 py-3">
                        <Badge variant={TLP_COLORS[ioc.tlp_level] || 'default'} size="sm">{ioc.tlp_level}</Badge>
                      </td>
                      <td className="px-4 py-3">
                        <Badge variant={STATUS_COLORS[ioc.status] || 'default'} size="sm">{ioc.status}</Badge>
                      </td>
                      <td className="px-4 py-3 text-sm text-cyberdark-500">{ioc.confidence}%</td>
                      <td className="px-4 py-3">
                        <button onClick={() => loadDetail(ioc.id)} className="text-xs text-ghostforge-600 hover:text-ghostforge-700">Detail</button>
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
            <p className="text-lg">No IOCs found</p>
            <p className="text-sm mt-1">Ingest threat intelligence via the API</p>
          </CardContent>
        </Card>
          )}
        </>
      )}

      {selected && (
        <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-label="IOC detail">
          <div className="bg-black/30 flex-1" onClick={() => setSelected(null)} />
          <div className="w-full max-w-lg bg-white dark:bg-dark-card shadow-xl overflow-y-auto">
            <div className="border-b border-cyberdark-200 dark:border-dark-muted px-6 py-4 flex items-center justify-between">
              <h2 className="text-lg font-semibold text-cyberdark-900 dark:text-dark-primary">IOC Detail</h2>
              <button
                onClick={() => setSelected(null)}
                aria-label="Close IOC detail"
                className="text-cyberdark-400 hover:text-cyberdark-600 text-xl leading-none px-1"
              >
                &times;
              </button>
            </div>
            <div className="p-6 space-y-4">
              <div className="flex gap-2 flex-wrap">
                <Badge size="sm">{selected.ioc_type}</Badge>
                <Badge variant={SEVERITY_COLORS[selected.severity] as 'error' | 'warning' | 'info' | 'default'}>{selected.severity}</Badge>
                <Badge variant={TLP_COLORS[selected.tlp_level] || 'default'} size="sm">{selected.tlp_level}</Badge>
                <Badge variant={STATUS_COLORS[selected.status] || 'default'} size="sm">{selected.status}</Badge>
              </div>
              <div>
                <h3 className="font-mono font-semibold text-cyberdark-900 break-all">{selected.ioc_value}</h3>
                <p className="text-sm text-cyberdark-500 mt-1">{selected.description || 'No description'}</p>
              </div>
              <div className="grid grid-cols-2 gap-4 text-sm">
                <div>
                  <span className="text-cyberdark-400">Confidence</span>
                  <p className="font-medium text-cyberdark-700">{selected.confidence}%</p>
                </div>
                <div>
                  <span className="text-cyberdark-400">Source</span>
                  <p className="font-medium text-cyberdark-700">{selected.source}</p>
                </div>
                {selected.threat_actor && (
                  <div>
                    <span className="text-cyberdark-400">Threat Actor</span>
                    <p className="font-medium text-cyberdark-700">{selected.threat_actor}</p>
                  </div>
                )}
                {selected.malware_family && (
                  <div>
                    <span className="text-cyberdark-400">Malware Family</span>
                    <p className="font-medium text-cyberdark-700">{selected.malware_family}</p>
                  </div>
                )}
                {selected.country && (
                  <div>
                    <span className="text-cyberdark-400">Country</span>
                    <p className="font-medium text-cyberdark-700">{selected.country}</p>
                  </div>
                )}
                {selected.asn_name && (
                  <div>
                    <span className="text-cyberdark-400">ASN</span>
                    <p className="font-medium text-cyberdark-700">{selected.asn_name}</p>
                  </div>
                )}
              </div>
              {selected.relationships.length > 0 && (
                <div>
                  <h4 className="text-sm font-semibold text-cyberdark-700 mb-2">Relationships ({selected.relationships.length})</h4>
                  <div className="space-y-1 text-sm text-cyberdark-600">
                    {selected.relationships.map(r => (
                      <div key={r.id} className="flex gap-2">
                        <Badge variant="info" size="sm">{r.relationship_type}</Badge>
                        <span>IOC #{r.target_ioc_id}</span>
                        <span className="text-cyberdark-400">({Math.round(r.confidence * 100)}%)</span>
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
