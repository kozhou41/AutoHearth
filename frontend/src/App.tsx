import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { flushSync } from 'react-dom';
import {
  App as AntdApp,
  Button,
  ConfigProvider,
  Segmented,
  Space,
  Spin,
  Tag,
  Tooltip,
  theme as antdTheme,
} from 'antd';
import zhCN from 'antd/locale/zh_CN';
import dayjs from 'dayjs';
import 'dayjs/locale/zh-cn';
import {
  Brain,
  CalendarCheck,
  Compass,
  Desktop,
  GithubLogo,
  HandPointing,
  Info,
  Moon,
  Prohibit,
  ShieldWarning,
  Star,
  Sun,
} from '@phosphor-icons/react';
import { api, detectHostPlatform, forceStopAutomation } from './api';
import { matchView } from './matchView';
import { useLogTail } from './useLogTail';
import type {
  HearthPilotEndpointInfo,
  StatusSnapshot,
  ThemeMode,
} from './types';
import { RunCockpit } from './components/RunCockpit';
import { ModelTrainingPanel, type TrainingSubTab } from './components/ModelTrainingPanel';
import { SurrenderPanel } from './components/SurrenderPanel';
import { HumanizationPanel } from './components/HumanizationPanel';
import { ScheduleSystemPanel } from './components/ScheduleSystemPanel';
import { AboutPanel, GITHUB_REPO_URL } from './components/AboutPanel';
import { InitializationPage } from './components/InitializationPage';

dayjs.locale('zh-cn');

type NavTab = 'cockpit' | 'training' | 'surrender' | 'human' | 'system' | 'about';

const THEME_STORAGE_KEY = 'hs_mac_pilot_theme_mode';
const THEME_COOLDOWN_MS = 1000;

function isDarkMode(mode: ThemeMode) {
  if (mode !== 'system') return mode === 'dark';
  return typeof window === 'undefined' || !window.matchMedia || window.matchMedia('(prefers-color-scheme: dark)').matches;
}

function InnerShell({
  themeMode,
  setThemeMode,
  resolvedDark,
  onSyncServerTheme,
}: {
  themeMode: ThemeMode;
  setThemeMode: (m: ThemeMode, fromMenu?: boolean) => void;
  resolvedDark: boolean;
  onSyncServerTheme: (m: ThemeMode | null | undefined) => void;
}) {
  const { message } = AntdApp.useApp();
  const trainingLaunch = window.location.hash.includes('training=1');
  const [activeTab, setActiveTab] = useState<NavTab>(trainingLaunch ? 'training' : 'cockpit');
  const [trainingSubTab, setTrainingSubTab] = useState<TrainingSubTab>('train');
  const [status, setStatus] = useState<StatusSnapshot | null>(null);
  const [pilotInfo, setPilotInfo] = useState<HearthPilotEndpointInfo | null>(null);
  const [connected, setConnected] = useState<boolean>(true);
  const [showInitPage, setShowInitPage] = useState<boolean>(() => {
    if (typeof window === 'undefined') return false;
    return window.location.hash.includes('setup=1') || window.location.hash.includes('init=1');
  });
  const followingMatch = Boolean(status?.running || status?.advising || status?.phase === 'waiting');
  const { lines: logs, clear: clearLogs } = useLogTail(
    api.getLogs, followingMatch || (activeTab === 'cockpit' && !showInitPage), followingMatch ? 500 : 1000, 700,
  );
  const statusRequest = useRef(0);
  const serverThemeSyncedRef = useRef<boolean>(false);
  const startupGateCheckedRef = useRef<boolean>(false);

  const isElectron = useMemo(() => {
    if (typeof window === 'undefined') return false;
    return Boolean(window.hsDesktop?.isElectron || navigator.userAgent.includes('Electron'));
  }, []);

  const hostPlatform = useMemo(() => detectHostPlatform(), []);
  const stopShortcutLabel = useMemo(
    () => status?.hotkey_label || 'Ctrl+Q',
    [status?.hotkey_label]
  );
  const themeShortcutLabel = 'Ctrl+Shift+L';
  const topbarPlatformClass = !isElectron
    ? ''
    : hostPlatform === 'win32'
      ? 'is-electron-win'
      : 'is-electron-mac';

  const fetchStatus = useCallback(async () => {
    const request = ++statusRequest.current;
    try {
      const snap = await api.getStatus();
      if (request !== statusRequest.current) return;
      setStatus(snap);
      setConnected(true);
      if (!serverThemeSyncedRef.current) {
        serverThemeSyncedRef.current = true;
        onSyncServerTheme(snap.theme_mode);
      }
    } catch {
      if (request === statusRequest.current) setConnected(false);
    }
  }, [onSyncServerTheme]);

  const fetchPilot = useCallback(async () => {
    try {
      const info = await api.getHearthPilot();
      setPilotInfo(info);
    } catch {
      // optional on startup
    }
  }, []);

  useEffect(() => {
    void fetchStatus();
    void fetchPilot();

    const timer = window.setInterval(() => {
      void fetchStatus();
    }, 1000);

    return () => window.clearInterval(timer);
  }, [fetchStatus, fetchPilot]);

  const handleEmergencyCancel = useCallback(async () => {
    try {
      const res = await forceStopAutomation({
        includeCancel: true,
        onEscalate: () => {
          message.warning('检测到引擎卡死，正在强制终止并重启后台服务…');
        },
      });
      if (res.ok) {
        message.warning(res.message || '已触发全局急停，所有挂机与队列任务已中止');
        await fetchStatus();
      } else {
        message.error(res.error || '急停请求失败');
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : '急停异常');
    }
  }, [fetchStatus, message]);

  useEffect(() => {
    const onMenuCancel = () => {
      void handleEmergencyCancel();
    };
    const onOpenSetup = () => {
      setShowInitPage(true);
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (isElectron) return;
      if (e.ctrlKey && !e.metaKey && !e.altKey) {
        const key = e.key.toLowerCase();
        if (!e.shiftKey && key === 'q') {
          e.preventDefault();
          void handleEmergencyCancel();
        } else if (e.shiftKey && key === 'l') {
          e.preventDefault();
          window.dispatchEvent(new Event('hs-toggle-theme'));
        }
      }
    };
    window.addEventListener('hs-emergency-cancel', onMenuCancel);
    window.addEventListener('hs-open-setup', onOpenSetup);
    window.addEventListener('keydown', onKeyDown);
    return () => {
      window.removeEventListener('hs-emergency-cancel', onMenuCancel);
      window.removeEventListener('hs-open-setup', onOpenSetup);
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [handleEmergencyCancel, isElectron]);

  // Startup initialization check: inspect OS permissions (Accessibility & Screen Recording)
  // AND runtime dependencies once on initial mount.
  useEffect(() => {
    if (startupGateCheckedRef.current || showInitPage || trainingLaunch) return;
    let cancelled = false;
    const isMac = hostPlatform === 'darwin';
    (async () => {
      let depsOk = false;
      let permsOk = !isMac;

      if (isMac && window.hsDesktop?.checkMacPermissions) {
        try {
          const p = await window.hsDesktop.checkMacPermissions();
          permsOk = Boolean(p.accessibility && p.screen);
        } catch {
          permsOk = false;
        }
      }

      try {
        const st = await api.getEnvStatus();
        depsOk = Boolean(st.ready);
        if (isMac && !window.hsDesktop?.checkMacPermissions) {
          permsOk =
            !st.permissions ||
            (Boolean(st.permissions.accessibility) && Boolean(st.permissions.screen));
        }
      } catch {
        if (window.hsDesktop?.probeEnv) {
          try {
            const ipcSt = await window.hsDesktop.probeEnv();
            depsOk = Boolean(ipcSt?.ready);
          } catch {
            depsOk = false;
          }
        }
      }

      if (!cancelled) {
        startupGateCheckedRef.current = true;
        if (!depsOk || !permsOk) setShowInitPage(true);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [hostPlatform, showInitPage, trainingLaunch]);

  const finishSetup = useCallback((trainingOnly: boolean) => {
    startupGateCheckedRef.current = true;
    if (trainingOnly) setActiveTab('training');
    setShowInitPage(false);
    void fetchStatus();
    void fetchPilot();
  }, [fetchStatus, fetchPilot]);

  useEffect(() => {
    const onNavigateTab = (e: Event) => {
      const target = (e as CustomEvent<string>).detail;
      if (
        target === 'cockpit' ||
        target === 'training' ||
        target === 'surrender' ||
        target === 'human' ||
        target === 'system' ||
        target === 'about'
      ) {
        setShowInitPage(false);
        setActiveTab(target);
      }
    };
    window.addEventListener('hs-navigate-tab', onNavigateTab);
    return () => window.removeEventListener('hs-navigate-tab', onNavigateTab);
  }, []);

  const isRunning = Boolean(status?.running || status?.starting);
  const view = useMemo(() => matchView(status, logs), [status, logs]);
  useEffect(() => {
    const visible = connected && !showInitPage && view?.window;
    window.hsDesktop?.updateOverlay?.(visible && view ? { ...view, dark: resolvedDark } : null);
  }, [connected, showInitPage, view, resolvedDark]);

  return (
    <div
      style={{
        height: '100dvh',
        display: 'flex',
        flexDirection: 'column',
        overflow: 'hidden',
      }}
    >
      {/* Native Cross-Platform Topbar (macOS hiddenInset traffic lights / Windows 11 titleBarOverlay) */}
      <header className={`hs-topbar ${topbarPlatformClass}`}>
        {/* Brand + Status Pill */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 11 }}>
          <img
            src="./logo.png"
            alt="炉石星舵 HearthStoneHelm"
            style={{
              width: 34,
              height: 34,
              borderRadius: 9,
              objectFit: 'cover',
              boxShadow: resolvedDark
                ? '0 4px 14px -2px rgba(15, 23, 42, 0.75), 0 0 0 1px rgba(245, 214, 150, 0.26)'
                : '0 4px 12px -2px rgba(15, 23, 42, 0.25), 0 0 0 1px rgba(15, 23, 42, 0.12)',
            }}
          />
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <span style={{ fontWeight: 800, fontSize: 15.5, letterSpacing: '-0.01em' }}>
                炉石星舵
              </span>
              <span
                style={{
                  fontWeight: 600,
                  fontSize: 12,
                  letterSpacing: '0.02em',
                  opacity: resolvedDark ? 0.58 : 0.52,
                }}
              >
                HearthStoneHelm
              </span>
              <Tag
                bordered={false}
                color={
                  showInitPage
                    ? 'processing'
                    : !connected
                      ? 'error'
                      : isRunning || status?.advising
                        ? 'success'
                        : status?.phase === 'waiting'
                          ? 'processing'
                          : 'default'
                }
                style={{
                  margin: 0,
                  borderRadius: 999,
                  fontSize: 11.5,
                  fontWeight: 600,
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 6,
                }}
              >
                <span
                  className={`hs-status-dot ${isRunning ? 'pulsing' : ''}`}
                  style={{
                    backgroundColor: showInitPage
                      ? '#3b82f6'
                      : !connected
                        ? '#ef4444'
                        : isRunning || status?.advising
                          ? '#10b981'
                          : status?.phase === 'waiting'
                            ? '#3b82f6'
                            : '#94a3b8',
                  }}
                />
                {showInitPage
                  ? '新手引导'
                  : !connected
                    ? '连接后端中…'
                    : status?.advising
                      ? '只读推荐'
                    : isRunning
                      ? `运行中 · ${status?.state_label || '对战'}`
                      : status?.phase === 'waiting'
                        ? '定时待命'
                        : '就绪待机'}
              </Tag>
            </div>
          </div>
        </div>

        {/* Center Pill (only shown during dedicated InitializationPage; primary nav lives in left sidebar) */}
        {showInitPage && (
          <Tag bordered={false} color="processing" style={{ margin: 0, borderRadius: 999, paddingInline: 12 }}>
            新手引导 · 授权与环境配置
          </Tag>
        )}

        {/* Right: Light / Dark / System Theme Switcher + Global Emergency Stop */}
        <Space size={10} className="hs-no-drag">

          {/* Keep the theme indicator at its final position in the view transition snapshot. */}
          <ConfigProvider theme={{ token: { motion: false } }}>
            <Segmented
              size="small"
              className="hs-theme-picker"
              value={themeMode}
              onChange={(v) => setThemeMode(v as ThemeMode)}
              options={[
                {
                  value: 'light',
                  label: (
                    <Tooltip title={`亮色模式（切换 ${themeShortcutLabel}）`}>
                      <span style={{ display: 'inline-flex', alignItems: 'center', padding: '2px 3px' }}>
                        <Sun data-mode="light" size={15} weight={themeMode === 'light' ? 'fill' : 'regular'} />
                      </span>
                    </Tooltip>
                  ),
                },
                {
                  value: 'dark',
                  label: (
                    <Tooltip title={`暗色模式（切换 ${themeShortcutLabel}）`}>
                      <span style={{ display: 'inline-flex', alignItems: 'center', padding: '2px 3px' }}>
                        <Moon data-mode="dark" size={15} weight={themeMode === 'dark' ? 'fill' : 'regular'} />
                      </span>
                    </Tooltip>
                  ),
                },
                {
                  value: 'system',
                  label: (
                    <Tooltip title="跟随系统外观">
                      <span style={{ display: 'inline-flex', alignItems: 'center', padding: '2px 3px' }}>
                        <Desktop data-mode="system" size={15} weight={themeMode === 'system' ? 'fill' : 'regular'} />
                      </span>
                    </Tooltip>
                  ),
                },
              ]}
            />
          </ConfigProvider>

          <Tooltip title={`立即中止一切鼠标动作、挂机线程与定时任务（快捷键 ${stopShortcutLabel}）`}>
            <Button
              danger
              size="small"
              icon={<Prohibit size={14} weight="bold" />}
              onClick={handleEmergencyCancel}
              style={{ fontWeight: 600, borderRadius: 8 }}
            >
              急停
            </Button>
          </Tooltip>

          <Tooltip title="觉得好用？前往 GitHub 给炉石星舵点颗 Star 支持一下！">
            <Button
              size="small"
              icon={<GithubLogo size={14} weight="fill" />}
              onClick={() => window.open(GITHUB_REPO_URL, '_blank', 'noopener,noreferrer')}
              style={{ fontWeight: 600, borderRadius: 8, display: 'inline-flex', alignItems: 'center', gap: 4 }}
            >
              <Star size={13} weight="fill" style={{ color: '#f59e0b' }} />
              <span>Star</span>
            </Button>
          </Tooltip>
        </Space>
      </header>

      {/* Body Shell: Left Sidebar Navigation + Scrollable Main Content Viewport */}
      <div className="hs-body-shell">
        {!showInitPage && (
          <aside className="hs-sidebar" aria-label="主导航">
            <div className="hs-sidebar-section">
              <button
                type="button"
                className={`hs-sidebar-item ${activeTab === 'cockpit' ? 'is-active' : ''}`}
                onClick={() => setActiveTab('cockpit')}
              >
                <Compass size={17} weight={activeTab === 'cockpit' ? 'fill' : 'regular'} />
                <span className="hs-sidebar-item-label">作战中枢</span>
              </button>
              <button
                type="button"
                className={`hs-sidebar-item ${activeTab === 'training' ? 'is-active' : ''}`}
                onClick={() => setActiveTab('training')}
              >
                <Brain size={17} weight={activeTab === 'training' ? 'fill' : 'regular'} />
                <span className="hs-sidebar-item-label">模型训练</span>
                {status?.training_running && (
                  <span
                    className="hs-status-dot pulsing"
                    style={{ backgroundColor: 'var(--hs-accent)' }}
                  />
                )}
              </button>
              <button
                type="button"
                className={`hs-sidebar-item ${activeTab === 'surrender' ? 'is-active' : ''}`}
                onClick={() => setActiveTab('surrender')}
              >
                <ShieldWarning size={17} weight={activeTab === 'surrender' ? 'fill' : 'regular'} />
                <span className="hs-sidebar-item-label">投降与风控</span>
              </button>
              <button
                type="button"
                className={`hs-sidebar-item ${activeTab === 'human' ? 'is-active' : ''}`}
                onClick={() => setActiveTab('human')}
              >
                <HandPointing size={17} weight={activeTab === 'human' ? 'fill' : 'regular'} />
                <span className="hs-sidebar-item-label">真人化与延时</span>
              </button>
              <button
                type="button"
                className={`hs-sidebar-item ${activeTab === 'system' ? 'is-active' : ''}`}
                onClick={() => setActiveTab('system')}
              >
                <CalendarCheck size={17} weight={activeTab === 'system' ? 'fill' : 'regular'} />
                <span className="hs-sidebar-item-label">定时与系统</span>
              </button>
            </div>

            <div className="hs-sidebar-footer">
              <button
                type="button"
                className={`hs-sidebar-item ${activeTab === 'about' ? 'is-active' : ''}`}
                onClick={() => setActiveTab('about')}
              >
                <Info size={17} weight={activeTab === 'about' ? 'fill' : 'regular'} />
                <span className="hs-sidebar-item-label">关于</span>
              </button>
            </div>
          </aside>
        )}

        <div className="hs-main-scroll">
          <main className="hs-main-container" style={{ width: '100%' }}>
            {showInitPage ? (
              <InitializationPage
                startInTrainingMode={activeTab === 'training'}
                onComplete={finishSetup}
              />
            ) : (
              <>
                {activeTab === 'cockpit' && (
                  <RunCockpit
                    connected={connected}
                    status={status}
                    logs={logs}
                    view={view}
                    pilotInfo={pilotInfo}
                    onRefreshStatus={fetchStatus}
                    onRefreshPilot={fetchPilot}
                    onClearLocalLogs={clearLogs}
                    onOpenInitPage={() => setShowInitPage(true)}
                    onOpenModelManager={() => {
                      setTrainingSubTab('models');
                      setActiveTab('training');
                    }}
                  />
                )}
                {activeTab === 'training' && (
                  <ModelTrainingPanel
                    subTab={trainingSubTab}
                    onChangeSubTab={setTrainingSubTab}
                    onOpenInitPage={() => setShowInitPage(true)}
                    onRefreshStatus={fetchStatus}
                    onRefreshPilot={fetchPilot}
                  />
                )}
                {activeTab === 'surrender' && (status ? (
                  <SurrenderPanel status={status} onRefreshStatus={fetchStatus} />
                ) : <Spin />)}
                {activeTab === 'human' && (status ? (
                  <HumanizationPanel status={status} onRefreshStatus={fetchStatus} />
                ) : <Spin />)}
                {activeTab === 'system' && (
                  <ScheduleSystemPanel
                    status={status}
                    pilotInfo={pilotInfo}
                    onRefreshStatus={fetchStatus}
                    onRefreshPilot={fetchPilot}
                  />
                )}
                {activeTab === 'about' && <AboutPanel />}
              </>
            )}
          </main>
        </div>
      </div>
    </div>
  );
}

function readInitialThemeMode(): { mode: ThemeMode; hadLocal: boolean } {
  if (typeof window === 'undefined') return { mode: 'dark', hadLocal: false };
  try {
    const saved = localStorage.getItem(THEME_STORAGE_KEY);
    if (saved === 'light' || saved === 'dark' || saved === 'system') {
      return { mode: saved, hadLocal: true };
    }
  } catch {
    // ignore storage access errors
  }
  const desktopInitial = window.hsDesktop?.initialThemeMode;
  if (desktopInitial === 'light' || desktopInitial === 'dark' || desktopInitial === 'system') {
    try {
      localStorage.setItem(THEME_STORAGE_KEY, desktopInitial);
    } catch {
      // ignore
    }
    return { mode: desktopInitial, hadLocal: true };
  }
  return { mode: 'dark', hadLocal: false };
}

export const App: React.FC = () => {
  const initialThemeRef = useRef<{ mode: ThemeMode; hadLocal: boolean } | null>(null);
  if (!initialThemeRef.current) {
    initialThemeRef.current = readInitialThemeMode();
  }
  const [themeMode, setThemeModeState] = useState<ThemeMode>(initialThemeRef.current.mode);
  const userTouchedThemeRef = useRef<boolean>(false);

  // Only the displayed palette waits for the view transition snapshot.
  const [resolvedDark, setResolvedDark] = useState(() => isDarkMode(themeMode));

  const activeTransition = useRef<ViewTransition | null>(null);
  const themeCooldownUntil = useRef(0);
  const systemReveal = useRef<{ origin: DOMRect; expires: number } | null>(null);
  const clearTransition = useCallback(() => {
    activeTransition.current = null;
    const root = document.documentElement;
    root.classList.remove('hs-theme-reveal');
    root.style.removeProperty('--hs-reveal-origin');
    root.style.removeProperty('--hs-reveal-radius');
  }, []);

  const cancelTransition = useCallback(() => {
    if (!activeTransition.current) return;
    activeTransition.current.skipTransition();
    clearTransition();
  }, [clearTransition]);

  const changeAppearance = useCallback((dark: boolean, origin?: DOMRect) => {
    cancelTransition();
    if (!document.startViewTransition || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      flushSync(() => setResolvedDark(dark));
      return;
    }

    const root = document.documentElement;
    if (origin) {
      const x = origin.left + origin.width / 2;
      const y = origin.top + origin.height / 2;
      const radius = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
      root.style.setProperty('--hs-reveal-origin', `${x}px ${y}px`);
      root.style.setProperty('--hs-reveal-radius', `${radius}px`);
    }
    root.classList.toggle('hs-theme-reveal', Boolean(origin));
    const transition = document.startViewTransition(() => {
      // A skipped transition can still invoke its update callback.
      if (activeTransition.current === transition) flushSync(() => setResolvedDark(dark));
    });
    activeTransition.current = transition;
    void transition.ready.catch((error: unknown) => {
      if (error instanceof DOMException && error.name === 'AbortError' && activeTransition.current !== transition) {
        return;
      }
      console.error('主题过渡准备失败', error);
    });
    void transition.finished
      .catch((error: unknown) => console.error('主题更新失败', error))
      .finally(() => {
        if (activeTransition.current === transition) clearTransition();
      });
  }, [cancelTransition, clearTransition]);

  useLayoutEffect(() => {
    if (themeMode !== 'system' || !window.matchMedia) return;
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    const handler = (e: MediaQueryListEvent) => {
      const pending = systemReveal.current;
      systemReveal.current = null;
      const origin = pending && performance.now() < pending.expires ? pending.origin : undefined;
      changeAppearance(e.matches, origin);
    };
    mq.addEventListener('change', handler);
    return () => mq.removeEventListener('change', handler);
  }, [themeMode, changeAppearance]);

  const persistThemeEverywhere = useCallback(
    (next: ThemeMode, nextDark: boolean, syncServer = true) => {
      try {
        localStorage.setItem(THEME_STORAGE_KEY, next);
      } catch {
        // ignore
      }
      window.hsDesktop?.saveThemeMode?.(next, nextDark);
      window.hsDesktop?.notifyThemeChanged?.(nextDark);
      if (syncServer) {
        void api.saveThemeMode(next).catch(() => {
          // offline setup mode before :8765 starts; Electron already persisted to ui-preferences.json & ui_config.json
        });
      }
    },
    []
  );

  const setThemeMode = useCallback(
    (next: ThemeMode, fromMenu = false) => {
      const now = performance.now();
      if (next === themeMode || now < themeCooldownUntil.current) return;
      themeCooldownUntil.current = now + THEME_COOLDOWN_MS;

      userTouchedThemeRef.current = true;
      systemReveal.current = null;
      const picker = document.querySelector('.hs-theme-picker');
      const target = fromMenu ? picker : picker?.querySelector(`[data-mode="${next}"]`);
      const origin = target?.getBoundingClientRect();
      const nextDark = isDarkMode(next);
      setThemeModeState(next);
      if (nextDark === resolvedDark) {
        cancelTransition();
        // Electron reports the forced palette until nativeTheme switches back to system.
        if (next === 'system' && window.hsDesktop?.isElectron && origin) {
          systemReveal.current = { origin, expires: performance.now() + 1000 };
        }
      } else {
        changeAppearance(nextDark, origin);
      }
      persistThemeEverywhere(next, nextDark);
    },
    [cancelTransition, changeAppearance, persistThemeEverywhere, resolvedDark, themeMode]
  );

  const handleSyncServerTheme = useCallback(
    (serverMode: ThemeMode | null | undefined) => {
      if (userTouchedThemeRef.current) return;
      if (serverMode === 'light' || serverMode === 'dark' || serverMode === 'system') {
        if (!initialThemeRef.current?.hadLocal || serverMode !== themeMode) {
          // If user never had localStorage on this origin (e.g. port change or new build), restore from ui_config.json!
          if (!initialThemeRef.current?.hadLocal) {
            const dark = isDarkMode(serverMode);
            setThemeModeState(serverMode);
            setResolvedDark(dark);
            persistThemeEverywhere(serverMode, dark, false);
          } else {
            // Local/Electron preference exists -> push it to ui_config.json so disk & browser stay 100% unified
            void api.saveThemeMode(themeMode).catch(() => {});
          }
        }
      } else {
        // Seed ui_config.json with current active themeMode on first connect
        void api.saveThemeMode(themeMode).catch(() => {});
      }
    },
    [persistThemeEverywhere, themeMode]
  );

  useLayoutEffect(() => {
    const root = document.documentElement;
    root.classList.add('hs-theme-updating');
    root.dataset.theme = resolvedDark ? 'dark' : 'light';
    // Commit the palette before restoring component hover and focus transitions.
    void root.offsetWidth;
    root.classList.remove('hs-theme-updating');
    window.hsDesktop?.notifyThemeChanged?.(resolvedDark);
  }, [resolvedDark]);

  // Allow Electron native menu shortcut to toggle Light/Dark mode seamlessly
  useLayoutEffect(() => {
    const onMenuToggle = () => {
      setThemeMode(isDarkMode(themeMode) ? 'light' : 'dark', true);
    };
    window.addEventListener('hs-toggle-theme', onMenuToggle);
    return () => window.removeEventListener('hs-toggle-theme', onMenuToggle);
  }, [themeMode, setThemeMode]);

  return (
    <ConfigProvider
      locale={zhCN}
      theme={{
        algorithm: resolvedDark ? antdTheme.darkAlgorithm : antdTheme.defaultAlgorithm,
        token: {
          colorPrimary: resolvedDark ? '#3b82f6' : '#2563eb',
          colorInfo: resolvedDark ? '#3b82f6' : '#2563eb',
          colorBgBase: resolvedDark ? '#090d14' : '#f3f5f9',
          colorBgContainer: resolvedDark ? '#111622' : '#ffffff',
          colorBgElevated: resolvedDark ? '#171e2e' : '#ffffff',
          borderRadius: 10,
          fontFamily:
            "'Plus Jakarta Sans', 'Geist', 'PingFang SC', 'Hiragino Sans GB', -apple-system, BlinkMacSystemFont, sans-serif",
        },
        components: {
          Segmented: {
            trackBg: resolvedDark ? 'rgba(255, 255, 255, 0.05)' : 'rgba(15, 23, 42, 0.055)',
            itemSelectedBg: resolvedDark ? '#1e293b' : '#ffffff',
          },
          Select: {
            controlHeightLG: 44,
          },
        },
      }}
    >
      <AntdApp>
        <InnerShell
          themeMode={themeMode}
          setThemeMode={setThemeMode}
          resolvedDark={resolvedDark}
          onSyncServerTheme={handleSyncServerTheme}
        />
      </AntdApp>
    </ConfigProvider>
  );
};

export default App;
