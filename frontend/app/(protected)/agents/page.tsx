'use client';

import React, { useEffect, useState } from 'react';
import Card, { CardContent, CardHeader } from '@/components/Card';
import Badge from '@/components/Badge';
import { api } from '@/lib/api';
import type { AgentInfo } from '@/lib/types';

export default function AgentsPage() {
  const [agents, setAgents] = useState<AgentInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.get<{ agents: AgentInfo[]; total: number }>('/api/v1/agents')
      .then((data) => { setAgents(data.agents); setLoading(false); })
      .catch((err) => { setError(err.message); setLoading(false); });
  }, []);

  return (
    <div className="container py-8 space-y-6">
      <div>
        <h1 className="text-3xl font-bold text-cyberdark-900">Agents</h1>
        <p className="text-cyberdark-500 mt-1">Agent registry and management</p>
      </div>

      {loading ? (
        <div className="space-y-4">
          {Array.from({length: 5}).map((_, i) => (
            <div key={i} className="h-20 animate-pulse rounded-lg bg-cyberdark-100" />
          ))}
        </div>
      ) : error ? (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-red-700">{error}</div>
      ) : agents.length === 0 ? (
        <div className="rounded-lg bg-cyberdark-50 p-8 text-center text-cyberdark-500">No agents registered.</div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {agents.map((agent) => (
            <Card key={agent.name}>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <h3 className="font-semibold text-cyberdark-900">{agent.name}</h3>
                  <Badge variant={agent.status === 'idle' ? 'success' : agent.healthy ? 'info' : 'error'} size="sm">
                    {agent.status}
                  </Badge>
                </div>
              </CardHeader>
              <CardContent>
                <p className="text-xs text-cyberdark-500 mb-2">{agent.agent_type}</p>
                <div className="flex flex-wrap gap-1">
                  {agent.capabilities.map((cap) => (
                    <span key={cap} className="rounded-full bg-ghostforge-100 px-2 py-0.5 text-xs text-ghostforge-700">
                      {cap}
                    </span>
                  ))}
                </div>
                <div className="mt-3 flex items-center gap-2 text-xs text-cyberdark-400">
                  <span>v{agent.version}</span>
                  <span>·</span>
                  <span>{agent.healthy ? '✅ Healthy' : '❌ Unhealthy'}</span>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
