'use client';

import { useEffect, useState } from 'react';
import Card, { CardContent, CardHeader } from '@/components/Card';
import Badge from '@/components/Badge';
import Link from 'next/link';
import { api } from '@/lib/api';

export default function C2Page() {
  const [beacons, setBeacons] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.get<{ beacons: any[] }>('/api/v1/red-team/c2/beacons')
      .then((data) => { setBeacons(data.beacons || []); setLoading(false); })
      .catch(() => setLoading(false));
  }, []);

  return (
    <div className="container py-8 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-cyberdark-900">C2 Operations</h1>
          <p className="text-cyberdark-500 mt-1">Command and control infrastructure management</p>
        </div>
      </div>

      <Card className="bg-ghostforge-50 border-ghostforge-200">
        <CardContent className="text-center py-6">
          <p className="text-sm text-ghostforge-600">
            Use the AI Chat to deploy C2 infrastructure, check beacons, and manage operations.
          </p>
          <Link href="/chat" className="mt-2 inline-block text-sm font-medium text-ghostforge-700 underline hover:no-underline">
            Go to AI Chat →
          </Link>
        </CardContent>
      </Card>

      {loading ? (
        <div className="space-y-3">
          {Array.from({length: 3}).map((_, i) => <div key={i} className="h-16 animate-pulse rounded-lg bg-cyberdark-100" />)}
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
      ) : null}
    </div>
  );
}
