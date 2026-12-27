import { render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import App from '../App';
import * as api from '../lib/api';

afterEach(() => {
  vi.restoreAllMocks();
});

describe('App', () => {
  it('displays live backend health and capabilities', async () => {
    vi.spyOn(api, 'fetchHealth').mockResolvedValue({
      status: 'ok',
      service: 'CodeDNA',
      version: '0.1.0',
      environment: 'test',
    });
    vi.spyOn(api, 'fetchConfigSummary').mockResolvedValue({
      api_prefix: '/api/v1',
      supported_languages: ['python', 'javascript', 'typescript'],
      max_repo_size_mb: 500,
      max_commits_per_analysis: 10000,
      max_files_per_snapshot: 20000,
      clone_timeout_seconds: 300,
      allowed_clone_hosts: ['github.com'],
      auth_enabled: false,
    });

    render(<App />);

    expect(await screen.findByText('Backend connected')).toBeInTheDocument();
    expect(screen.getByText('0.1.0')).toBeInTheDocument();
    expect(screen.getByText('python, javascript, typescript')).toBeInTheDocument();
  });

  it('shows an honest error state when the backend is unavailable', async () => {
    vi.spyOn(api, 'fetchHealth').mockRejectedValue(new Error('Backend returned HTTP 503'));
    vi.spyOn(api, 'fetchConfigSummary').mockRejectedValue(new Error('Backend returned HTTP 503'));

    render(<App />);

    expect(await screen.findByText('Backend unreachable')).toBeInTheDocument();
    expect(screen.getByText(/HTTP 503/)).toBeInTheDocument();
  });
});
