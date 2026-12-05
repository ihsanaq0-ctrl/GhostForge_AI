'use client';

import React, { useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import Button from '@/components/Button';
import Card, { CardContent, CardHeader } from '@/components/Card';
import { api } from '@/lib/api';
import { APP_NAME } from '@/lib/constants';

export default function RegisterPage() {
  const router = useRouter();
  const [form, setForm] = useState({ email: '', username: '', full_name: '', password: '', confirmPassword: '' });
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');

    if (form.password !== form.confirmPassword) {
      setError('Passwords do not match');
      return;
    }
    if (form.password.length < 8) {
      setError('Password must be at least 8 characters');
      return;
    }
    if (form.username.length < 3) {
      setError('Username must be at least 3 characters');
      return;
    }

    setLoading(true);
    try {
      await api.post('/api/v1/auth/register', {
        email: form.email,
        username: form.username,
        full_name: form.full_name,
        password: form.password,
      });
      // Auto-login after registration
      await api.login(form.email, form.password);
      router.push('/dashboard');
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Registration failed');
    } finally {
      setLoading(false);
    }
  };

  const updateField = (field: string) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm((prev) => ({ ...prev, [field]: e.target.value }));

  return (
    <div className="flex min-h-[calc(100vh-10rem)] items-center justify-center bg-gradient-to-b from-ghostforge-50 to-white px-4">
      <Card className="w-full max-w-md">
        <CardHeader>
          <div className="text-center">
            <div className="text-4xl mb-2">👻</div>
            <h1 className="text-2xl font-bold text-cyberdark-900">{APP_NAME}</h1>
            <p className="mt-1 text-sm text-cyberdark-500">Create your account</p>
          </div>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
            {error && (
              <div className="rounded-lg bg-cybered-50 p-3 text-sm text-cybered-700">
                {error}
              </div>
            )}

            <div>
              <label htmlFor="register-full-name" className="block text-sm font-medium text-cyberdark-700 mb-1">Full Name</label>
              <input
                id="register-full-name"
                type="text"
                value={form.full_name}
                onChange={updateField('full_name')}
                className="w-full rounded-lg border border-cyberdark-200 px-4 py-2 text-sm focus:border-ghostforge-500 focus:ring-2 focus:ring-ghostforge-200"
                placeholder="Jane Doe"
                required
              />
            </div>

            <div>
              <label htmlFor="register-email" className="block text-sm font-medium text-cyberdark-700 mb-1">Email</label>
              <input
                id="register-email"
                type="email"
                value={form.email}
                onChange={updateField('email')}
                className="w-full rounded-lg border border-cyberdark-200 px-4 py-2 text-sm focus:border-ghostforge-500 focus:ring-2 focus:ring-ghostforge-200"
                placeholder="your@email.com"
                required
              />
            </div>

            <div>
              <label htmlFor="register-username" className="block text-sm font-medium text-cyberdark-700 mb-1">Username</label>
              <input
                id="register-username"
                type="text"
                value={form.username}
                onChange={updateField('username')}
                className="w-full rounded-lg border border-cyberdark-200 px-4 py-2 text-sm focus:border-ghostforge-500 focus:ring-2 focus:ring-ghostforge-200"
                placeholder="jane_doe"
                required
              />
            </div>

            <div>
              <label htmlFor="register-password" className="block text-sm font-medium text-cyberdark-700 mb-1">Password</label>
              <input
                id="register-password"
                type="password"
                value={form.password}
                onChange={updateField('password')}
                className="w-full rounded-lg border border-cyberdark-200 px-4 py-2 text-sm focus:border-ghostforge-500 focus:ring-2 focus:ring-ghostforge-200"
                placeholder="Min. 8 characters"
                required
              />
            </div>

            <div>
              <label htmlFor="register-confirm-password" className="block text-sm font-medium text-cyberdark-700 mb-1">Confirm Password</label>
              <input
                id="register-confirm-password"
                type="password"
                value={form.confirmPassword}
                onChange={updateField('confirmPassword')}
                className="w-full rounded-lg border border-cyberdark-200 px-4 py-2 text-sm focus:border-ghostforge-500 focus:ring-2 focus:ring-ghostforge-200"
                placeholder="Repeat password"
                required
              />
            </div>

            <Button type="submit" className="w-full" isLoading={loading}>
              Create Account
            </Button>
          </form>

          <p className="mt-4 text-center text-sm text-cyberdark-500">
            Already have an account?{' '}
            <Link href="/login" className="font-medium text-ghostforge-600 hover:text-ghostforge-700">
              Sign in
            </Link>
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
