import { BookOpen, Quote } from 'lucide-react';
import type { GroundedExplanation } from '../lib/api';

/** Renders only the fields actually returned by the backend explanation engine. */
export function GroundedExplanationView({ explanation }: { explanation: GroundedExplanation }) {
  return (
    <div className="rounded-md border border-line bg-elevated/60 p-4 text-xs">
      <div className="flex items-center gap-2 text-accent">
        <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
        <span className="font-semibold uppercase tracking-wider">Grounded explanation</span>
        <span className="font-mono text-[10px] text-muted">[{explanation.kind}]</span>
      </div>
      <p className="mt-2 leading-relaxed text-slate-200">{explanation.summary}</p>

      {explanation.formula && (
        <p className="mt-2 rounded border border-line bg-canvas/70 px-3 py-2 font-mono text-[11px] text-sky-200">
          {explanation.formula}
        </p>
      )}

      {explanation.evidence_lines.length > 0 && (
        <div className="mt-3">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">Evidence</p>
          <ul className="mt-1.5 space-y-1.5">
            {explanation.evidence_lines.map((line, index) => (
              <li
                key={`${line.kind}-${line.reference}-${index}`}
                className="flex gap-2 rounded border border-line/80 bg-canvas/40 px-2.5 py-1.5"
              >
                <Quote className="mt-0.5 h-3 w-3 shrink-0 text-muted" aria-hidden="true" />
                <div className="min-w-0">
                  <span className="font-mono text-[11px] text-accent">
                    {line.kind}: {line.reference}
                  </span>
                  <p className="text-slate-300">{line.detail}</p>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      {explanation.assumptions.length > 0 && (
        <div className="mt-3">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-muted">
            Assumptions
          </p>
          <ul className="mt-1 list-disc space-y-0.5 pl-4 text-slate-300">
            {explanation.assumptions.map((assumption) => (
              <li key={assumption}>{assumption}</li>
            ))}
          </ul>
        </div>
      )}

      {explanation.suggested_investigation && (
        <p className="mt-3 text-slate-300">
          <span className="font-semibold text-slate-100">Investigate: </span>
          {explanation.suggested_investigation}
        </p>
      )}

      <p className="mt-3 border-t border-line pt-2 text-[11px] text-muted">
        {explanation.confidence_note}
      </p>

      {explanation.limitations.length > 0 && (
        <ul className="mt-2 space-y-0.5 text-[11px] text-amber-200/80">
          {explanation.limitations.map((limitation) => (
            <li key={limitation}>• {limitation}</li>
          ))}
        </ul>
      )}

      {explanation.grounded_in.length > 0 && (
        <p className="mt-2 font-mono text-[10px] text-muted">
          Grounded in: {explanation.grounded_in.join(', ')}
        </p>
      )}
    </div>
  );
}
