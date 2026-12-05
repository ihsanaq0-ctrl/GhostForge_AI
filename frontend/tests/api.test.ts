import { api } from '@/lib/api';

function makeJwt(payload: Record<string, unknown>): string {
  const encode = (obj: unknown) =>
    Buffer.from(JSON.stringify(obj))
      .toString('base64')
      .replace(/=/g, '')
      .replace(/\+/g, '-')
      .replace(/\//g, '_');
  return `${encode({ alg: 'HS256', typ: 'JWT' })}.${encode(payload)}.sig`;
}

describe('API client (FormData, JWT, MFA, single-flight refresh, logout)', () => {
  const originalFetch = global.fetch;

  beforeEach(() => {
    localStorage.clear();
    jest.restoreAllMocks();
  });

  afterAll(() => {
    global.fetch = originalFetch;
  });

  it('passes FormData directly without JSON stringification or Content-Type override', async () => {
    const fetchMock = jest.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ uploaded: true }),
    });
    global.fetch = fetchMock as unknown as typeof fetch;

    const form = new FormData();
    form.append('note', 'evidence');
    await api.post('/api/v1/cases/1/evidence', form);

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [, init] = fetchMock.mock.calls[0];
    expect(init.body).toBe(form);
    expect(init.headers['Content-Type']).toBeUndefined();
  });

  it('handles MFA login challenge and completion', async () => {
    const fetchMock = jest
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({
          mfa_required: true,
          mfa_token: 'mfa-challenge-jwt',
        }),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: async () => ({
          access_token: 'final-access',
          refresh_token: 'final-refresh',
        }),
      });
    global.fetch = fetchMock as unknown as typeof fetch;

    const step1 = await api.login('ops@example.com', 'StrongPass123!');
    expect(step1).toEqual({ mfa_required: true, mfa_token: 'mfa-challenge-jwt' });
    expect(api.getToken()).toBeNull();

    await api.completeMfaLogin('mfa-challenge-jwt', '123456');
    expect(api.getToken()).toBe('final-access');
    expect(api.getRefreshToken()).toBe('final-refresh');
  });

  it('coalesces concurrent 401 refresh calls via single-flight lock and retries', async () => {
    api.setToken('expired-access', 'initial-refresh');

    let refreshCount = 0;
    const fetchMock = jest.fn().mockImplementation(async (url: string, init?: RequestInit) => {
      if (url.endsWith('/api/v1/auth/refresh')) {
        refreshCount += 1;
        return {
          ok: true,
          status: 200,
          json: async () => ({
            access_token: 'rotated-access',
            refresh_token: 'rotated-refresh',
          }),
        };
      }
      const headers = (init?.headers || {}) as Record<string, string>;
      if (headers.Authorization === 'Bearer expired-access') {
        return { ok: false, status: 401, json: async () => ({ detail: 'Expired' }) };
      }
      return { ok: true, status: 200, json: async () => ({ ok: true }) };
    });
    global.fetch = fetchMock as unknown as typeof fetch;

    const [r1, r2] = await Promise.all([
      api.get<{ ok: boolean }>('/api/v1/alerts/summary'),
      api.get<{ ok: boolean }>('/api/v1/cases/summary'),
    ]);

    expect(r1.ok).toBe(true);
    expect(r2.ok).toBe(true);
    expect(refreshCount).toBe(1);
    expect(api.getToken()).toBe('rotated-access');
    expect(api.getRefreshToken()).toBe('rotated-refresh');
  });

  it('calls backend logout with refresh_token and clears storage', async () => {
    api.setToken('active-access', 'active-refresh');
    const fetchMock = jest.fn().mockResolvedValue({ ok: true, status: 204 });
    global.fetch = fetchMock as unknown as typeof fetch;

    await api.logout();

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/api\/v1\/auth\/logout$/);
    expect(JSON.parse(init.body)).toEqual({ refresh_token: 'active-refresh' });
    expect(api.getToken()).toBeNull();
    expect(api.getRefreshToken()).toBeNull();
  });

  it('detects expired and valid JWT timestamps accurately', () => {
    const expired = makeJwt({ sub: '1', exp: Math.floor(Date.now() / 1000) - 60 });
    const valid = makeJwt({ sub: '1', exp: Math.floor(Date.now() / 1000) + 3600 });

    expect(api.isTokenExpired(expired)).toBe(true);
    expect(api.isTokenExpired('not-a-jwt')).toBe(true);
    expect(api.isTokenExpired(valid)).toBe(false);
  });
});
