'use client';

import React, { useEffect, useState } from 'react';
import Card, { CardContent } from '@/components/Card';
import Badge from '@/components/Badge';
import { api } from '@/lib/api';

interface AuditEntry {
  id: number;
  user_id?: number;
  action: string;
  resource_type: string;
  resource_id?: string;
  status: string;
  ip_address?: string;
  created_at: string;
}

export default function AuditPage() {
  const [logs, setLogs] = useState<AuditEntry[]>([]);
  const [filter, setFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.get<{ logs: AuditEntry[]; total: number }>('/api/v1/audit/logs')
      .then((data) => { setLogs(data.logs); setLoading(false); })
      .catch((err) => { setError(err.message); setLoading(false); });
  }, []);

  const filtered = filter
    ? logs.filter((l) => l.action.toLowerCase().includes(filter.toLowerCase()) || (l.resource_type || '').includes(filter))
    : logs;

  return (
    <div className="container py-8 space-y-6">
      <div>
        <h1 className="text-3xl font-bold text-cyberdark-900">Audit Log</h1>
        <p className="text-cyberdark-500 mt-1">Security and operational audit trail</p>
      </div>

      <div>
        <label htmlFor="audit-filter-input" className="sr-only">Filter audit logs</label>
        <input
          id="audit-filter-input"
          type="text"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          placeholder="Filter by action or resource..."
          className="w-full rounded-lg border border-cyberdark-300 px-4 py-2 text-sm focus:border-ghostforge-500 focus:outline-none"
        />
      </div>

      {loading ? (
        <div className="space-y-2">
          {Array.from({length: 5}).map((_, i) => (
            <div key={i} className="h-12 animate-pulse rounded-lg bg-cyberdark-100" />
          ))}
        </div>
      ) : error ? (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-red-700">{error}</div>
      ) : filtered.length === 0 ? (
        <div className="rounded-lg bg-cyberdark-50 p-8 text-center text-cyberdark-500">No audit logs found.</div>
      ) : (
        <Card elevated>
          <CardContent>
            <div className="space-y-2">
              {filtered.map((log) => (
                <div key={log.id} className="flex items-center justify-between rounded-lg bg-cyberdark-50 p-3 text-sm">
                  <div className="flex items-center gap-3">
                    <span className="font-mono text-xs text-cyberdark-400">#{log.id}</span>
                    <span className="font-medium text-cyberdark-900">{log.action}</span>
                    <span className="text-cyberdark-500">{log.resource_type}</span>
                    {log.resource_id && <span className="text-xs text-cyberdark-400">({log.resource_id})</span>}
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="text-xs text-cyberdark-400">{log.created_at}</span>
                    <Badge variant={log.status === 'success' || log.status === 'completed' ? 'success' : 'error'} size="sm">
                      {log.status}
                    </Badge>
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
