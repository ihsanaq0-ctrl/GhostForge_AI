'use client';

import { useState } from 'react';
import Card, { CardContent, CardHeader } from '@/components/Card';
import { api } from '@/lib/api';

export default function PayloadPage() {
  const [output, setOutput] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [target, setTarget] = useState('');
  const [targetType, setTargetType] = useState<'ip' | 'cidr' | 'domain'>('ip');
  const [lhost, setLhost] = useState('');
  const [lport, setLport] = useState('4444');
  const [type, setType] = useState('windows_exe');
  const [approvalId, setApprovalId] = useState('');

  const generate = async () => {
    if (!lhost.trim()) { setError('Enter a LHOST'); return; }
    setLoading(true); setError(null); setOutput('');
    try {
      const targetOs = type.startsWith('linux') ? 'linux' : type.startsWith('macos') ? 'macos' : 'windows';
      const data = await api.post('/api/v1/red-team/tools/payload', {
        payload_type: type,
        target: target.trim() || lhost.trim(),
        target_type: targetType,
        target_os: targetOs,
        options: { lhost: lhost.trim(), lport: Number(lport) || 4444 },
        ...(approvalId.trim() ? { approval_id: Number(approvalId.trim()) } : {}),
      });
      setOutput(data.output || data.content || data.message || JSON.stringify(data, null, 2));
    } catch (err: any) {
      setError(err.message);
    }
    setLoading(false);
  };

  return (
    <div className="container py-8 space-y-6">
      <div>
        <h1 className="text-3xl font-bold text-cyberdark-900">Payload Generator</h1>
        <p className="text-cyberdark-500 mt-1">Generate payloads for red team operations</p>
      </div>

      <Card className="max-w-lg">
        <CardHeader><h2 className="text-lg font-semibold text-cyberdark-900">Generate Payload</h2></CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="payload-target" className="block text-sm font-medium text-cyberdark-700">Target</label>
              <input id="payload-target" type="text" value={target} onChange={(e) => setTarget(e.target.value)}
                placeholder="Authorized target IP/domain"
                className="mt-1 w-full rounded-lg border border-cyberdark-300 px-3 py-2 text-sm focus:border-cybered-500 focus:outline-none" />
            </div>
            <div>
              <label htmlFor="payload-target-type" className="block text-sm font-medium text-cyberdark-700">Target Type</label>
              <select id="payload-target-type" value={targetType} onChange={(e) => setTargetType(e.target.value as 'ip' | 'cidr' | 'domain')}
                className="mt-1 w-full rounded-lg border border-cyberdark-300 px-3 py-2 text-sm">
                <option value="ip">IP</option>
                <option value="cidr">CIDR</option>
                <option value="domain">Domain</option>
              </select>
            </div>
          </div>
          <div>
            <label htmlFor="payload-lhost" className="block text-sm font-medium text-cyberdark-700">LHOST</label>
            <input id="payload-lhost" type="text" value={lhost} onChange={(e) => setLhost(e.target.value)}
              placeholder="Your IP address"
              className="mt-1 w-full rounded-lg border border-cyberdark-300 px-3 py-2 text-sm focus:border-cybered-500 focus:outline-none" />
          </div>
          <div>
            <label htmlFor="payload-lport" className="block text-sm font-medium text-cyberdark-700">LPORT</label>
            <input id="payload-lport" type="text" value={lport} onChange={(e) => setLport(e.target.value)}
              className="mt-1 w-full rounded-lg border border-cyberdark-300 px-3 py-2 text-sm focus:border-cybered-500 focus:outline-none" />
          </div>
          <div>
            <label htmlFor="payload-type" className="block text-sm font-medium text-cyberdark-700">Type</label>
            <select id="payload-type" value={type} onChange={(e) => setType(e.target.value)}
              className="mt-1 w-full rounded-lg border border-cyberdark-300 px-3 py-2 text-sm">
              <option value="windows_exe">Windows Executable</option>
              <option value="windows_dll">Windows DLL</option>
              <option value="linux_elf">Linux ELF</option>
              <option value="macos_macho">macOS Mach-O</option>
              <option value="powershell">PowerShell Script</option>
              <option value="python">Python Script</option>
            </select>
          </div>
          <div>
            <label htmlFor="payload-approval" className="block text-sm font-medium text-cyberdark-700">Approval ID (optional)</label>
            <input id="payload-approval" type="number" value={approvalId} onChange={(e) => setApprovalId(e.target.value)}
              placeholder="Approved request ID"
              className="mt-1 w-full rounded-lg border border-cyberdark-300 px-3 py-2 text-sm focus:border-cybered-500 focus:outline-none" />
          </div>
          <button onClick={generate} disabled={loading}
            className="w-full rounded-lg bg-cybered-600 px-4 py-2 text-sm font-medium text-white hover:bg-cybered-700 disabled:opacity-50">
            {loading ? 'Generating...' : 'Generate'}
          </button>
        </CardContent>
      </Card>

      {error && <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}

      {output && (
        <Card>
          <CardHeader><h2 className="text-lg font-semibold text-cyberdark-900">Generated Output</h2></CardHeader>
          <CardContent>
            <pre className="max-h-96 overflow-auto rounded-lg bg-cyberdark-900 p-4 text-xs text-green-400">{output}</pre>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
