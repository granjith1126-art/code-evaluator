import React, { useCallback, useEffect, useRef, useState } from 'react';
import Editor from '@monaco-editor/react';
import {
  Sparkles,
  Play,
  Trash2,
  Copy,
  Upload,
  History,
  FileCode,
  ClipboardPaste,
  Wand2,
  CheckCircle2,
  AlertTriangle,
  Eye,
} from 'lucide-react';
import { api } from '../lib/api';
import {
  QuickEvaluation,
  QuickEvaluationSummary,
  SupportedLanguage,
} from '../types';
import { useTheme } from '../context/ThemeContext';
import { GlassPanel } from '../components/common/GlassPanel';
import { StatusBadge } from '../components/common/StatusBadge';
import { useToast } from '../components/common/Toast';
import { QuickEvalResults } from '../components/quick-eval/QuickEvalResults';

const CODE_SAMPLES: Record<string, { label: string; code: string; stdin: string; expected: string }> = {
  buggy_grader: {
    label: 'Buggy Student Grader (Acceptance Demo)',
    code: `def calculate_average(marks):
    total = 0

    for mark in marks:
        total += mark

    average = total / len(mark)
    return average


def get_grade(average):
    if average >= 90:
        return "A"
    elif average >= 75:
        return "B"
    elif average >= 50:
        return "C"
    else:
        return "Fail"


def find_topper(students):
    topper = ""
    highest_marks = 0

    for name, marks in students.items():
        average = calculate_average(marks)

        if average > highest_mark:
            highest_marks = average
            topper = name

    return topper


students = {
    "Rahul": [85, 90, 88],
    "Priya": [95, 92, 98],
    "Arun": [45, 55, 50],
    "Sneha": [78, 82, 80]
}

for name, marks in students.items():
    average = calculate_average(marks)
    grade = get_grade(average)

    print("Student:", name)
    print("Average:", average)
    print("Grade:", grade)

print("Class Topper:", find_topper(students))`,
    stdin: '',
    expected: '',
  },
  clean_factorial: {
    label: 'Clean Recursive Factorial (with Stdin)',
    code: `def factorial(n: int) -> int:
    """Compute n! recursively."""
    if n <= 1:
        return 1
    return n * factorial(n - 1)


value = int(input().strip())
print(factorial(value))`,
    stdin: '6',
    expected: '720',
  },
  syntax_error: {
    label: 'Syntax Error (Missing Colon)',
    code: `def greet(name)
    return f"Hello, {name}!"

print(greet("Developer"))`,
    stdin: '',
    expected: '',
  },
  runtime_error: {
    label: 'Runtime Error (Division by Zero)',
    code: `def ratio(a: int, b: int) -> float:
    return a / b

print(ratio(10, 0))`,
    stdin: '',
    expected: '',
  },
};

export const QuickEvaluationPage: React.FC = () => {
  const { monacoTheme } = useTheme();
  const { showToast } = useToast();

  const editorRef = useRef<any>(null);
  const decorationsRef = useRef<string[]>([]);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [viewTab, setViewTab] = useState<'studio' | 'history'>('studio');
  const [languages, setLanguages] = useState<SupportedLanguage[]>([
    {
      id: 'python',
      name: 'Python 3.12',
      monaco_language: 'python',
      file_extensions: ['.py'],
      static_analysis: true,
      sandbox_execution: true,
      ai_fix_verification: true,
    },
  ]);
  const [language, setLanguage] = useState('python');
  const [code, setCode] = useState(CODE_SAMPLES.buggy_grader.code);
  const [stdinData, setStdinData] = useState('');
  const [execArgsText, setExecArgsText] = useState('');
  const [expectedOutput, setExpectedOutput] = useState('');
  const [provider, setProvider] = useState<string>('');
  const [editorHeight, setEditorHeight] = useState<number>(400);

  const [evaluating, setEvaluating] = useState(false);
  const [reEvaluatingFix, setReEvaluatingFix] = useState(false);
  const [currentResult, setCurrentResult] = useState<QuickEvaluation | null>(null);
  const [historyItems, setHistoryItems] = useState<QuickEvaluationSummary[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(false);

  useEffect(() => {
    let active = true;
    api.getQuickLanguages()
      .then((res) => {
        if (active && res.languages.length > 0) {
          setLanguages(res.languages);
        }
      })
      .catch(() => {});

    api.getQuickEvaluationHistory(1, 30)
      .then((res) => {
        if (active) setHistoryItems(res.items);
      })
      .catch(() => {});

    return () => {
      active = false;
    };
  }, []);

  const refreshHistory = useCallback(async () => {
    setLoadingHistory(true);
    try {
      const res = await api.getQuickEvaluationHistory(1, 30);
      setHistoryItems(res.items);
    } catch (err: any) {
      showToast({ type: 'error', title: 'History Error', message: err.message });
    } finally {
      setLoadingHistory(false);
    }
  }, [showToast]);

  const handleEvaluate = async () => {
    if (!code.trim() || evaluating) {
      showToast({ type: 'warning', title: 'Empty Code', message: 'Paste or write code to evaluate.' });
      return;
    }
    setEvaluating(true);
    try {
      const parsedArgs = execArgsText
        .split(/\s+/)
        .map((s) => s.trim())
        .filter(Boolean);

      const res = await api.runQuickEvaluation({
        code,
        language,
        stdin_data: stdinData,
        execution_args: parsedArgs,
        expected_output: expectedOutput.trim() ? expectedOutput : null,
        provider: provider || undefined,
      });
      setCurrentResult(res);
      setHistoryItems((prev) => [
        {
          id: res.id,
          language: res.language,
          status: res.status,
          syntax_status: res.syntax_status,
          runtime_status: res.runtime_status,
          sandbox_mode: res.sandbox_mode,
          total_score: res.total_score,
          confirmed_errors_count: res.confirmed_errors_count,
          warnings_count: res.warnings_count,
          potential_issues_count: res.potential_issues_count,
          correction_verified: res.correction_verified,
          provider: res.provider,
          model: res.model,
          code_preview: (res.code.split('\n')[0] || '').slice(0, 80),
          created_at: res.created_at,
        } as QuickEvaluationSummary,
        ...prev.filter((item) => item.id !== res.id),
      ]);
      showToast({
        type: res.confirmed_errors_count === 0 && res.runtime_status === 'Accepted' ? 'success' : 'info',
        title: `Quick Evaluation #${res.id}`,
        message: `${res.status} — Score: ${res.total_score ?? 'N/A'}/100`,
      });
    } catch (err: any) {
      showToast({ type: 'error', title: 'Evaluation Failed', message: err.message });
    } finally {
      setEvaluating(false);
    }
  };

  const handleReEvaluateFix = async (correctedCode?: string) => {
    if (!currentResult || reEvaluatingFix) return;
    setReEvaluatingFix(true);
    try {
      const updated = await api.reEvaluateQuickFix(currentResult.id, correctedCode);
      setCurrentResult(updated);
      showToast({
        type: updated.correction_verified ? 'success' : 'warning',
        title: updated.correction_verified ? 'Fix Verified' : 'Fix Verification Failed',
        message: `Sandbox status: ${updated.correction_verification_json?.status || 'Checked'}`,
      });
    } catch (err: any) {
      showToast({ type: 'error', title: 'Verification Failed', message: err.message });
    } finally {
      setReEvaluatingFix(false);
    }
  };

  const handleJumpToLine = (line: number) => {
    const editor = editorRef.current;
    if (!editor) return;
    editor.revealLineInCenter(line);
    editor.setPosition({ lineNumber: line, column: 1 });
    editor.focus();
    decorationsRef.current = editor.deltaDecorations(decorationsRef.current, [
      {
        range: { startLineNumber: line, startColumn: 1, endLineNumber: line, endColumn: 1 },
        options: {
          isWholeLine: true,
          className: 'bg-rose-500/20',
          inlineClassName: 'font-semibold',
        },
      },
    ]);
  };

  const handleFormatCode = () => {
    editorRef.current?.getAction('editor.action.formatDocument')?.run();
  };

  const handleCopyCode = async () => {
    try {
      await navigator.clipboard.writeText(code);
      showToast({ type: 'success', title: 'Copied', message: 'Editor code copied to clipboard.' });
    } catch {
      showToast({ type: 'error', title: 'Copy Failed', message: 'Clipboard unavailable.' });
    }
  };

  const handlePasteCode = async () => {
    try {
      const text = await navigator.clipboard.readText();
      if (text) {
        setCode(text);
        showToast({ type: 'info', title: 'Pasted', message: 'Replaced editor content from clipboard.' });
      }
    } catch {
      showToast({ type: 'warning', title: 'Paste Unavailable', message: 'Use Ctrl+V directly inside the editor.' });
    }
  };

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setCode(reader.result);
        showToast({ type: 'success', title: 'File Loaded', message: `Loaded ${file.name} into editor.` });
      }
    };
    reader.readAsText(file);
    e.target.value = '';
  };

  const handleOpenHistoryItem = async (id: number) => {
    try {
      const full = await api.getQuickEvaluation(id);
      setCode(full.code);
      setStdinData(full.stdin_data || '');
      setExecArgsText((full.execution_args || []).join(' '));
      setExpectedOutput(full.expected_output || '');
      setCurrentResult(full);
      setViewTab('studio');
    } catch (err: any) {
      showToast({ type: 'error', title: 'Open Failed', message: err.message });
    }
  };

  const handleDeleteHistoryItem = async (id: number) => {
    if (!confirm(`Delete Quick Evaluation #${id}?`)) return;
    try {
      await api.deleteQuickEvaluation(id);
      setHistoryItems((prev) => prev.filter((item) => item.id !== id));
      if (currentResult?.id === id) setCurrentResult(null);
      showToast({ type: 'success', title: 'Deleted', message: `Removed evaluation #${id}.` });
    } catch (err: any) {
      showToast({ type: 'error', title: 'Delete Failed', message: err.message });
    }
  };

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6 animate-fade-in">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-slate-900 dark:text-white flex items-center gap-2">
            <Sparkles className="w-7 h-7 text-emerald-500" />
            <span>Quick Code Evaluation</span>
          </h1>
          <p className="text-slate-600 dark:text-slate-300 text-sm mt-1">
            Analyze any standalone Python code without a problem statement: AST static analysis, sandbox execution, AI review, and verified fixes.
          </p>
        </div>

        <div className="inline-flex rounded-xl glass-panel p-1 border border-[var(--border-glass)] self-start sm:self-auto">
          <button
            onClick={() => setViewTab('studio')}
            className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold cursor-pointer transition-all ${
              viewTab === 'studio'
                ? 'bg-indigo-600 text-white shadow-sm'
                : 'text-slate-700 dark:text-slate-300'
            }`}
          >
            <FileCode className="w-3.5 h-3.5" />
            <span>Evaluation Studio</span>
          </button>
          <button
            onClick={() => {
              setViewTab('history');
              void refreshHistory();
            }}
            className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold cursor-pointer transition-all ${
              viewTab === 'history'
                ? 'bg-indigo-600 text-white shadow-sm'
                : 'text-slate-700 dark:text-slate-300'
            }`}
          >
            <History className="w-3.5 h-3.5" />
            <span>History ({historyItems.length})</span>
          </button>
        </div>
      </div>

      {viewTab === 'studio' ? (
        <>
          {/* Editor & Configuration Panel */}
          <GlassPanel elevated className="p-5 space-y-4">
            {/* Toolbar */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200/50 dark:border-slate-800 pb-3">
              <div className="flex flex-wrap items-center gap-2">
                <select
                  aria-label="Programming language"
                  value={language}
                  onChange={(e) => setLanguage(e.target.value)}
                  className="bg-slate-100/80 dark:bg-slate-900/80 border border-[var(--border-glass)] rounded-xl px-3 py-1.5 text-xs font-semibold text-slate-900 dark:text-white cursor-pointer"
                >
                  {languages.map((lang) => (
                    <option key={lang.id} value={lang.id} className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">
                      {lang.name}
                    </option>
                  ))}
                </select>

                <select
                  aria-label="Load sample code"
                  defaultValue=""
                  onChange={(e) => {
                    const sample = CODE_SAMPLES[e.target.value];
                    if (sample) {
                      setCode(sample.code);
                      setStdinData(sample.stdin);
                      setExpectedOutput(sample.expected);
                      setCurrentResult(null);
                    }
                  }}
                  className="bg-slate-100/80 dark:bg-slate-900/80 border border-[var(--border-glass)] rounded-xl px-3 py-1.5 text-xs font-medium text-slate-900 dark:text-white cursor-pointer"
                >
                  <option value="" disabled className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">
                    Load Sample Code...
                  </option>
                  {Object.entries(CODE_SAMPLES).map(([key, item]) => (
                    <option key={key} value={key} className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">
                      {item.label}
                    </option>
                  ))}
                </select>

                <select
                  aria-label="Editor height"
                  value={editorHeight}
                  onChange={(e) => setEditorHeight(parseInt(e.target.value, 10))}
                  className="bg-slate-100/80 dark:bg-slate-900/80 border border-[var(--border-glass)] rounded-xl px-2.5 py-1.5 text-xs font-medium text-slate-700 dark:text-slate-300 cursor-pointer"
                >
                  <option value={300} className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">Compact (300px)</option>
                  <option value={400} className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">Standard (400px)</option>
                  <option value={560} className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">Expanded (560px)</option>
                </select>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".py,text/x-python"
                  onChange={handleFileUpload}
                  className="hidden"
                />
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="flex items-center gap-1 px-2.5 py-1.5 rounded-xl glass-panel border border-[var(--border-glass)] text-xs font-medium text-slate-700 dark:text-slate-200 hover:border-indigo-500/40 cursor-pointer"
                >
                  <Upload className="w-3.5 h-3.5 text-indigo-500" />
                  <span>Upload .py</span>
                </button>
                <button
                  type="button"
                  onClick={() => void handlePasteCode()}
                  className="flex items-center gap-1 px-2.5 py-1.5 rounded-xl glass-panel border border-[var(--border-glass)] text-xs font-medium text-slate-700 dark:text-slate-200 hover:border-indigo-500/40 cursor-pointer"
                >
                  <ClipboardPaste className="w-3.5 h-3.5 text-purple-500" />
                  <span>Paste</span>
                </button>
                <button
                  type="button"
                  onClick={handleFormatCode}
                  className="flex items-center gap-1 px-2.5 py-1.5 rounded-xl glass-panel border border-[var(--border-glass)] text-xs font-medium text-slate-700 dark:text-slate-200 hover:border-indigo-500/40 cursor-pointer"
                >
                  <Wand2 className="w-3.5 h-3.5 text-emerald-500" />
                  <span>Format</span>
                </button>
                <button
                  type="button"
                  onClick={() => void handleCopyCode()}
                  className="flex items-center gap-1 px-2.5 py-1.5 rounded-xl glass-panel border border-[var(--border-glass)] text-xs font-medium text-slate-700 dark:text-slate-200 hover:border-indigo-500/40 cursor-pointer"
                >
                  <Copy className="w-3.5 h-3.5 text-cyan-500" />
                  <span>Copy</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setCode('');
                    setCurrentResult(null);
                  }}
                  className="flex items-center gap-1 px-2.5 py-1.5 rounded-xl glass-panel border border-[var(--border-glass)] text-xs font-medium text-rose-600 dark:text-rose-400 hover:border-rose-500/40 cursor-pointer"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  <span>Clear Code</span>
                </button>
              </div>
            </div>

            {/* Monaco Editor */}
            <div
              className="border border-[var(--border-glass)] rounded-xl overflow-hidden transition-all"
              style={{ height: `${editorHeight}px` }}
            >
              <Editor
                height="100%"
                language={language}
                theme={monacoTheme}
                value={code}
                onChange={(val) => setCode(val || '')}
                onMount={(editor) => {
                  editorRef.current = editor;
                }}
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

            {/* Optional Input Configuration */}
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-1">
              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Standard Input (stdin) — Optional
                </label>
                <textarea
                  rows={2}
                  value={stdinData}
                  onChange={(e) => setStdinData(e.target.value)}
                  placeholder="Optional stdin lines passed to input()..."
                  className="w-full bg-slate-100/80 dark:bg-slate-900/70 border border-[var(--border-glass)] rounded-xl p-2.5 font-mono text-xs text-slate-900 dark:text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/50"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Execution Arguments (sys.argv) — Optional
                </label>
                <input
                  type="text"
                  value={execArgsText}
                  onChange={(e) => setExecArgsText(e.target.value)}
                  placeholder="e.g. --flag value1"
                  className="w-full bg-slate-100/80 dark:bg-slate-900/70 border border-[var(--border-glass)] rounded-xl px-3 py-2 font-mono text-xs text-slate-900 dark:text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/50"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                  Expected Output — Optional
                </label>
                <input
                  type="text"
                  value={expectedOutput}
                  onChange={(e) => setExpectedOutput(e.target.value)}
                  placeholder="Optional expected stdout for accuracy check..."
                  className="w-full bg-slate-100/80 dark:bg-slate-900/70 border border-[var(--border-glass)] rounded-xl px-3 py-2 font-mono text-xs text-slate-900 dark:text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/50"
                />
              </div>
            </div>

            {/* Action Bar */}
            <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-200/50 dark:border-slate-800">
              <div className="flex items-center gap-2 text-xs">
                <span className="text-slate-600 dark:text-slate-300 font-semibold">AI Analysis Layer:</span>
                <select
                  aria-label="AI Provider"
                  value={provider}
                  onChange={(e) => setProvider(e.target.value)}
                  className="bg-slate-100/80 dark:bg-slate-900/80 border border-[var(--border-glass)] rounded-xl px-3 py-1.5 text-xs font-semibold text-slate-900 dark:text-white cursor-pointer"
                >
                  <option value="" className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">Default Configured Provider</option>
                  <option value="gemini" className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">Google Gemini 3.8 Flash</option>
                  <option value="openai" className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">OpenAI GPT-4o</option>
                  <option value="mock" className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">Offline Deterministic Mock</option>
                </select>
              </div>

              <button
                type="button"
                onClick={() => void handleEvaluate()}
                disabled={evaluating || !code.trim()}
                className="flex items-center gap-2 px-6 py-2.5 rounded-xl bg-gradient-to-r from-emerald-500 via-cyan-500 to-indigo-600 hover:from-emerald-400 hover:to-indigo-500 text-white font-bold text-sm shadow-lg shadow-emerald-500/20 transition-all cursor-pointer disabled:opacity-50 active:scale-95"
              >
                {evaluating ? (
                  <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                ) : (
                  <Play className="w-4 h-4" />
                )}
                <span>{evaluating ? 'Analyzing & Verifying...' : 'Evaluate Code'}</span>
              </button>
            </div>
          </GlassPanel>

          {/* Results Interface */}
          {currentResult && (
            <QuickEvalResults
              evaluation={currentResult}
              onJumpToLine={handleJumpToLine}
              onReEvaluateFix={handleReEvaluateFix}
              reEvaluatingFix={reEvaluatingFix}
            />
          )}
        </>
      ) : (
        /* History View */
        <GlassPanel className="p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-slate-900 dark:text-white">
              Quick Evaluation History ({historyItems.length})
            </h2>
            <span className="text-xs text-slate-600 dark:text-slate-300 font-mono">
              Stored in SQLite / PostgreSQL
            </span>
          </div>

          {loadingHistory ? (
            <div className="py-12 text-center text-sm text-slate-600 dark:text-slate-300">Loading history...</div>
          ) : historyItems.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200/60 dark:border-slate-800 text-xs font-semibold uppercase text-slate-600 dark:text-slate-300 tracking-wider">
                    <th className="py-3 px-3">ID</th>
                    <th className="py-3 px-3">Preview</th>
                    <th className="py-3 px-3">Runtime</th>
                    <th className="py-3 px-3">Findings</th>
                    <th className="py-3 px-3">Score</th>
                    <th className="py-3 px-3">Fix Verified</th>
                    <th className="py-3 px-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200/40 dark:divide-slate-800/60">
                  {historyItems.map((item) => (
                    <tr key={item.id} className="hover:bg-slate-200/30 dark:hover:bg-slate-800/40 transition-colors">
                      <td className="py-3 px-3 font-mono text-xs text-slate-600 dark:text-slate-300">#{item.id}</td>
                      <td className="py-3 px-3 font-mono text-xs text-slate-900 dark:text-white max-w-xs truncate">
                        {item.code_preview || '<script>'}
                      </td>
                      <td className="py-3 px-3">
                        <StatusBadge status={item.runtime_status} size="sm" />
                      </td>
                      <td className="py-3 px-3 text-xs font-mono">
                        <span className="text-rose-600 dark:text-rose-400 font-bold">{item.confirmed_errors_count}E</span>{' / '}
                        <span className="text-amber-600 dark:text-amber-400">{item.warnings_count}W</span>{' / '}
                        <span className="text-purple-600 dark:text-purple-400">{item.potential_issues_count}P</span>
                      </td>
                      <td className="py-3 px-3 font-mono font-bold text-indigo-600 dark:text-indigo-300">
                        {item.total_score ?? '—'}/100
                      </td>
                      <td className="py-3 px-3 text-xs">
                        {item.correction_verified ? (
                          <span className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400 font-semibold">
                            <CheckCircle2 className="w-3.5 h-3.5" />
                            Verified
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-slate-600 dark:text-slate-300">
                            <AlertTriangle className="w-3.5 h-3.5 text-amber-500" />
                            No / N/A
                          </span>
                        )}
                      </td>
                      <td className="py-3 px-3 text-right space-x-2 whitespace-nowrap">
                        <button
                          onClick={() => void handleOpenHistoryItem(item.id)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg glass-panel border border-[var(--border-glass)] text-xs font-semibold text-indigo-600 dark:text-indigo-300 hover:border-indigo-500/40 cursor-pointer"
                        >
                          <Eye className="w-3.5 h-3.5" />
                          <span>Reopen</span>
                        </button>
                        <button
                          onClick={() => void handleDeleteHistoryItem(item.id)}
                          className="p-1.5 rounded-lg text-slate-600 dark:text-slate-300 hover:text-rose-500 hover:bg-rose-500/10 cursor-pointer align-middle"
                          aria-label={`Delete evaluation #${item.id}`}
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="py-12 text-center text-xs text-slate-600 dark:text-slate-300">
              No Quick Evaluations recorded yet. Switch to Evaluation Studio to run your first analysis.
            </div>
          )}
        </GlassPanel>
      )}
    </div>
  );
};
