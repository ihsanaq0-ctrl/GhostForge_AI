'use client';

import { useEffect, useState, useCallback } from 'react';
import Link from 'next/link';
import Card, { CardContent, CardHeader } from '@/components/Card';
import Badge from '@/components/Badge';
import { api } from '@/lib/api';

const STATUS_COLORS: Record<string, 'info' | 'success' | 'warning' | 'error'> = {
  running: 'info',
  approved: 'info',
  completed: 'success',
  draft: 'warning',
  planning: 'warning',
  failed: 'error',
};

const PHASE_LABELS: Record<string, string> = {
  reconnaissance: 'Reconnaissance',
  scanning: 'Scanning',
  exploitation: 'Exploitation',
  post_exploitation: 'Post-Exploitation',
};

export default function RedTeamCampaigns() {
  const [campaigns, setCampaigns] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showNew, setShowNew] = useState(false);
  const [campaignName, setCampaignName] = useState('');
  const [selectedTarget, setSelectedTarget] = useState('');
  const [targetType, setTargetType] = useState<'ip' | 'cidr' | 'domain'>('ip');
  const [approvalId, setApprovalId] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const fetchCampaigns = useCallback(() => {
    setLoading(true);
    setError(null);
    api.get<{ campaigns: any[] }>('/api/v1/red-team/campaigns')
      .then((data) => { setCampaigns(data.campaigns || []); setLoading(false); })
      .catch((err) => { setError(err.message); setLoading(false); });
  }, []);

  useEffect(() => {
    fetchCampaigns();
  }, [fetchCampaigns]);

  const handleLaunch = async () => {
    if (!selectedTarget.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      const payload: Record<string, unknown> = {
        name: campaignName.trim() || `Campaign-${selectedTarget.trim()}`,
        target: selectedTarget.trim(),
        target_type: targetType,
        phases: Object.keys(PHASE_LABELS),
      };
      if (approvalId.trim()) {
        payload.approval_id = Number(approvalId.trim());
      }
      await api.post('/api/v1/red-team/campaigns', payload);
      setShowNew(false);
      setCampaignName('');
      setSelectedTarget('');
      setApprovalId('');
      fetchCampaigns();
    } catch (err: any) {
      setError('Failed to create campaign: ' + err.message);
    } finally {
      setSubmitting(false);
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
                  <label htmlFor="campaign-name" className="block text-sm font-medium text-cyberdark-700">Campaign Name</label>
                  <input id="campaign-name" type="text" value={campaignName} onChange={(e) => setCampaignName(e.target.value)}
                    placeholder="Q4 Perimeter Assessment"
                    className="mt-1 w-full rounded-lg border border-cyberdark-300 px-3 py-2 text-sm focus:border-cybered-500 focus:outline-none" />
                </div>
                <div className="grid gap-4 sm:grid-cols-3">
                  <div className="sm:col-span-2">
                    <label htmlFor="campaign-target" className="block text-sm font-medium text-cyberdark-700">Target</label>
                    <input id="campaign-target" type="text" value={selectedTarget} onChange={(e) => setSelectedTarget(e.target.value)}
                      placeholder="IP, domain, or CIDR range"
                      className="mt-1 w-full rounded-lg border border-cyberdark-300 px-3 py-2 text-sm focus:border-cybered-500 focus:outline-none" />
                  </div>
                  <div>
                    <label htmlFor="campaign-target-type" className="block text-sm font-medium text-cyberdark-700">Target Type</label>
                    <select id="campaign-target-type" value={targetType} onChange={(e) => setTargetType(e.target.value as 'ip' | 'cidr' | 'domain')}
                      className="mt-1 w-full rounded-lg border border-cyberdark-300 px-3 py-2 text-sm">
                      <option value="ip">IP Address</option>
                      <option value="cidr">CIDR Range</option>
                      <option value="domain">Domain</option>
                    </select>
                  </div>
                </div>
                <div>
                  <label htmlFor="campaign-approval-id" className="block text-sm font-medium text-cyberdark-700">Approval ID (if required)</label>
                  <input id="campaign-approval-id" type="number" value={approvalId} onChange={(e) => setApprovalId(e.target.value)}
                    placeholder="Approved request ID"
                    className="mt-1 w-full rounded-lg border border-cyberdark-300 px-3 py-2 text-sm focus:border-cybered-500 focus:outline-none" />
                </div>
                <button onClick={handleLaunch} disabled={submitting}
                  className="rounded-lg bg-cybered-600 px-4 py-2 text-sm font-medium text-white hover:bg-cybered-700 disabled:opacity-50">
                  {submitting ? 'Launching...' : 'Launch Campaign'}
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
          error.includes('UNSAFE_FEATURES_ENABLED') || error.includes('disabled') ? (
            <div className="rounded-xl border border-amber-200 bg-amber-50 p-6 text-sm text-amber-800 space-y-2">
              <p className="text-base font-semibold">Red Team Operations Disabled</p>
              <p>{error}</p>
              <p className="text-xs opacity-90">
                To test Red Team campaigns in local development, set <code className="rounded px-1.5 py-0.5 bg-black/10 dark:bg-white/10">UNSAFE_FEATURES_ENABLED=true</code> in <code className="rounded px-1.5 py-0.5 bg-black/10 dark:bg-white/10">backend/.env</code>, restart the backend, and ensure Rules of Engagement targets are configured.
              </p>
            </div>
          ) : (
            <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>
          )
        ) : campaigns.length === 0 ? (
          <div className="rounded-lg bg-cyberdark-50 p-8 text-center text-cyberdark-500">No campaigns yet. Start one above!</div>
        ) : (
          <div className="space-y-4">
            {campaigns.map((c: any) => {
              const cid = c.campaign_id ?? c.id;
              return (
                <Card key={cid} elevated>
                  <CardContent>
                    <div className="flex items-center justify-between">
                      <div>
                        <Link href={`/red-team/campaigns/${cid}`} className="font-semibold text-cyberdark-900 hover:text-ghostforge-600">
                          {c.name || `Campaign #${cid}`}
                        </Link>
                        <p className="text-sm text-cyberdark-500">{c.target}</p>
                      </div>
                      <div className="flex items-center gap-3">
                        <span className="text-sm text-cyberdark-500">{c.findings_count ?? 0} finding(s)</span>
                        <Badge variant={STATUS_COLORS[c.status || c.state] || 'info'}>{c.status || c.state}</Badge>
                      </div>
                    </div>
                    <div className="mt-3 flex flex-wrap gap-2">
                      {(c.phases || []).map((phase: string) => (
                        <Badge key={phase} variant="default" size="sm">{PHASE_LABELS[phase] || phase}</Badge>
                      ))}
                    </div>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
