import React, { createContext, useContext, useEffect, useState } from 'react';

type ThemePreference = 'dark' | 'light' | 'system';
type ResolvedTheme = 'dark' | 'light';
type MotionPreference = 'full' | 'reduced';

interface ThemeContextType {
  theme: ResolvedTheme;
  themePreference: ThemePreference;
  setThemePreference: (pref: ThemePreference) => void;
  motionPreference: MotionPreference;
  setMotionPreference: (pref: MotionPreference) => void;
  monacoTheme: 'vs-dark' | 'vs';
}

const ThemeContext = createContext<ThemeContextType | undefined>(undefined);

function resolveActiveTheme(pref: ThemePreference): ResolvedTheme {
  if (pref === 'system' && typeof window !== 'undefined') {
    return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }
  return pref === 'light' ? 'light' : 'dark';
}

export const ThemeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [themePreference, setThemePreferenceState] = useState<ThemePreference>(() => {
    return (localStorage.getItem('ce_theme') as ThemePreference) || 'dark';
  });

  const [motionPreference, setMotionPreferenceState] = useState<MotionPreference>(() => {
    const stored = localStorage.getItem('ce_motion') as MotionPreference | null;
    if (stored === 'full' || stored === 'reduced') return stored;
    if (typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      return 'reduced';
    }
    return 'full';
  });

  const [resolvedTheme, setResolvedTheme] = useState<ResolvedTheme>(() =>
    resolveActiveTheme((localStorage.getItem('ce_theme') as ThemePreference) || 'dark')
  );

  useEffect(() => {
    const applyTheme = () => {
      const active = resolveActiveTheme(themePreference);
      setResolvedTheme(active);
      const root = document.documentElement;
      if (active === 'dark') {
        root.classList.add('dark');
        root.classList.remove('light');
      } else {
        root.classList.remove('dark');
        root.classList.add('light');
      }
    };

    applyTheme();

    if (themePreference === 'system') {
      const mediaQuery = window.matchMedia('(prefers-color-scheme: dark)');
      const handler = () => applyTheme();
      mediaQuery.addEventListener('change', handler);
      return () => mediaQuery.removeEventListener('change', handler);
    }
  }, [themePreference]);

  useEffect(() => {
    const root = document.documentElement;
    if (motionPreference === 'reduced') {
      root.classList.add('reduced-motion');
    } else {
      root.classList.remove('reduced-motion');
    }
  }, [motionPreference]);

  const setThemePreference = (pref: ThemePreference) => {
    setThemePreferenceState(pref);
    localStorage.setItem('ce_theme', pref);
  };

  const setMotionPreference = (pref: MotionPreference) => {
    setMotionPreferenceState(pref);
    localStorage.setItem('ce_motion', pref);
  };

  const monacoTheme: 'vs-dark' | 'vs' = resolvedTheme === 'dark' ? 'vs-dark' : 'vs';

  return (
    <ThemeContext.Provider
      value={{
        theme: resolvedTheme,
        themePreference,
        setThemePreference,
        motionPreference,
        setMotionPreference,
        monacoTheme,
      }}
    >
      {children}
    </ThemeContext.Provider>
  );
};

// eslint-disable-next-line react-refresh/only-export-components
export const useTheme = (): ThemeContextType => {
  const context = useContext(ThemeContext);
  if (!context) {
    throw new Error('useTheme must be used within a ThemeProvider');
  }
  return context;
};
