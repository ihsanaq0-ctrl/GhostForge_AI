'use client';

import { useEffect, useState } from 'react';
import Card, { CardContent, CardHeader } from '@/components/Card';
import Badge from '@/components/Badge';
import { api } from '@/lib/api';

const STATUS_COLORS: Record<string, 'info' | 'success' | 'warning' | 'error'> = {
  running: 'info',
  completed: 'success',
  planning: 'warning',
  failed: 'error',
};

const PHASE_LABELS: Record<string, string> = {
  recon: 'Recon',
  scanning: 'Scanning',
  verification: 'Verification',
  exploitation: 'Exploitation',
  reporting: 'Reporting',
};

export default function RedTeamCampaigns() {
  const [campaigns, setCampaigns] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showNew, setShowNew] = useState(false);
  const [selectedTarget, setSelectedTarget] = useState('');

  useEffect(() => {
    api.get<{ campaigns: any[] }>('/api/v1/red-team/campaigns')
      .then((data) => { setCampaigns(data.campaigns || []); setLoading(false); })
      .catch((err) => { setError(err.message); setLoading(false); });
  }, []);

  const handleLaunch = async () => {
    if (!selectedTarget.trim()) return;
    try {
      await api.post('/api/v1/red-team/campaigns', { target: selectedTarget, phases: Object.keys(PHASE_LABELS) });
      setShowNew(false);
      setSelectedTarget('');
      window.location.reload();
    } catch (err: any) {
      alert('Failed to create campaign: ' + err.message);
    }
  };

  return (
    <div className="min-h-screen bg-cyberdark-50 p-6">
      <div className="mx-auto max-w-7xl space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-cyberdark-900">Red Team Campaigns</h1>
            <p className="text-sm text-cyberdark-500">Multi-phase penetration testing campaigns</p>
          </div>
          <button
            onClick={() => setShowNew(!showNew)}
            className="rounded-lg bg-cybered-600 px-4 py-2 text-sm font-medium text-white hover:bg-cybered-700"
          >
            {showNew ? 'Cancel' : '+ New Campaign'}
          </button>
        </div>

        {showNew && (
          <Card elevated>
            <CardHeader><h2 className="text-lg font-semibold text-cyberdark-900">New Campaign</h2></CardHeader>
            <CardContent>
              <div className="space-y-4">
                <div>
                  <label className="block text-sm font-medium text-cyberdark-700">Target</label>
                  <input type="text" value={selectedTarget} onChange={(e) => setSelectedTarget(e.target.value)}
                    placeholder="IP, domain, or CIDR range"
                    className="mt-1 w-full rounded-lg border border-cyberdark-300 px-3 py-2 text-sm focus:border-cybered-500 focus:outline-none" />
                </div>
                <button onClick={handleLaunch}
                  className="rounded-lg bg-cybered-600 px-4 py-2 text-sm font-medium text-white hover:bg-cybered-700">
                  Launch Campaign
                </button>
              </div>
            </CardContent>
          </Card>
        )}

        {loading ? (
          <div className="space-y-4">
            {Array.from({length: 3}).map((_, i) => <div key={i} className="h-24 animate-pulse rounded-lg bg-cyberdark-100" />)}
          </div>
        ) : error ? (
          <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-red-700">{error}</div>
        ) : campaigns.length === 0 ? (
          <div className="rounded-lg bg-cyberdark-50 p-8 text-center text-cyberdark-500">No campaigns yet. Start one above!</div>
        ) : (
          <div className="space-y-4">
            {campaigns.map((c: any) => (
              <Card key={c.id || c.campaign_id} elevated>
                <CardContent>
                  <div className="flex items-center justify-between">
                    <div>
                      <h3 className="font-semibold text-cyberdark-900">{c.id || c.campaign_id}</h3>
                      <p className="text-sm text-cyberdark-500">{c.target}</p>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="text-sm text-cyberdark-500">{(c.findings || 0)} finding(s)</span>
                      <Badge variant={STATUS_COLORS[c.status] || 'info'}>{c.status}</Badge>
                    </div>
                  </div>
                  <div className="mt-3 flex flex-wrap gap-2">
                    {(c.phases || []).map((phase: string) => (
                      <Badge key={phase} variant="default" size="sm">{PHASE_LABELS[phase] || phase}</Badge>
                    ))}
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
