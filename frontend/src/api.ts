import type {
  AutoSurrenderConfig,
  ConcedeConfig,
  DecodedDeckDetail,
  DeckValidationResponse,
  DelaysConfig,
  EnvStatusResponse,
  EvaluationJobStatus,
  EvaluationJobSummary,
  ExternalPluginItem,
  HearthPilotEndpointInfo,
  HumanLikeConfig,
  LogEntry,
  LogPage,
  MacPermissionsState,
  ManagedModelItem,
  McpHostingState,
  PairedEvaluationReport,
  PluginsOverviewResponse,
  RankStopConfig,
  RegionsPreviewResponse,
  ResidentConfig,
  SelfCheckResult,
  StatusSnapshot,
  ThemeMode,
  TrainingJobStatus,
  TrainingJobSummary,
  TrainingLogLine,
  TrainingLearningCurve,
  TrainingOverviewResponse,
  TrainingPlanRecommendation,
  TrainingCudaUpgradeStatus,
} from './types';
import type { OverlayData } from './matchView';

declare global {
  interface Window {
    __HS_BACKEND_URL__?: string;
    hsDesktop?: {
      isElectron: boolean;
      updateOverlay?: (data: OverlayData | null) => void;
      onOverlay?: (receive: (data: OverlayData) => void) => () => void;
      overlayLayout?: (height: number, stopRect: DOMRectInit | null) => void;
      platform: string;
      backendUrl?: string;
      initialThemeMode?: ThemeMode | null;
      notifyThemeChanged?: (isDark: boolean) => void;
      saveThemeMode?: (mode: ThemeMode, isDark: boolean) => void;
      probeEnv?: () => Promise<EnvStatusResponse>;
      installEnv?: (mirror: string, boxOnly?: boolean) => Promise<{
        ok: boolean;
        ready: boolean;
        status?: EnvStatusResponse;
        error?: string | null;
      }>;
      enterCockpit?: (destination?: 'training') => Promise<{ ok: boolean }>;
      openEnvWizard?: () => Promise<{ ok: boolean }>;
      checkMacPermissions?: () => Promise<MacPermissionsState>;
      requestMacPermission?: (kind: 'accessibility' | 'screen' | 'all') => Promise<{
        ok: boolean;
        accessibility: boolean;
        screen: boolean;
      }>;
      relaunchApp?: () => Promise<{ ok: boolean }>;
      relaunchAsAdmin?: () => Promise<{ ok: boolean; error?: string }>;
      forceStopBackend?: () => Promise<{
        ok: boolean;
        restarted?: boolean;
        url?: string;
        error?: string;
      }>;
      onEnvLog?: (callback: (line: string) => void) => () => void;
    };
  }
}

export function detectHostPlatform(): 'darwin' | 'win32' | 'other' {
  if (typeof window === 'undefined') return 'darwin';
  const p = window.hsDesktop?.platform;
  if (p === 'win32') return 'win32';
  if (p === 'darwin') return 'darwin';
  const ua = navigator.userAgent || '';
  if (ua.includes('Windows')) return 'win32';
  if (ua.includes('Mac')) return 'darwin';
  return 'other';
}

function baseUrl(): string {
  if (typeof window !== 'undefined') {
    if (window.hsDesktop?.backendUrl) return window.hsDesktop.backendUrl.replace(/\/$/, '');
    if (window.__HS_BACKEND_URL__) return window.__HS_BACKEND_URL__.replace(/\/$/, '');
  }
  return '';
}

async function requestJson<T>(path: string, init?: RequestInit, timeoutMs = 12000): Promise<T> {
  const base = baseUrl();
  if (!base && typeof window !== 'undefined' && window.location.protocol === 'file:') {
    throw new Error('后端尚未启动（首次运行环境引导模式）');
  }
  const controller = new AbortController();
  const timer = timeoutMs > 0 ? window.setTimeout(() => controller.abort(), timeoutMs) : null;
  try {
    const res = await fetch(`${base}${path}`, {
      ...init,
      signal: init?.signal ? AbortSignal.any([init.signal, controller.signal]) : controller.signal,
      headers: {
        'Content-Type': 'application/json',
        ...(init?.headers || {}),
      },
    });
    const text = await res.text();
    let data: unknown;
    try {
      data = text ? JSON.parse(text) : {};
    } catch {
      throw new Error(`接口响应解析失败 (${res.status})`);
    }
    return data as T;
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw new Error('后端响应超时（可能已阻塞）');
    }
    throw err;
  } finally {
    if (timer !== null) window.clearTimeout(timer);
  }
}

export async function forceStopAutomation(options?: {
  includeCancel?: boolean;
  onEscalate?: () => void;
}): Promise<{ ok: boolean; forced: boolean; message: string; error?: string }> {
  const includeCancel = Boolean(options?.includeCancel);
  let gracefulOk = false;
  let gracefulMsg = '';
  let lastError = '';

  try {
    const res = includeCancel ? await api.cancelAll() : await api.stop('now');
    if (res.ok) {
      gracefulOk = true;
      gracefulMsg = res.message || (includeCancel ? '已触发全局急停' : '正在立即停止挂机');
    } else {
      lastError = res.error || '';
    }
  } catch (err) {
    lastError = err instanceof Error ? err.message : '停止请求超时';
  }

  // If graceful /api/stop returned ok, verify within 2.0s that automation actually exited
  if (gracefulOk) {
    const deadline = Date.now() + 2000;
    while (Date.now() < deadline) {
      await new Promise((r) => window.setTimeout(r, 320));
      try {
        const st = await api.getStatus();
        if (!st.running && !st.starting) {
          return { ok: true, forced: false, message: gracefulMsg };
        }
      } catch {
        break;
      }
    }
  }

  // Best-effort secondary /api/cancel if we haven't tried it yet
  if (!includeCancel) {
    try {
      await api.cancelAll();
      await new Promise((r) => window.setTimeout(r, 450));
      const st = await api.getStatus();
      if (!st.running && !st.starting) {
        return { ok: true, forced: false, message: gracefulMsg || '已强制中止挂机' };
      }
    } catch {
      // Fall through to Electron process-tree force reset
    }
  }

  // Final guarantee: if still running or backend is deadlocked, let Electron kill & respawn backend
  if (typeof window !== 'undefined' && window.hsDesktop?.forceStopBackend) {
    options?.onEscalate?.();
    try {
      const reset = await window.hsDesktop.forceStopBackend();
      if (reset.ok) {
        return {
          ok: true,
          forced: true,
          message: '检测到后端阻塞，已强制终止并重启引擎恢复待机',
        };
      }
      return {
        ok: false,
        forced: true,
        message: '',
        error: reset.error || '强制重置引擎失败',
      };
    } catch (err) {
      return {
        ok: false,
        forced: true,
        message: '',
        error: err instanceof Error ? err.message : '强制重置引擎异常',
      };
    }
  }

  if (gracefulOk) {
    return { ok: true, forced: false, message: gracefulMsg };
  }
  return { ok: false, forced: false, message: '', error: lastError || '停止失败，请重试' };
}

export interface ApiResult {
  ok: boolean;
  message?: string;
  error?: string;
  [key: string]: unknown;
}

export const api = {
  getStatus: () => requestJson<StatusSnapshot>('/api/status', undefined, 3500),

  resetCumulativeStats: () =>
    requestJson<{
      ok: boolean;
      stats?: {
        total_games: number;
        total_wins: number;
        total_concede_count: number;
        total_win_rate: number;
      };
      error?: string;
    }>('/api/stats/reset', {
      method: 'POST',
      body: '{}',
    }),

  getLogs: (seq: number, streamId: string, signal: AbortSignal) =>
    requestJson<LogPage<LogEntry>>(
      `/api/logs?batch=1&seq=${seq}&stream_id=${encodeURIComponent(streamId)}`, { signal }, 2500
    ),

  getSelfCheck: (force = false) =>
    force
      ? requestJson<{ ok: boolean; result: SelfCheckResult }>('/api/selfcheck', {
          method: 'POST',
          body: '{}',
        })
      : requestJson<{ ok: boolean; result: SelfCheckResult }>('/api/selfcheck'),

  getHearthPilot: () => requestJson<HearthPilotEndpointInfo>('/api/hearthpilot'),
  calibrateBox: () => requestJson<ApiResult>('/api/calibrate', {
    method: 'POST',
    body: JSON.stringify({ target: 'recommendation' }),
  }),
  fetchRegions: async (): Promise<RegionsPreviewResponse> => {
    const raw = await requestJson<
      RegionsPreviewResponse & { result?: RegionsPreviewResponse }
    >('/api/regions', undefined, 15000);
    if (raw && raw.result && typeof raw.result === 'object') {
      return { ...raw.result, ok: Boolean(raw.ok && raw.result.ok), error: raw.error || raw.result.error };
    }
    return raw;
  },
  setBoxDom: (enabled: boolean) => requestJson<ApiResult>('/api/box_dom', {
    method: 'POST',
    body: JSON.stringify({ enabled }),
  }),
  launchBox: (mode: 'dom' | 'ocr', restartIfRunning = true) =>
    requestJson<ApiResult>(
      '/api/box/launch',
      {
        method: 'POST',
        body: JSON.stringify({ mode, restart_if_running: restartIfRunning }),
      },
      35000
    ),
  alignHearthstoneWindow: (width = 1920, height = 1080) =>
    requestJson<ApiResult>('/api/hs_window/align', {
      method: 'POST',
      body: JSON.stringify({ width, height }),
    }),

  searchCards: async (query: string): Promise<Array<{ id: string; name: string; cost?: number }>> => {
    if (!query.trim()) return [];
    const resp = await requestJson<{
      ok?: boolean;
      items?: Array<{ id?: string; card_id?: string; name: string; cost?: number }>;
      cards?: Array<{ id?: string; card_id?: string; name: string; cost?: number }>;
    }>(`/api/card_search?q=${encodeURIComponent(query.trim())}`);
    const list = resp.items || resp.cards || [];
    return list.map((c) => ({
      id: String(c.id || c.card_id || c.name),
      name: c.name,
      cost: c.cost,
    }));
  },

  start: (strategy: string) =>
    requestJson<ApiResult>('/api/start', {
      method: 'POST',
      body: JSON.stringify({ strategy, deck_confirmed: true }),
    }),

  setAdvisor: (enabled: boolean, strategy: string) =>
    requestJson<ApiResult>('/api/advisor', {
      method: 'POST',
      body: JSON.stringify({ enabled, strategy }),
    }),

  stop: (mode: 'now' | 'after_game') =>
    requestJson<ApiResult>(
      '/api/stop',
      {
        method: 'POST',
        body: JSON.stringify({ mode }),
      },
      3500
    ),

  cancelAll: () =>
    requestJson<ApiResult>(
      '/api/cancel',
      {
        method: 'POST',
        body: JSON.stringify({}),
      },
      3000
    ),

  concedeNow: () =>
    requestJson<ApiResult>('/api/concede_now', {
      method: 'POST',
      body: JSON.stringify({}),
    }),

  enterBattle: (mode = 'standard') =>
    requestJson<ApiResult>('/api/enter_battle', {
      method: 'POST',
      body: JSON.stringify({ mode }),
    }),

  restartHearthstone: () =>
    requestJson<ApiResult>('/api/restart_hearthstone', {
      method: 'POST',
      body: JSON.stringify({ confirm: true }),
    }),

  saveStrategy: (strategy: string) =>
    requestJson<ApiResult>('/api/strategy', {
      method: 'POST',
      body: JSON.stringify({ strategy, hot: true }),
    }),

  saveConfig: (name: string, log_root: string) =>
    requestJson<ApiResult>('/api/config', {
      method: 'POST',
      body: JSON.stringify({ name, log_root }),
    }),

  checkLog: (log_root: string) =>
    requestJson<
      ApiResult & {
        exists?: boolean;
        checked?: boolean;
        session?: string | null;
        files?: string[];
        power_log?: string | boolean | null;
        power_log_found?: boolean;
      }
    >(`/api/check_log?path=${encodeURIComponent(log_root)}`),

  saveConcede: (cfg: ConcedeConfig) =>
    requestJson<ApiResult>('/api/concede', {
      method: 'POST',
      body: JSON.stringify({ ...cfg, hot: true }),
    }),

  saveSurrenderRules: (cfg: AutoSurrenderConfig, confirm = false) =>
    requestJson<
      ApiResult & {
        needs_confirm?: boolean;
        hit?: string;
        errors?: Array<{ path?: string; message?: string }>;
      }
    >('/api/surrender_rules', {
      method: 'POST',
      body: JSON.stringify({ config: cfg, confirm, hot: true }),
    }),

  saveHumanLike: (cfg: Partial<HumanLikeConfig>) =>
    requestJson<ApiResult>('/api/human_like', {
      method: 'POST',
      body: JSON.stringify({ ...cfg, hot: true }),
    }),

  saveDelays: (cfg: Partial<DelaysConfig>) =>
    requestJson<ApiResult>('/api/delays', {
      method: 'POST',
      body: JSON.stringify({ ...cfg, hot: true }),
    }),

  saveRankStop: (cfg: Partial<RankStopConfig>) =>
    requestJson<ApiResult>('/api/rank_stop', {
      method: 'POST',
      body: JSON.stringify({ ...cfg, hot: true }),
    }),

  saveResident: (cfg: Partial<ResidentConfig>) =>
    requestJson<ApiResult>('/api/resident', {
      method: 'POST',
      body: JSON.stringify({ ...cfg, hot: true }),
    }),

  saveHearthPilot: (cfg: Record<string, unknown>) =>
    requestJson<ApiResult>('/api/hearthpilot', {
      method: 'POST',
      body: JSON.stringify({ ...cfg, hot: true }),
    }),

  setSchedule: (start: string, end: string | null, strategy: string) =>
    requestJson<ApiResult>('/api/schedule', {
      method: 'POST',
      body: JSON.stringify({ start, end: end || '', strategy }),
    }),

  cancelSchedule: () =>
    requestJson<ApiResult>('/api/schedule/cancel', {
      method: 'POST',
      body: JSON.stringify({}),
    }),

  requestMacPermissions: (kind: 'accessibility' | 'screen' | 'all' = 'all') =>
    requestJson<ApiResult & { permissions?: MacPermissionsState }>('/api/macos/request_permissions', {
      method: 'POST',
      body: JSON.stringify({ kind }),
    }),

  getEnvStatus: () => requestJson<EnvStatusResponse>('/api/env/status'),

  installEnv: (mirror: string, forceRebuild = false, boxOnly = false) =>
    requestJson<ApiResult & { env?: EnvStatusResponse }>('/api/env/install', {
      method: 'POST',
      body: JSON.stringify({ mirror, force_sync: true, force_rebuild: forceRebuild, box_only: boxOnly }),
    }),

  saveThemeMode: (themeMode: ThemeMode) =>
    requestJson<ApiResult & { theme_mode?: ThemeMode }>('/api/theme', {
      method: 'POST',
      body: JSON.stringify({ theme_mode: themeMode }),
    }),

  // ---------------- HearthPilot 模型训练 / 效果评测 / 模型管理 ----------------
  getTrainingOverview: () =>
    requestJson<TrainingOverviewResponse>('/api/training/overview', undefined, 15000),

  getTrainingCudaStatus: () =>
    requestJson<TrainingCudaUpgradeStatus>('/api/training/cuda/status', undefined, 8000),

  installTrainingCuda: (mirror: 'tuna' | 'ustc' | 'official' = 'tuna') =>
    requestJson<{ ok: boolean; status?: TrainingCudaUpgradeStatus; error?: string }>(
      '/api/training/cuda/install',
      {
        method: 'POST',
        body: JSON.stringify({ mirror }),
      },
      15000
    ),

  getTrainingLearningCurve: (modelId: string) =>
    requestJson<{ ok: boolean; curve?: TrainingLearningCurve; error?: string }>(
      `/api/training/learning-curve?id=${encodeURIComponent(modelId)}`
    ),

  getTrainingStatus: (signal?: AbortSignal) =>
    requestJson<{
      ok: boolean;
      training: TrainingJobStatus;
      models: ManagedModelItem[];
      active_inference_model: ManagedModelItem | null;
    }>('/api/training/status?logs=0', { signal }, 6000),

  getTrainingLogs: (seq: number, streamId: string, signal: AbortSignal) =>
    requestJson<LogPage<TrainingLogLine>>(
      `/api/training/logs?seq=${seq}&stream_id=${encodeURIComponent(streamId)}`, { signal }, 2500
    ),

  getTrainingJobs: (signal?: AbortSignal) =>
    requestJson<{ ok: boolean; jobs: TrainingJobSummary[] }>('/api/training/jobs', { signal }, 8000),

  getTrainingJobLogs: (runId: string, limit = 300) =>
    requestJson<{ ok: boolean; run_id: string; lines: TrainingLogLine[]; error?: string }>(
      `/api/training/job-logs?run_id=${encodeURIComponent(runId)}&limit=${limit}`,
      undefined,
      8000
    ),

  recommendTrainingPlan: (params: {
    budget_minutes: number;
    mode: 'online' | 'offline';
    manual: boolean;
    games_per_round: number;
    rounds: number;
    opponent_count: number;
  }) =>
    requestJson<{ ok: boolean; plan: TrainingPlanRecommendation }>('/api/training/plan', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  validateTrainingDecks: (code: string, name = '', allowMultiple = false) =>
    requestJson<DeckValidationResponse>(
      '/api/training/deck/validate',
      {
        method: 'POST',
        body: JSON.stringify({ code, name, allow_multiple: allowMultiple }),
      },
      30000
    ),

  previewDeck: (params: { name?: string; code?: string }) =>
    requestJson<{ ok: boolean; deck?: DecodedDeckDetail; error?: string }>(
      '/api/training/deck/preview',
      {
        method: 'POST',
        body: JSON.stringify(params),
      }
    ),

  startTraining: (payload: {
    mode: 'online' | 'offline';
    start_model_id: string;
    budget_minutes: number;
    manual: boolean;
    games_per_round: number;
    rounds: number;
    rollout_dir?: string;
    deck_source: 'builtin' | 'custom';
    builtin_target: string;
    custom_deck_code: string;
    custom_deck_name?: string;
    opponent_mode: 'auto' | 'builtin' | 'paste';
    opponent_builtin_names: string[];
    opponent_paste_codes: string;
    model_name?: string;
  }) =>
    requestJson<{ ok: boolean; training?: TrainingJobStatus; error?: string }>(
      '/api/training/start',
      {
        method: 'POST',
        body: JSON.stringify(payload),
      },
      25000
    ),

  pauseTraining: () =>
    requestJson<{ ok: boolean; training: TrainingJobStatus }>(
      '/api/training/pause',
      {
        method: 'POST',
        body: '{}',
      },
      20000
    ),

  resumeTraining: (payload?: { run_id?: string; model_id?: string; extra_minutes?: number }) =>
    requestJson<{ ok: boolean; training?: TrainingJobStatus; error?: string }>(
      '/api/training/resume',
      {
        method: 'POST',
        body: JSON.stringify(payload || {}),
      },
      25000
    ),

  stopTraining: () =>
    requestJson<{ ok: boolean; training: TrainingJobStatus }>(
      '/api/training/stop',
      {
        method: 'POST',
        body: '{}',
      },
      10000
    ),

  getEvaluationStatus: (signal?: AbortSignal) =>
    requestJson<{ ok: boolean; evaluation: EvaluationJobStatus; models: ManagedModelItem[] }>(
      '/api/evaluation/status',
      { signal },
      6000
    ),

  getEvaluationJobs: (signal?: AbortSignal) =>
    requestJson<{ ok: boolean; jobs: EvaluationJobSummary[] }>('/api/evaluation/jobs', { signal }, 8000),

  getEvaluationReport: (evalId: string) =>
    requestJson<{ ok: boolean; eval_id?: string; report?: PairedEvaluationReport; error?: string }>(
      `/api/evaluation/report?id=${encodeURIComponent(evalId)}`,
      undefined,
      8000
    ),

  startEvaluation: (payload: {
    before_model_id: string;
    after_model_id: string;
    scope: 'run' | 'pool';
    games_per_model: number;
  }) =>
    requestJson<{ ok: boolean; evaluation?: EvaluationJobStatus; error?: string }>(
      '/api/evaluation/start',
      {
        method: 'POST',
        body: JSON.stringify(payload),
      },
      20000
    ),

  startCurveBatch: (payload: { model_id: string; rounds?: number[] }) =>
    requestJson<{ ok: boolean; evaluation?: EvaluationJobStatus; error?: string }>(
      '/api/evaluation/curve_batch',
      {
        method: 'POST',
        body: JSON.stringify(payload),
      },
      20000
    ),

  stopEvaluation: () =>
    requestJson<{ ok: boolean; evaluation: EvaluationJobStatus }>(
      '/api/evaluation/stop',
      {
        method: 'POST',
        body: '{}',
      },
      10000
    ),

  listModels: () =>
    requestJson<{
      ok: boolean;
      models: ManagedModelItem[];
      active_inference_model: ManagedModelItem | null;
    }>('/api/models'),

  renameModel: (modelId: string, name: string) =>
    requestJson<{
      ok: boolean;
      model?: ManagedModelItem;
      models?: ManagedModelItem[];
      error?: string;
    }>('/api/models/rename', {
      method: 'POST',
      body: JSON.stringify({ model_id: modelId, name }),
    }),

  deleteModel: (modelId: string) =>
    requestJson<{
      ok: boolean;
      models?: ManagedModelItem[];
      training?: TrainingJobStatus;
      warning?: string;
      error?: string;
    }>(`/api/models?id=${encodeURIComponent(modelId)}`, { method: 'DELETE' }, 30000),

  activateModel: (modelId: string) =>
    requestJson<{
      ok: boolean;
      active_model?: ManagedModelItem;
      models?: ManagedModelItem[];
      error?: string;
    }>('/api/models/activate', {
      method: 'POST',
      body: JSON.stringify({ model_id: modelId }),
    }),

  revertToOfficialModel: () =>
    requestJson<{
      ok: boolean;
      active_model?: ManagedModelItem;
      models?: ManagedModelItem[];
      error?: string;
    }>('/api/models/revert_official', {
      method: 'POST',
      body: '{}',
    }),

  revealModelInFinder: (modelId: string) =>
    requestJson<ApiResult>('/api/models/reveal', {
      method: 'POST',
      body: JSON.stringify({ model_id: modelId }),
    }),

  importModelFile: async (
    file: File,
    customName = ''
  ): Promise<{
    ok: boolean;
    kind?: 'weight' | 'backup';
    model?: ManagedModelItem;
    models?: ManagedModelItem[];
    message?: string;
    error?: string;
  }> => {
    const base = baseUrl();
    const qs = new URLSearchParams({
      filename: file.name,
      ...(customName.trim() ? { name: customName.trim() } : {}),
    });
    const buf = await file.arrayBuffer();
    const res = await fetch(`${base}/api/models/import?${qs.toString()}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/octet-stream',
      },
      body: buf,
    });
    const text = await res.text();
    try {
      return (text ? JSON.parse(text) : {}) as {
        ok: boolean;
        kind?: 'weight' | 'backup';
        model?: ManagedModelItem;
        models?: ManagedModelItem[];
        message?: string;
        error?: string;
      };
    } catch {
      return { ok: false, error: `导入响应解析失败 (${res.status})` };
    }
  },

  modelExportUrl: (modelId: string): string =>
    `${baseUrl()}/api/models/export?id=${encodeURIComponent(modelId)}`,

  modelBackupUrl: (modelId: string): string =>
    `${baseUrl()}/api/models/backup?id=${encodeURIComponent(modelId)}`,

  getPlugins: () => requestJson<PluginsOverviewResponse>('/api/plugins'),

  mountLocalPluginDir: (path: string, activate = true) =>
    requestJson<PluginsOverviewResponse>('/api/plugins/mount_dir', {
      method: 'POST',
      body: JSON.stringify({ path, activate }),
    }),

  importPluginZip: async (file: File, activate = true): Promise<PluginsOverviewResponse> => {
    const base = baseUrl();
    const qs = new URLSearchParams({ filename: file.name, activate: activate ? '1' : '0' });
    const buf = await file.arrayBuffer();
    const res = await fetch(`${base}/api/plugins/import_zip?${qs.toString()}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/octet-stream' },
      body: buf,
    });
    const text = await res.text();
    try {
      return (text ? JSON.parse(text) : { ok: false, plugins: [], builtin_rules: [] }) as PluginsOverviewResponse;
    } catch {
      return { ok: false, error: `导入插件响应解析失败 (${res.status})`, plugins: [], builtin_rules: [] };
    }
  },

  mountRemoteHttpPlugin: (payload: {
    id: string;
    name: string;
    url: string;
    timeout_ms?: number;
    deck_name?: string;
    deck_code?: string;
    activate?: boolean;
  }) =>
    requestJson<PluginsOverviewResponse>('/api/plugins/mount_http', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  reloadPlugin: (key: string) =>
    requestJson<ApiResult & { plugin?: ExternalPluginItem }>('/api/plugins/reload', {
      method: 'POST',
      body: JSON.stringify({ key }),
    }),

  removePlugin: (key: string, deleteFiles = true) =>
    requestJson<PluginsOverviewResponse>('/api/plugins/remove', {
      method: 'POST',
      body: JSON.stringify({ key, delete_files: deleteFiles }),
    }),

  saveMcpConfig: (patch: Partial<McpHostingState>) =>
    requestJson<PluginsOverviewResponse>('/api/mcp/config', {
      method: 'POST',
      body: JSON.stringify(patch),
    }),
};
