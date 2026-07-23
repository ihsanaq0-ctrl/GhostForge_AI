'use client';

import { useEffect, useState } from 'react';
import Card, { CardContent } from '@/components/Card';
import Badge from '@/components/Badge';
import Link from 'next/link';
import { api } from '@/lib/api';

export default function FindingsPage() {
  const [findings, setFindings] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // Fetch findings from the most recent campaign if available
    api.get<any>('/api/v1/red-team/campaigns').then(async (data: any) => {
      const campaigns = data.campaigns || data || [];
      if (campaigns.length > 0) {
        const lastId = campaigns[campaigns.length - 1]?.id || campaigns[campaigns.length - 1]?.campaign_id;
        if (lastId) {
          const f = await api.get<{ findings: any[] }>(`/api/v1/red-team/campaigns/${lastId}/findings`).catch(() => null);
          if (f?.findings) setFindings(f.findings);
        }
      }
      setLoading(false);
    }).catch((err) => {
      setError(err.message || 'Failed to load findings');
      setLoading(false);
    });
  }, []);

  return (
    <div className="container py-8 space-y-6">
      <div>
        <h1 className="text-3xl font-bold text-cyberdark-900">Findings</h1>
        <p className="text-cyberdark-500 mt-1">Campaign findings and vulnerability data</p>
      </div>

      {loading ? (
        <div className="space-y-3">
          {Array.from({length: 4}).map((_, i) => <div key={i} className="h-20 animate-pulse rounded-lg bg-cyberdark-100" />)}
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
      ) : findings.length === 0 ? (
        <Card className="bg-cyberdark-50">
          <CardContent className="text-center py-8 text-cyberdark-500">
            <p>No findings yet.</p>
            <Link href="/chat" className="mt-2 inline-block text-sm text-ghostforge-600 underline">Ask the AI to run a campaign</Link>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {findings.map((f: any, i: number) => (
            <Card key={i}>
              <CardContent>
                <div className="flex items-center justify-between">
                  <h3 className="font-semibold text-cyberdark-900">{f.title || f.name || `Finding ${i+1}`}</h3>
                  <Badge variant={f.severity === 'critical' || f.severity === 'high' ? 'error' : f.severity === 'medium' ? 'warning' : 'default'}>
                    {f.severity || 'info'}
                  </Badge>
                </div>
                {f.description && <p className="mt-1 text-sm text-cyberdark-600">{f.description}</p>}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
