'use client';

import React, { useEffect, useState, useCallback } from 'react';
import Card, { CardContent } from '@/components/Card';
import Badge from '@/components/Badge';
import Button from '@/components/Button';
import { api } from '@/lib/api';
import { SEVERITY_COLORS, STATUS_COLORS } from '@/lib/constants';
import type {
  IOCPaginatedResponse,
  IOCDetailResponse,
  IOCStatsResponse,
  IOCIngestResponse,
} from '@/lib/types';

import type { BadgeVariant } from '@/lib/constants';

const TLP_COLORS: Record<string, BadgeVariant> = {
  red: 'error',
  amber: 'warning',
  green: 'success',
  white: 'info',
};

const IOC_TYPES = [
  'ipv4',
  'ipv6',
  'domain',
  'url',
  'md5',
  'sha1',
  'sha256',
  'email',
  'file_path',
  'registry_key',
  'mutex',
  'yara_rule',
] as const;

function detectIOCType(value: string): (typeof IOC_TYPES)[number] | null {
  const trimmed = value.trim();
  if (!trimmed) return null;
  if (/^https?:\/\//i.test(trimmed)) return 'url';
  if (/^(?:\d{1,3}\.){3}\d{1,3}$/.test(trimmed)) return 'ipv4';
  if (/^[0-9a-f]{64}$/i.test(trimmed)) return 'sha256';
  if (/^[0-9a-f]{40}$/i.test(trimmed)) return 'sha1';
  if (/^[0-9a-f]{32}$/i.test(trimmed)) return 'md5';
  if (/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) return 'email';
  if (/^(?:[a-z0-9-]+\.)+[a-z]{2,}$/i.test(trimmed)) return 'domain';
  return null;
}

export default function IOCsPage() {
  const [data, setData] = useState<IOCPaginatedResponse | null>(null);
  const [stats, setStats] = useState<IOCStatsResponse | null>(null);
  const [selected, setSelected] = useState<IOCDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [typeFilter, setTypeFilter] = useState('');
  const [severityFilter, setSeverityFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [searchInput, setSearchInput] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  // Create IOC form state
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newValue, setNewValue] = useState('');
  const [newType, setNewType] = useState<(typeof IOC_TYPES)[number]>('ipv4');
  const [typeManuallySelected, setTypeManuallySelected] = useState(false);
  const [newSeverity, setNewSeverity] = useState('high');
  const [newTlp, setNewTlp] = useState('amber');
  const [newConfidence, setNewConfidence] = useState(80);
  const [newMalwareFamily, setNewMalwareFamily] = useState('');
  const [newThreatActor, setNewThreatActor] = useState('');
  const [newDescription, setNewDescription] = useState('');
  const [createBusy, setCreateBusy] = useState(false);

  // Drawer action state
  const [drawerBusy, setDrawerBusy] = useState(false);
  const [drawerNotice, setDrawerNotice] = useState('');
  const [drawerError, setDrawerError] = useState('');

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const params = new URLSearchParams({ limit: '20', page: String(page) });
      if (typeFilter) params.set('type', typeFilter);
      if (severityFilter) params.set('severity', severityFilter);
      if (statusFilter) params.set('status', statusFilter);
      if (searchQuery) params.set('search', searchQuery);

      const [iocs, iocStats] = await Promise.all([
        api.get<IOCPaginatedResponse>(`/api/v1/iocs?${params.toString()}`),
        api.get<IOCStatsResponse>('/api/v1/iocs/summary'),
      ]);
      setData(iocs);
      setStats(iocStats);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to load IOCs');
    } finally {
      setLoading(false);
    }
  }, [page, typeFilter, severityFilter, statusFilter, searchQuery]);

  useEffect(() => { fetchData(); }, [fetchData]);

  const loadDetail = async (id: number) => {
    try {
      const detail = await api.get<IOCDetailResponse>(`/api/v1/iocs/${id}`);
      setSelected(detail);
      setDrawerNotice('');
      setDrawerError('');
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

  const handleValueChange = (val: string) => {
    setNewValue(val);
    if (!typeManuallySelected) {
      const guessed = detectIOCType(val);
      if (guessed) setNewType(guessed);
    }
  };

  const handleCreateIOC = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newValue.trim()) return;
    setCreateBusy(true);
    setError('');
    setNotice('');
    try {
      const res = await api.post<IOCIngestResponse>('/api/v1/iocs/ingest', {
        iocs: [
          {
            ioc_value: newValue.trim(),
            ioc_type: newType,
            severity: newSeverity,
            tlp_level: newTlp,
            confidence: Math.min(100, Math.max(0, Number(newConfidence) || 50)),
            malware_family: newMalwareFamily.trim() || undefined,
            threat_actor: newThreatActor.trim() || undefined,
            description: newDescription.trim() || undefined,
            source: 'manual',
          },
        ],
      });

      if (res.errors > 0) {
        setError(res.error_details?.join(', ') || 'Failed to add IOC');
        return;
      }

      if (res.duplicates > 0 && res.ingested === 0) {
        setNotice(`IOC "${newValue.trim()}" already exists (duplicate skipped).`);
      } else {
        setNotice(`Added IOC "${newValue.trim()}" (${newType}).`);
      }

      setShowCreateForm(false);
      setNewValue('');
      setTypeManuallySelected(false);
      setNewMalwareFamily('');
      setNewThreatActor('');
      setNewDescription('');
      setPage(1);
      await fetchData();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to add IOC');
    } finally {
      setCreateBusy(false);
    }
  };

  const handleEnrichIOC = async () => {
    if (!selected) return;
    setDrawerBusy(true);
    setDrawerError('');
    setDrawerNotice('');
    try {
      const updated = await api.post<IOCDetailResponse>(
        `/api/v1/iocs/${selected.id}/enrich`,
        { enrichment_source: 'auto', force: false },
      );
      setSelected(updated);
      setDrawerNotice(
        updated.enrichment_error
          ? `Enrichment checked: ${updated.enrichment_error}`
          : 'IOC enriched successfully.',
      );
      await fetchData();
    } catch (err: unknown) {
      setDrawerError(err instanceof Error ? err.message : 'Failed to enrich IOC');
    } finally {
      setDrawerBusy(false);
    }
  };

  const handleCorrelateIOC = async () => {
    if (!selected) return;
    setDrawerBusy(true);
    setDrawerError('');
    setDrawerNotice('');
    try {
      const res = await api.post<{ total_related: number }>('/api/v1/iocs/correlate', {
        ioc_id: selected.id,
      });
      await loadDetail(selected.id);
      setDrawerNotice(`Correlation complete: ${res.total_related} related IOC(s) found.`);
      await fetchData();
    } catch (err: unknown) {
      setDrawerError(err instanceof Error ? err.message : 'Failed to correlate IOC');
    } finally {
      setDrawerBusy(false);
    }
  };

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    setSearchQuery(searchInput.trim());
  };

  const clearFilters = () => {
    setTypeFilter('');
    setSeverityFilter('');
    setStatusFilter('');
    setSearchInput('');
    setSearchQuery('');
    setPage(1);
  };

  const hasFilters = Boolean(typeFilter || severityFilter || statusFilter || searchQuery);

  return (
    <div className="container py-8 space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-3xl font-bold text-cyberdark-900">Threat Intelligence</h1>
          <p className="text-cyberdark-500 mt-1">Indicators of Compromise (IOCs)</p>
        </div>
        <div className="flex gap-2">
          <Button onClick={() => setShowCreateForm((v) => !v)}>
            {showCreateForm ? 'Cancel' : '+ Add IOC'}
          </Button>
          <Button
            onClick={() => {
              setSelected(null);
              clearFilters();
              void fetchData();
            }}
            variant="outline"
          >
            Refresh
          </Button>
        </div>
      </div>

      {showCreateForm && (
        <Card>
          <CardContent>
            <form onSubmit={handleCreateIOC} className="space-y-4">
              <div className="grid gap-4 md:grid-cols-4">
                <div className="md:col-span-2">
                  <label htmlFor="ioc-value-input" className="block text-xs font-medium text-cyberdark-500 mb-1">
                    Indicator Value *
                  </label>
                  <input
                    id="ioc-value-input"
                    required
                    value={newValue}
                    onChange={(e) => handleValueChange(e.target.value)}
                    placeholder="e.g., 185.220.101.1, evil.example, or SHA256 hash"
                    className="w-full rounded-lg border border-cyberdark-200 px-3 py-2 text-sm font-mono"
                  />
                </div>
                <div>
                  <label htmlFor="ioc-type-select" className="block text-xs font-medium text-cyberdark-500 mb-1">
                    Type
                  </label>
                  <select
                    id="ioc-type-select"
                    value={newType}
                    onChange={(e) => {
                      setTypeManuallySelected(true);
                      setNewType(e.target.value as (typeof IOC_TYPES)[number]);
                    }}
                    className="w-full rounded-lg border border-cyberdark-200 px-3 py-2 text-sm"
                  >
                    {IOC_TYPES.map((t) => (
                      <option key={t} value={t}>{t}</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor="ioc-severity-select" className="block text-xs font-medium text-cyberdark-500 mb-1">
                    Severity
                  </label>
                  <select
                    id="ioc-severity-select"
                    value={newSeverity}
                    onChange={(e) => setNewSeverity(e.target.value)}
                    className="w-full rounded-lg border border-cyberdark-200 px-3 py-2 text-sm"
                  >
                    <option value="critical">Critical</option>
                    <option value="high">High</option>
                    <option value="medium">Medium</option>
                    <option value="low">Low</option>
                    <option value="info">Info</option>
                  </select>
                </div>
              </div>

              <div className="grid gap-4 md:grid-cols-4">
                <div>
                  <label htmlFor="ioc-malware-input" className="block text-xs font-medium text-cyberdark-500 mb-1">
                    Threat Type / Malware Family
                  </label>
                  <input
                    id="ioc-malware-input"
                    value={newMalwareFamily}
                    onChange={(e) => setNewMalwareFamily(e.target.value)}
                    placeholder="e.g., C2 Server, Cobalt Strike"
                    className="w-full rounded-lg border border-cyberdark-200 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="ioc-actor-input" className="block text-xs font-medium text-cyberdark-500 mb-1">
                    Threat Actor
                  </label>
                  <input
                    id="ioc-actor-input"
                    value={newThreatActor}
                    onChange={(e) => setNewThreatActor(e.target.value)}
                    placeholder="e.g., APT29 / Tor Exit"
                    className="w-full rounded-lg border border-cyberdark-200 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label htmlFor="ioc-tlp-select" className="block text-xs font-medium text-cyberdark-500 mb-1">
                    TLP Level
                  </label>
                  <select
                    id="ioc-tlp-select"
                    value={newTlp}
                    onChange={(e) => setNewTlp(e.target.value)}
                    className="w-full rounded-lg border border-cyberdark-200 px-3 py-2 text-sm"
                  >
                    <option value="white">White</option>
                    <option value="green">Green</option>
                    <option value="amber">Amber</option>
                    <option value="red">Red</option>
                  </select>
                </div>
                <div>
                  <label htmlFor="ioc-confidence-input" className="block text-xs font-medium text-cyberdark-500 mb-1">
                    Confidence (0-100)
                  </label>
                  <input
                    id="ioc-confidence-input"
                    type="number"
                    min={0}
                    max={100}
                    value={newConfidence}
                    onChange={(e) => setNewConfidence(Number(e.target.value))}
                    className="w-full rounded-lg border border-cyberdark-200 px-3 py-2 text-sm"
                  />
                </div>
              </div>

              <div className="flex flex-col md:flex-row gap-3 items-stretch md:items-end">
                <div className="flex-1">
                  <label htmlFor="ioc-desc-input" className="block text-xs font-medium text-cyberdark-500 mb-1">
                    Description / Context
                  </label>
                  <input
                    id="ioc-desc-input"
                    value={newDescription}
                    onChange={(e) => setNewDescription(e.target.value)}
                    placeholder="Optional notes on how/where this indicator was observed"
                    className="w-full rounded-lg border border-cyberdark-200 px-3 py-2 text-sm"
                  />
                </div>
                <div className="flex gap-2">
                  <Button type="submit" size="sm" isLoading={createBusy} disabled={!newValue.trim()}>
                    Save IOC
                  </Button>
                  <Button type="button" size="sm" variant="outline" onClick={() => setShowCreateForm(false)}>
                    Cancel
                  </Button>
                </div>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {/* Search & Filters */}
      <div className="space-y-3">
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

        <form onSubmit={handleSearchSubmit} className="flex flex-wrap gap-2 items-center">
          <input
            aria-label="Search IOCs"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            placeholder="Search IP, domain, hash, actor, or threat type..."
            className="flex-1 min-w-[220px] rounded-lg border border-cyberdark-200 px-3 py-1.5 text-sm"
          />
          <select
            aria-label="Filter by severity"
            value={severityFilter}
            onChange={(e) => { setSeverityFilter(e.target.value); setPage(1); }}
            className="rounded-lg border border-cyberdark-200 px-3 py-1.5 text-sm"
          >
            <option value="">All Severities</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
            <option value="info">Info</option>
          </select>
          <select
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
            className="rounded-lg border border-cyberdark-200 px-3 py-1.5 text-sm"
          >
            <option value="">All Statuses</option>
            <option value="new">New</option>
            <option value="active">Active</option>
            <option value="enriched">Enriched</option>
            <option value="expired">Expired</option>
            <option value="false_positive">False Positive</option>
            <option value="retired">Retired</option>
          </select>
          <Button type="submit" size="sm" variant="outline">Search</Button>
          {hasFilters && (
            <Button type="button" size="sm" variant="secondary" onClick={clearFilters}>
              Clear
            </Button>
          )}
        </form>
      </div>

      {error && <div className="rounded-lg bg-cybered-50 p-4 text-sm text-cybered-700">{error}</div>}
      {notice && (
        <div className="rounded-lg bg-emerald-500/10 border border-emerald-500/30 p-3 text-sm text-emerald-700 dark:text-emerald-300">
          {notice}
        </div>
      )}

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
          {data && data.iocs.length > 0 ? (
        <>
          <Card>
            <CardContent className="p-0">
              <table className="w-full">
                <thead>
                  <tr className="border-b border-cyberdark-200 bg-cyberdark-50">
                    <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Type</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Value</th>
                    <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Threat / Actor</th>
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
                      <td className="px-4 py-3 text-sm text-cyberdark-600 max-w-[180px] truncate">
                        {ioc.malware_family || ioc.threat_actor || '—'}
                      </td>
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
          <CardContent className="py-12 text-center text-cyberdark-400 space-y-3">
            <p className="text-lg">No IOCs found</p>
            <p className="text-sm">
              {hasFilters
                ? 'No indicators match the active search or filter criteria.'
                : 'Add suspicious IPs, domains, URLs, or file hashes to track threat intelligence.'}
            </p>
            <div className="flex justify-center gap-2">
              {hasFilters ? (
                <Button size="sm" variant="outline" onClick={clearFilters}>Clear Filters</Button>
              ) : (
                <Button size="sm" onClick={() => setShowCreateForm(true)}>+ Add First IOC</Button>
              )}
            </div>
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

              {drawerError && (
                <div className="rounded-lg bg-cybered-50 p-3 text-xs text-cybered-700 border border-cybered-200">
                  {drawerError}
                </div>
              )}

              {drawerNotice && (
                <div className="rounded-lg bg-emerald-500/10 p-3 text-xs text-emerald-700 dark:text-emerald-300 border border-emerald-500/30">
                  {drawerNotice}
                </div>
              )}

              <div className="border-t border-cyberdark-200 dark:border-dark-muted pt-4 flex flex-wrap gap-2">
                <Button size="sm" variant="outline" isLoading={drawerBusy} onClick={handleEnrichIOC}>
                  Enrich IOC
                </Button>
                <Button size="sm" variant="outline" isLoading={drawerBusy} onClick={handleCorrelateIOC}>
                  Find Correlations
                </Button>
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
