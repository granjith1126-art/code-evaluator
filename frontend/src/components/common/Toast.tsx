import React, { createContext, useCallback, useContext, useState } from 'react';
import { CheckCircle2, AlertCircle, Info, X } from 'lucide-react';

export interface ToastMessage {
  id: string;
  type: 'success' | 'error' | 'info' | 'warning';
  title?: string;
  message: string;
}

interface ToastProps {
  toast: ToastMessage;
  onClose: (id: string) => void;
}

export const Toast: React.FC<ToastProps> = ({ toast, onClose }) => {
  const configs = {
    success: {
      border: 'border-emerald-500/40',
      icon: CheckCircle2,
      iconColor: 'text-emerald-500',
      glow: 'shadow-emerald-500/10',
    },
    error: {
      border: 'border-rose-500/40',
      icon: AlertCircle,
      iconColor: 'text-rose-500',
      glow: 'shadow-rose-500/10',
    },
    warning: {
      border: 'border-amber-500/40',
      icon: AlertCircle,
      iconColor: 'text-amber-500',
      glow: 'shadow-amber-500/10',
    },
    info: {
      border: 'border-indigo-500/40',
      icon: Info,
      iconColor: 'text-indigo-500',
      glow: 'shadow-indigo-500/10',
    },
  }[toast.type];

  const Icon = configs.icon;

  return (
    <div
      role="status"
      className={`glass-panel-elevated flex items-start gap-3 p-4 rounded-xl border ${configs.border} ${configs.glow} shadow-lg animate-slide-up max-w-sm w-full pointer-events-auto`}
    >
      <Icon className={`w-5 h-5 flex-shrink-0 mt-0.5 ${configs.iconColor}`} />
      <div className="flex-1 text-sm">
        {toast.title && (
          <h4 className="font-semibold text-slate-900 dark:text-slate-100 mb-0.5">
            {toast.title}
          </h4>
        )}
        <p className="text-slate-600 dark:text-slate-300 text-xs">{toast.message}</p>
      </div>
      <button
        onClick={() => onClose(toast.id)}
        className="text-slate-600 dark:text-slate-300 hover:text-slate-600 dark:hover:text-slate-200 transition-colors p-1 cursor-pointer"
        aria-label="Dismiss notification"
      >
        <X className="w-4 h-4" />
      </button>
    </div>
  );
};

interface ToastContextType {
  showToast: (toast: Omit<ToastMessage, 'id'>) => void;
}

const ToastContext = createContext<ToastContextType | undefined>(undefined);

export const ToastProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  const removeToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const showToast = useCallback((toast: Omit<ToastMessage, 'id'>) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    setToasts((prev) => [...prev, { ...toast, id }]);
    setTimeout(() => removeToast(id), 4500);
  }, [removeToast]);

  return (
    <ToastContext.Provider value={{ showToast }}>
      {children}
      <div
        aria-live="polite"
        className="fixed bottom-4 right-4 z-[60] flex flex-col gap-2 pointer-events-none max-w-sm w-full px-4 sm:px-0"
      >
        {toasts.map((t) => (
          <Toast key={t.id} toast={t} onClose={removeToast} />
        ))}
      </div>
    </ToastContext.Provider>
  );
};

// eslint-disable-next-line react-refresh/only-export-components
export const useToast = (): ToastContextType => {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error('useToast must be used within ToastProvider');
  }
  return ctx;
};
