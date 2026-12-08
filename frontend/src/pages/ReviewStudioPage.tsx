import React, { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import Editor from '@monaco-editor/react';
import {
  CheckSquare,
  Sparkles,
  Save,
  History,
} from 'lucide-react';
import { api } from '../lib/api';
import { Submission, Rubric, HumanReview, AIEvaluation } from '../types';
import { useTheme } from '../context/ThemeContext';
import { GlassPanel } from '../components/common/GlassPanel';
import { GlassCard } from '../components/common/GlassCard';
import { useToast } from '../components/common/Toast';

export const ReviewStudioPage: React.FC = () => {
  const { monacoTheme } = useTheme();
  const { showToast } = useToast();
  const [searchParams] = useSearchParams();
  const subIdParam = searchParams.get('submission_id');

  const [submissions, setSubmissions] = useState<Submission[]>([]);
  const [selectedSubId, setSelectedSubId] = useState<number | null>(
    subIdParam ? parseInt(subIdParam, 10) : null
  );
  const [currentSubmission, setCurrentSubmission] = useState<Submission | null>(null);
  const [rubrics, setRubrics] = useState<Rubric[]>([]);
  const [selectedRubricId, setSelectedRubricId] = useState<number | null>(null);
  const [aiEval, setAiEval] = useState<AIEvaluation | null>(null);

  const [correctness, setCorrectness] = useState(80);
  const [efficiency, setEfficiency] = useState(75);
  const [readability, setReadability] = useState(85);
  const [maintainability, setMaintainability] = useState(80);
  const [security, setSecurity] = useState(90);
  const [failureCategory, setFailureCategory] = useState('');
  const [rationale, setRationale] = useState('');
  const [ambiguityReported, setAmbiguityReported] = useState(false);
  const [existingReview, setExistingReview] = useState<HumanReview | null>(null);
  const [changeReason, setChangeReason] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let active = true;
    api.getRubrics()
      .then((r) => {
        if (!active) return;
        setRubrics(r);
        if (r.length > 0) setSelectedRubricId(r[0].id);
      })
      .catch(() => {});

    api.getSubmissions({ page_size: 50 })
      .then((res) => {
        if (!active) return;
        setSubmissions(res.items);
        setSelectedSubId((prev) => prev ?? (res.items.length > 0 ? res.items[0].id : null));
      })
      .catch((err) => {
        if (active) showToast({ type: 'error', title: 'Load Failed', message: err.message });
      });

    return () => {
      active = false;
    };
  }, [showToast]);

  useEffect(() => {
    if (!selectedSubId) return;
    let active = true;

    api.getSubmission(selectedSubId)
      .then((sub) => {
        if (active) setCurrentSubmission(sub);
      })
      .catch(() => {});

    api.getReviews(selectedSubId)
      .then((res) => {
        if (!active) return;
        if (res.items && res.items.length > 0) {
          const rev = res.items[0];
          setExistingReview(rev);
          if (rev.rubric_id) setSelectedRubricId(rev.rubric_id);
          setCorrectness(rev.correctness_score);
          setEfficiency(rev.efficiency_score);
          setReadability(rev.readability_score);
          setMaintainability(rev.maintainability_score);
          setSecurity(rev.security_score);
          setFailureCategory(rev.failure_category || '');
          setRationale(rev.rationale);
          setAmbiguityReported(rev.ambiguity_reported);
        } else {
          setExistingReview(null);
          setRationale('');
          setFailureCategory('');
          setAmbiguityReported(false);
          setChangeReason('');
        }
      })
      .catch(() => {});

    api.getAIEvaluation(selectedSubId)
      .then((ai) => {
        if (active) setAiEval(ai);
      })
      .catch(() => {
        if (active) setAiEval(null);
      });

    return () => {
      active = false;
    };
  }, [selectedSubId]);

  const activeRubric = useMemo(
    () => rubrics.find((r) => r.id === selectedRubricId) || rubrics[0],
    [rubrics, selectedRubricId]
  );

  const weightedHumanScore = useMemo(() => {
    const w = activeRubric?.criteria_weights || {
      correctness: 0.35,
      efficiency: 0.2,
      readability: 0.2,
      maintainability: 0.15,
      security: 0.1,
    };
    return (
      Math.round(
        (correctness * (w.correctness ?? 0.35) +
          efficiency * (w.efficiency ?? 0.2) +
          readability * (w.readability ?? 0.2) +
          maintainability * (w.maintainability ?? 0.15) +
          security * (w.security ?? 0.1)) *
          10
      ) / 10
    );
  }, [activeRubric, correctness, efficiency, readability, maintainability, security]);

  const handleSaveReview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedSubId || saving) return;

    if (rationale.trim().length < 10) {
      showToast({ type: 'warning', title: 'Rationale Too Short', message: 'Provide at least 10 characters of written rationale.' });
      return;
    }

    if (existingReview && changeReason.trim().length < 5) {
      showToast({ type: 'warning', title: 'Revision Reason Required', message: 'Provide at least 5 characters explaining the revision.' });
      return;
    }

    setSaving(true);
    try {
      if (existingReview) {
        const updated = await api.updateReview(existingReview.id, {
          correctness_score: correctness,
          efficiency_score: efficiency,
          readability_score: readability,
          maintainability_score: maintainability,
          security_score: security,
          failure_category: failureCategory,
          rationale: rationale.trim(),
          ambiguity_reported: ambiguityReported,
          change_reason: changeReason.trim(),
        });
        setExistingReview(updated);
        setChangeReason('');
        showToast({ type: 'success', title: 'Review Updated', message: 'Revision history preserved.' });
      } else {
        const created = await api.createReview({
          submission_id: selectedSubId,
          rubric_id: selectedRubricId || undefined,
          correctness_score: correctness,
          efficiency_score: efficiency,
          readability_score: readability,
          maintainability_score: maintainability,
          security_score: security,
          failure_category: failureCategory || undefined,
          rationale: rationale.trim(),
          ambiguity_reported: ambiguityReported,
        });
        setExistingReview(created);
        showToast({ type: 'success', title: 'Review Saved', message: `Recorded human review for submission #${selectedSubId}.` });
      }
    } catch (err: any) {
      showToast({ type: 'error', title: 'Save Failed', message: err.message });
    } finally {
      setSaving(false);
    }
  };

  const liveCorrectnessDelta = aiEval ? Math.abs(correctness - aiEval.correctness_score) : null;

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8 animate-fade-in">
      <div>
        <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-slate-900 dark:text-white flex items-center gap-2">
          <CheckSquare className="w-7 h-7 text-indigo-500" />
          Annotation & Review Studio
        </h1>
        <p className="text-slate-600 dark:text-slate-400 text-sm mt-1">
          Review candidate code, grade against standardized rubrics, label failure causes, and track human-AI alignment.
        </p>
      </div>

      <GlassPanel className="p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="flex items-center gap-3">
          <span className="text-xs font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider">Review Queue:</span>
          <select
            aria-label="Select submission to review"
            value={selectedSubId || ''}
            onChange={(e) => setSelectedSubId(parseInt(e.target.value, 10))}
            className="bg-slate-100/80 dark:bg-slate-900/80 border border-[var(--border-glass)] rounded-xl px-3 py-1.5 text-sm font-medium text-slate-900 dark:text-white focus:outline-none cursor-pointer"
          >
            {submissions.length === 0 ? (
              <option value="">No submissions in queue</option>
            ) : (
              submissions.map((s) => (
                <option key={s.id} value={s.id} className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">
                  Submission #{s.id} - {s.status} ({s.total_score} pts)
                </option>
              ))
            )}
          </select>
        </div>

        <div className="flex items-center gap-3">
          <span className="text-xs font-mono text-slate-600 dark:text-slate-300">
            Weighted Score: <strong className="text-indigo-600 dark:text-indigo-400">{weightedHumanScore}/100</strong>
          </span>
          {existingReview ? (
            <span className="px-3 py-1 rounded-full text-xs font-semibold bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30">
              Reviewed by Human
            </span>
          ) : (
            <span className="px-3 py-1 rounded-full text-xs font-semibold bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30">
              Pending Review
            </span>
          )}
        </div>
      </GlassPanel>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
        <div className="lg:col-span-6 space-y-6">
          <GlassPanel className="p-5 space-y-3">
            <h3 className="text-sm font-bold text-slate-900 dark:text-white flex items-center justify-between">
              <span>Candidate Solution #{selectedSubId ?? '—'}</span>
              {currentSubmission && (
                <span className="text-xs font-mono text-slate-600 dark:text-slate-300">
                  Pass Rate: {currentSubmission.pass_rate}% ({currentSubmission.tests_passed}/{currentSubmission.tests_total})
                </span>
              )}
            </h3>

            <div className="h-80 border border-[var(--border-glass)] rounded-xl overflow-hidden">
              <Editor
                height="100%"
                language="python"
                theme={monacoTheme}
                value={currentSubmission?.code || '# No submission selected'}
                options={{
                  readOnly: true,
                  minimap: { enabled: false },
                  fontSize: 12,
                  fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
                  lineNumbers: 'on',
                  scrollBeyondLastLine: false,
                }}
              />
            </div>
          </GlassPanel>

          {aiEval && (
            <GlassPanel className="p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-bold text-slate-600 dark:text-slate-300 uppercase tracking-wider flex items-center gap-1.5">
                  <Sparkles className="w-3.5 h-3.5 text-amber-500" />
                  AI Model Assessment ({aiEval.provider.toUpperCase()} {aiEval.model})
                </h4>
                {liveCorrectnessDelta !== null && (
                  <span
                    className={`text-xs font-bold px-2 py-0.5 rounded-full ${
                      liveCorrectnessDelta > 15
                        ? 'bg-rose-500/15 text-rose-700 dark:text-rose-300 border border-rose-500/30'
                        : 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30'
                    }`}
                  >
                    Correctness Delta: {Math.round(liveCorrectnessDelta)} pts
                  </span>
                )}
              </div>

              <p className="text-xs text-slate-700 dark:text-slate-300 leading-relaxed glass-panel p-3 rounded-xl border border-[var(--border-glass)]">
                {aiEval.overall_assessment}
              </p>

              <div className="grid grid-cols-4 gap-2 text-center text-xs">
                <GlassCard className="p-2">
                  <span className="text-[10px] text-slate-600 dark:text-slate-300 block">AI Correct</span>
                  <span className="font-bold text-slate-900 dark:text-white font-mono">{aiEval.correctness_score}</span>
                </GlassCard>
                <GlassCard className="p-2">
                  <span className="text-[10px] text-slate-600 dark:text-slate-300 block">AI Effic.</span>
                  <span className="font-bold text-slate-900 dark:text-white font-mono">{aiEval.efficiency_score}</span>
                </GlassCard>
                <GlassCard className="p-2">
                  <span className="text-[10px] text-slate-600 dark:text-slate-300 block">AI Read.</span>
                  <span className="font-bold text-slate-900 dark:text-white font-mono">{aiEval.readability_score}</span>
                </GlassCard>
                <GlassCard className="p-2">
                  <span className="text-[10px] text-slate-600 dark:text-slate-300 block">AI Sec.</span>
                  <span className="font-bold text-slate-900 dark:text-white font-mono">{aiEval.security_score}</span>
                </GlassCard>
              </div>
            </GlassPanel>
          )}

          {existingReview?.history && existingReview.history.length > 0 && (
            <GlassPanel className="p-5 space-y-3">
              <h4 className="text-xs font-bold text-slate-600 dark:text-slate-300 uppercase tracking-wider flex items-center gap-1.5">
                <History className="w-3.5 h-3.5 text-indigo-500" />
                Revision Audit History ({existingReview.history.length})
              </h4>
              <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                {existingReview.history.map((h) => (
                  <div key={h.id} className="glass-panel p-3 rounded-xl border border-[var(--border-glass)] text-xs space-y-1">
                    <div className="flex items-center justify-between text-slate-600 dark:text-slate-300 font-mono text-[11px]">
                      <span>Revision #{h.id}</span>
                      <span>{new Date(h.created_at).toLocaleString()}</span>
                    </div>
                    <p className="text-slate-800 dark:text-slate-200 font-medium">{h.change_reason}</p>
                    <p className="text-slate-600 dark:text-slate-300 font-mono text-[11px]">
                      Correctness: {h.previous_state?.correctness_score} {'->'} {h.new_state?.correctness_score} | Efficiency: {h.previous_state?.efficiency_score} {'->'} {h.new_state?.efficiency_score}
                    </p>
                  </div>
                ))}
              </div>
            </GlassPanel>
          )}
        </div>

        <GlassPanel elevated className="lg:col-span-6 p-6 space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200/50 dark:border-slate-800 pb-4">
            <h3 className="text-base font-bold text-slate-900 dark:text-white">Review Rubric Scoring</h3>
            {rubrics.length > 0 && (
              <select
                aria-label="Select evaluation rubric"
                value={selectedRubricId || ''}
                onChange={(e) => setSelectedRubricId(parseInt(e.target.value, 10))}
                className="text-xs font-mono text-indigo-700 dark:text-indigo-300 bg-indigo-500/10 px-2.5 py-1 rounded-full border border-indigo-500/30 cursor-pointer"
              >
                {rubrics.map((r) => (
                  <option key={r.id} value={r.id} className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">
                    {r.name} (v{r.version})
                  </option>
                ))}
              </select>
            )}
          </div>

          <form onSubmit={handleSaveReview} className="space-y-5 text-sm">
            <div className="space-y-4">
              <div>
                <div className="flex items-center justify-between text-xs font-medium mb-1">
                  <span className="text-slate-700 dark:text-slate-300">Functional Correctness (35% weight)</span>
                  <span className="font-mono text-indigo-600 dark:text-indigo-400 font-bold">{correctness}/100</span>
                </div>
                <input
                  type="range"
                  aria-label="Functional correctness score"
                  min="0"
                  max="100"
                  value={correctness}
                  onChange={(e) => setCorrectness(parseInt(e.target.value, 10))}
                  className="w-full h-2 bg-slate-200 dark:bg-slate-800 rounded-lg appearance-none cursor-pointer accent-indigo-600"
                />
              </div>

              <div>
                <div className="flex items-center justify-between text-xs font-medium mb-1">
                  <span className="text-slate-700 dark:text-slate-300">Time & Space Efficiency (20% weight)</span>
                  <span className="font-mono text-cyan-600 dark:text-cyan-400 font-bold">{efficiency}/100</span>
                </div>
                <input
                  type="range"
                  aria-label="Time and space efficiency score"
                  min="0"
                  max="100"
                  value={efficiency}
                  onChange={(e) => setEfficiency(parseInt(e.target.value, 10))}
                  className="w-full h-2 bg-slate-200 dark:bg-slate-800 rounded-lg appearance-none cursor-pointer accent-cyan-600"
                />
              </div>

              <div>
                <div className="flex items-center justify-between text-xs font-medium mb-1">
                  <span className="text-slate-700 dark:text-slate-300">Code Readability & Style (20% weight)</span>
                  <span className="font-mono text-emerald-600 dark:text-emerald-400 font-bold">{readability}/100</span>
                </div>
                <input
                  type="range"
                  aria-label="Code readability score"
                  min="0"
                  max="100"
                  value={readability}
                  onChange={(e) => setReadability(parseInt(e.target.value, 10))}
                  className="w-full h-2 bg-slate-200 dark:bg-slate-800 rounded-lg appearance-none cursor-pointer accent-emerald-600"
                />
              </div>

              <div>
                <div className="flex items-center justify-between text-xs font-medium mb-1">
                  <span className="text-slate-700 dark:text-slate-300">Maintainability & Modularity (15% weight)</span>
                  <span className="font-mono text-amber-600 dark:text-amber-400 font-bold">{maintainability}/100</span>
                </div>
                <input
                  type="range"
                  aria-label="Maintainability score"
                  min="0"
                  max="100"
                  value={maintainability}
                  onChange={(e) => setMaintainability(parseInt(e.target.value, 10))}
                  className="w-full h-2 bg-slate-200 dark:bg-slate-800 rounded-lg appearance-none cursor-pointer accent-amber-600"
                />
              </div>

              <div>
                <div className="flex items-center justify-between text-xs font-medium mb-1">
                  <span className="text-slate-700 dark:text-slate-300">Security Safeguards (10% weight)</span>
                  <span className="font-mono text-purple-600 dark:text-purple-400 font-bold">{security}/100</span>
                </div>
                <input
                  type="range"
                  aria-label="Security safeguards score"
                  min="0"
                  max="100"
                  value={security}
                  onChange={(e) => setSecurity(parseInt(e.target.value, 10))}
                  className="w-full h-2 bg-slate-200 dark:bg-slate-800 rounded-lg appearance-none cursor-pointer accent-purple-600"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wider mb-1.5">
                Failure Category Label
              </label>
              <select
                aria-label="Failure category"
                value={failureCategory}
                onChange={(e) => setFailureCategory(e.target.value)}
                className="w-full bg-slate-100/80 dark:bg-slate-900/80 border border-[var(--border-glass)] rounded-xl px-3 py-2 text-xs text-slate-900 dark:text-white focus:outline-none cursor-pointer"
              >
                <option value="" className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">None / Clean Solution</option>
                <option value="Off-by-one" className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">Off-by-one Error</option>
                <option value="Boundary Condition Missed" className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">Boundary Condition Missed</option>
                <option value="Time Limit Exceeded" className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">Time Limit Exceeded (Inefficient Complexity)</option>
                <option value="Memory Limit Exceeded" className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">Memory Limit Exceeded</option>
                <option value="Null / None Pointer Error" className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">Null / None Pointer Exception</option>
                <option value="Incorrect Problem Interpretation" className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">Incorrect Problem Interpretation</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wider mb-1.5">
                Human-Authored Rationale (Minimum 10 characters)
              </label>
              <textarea
                required
                minLength={10}
                rows={3}
                value={rationale}
                onChange={(e) => setRationale(e.target.value)}
                placeholder="Explain the technical evidence behind your evaluation..."
                className="w-full bg-slate-100/70 dark:bg-slate-900/60 border border-[var(--border-glass)] rounded-xl p-3 text-xs text-slate-900 dark:text-white placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-500/50"
              />
            </div>

            <div className="flex items-center gap-2">
              <input
                type="checkbox"
                id="ambiguity"
                checked={ambiguityReported}
                onChange={(e) => setAmbiguityReported(e.target.checked)}
                className="rounded text-indigo-600 focus:ring-0 cursor-pointer"
              />
              <label htmlFor="ambiguity" className="text-xs text-slate-700 dark:text-slate-300 cursor-pointer">
                Flag problem or test suite as ambiguous / underspecified
              </label>
            </div>

            {existingReview && (
              <div className="p-3 bg-amber-500/10 border border-amber-500/30 rounded-xl space-y-1.5">
                <label className="block text-xs font-bold text-amber-700 dark:text-amber-300">
                  Revision Reason (Required for Audit Trail, min 5 characters)
                </label>
                <input
                  type="text"
                  minLength={5}
                  value={changeReason}
                  onChange={(e) => setChangeReason(e.target.value)}
                  placeholder="e.g. Adjusted efficiency score after inspecting memory allocations..."
                  className="w-full bg-slate-100/80 dark:bg-slate-900/80 border border-[var(--border-glass)] rounded-lg px-3 py-1.5 text-xs text-slate-900 dark:text-white"
                />
              </div>
            )}

            <button
              type="submit"
              disabled={saving || !selectedSubId}
              className="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-semibold text-xs shadow-lg shadow-indigo-600/20 transition-all cursor-pointer disabled:opacity-50 active:scale-95"
            >
              <Save className="w-4 h-4" />
              <span>{existingReview ? 'Update Human Review with Revision History' : 'Save Completed Review'}</span>
            </button>
          </form>
        </GlassPanel>
      </div>
    </div>
  );
};
