import Link from 'next/link';
import Button from '@/components/Button';
import Card, { CardContent, CardHeader } from '@/components/Card';
import { APP_VERSION, APP_NAME } from '@/lib/constants';

export default function Home() {
  return (
    <div className="min-h-screen bg-gradient-to-b from-ghostforge-50 to-white">
      {/* Hero Section */}
      <section className="container py-16 sm:py-24">
        <div className="space-y-8 text-center">
          <div className="space-y-4">
            <div className="text-6xl sm:text-7xl md:text-8xl">👻</div>
            <h1 className="text-4xl font-bold tracking-tight text-cyberdark-900 sm:text-5xl md:text-6xl">
              {APP_NAME}
            </h1>
            <p className="mx-auto max-w-2xl text-xl text-cyberdark-600 sm:text-2xl">
              Enterprise-grade purple-team cybersecurity platform for
              comprehensive security assessment and penetration testing
            </p>
          </div>

          <div className="flex flex-col justify-center gap-4 sm:flex-row">
            <Link href="/login">
              <Button size="lg" className="w-full sm:w-auto">
                Launch Dashboard
              </Button>
            </Link>
          </div>
        </div>
      </section>

      {/* Status Section */}
      <section className="container py-12">
        <div className="grid gap-6 md:grid-cols-2">
          <Card>
            <CardHeader>
              <h2 className="text-lg font-semibold text-cyberdark-900">
                Backend Status
              </h2>
            </CardHeader>
            <CardContent>
              <div className="space-y-4">
                <p className="text-sm text-cyberdark-500">
                  The backend API service is running. Sign in to access the
                  security operations dashboard.
                </p>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <h2 className="text-lg font-semibold text-cyberdark-900">
                Application Info
              </h2>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-3 text-sm">
                <div className="flex justify-between">
                  <span className="text-cyberdark-600">Frontend Version</span>
                  <code className="rounded bg-cyberdark-50 px-2 py-1 font-mono text-ghostforge-600">
                    {APP_VERSION}
                  </code>
                </div>
                <div className="flex justify-between">
                  <span className="text-cyberdark-600">Environment</span>
                  <code className="rounded bg-cyberdark-50 px-2 py-1 font-mono text-ghostforge-600">
                    {process.env.NODE_ENV || 'development'}
                  </code>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>
      </section>

      {/* Features Section */}
      <section className="container py-16">
        <div className="mb-12 space-y-4 text-center">
          <h2 className="text-3xl font-bold text-cyberdark-900">
            Platform Features
          </h2>
          <p className="text-lg text-cyberdark-600">
            Built with enterprise-grade standards
          </p>
        </div>

        <div className="grid gap-6 md:grid-cols-3">
          {[
            {
              title: 'Alert Management',
              description: 'Real-time security event ingestion with MITRE ATT&CK mapping',
              icon: '🔔',
            },
            {
              title: 'Case Investigations',
              description: 'Incident management with timeline and evidence tracking',
              icon: '📋',
            },
            {
              title: 'Threat Intelligence',
              description: 'IOC management with enrichment and correlation',
              icon: '🎯',
            },
            {
              title: 'Approval Workflows',
              description: 'Multi-tier voting for high-risk actions',
              icon: '✅',
            },
            {
              title: 'Agent Orchestration',
              description: 'AI-powered SOC agents for automated response',
              icon: '🤖',
            },
            {
              title: 'Secure by Design',
              description: 'RBAC, audit logging, and MFA-ready architecture',
              icon: '🛡️',
            },
          ].map((feature, index) => (
            <Card key={index}>
              <CardContent className="space-y-3 pt-6">
                <div className="text-3xl">{feature.icon}</div>
                <h3 className="font-semibold text-cyberdark-900">
                  {feature.title}
                </h3>
                <p className="text-sm text-cyberdark-600">
                  {feature.description}
                </p>
              </CardContent>
            </Card>
          ))}
        </div>
      </section>
    </div>
  );
}
