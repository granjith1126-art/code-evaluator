import React, { useState } from 'react';
import Editor, { DiffEditor } from '@monaco-editor/react';
import {
  AlertTriangle,
  Bug,
  CheckCircle2,
  Clock,
  Code2,
  Copy,
  Cpu,
  GitCompare,
  Lightbulb,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Terminal,
  Wrench,
  XCircle,
} from 'lucide-react';
import { QuickEvaluation, QuickFindingSeverity } from '../../types';
import { useTheme } from '../../context/ThemeContext';
import { GlassPanel } from '../common/GlassPanel';
import { GlassCard } from '../common/GlassCard';
import { StatusBadge } from '../common/StatusBadge';
import { useToast } from '../common/Toast';

interface QuickEvalResultsProps {
  evaluation: QuickEvaluation;
  onJumpToLine: (line: number) => void;
  onReEvaluateFix: (correctedCode?: string) => Promise<void>;
  reEvaluatingFix: boolean;
}

export const QuickEvalResults: React.FC<QuickEvalResultsProps> = ({
  evaluation,
  onJumpToLine,
  onReEvaluateFix,
  reEvaluatingFix,
}) => {
  const { monacoTheme } = useTheme();
  const { showToast } = useToast();

  const [severityFilter, setSeverityFilter] = useState<'all' | QuickFindingSeverity>('all');
  const [fixViewMode, setFixViewMode] = useState<'diff' | 'corrected' | 'original'>('diff');
  const [outputTab, setOutputTab] = useState<'stdout' | 'stderr'>('stdout');

  const findings = evaluation.ai_analysis_json?.merged_findings || evaluation.static_analysis_json?.findings || [];
  const filteredFindings =
    severityFilter === 'all' ? findings : findings.filter((f) => f.severity === severityFilter);

  const score = evaluation.score_breakdown_json;
  const exec = evaluation.execution_result_json;
  const qualitySummary = evaluation.ai_analysis_json?.code_quality_summary;
  const qualityMetrics = evaluation.static_analysis_json?.quality_metrics;
  const improvements = evaluation.ai_analysis_json?.improvement_suggestions || [];
  const fixVer = evaluation.correction_verification_json || {};

  const severityStyles: Record<QuickFindingSeverity, { label: string; cls: string }> = {
    confirmed_error: {
      label: 'Confirmed Error',
      cls: 'bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/40',
    },
    warning: {
      label: 'Warning',
      cls: 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/40',
    },
    potential_issue: {
      label: 'Potential Issue',
      cls: 'bg-purple-500/15 text-purple-700 dark:text-purple-300 border-purple-500/40',
    },
    improvement_suggestion: {
      label: 'Improvement',
      cls: 'bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border-cyan-500/40',
    },
  };

  const handleCopyCorrected = async () => {
    if (!evaluation.corrected_code) return;
    try {
      await navigator.clipboard.writeText(evaluation.corrected_code);
      showToast({ type: 'success', title: 'Copied', message: 'Corrected code copied to clipboard.' });
    } catch {
      showToast({ type: 'error', title: 'Copy Failed', message: 'Clipboard access unavailable.' });
    }
  };

  return (
    <div className="space-y-6 animate-slide-up">
      {/* A. Evaluation Summary */}
      <GlassPanel elevated className="p-6 space-y-6">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-6">
          <div className="space-y-2 flex-1">
            <div className="flex flex-wrap items-center gap-2.5">
              <StatusBadge status={evaluation.runtime_status} size="md" />
              <span
                className={`px-2.5 py-1 rounded-full text-xs font-semibold border ${
                  evaluation.syntax_status === 'Valid'
                    ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30'
                    : 'bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/30'
                }`}
              >
                Syntax: {evaluation.syntax_status}
              </span>
              <span className="px-2.5 py-1 rounded-full text-xs font-mono glass-panel border border-indigo-500/30 text-indigo-700 dark:text-indigo-300">
                {evaluation.provider.toUpperCase()} ({evaluation.model})
              </span>
              <span
                className={`px-2.5 py-1 rounded-full text-xs font-mono border ${
                  evaluation.isolation_level === 'container'
                    ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-700 dark:text-emerald-300'
                    : 'bg-amber-500/10 border-amber-500/30 text-amber-700 dark:text-amber-300'
                }`}
              >
                Sandbox: {evaluation.sandbox_mode}
              </span>
            </div>

            <h2 className="text-lg font-bold text-slate-900 dark:text-white">
              Evaluation Summary (#{evaluation.id})
            </h2>
            <p className="text-sm text-slate-700 dark:text-slate-200 leading-relaxed">
              {evaluation.ai_analysis_json?.overall_assessment}
            </p>
            {evaluation.ai_analysis_json?.intended_behavior && (
              <p className="text-xs text-slate-600 dark:text-slate-300">
                <strong className="text-indigo-600 dark:text-indigo-300">Inferred Intent: </strong>
                {evaluation.ai_analysis_json.intended_behavior}
              </p>
            )}
          </div>

          {/* Score Ring / Total */}
          <div className="flex flex-row lg:flex-col items-center lg:items-end justify-between gap-2 border-t lg:border-t-0 lg:border-l border-slate-200/60 dark:border-slate-800 pt-4 lg:pt-0 lg:pl-8 shrink-0">
            <div className="text-left lg:text-right">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-300 block">
                Overall Quality Score
              </span>
              {score?.total_score !== null && score?.total_score !== undefined ? (
                <div>
                  <span className="text-4xl font-extrabold font-mono text-transparent bg-clip-text bg-gradient-to-r from-emerald-500 via-cyan-400 to-purple-500">
                    {score.total_score}
                  </span>
                  <span className="text-slate-500 dark:text-slate-300 text-sm font-bold"> / 100</span>
                </div>
              ) : (
                <span className="text-sm font-bold text-rose-500">Score Omitted (Infra Error)</span>
              )}
            </div>

            <div className="flex items-center gap-4 text-xs font-mono text-slate-600 dark:text-slate-300">
              <span className="flex items-center gap-1">
                <Clock className="w-3.5 h-3.5 text-cyan-500" />
                {exec?.execution_time_ms ?? 0} ms
              </span>
              <span className="flex items-center gap-1">
                <Cpu className="w-3.5 h-3.5 text-purple-500" />
                {exec?.memory_usage_kb ? `${Math.round(exec.memory_usage_kb)} KB` : 'N/A'}
              </span>
            </div>
          </div>
        </div>

        {/* Counts + 4-Pillar Score Breakdown */}
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-3 pt-4 border-t border-slate-200/50 dark:border-slate-800/80">
          <GlassCard className="p-3">
            <span className="text-[11px] text-slate-600 dark:text-slate-300 block">Confirmed Errors</span>
            <span className="text-xl font-bold font-mono text-rose-600 dark:text-rose-400">
              {evaluation.confirmed_errors_count}
            </span>
          </GlassCard>
          <GlassCard className="p-3">
            <span className="text-[11px] text-slate-600 dark:text-slate-300 block">Warnings</span>
            <span className="text-xl font-bold font-mono text-amber-600 dark:text-amber-400">
              {evaluation.warnings_count}
            </span>
          </GlassCard>
          <GlassCard className="p-3">
            <span className="text-[11px] text-slate-600 dark:text-slate-300 block">Potential Issues</span>
            <span className="text-xl font-bold font-mono text-purple-600 dark:text-purple-400">
              {evaluation.potential_issues_count}
            </span>
          </GlassCard>

          <GlassCard className="p-3">
            <span className="text-[11px] text-slate-600 dark:text-slate-300 block">Correctness &amp; Rel.</span>
            <span className="text-xl font-bold font-mono text-emerald-600 dark:text-emerald-400">
              {score?.correctness_reliability ?? '—'}
              <span className="text-xs text-slate-500 dark:text-slate-400">/40</span>
            </span>
          </GlassCard>
          <GlassCard className="p-3">
            <span className="text-[11px] text-slate-600 dark:text-slate-300 block">Quality &amp; Read.</span>
            <span className="text-xl font-bold font-mono text-indigo-600 dark:text-indigo-400">
              {score?.code_quality_readability ?? '—'}
              <span className="text-xs text-slate-500 dark:text-slate-400">/25</span>
            </span>
          </GlassCard>
          <GlassCard className="p-3">
            <span className="text-[11px] text-slate-600 dark:text-slate-300 block">Efficiency</span>
            <span className="text-xl font-bold font-mono text-cyan-600 dark:text-cyan-400">
              {score?.efficiency ?? '—'}
              <span className="text-xs text-slate-500 dark:text-slate-400">/20</span>
            </span>
          </GlassCard>
          <GlassCard className="p-3">
            <span className="text-[11px] text-slate-600 dark:text-slate-300 block">Security &amp; Best</span>
            <span className="text-xl font-bold font-mono text-purple-600 dark:text-purple-400">
              {score?.security_best_practices ?? '—'}
              <span className="text-xs text-slate-500 dark:text-slate-400">/15</span>
            </span>
          </GlassCard>
        </div>

        {score?.score_breakdown_note && (
          <p className="text-xs font-mono text-slate-600 dark:text-slate-300 glass-panel p-3 rounded-xl border border-[var(--border-glass)]">
            {score.score_breakdown_note}
          </p>
        )}
      </GlassPanel>

      {/* B. Error Analysis */}
      <GlassPanel className="p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 border-b border-slate-200/50 dark:border-slate-800 pb-4">
          <div>
            <h3 className="text-base font-bold text-slate-900 dark:text-white flex items-center gap-2">
              <Bug className="w-5 h-5 text-rose-500" />
              <span>Error &amp; Static Analysis Findings ({filteredFindings.length})</span>
            </h3>
            <p className="text-xs text-slate-600 dark:text-slate-300">
              Click any finding with a line number to jump directly to that line in the code editor.
            </p>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {(['all', 'confirmed_error', 'warning', 'potential_issue', 'improvement_suggestion'] as const).map((sev) => (
              <button
                key={sev}
                onClick={() => setSeverityFilter(sev)}
                className={`px-2.5 py-1 rounded-lg text-xs font-semibold capitalize cursor-pointer transition-all ${
                  severityFilter === sev
                    ? 'bg-indigo-600 text-white'
                    : 'glass-panel text-slate-700 dark:text-slate-300 hover:border-indigo-500/40'
                }`}
              >
                {sev === 'all' ? 'All' : severityStyles[sev].label}
              </button>
            ))}
          </div>
        </div>

        {filteredFindings.length > 0 ? (
          <div className="space-y-3">
            {filteredFindings.map((f, idx) => {
              const badge = severityStyles[f.severity] || severityStyles.potential_issue;
              return (
                <div
                  key={idx}
                  onClick={() => f.line_number && onJumpToLine(f.line_number)}
                  className={`glass-panel p-4 rounded-xl border border-[var(--border-glass)] space-y-2 transition-all ${
                    f.line_number ? 'cursor-pointer hover:border-indigo-500/50' : ''
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${badge.cls}`}>
                        {badge.label}
                      </span>
                      <span className="text-xs font-mono text-slate-600 dark:text-slate-300">
                        [{f.category}]
                      </span>
                      <h4 className="text-sm font-bold text-slate-900 dark:text-white">{f.title}</h4>
                    </div>

                    {f.line_number && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          onJumpToLine(f.line_number!);
                        }}
                        className="px-2.5 py-0.5 rounded-md bg-indigo-500/15 text-indigo-700 dark:text-indigo-300 border border-indigo-500/30 text-xs font-mono font-bold hover:bg-indigo-600 hover:text-white transition-colors cursor-pointer"
                      >
                        Jump to Line {f.line_number}
                      </button>
                    )}
                  </div>

                  {f.code_snippet && (
                    <pre className="p-2.5 rounded-lg bg-slate-900/90 text-amber-300 font-mono text-xs overflow-x-auto border border-slate-800">
                      {f.code_snippet}
                    </pre>
                  )}

                  <p className="text-xs text-slate-800 dark:text-slate-200 leading-relaxed">{f.explanation}</p>

                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs pt-1">
                    {f.why_it_happens && (
                      <div className="p-2.5 rounded-lg bg-slate-100/70 dark:bg-slate-900/60 border border-[var(--border-glass)] text-slate-700 dark:text-slate-300">
                        <strong className="text-slate-900 dark:text-white block mb-0.5">Why It Happens:</strong>
                        {f.why_it_happens}
                      </div>
                    )}
                    {f.recommended_correction && (
                      <div className="p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-800 dark:text-emerald-300">
                        <strong className="block mb-0.5">Recommended Fix:</strong>
                        {f.recommended_correction}
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        ) : (
          <div className="text-center py-8 text-xs text-slate-600 dark:text-slate-300">
            <CheckCircle2 className="w-8 h-8 text-emerald-500 mx-auto mb-2 opacity-70" />
            <p>No findings match the selected filter.</p>
          </div>
        )}
      </GlassPanel>

      {/* C. AI Suggested Fix */}
      <GlassPanel elevated className="p-6 space-y-5">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 border-b border-slate-200/50 dark:border-slate-800 pb-4">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30">
              <Wrench className="w-5 h-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-base font-bold text-slate-900 dark:text-white">AI Suggested Fix</h3>
                {evaluation.corrected_code && (
                  evaluation.correction_verified ? (
                    <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/40">
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      Verified in Sandbox
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/40">
                      <AlertTriangle className="w-3.5 h-3.5" />
                      Not Verified
                    </span>
                  )
                )}
              </div>
              <p className="text-xs text-slate-600 dark:text-slate-300">
                Original source is preserved untouched; fixes are executed separately in the sandbox to verify runtime behavior.
              </p>
            </div>
          </div>

          {evaluation.corrected_code && (
            <div className="flex flex-wrap items-center gap-2">
              <div className="inline-flex rounded-xl glass-panel p-1 border border-[var(--border-glass)]">
                {(
                  [
                    { id: 'diff', label: 'Side-by-Side Diff', icon: GitCompare },
                    { id: 'corrected', label: 'Corrected Code', icon: Code2 },
                    { id: 'original', label: 'Original Code', icon: Code2 },
                  ] as const
                ).map((tab) => {
                  const Icon = tab.icon;
                  return (
                    <button
                      key={tab.id}
                      onClick={() => setFixViewMode(tab.id)}
                      className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-semibold cursor-pointer transition-all ${
                        fixViewMode === tab.id
                          ? 'bg-indigo-600 text-white shadow-sm'
                          : 'text-slate-700 dark:text-slate-300 hover:bg-slate-200/50 dark:hover:bg-slate-800/50'
                      }`}
                    >
                      <Icon className="w-3.5 h-3.5" />
                      <span>{tab.label}</span>
                    </button>
                  );
                })}
              </div>

              <button
                onClick={() => void handleCopyCorrected()}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl glass-panel border border-[var(--border-glass)] text-xs font-semibold text-slate-800 dark:text-slate-200 hover:border-indigo-500/40 cursor-pointer"
              >
                <Copy className="w-3.5 h-3.5 text-cyan-500" />
                <span>Copy Corrected Code</span>
              </button>

              <button
                onClick={() => void onReEvaluateFix(evaluation.corrected_code || undefined)}
                disabled={reEvaluatingFix}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold shadow-md cursor-pointer disabled:opacity-50"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${reEvaluatingFix ? 'animate-spin' : ''}`} />
                <span>Re-Evaluate Corrected Code</span>
              </button>
            </div>
          )}
        </div>

        {evaluation.corrected_code ? (
          <div className="space-y-4">
            <div className="h-80 border border-[var(--border-glass)] rounded-xl overflow-hidden">
              {fixViewMode === 'diff' ? (
                <DiffEditor
                  height="100%"
                  language={evaluation.language}
                  theme={monacoTheme}
                  original={evaluation.code}
                  modified={evaluation.corrected_code}
                  options={{
                    readOnly: true,
                    renderSideBySide: true,
                    minimap: { enabled: false },
                    fontSize: 12,
                    scrollBeyondLastLine: false,
                  }}
                />
              ) : (
                <Editor
                  height="100%"
                  language={evaluation.language}
                  theme={monacoTheme}
                  value={fixViewMode === 'corrected' ? evaluation.corrected_code : evaluation.code}
                  options={{
                    readOnly: true,
                    minimap: { enabled: false },
                    fontSize: 12,
                    lineNumbers: 'on',
                    scrollBeyondLastLine: false,
                  }}
                />
              )}
            </div>

            {evaluation.correction_explanations_json?.length > 0 && (
              <div className="space-y-2">
                <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-300">
                  Explanation of Changes
                </h4>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {evaluation.correction_explanations_json.map((ch, idx) => (
                    <GlassCard key={idx} className="p-3 text-xs space-y-1">
                      <div className="flex items-center justify-between">
                        <span className="font-mono font-bold text-indigo-600 dark:text-indigo-300">
                          {ch.original_line ? `Original Line ${ch.original_line}` : 'Code Change'}
                        </span>
                      </div>
                      <pre className="p-2 rounded bg-slate-900/90 text-emerald-300 font-mono text-[11px] overflow-x-auto">
                        {ch.corrected_section}
                      </pre>
                      <p className="text-slate-700 dark:text-slate-300">{ch.reason}</p>
                    </GlassCard>
                  ))}
                </div>
              </div>
            )}

            {/* Separate Correction Sandbox Verification Output */}
            {fixVer.attempted && (
              <div
                className={`p-4 rounded-xl border text-xs space-y-2 ${
                  evaluation.correction_verified
                    ? 'bg-emerald-500/10 border-emerald-500/30'
                    : 'bg-rose-500/10 border-rose-500/30'
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-bold text-slate-900 dark:text-white flex items-center gap-1.5">
                    {evaluation.correction_verified ? (
                      <CheckCircle2 className="w-4 h-4 text-emerald-500" />
                    ) : (
                      <XCircle className="w-4 h-4 text-rose-500" />
                    )}
                    Corrected Code Sandbox Verification: {fixVer.status}
                  </span>
                  <span className="font-mono text-slate-600 dark:text-slate-300">
                    Exit Code: {fixVer.exit_code} • {fixVer.execution_time_ms ?? 0} ms • Mode: {fixVer.sandbox_mode}
                  </span>
                </div>
                {fixVer.stdout && (
                  <pre className="p-3 rounded-lg bg-slate-900/95 text-emerald-300 font-mono overflow-x-auto whitespace-pre-wrap">
                    {fixVer.stdout}
                  </pre>
                )}
                {fixVer.stderr && (
                  <pre className="p-3 rounded-lg bg-rose-950/60 text-rose-300 font-mono overflow-x-auto whitespace-pre-wrap">
                    {fixVer.stderr}
                  </pre>
                )}
                {fixVer.error_message && (
                  <p className="text-rose-700 dark:text-rose-300 font-mono">{fixVer.error_message}</p>
                )}
              </div>
            )}
          </div>
        ) : (
          <div className="text-center py-6 text-xs text-slate-600 dark:text-slate-300">
            <Sparkles className="w-7 h-7 mx-auto mb-2 text-emerald-500 opacity-70" />
            <p>
              {evaluation.runtime_status === 'Accepted' && evaluation.confirmed_errors_count === 0
                ? 'No automated fix required — the submitted code parsed and executed cleanly.'
                : 'No automatic fix was generated for this submission. Review the error diagnostics above.'}
            </p>
          </div>
        )}
      </GlassPanel>

      {/* D & E Grid: Code Quality / Improvements + Execution Output */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* C & D: Code Quality & Improvements */}
        <GlassPanel className="lg:col-span-6 p-6 space-y-5">
          <h3 className="text-base font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 text-purple-500" />
            <span>Code Quality &amp; Improvement Suggestions</span>
          </h3>

          {qualityMetrics && (
            <div className="grid grid-cols-3 gap-2 text-center text-xs">
              <GlassCard className="p-2.5">
                <span className="text-slate-600 dark:text-slate-300 block">Complexity</span>
                <span className="font-bold font-mono text-indigo-600 dark:text-indigo-300 text-base">
                  {qualityMetrics.cyclomatic_complexity}
                </span>
              </GlassCard>
              <GlassCard className="p-2.5">
                <span className="text-slate-600 dark:text-slate-300 block">Lines (LOC)</span>
                <span className="font-bold font-mono text-cyan-600 dark:text-cyan-300 text-base">
                  {qualityMetrics.lines_of_code}
                </span>
              </GlassCard>
              <GlassCard className="p-2.5">
                <span className="text-slate-600 dark:text-slate-300 block">Functions</span>
                <span className="font-bold font-mono text-emerald-600 dark:text-emerald-300 text-base">
                  {qualityMetrics.functions_found}
                </span>
              </GlassCard>
            </div>
          )}

          {qualitySummary && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-xs">
              <div className="glass-panel p-3 rounded-xl border border-[var(--border-glass)]">
                <strong className="text-slate-900 dark:text-white block">Readability &amp; Naming</strong>
                <p className="text-slate-700 dark:text-slate-300 mt-0.5">
                  {qualitySummary.readability} {qualitySummary.naming_conventions}
                </p>
              </div>
              <div className="glass-panel p-3 rounded-xl border border-[var(--border-glass)]">
                <strong className="text-slate-900 dark:text-white block">Maintainability &amp; Structure</strong>
                <p className="text-slate-700 dark:text-slate-300 mt-0.5">
                  {qualitySummary.maintainability} {qualitySummary.structure}
                </p>
              </div>
              <div className="glass-panel p-3 rounded-xl border border-[var(--border-glass)]">
                <strong className="text-slate-900 dark:text-white block">Performance</strong>
                <p className="text-slate-700 dark:text-slate-300 mt-0.5">{qualitySummary.performance}</p>
              </div>
              <div className="glass-panel p-3 rounded-xl border border-[var(--border-glass)]">
                <strong className="text-slate-900 dark:text-white block">Security Notes</strong>
                <p className="text-slate-700 dark:text-slate-300 mt-0.5">{qualitySummary.security_notes}</p>
              </div>
            </div>
          )}

          {improvements.length > 0 && (
            <div className="space-y-2.5">
              <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-300 flex items-center gap-1.5">
                <Lightbulb className="w-3.5 h-3.5 text-amber-500" />
                Actionable Improvements
              </h4>
              {improvements.map((imp, idx) => (
                <GlassCard key={idx} className="p-3 text-xs space-y-1.5">
                  <div className="font-bold text-indigo-600 dark:text-indigo-300">{imp.title}</div>
                  <p className="text-slate-700 dark:text-slate-300">{imp.explanation}</p>
                  {imp.example_code && (
                    <pre className="p-2.5 rounded-lg bg-slate-900/90 text-cyan-300 font-mono text-[11px] overflow-x-auto">
                      {imp.example_code}
                    </pre>
                  )}
                </GlassCard>
              ))}
            </div>
          )}
        </GlassPanel>

        {/* E. Execution Output */}
        <GlassPanel className="lg:col-span-6 p-6 space-y-4 flex flex-col">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200/50 dark:border-slate-800 pb-3">
            <h3 className="text-base font-bold text-slate-900 dark:text-white flex items-center gap-2">
              <Terminal className="w-5 h-5 text-cyan-500" />
              <span>Original Execution Output</span>
            </h3>
            <span className="text-xs font-mono text-slate-600 dark:text-slate-300">
              Exit Code: <strong>{exec?.exit_code ?? 0}</strong> • Mode: {exec?.sandbox_mode}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={() => setOutputTab('stdout')}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer transition-all ${
                outputTab === 'stdout'
                  ? 'bg-indigo-600 text-white'
                  : 'glass-panel text-slate-700 dark:text-slate-300'
              }`}
            >
              Standard Output (stdout)
            </button>
            <button
              onClick={() => setOutputTab('stderr')}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer transition-all ${
                outputTab === 'stderr'
                  ? 'bg-rose-600 text-white'
                  : 'glass-panel text-slate-700 dark:text-slate-300'
              }`}
            >
              <span>Standard Error (stderr)</span>
              {exec?.stderr && <span className="w-2 h-2 rounded-full bg-rose-400" />}
            </button>
          </div>

          <div className="flex-1 min-h-[220px]">
            {outputTab === 'stdout' ? (
              exec?.stdout ? (
                <pre className="p-4 h-full max-h-80 overflow-auto rounded-xl bg-slate-900/95 text-slate-100 border border-slate-800 font-mono text-xs whitespace-pre-wrap">
                  {exec.stdout}
                </pre>
              ) : (
                <div className="h-44 flex items-center justify-center rounded-xl glass-panel border border-[var(--border-glass)] text-xs text-slate-600 dark:text-slate-300 italic">
                  No standard output generated.
                </div>
              )
            ) : exec?.stderr ? (
              <pre className="p-4 h-full max-h-80 overflow-auto rounded-xl bg-rose-950/60 text-rose-200 border border-rose-900/60 font-mono text-xs whitespace-pre-wrap">
                {exec.stderr}
              </pre>
            ) : (
              <div className="h-44 flex items-center justify-center rounded-xl glass-panel border border-[var(--border-glass)] text-xs text-slate-600 dark:text-slate-300 italic">
                No standard error output generated.
              </div>
            )}
          </div>

          {evaluation.isolation_level !== 'container' && (
            <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-xs text-amber-800 dark:text-amber-200 flex items-start gap-2">
              <ShieldAlert className="w-4 h-4 text-amber-500 shrink-0 mt-0.5" />
              <span>
                Executed in host subprocess fallback mode (`{evaluation.sandbox_mode}`): host secrets are scrubbed and resource/output caps enforced, though OS container isolation requires Docker.
              </span>
            </div>
          )}
        </GlassPanel>
      </div>
    </div>
  );
};
