/**
 * GhostForge AI API client.
 *
 * Singleton wrapper around fetch providing typed HTTP methods,
 * JWT token management, and a browser-automation sub-API.
 */

import type { BrowserActionResult, BrowserToolInfo } from './types';

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function getBaseUrl(): string {
  // Use 127.0.0.1 explicitly to avoid IPv6 (::1) resolution issues on Windows/Node
  return process.env.NEXT_PUBLIC_API_BASE_URL || 'http://localhost:8000';
}

const ACCESS_TOKEN_KEY = 'ghostforge_token';
const REFRESH_TOKEN_KEY = 'ghostforge_refresh_token';
const AUTH_CHANGE_EVENT = 'ghostforge-auth-change';
const REFRESH_SKIP_PATHS = new Set([
  '/api/v1/auth/login',
  '/api/v1/auth/refresh',
  '/api/v1/auth/register',
  '/api/v1/auth/mfa/challenge',
]);

let refreshInFlight: Promise<string | null> | null = null;

function emitAuthChange(): void {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event(AUTH_CHANGE_EVENT));
  }
}

function getTokenFromStorage(): string | null {
  try {
    return localStorage.getItem(ACCESS_TOKEN_KEY);
  } catch {
    return null;
  }
}

function getRefreshTokenFromStorage(): string | null {
  try {
    return localStorage.getItem(REFRESH_TOKEN_KEY);
  } catch {
    return null;
  }
}

function setTokenInStorage(token: string | null, refreshToken?: string | null): void {
  try {
    if (token === null) {
      localStorage.removeItem(ACCESS_TOKEN_KEY);
      localStorage.removeItem(REFRESH_TOKEN_KEY);
    } else {
      localStorage.setItem(ACCESS_TOKEN_KEY, token);
      if (refreshToken !== undefined) {
        if (refreshToken === null) {
          localStorage.removeItem(REFRESH_TOKEN_KEY);
        } else {
          localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
        }
      }
    }
    emitAuthChange();
  } catch {
    // localStorage unavailable (SSR, privacy mode, etc.)
  }
}

function isTokenExpired(token: string): boolean {
  try {
    const parts = token.split('.');
    if (parts.length !== 3) return true;
    const base64 = parts[1].replace(/-/g, '+').replace(/_/g, '/');
    const json = atob(base64.padEnd(base64.length + ((4 - (base64.length % 4)) % 4), '='));
    const payload = JSON.parse(json) as { exp?: number };
    if (typeof payload.exp !== 'number') return false;
    return payload.exp * 1000 <= Date.now();
  } catch {
    return true;
  }
}

async function refreshAccessToken(): Promise<string | null> {
  if (refreshInFlight) return refreshInFlight;

  const refreshToken = getRefreshTokenFromStorage();
  if (!refreshToken) return null;

  refreshInFlight = (async () => {
    try {
      const res = await fetch(`${getBaseUrl()}/api/v1/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (!res.ok) {
        setTokenInStorage(null);
        return null;
      }
      const data = (await res.json()) as { access_token?: string; refresh_token?: string };
      if (!data.access_token) {
        setTokenInStorage(null);
        return null;
      }
      setTokenInStorage(data.access_token, data.refresh_token ?? refreshToken);
      return data.access_token;
    } catch {
      return null;
    } finally {
      refreshInFlight = null;
    }
  })();

  return refreshInFlight;
}

/**
 * Convert a FastAPI `detail` (string | {msg}[] | object) into readable text.
 * Prevents "[object Object]" from leaking into the UI.
 */
export function formatErrorDetail(detail: unknown, fallback: string): string {
  if (!detail) return fallback;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d) => {
        if (typeof d === 'string') return d;
        const loc = Array.isArray(d?.loc) ? d.loc.filter((p: unknown) => p !== 'body').join('.') : '';
        return loc ? `${loc}: ${d?.msg ?? JSON.stringify(d)}` : d?.msg ?? JSON.stringify(d);
      })
      .join('; ');
  }
  if (typeof detail === 'object') {
    const o = detail as Record<string, unknown>;
    if (typeof o.message === 'string') return o.message;
    if (typeof o.msg === 'string') return o.msg;
    return JSON.stringify(detail);
  }
  return String(detail);
}

async function request<T>(
  method: string,
  path: string,
  body?: unknown,
  retryOnAuth = true,
): Promise<T> {
  const url = `${getBaseUrl()}${path}`;
  const headers: Record<string, string> = {};
  const token = getTokenFromStorage();

  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const isFormData = typeof FormData !== 'undefined' && body instanceof FormData;
  if (body !== undefined && !isFormData) {
    headers['Content-Type'] = 'application/json';
  }

  let res: Response;
  try {
    res = await fetch(url, {
      method,
      headers,
      body: isFormData ? (body as FormData) : body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch (err: unknown) {
    if (err instanceof TypeError && err.message.includes('Failed to fetch')) {
      console.error(`[GhostForge API] Network error: Cannot reach server at ${url}. Check if the server is running and CORS/CSP allows it.`);
      throw new Error(`Network error: Cannot reach server at ${url}`);
    }
    throw err;
  }

  if (res.status === 401 && retryOnAuth && !REFRESH_SKIP_PATHS.has(path)) {
    const newToken = await refreshAccessToken();
    if (newToken) {
      return request<T>(method, path, body, false);
    }
  }

  if (!res.ok) {
    let detail = `Request failed: ${res.status}`;
    try {
      const err = await res.json();
      detail = formatErrorDetail(err?.detail ?? err?.message, detail);
    } catch {
      // non-JSON body — keep default message
    }
    if (
      res.status === 401 &&
      typeof window !== 'undefined' &&
      path !== '/api/v1/auth/login' &&
      path !== '/api/v1/auth/mfa/challenge'
    ) {
      // Expired/revoked token: clear it and send the user back to login.
      setTokenInStorage(null);
      if (!window.location.pathname.startsWith('/login')) {
        window.location.href = '/login';
      }
    }
    throw new Error(detail);
  }

  // 204 No Content
  if (res.status === 204) return undefined as T;

  return res.json() as Promise<T>;
}

// ---------------------------------------------------------------------------
// API singleton
// ---------------------------------------------------------------------------

export const api = {
  /** Return the stored JWT (or null). */
  getToken(): string | null {
    return getTokenFromStorage();
  },

  /** Return the stored refresh token (or null). */
  getRefreshToken(): string | null {
    return getRefreshTokenFromStorage();
  },

  /** Return true if JWT is malformed or expired. */
  isTokenExpired(token: string): boolean {
    return isTokenExpired(token);
  },

  /** Store or clear the JWT (and optional refresh token). */
  setToken(token: string | null, refreshToken?: string | null): void {
    setTokenInStorage(token, refreshToken);
  },

  /** Attempt a single-flight session refresh using stored refresh token. */
  async refreshSession(): Promise<string | null> {
    return refreshAccessToken();
  },

  /** Authenticate and store the returned token pair (or signal MFA challenge). */
  async login(
    email: string,
    password: string,
  ): Promise<{ mfa_required: true; mfa_token: string } | { mfa_required: false }> {
    const data = await request<{
      access_token?: string;
      refresh_token?: string;
      mfa_required?: boolean;
      mfa_token?: string;
    }>('POST', '/api/v1/auth/login', {
      email,
      password,
    });
    if (data.mfa_required && data.mfa_token) {
      return { mfa_required: true, mfa_token: data.mfa_token };
    }
    if (data.access_token) {
      setTokenInStorage(data.access_token, data.refresh_token ?? null);
    }
    return { mfa_required: false };
  },

  /** Complete an MFA login challenge and store the resulting token pair. */
  async completeMfaLogin(mfaToken: string, code: string): Promise<void> {
    const data = await request<{ access_token: string; refresh_token?: string }>(
      'POST',
      '/api/v1/auth/mfa/challenge',
      { mfa_token: mfaToken, code },
    );
    setTokenInStorage(data.access_token, data.refresh_token ?? null);
  },

  /** Revoke access/refresh tokens on the backend and clear client storage. */
  async logout(): Promise<void> {
    const accessToken = getTokenFromStorage();
    const refreshToken = getRefreshTokenFromStorage();
    try {
      if (accessToken) {
        await request(
          'POST',
          '/api/v1/auth/logout',
          refreshToken ? { refresh_token: refreshToken } : {},
          false,
        );
      }
    } catch {
      // Clear local credentials even if server logout fails (e.g. expired token)
    } finally {
      setTokenInStorage(null);
    }
  },

  /** Fetch current user's org memberships and permissions. */
  getMyPermissions() {
    return request<import('@/lib/types').UserPermissionsResponse>('GET', '/api/v1/auth/me/permissions');
  },

  /** Typed GET request. */
  get<T>(path: string): Promise<T> {
    return request<T>('GET', path);
  },

  /** Typed POST request. */
  post<T = any>(path: string, body?: unknown): Promise<T> {
    return request<T>('POST', path, body);
  },

  /** Typed PATCH request. */
  patch<T = any>(path: string, body?: unknown): Promise<T> {
    return request<T>('PATCH', path, body);
  },

  /** Typed PUT request. */
  put<T = any>(path: string, body?: unknown): Promise<T> {
    return request<T>('PUT', path, body);
  },

  /** Typed DELETE request. */
  delete<T = any>(path: string): Promise<T> {
    return request<T>('DELETE', path);
  },

  /** Browser-automation sub-API. */
  browser: {
    /** List available browser tools. */
    list(): Promise<{ tools: BrowserToolInfo[] }> {
      return request<{ tools: BrowserToolInfo[] }>('GET', '/api/v1/browser');
    },

    /** Execute a browser action. */
    execute(
      toolName: string,
      action: string,
      params: Record<string, unknown>,
    ): Promise<BrowserActionResult> {
      // Backend route: POST /api/v1/browser/{name}/execute  body: {action, parameters}
      return request<BrowserActionResult>(
        'POST',
        `/api/v1/browser/${encodeURIComponent(toolName)}/execute`,
        { action, parameters: params },
      );
    },
  },
};
