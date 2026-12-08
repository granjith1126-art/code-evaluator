import React, { useCallback, useEffect, useState } from 'react';
import {
  Cpu,
  ShieldCheck,
  ShieldAlert,
  Database,
  CheckCircle2,
  XCircle,
  RefreshCw,
  Lock,
  Server,
} from 'lucide-react';
import { api } from '../lib/api';
import { SystemConfigStatus } from '../types';
import { GlassPanel } from '../components/common/GlassPanel';
import { GlassCard } from '../components/common/GlassCard';
import { useToast } from '../components/common/Toast';

export const SystemStatusPage: React.FC = () => {
  const { showToast } = useToast();
  const [config, setConfig] = useState<SystemConfigStatus | null>(null);
  const [health, setHealth] = useState<{ status: string; uptime_seconds: number } | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchStatus = useCallback(async (showSpinner = true) => {
    if (showSpinner) setLoading(true);
    try {
      const [cfg, hlth] = await Promise.all([api.getConfigStatus(), api.getHealth()]);
      setConfig(cfg);
      setHealth(hlth);
    } catch (err: any) {
      showToast({ type: 'error', title: 'Telemetry Error', message: err.message });
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    let active = true;
    Promise.all([api.getConfigStatus(), api.getHealth()])
      .then(([cfg, hlth]) => {
        if (!active) return;
        setConfig(cfg);
        setHealth(hlth);
      })
      .catch((err) => {
        if (active) showToast({ type: 'error', title: 'Telemetry Error', message: err.message });
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [showToast]);

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8 animate-fade-in">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-slate-900 dark:text-white flex items-center gap-2">
            <Cpu className="w-7 h-7 text-indigo-500" />
            Infrastructure & AI Provider Diagnostics
          </h1>
          <p className="text-slate-600 dark:text-slate-400 text-sm mt-1">
            Real-time status of backend microservices, execution isolation level, and connected AI providers.
          </p>
        </div>

        <button
          onClick={() => void fetchStatus()}
          className="flex items-center gap-2 px-3.5 py-2 rounded-xl glass-panel hover:border-indigo-500/40 text-slate-700 dark:text-slate-300 text-xs font-semibold transition-all self-start sm:self-auto cursor-pointer"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          <span>Refresh Telemetry</span>
        </button>
      </div>

      {config?.sandbox_warning && (
        <GlassPanel className="p-4 border-amber-500/40 bg-amber-500/10 flex items-start gap-3 text-xs">
          <ShieldAlert className="w-5 h-5 text-amber-500 shrink-0 mt-0.5" />
          <div className="space-y-1">
            <p className="font-bold text-amber-800 dark:text-amber-300">
              Sandbox Security Notice ({config.isolation_level})
            </p>
            <p className="text-amber-700 dark:text-amber-200 leading-relaxed">
              {config.sandbox_warning}
            </p>
          </div>
        </GlassPanel>
      )}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <GlassCard className="p-5 space-y-2">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wider">
            <span>Core API Backend</span>
            <Server className="w-4 h-4 text-emerald-500" />
          </div>
          <div className="flex items-center gap-2">
            <span className="w-3 h-3 rounded-full bg-emerald-500 animate-pulse" />
            <span className="text-xl font-bold font-mono text-slate-900 dark:text-white capitalize">
              {health?.status || 'Online'}
            </span>
          </div>
          <p className="text-xs text-slate-600 dark:text-slate-300 font-mono">Uptime: {health?.uptime_seconds || 0} seconds</p>
        </GlassCard>

        <GlassCard className="p-5 space-y-2">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wider">
            <span>Execution Sandbox</span>
            {config?.docker_available ? (
              <ShieldCheck className="w-4 h-4 text-indigo-500" />
            ) : (
              <ShieldAlert className="w-4 h-4 text-amber-500" />
            )}
          </div>
          <div className="flex items-center gap-2">
            <span className={`w-3 h-3 rounded-full ${config?.docker_available ? 'bg-indigo-500' : 'bg-amber-500'}`} />
            <span className="text-xl font-bold font-mono text-slate-900 dark:text-white uppercase">
              {config?.sandbox_mode || 'Auto'}
            </span>
          </div>
          <p className="text-xs text-slate-600 dark:text-slate-300 font-mono">
            Isolation: {config?.isolation_level || 'Checking...'}
          </p>
        </GlassCard>

        <GlassCard className="p-5 space-y-2">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-600 dark:text-slate-300 uppercase tracking-wider">
            <span>Database Storage</span>
            <Database className="w-4 h-4 text-cyan-500" />
          </div>
          <div className="flex items-center gap-2">
            <span className="w-3 h-3 rounded-full bg-cyan-500" />
            <span className="text-xl font-bold font-mono text-slate-900 dark:text-white uppercase">
              {config?.database_type || 'SQLite'}
            </span>
          </div>
          <p className="text-xs text-slate-600 dark:text-slate-300 font-mono">Environment: {config?.app_env || 'Development'}</p>
        </GlassCard>
      </div>

      <GlassPanel className="p-6 space-y-4">
        <div className="flex items-center justify-between border-b border-slate-200/50 dark:border-slate-800 pb-4">
          <div>
            <h3 className="text-base font-bold text-slate-900 dark:text-white">Configured AI Model Providers</h3>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Loaded from environment variables only (API keys strictly masked)
            </p>
          </div>
          <Lock className="w-4 h-4 text-slate-600 dark:text-slate-300" />
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {config?.providers.map((p) => (
            <GlassCard key={p.provider} className={`p-4 flex flex-col justify-between space-y-3 ${p.active ? 'border-indigo-500/30' : 'opacity-60'}`}>
              <div>
                <div className="flex items-center justify-between mb-2">
                  <span className="font-bold text-slate-900 dark:text-white uppercase text-sm font-mono">{p.provider}</span>
                  {p.default && (
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-indigo-500/15 text-indigo-700 dark:text-indigo-300 border border-indigo-500/30">
                      DEFAULT
                    </span>
                  )}
                </div>

                <div className="text-xs font-mono text-slate-500 dark:text-slate-400">
                  Model: <span className="text-slate-900 dark:text-slate-200 font-semibold">{p.model}</span>
                </div>
              </div>

              <div className="pt-3 border-t border-slate-200/50 dark:border-slate-800/60 flex items-center justify-between text-xs">
                <span className="flex items-center gap-1.5 font-medium">
                  {p.active ? (
                    <>
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500" />
                      <span className="text-emerald-600 dark:text-emerald-400 font-mono">{p.status_message}</span>
                    </>
                  ) : (
                    <>
                      <XCircle className="w-3.5 h-3.5 text-amber-500" />
                      <span className="text-amber-600 dark:text-amber-400 font-mono">{p.status_message}</span>
                    </>
                  )}
                </span>
              </div>
            </GlassCard>
          ))}
        </div>
      </GlassPanel>

      <GlassPanel className="p-6 space-y-4">
        <h3 className="text-base font-bold text-slate-900 dark:text-white flex items-center gap-2">
          <ShieldCheck className="w-5 h-5 text-indigo-500" />
          Execution Security & Isolation Boundaries
        </h3>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
          <GlassCard className="p-4 space-y-2">
            <span className="font-bold text-slate-900 dark:text-white text-sm">Docker Isolation Boundary (Required for Production)</span>
            <ul className="list-disc list-inside text-slate-600 dark:text-slate-300 space-y-1">
              <li>Disabled container network (`--network none`)</li>
              <li>Dropped all Linux capabilities (`--cap-drop ALL`)</li>
              <li>Read-only root filesystem with `no-new-privileges`</li>
              <li>Unprivileged non-root UID 10001 (`sandboxuser`)</li>
              <li>Hard memory (128MB), swap, CPU, and PID (64) limits</li>
            </ul>
          </GlassCard>

          <GlassCard className="p-4 space-y-2 border-amber-500/30">
            <span className="font-bold text-slate-900 dark:text-white text-sm">Subprocess Fallback (Development Only — Reduced Isolation)</span>
            <ul className="list-disc list-inside text-slate-600 dark:text-slate-300 space-y-1">
              <li>Strips host env vars (protects API keys &amp; DB URLs in env)</li>
              <li>Clean temporary working directory with automatic cleanup</li>
              <li>Active `psutil` RSS memory cap &amp; wall-clock timeout tree kill</li>
              <li>Output size truncation at 64KB + isolated `--result-file` channel</li>
              <li className="text-amber-700 dark:text-amber-300 font-semibold">
                Does NOT isolate host filesystem reads or network syscalls (not equivalent to Docker)
              </li>
            </ul>
          </GlassCard>
        </div>
      </GlassPanel>
    </div>
  );
};
