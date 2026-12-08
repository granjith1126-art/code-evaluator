import React, { useCallback, useEffect, useState } from 'react';
import { useSearchParams, Link } from 'react-router-dom';
import Editor from '@monaco-editor/react';
import {
  Play,
  Send,
  RotateCcw,
  CheckCircle2,
  AlertCircle,
  Clock,
  Cpu,
  Terminal,
  Layers,
  ArrowRight,
} from 'lucide-react';
import { api } from '../lib/api';
import { Problem, Submission } from '../types';
import { useTheme } from '../context/ThemeContext';
import { StatusBadge } from '../components/common/StatusBadge';
import { useToast } from '../components/common/Toast';

export const WorkspacePage: React.FC = () => {
  const { monacoTheme } = useTheme();
  const { showToast } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();
  const slugParam = searchParams.get('problem');

  const [problems, setProblems] = useState<Problem[]>([]);
  const [selectedProblem, setSelectedProblem] = useState<Problem | null>(null);
  const [code, setCode] = useState('');
  const [isRunning, setIsRunning] = useState(false);
  const [loadingProblem, setLoadingProblem] = useState(true);
  const [activeTab, setActiveTab] = useState<'tests' | 'stdout'>('tests');
  const [lastSubmission, setLastSubmission] = useState<Submission | null>(null);
  const [activeTestCaseIndex, setActiveTestCaseIndex] = useState(0);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadProblemDetails = useCallback(async (slug: string) => {
    setErrorMsg(null);
    try {
      const fullProblem = await api.getProblem(slug);
      setSelectedProblem(fullProblem);
      setCode(fullProblem.starter_code || 'def solution():\n    pass\n');
      setLastSubmission(null);
      setSearchParams({ problem: slug }, { replace: true });
    } catch (err: any) {
      setErrorMsg(err.message);
    }
  }, [setSearchParams]);

  useEffect(() => {
    let active = true;
    api.getProblems({ page_size: 100 })
      .then((res) => {
        if (!active) return;
        setProblems(res.items);
        if (res.items.length > 0) {
          const matched = slugParam ? res.items.find((p) => p.slug === slugParam) : res.items[0];
          const initialProblem = matched || res.items[0];
          void loadProblemDetails(initialProblem.slug);
        }
      })
      .catch((err) => {
        if (active) setErrorMsg(err.message);
      })
      .finally(() => {
        if (active) setLoadingProblem(false);
      });
    return () => {
      active = false;
    };
  }, [slugParam, loadProblemDetails]);

  const handleRunCode = async (runOnlyPublic: boolean) => {
    if (!selectedProblem || isRunning) return;
    setIsRunning(true);
    setErrorMsg(null);

    try {
      const res = await api.createSubmission({
        problem_id: selectedProblem.id,
        code,
        language: 'python',
        run_only_public: runOnlyPublic,
      });
      setLastSubmission(res);
      setActiveTab('tests');
      setActiveTestCaseIndex(0);
      showToast({
        type: res.status === 'Accepted' ? 'success' : 'warning',
        title: res.status,
        message: `Passed ${res.tests_passed}/${res.tests_total} tests (${res.total_score}/100 pts).`,
      });
    } catch (err: any) {
      setErrorMsg(err.message);
      showToast({ type: 'error', title: 'Execution Failed', message: err.message });
    } finally {
      setIsRunning(false);
    }
  };

  const handleResetCode = () => {
    if (selectedProblem && confirm('Reset code editor to starter template?')) {
      setCode(selectedProblem.starter_code || '');
    }
  };

  return (
    <div className="min-h-[calc(100vh-4rem)] lg:h-[calc(100vh-4rem)] flex flex-col lg:overflow-hidden animate-fade-in">
      <div className="min-h-14 py-2 glass-panel border-b border-[var(--border-glass)] px-4 sm:px-6 flex flex-wrap items-center justify-between gap-3 shrink-0 z-20">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <Layers className="w-4 h-4 text-indigo-500" />
            <select
              aria-label="Select coding problem"
              value={selectedProblem?.slug || ''}
              onChange={(e) => void loadProblemDetails(e.target.value)}
              disabled={problems.length === 0}
              className="bg-slate-100/80 dark:bg-slate-900/80 border border-[var(--border-glass)] rounded-xl px-3 py-1.5 text-xs sm:text-sm font-semibold text-slate-900 dark:text-white focus:outline-none focus:ring-2 focus:ring-indigo-500/50 cursor-pointer"
            >
              {problems.length === 0 ? (
                <option value="">No problems available</option>
              ) : (
                problems.map((p) => (
                  <option key={p.id} value={p.slug} className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">
                    {p.title} ({p.difficulty})
                  </option>
                ))
              )}
            </select>
          </div>

          {selectedProblem && (
            <span
              className={`px-2.5 py-0.5 rounded-full text-xs font-semibold capitalize border ${
                selectedProblem.difficulty === 'easy'
                  ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30'
                  : selectedProblem.difficulty === 'medium'
                  ? 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30'
                  : 'bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/30'
              }`}
            >
              {selectedProblem.difficulty}
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={handleResetCode}
            disabled={!selectedProblem}
            className="p-2 text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-slate-100 rounded-xl hover:bg-slate-200/50 dark:hover:bg-slate-800/50 transition-colors cursor-pointer disabled:opacity-40"
            title="Reset code template"
            aria-label="Reset code template"
          >
            <RotateCcw className="w-4 h-4" />
          </button>

          <button
            onClick={() => void handleRunCode(true)}
            disabled={isRunning || !selectedProblem}
            className="flex items-center gap-2 px-3.5 py-1.5 rounded-xl bg-slate-200/70 dark:bg-slate-800/80 hover:bg-slate-300 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-200 border border-[var(--border-glass)] text-xs font-semibold transition-all cursor-pointer disabled:opacity-50"
          >
            <Play className="w-3.5 h-3.5 text-indigo-500" />
            <span>Run Public Tests</span>
          </button>

          <button
            onClick={() => void handleRunCode(false)}
            disabled={isRunning || !selectedProblem}
            className="flex items-center gap-2 px-4 py-1.5 rounded-xl bg-gradient-to-r from-indigo-600 via-indigo-500 to-cyan-500 hover:from-indigo-500 hover:to-cyan-400 text-white text-xs font-semibold shadow-md shadow-indigo-500/20 transition-all cursor-pointer disabled:opacity-50 active:scale-95"
          >
            {isRunning ? (
              <div className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
            ) : (
              <Send className="w-3.5 h-3.5" />
            )}
            <span>Submit Solution</span>
          </button>
        </div>
      </div>

      <div className="flex-1 grid grid-cols-1 lg:grid-cols-12 lg:overflow-hidden">
        <div className="lg:col-span-5 glass-panel border-b lg:border-b-0 lg:border-r border-[var(--border-glass)] overflow-y-auto p-6 space-y-6">
          {loadingProblem ? (
            <div className="text-sm text-slate-600 dark:text-slate-300">Loading problem workspace...</div>
          ) : selectedProblem ? (
            <>
              <div>
                <h2 className="text-xl font-bold text-slate-900 dark:text-white tracking-tight">
                  {selectedProblem.title}
                </h2>
                <div className="flex items-center gap-4 text-xs text-slate-500 dark:text-slate-400 mt-2">
                  <div className="flex items-center gap-1 font-mono">
                    <Clock className="w-3.5 h-3.5 text-indigo-500" />
                    <span>Time Limit: {selectedProblem.time_limit_seconds}s</span>
                  </div>
                  <div className="flex items-center gap-1 font-mono">
                    <Cpu className="w-3.5 h-3.5 text-cyan-500" />
                    <span>Memory: {selectedProblem.memory_limit_mb}MB</span>
                  </div>
                </div>
              </div>

              <div className="text-slate-700 dark:text-slate-300 text-sm leading-relaxed whitespace-pre-line">
                {selectedProblem.description}
              </div>

              {selectedProblem.function_signature && (
                <div>
                  <h4 className="text-xs font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wider mb-2">
                    Target Signature
                  </h4>
                  <pre className="p-3 bg-slate-900/90 text-cyan-300 border border-[var(--border-glass)] rounded-xl font-mono text-xs overflow-x-auto">
                    {selectedProblem.function_signature}
                  </pre>
                </div>
              )}

              {selectedProblem.test_cases && selectedProblem.test_cases.filter((t) => !t.is_hidden).length > 0 && (
                <div className="space-y-3">
                  <h4 className="text-xs font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wider">
                    Public Examples
                  </h4>
                  {selectedProblem.test_cases
                    .filter((t) => !t.is_hidden)
                    .map((tc, idx) => (
                      <div key={idx} className="glass-panel p-3.5 rounded-xl text-xs space-y-1.5 border border-[var(--border-glass)]">
                        <div className="flex items-center justify-between text-slate-600 dark:text-slate-300">
                          <span className="font-semibold text-indigo-600 dark:text-indigo-400">Example {idx + 1}</span>
                          {tc.explanation && <span className="italic">{tc.explanation}</span>}
                        </div>
                        <div className="font-mono text-slate-800 dark:text-slate-200 break-all">
                          <span className="text-slate-600 dark:text-slate-300">Input: </span>
                          {tc.input_data}
                        </div>
                        <div className="font-mono text-slate-800 dark:text-slate-200 break-all">
                          <span className="text-slate-600 dark:text-slate-300">Output: </span>
                          {tc.expected_output}
                        </div>
                      </div>
                    ))}
                </div>
              )}

              {selectedProblem.constraints && (
                <div>
                  <h4 className="text-xs font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wider mb-1.5">Constraints</h4>
                  <p className="text-xs text-slate-600 dark:text-slate-300 font-mono glass-panel p-2.5 rounded-xl border border-[var(--border-glass)]">
                    {selectedProblem.constraints}
                  </p>
                </div>
              )}
            </>
          ) : (
            <div className="text-center py-12 space-y-3">
              <p className="text-sm text-slate-600 dark:text-slate-300">No coding problems found in the database.</p>
              <Link to="/problems" className="text-xs font-semibold text-indigo-600 dark:text-indigo-400 hover:underline">
                Create a Problem in Library
              </Link>
            </div>
          )}
        </div>

        <div className="lg:col-span-7 flex flex-col min-h-[540px] lg:h-full overflow-hidden">
          <div className="h-[320px] lg:h-[58%] border-b border-[var(--border-glass)] relative">
            <Editor
              height="100%"
              language="python"
              theme={monacoTheme}
              value={code}
              onChange={(val) => setCode(val || '')}
              options={{
                minimap: { enabled: false },
                fontSize: 13,
                fontFamily: "'JetBrains Mono', 'Fira Code', Menlo, monospace",
                lineNumbers: 'on',
                scrollBeyondLastLine: false,
                automaticLayout: true,
                padding: { top: 12, bottom: 12 },
              }}
            />
          </div>

          <div className="flex-1 lg:h-[42%] flex flex-col glass-panel overflow-hidden">
            <div className="min-h-10 py-1 border-b border-[var(--border-glass)] px-4 flex flex-wrap items-center justify-between gap-2 shrink-0">
              <div className="flex items-center gap-1">
                <button
                  onClick={() => setActiveTab('tests')}
                  className={`flex items-center gap-1.5 px-3 py-1 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
                    activeTab === 'tests'
                      ? 'bg-indigo-600/15 dark:bg-indigo-500/20 text-indigo-700 dark:text-indigo-300 border border-indigo-500/30'
                      : 'text-slate-500 hover:text-slate-900 dark:hover:text-slate-100'
                  }`}
                >
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  <span>Test Results</span>
                  {lastSubmission && (
                    <span className="ml-1 text-[10px] px-1.5 py-0.2 rounded-full bg-slate-200 dark:bg-slate-700 text-slate-700 dark:text-slate-300 font-mono">
                      {lastSubmission.tests_passed}/{lastSubmission.tests_total}
                    </span>
                  )}
                </button>

                <button
                  onClick={() => setActiveTab('stdout')}
                  className={`flex items-center gap-1.5 px-3 py-1 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
                    activeTab === 'stdout'
                      ? 'bg-indigo-600/15 dark:bg-indigo-500/20 text-indigo-700 dark:text-indigo-300 border border-indigo-500/30'
                      : 'text-slate-500 hover:text-slate-900 dark:hover:text-slate-100'
                  }`}
                >
                  <Terminal className="w-3.5 h-3.5" />
                  <span>Console Logs</span>
                  {lastSubmission?.stderr && (
                    <span className="w-2 h-2 rounded-full bg-rose-500" title="Stderr recorded" />
                  )}
                </button>
              </div>

              {lastSubmission && (
                <div className="flex items-center gap-3">
                  <StatusBadge status={lastSubmission.status} size="sm" />
                  <span className="text-xs font-bold text-indigo-600 dark:text-indigo-400 font-mono">
                    Score: {lastSubmission.total_score}/100
                  </span>
                  <Link
                    to={`/submissions/${lastSubmission.id}`}
                    className="text-[11px] font-semibold text-cyan-600 dark:text-cyan-400 hover:underline flex items-center gap-1"
                  >
                    <span>Full Analysis</span>
                    <ArrowRight className="w-3 h-3" />
                  </Link>
                </div>
              )}
            </div>

            <div className="flex-1 p-4 overflow-y-auto">
              {errorMsg && (
                <div className="p-3 bg-rose-500/15 border border-rose-500/30 rounded-xl text-rose-700 dark:text-rose-300 text-xs mb-3 flex items-center gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0 text-rose-500" />
                  <span>{errorMsg}</span>
                </div>
              )}

              {lastSubmission ? (
                activeTab === 'tests' ? (
                  <div className="space-y-3">
                    {lastSubmission.test_results && lastSubmission.test_results.length > 0 ? (
                      <>
                        <div className="flex items-center gap-2 overflow-x-auto pb-1">
                          {lastSubmission.test_results.map((tr, idx) => (
                            <button
                              key={idx}
                              onClick={() => setActiveTestCaseIndex(idx)}
                              className={`flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-mono transition-all shrink-0 cursor-pointer ${
                                activeTestCaseIndex === idx
                                  ? 'bg-slate-200 dark:bg-slate-800 text-slate-900 dark:text-white border border-[var(--border-glass)] shadow-sm'
                                  : 'text-slate-500 hover:bg-slate-200/40 dark:hover:bg-slate-800/40'
                              }`}
                            >
                              <span className={`w-2 h-2 rounded-full ${tr.passed ? 'bg-emerald-500' : 'bg-rose-500'}`} />
                              <span>Case {idx + 1}</span>
                              {tr.is_hidden && <span className="text-[10px] text-slate-600 dark:text-slate-300">(hidden)</span>}
                            </button>
                          ))}
                        </div>

                        {lastSubmission.test_results[activeTestCaseIndex] && (
                          <div className="glass-panel p-3.5 rounded-xl space-y-2 text-xs font-mono">
                            <div className="flex items-center justify-between text-slate-600 dark:text-slate-300">
                              <span>
                                Status:{' '}
                                <strong className={lastSubmission.test_results[activeTestCaseIndex].passed ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600 dark:text-rose-400'}>
                                  {lastSubmission.test_results[activeTestCaseIndex].status}
                                </strong>
                              </span>
                              <span>{lastSubmission.test_results[activeTestCaseIndex].execution_time_ms} ms</span>
                            </div>

                            {!lastSubmission.test_results[activeTestCaseIndex].is_hidden ? (
                              <>
                                <div>
                                  <span className="text-slate-600 dark:text-slate-300 block mb-0.5">Expected Output:</span>
                                  <div className="p-2 bg-slate-100/80 dark:bg-slate-900/80 border border-[var(--border-glass)] rounded-lg text-slate-900 dark:text-slate-200">
                                    {lastSubmission.test_results[activeTestCaseIndex].expected_output}
                                  </div>
                                </div>
                                <div>
                                  <span className="text-slate-600 dark:text-slate-300 block mb-0.5">Actual Output:</span>
                                  <div
                                    className={`p-2 bg-slate-100/80 dark:bg-slate-900/80 border rounded-lg ${
                                      lastSubmission.test_results[activeTestCaseIndex].passed
                                        ? 'border-emerald-500/30 text-emerald-700 dark:text-emerald-300'
                                        : 'border-rose-500/30 text-rose-700 dark:text-rose-300'
                                    }`}
                                  >
                                    {lastSubmission.test_results[activeTestCaseIndex].actual_output || '<no output>'}
                                  </div>
                                </div>
                              </>
                            ) : (
                              <div className="text-slate-600 dark:text-slate-300 italic">
                                Hidden test inputs and outputs are masked to protect evaluation integrity.
                              </div>
                            )}

                            {lastSubmission.test_results[activeTestCaseIndex].error_message && (
                              <div>
                                <span className="text-rose-500 block mb-0.5">Diagnostics:</span>
                                <div className="p-2 bg-rose-500/10 border border-rose-500/30 rounded-lg text-rose-700 dark:text-rose-300">
                                  {lastSubmission.test_results[activeTestCaseIndex].error_message}
                                </div>
                              </div>
                            )}
                          </div>
                        )}
                      </>
                    ) : (
                      <div className="p-3 bg-rose-500/10 border border-rose-500/30 rounded-xl text-xs font-mono text-rose-700 dark:text-rose-300">
                        {lastSubmission.error_message || `${lastSubmission.status}: Execution halted before test cases ran.`}
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="space-y-2 font-mono text-xs">
                    {lastSubmission.stdout && (
                      <div>
                        <span className="text-slate-600 dark:text-slate-300 font-semibold block mb-1">Standard Output:</span>
                        <pre className="p-3 bg-slate-900/90 border border-[var(--border-glass)] rounded-xl text-slate-100 overflow-x-auto whitespace-pre-wrap">
                          {lastSubmission.stdout}
                        </pre>
                      </div>
                    )}
                    {lastSubmission.stderr && (
                      <div>
                        <span className="text-rose-500 font-semibold block mb-1">Standard Error:</span>
                        <pre className="p-3 bg-rose-950/40 border border-rose-900/60 rounded-xl text-rose-300 overflow-x-auto whitespace-pre-wrap">
                          {lastSubmission.stderr}
                        </pre>
                      </div>
                    )}
                    {!lastSubmission.stdout && !lastSubmission.stderr && (
                      <p className="text-slate-600 dark:text-slate-300 italic">No console output generated by this execution.</p>
                    )}
                  </div>
                )
              ) : (
                <div className="h-full flex flex-col items-center justify-center text-slate-600 dark:text-slate-300 text-xs">
                  <Play className="w-8 h-8 mb-2 opacity-30 text-indigo-500" />
                  <span>Click "Run Public Tests" or "Submit Solution" to trigger deterministic execution.</span>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
