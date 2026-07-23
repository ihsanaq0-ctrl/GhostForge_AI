'use client';

import React, { useEffect, useState } from 'react';
import Card, { CardContent, CardHeader } from '@/components/Card';
import Badge from '@/components/Badge';
import { api } from '@/lib/api';

interface ToolItem {
  name: string;
  description: string;
  tool_type: string;
  version: string;
  enabled: boolean;
  healthy: boolean;
  status: string;
  supported_actions: string[];
}

export default function IntegrationsPage() {
  const [tools, setTools] = useState<ToolItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.get<{ integrations: ToolItem[]; total: number }>('/api/v1/integrations')
      .then((data) => { setTools(data.integrations); setLoading(false); })
      .catch((err) => { setError(err.message); setLoading(false); });
  }, []);

  return (
    <div className="container py-8 space-y-6">
      <div>
        <h1 className="text-3xl font-bold text-cyberdark-900">Integrations</h1>
        <p className="text-cyberdark-500 mt-1">External tool integrations and connectors</p>
      </div>

      {loading ? (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {Array.from({length: 6}).map((_, i) => (
            <div key={i} className="h-32 animate-pulse rounded-lg bg-cyberdark-100" />
          ))}
        </div>
      ) : error ? (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-red-700">{error}</div>
      ) : tools.length === 0 ? (
        <div className="rounded-lg bg-cyberdark-50 p-8 text-center text-cyberdark-500">No integrations configured.</div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {tools.map((tool) => (
            <Card key={tool.name}>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <h3 className="font-semibold text-cyberdark-900">{tool.name}</h3>
                  <Badge variant={tool.healthy ? 'success' : 'error'} size="sm">
                    {tool.healthy ? 'Healthy' : 'Unhealthy'}
                  </Badge>
                </div>
              </CardHeader>
              <CardContent>
                <p className="text-xs text-cyberdark-500 mb-2">{tool.tool_type} · v{tool.version}</p>
                <p className="text-sm text-cyberdark-700">{tool.description}</p>
                <div className="mt-2 flex flex-wrap gap-1">
                  {tool.supported_actions?.slice(0, 4).map((a: string) => (
                    <span key={a} className="rounded-full bg-cyberdark-100 px-2 py-0.5 text-xs text-cyberdark-600">{a}</span>
                  ))}
                </div>
                <div className="mt-2 text-xs text-cyberdark-400">
                  Status: {tool.status} · {tool.enabled ? 'Enabled' : 'Disabled'}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
