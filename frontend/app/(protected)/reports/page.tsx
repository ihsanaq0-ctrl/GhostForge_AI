'use client';

import React from 'react';
import Link from 'next/link';
import Card, { CardContent, CardHeader } from '@/components/Card';
import Badge from '@/components/Badge';

export default function ReportsPage() {
  return (
    <div className="container py-8 space-y-6">
      <div>
        <h1 className="text-3xl font-bold text-cyberdark-900">Reports & Analytics</h1>
        <p className="text-cyberdark-500 mt-1">Generated reports and performance analytics</p>
      </div>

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

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {[
          { title: 'Weekly Security Briefing', desc: 'Alert trends, case resolution stats, top threats', status: 'ask_chat' },
          { title: 'Agent Performance', desc: 'Task success rates, confidence trends, learning data', status: 'ask_chat' },
          { title: 'Threat Intelligence Brief', desc: 'IOC trends, actor profiles, campaign correlations', status: 'ask_chat' },
        ].map((r) => (
          <Card key={r.title}>
            <CardHeader>
              <div className="flex items-center justify-between">
                <h3 className="font-semibold text-cyberdark-900">{r.title}</h3>
                <Badge variant="default" size="sm">Ask Chat</Badge>
              </div>
            </CardHeader>
            <CardContent>
              <p className="text-sm text-cyberdark-600">{r.desc}</p>
              <Link
                href="/chat"
                className="mt-3 inline-block rounded-lg bg-cyberdark-800 px-3 py-1.5 text-xs text-white hover:bg-cyberdark-700"
              >
                Generate via Chat
              </Link>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
