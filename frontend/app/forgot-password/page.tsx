'use client';

import React, { useState } from 'react';
import Link from 'next/link';
import Button from '@/components/Button';
import Card, { CardContent, CardHeader } from '@/components/Card';
import { api } from '@/lib/api';
import { APP_NAME } from '@/lib/constants';

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState('');
  const [sent, setSent] = useState(false);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      await api.post('/api/v1/auth/password-reset/request', { email });
      setSent(true);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Request failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-[calc(100vh-10rem)] items-center justify-center bg-gradient-to-b from-ghostforge-50 to-white px-4">
      <Card className="w-full max-w-md">
        <CardHeader>
          <div className="text-center">
            <div className="text-4xl mb-2">🔐</div>
            <h1 className="text-2xl font-bold text-cyberdark-900">{APP_NAME}</h1>
            <p className="mt-1 text-sm text-cyberdark-500">Reset your password</p>
          </div>
        </CardHeader>
        <CardContent>
          {sent ? (
            <div className="text-center space-y-4">
              <div className="rounded-lg bg-green-50 p-4 text-sm text-green-700">
                If an account with that email exists, a password reset link has been sent.
                Check your inbox and follow the instructions.
              </div>
              <p className="text-sm text-cyberdark-500">
                Didn&apos;t receive it? Check your spam folder or{' '}
                <button
                  onClick={() => { setSent(false); setLoading(false); }}
                  className="font-medium text-ghostforge-600 hover:text-ghostforge-700"
                >
                  try again
                </button>
                .
              </p>
              <Link
                href="/login"
                className="inline-block rounded-lg bg-ghostforge-500 px-4 py-2 text-sm font-medium text-white hover:bg-ghostforge-600"
              >
                Back to Login
              </Link>
            </div>
          ) : (
            <>
              <p className="mb-4 text-sm text-cyberdark-500">
                Enter your email address and we&apos;ll send you a link to reset your password.
              </p>
              <form onSubmit={handleSubmit} className="space-y-4">
                {error && (
                  <div className="rounded-lg bg-cybered-50 p-3 text-sm text-cybered-700">
                    {error}
                  </div>
                )}
                <div>
                  <label htmlFor="forgot-email" className="block text-sm font-medium text-cyberdark-700 mb-1">Email</label>
                  <input
                    id="forgot-email"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="w-full rounded-lg border border-cyberdark-200 px-4 py-2 text-sm focus:border-ghostforge-500 focus:ring-2 focus:ring-ghostforge-200"
                    placeholder="your@email.com"
                    required
                  />
                </div>
                <Button type="submit" className="w-full" isLoading={loading}>
                  Send Reset Link
                </Button>
              </form>
              <p className="mt-4 text-center text-sm text-cyberdark-500">
                <Link href="/login" className="font-medium text-ghostforge-600 hover:text-ghostforge-700">
                  Back to Login
                </Link>
              </p>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
