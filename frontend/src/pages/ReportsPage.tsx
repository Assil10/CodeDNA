import { useState } from 'react';
import { Download, FileJson, FileText, ShieldCheck } from 'lucide-react';
import type { RunDetail } from '../lib/api';
import { getReportPdf } from '../lib/api';
import { dateTime, integer } from '../lib/format';
import { useReportJson } from '../hooks/useRunData';
import { GroundedExplanationView } from '../components/GroundedExplanationView';
import {
  Card,
  EmptyState,
  ErrorState,
  Notice,
  PageHeader,
  WarningList,
} from '../components/Ui';

function triggerDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export function ReportsPage({ runId, detail }: { runId: string | null; detail?: RunDetail }) {
  const report = useReportJson(runId);
  const [downloadError, setDownloadError] = useState<string | null>(null);

  async function downloadPdf() {
    if (!runId) return;
    setDownloadError(null);
    try {
      const { blob, filename } = await getReportPdf(runId);
      triggerDownload(blob, filename);
    } catch (error) {
      setDownloadError(error instanceof Error ? error.message : 'PDF download failed');
    }
  }

  function downloadJson() {
    if (!runId || !report.data) return;
    const blob = new Blob([JSON.stringify(report.data, null, 2)], {
      type: 'application/json',
    });
    triggerDownload(blob, `codena-report-${runId.slice(0, 8)}.json`);
  }

  const summary =
    report.data && typeof report.data.summary === 'object' && report.data.summary !== null
      ? (report.data.summary as Parameters<typeof GroundedExplanationView>[0]['explanation'])
      : null;
  const reportWarnings = Array.isArray(report.data?.warnings)
    ? (report.data.warnings as string[])
    : [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reports and artifacts"
        description="Download checksummed JSON and PDF reports generated from the pinned commit, and audit the exact stored artifacts."
      />

      {!runId || !detail ? (
        <EmptyState title="No run selected" message="Select a succeeded analysis run first." />
      ) : (
        <>
          <Card title="Exports" subtitle="PDF and JSON are stored artifacts verified by SHA-256 before delivery.">
            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                onClick={() => void downloadPdf()}
                className="flex items-center gap-2 rounded bg-accent px-4 py-2 text-xs font-semibold text-canvas hover:bg-sky-300"
              >
                <FileText className="h-4 w-4" aria-hidden="true" />
                Download PDF
              </button>
              <button
                type="button"
                onClick={downloadJson}
                disabled={!report.data}
                className="flex items-center gap-2 rounded border border-line bg-elevated px-4 py-2 text-xs text-slate-100 hover:border-accent/50 disabled:opacity-50"
              >
                <FileJson className="h-4 w-4" aria-hidden="true" />
                Download JSON
              </button>
            </div>
            {downloadError && <div className="mt-3"><ErrorState message={downloadError} /></div>}
            {report.isError && <div className="mt-3"><ErrorState message={report.error.message} /></div>}
            {detail.summary.error_message && (
              <div className="mt-3"><Notice tone="warning">{detail.summary.error_message}</Notice></div>
            )}
          </Card>

          <Card title="Report summary" subtitle="Grounded prose generated from stored assessment and experiment data.">
            {report.isLoading && <p className="text-sm text-muted">Loading JSON report…</p>}
            {summary && <GroundedExplanationView explanation={summary} />}
            <WarningList warnings={reportWarnings} />
            {report.data && (
              <p className="mt-3 font-mono text-[11px] text-muted">
                report v{String(report.data.report_version ?? '—')} · generated{' '}
                {dateTime(report.data.generated_at as string)} · repository{' '}
                {String(report.data.repository ?? '—')} · commit{' '}
                {String(report.data.commit_sha ?? '—').slice(0, 8)}
              </p>
            )}
          </Card>

          <Card
            title="Stored artifacts"
            subtitle="Each artifact's SHA-256 checksum is recorded in PostgreSQL and verified on every read."
          >
            {detail.artifacts.length === 0 ? (
              <EmptyState
                title="No artifacts"
                message="Artifacts are generated when a run succeeds."
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-line text-[11px] uppercase tracking-wider text-muted">
                    <tr>
                      <th className="py-2 pr-3">Kind</th>
                      <th className="py-2 pr-3">Relative path</th>
                      <th className="py-2 pr-3 text-right">Size</th>
                      <th className="py-2 pr-3">Checksum (SHA-256)</th>
                      <th className="py-2">Media type</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line/60">
                    {detail.artifacts.map((artifact) => (
                      <tr key={artifact.id} className="hover:bg-elevated/50">
                        <td className="py-2 pr-3 font-mono text-slate-100">{artifact.kind}</td>
                        <td className="py-2 pr-3 font-mono text-muted">{artifact.relative_path}</td>
                        <td className="py-2 pr-3 text-right font-mono">
                          {integer(artifact.size_bytes)} B
                        </td>
                        <td className="py-2 pr-3 font-mono text-[10px] text-emerald-300/80">
                          <ShieldCheck className="mr-1 inline h-3 w-3" aria-hidden="true" />
                          {artifact.checksum_sha256.slice(0, 16)}…
                        </td>
                        <td className="py-2 font-mono text-[11px] text-muted">
                          {artifact.media_type}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>

          <Card title="Run summary payload" subtitle="Exact stored summary fields for this run.">
            <pre className="overflow-x-auto rounded border border-line bg-canvas p-3 font-mono text-[11px] text-slate-300">
              {JSON.stringify(detail.summary.summary, null, 2)}
            </pre>
            <p className="mt-2 flex items-center gap-1.5 text-[11px] text-muted">
              <Download className="h-3 w-3" aria-hidden="true" />
              Use the exports above for the full versioned report.
            </p>
          </Card>
        </>
      )}
    </div>
  );
}
