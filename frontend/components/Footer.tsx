'use client';

import React from 'react';
import Link from 'next/link';
import { APP_VERSION, APP_NAME } from '@/lib/constants';

const Footer: React.FC = () => {
  const currentYear = new Date().getFullYear();

  return (
    <footer className="border-t border-cyberdark-200 dark:border-dark-muted bg-cyberdark-50 dark:bg-dark-card text-cyberdark-700 dark:text-dark-secondary">
      <div className="container py-8">
        <div className="grid gap-8 md:grid-cols-4">
          {/* Brand Section */}
          <div>
            <div className="mb-4 flex items-center space-x-2">
              <span className="text-2xl">👻</span>
              <span className="font-bold text-ghostforge-600">{APP_NAME}</span>
            </div>
            <p className="text-sm text-cyberdark-600">
              Purple-team cybersecurity platform for comprehensive security
              assessment.
            </p>
          </div>

          {/* Product Links */}
          <div>
            <h3 className="mb-4 font-semibold text-cyberdark-900">Product</h3>
            <ul className="space-y-2 text-sm">
              <li>
                <Link
                  href="/features"
                  className="transition-colors duration-200 hover:text-ghostforge-600"
                >
                  Features
                </Link>
              </li>
              <li>
                <Link
                  href="/pricing"
                  className="transition-colors duration-200 hover:text-ghostforge-600"
                >
                  Pricing
                </Link>
              </li>
              <li>
                <Link
                  href="/docs"
                  className="transition-colors duration-200 hover:text-ghostforge-600"
                >
                  Documentation
                </Link>
              </li>
            </ul>
          </div>

          {/* Legal Links */}
          <div>
            <h3 className="mb-4 font-semibold text-cyberdark-900">Legal</h3>
            <ul className="space-y-2 text-sm">
              <li>
                <Link
                  href="/privacy"
                  className="transition-colors duration-200 hover:text-ghostforge-600"
                >
                  Privacy Policy
                </Link>
              </li>
              <li>
                <Link
                  href="/terms"
                  className="transition-colors duration-200 hover:text-ghostforge-600"
                >
                  Terms of Service
                </Link>
              </li>
              <li>
                <Link
                  href="/security"
                  className="transition-colors duration-200 hover:text-ghostforge-600"
                >
                  Security
                </Link>
              </li>
            </ul>
          </div>

          {/* Version & Contact */}
          <div>
            <h3 className="mb-4 font-semibold text-cyberdark-900">Info</h3>
            <ul className="space-y-2 text-sm">
              <li>
                <span className="text-cyberdark-600 dark:text-dark-muted">v{APP_VERSION}</span>
              </li>
              <li>
                <a href="/changelog" className="transition-colors hover:text-ghostforge-600">Changelog</a>
              </li>
              <li>
                <a
                  href="mailto:support@ghostforge.ai"
                  className="transition-colors duration-200 hover:text-ghostforge-600"
                >
                  support@ghostforge.ai
                </a>
              </li>
            </ul>
          </div>
        </div>

        {/* Bottom Section */}
        <div className="mt-8 border-t border-cyberdark-200 pt-8">
          <div className="flex flex-col justify-between sm:flex-row sm:items-center">
            <p className="text-sm text-cyberdark-600">
              © {currentYear} GhostForge AI. All rights reserved.
            </p>
            <div className="mt-4 flex space-x-4 sm:mt-0">
              <a
                href="#"
                className="text-cyberdark-600 transition-colors duration-200 hover:text-ghostforge-600"
                aria-label="Twitter"
              >
                <span className="sr-only">Twitter</span>
                <svg
                  className="h-5 w-5"
                  fill="currentColor"
                  viewBox="0 0 20 20"
                >
                  <path d="M6.29 18.251c7.547 0 11.675-6.253 11.675-11.675 0-.178 0-.355-.012-.53A8.348 8.348 0 0020 3.92a8.19 8.19 0 01-2.357.646 4.118 4.118 0 001.804-2.27 8.224 8.224 0 01-2.605.996 4.107 4.107 0 00-6.993 3.743 11.65 11.65 0 01-8.457-4.287 4.106 4.106 0 001.27 5.477A4.072 4.072 0 01.8 7.713v.052a4.105 4.105 0 003.292 4.022 4.095 4.095 0 01-1.853.07 4.108 4.108 0 003.834 2.85A8.233 8.233 0 010 16.407a11.616 11.616 0 006.29 1.84" />
                </svg>
              </a>
              <a
                href="#"
                className="text-cyberdark-600 transition-colors duration-200 hover:text-ghostforge-600"
                aria-label="GitHub"
              >
                <span className="sr-only">GitHub</span>
                <svg
                  className="h-5 w-5"
                  fill="currentColor"
                  viewBox="0 0 20 20"
                >
                  <path
                    fillRule="evenodd"
                    d="M10 0C4.477 0 0 4.484 0 10.017c0 4.425 2.865 8.18 6.839 9.49.5.092.682-.217.682-.482 0-.237-.008-.868-.013-1.703-2.782.603-3.369-1.343-3.369-1.343-.454-1.156-1.11-1.463-1.11-1.463-.908-.62.069-.608.069-.608 1.003.07 1.531 1.032 1.531 1.032.892 1.53 2.341 1.547 2.914 1.186.092-.923.35-1.547.636-1.903-2.22-.253-4.555-1.11-4.555-4.943 0-1.091.39-1.984 1.029-2.683-.103-.253-.446-1.270.098-2.647 0 0 .84-.269 2.75 1.025A9.578 9.578 0 0110 4.817a9.568 9.568 0 012.517.36c1.906-1.294 2.747-1.025 2.747-1.025.546 1.377.203 2.394.1 2.647.64.699 1.028 1.592 1.028 2.683 0 3.842-2.339 4.687-4.566 4.935.359.309.678.919.678 1.852 0 1.336-.012 2.415-.012 2.743 0 .267.18.578.688.48C17.137 18.195 20 14.44 20 10.017 20 4.484 15.522 0 10 0z"
                    clipRule="evenodd"
                  />
                </svg>
              </a>
            </div>
          </div>
        </div>
      </div>
    </footer>
  );
};

export default Footer;
