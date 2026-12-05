import React from 'react';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { AuthGuard } from '@/components/AuthGuard';
import { ThemeProvider, useTheme } from '@/components/ThemeProvider';
import Footer from '@/components/Footer';
import { api } from '@/lib/api';

const mockReplace = jest.fn();

jest.mock('next/navigation', () => ({
  useRouter: () => ({
    replace: mockReplace,
    push: jest.fn(),
  }),
  usePathname: () => '/dashboard',
}));

function makeJwt(expOffsetSeconds: number): string {
  const encode = (obj: unknown) =>
    Buffer.from(JSON.stringify(obj))
      .toString('base64')
      .replace(/=/g, '')
      .replace(/\+/g, '-')
      .replace(/\//g, '_');
  const exp = Math.floor(Date.now() / 1000) + expOffsetSeconds;
  return `${encode({ alg: 'HS256', typ: 'JWT' })}.${encode({ sub: '1', exp })}.sig`;
}

function ThemeConsumer() {
  const { theme, toggle } = useTheme();
  return (
    <button onClick={toggle} data-testid="theme-btn">
      {theme}
    </button>
  );
}

describe('AuthGuard, ThemeProvider & Footer', () => {
  beforeEach(() => {
    localStorage.clear();
    document.documentElement.className = '';
    mockReplace.mockReset();
    jest.restoreAllMocks();
  });

  it('redirects to /login when token is expired and no refresh token exists', async () => {
    api.setToken(makeJwt(-120));
    render(
      <AuthGuard>
        <div>Secret Dashboard</div>
      </AuthGuard>,
    );

    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/login'));
    expect(screen.queryByText('Secret Dashboard')).not.toBeInTheDocument();
  });

  it('renders protected content for valid unexpired JWT', async () => {
    api.setToken(makeJwt(1800));
    render(
      <AuthGuard>
        <div>Secret Dashboard</div>
      </AuthGuard>,
    );

    await waitFor(() => expect(screen.getByText('Secret Dashboard')).toBeInTheDocument());
    expect(mockReplace).not.toHaveBeenCalled();
  });

  it('provides theme context immediately and toggles dark/light classes', async () => {
    Object.defineProperty(window, 'matchMedia', {
      writable: true,
      value: jest.fn().mockImplementation(() => ({
        matches: false,
        addEventListener: jest.fn(),
        removeEventListener: jest.fn(),
      })),
    });

    render(
      <ThemeProvider>
        <ThemeConsumer />
      </ThemeProvider>,
    );

    const btn = screen.getByTestId('theme-btn');
    expect(btn).toHaveTextContent('light');
    fireEvent.click(btn);
    expect(btn).toHaveTextContent('dark');
    expect(document.documentElement.classList.contains('dark')).toBe(true);
    expect(document.documentElement.classList.contains('light')).toBe(false);
  });

  it('renders Footer without placeholder # hrefs or dead marketing routes', () => {
    render(<Footer />);
    const links = screen.getAllByRole('link');
    const hrefs = links.map((l) => l.getAttribute('href'));
    expect(hrefs).not.toContain('#');
    expect(hrefs).not.toContain('/features');
    expect(hrefs).not.toContain('/pricing');
    expect(hrefs).toContain('/dashboard');
    expect(hrefs).toContain('/alerts');
  });
});
