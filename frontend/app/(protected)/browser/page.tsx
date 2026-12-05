'use client';

import React, { useEffect, useState, useRef } from 'react';
import Card, { CardContent, CardHeader } from '@/components/Card';
import { api } from '@/lib/api';
import type { BrowserActionResult, BrowserToolInfo } from '@/lib/types';

type HistoryEntry = {
  timestamp: string;
  action: string;
  result: BrowserActionResult;
};

export default function BrowserPage() {
  const [tool, setTool] = useState<BrowserToolInfo | null>(null);
  const [url, setUrl] = useState('https://example.com');
  const [action, setAction] = useState('navigate');
  const [customSelector, setCustomSelector] = useState('');
  const [customScript, setCustomScript] = useState('');
  const [formFields, setFormFields] = useState('{}');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<BrowserActionResult | null>(null);
  const [history, setHistory] = useState<HistoryEntry[]>([]);
  const [error, setError] = useState<string | null>(null);
  const resultRef = useRef<HTMLDivElement>(null);
  const [activeTab, setActiveTab] = useState<'screenshot' | 'text' | 'data' | 'html'>('screenshot');

  useEffect(() => {
    api.browser.list()
      .then(res => {
        const pw = res.tools.find(t => t.name === 'playwright');
        setTool(pw || null);
        if (!pw) setError('Playwright tool not found. Ensure backend is running with Playwright installed.');
      })
      .catch(err => setError(`Failed to load browser tool: ${err.message}`));
  }, []);

  const buildParams = (): Record<string, unknown> => {
    const params: Record<string, unknown> = {};
    if (action === 'navigate' || action === 'screenshot' || action === 'extract_text' || action === 'get_html' || action === 'execute_js' || action === 'fill_form' || action === 'click' || action === 'extract_table') {
      params.url = url;
    }
    if ((action === 'screenshot' || action === 'extract_text' || action === 'extract_table' || action === 'click' || action === 'get_html') && customSelector) {
      params.selector = customSelector;
    }
    if (action === 'extract_table' && customSelector) {
      params.selector = customSelector;
    }
    if (action === 'fill_form') {
      try { params.fields = JSON.parse(formFields); } catch { params.fields = {}; }
    }
    if (action === 'execute_js' && customScript) {
      params.script = customScript;
    }
    return params;
  };

  const executeAction = async () => {
    if (!tool) return;
    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const res = await api.browser.execute('playwright', action, buildParams());
      setResult(res);
      setHistory(prev => [{
        timestamp: new Date().toLocaleTimeString(),
        action,
        result: res,
      }, ...prev].slice(0, 50));
      if (res.success && res.screenshot_data) {
        setActiveTab('screenshot');
      } else if (res.text) {
        setActiveTab('text');
      } else if (res.data) {
        setActiveTab('data');
      }
      setTimeout(() => resultRef.current?.scrollIntoView({ behavior: 'smooth' }), 100);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Execution failed');
    } finally {
      setLoading(false);
    }
  };

  const actions = [
    { value: 'navigate', label: '🌐 Navigate', desc: 'Load a URL' },
    { value: 'screenshot', label: '📸 Screenshot', desc: 'Capture page screenshot' },
    { value: 'extract_text', label: '📝 Extract Text', desc: 'Get visible text' },
    { value: 'extract_table', label: '📊 Extract Table', desc: 'Parse HTML table to JSON' },
    { value: 'fill_form', label: '✏️ Fill Form', desc: 'Fill and submit forms' },
    { value: 'click', label: '🖱️ Click', desc: 'Click an element' },
    { value: 'get_html', label: '🔍 Get HTML', desc: 'Get page HTML source' },
    { value: 'execute_js', label: '⚡ Execute JS', desc: 'Run custom JavaScript' },
  ];

  return (
    <div className="container py-8 space-y-6">
      <div>
        <h1 className="text-3xl font-bold text-cyberdark-900">Browser Automation</h1>
        <p className="text-cyberdark-500 mt-1">
          Playwright-powered security dashboard navigation and data extraction
        </p>
      </div>

      {/* Tool status */}
      {tool && (
        <div className="flex items-center gap-3 text-sm">
          <span className={`inline-block h-2.5 w-2.5 rounded-full ${tool.healthy ? 'bg-green-500' : 'bg-yellow-500'}`} />
          <span className="text-cyberdark-600">
            {tool.healthy ? 'Playwright ready' : 'Playwright not launched (lazy init)'}
          </span>
          <span className="text-cyberdark-400">·</span>
          <span className="text-cyberdark-500">{tool.version}</span>
          <span className="text-cyberdark-400">·</span>
          <span className="text-cyberdark-500">{tool.supported_actions.length} actions available</span>
        </div>
      )}

      {error && (
        <Card>
          <CardContent>
            <div className="flex items-center gap-2 text-cybered-600">
              <span>⚠️</span>
              <p className="text-sm">{error}</p>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Control panel */}
      <Card>
        <CardHeader>
          <h2 className="text-lg font-semibold text-cyberdark-900">Browser Console</h2>
        </CardHeader>
        <CardContent className="space-y-4">
          {/* URL bar */}
          <div>
            <label htmlFor="browser-url" className="block text-sm font-medium text-cyberdark-700 mb-1">URL</label>
            <input
              id="browser-url"
              type="text"
              value={url}
              onChange={e => setUrl(e.target.value)}
              placeholder="https://example.com"
              className="w-full rounded-lg border border-cyberdark-200 px-3 py-2 text-sm focus:border-ghostforge-500 focus:outline-none"
              onKeyDown={e => e.key === 'Enter' && executeAction()}
            />
          </div>

          {/* Action selector */}
          <div>
            <span className="block text-sm font-medium text-cyberdark-700 mb-2">Action</span>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-2" role="group" aria-label="Browser action">
              {actions.map(a => (
                <button
                  key={a.value}
                  onClick={() => setAction(a.value)}
                  className={`rounded-lg border px-3 py-2 text-left text-sm transition-colors ${
                    action === a.value
                      ? 'border-ghostforge-500 bg-ghostforge-50 text-ghostforge-700'
                      : 'border-cyberdark-200 text-cyberdark-600 hover:border-cyberdark-300'
                  }`}
                >
                  <div className="font-medium">{a.label}</div>
                  <div className="text-xs text-cyberdark-400 mt-0.5">{a.desc}</div>
                </button>
              ))}
            </div>
          </div>

          {/* Dynamic parameter input */}
          {(action === 'screenshot' || action === 'extract_text' || action === 'extract_table' || action === 'click' || action === 'get_html') && (
            <div>
              <label htmlFor="browser-selector" className="block text-sm font-medium text-cyberdark-700 mb-1">
                CSS Selector {action === 'extract_table' ? '(required for table)' : '(optional)'}
              </label>
              <input
                id="browser-selector"
                type="text"
                value={customSelector}
                onChange={e => setCustomSelector(e.target.value)}
                placeholder={action === 'extract_table' ? 'table#data-table' : 'body, .content, #dashboard'}
                className="w-full rounded-lg border border-cyberdark-200 px-3 py-2 text-sm focus:border-ghostforge-500 focus:outline-none"
              />
            </div>
          )}

          {action === 'fill_form' && (
            <div>
              <label htmlFor="browser-form-fields" className="block text-sm font-medium text-cyberdark-700 mb-1">
                Form Fields (JSON) — {'{'} {'"'}selector{'"'}: {'"'}value{'"'} {'}'}
              </label>
              <textarea
                id="browser-form-fields"
                value={formFields}
                onChange={e => setFormFields(e.target.value)}
                rows={3}
                className="w-full rounded-lg border border-cyberdark-200 px-3 py-2 text-sm font-mono focus:border-ghostforge-500 focus:outline-none"
              />
            </div>
          )}

          {action === 'execute_js' && (
            <div>
              <label htmlFor="browser-js-code" className="block text-sm font-medium text-cyberdark-700 mb-1">JavaScript Code</label>
              <textarea
                id="browser-js-code"
                value={customScript}
                onChange={e => setCustomScript(e.target.value)}
                rows={4}
                placeholder="document.title"
                className="w-full rounded-lg border border-cyberdark-200 px-3 py-2 text-sm font-mono focus:border-ghostforge-500 focus:outline-none"
              />
            </div>
          )}

          {/* Execute button */}
          <button
            onClick={executeAction}
            disabled={loading || !tool}
            className="w-full rounded-lg bg-ghostforge-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-ghostforge-700 disabled:cursor-not-allowed disabled:opacity-50 transition-colors"
          >
            {loading ? (
              <span className="flex items-center justify-center gap-2">
                <span className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
                Executing...
              </span>
            ) : (
              `▶ Execute ${actions.find(a => a.value === action)?.label || action}`
            )}
          </button>
        </CardContent>
      </Card>

      {/* Result panel */}
      <div ref={resultRef}>
        {result && (
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <h2 className="text-lg font-semibold text-cyberdark-900">Result</h2>
                  <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${
                    result.success
                      ? 'bg-green-100 text-green-700'
                      : 'bg-red-100 text-red-700'
                  }`}>
                    {result.success ? 'Success' : 'Failed'}
                  </span>
                  {result.execution_time_ms != null && (
                    <span className="text-xs text-cyberdark-400">{result.execution_time_ms.toFixed(0)}ms</span>
                  )}
                </div>
                {/* Tabs */}
                <div className="flex gap-1 text-sm">
                  {result.has_screenshot && (
                    <button onClick={() => setActiveTab('screenshot')} className={`px-2.5 py-1 rounded ${activeTab === 'screenshot' ? 'bg-ghostforge-100 text-ghostforge-700' : 'text-cyberdark-500 hover:text-cyberdark-700'}`}>
                      Screenshot
                    </button>
                  )}
                  {result.text && (
                    <button onClick={() => setActiveTab('text')} className={`px-2.5 py-1 rounded ${activeTab === 'text' ? 'bg-ghostforge-100 text-ghostforge-700' : 'text-cyberdark-500 hover:text-cyberdark-700'}`}>
                      Text
                    </button>
                  )}
                  {result.data != null && (
                    <button onClick={() => setActiveTab('data')} className={`px-2.5 py-1 rounded ${activeTab === 'data' ? 'bg-ghostforge-100 text-ghostforge-700' : 'text-cyberdark-500 hover:text-cyberdark-700'}`}>
                      Data
                    </button>
                  )}
                  {result.html && (
                    <button onClick={() => setActiveTab('html')} className={`px-2.5 py-1 rounded ${activeTab === 'html' ? 'bg-ghostforge-100 text-ghostforge-700' : 'text-cyberdark-500 hover:text-cyberdark-700'}`}>
                      HTML
                    </button>
                  )}
                </div>
              </div>
              {result.url && (
                <p className="text-xs text-cyberdark-400 mt-1">URL: {result.url}</p>
              )}
              {result.title && (
                <p className="text-xs text-cyberdark-400">Title: {result.title}</p>
              )}
            </CardHeader>
            <CardContent>
              {activeTab === 'screenshot' && result.screenshot_data && (
                <div className="rounded-lg border border-cyberdark-200 overflow-hidden">
                  <img
                    src={`data:image/png;base64,${result.screenshot_data}`}
                    alt="Page screenshot"
                    className="w-full"
                  />
                </div>
              )}
              {activeTab === 'text' && result.text && (
                <pre className="max-h-96 overflow-y-auto rounded-lg bg-cyberdark-50 p-4 text-sm text-cyberdark-700 whitespace-pre-wrap font-mono">
                  {result.text}
                </pre>
              )}
              {activeTab === 'data' && result.data != null && (
                <pre className="max-h-96 overflow-y-auto rounded-lg bg-cyberdark-50 p-4 text-sm text-cyberdark-700 font-mono">
                  {JSON.stringify(result.data, null, 2)}
                </pre>
              )}
              {activeTab === 'html' && result.html && (
                <pre className="max-h-96 overflow-y-auto rounded-lg bg-cyberdark-50 p-4 text-sm text-cyberdark-700 font-mono">
                  {result.html.substring(0, 50000)}
                  {result.html.length > 50000 && '\n... (truncated)'}
                </pre>
              )}
              {result.error && (
                <div className="mt-2 rounded-lg bg-red-50 p-3 text-sm text-red-700">
                  Error: {result.error}
                </div>
              )}
            </CardContent>
          </Card>
        )}
      </div>

      {/* History panel */}
      {history.length > 0 && (
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-semibold text-cyberdark-900">Action History</h2>
              <button
                onClick={() => setHistory([])}
                className="text-xs text-cyberdark-400 hover:text-cyberdark-600"
              >
                Clear
              </button>
            </div>
          </CardHeader>
          <CardContent className="p-0">
            <table className="w-full">
              <thead>
                <tr className="border-b border-cyberdark-200 bg-cyberdark-50">
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-cyberdark-500">Time</th>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-cyberdark-500">Action</th>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-cyberdark-500">URL / Title</th>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-cyberdark-500">Status</th>
                  <th className="px-4 py-2.5 text-left text-xs font-medium text-cyberdark-500">Time</th>
                </tr>
              </thead>
              <tbody>
                {history.map((entry, i) => (
                  <tr
                    key={i}
                    className="border-b border-cyberdark-100 hover:bg-cyberdark-50 cursor-pointer"
                    onClick={() => { setResult(entry.result); resultRef.current?.scrollIntoView({ behavior: 'smooth' }); }}
                  >
                    <td className="px-4 py-2.5 text-xs text-cyberdark-400">{entry.timestamp}</td>
                    <td className="px-4 py-2.5 text-sm font-medium text-cyberdark-700">{entry.action}</td>
                    <td className="px-4 py-2.5 text-sm text-cyberdark-500 max-w-xs truncate">
                      {entry.result.title || entry.result.url || '-'}
                    </td>
                    <td className="px-4 py-2.5">
                      <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${
                        entry.result.success ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'
                      }`}>
                        {entry.result.success ? 'OK' : 'FAIL'}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 text-xs text-cyberdark-400">
                      {entry.result.execution_time_ms != null ? `${entry.result.execution_time_ms.toFixed(0)}ms` : '-'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
