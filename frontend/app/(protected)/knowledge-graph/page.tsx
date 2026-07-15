'use client';

import React, { useEffect, useState } from 'react';
import Card, { CardContent, CardHeader } from '@/components/Card';
import Badge from '@/components/Badge';
import { api } from '@/lib/api';

export default function KnowledgeGraphPage() {
  const [stats, setStats] = useState<Record<string, any>>({});
  const [entities, setEntities] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      api.get<Record<string, any>>('/api/v1/knowledge-graph/stats').catch(() => null),
      api.get<any[]>('/api/v1/knowledge-graph/entities').catch(() => null),
    ]).then(([statsData, entitiesData]) => {
      if (statsData) setStats(statsData);
      if (entitiesData) setEntities(entitiesData);
      setLoading(false);
    }).catch((err) => { setError(err.message); setLoading(false); });
  }, []);

  // Group entities by type for the breakdown
  const typeCounts: Record<string, number> = {};
  entities.forEach((e) => {
    const t = e.entity_type || e.type || 'unknown';
    typeCounts[t] = (typeCounts[t] || 0) + 1;
  });
  const typesList = Object.entries(typeCounts).sort((a, b) => b[1] - a[1]);

  return (
    <div className="container py-8 space-y-6">
      <div>
        <h1 className="text-3xl font-bold text-cyberdark-900">Knowledge Graph</h1>
        <p className="text-cyberdark-500 mt-1">Entity relationship visualization and graph-based analysis</p>
      </div>

      {loading ? (
        <div className="grid gap-6 md:grid-cols-3">
          {Array.from({length: 3}).map((_, i) => (
            <div key={i} className="h-24 animate-pulse rounded-lg bg-cyberdark-100" />
          ))}
        </div>
      ) : error ? (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-red-700">{error}</div>
      ) : (
        <>
          <div className="grid gap-6 md:grid-cols-3">
            <Card elevated>
              <CardContent className="text-center">
                <p className="text-3xl font-bold text-cyberdark-900">{stats.total_entities ?? entities.length}</p>
                <p className="text-sm text-cyberdark-500">Entities</p>
              </CardContent>
            </Card>
            <Card elevated>
              <CardContent className="text-center">
                <p className="text-3xl font-bold text-cyberdark-900">{stats.total_relationships ?? 0}</p>
                <p className="text-sm text-cyberdark-500">Relationships</p>
              </CardContent>
            </Card>
            <Card elevated>
              <CardContent className="text-center">
                <p className="text-3xl font-bold text-cyberdark-900">{typesList.length}</p>
                <p className="text-sm text-cyberdark-500">Entity Types</p>
              </CardContent>
            </Card>
          </div>

          {typesList.length > 0 && (
            <Card>
              <CardHeader>
                <h2 className="text-lg font-semibold text-cyberdark-900">Entity Types</h2>
              </CardHeader>
              <CardContent>
                <div className="space-y-3">
                  {typesList.map(([type, count]) => (
                    <div key={type} className="flex items-center justify-between text-sm">
                      <span className="text-cyberdark-700">{type.replace(/_/g, ' ')}</span>
                      <Badge variant="default" size="sm">{count}</Badge>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
