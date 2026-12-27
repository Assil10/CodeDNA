import { afterEach, describe, expect, it, vi } from 'vitest';
import { fetchConfigSummary, fetchHealth } from '../lib/api';

afterEach(() => {
  vi.unstubAllGlobals();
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
});
