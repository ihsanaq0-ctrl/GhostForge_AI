'use client';

import { useEffect, useState } from 'react';
import Card, { CardContent } from '@/components/Card';
import Badge from '@/components/Badge';
import Button from '@/components/Button';
import Link from 'next/link';
import { api } from '@/lib/api';

export default function C2Page() {
  const [beacons, setBeacons] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Deploy form state
  const [showDeploy, setShowDeploy] = useState(false);
  const [framework, setFramework] = useState('sliver');
  const [deployDomain, setDeployDomain] = useState('');
  const [deploying, setDeploying] = useState(false);
  const [deployResult, setDeployResult] = useState<string | null>(null);

  // Teardown state
  const [teardownId, setTeardownId] = useState('');
  const [tearingDown, setTearingDown] = useState(false);

  const fetchBeacons = () => {
    setLoading(true);
    setError(null);
    api.get<{ beacons: any[] }>('/api/v1/red-team/c2/beacons')
      .then((data) => { setBeacons(data.beacons || []); setLoading(false); })
      .catch((err) => { setError(err.message || 'Failed to load beacons'); setLoading(false); });
  };

  useEffect(() => { fetchBeacons(); }, []);

  const handleDeploy = async () => {
    setDeploying(true);
    setDeployResult(null);
    try {
      const params: Record<string, any> = { framework };
      if (deployDomain.trim()) params.domain = deployDomain.trim();
      const data = await api.post('/api/v1/red-team/c2/deploy', params);
      setDeployResult(typeof data.output === 'string' ? data.output : JSON.stringify(data, null, 2));
      setTeardownId(framework);
      fetchBeacons();
    } catch (err: any) {
      setDeployResult(`Error: ${err.message}`);
    }
    setDeploying(false);
  };

  const handleTeardown = async () => {
    setTearingDown(true);
    try {
      const params: Record<string, any> = { framework };
      if (teardownId.trim()) params.deployment_id = teardownId.trim();
      await api.post('/api/v1/red-team/c2/teardown', params);
      fetchBeacons();
    } catch {
      // Silently handle — beacons refresh will show current state
    }
    setTearingDown(false);
  };

  return (
    <div className="container py-8 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-cyberdark-900">C2 Operations</h1>
          <p className="text-cyberdark-500 mt-1">Command and control infrastructure management</p>
        </div>
        <div className="flex gap-2">
          <Button size="sm" onClick={() => { setShowDeploy(!showDeploy); }}>
            {showDeploy ? 'Cancel' : 'Deploy C2'}
          </Button>
          <Button size="sm" variant="outline" onClick={fetchBeacons}>
            Refresh
          </Button>
        </div>
      </div>

      {/* Deploy form */}
      {showDeploy && (
        <Card>
          <CardContent className="space-y-4">
            <h2 className="text-lg font-semibold text-cyberdark-900">Deploy C2 Infrastructure</h2>
            <div className="grid gap-4 sm:grid-cols-3">
              <div>
                <label className="block text-sm font-medium text-cyberdark-700 mb-1">Framework</label>
                <select value={framework} onChange={(e) => setFramework(e.target.value)}
                  className="w-full rounded-lg border border-cyberdark-300 px-3 py-2 text-sm">
                  <option value="sliver">Sliver</option>
                  <option value="metasploit">Metasploit</option>
                  <option value="cobaltstrike">Cobalt Strike</option>
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-cyberdark-700 mb-1">Domain (optional)</label>
                <input type="text" value={deployDomain} onChange={(e) => setDeployDomain(e.target.value)}
                  placeholder="c2.example.com"
                  className="w-full rounded-lg border border-cyberdark-300 px-3 py-2 text-sm" />
              </div>
              <div className="flex items-end">
                <Button onClick={handleDeploy} isLoading={deploying} className="w-full">
                  Deploy
                </Button>
              </div>
            </div>
            {deployResult && (
              <div className="rounded-lg bg-green-50 p-3 text-sm text-green-700 whitespace-pre-wrap">{deployResult}</div>
            )}
          </CardContent>
        </Card>
      )}

      {loading ? (
        <div className="space-y-3">
          {Array.from({length: 3}).map((_, i) => <div key={i} className="h-16 animate-pulse rounded-lg bg-cyberdark-100" />)}
        </div>
      ) : error ? (
        <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-center">
          <p className="text-lg font-medium text-red-800">Connection Error</p>
          <p className="mt-1 text-sm text-red-600">{error}</p>
          <button onClick={fetchBeacons} className="mt-4 rounded-lg bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700">
            Retry
          </button>
        </div>
      ) : beacons.length > 0 ? (
        <div className="space-y-3">
          <h2 className="text-lg font-semibold text-cyberdark-900">{beacons.length} Beacon(s)</h2>
          {beacons.map((b: any, i: number) => (
            <Card key={i}>
              <CardContent className="flex items-center justify-between">
                <div>
                  <p className="font-medium text-cyberdark-900">{b.hostname || b.id || `Beacon ${i+1}`}</p>
                  <p className="text-sm text-cyberdark-500">{b.address || ''}</p>
                </div>
                <Badge variant={b.status === 'active' ? 'success' : 'warning'}>{b.status || 'unknown'}</Badge>
              </CardContent>
            </Card>
          ))}
        </div>
      ) : (
        <Card>
          <CardContent className="py-12 text-center text-cyberdark-400">
            <p className="text-lg">No active beacons</p>
            <p className="text-sm mt-1">Deploy C2 infrastructure using the button above or via the AI Chat.</p>
            <Link href="/chat" className="mt-3 inline-block text-sm text-ghostforge-600 underline">
              Go to AI Chat &rarr;
            </Link>
          </CardContent>
        </Card>
      )}

      {/* Teardown section */}
      {beacons.length > 0 && (
        <Card>
          <CardContent className="flex items-center justify-between">
            <div>
              <p className="font-medium text-cyberdark-900">Teardown Infrastructure</p>
              <p className="text-sm text-cyberdark-500">Remove deployed C2 servers and clean up</p>
            </div>
            <Button variant="danger" size="sm" isLoading={tearingDown} onClick={handleTeardown}>
              Teardown All
            </Button>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
