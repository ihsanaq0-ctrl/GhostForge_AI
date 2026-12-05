'use client';

import { useState } from 'react';
import Card, { CardContent, CardHeader } from '@/components/Card';
import { api } from '@/lib/api';

export default function PurpleTeamPage() {
  const [name, setName] = useState('');
  const [target, setTarget] = useState('');
  const [targetType, setTargetType] = useState<'ip' | 'cidr' | 'domain'>('ip');
  const [attackScenario, setAttackScenario] = useState('');
  const [approvalId, setApprovalId] = useState('');
  const [results, setResults] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runExercise = async () => {
    if (!target.trim()) { setError('Enter a target'); return; }
    if (!attackScenario.trim()) { setError('Enter an attack scenario'); return; }
    setLoading(true); setError(null); setResults(null);
    try {
      const data = await api.post('/api/v1/red-team/purple/exercise', {
        name: name.trim() || `Purple-${target.trim()}`,
        target: target.trim(),
        target_type: targetType,
        attack_scenario: attackScenario.trim(),
        ...(approvalId.trim() ? { approval_id: Number(approvalId.trim()) } : {}),
      });
      setResults(data);
    } catch (err: any) {
      setError(err.message);
    }
    setLoading(false);
  };

  return (
    <div className="container py-8 space-y-6">
      <div>
        <h1 className="text-3xl font-bold text-cyberdark-900">Purple Team</h1>
        <p className="text-cyberdark-500 mt-1">Coordinated purple team exercises</p>
      </div>

      <Card className="max-w-lg">
        <CardHeader><h2 className="text-lg font-semibold text-cyberdark-900">Run Exercise</h2></CardHeader>
        <CardContent className="space-y-4">
          <div>
            <label htmlFor="purple-name" className="block text-sm font-medium text-cyberdark-700">Exercise Name</label>
            <input id="purple-name" type="text" value={name} onChange={(e) => setName(e.target.value)}
              placeholder="MITRE T1059 Detection Validation"
              className="mt-1 w-full rounded-lg border border-cyberdark-300 px-3 py-2 text-sm focus:border-ghostforge-500 focus:outline-none" />
          </div>
          <div className="grid gap-4 sm:grid-cols-3">
            <div className="sm:col-span-2">
              <label htmlFor="purple-target" className="block text-sm font-medium text-cyberdark-700">Target</label>
              <input id="purple-target" type="text" value={target} onChange={(e) => setTarget(e.target.value)}
                placeholder="IP, domain, or CIDR range"
                className="mt-1 w-full rounded-lg border border-cyberdark-300 px-3 py-2 text-sm focus:border-ghostforge-500 focus:outline-none" />
            </div>
            <div>
              <label htmlFor="purple-target-type" className="block text-sm font-medium text-cyberdark-700">Type</label>
              <select id="purple-target-type" value={targetType} onChange={(e) => setTargetType(e.target.value as 'ip' | 'cidr' | 'domain')}
                className="mt-1 w-full rounded-lg border border-cyberdark-300 px-3 py-2 text-sm">
                <option value="ip">IP</option>
                <option value="cidr">CIDR</option>
                <option value="domain">Domain</option>
              </select>
            </div>
          </div>
          <div>
            <label htmlFor="purple-scenario" className="block text-sm font-medium text-cyberdark-700">Attack Scenario</label>
            <textarea id="purple-scenario" rows={3} value={attackScenario} onChange={(e) => setAttackScenario(e.target.value)}
              placeholder="Describe TTPs and detection criteria..."
              className="mt-1 w-full rounded-lg border border-cyberdark-300 px-3 py-2 text-sm focus:border-ghostforge-500 focus:outline-none" />
          </div>
          <div>
            <label htmlFor="purple-approval" className="block text-sm font-medium text-cyberdark-700">Approval ID (optional)</label>
            <input id="purple-approval" type="number" value={approvalId} onChange={(e) => setApprovalId(e.target.value)}
              placeholder="Approved request ID"
              className="mt-1 w-full rounded-lg border border-cyberdark-300 px-3 py-2 text-sm focus:border-ghostforge-500 focus:outline-none" />
          </div>
          <button onClick={runExercise} disabled={loading}
            className="w-full rounded-lg bg-ghostforge-600 px-4 py-2 text-sm font-medium text-white hover:bg-ghostforge-700 disabled:opacity-50">
            {loading ? 'Running...' : 'Run Exercise'}
          </button>
        </CardContent>
      </Card>

      {error && <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}

      {results && (
        <Card>
          <CardHeader><h2 className="text-lg font-semibold text-cyberdark-900">Results</h2></CardHeader>
          <CardContent>
            <pre className="max-h-96 overflow-auto rounded-lg bg-cyberdark-50 p-4 text-sm">{JSON.stringify(results, null, 2)}</pre>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
