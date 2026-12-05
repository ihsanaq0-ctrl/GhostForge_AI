'use client';

import React, { useState, useCallback } from 'react';
import Card, { CardContent } from '@/components/Card';
import Badge from '@/components/Badge';
import { api } from '@/lib/api';

interface MemoryItem {
  memory_id: string;
  memory_type: string;
  title: string;
  tags?: string[];
  confidence?: number;
  importance_score?: number;
  summary?: string;
  created_at: string;
}

export default function MemoryPage() {
  const [query, setQuery] = useState('');
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [searched, setSearched] = useState(false);

  const handleSearch = useCallback(async () => {
    if (!query.trim()) return;
    setLoading(true);
    setError(null);
    setSearched(true);
    try {
      const data = await api.post<{ results: MemoryItem[]; total: number }>('/api/v1/memory/search', { query });
      setMemories(data.results);
    } catch (err: any) {
      setError(err.message);
    }
    setLoading(false);
  }, [query]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') handleSearch();
  };

  return (
    <div className="container py-8 space-y-6">
      <div>
        <h1 className="text-3xl font-bold text-cyberdark-900">Memory Explorer</h1>
        <p className="text-cyberdark-500 mt-1">Agent memory records and learned experiences</p>
      </div>

      <div className="flex gap-2">
        <label htmlFor="memory-search-input" className="sr-only">Search memories</label>
        <input
          id="memory-search-input"
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Search memories (e.g. 'phishing', 'IP 8.8.8.8')..."
          className="flex-1 rounded-lg border border-cyberdark-300 px-4 py-2 text-sm focus:border-ghostforge-500 focus:outline-none"
        />
        <button
          onClick={handleSearch}
          disabled={loading || !query.trim()}
          className="rounded-lg bg-ghostforge-500 px-4 py-2 text-sm text-white hover:bg-ghostforge-600 disabled:opacity-50"
        >
          {loading ? 'Searching...' : 'Search'}
        </button>
      </div>

      {loading ? (
        <div className="space-y-3">
          {Array.from({length: 3}).map((_, i) => (
            <div key={i} className="h-24 animate-pulse rounded-lg bg-cyberdark-100" />
          ))}
        </div>
      ) : error ? (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-red-700">{error}</div>
      ) : !searched ? (
        <div className="rounded-lg bg-cyberdark-50 p-8 text-center text-cyberdark-500">
          Enter a search query above to explore agent memories.
        </div>
      ) : memories.length === 0 ? (
        <div className="rounded-lg bg-cyberdark-50 p-8 text-center text-cyberdark-500">No memories found for &quot;{query}&quot;.</div>
      ) : (
        <div className="space-y-3">
          <p className="text-sm text-cyberdark-500">{memories.length} result(s) for &quot;{query}&quot;</p>
          {memories.map((mem) => (
            <Card key={mem.memory_id}>
              <CardContent>
                <div className="flex items-start justify-between">
                  <div className="flex-1">
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-cyberdark-900">{mem.title}</span>
                      <Badge variant="info" size="sm">{mem.memory_type}</Badge>
                      {mem.confidence !== undefined && (
                        <Badge variant={mem.confidence > 0.85 ? 'success' : 'default'} size="sm">
                          {Math.round(mem.confidence * 100)}%
                        </Badge>
                      )}
                    </div>
                    {mem.summary && <p className="mt-1 text-sm text-cyberdark-700">{mem.summary}</p>}
                    <div className="mt-2 flex items-center gap-2 text-xs text-cyberdark-400">
                      <span>{mem.created_at}</span>
                      {mem.tags && mem.tags.length > 0 && (
                        <span>· Tags: {mem.tags.join(', ')}</span>
                      )}
                    </div>
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
