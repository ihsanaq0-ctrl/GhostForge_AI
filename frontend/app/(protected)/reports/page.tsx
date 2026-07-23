'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import Card, { CardContent, CardHeader } from '@/components/Card';
import Badge from '@/components/Badge';
import { api } from '@/lib/api';

export default function ReportsPage() {
  const [stats, setStats] = useState<Record<string, any>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      api.get<any>('/api/v1/alerts/stats/overview').catch(() => null),
      api.get<any>('/api/v1/cases/stats/overview').catch(() => null),
      api.get<any>('/api/v1/iocs/stats/overview').catch(() => null),
      api.get<any>('/api/v1/orchestration/stats').catch(() => null),
    ]).then(([alerts, cases, iocs, orch]) => {
      if (!alerts && !cases && !iocs && !orch) {
        setError('Unable to load report data. Ensure the backend is running.');
      } else {
        setStats({
          total_alerts: alerts?.total ?? '—',
          active_cases: cases?.active_cases ?? '—',
          total_iocs: iocs?.total ?? '—',
          total_tasks: orch?.total_tasks ?? '—',
        });
      }
      setLoading(false);
    }).catch(() => {
      setError('Unable to load report data. Ensure the backend is running.');
      setLoading(false);
    });
  }, []);

  return (
    <div className="container py-8 space-y-6">
      <div>
        <h1 className="text-3xl font-bold text-cyberdark-900">Reports & Analytics</h1>
        <p className="text-cyberdark-500 mt-1">Platform overview and AI-generated reports</p>
      </div>

      {/* Live stats */}
      {loading ? (
        <div className="grid gap-4 md:grid-cols-4">
          {Array.from({length: 4}).map((_, i) => (
            <div key={i} className="h-24 animate-pulse rounded-xl bg-cyberdark-200" />
          ))}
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
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Card><CardContent className="text-center py-6">
            <p className="text-3xl font-bold text-cyberdark-900">{stats.total_alerts}</p>
            <p className="text-sm text-cyberdark-500 mt-1">Total Alerts</p>
          </CardContent></Card>
          <Card><CardContent className="text-center py-6">
            <p className="text-3xl font-bold text-cyberdark-900">{stats.active_cases}</p>
            <p className="text-sm text-cyberdark-500 mt-1">Active Cases</p>
          </CardContent></Card>
          <Card><CardContent className="text-center py-6">
            <p className="text-3xl font-bold text-cyberdark-900">{stats.total_iocs}</p>
            <p className="text-sm text-cyberdark-500 mt-1">Total IOCs</p>
          </CardContent></Card>
          <Card><CardContent className="text-center py-6">
            <p className="text-3xl font-bold text-cyberdark-900">{stats.total_tasks}</p>
            <p className="text-sm text-cyberdark-500 mt-1">Total Tasks</p>
          </CardContent></Card>
        </div>
      )}

      {/* Ask Chat section */}
      <Card className="bg-ghostforge-50 border-ghostforge-200">
        <CardContent className="text-center py-8">
          <p className="text-lg font-semibold text-ghostforge-800">Ask the AI Assistant</p>
          <p className="mt-1 text-sm text-ghostforge-600">
            Use the chatbot to generate custom reports on the fly.
          </p>
          <Link
            href="/chat"
            className="mt-4 inline-block rounded-lg bg-ghostforge-500 px-5 py-2 text-sm font-medium text-white hover:bg-ghostforge-600"
          >
            Go to AI Chat
          </Link>
        </CardContent>
      </Card>

      {/* Report templates */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {[
          { title: 'Weekly Security Briefing', desc: 'Alert trends, case resolution stats, top threats' },
          { title: 'Agent Performance', desc: 'Task success rates, confidence trends, learning data' },
          { title: 'Threat Intelligence Brief', desc: 'IOC trends, actor profiles, campaign correlations' },
        ].map((r) => (
          <Card key={r.title}>
            <CardHeader>
              <div className="flex items-center justify-between">
                <h3 className="font-semibold text-cyberdark-900">{r.title}</h3>
                <Badge variant="info" size="sm">Ask Chat</Badge>
              </div>
            </CardHeader>
            <CardContent>
              <p className="text-sm text-cyberdark-600">{r.desc}</p>
              <Link
                href="/chat"
                className="mt-3 inline-block rounded-lg bg-cyberdark-800 px-3 py-1.5 text-xs text-white hover:bg-cyberdark-700"
              >
                Generate via Chat &rarr;
              </Link>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
