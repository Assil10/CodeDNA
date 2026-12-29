import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import App from '../App';
import * as api from '../lib/api';
import {
  commits,
  config,
  cytoscapeGraph,
  evaluatedExperiment,
  finding,
  health,
  insufficientExperiment,
  reportJson,
  runDetail,
  runSummary,
  typedGraph,
} from './fixtures';

vi.mock('cytoscape', () => ({
  default: vi.fn(() => ({
    style: () => ({ selector: () => ({ style: () => ({ update: () => undefined }) }) }),
    on: () => undefined,
    destroy: () => undefined,
  })),
}));

vi.mock('recharts', async () => {
  const { createElement } = await import('react');
  const Stub = ({ children }: { children?: ReactNode }) =>
    createElement('div', null, children);
  return {
    ResponsiveContainer: Stub,
    BarChart: Stub,
    Bar: Stub,
    AreaChart: Stub,
    Area: Stub,
    CartesianGrid: Stub,
    Legend: Stub,
    Tooltip: Stub,
    XAxis: Stub,
    YAxis: Stub,
  };
});

function mockBackend(overrides: { experiment?: api.ExperimentRead | null } = {}) {
  vi.spyOn(api, 'fetchHealth').mockResolvedValue(health);
  vi.spyOn(api, 'fetchConfigSummary').mockResolvedValue(config);
  vi.spyOn(api, 'listRuns').mockResolvedValue([runSummary]);
  vi.spyOn(api, 'fetchRepositories').mockResolvedValue([
    {
      id: 'repo-1',
      name: 'sample-repo',
      source_kind: 'remote',
      head_sha: 'abcdef1234567890',
      default_branch: 'main',
      is_shallow: false,
      created_at: '2026-01-01T10:00:00Z',
      updated_at: '2026-01-01T10:00:00Z',
      latest_run_id: runSummary.id,
      latest_run_status: 'succeeded',
    },
  ]);
  vi.spyOn(api, 'getRun').mockResolvedValue({
    ...runDetail,
    ml_experiment:
      overrides.experiment === undefined ? insufficientExperiment : overrides.experiment,
  });
  vi.spyOn(api, 'getCommits').mockResolvedValue(commits);
  vi.spyOn(api, 'getGraph').mockImplementation(async (_id, _level, format) =>
    format === 'typed' ? (typedGraph as never) : (cytoscapeGraph as never),
  );
  vi.spyOn(api, 'getReportJson').mockResolvedValue(reportJson);
  vi.spyOn(api, 'getReportPdf').mockResolvedValue({
    blob: new Blob(['%PDF-1.4'], { type: 'application/pdf' }),
    filename: 'codena-report-run12.pdf',
  });
  vi.spyOn(api, 'startAnalysis').mockResolvedValue({ ...runSummary, status: 'queued' });
  vi.spyOn(api, 'rerunAnalysis').mockResolvedValue(runSummary);
}

function renderPage(hash: string, overrides: { experiment?: api.ExperimentRead | null } = {}) {
  window.location.hash = `#/${hash}`;
  mockBackend(overrides);
  return render(<App />);
}

afterEach(() => {
  vi.restoreAllMocks();
  window.location.hash = '';
  vi.unstubAllGlobals();
});

describe('CodeDNA frontend pages', () => {
  it('navigates between all seven pages', async () => {
    renderPage('overview');
    expect(await screen.findByText('Backend connected')).toBeInTheDocument();

    for (const label of [
      'Explorer',
      'Graph',
      'Timeline',
      'Risk',
      'Predictions',
      'Reports',
      'Overview',
    ]) {
      fireEvent.click(screen.getByRole('button', { name: label }));
      expect(screen.getByRole('button', { name: label })).toHaveAttribute('aria-current', 'page');
    }
  });

  it('shows real run metrics and submits an analysis from Overview', async () => {
    renderPage('overview');

    expect(await screen.findByText('Backend connected')).toBeInTheDocument();
    expect(await screen.findByText('28', { selector: 'p' })).toBeInTheDocument();
    expect(screen.getByText(/Evidence window:/)).toBeInTheDocument();
    expect(screen.getByText('History is shallow')).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText('https://github.com/owner/repo.git'), {
      target: { value: 'https://github.com/owner/repo.git' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Start analysis/ }));

    await waitFor(() => {
      expect(api.startAnalysis).toHaveBeenCalledWith({
        source: { kind: 'remote', value: 'https://github.com/owner/repo.git' },
        branch: undefined,
      });
    });
  });

  it('renders file metrics, aliases, co-changes, and expandable commits in Explorer', async () => {
    renderPage('explorer');

    expect(await screen.findAllByText('app/core.py')).toHaveLength(2);
    expect(screen.getByText(/aliases: app\/old_core.py/)).toBeInTheDocument();
    expect(screen.getAllByText('app/utils.py').length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText('Temporal co-change coupling')).toBeInTheDocument();

    fireEvent.click(await screen.findByRole('button', { name: /22222222/ }));
    expect(await screen.findByText(/Refactor core/)).toBeInTheDocument();
    expect(screen.getByText('+30')).toBeInTheDocument();
  });

  it('renders graph metadata, edge-kind legend, cycles, and coupling in Graph', async () => {
    renderPage('graph');

    expect(await screen.findByText(/2 nodes · 1 edges/)).toBeInTheDocument();
    expect(screen.getAllByText('imports').length).toBeGreaterThan(0);
    expect(screen.getByText('Highest coupling nodes')).toBeInTheDocument();
    expect(screen.getByText('No directed cycles detected on the analysis edge kind.')).toBeInTheDocument();
  });

  it('renders chronological commit charts and contributors in Timeline', async () => {
    renderPage('timeline');

    expect(await screen.findByText('Insertions and deletions per commit')).toBeInTheDocument();
    expect(screen.getByText('Cumulative churn')).toBeInTheDocument();
    expect(screen.getByText('alice@example.com')).toBeInTheDocument();
    expect(screen.getByText('bob@example.com')).toBeInTheDocument();
    expect(await screen.findByText('Initial commit')).toBeInTheDocument();
  });

  it('renders deterministic findings with evidence, formula, and grounded explanation in Risk', async () => {
    renderPage('risk');

    expect(await screen.findByText('High historical churn concentrated in app/core.py.')).toBeInTheDocument();
    expect(screen.getAllByText(finding.formula).length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText('Grounded hotspot explanation for app/core.py.')).toBeInTheDocument();
    expect(screen.getAllByText(/Modified app\/core.py/).length).toBeGreaterThanOrEqual(2);
    expect(
      screen.getAllByText('Review recent changes and split responsibilities.').length,
    ).toBeGreaterThanOrEqual(2);

    fireEvent.change(screen.getByLabelText('Filter findings by severity'), {
      target: { value: 'critical' },
    });
    expect(screen.getByText('No findings match the filters')).toBeInTheDocument();
  });

  it('reports insufficient data honestly without fabricated predictions', async () => {
    renderPage('predictions');

    expect(await screen.findByText('Insufficient data — no validated model available')).toBeInTheDocument();
    expect(screen.getByText('Fewer than 20 active commit boundaries available.')).toBeInTheDocument();
    expect(screen.queryByText('Current-state predictions')).not.toBeInTheDocument();
  });

  it('renders backtest metrics, calibration, and attributions when evaluated', async () => {
    renderPage('predictions', { experiment: evaluatedExperiment });

    expect(await screen.findByText('Calibration on held-out period')).toBeInTheDocument();
    expect(screen.getByText('Candidate models')).toBeInTheDocument();
    expect(screen.getByText('Current-state predictions')).toBeInTheDocument();
    expect(screen.getByText('Grounded prediction explanation for app/core.py.')).toBeInTheDocument();
    expect(screen.getByText('log_change_count')).toBeInTheDocument();
  });

  it('lists checksummed artifacts and downloads the PDF report', async () => {
    const createObjectURL = vi.fn(() => 'blob:codena-report');
    const revokeObjectURL = vi.fn();
    vi.stubGlobal('URL', { ...URL, createObjectURL, revokeObjectURL });
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined);
    renderPage('reports');

    expect(await screen.findByText('report_pdf')).toBeInTheDocument();
    expect(screen.getByText(/aaaaaaaaaaaaaaaa/)).toBeInTheDocument();
    expect(screen.getByText('Stored grounded report summary.')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Download PDF/ }));

    await waitFor(() => {
      expect(api.getReportPdf).toHaveBeenCalledWith(runSummary.id);
      expect(createObjectURL).toHaveBeenCalled();
    });
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:codena-report');
  });

  it('uses typed graph queries when switching aggregation level', async () => {
    renderPage('graph');
    expect(await screen.findByText(/2 nodes · 1 edges/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'package' }));

    await waitFor(() => {
      expect(api.getGraph).toHaveBeenCalledWith(runSummary.id, 'package', 'typed', expect.anything());
      expect(api.getGraph).toHaveBeenCalledWith(
        runSummary.id,
        'package',
        'cytoscape',
        expect.anything(),
      );
    });
    expect(await screen.findByText('Highest coupling nodes')).toBeInTheDocument();
  });
});
