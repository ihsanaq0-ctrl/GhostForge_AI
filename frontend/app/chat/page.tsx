'use client';

import React, { useState, useRef, useEffect, useCallback } from 'react';
import { api } from '@/lib/api';
import { AuthGuard } from '@/components/AuthGuard';

type Message = {
  role: 'user' | 'assistant';
  content: string;
};

function createConversationId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `conv-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

function ChatContent() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [connecting, setConnecting] = useState(true);
  const [wsConnected, setWsConnected] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const convIdRef = useRef<string>(createConversationId());
  const bottomRef = useRef<HTMLDivElement>(null);
  const reconnectRef = useRef(0);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const unmountedRef = useRef(false);

  // Auto-scroll to bottom
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const closeSocketQuietly = (sock: WebSocket | null) => {
    if (!sock) return;
    sock.onopen = null;
    sock.onmessage = null;
    sock.onerror = null;
    sock.onclose = null;
    try {
      sock.close();
    } catch {
      // ignore close errors during teardown
    }
  };

  const connect = useCallback(() => {
    const token = api.getToken();
    if (!token) {
      setError('Not authenticated. Please log in first.');
      setConnecting(false);
      setWsConnected(false);
      return;
    }

    if (reconnectTimerRef.current) {
      clearTimeout(reconnectTimerRef.current);
      reconnectTimerRef.current = null;
    }

    if (wsRef.current) {
      closeSocketQuietly(wsRef.current);
      wsRef.current = null;
    }

    setConnecting(true);
    setWsConnected(false);
    setError(null);

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL || 'http://localhost:8000';
    const wsBase = baseUrl.replace(/^https?:\/\//, protocol === 'wss:' ? 'wss://' : 'ws://');
    const url = `${wsBase}/api/v1/chat/ws`;

    // Pass JWT via Sec-WebSocket-Protocol header (not URL query param)
    // to avoid leaking it in server logs, browser history, or Referer headers.
    const ws = new WebSocket(url, ['auth', token]);
    wsRef.current = ws;

    ws.onopen = () => {
      if (wsRef.current !== ws || unmountedRef.current) return;
      setConnecting(false);
      setWsConnected(true);
      setError(null);
      reconnectRef.current = 0;
    };

    ws.onmessage = (event) => {
      if (wsRef.current !== ws || unmountedRef.current) return;
      try {
        const data = JSON.parse(event.data);

        if (data.type === 'response') {
          setMessages((prev) => [
            ...prev,
            { role: 'assistant', content: data.content },
          ]);
        } else if (data.type === 'error') {
          setError(data.content);
        }
        // 'status' type is silently ignored (no typing indicator for now)
      } catch {
        // ignore malformed frames
      }
    };

    ws.onerror = () => {
      if (wsRef.current !== ws || unmountedRef.current) return;
      setError('WebSocket unavailable — messages will use REST fallback.');
      setConnecting(false);
      setWsConnected(false);
    };

    ws.onclose = (event) => {
      if (wsRef.current !== ws) return;
      wsRef.current = null;
      if (unmountedRef.current) return;
      setConnecting(false);
      setWsConnected(false);
      if (event.code !== 4001 && event.code !== 4003 && reconnectRef.current < 5) {
        reconnectRef.current += 1;
        const delay = Math.min(1000 * 2 ** reconnectRef.current, 30000);
        reconnectTimerRef.current = setTimeout(connect, delay);
      }
    };
  }, []);

  useEffect(() => {
    unmountedRef.current = false;
    connect();
    return () => {
      unmountedRef.current = true;
      if (reconnectTimerRef.current) {
        clearTimeout(reconnectTimerRef.current);
      }
      closeSocketQuietly(wsRef.current);
      wsRef.current = null;
    };
  }, [connect]);

  const sendMessage = async () => {
    const text = input.trim();
    if (!text || sending) return;

    setInput('');
    setMessages((prev) => [...prev, { role: 'user', content: text }]);

    // Try WebSocket first
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(
        JSON.stringify({
          message: text,
          conversation_id: convIdRef.current,
        }),
      );
      return;
    }

    // Fallback to REST
    setSending(true);
    try {
      const data = await api.post('/api/v1/chat/message', {
        message: text,
        conversation_id: convIdRef.current,
      });
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', content: data.response || 'Done.' },
      ]);
    } catch (err: any) {
      setError(err.message || 'Failed to send message');
    } finally {
      setSending(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  return (
    <div className="mx-auto flex h-[calc(100vh-10rem)] max-w-4xl flex-col">
      {/* Header */}
      <div className="border-b border-gray-200 px-4 py-3 flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold text-gray-900">GhostForge AI Assistant</h1>
          <p className="text-sm text-gray-500">
            Ask me to investigate, scan, deploy, or report on security operations
          </p>
        </div>
        <span
          className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ${
            wsConnected
              ? 'bg-green-100 text-green-800 dark:bg-green-950/60 dark:text-green-300'
              : connecting
              ? 'bg-ghostforge-100 text-ghostforge-700'
              : 'bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300'
          }`}
        >
          <span
            className={`h-1.5 w-1.5 rounded-full ${
              wsConnected ? 'bg-green-500' : connecting ? 'bg-ghostforge-500 animate-pulse' : 'bg-amber-500'
            }`}
          />
          {connecting ? 'Connecting…' : wsConnected ? 'Live WS' : 'REST fallback'}
        </span>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-4 py-4">
        {messages.length === 0 && !error && (
          <div className="mt-16 text-center">
            <p className="text-4xl">👻</p>
            <p className="mt-2 text-lg font-medium text-gray-900">How can I help you today?</p>
            <p className="mt-1 text-sm text-gray-500">
              Try: {'"'}investigate IP 8.8.8.8{'"'} or {'"'}show platform status{'"'}
            </p>
          </div>
        )}

        {error && (
          <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
            <button onClick={connect} className="ml-2 underline hover:no-underline">
              Retry
            </button>
          </div>
        )}

        {messages.map((msg, i) => (
          <div key={i} className={`mb-4 flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <div
              className={`max-w-[75%] rounded-2xl px-4 py-2.5 ${
                msg.role === 'user'
                  ? 'bg-ghostforge-500 text-white'
                  : 'bg-gray-100 text-gray-900'
              }`}
            >
              <p className={`whitespace-pre-wrap text-sm leading-relaxed ${msg.role === 'user' ? 'text-white' : 'text-cyberdark-900'}`}>{msg.content}</p>
            </div>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <div className="border-t border-gray-200 px-4 py-3">
        <div className="flex gap-2">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={sending ? 'Sending...' : 'Type your message...'}
            disabled={sending}
            rows={1}
            className="min-h-[2.5rem] flex-1 resize-none rounded-xl border border-gray-300 px-4 py-2 text-sm focus:border-ghostforge-500 focus:outline-none focus:ring-2 focus:ring-ghostforge-200 disabled:opacity-50"
          />
          <button
            onClick={sendMessage}
            disabled={sending || !input.trim()}
            className="rounded-xl bg-ghostforge-500 px-5 py-2 text-sm font-medium text-white hover:bg-ghostforge-600 disabled:opacity-50"
          >
            Send
          </button>
        </div>
      </div>
    </div>
  );
}

export default function ChatPage() {
  return (
    <AuthGuard>
      <ChatContent />
    </AuthGuard>
  );
}
