'use client';

import React, { useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import Button from '@/components/Button';
import Card, { CardContent, CardHeader } from '@/components/Card';
import { api } from '@/lib/api';
import { APP_NAME } from '@/lib/constants';

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [mfaToken, setMfaToken] = useState<string | null>(null);
  const [mfaCode, setMfaCode] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      if (mfaToken) {
        await api.completeMfaLogin(mfaToken, mfaCode);
        router.push('/dashboard');
        return;
      }
      const res = await api.login(email, password);
      if (res.mfa_required) {
        setMfaToken(res.mfa_token);
        setMfaCode('');
        return;
      }
      router.push('/dashboard');
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Login failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-[calc(100vh-10rem)] items-center justify-center bg-gradient-to-b from-ghostforge-50 to-white px-4">
      <Card className="w-full max-w-md">
        <CardHeader>
          <div className="text-center">
            <div className="text-4xl mb-2">👻</div>
            <h1 className="text-2xl font-bold text-cyberdark-900">{APP_NAME}</h1>
            <p className="mt-1 text-sm text-cyberdark-500">
              {mfaToken ? 'Enter your two-factor authentication code' : 'Sign in to your account'}
            </p>
          </div>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleLogin} className="space-y-4">
            {error && (
              <div className="rounded-lg bg-cybered-50 p-3 text-sm text-cybered-700">
                {error}
              </div>
            )}
            {mfaToken ? (
              <div>
                <label htmlFor="mfa-code" className="block text-sm font-medium text-cyberdark-700 mb-1">6-Digit Authenticator Code</label>
                <input
                  id="mfa-code"
                  type="text"
                  inputMode="numeric"
                  pattern="[0-9]{6}"
                  maxLength={6}
                  value={mfaCode}
                  onChange={(e) => setMfaCode(e.target.value)}
                  className="w-full rounded-lg border border-cyberdark-200 px-4 py-2 text-sm tracking-widest focus:border-ghostforge-500 focus:ring-2 focus:ring-ghostforge-200"
                  placeholder="123456"
                  required
                />
                <button
                  type="button"
                  onClick={() => { setMfaToken(null); setMfaCode(''); setError(''); }}
                  className="mt-2 text-xs text-ghostforge-600 hover:underline"
                >
                  Back to email & password
                </button>
              </div>
            ) : (
              <>
                <div>
                  <label htmlFor="login-email" className="block text-sm font-medium text-cyberdark-700 mb-1">Email</label>
                  <input
                    id="login-email"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="w-full rounded-lg border border-cyberdark-200 px-4 py-2 text-sm focus:border-ghostforge-500 focus:ring-2 focus:ring-ghostforge-200"
                    placeholder="your@email.com"
                    required
                  />
                </div>
                <div>
                  <label htmlFor="login-password" className="block text-sm font-medium text-cyberdark-700 mb-1">Password</label>
                  <input
                    id="login-password"
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full rounded-lg border border-cyberdark-200 px-4 py-2 text-sm focus:border-ghostforge-500 focus:ring-2 focus:ring-ghostforge-200"
                    placeholder="Enter password"
                    required
                  />
                </div>
              </>
            )}
            <Button type="submit" className="w-full" isLoading={loading}>
              {mfaToken ? 'Verify Code' : 'Sign In'}
            </Button>
          </form>
          <div className="mt-4 flex items-center justify-between text-sm">
            <Link href="/forgot-password" className="font-medium text-ghostforge-600 hover:text-ghostforge-700">
              Forgot password?
            </Link>
            <Link href="/register" className="font-medium text-ghostforge-600 hover:text-ghostforge-700">
              Create account
            </Link>
          </div>
          {process.env.NEXT_PUBLIC_SHOW_DEMO_CREDENTIALS === 'true' && (
            <p className="mt-4 text-center text-xs text-cyberdark-400">
              Demo: admin@ghostforge.io / admin123!
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
