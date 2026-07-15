'use client';

import { useState } from 'react';
import Card, { CardContent, CardHeader } from '@/components/Card';
import Badge from '@/components/Badge';
import Link from 'next/link';
import { api } from '@/lib/api';

export default function PurpleTeamPage() {
  const [target, setTarget] = useState('');
  const [results, setResults] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runExercise = async () => {
    if (!target.trim()) { setError('Enter a target'); return; }
    setLoading(true); setError(null); setResults(null);
    try {
      const data = await api.post('/api/v1/red-team/purple/exercise', { target });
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
            <label className="block text-sm font-medium text-cyberdark-700">Target</label>
            <input type="text" value={target} onChange={(e) => setTarget(e.target.value)}
              placeholder="IP, domain, or CIDR range"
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
