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

          {/* Operations Links */}
          <div>
            <h3 className="mb-4 font-semibold text-cyberdark-900 dark:text-dark-primary">Platform</h3>
            <ul className="space-y-2 text-sm">
              <li>
                <Link
                  href="/dashboard"
                  className="transition-colors duration-200 hover:text-ghostforge-600"
                >
                  Operations Dashboard
                </Link>
              </li>
              <li>
                <Link
                  href="/alerts"
                  className="transition-colors duration-200 hover:text-ghostforge-600"
                >
                  Alert Triage
                </Link>
              </li>
              <li>
                <Link
                  href="/cases"
                  className="transition-colors duration-200 hover:text-ghostforge-600"
                >
                  Case Management
                </Link>
              </li>
            </ul>
          </div>

          {/* Intelligence & AI Links */}
          <div>
            <h3 className="mb-4 font-semibold text-cyberdark-900 dark:text-dark-primary">Intelligence</h3>
            <ul className="space-y-2 text-sm">
              <li>
                <Link
                  href="/iocs"
                  className="transition-colors duration-200 hover:text-ghostforge-600"
                >
                  Threat Intelligence
                </Link>
              </li>
              <li>
                <Link
                  href="/knowledge-graph"
                  className="transition-colors duration-200 hover:text-ghostforge-600"
                >
                  Knowledge Graph
                </Link>
              </li>
              <li>
                <Link
                  href="/audit"
                  className="transition-colors duration-200 hover:text-ghostforge-600"
                >
                  Audit Trail
                </Link>
              </li>
            </ul>
          </div>

          {/* Version & Contact */}
          <div>
            <h3 className="mb-4 font-semibold text-cyberdark-900 dark:text-dark-primary">Info</h3>
            <ul className="space-y-2 text-sm">
              <li>
                <span className="text-cyberdark-600 dark:text-dark-muted">v{APP_VERSION}</span>
              </li>
              <li>
                <Link href="/reports" className="transition-colors hover:text-ghostforge-600">Reports</Link>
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
        <div className="mt-8 border-t border-cyberdark-200 dark:border-dark-muted pt-8">
          <div className="flex flex-col justify-between sm:flex-row sm:items-center">
            <p className="text-sm text-cyberdark-600 dark:text-dark-muted">
              © {currentYear} GhostForge AI. All rights reserved.
            </p>
            <div className="mt-4 flex space-x-4 sm:mt-0">
              <a
                href="https://github.com/ihsanaq0-ctrl/GhostForge_AI"
                target="_blank"
                rel="noopener noreferrer"
                className="text-cyberdark-600 dark:text-dark-secondary transition-colors duration-200 hover:text-ghostforge-600"
                aria-label="GitHub Repository"
              >
                <span className="sr-only">GitHub Repository</span>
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
