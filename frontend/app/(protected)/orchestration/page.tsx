'use client';

import React, { useEffect, useState } from 'react';
import Card, { CardContent, CardHeader } from '@/components/Card';
import Badge from '@/components/Badge';
import { api } from '@/lib/api';

interface TaskItem {
  task_id: string;
  status: string;
  task_type: string;
  created_at: string;
}

export default function OrchestrationPage() {
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [stats, setStats] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      api.get<{ tasks: TaskItem[]; total: number }>('/api/v1/orchestration/stats').catch(() => null),
    ]).then(([statsData]) => {
      if (statsData) setStats(statsData as unknown as Record<string, number>);
      setLoading(false);
    }).catch((err) => { setError(err.message); setLoading(false); });
  }, []);

  return (
    <div className="container py-8 space-y-6">
      <div>
        <h1 className="text-3xl font-bold text-cyberdark-900">Orchestration</h1>
        <p className="text-cyberdark-500 mt-1">Task orchestration and workflow management</p>
      </div>

      {loading ? (
        <div className="h-32 animate-pulse rounded-lg bg-cyberdark-100" />
      ) : error ? (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-red-700">{error}</div>
      ) : (
        <>
          <div className="grid gap-4 md:grid-cols-5">
            {[
              { label: 'Total', key: 'total_tasks', color: 'text-cyberdark-900' },
              { label: 'Active', key: 'active_tasks', color: 'text-blue-600' },
              { label: 'Completed', key: 'completed_tasks', color: 'text-green-600' },
              { label: 'Failed', key: 'failed_tasks', color: 'text-red-600' },
              { label: 'Cancelled', key: 'cancelled_tasks', color: 'text-cyberdark-500' },
            ].map(({ label, key, color }) => (
              <Card key={key}>
                <CardContent>
                  <p className="text-sm text-cyberdark-500">{label}</p>
                  <p className={`text-2xl font-bold ${color}`}>{stats[key] ?? 0}</p>
                </CardContent>
              </Card>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
