'use client';

import React, { Suspense, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import Link from 'next/link';
import Button from '@/components/Button';
import Card, { CardContent, CardHeader } from '@/components/Card';
import { api } from '@/lib/api';
import { APP_NAME } from '@/lib/constants';


/**
 * Inner form component that uses useSearchParams().
 * Extracted below a Suspense boundary to satisfy Next.js App Router
 * prerendering requirements (useSearchParams requires Suspense).
 */
function ResetPasswordForm() {
  const searchParams = useSearchParams();
  const token = searchParams.get('token') || '';

  const [form, setForm] = useState({ password: '', confirmPassword: '' });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [done, setDone] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');

    if (!token) {
      setError('Missing reset token. Use the link from your email.');
      return;
    }
    if (form.password.length < 8) {
      setError('Password must be at least 8 characters');
      return;
    }
    if (form.password !== form.confirmPassword) {
      setError('Passwords do not match');
      return;
    }

    setLoading(true);
    try {
      await api.post('/api/v1/auth/password-reset/confirm', {
        token,
        new_password: form.password,
      });
      setDone(true);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Password reset failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-[calc(100vh-10rem)] items-center justify-center bg-gradient-to-b from-ghostforge-50 to-white px-4">
      <Card className="w-full max-w-md">
        <CardHeader>
          <div className="text-center">
            <div className="text-4xl mb-2">🔑</div>
            <h1 className="text-2xl font-bold text-cyberdark-900">{APP_NAME}</h1>
            <p className="mt-1 text-sm text-cyberdark-500">Set a new password</p>
          </div>
        </CardHeader>
        <CardContent>
          {done ? (
            <div className="text-center space-y-4">
              <div className="rounded-lg bg-green-50 p-4 text-sm text-green-700">
                Your password has been reset successfully.
              </div>
              <Link
                href="/login"
                className="inline-block rounded-lg bg-ghostforge-500 px-4 py-2 text-sm font-medium text-white hover:bg-ghostforge-600"
              >
                Sign in with new password
              </Link>
            </div>
          ) : (
            <>
              <p className="mb-4 text-sm text-cyberdark-500">
                Enter your new password below.
              </p>
              <form onSubmit={handleSubmit} className="space-y-4">
                {error && (
                  <div className="rounded-lg bg-cybered-50 p-3 text-sm text-cybered-700">
                    {error}
                  </div>
                )}
                {!token && (
                  <div className="rounded-lg bg-amber-50 p-3 text-sm text-amber-700">
                    No reset token found. Use the link from your password reset email.
                  </div>
                )}

                <div>
                  <label htmlFor="reset-new-password" className="block text-sm font-medium text-cyberdark-700 mb-1">New Password</label>
                  <input
                    id="reset-new-password"
                    type="password"
                    value={form.password}
                    onChange={(e) => setForm((p) => ({ ...p, password: e.target.value }))}
                    className="w-full rounded-lg border border-cyberdark-200 px-4 py-2 text-sm focus:border-ghostforge-500 focus:ring-2 focus:ring-ghostforge-200"
                    placeholder="Min. 8 characters"
                    required
                  />
                </div>
                <div>
                  <label htmlFor="reset-confirm-password" className="block text-sm font-medium text-cyberdark-700 mb-1">Confirm Password</label>
                  <input
                    id="reset-confirm-password"
                    type="password"
                    value={form.confirmPassword}
                    onChange={(e) => setForm((p) => ({ ...p, confirmPassword: e.target.value }))}
                    className="w-full rounded-lg border border-cyberdark-200 px-4 py-2 text-sm focus:border-ghostforge-500 focus:ring-2 focus:ring-ghostforge-200"
                    placeholder="Repeat password"
                    required
                  />
                </div>

                <Button type="submit" className="w-full" isLoading={loading}>
                  Reset Password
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


/**
 * Skeleton shown while useSearchParams suspends during prerendering.
 */
function ResetPasswordSkeleton() {
  return (
    <div className="flex min-h-[calc(100vh-10rem)] items-center justify-center bg-gradient-to-b from-ghostforge-50 to-white px-4">
      <Card className="w-full max-w-md">
        <CardHeader>
          <div className="text-center">
            <div className="text-4xl mb-2">🔑</div>
            <h1 className="text-2xl font-bold text-cyberdark-900">{APP_NAME}</h1>
            <p className="mt-1 text-sm text-cyberdark-500">Loading…</p>
          </div>
        </CardHeader>
        <CardContent>
          <div className="animate-pulse space-y-4">
            <div className="h-4 bg-cyberdark-100 rounded w-3/4" />
            <div className="h-10 bg-cyberdark-100 rounded" />
            <div className="h-10 bg-cyberdark-100 rounded" />
            <div className="h-10 bg-cyberdark-100 rounded" />
          </div>
        </CardContent>
      </Card>
    </div>
  );
}


/**
 * Page component wraps the form in Suspense to satisfy Next.js
 * App Router static prerendering for useSearchParams().
 */
export default function ResetPasswordPage() {
  return (
    <Suspense fallback={<ResetPasswordSkeleton />}>
      <ResetPasswordForm />
    </Suspense>
  );
}
