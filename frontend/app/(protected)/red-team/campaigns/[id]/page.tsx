'use client';

import { useEffect, useState, use } from 'react';
import { useRouter } from 'next/navigation';
import Card, { CardContent } from '@/components/Card';
import Badge from '@/components/Badge';
import { api } from '@/lib/api';

interface CampaignData {
  campaign_id: number | string;
  name?: string;
  status: string;
  state?: string;
  target?: string;
  phases_completed?: number;
  phases_total?: number;
  findings_count?: number;
  phases?: { name: string; status: string; steps: number }[];
}

const PHASE_COLORS: Record<string, 'success' | 'info' | 'warning' | 'default'> = {
  completed: 'success',
  running: 'info',
  pending: 'default',
  failed: 'warning',
};

export default function CampaignDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const [data, setData] = useState<CampaignData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.get<CampaignData>(`/api/v1/red-team/campaigns/${id}`)
      .then((res) => { setData(res); setLoading(false); })
      .catch((err) => { setError(err.message); setLoading(false); });
  }, [id]);

  if (loading) {
    return (
      <div className="min-h-screen bg-cyberdark-50 p-6">
        <div className="mx-auto max-w-7xl">
          <div className="flex justify-center py-20">
            <div className="h-8 w-8 animate-spin rounded-full border-4 border-ghostforge-200 border-t-ghostforge-600" />
          </div>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="min-h-screen bg-cyberdark-50 p-6">
        <div className="mx-auto max-w-7xl">
          <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-red-700">{error}</div>
          <button onClick={() => router.push('/red-team/campaigns')} className="mt-4 text-sm text-ghostforge-600 hover:underline">
            &larr; Back to campaigns
          </button>
        </div>
      </div>
    );
  }

  if (!data) return null;

  const progress = data.phases_total ? Math.round((data.phases_completed || 0) / data.phases_total * 100) : 0;

  return (
    <div className="min-h-screen bg-cyberdark-50 p-6">
      <div className="mx-auto max-w-7xl space-y-6">
        {/* Back link */}
        <button onClick={() => router.push('/red-team/campaigns')} className="text-sm text-ghostforge-600 hover:underline">
          &larr; Back to campaigns
        </button>

        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-cyberdark-900">
              {data.name || `Campaign ${String(data.campaign_id ?? id).slice(0, 8)}`}
            </h1>
            {data.target && <p className="text-sm text-cyberdark-500">Target: {data.target}</p>}
          </div>
          <Badge variant={(data.status || data.state) === 'completed' ? 'success' : (data.status || data.state) === 'running' ? 'info' : 'default'}>
            {data.status || data.state}
          </Badge>
        </div>

        {/* Progress bar */}
        {data.phases_total && (
          <div className="rounded-lg bg-white p-4 shadow-sm">
            <div className="flex items-center justify-between text-sm mb-2">
              <span className="font-medium text-cyberdark-700">Progress</span>
              <span className="text-cyberdark-500">{data.phases_completed || 0}/{data.phases_total} phases</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-cyberdark-200">
              <div className="h-full rounded-full bg-ghostforge-500 transition-all duration-500" style={{ width: `${progress}%` }} />
            </div>
          </div>
        )}

        {/* Summary stats */}
        <div className="grid gap-4 sm:grid-cols-3">
          <Card>
            <CardContent className="text-center py-6">
              <p className="text-3xl font-bold text-cyberdark-900">{data.findings_count ?? '—'}</p>
              <p className="text-sm text-cyberdark-500 mt-1">Findings</p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="text-center py-6">
              <p className="text-3xl font-bold text-cyberdark-900">{data.phases_completed ?? '—'}</p>
              <p className="text-sm text-cyberdark-500 mt-1">Phases Done</p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="text-center py-6">
              <p className="text-3xl font-bold text-cyberdark-900">{data.phases_total ?? '—'}</p>
              <p className="text-sm text-cyberdark-500 mt-1">Total Phases</p>
            </CardContent>
          </Card>
        </div>

        {/* Phase Timeline */}
        {data.phases && data.phases.length > 0 && (
          <div className="space-y-4">
            <h2 className="text-lg font-semibold text-cyberdark-900">Phase Timeline</h2>
            {data.phases.map((phase, i) => (
              <Card key={phase.name || i}>
                <CardContent>
                  <div className="flex items-center justify-between">
                    <div>
                      <h3 className="font-semibold text-cyberdark-900">{phase.name}</h3>
                      <p className="text-sm text-cyberdark-500">{phase.steps} step(s)</p>
                    </div>
                    <Badge variant={PHASE_COLORS[phase.status] || 'default'}>{phase.status}</Badge>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
