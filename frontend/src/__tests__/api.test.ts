import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  fetchConfigSummary,
  fetchHealth,
  getAuthToken,
  getCommits,
  getGraph,
  getReportPdf,
  setAuthToken,
  startAnalysis,
} from '../lib/api';

afterEach(() => {
  vi.unstubAllGlobals();
  setAuthToken(null);
});

describe('API client', () => {
  it('parses a successful health response', async () => {
    const response = new Response(
      JSON.stringify({ status: 'ok', service: 'CodeDNA', version: '0.1.0', environment: 'dev' }),
      { status: 200, headers: { 'Content-Type': 'application/json' } },
    );
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response));

    await expect(fetchHealth()).resolves.toMatchObject({ service: 'CodeDNA' });
  });

  it('throws a descriptive error for non-2xx responses', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 503 })));

    await expect(fetchConfigSummary()).rejects.toThrow('HTTP 503');
  });

  it('surfaces redacted backend error details', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: 'Disallowed clone host' }), { status: 400 }),
      ),
    );

    await expect(
      startAnalysis({ source: { kind: 'remote', value: 'https://evil.example/repo.git' } }),
    ).rejects.toThrow('Disallowed clone host');
  });

  it('sends bearer token and JSON body on analysis submission', async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ id: 'run-1', status: 'queued' }), { status: 202 }),
    );
    vi.stubGlobal('fetch', fetchMock);
    setAuthToken('secret-token');

    const result = await startAnalysis({
      source: { kind: 'remote', value: 'https://github.com/owner/repo.git' },
      branch: 'main',
    });

    expect(result).toMatchObject({ id: 'run-1', status: 'queued' });
    expect(getAuthToken()).toBe('secret-token');
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('/api/v1/analyses');
    expect(init.method).toBe('POST');
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer secret-token');
    expect(JSON.parse(String(init.body))).toEqual({
      source: { kind: 'remote', value: 'https://github.com/owner/repo.git' },
      branch: 'main',
    });
  });

  it('builds parameterized graph and commit URLs', async () => {
    const fetchMock = vi
      .fn()
      .mockImplementation(async () => new Response('[]', { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);

    await getGraph('run-1', 'package', 'typed');
    await getCommits('run-1', 50, 10);

    expect(fetchMock.mock.calls[0][0]).toBe(
      '/api/v1/runs/run-1/graph?level=package&format=typed',
    );
    expect(fetchMock.mock.calls[1][0]).toBe('/api/v1/runs/run-1/commits?limit=50&offset=10');
  });

  it('downloads PDF bytes with the server filename', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(new Blob(['%PDF-1.4']), {
          status: 200,
          headers: {
            'Content-Type': 'application/pdf',
            'Content-Disposition': 'attachment; filename="codena-report-run12.pdf"',
          },
        }),
      ),
    );

    const result = await getReportPdf('run-12345678');
    expect(result.filename).toBe('codena-report-run12.pdf');
    expect(result.blob.type).toBe('application/pdf');
  });
});
