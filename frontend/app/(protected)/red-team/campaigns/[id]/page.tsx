'use client';

import Card, { CardContent, CardHeader } from '@/components/Card';
import Badge from '@/components/Badge';

interface Phase {
  name: string;
  status: string;
  steps: number;
}

const MOCK_PHASES: Phase[] = [
  { name: 'Reconnaissance', status: 'completed', steps: 4 },
  { name: 'Scanning & Enumeration', status: 'completed', steps: 4 },
  { name: 'Vulnerability Verification', status: 'running', steps: 2 },
  { name: 'Exploitation', status: 'pending', steps: 4 },
  { name: 'Reporting', status: 'pending', steps: 3 },
];

export default function CampaignDetail({ params }: { params: { id: string } }) {
  return (
    <div className="min-h-screen bg-cyberdark-50 p-6">
      <div className="mx-auto max-w-7xl space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-cyberdark-900">Campaign {params.id}</h1>
            <p className="text-sm text-cyberdark-500">Target: 10.0.1.0/24</p>
          </div>
          <Badge variant="info">Running</Badge>
        </div>

        {/* Phase Timeline */}
        <div className="space-y-4">
          <h2 className="text-lg font-semibold text-cyberdark-900">Phase Timeline</h2>
          {MOCK_PHASES.map((phase) => (
            <Card key={phase.name}>
              <CardContent>
                <div className="flex items-center justify-between">
                  <div>
                    <h3 className="font-semibold text-cyberdark-900">{phase.name}</h3>
                    <p className="text-sm text-cyberdark-500">{phase.steps} step(s)</p>
                  </div>
                  <Badge
                    variant={
                      phase.status === 'completed' ? 'success' :
                      phase.status === 'running' ? 'info' : 'default'
                    }
                  >
                    {phase.status}
                  </Badge>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>

        {/* Summary */}
        <Card elevated>
          <CardHeader>
            <h2 className="text-lg font-semibold text-cyberdark-900">Summary</h2>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-3 gap-4 text-center">
              <div>
                <p className="text-2xl font-bold text-cybered-600">5</p>
                <p className="text-sm text-cyberdark-500">Findings</p>
              </div>
              <div>
                <p className="text-2xl font-bold text-cybergreen-600">3</p>
                <p className="text-sm text-cyberdark-500">Verified</p>
              </div>
              <div>
                <p className="text-2xl font-bold text-amber-600">2</p>
                <p className="text-sm text-cyberdark-500">Critical</p>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
