'use client';

import React, { useEffect, useState } from 'react';
import Card, { CardContent, CardHeader } from '@/components/Card';
import Badge from '@/components/Badge';
import Button from '@/components/Button';
import { api } from '@/lib/api';

interface TaskItem {
  task_id: string;
  status: string;
  task_type: string;
  target?: string;
  created_at: string;
}

const STATUS_COLORS: Record<string, 'success' | 'warning' | 'error' | 'info' | 'default'> = {
  completed: 'success',
  success: 'success',
  running: 'info',
  pending: 'warning',
  failed: 'error',
  cancelled: 'default',
};

export default function OrchestrationPage() {
  const [stats, setStats] = useState<Record<string, number>>({});
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchData = () => {
    setLoading(true);
    setError(null);
    Promise.all([
      api.get<Record<string, number>>('/api/v1/orchestration/summary').catch(() => null),
      api.get<{ tasks: TaskItem[] }>('/api/v1/orchestration/tasks').catch(() => null),
    ]).then(([statsData, tasksData]) => {
      if (!statsData && !tasksData) {
        setError('Unable to load orchestration data. Ensure the backend is running.');
      } else {
        if (statsData) setStats(statsData);
        if (tasksData?.tasks) setTasks(tasksData.tasks);
      }
      setLoading(false);
    }).catch((err) => { setError(err.message); setLoading(false); });
  };

  useEffect(() => { fetchData(); }, []);

  return (
    <div className="container py-8 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-bold text-cyberdark-900">Orchestration</h1>
          <p className="text-cyberdark-500 mt-1">Task orchestration and workflow management</p>
        </div>
        <Button onClick={fetchData} variant="outline" size="sm">Refresh</Button>
      </div>

      {loading ? (
        <div className="space-y-4">
          <div className="grid gap-4 md:grid-cols-5">
            {Array.from({length: 5}).map((_, i) => (
              <div key={i} className="h-24 animate-pulse rounded-xl bg-cyberdark-200" />
            ))}
          </div>
          <div className="h-48 animate-pulse rounded-lg bg-cyberdark-100" />
        </div>
      ) : error ? (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-red-700">{error}</div>
      ) : (
        <>
          {/* Stats cards */}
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

          {/* Task list */}
          <Card>
            <CardHeader>
              <h2 className="text-lg font-semibold text-cyberdark-900">Recent Tasks</h2>
            </CardHeader>
            <CardContent className="p-0">
              {tasks.length > 0 ? (
                <table className="w-full">
                  <thead>
                    <tr className="border-b border-cyberdark-200 bg-cyberdark-50">
                      <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Task ID</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Type</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Target</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Status</th>
                      <th className="px-4 py-3 text-left text-xs font-medium text-cyberdark-500">Created</th>
                    </tr>
                  </thead>
                  <tbody>
                    {tasks.map((t) => (
                      <tr key={t.task_id} className="border-b border-cyberdark-100 hover:bg-cyberdark-50">
                        <td className="px-4 py-3 text-sm font-mono text-cyberdark-700">{t.task_id.slice(0, 8)}</td>
                        <td className="px-4 py-3 text-sm text-cyberdark-600">{t.task_type}</td>
                        <td className="px-4 py-3 text-sm text-cyberdark-600">{t.target || '—'}</td>
                        <td className="px-4 py-3">
                          <Badge variant={STATUS_COLORS[t.status] || 'default'} size="sm">{t.status}</Badge>
                        </td>
                        <td className="px-4 py-3 text-sm text-cyberdark-400">{t.created_at ? new Date(t.created_at).toLocaleString() : '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <div className="py-12 text-center text-cyberdark-400">
                  <p>No tasks yet</p>
                  <p className="text-sm mt-1">Submit a task via the AI Chat or API to see it here.</p>
                </div>
              )}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
