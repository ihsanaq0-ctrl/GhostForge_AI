import type { Config } from 'tailwindcss';

const config: Config = {
  darkMode: 'class',
  content: [
    './app/**/*.{js,ts,jsx,tsx,mdx}',
    './components/**/*.{js,ts,jsx,tsx,mdx}',
    './lib/**/*.{js,ts,jsx,tsx,mdx}',
  ],
  theme: {
    extend: {
      colors: {
        // GhostForge cybersecurity theme - purples and teals
        ghostforge: {
          50: '#f8f5ff',
          100: '#f0e9ff',
          200: '#e6d7ff',
          300: '#d4b8ff',
          400: '#b88cff',
          500: '#9d5cff', // Primary purple
          600: '#8a3be8',
          700: '#7325d1',
          800: '#5e1ba8',
          900: '#451475',
          950: '#2d0d52',
        },
        cyberblue: {
          50: '#eff6ff',
          100: '#dbeafe',
          200: '#bfdbfe',
          300: '#93c5fd',
          400: '#60a5fa',
          500: '#3b82f6',
          600: '#2563eb',
          700: '#1d4ed8',
          800: '#1e40af',
          900: '#1e3a8a',
          950: '#172554',
        },
        cyberdark: {
          50: '#f7f7fb',
          100: '#efeff7',
          200: '#dcdce9',
          300: '#c3c3d6',
          400: '#8d8db0',
          500: '#6b6b8f',
          600: '#505070',
          700: '#3a3a53',
          800: '#2a2a3a',
          900: '#1a1a26',
          950: '#0f0f14',
        },
        cybergreen: {
          50: '#f0fdf4',
          100: '#dcfce7',
          200: '#bbf7d0',
          300: '#86efac',
          400: '#4ade80',
          500: '#22c55e',
          600: '#16a34a',
          700: '#15803d',
          800: '#166534',
          900: '#145231',
        },
        cybered: {
          50: '#fef2f2',
          100: '#fee2e2',
          200: '#fecaca',
          300: '#fca5a5',
          400: '#f87171',
          500: '#ef4444',
          600: '#dc2626',
          700: '#b91c1c',
          800: '#991b1b',
          900: '#7f1d1d',
        },
      },
      fontSize: {
        xs: ['0.75rem', { lineHeight: '1rem' }],
        sm: ['0.875rem', { lineHeight: '1.25rem' }],
        base: ['1rem', { lineHeight: '1.5rem' }],
        lg: ['1.125rem', { lineHeight: '1.75rem' }],
        xl: ['1.25rem', { lineHeight: '1.75rem' }],
        '2xl': ['1.5rem', { lineHeight: '2rem' }],
        '3xl': ['1.875rem', { lineHeight: '2.25rem' }],
        '4xl': ['2.25rem', { lineHeight: '2.5rem' }],
      },
      spacing: {
        '128': '32rem',
        '144': '36rem',
      },
      borderRadius: {
        'lg': '0.5rem',
        'xl': '0.75rem',
        '2xl': '1rem',
      },
      boxShadow: {
        sm: '0 1px 2px 0 rgba(0, 0, 0, 0.05)',
        md: '0 4px 6px -1px rgba(0, 0, 0, 0.1)',
        lg: '0 10px 15px -3px rgba(0, 0, 0, 0.1)',
        xl: '0 20px 25px -5px rgba(0, 0, 0, 0.1)',
        'neon': '0 0 10px rgba(157, 92, 255, 0.5)',
        'neon-lg': '0 0 20px rgba(157, 92, 255, 0.3)',
      },
      backdropFilter: {
        none: 'none',
        blur: 'blur(10px)',
      },
      // Dark mode overrides for the ghostforge brand
      backgroundColor: {
        dark: {
          base: '#0f0f14',
          card: '#1a1a26',
          hover: '#2a2a3a',
          muted: '#1a1a26',
        },
      },
      textColor: {
        dark: {
          primary: '#efeff7',
          secondary: '#c3c3d6',
          muted: '#8d8db0',
        },
      },
      borderColor: {
        dark: {
          DEFAULT: '#2a2a3a',
          muted: '#3a3a53',
        },
      },
    },
  },
  plugins: [],
  future: {
    hoverOnlyWhenSupported: true,
  },
};

export default config;
