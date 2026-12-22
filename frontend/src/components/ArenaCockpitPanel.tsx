import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Alert,
  App as AntdApp,
  Button,
  Input,
  Modal,
  Segmented,
  Select,
  Space,
  Switch,
  Tag,
  Tooltip,
  Typography,
} from 'antd';
import {
  ArrowsClockwise,
  ChartBar,
  CheckCircle,
  Copy,
  Crown,
  Database,
  Eye,
  MagnifyingGlass,
  Play,
  Robot,
  ShieldWarning,
  Sparkle,
  Stack,
  Stop,
  Sword,
  TerminalWindow,
  Ticket,
  Timer,
  Trophy,
  Warning,
} from '@phosphor-icons/react';
import { api, detectHostPlatform } from '../api';
import { AccountLogSettings, battleTagInputId } from './AccountLogSettings';
import {
  HS_CLASSES,
  type ArenaConfig,
  type ArenaDraftSource,
  type ArenaMode,
  type ArenaStatusResponse,
  type LiveServiceItem,
  type LogEntry,
  type StatusSnapshot,
} from '../types';

const { Text } = Typography;

interface ArenaCockpitPanelProps {
  connected?: boolean;
  status: StatusSnapshot;
  logs: LogEntry[];
  onRefreshStatus: () => Promise<void>;
  onClearLocalLogs: () => void;
  onOpenInitPage?: () => void;
}

const MANA_BINS = ['0', '1', '2', '3', '4', '5', '6', '7+'] as const;

const PHASE_LABELS: Record<string, string> = {
  HERO_PICK: '三选一 · 选择英雄',
  LEGENDARY_PACKAGE_PICK: '首抓 · 传说组合包 (1+3)',
  CARD_PICK: '常规轮次 · 卡牌三选一',
  REDRAFT_PICK: '地下战败 · 5 抓补牌',
  REDRAFT_CUT: '地下战败 · 35 剔 5 编辑套牌',
  READY_UP: '套牌就绪 · 准备开战',
};

function classColor(code: string): string {
  const found = HS_CLASSES.find((c) => c.code === code.toUpperCase());
  return found?.color || '#3b82f6';
}

let _cachedArenaStatus: ArenaStatusResponse | null = null;
let _inflightArenaStatus: Promise<ArenaStatusResponse | null> | null = null;

export async function prefetchArenaStatus(): Promise<ArenaStatusResponse | null> {
  if (_inflightArenaStatus) return _inflightArenaStatus;
  _inflightArenaStatus = api
    .getArenaStatus()
    .then((res) => {
      if (res?.ok) {
        _cachedArenaStatus = res;
        return res;
      }
      return null;
    })
    .catch(() => null)
    .finally(() => {
      _inflightArenaStatus = null;
    });
  return _inflightArenaStatus;
}

export const ArenaCockpitPanel: React.FC<ArenaCockpitPanelProps> = ({
  connected = true,
  status,
  logs,
  onRefreshStatus,
  onClearLocalLogs,
  onOpenInitPage,
}) => {
  const { message } = AntdApp.useApp();
  const [arenaData, setArenaData] = useState<ArenaStatusResponse | null>(() => _cachedArenaStatus);
  const [hydrated, setHydrated] = useState<boolean>(() => _cachedArenaStatus !== null);
  const [busyAction, setBusyAction] = useState<string | null>(null);

  const savedPlayerName = status.config?.name?.trim() || '';
  const [playerNameDraft, setPlayerNameDraft] = useState<string | null>(null);
  const playerName = playerNameDraft ?? savedPlayerName;

  const [logCategory, setLogCategory] = useState<'ARENA' | 'ALL' | 'WARN'>('ARENA');
  const [logSearch, setLogSearch] = useState<string>('');
  const [autoScroll, setAutoScroll] = useState<boolean>(true);
  const terminalRef = useRef<HTMLDivElement | null>(null);
  const inflightConfigSaveRef = useRef<Promise<void> | null>(null);

  const hostPlatform = useMemo(() => detectHostPlatform(), []);
  const isWin = hostPlatform === 'win32';
  const stopHotkeySpaced = (status?.hotkey_label || 'Ctrl+Q').replace('+', ' + ');

  const fetchArenaStatus = useCallback(async () => {
    if (!connected) return;
    try {
      const res = await api.getArenaStatus();
      if (res?.ok) {
        _cachedArenaStatus = res;
        setArenaData(res);
        window.requestAnimationFrame(() => setHydrated(true));
      }
    } catch {
      // status polling will retry
    }
  }, [connected]);

  useEffect(() => {
    let active = true;
    let timer: number | undefined;
    const loop = async () => {
      await fetchArenaStatus();
      if (active) {
        const fast = Boolean(status.arena?.running || status.arena?.starting);
        timer = window.setTimeout(loop, fast ? 750 : 1800);
      }
    };
    void loop();
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [fetchArenaStatus, status.arena?.running, status.arena?.starting]);

  const cfg: ArenaConfig = arenaData?.config || {
    arena_mode: 'normal',
    draft_source: 'hsreplay',
    auto_battle: false,
    auto_new_ticket: false,
    auto_buy_ticket_gold: false,
    combat_strategy: isWin ? 'hsbox' : 'rule:midrange',
  };

  const undergroundEnabled = Boolean(arenaData?.capabilities?.underground_enabled ?? false);
  const autoBattleEnabled = Boolean(arenaData?.capabilities?.auto_battle_enabled ?? isWin);
  const hsboxDraftEnabled = Boolean(arenaData?.capabilities?.hsbox_draft_enabled ?? isWin);

  const effectiveArenaMode: ArenaMode = undergroundEnabled ? cfg.arena_mode : 'normal';
  const effectiveDraftSource: ArenaDraftSource =
    hsboxDraftEnabled && cfg.draft_source === 'hsbox' ? 'hsbox' : 'hsreplay';
  const effectiveAutoBattle = autoBattleEnabled ? Boolean(cfg.auto_battle) : false;

  const runner = arenaData?.runner || null;
  const pubStats = arenaData?.public_stats || null;
  const isRunning = Boolean(arenaData?.running || arenaData?.starting || status.arena?.running);
  const isAdvising = Boolean(isRunning && (arenaData?.advising_only || runner?.advising_only));
  const isActiveAuto = Boolean(isRunning && !isAdvising);
  const ladderBusy = Boolean(status.running || status.starting || status.advising);

  const needsBattleTag = effectiveAutoBattle;
  const startNameHint =
    !needsBattleTag
      ? ''
      : !playerName.trim()
        ? '开启「选牌 + 自动对战」需先填写并保存战网昵称'
        : playerName.trim() !== savedPlayerName
          ? '请先保存战网昵称'
          : '';

  const handleUpdateConfig = async (patch: Partial<ArenaConfig>) => {
    const optimistic: ArenaConfig = { ...cfg, ...patch };
    setArenaData((prev) => {
      const next = prev ? { ...prev, config: optimistic } : prev;
      if (next) _cachedArenaStatus = next;
      return next;
    });
    const task = (async () => {
      try {
        const res = await api.saveArenaConfig(patch);
        if (!res.ok) {
          message.error(res.error || '保存竞技场配置失败');
        }
        await fetchArenaStatus();
      } catch (err) {
        message.error(err instanceof Error ? err.message : '保存竞技场配置异常');
      }
    })();
    inflightConfigSaveRef.current = task;
    await task;
    if (inflightConfigSaveRef.current === task) {
      inflightConfigSaveRef.current = null;
    }
  };

  const handleRefreshPublicStats = async () => {
    setBusyAction('refresh_stats');
    try {
      const res = await api.refreshArenaStats();
      if (res.ok) {
        message.success(res.message || '已更新公开竞技场胜率库');
      } else {
        message.warning(res.error || '公开胜率接口刷新失败，将继续使用缓存或本地启发式评分');
      }
      await fetchArenaStatus();
    } catch (err) {
      message.error(err instanceof Error ? err.message : '刷新公开数据异常');
    } finally {
      setBusyAction(null);
    }
  };

  const handleRelaunchAsAdmin = async () => {
    if (!window.hsDesktop?.relaunchAsAdmin) {
      message.info('请右键应用图标，选择「以管理员身份运行」。');
      return;
    }
    const res = await window.hsDesktop.relaunchAsAdmin();
    if (!res.ok && res.error) {
      message.warning(res.error);
    }
  };

  const handleStartArena = async (advisingOnly: boolean) => {
    if (!advisingOnly && startNameHint) {
      message.warning(startNameHint);
      document.getElementById(battleTagInputId)?.focus();
      return;
    }
    setBusyAction(advisingOnly ? 'advisor' : 'start');
    try {
      if (inflightConfigSaveRef.current) {
        await inflightConfigSaveRef.current;
      }
      const res = await api.startArena({
        arena_mode: effectiveArenaMode,
        draft_source: effectiveDraftSource,
        auto_battle: effectiveAutoBattle,
        auto_new_ticket: cfg.auto_new_ticket,
        auto_buy_ticket_gold: Boolean(cfg.auto_new_ticket && cfg.auto_buy_ticket_gold),
        combat_strategy: cfg.combat_strategy,
        advising_only: advisingOnly,
      });
      if (!res.ok) {
        if (res.need_elevation && window.hsDesktop?.relaunchAsAdmin) {
          Modal.confirm({
            title: '需要管理员权限控制游戏窗口',
            content:
              res.error ||
              '检测到《炉石传说》正以管理员身份运行，需要以管理员身份重启客户端后才能发送鼠标点击。是否立即重启？',
            okText: '以管理员重启',
            cancelText: '取消',
            onOk: () => void handleRelaunchAsAdmin(),
          });
        } else {
          message.error(res.error || '启动竞技场任务失败');
        }
        return;
      }
      message.success(
        res.message ||
          (advisingOnly
            ? '已开启竞技场只读选牌助手'
            : effectiveAutoBattle
              ? '已启动竞技场自动选牌与挂机'
              : '已启动竞技场自动选牌')
      );
      await Promise.all([fetchArenaStatus(), onRefreshStatus()]);
    } catch (err) {
      message.error(err instanceof Error ? err.message : '启动竞技场任务异常');
    } finally {
      setBusyAction(null);
    }
  };

  const handleStopArena = async (mode: 'now' | 'after_game' | 'cancel_after_game' = 'now') => {
    setBusyAction(`stop_${mode}`);
    try {
      const res = await api.stopArena(mode);
      if (!res.ok) {
        message.error(res.error || '停止竞技场任务失败');
      } else {
        message.info(res.message || '已发送停止指令');
      }
      await Promise.all([fetchArenaStatus(), onRefreshStatus()]);
    } catch (err) {
      message.error(err instanceof Error ? err.message : '停止竞技场请求异常');
    } finally {
      setBusyAction(null);
    }
  };

  const unstartedServices = useMemo<LiveServiceItem[]>(() => {
    if (!connected) {
      return [{ key: 'backend', label: '本地控制后端', running: false, detail: '未连接' }];
    }
    const list: LiveServiceItem[] = [];
    for (const svc of status.live_services || []) {
      // Arena uses built-in Python RuleSearch / HSBox / SDK by default, not .NET HearthPilot fixed-deck checkpoint
      if (svc.key === 'hearthpilot' && !cfg.combat_strategy.startsWith('hearthpilot:')) continue;
      if (!svc.running) list.push(svc);
    }
    if (hostPlatform === 'darwin' && status.permissions) {
      if (!status.permissions.accessibility) {
        list.push({ key: 'perm_ax', label: 'macOS 辅助功能权限', running: false, detail: '未授权' });
      }
      if (!status.permissions.screen) {
        list.push({ key: 'perm_screen', label: 'macOS 屏幕录制权限', running: false, detail: '未授权' });
      }
    }
    return list;
  }, [connected, status.live_services, status.permissions, hostPlatform, cfg.combat_strategy]);

  const filteredLogs = useMemo(() => {
    const q = logSearch.trim().toLowerCase();
    return logs.filter((item) => {
      const text = (item.clean || item.msg || item.text || '').trim();
      if (!text || text.startsWith('环境自检')) return false;
      const lvl = (item.eff_level || item.level || 'INFO').toUpperCase();
      if (logCategory === 'ARENA') {
        const isArenaLine =
          text.includes('[竞技场]') ||
          text.includes('[竞技场建议]') ||
          text.includes('[策略推荐]') ||
          text.includes('[执行]') ||
          lvl === 'WARN' ||
          lvl === 'ERROR';
        if (!isArenaLine) return false;
      } else if (logCategory === 'WARN') {
        if (lvl !== 'WARN' && lvl !== 'ERROR') return false;
      }
      if (q && !text.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [logs, logCategory, logSearch]);

  const lastLog = filteredLogs[filteredLogs.length - 1];
  useEffect(() => {
    if (autoScroll && terminalRef.current) {
      terminalRef.current.scrollTop = terminalRef.current.scrollHeight;
    }
  }, [lastLog, filteredLogs.length, autoScroll]);

  const handleCopyLogs = async () => {
    const content = filteredLogs
      .slice(-200)
      .map((l) => `[${l.t || l.time || '--:--:--'}] [${l.level}] ${l.clean || l.msg || l.text || ''}`)
      .join('\n');
    try {
      await navigator.clipboard.writeText(content);
      message.success('已复制最近 200 条日志到剪贴板');
    } catch {
      message.error('复制失败，请手动选中复制');
    }
  };

  const arenaModeOptions = useMemo(
    () => [
      { label: '普通竞技场', value: 'normal' as ArenaMode },
      {
        label: undergroundEnabled ? '地下竞技场' : '地下竞技场（暂不开放）',
        value: 'underground' as ArenaMode,
        disabled: !undergroundEnabled,
      },
    ],
    [undergroundEnabled]
  );

  const draftSourceOptions = useMemo(
    () => [
      { label: 'HSReplay 公开数据', value: 'hsreplay' as ArenaDraftSource },
      {
        label: hsboxDraftEnabled ? '网易炉石盒子 (DOM)' : '网易炉石盒子（仅 Windows）',
        value: 'hsbox' as ArenaDraftSource,
        disabled: !hsboxDraftEnabled,
      },
    ],
    [hsboxDraftEnabled]
  );

  const scopeOptions = useMemo(
    () => [
      { label: '仅自动选完 30 张', value: 'draft_only' },
      {
        label: autoBattleEnabled ? '选牌 + 自动对战' : '选牌 + 自动对战（macOS 暂不开放）',
        value: 'full',
        disabled: !autoBattleEnabled,
      },
    ],
    [autoBattleEnabled]
  );

  const manaCurve = runner?.mana_curve || {};
  const maxCurveCount = Math.max(1, ...MANA_BINS.map((b) => Number(manaCurve[b] || 0)));
  const draftedCount = runner?.drafted_count || 0;
  const lastDecision = runner?.last_decision || null;
  const stageLabel = isRunning
    ? runner?.stage_label || status.arena?.stage_label || '运行中'
    : '就绪待机';

  return (
    <div>
      {isWin && status.is_admin === false && status.hs_elevated === true && (
        <Alert
          type="warning"
          showIcon
          style={{ marginBottom: 14, borderRadius: 12 }}
          message="检测到《炉石传说》正以管理员身份运行"
          description="受 Windows UIPI 限制，标准权限无法向管理员游戏窗口发送点击；只读选牌助手可直接使用，自动点击挂机请先以管理员重启。"
          action={
            <Button size="small" type="primary" onClick={() => void handleRelaunchAsAdmin()}>
              以管理员重启
            </Button>
          }
        />
      )}

      {ladderBusy && (
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 14, borderRadius: 12 }}
          message="天梯对战挂机或天梯只读推荐正在运行中"
          description="为防止鼠标控制冲突，启动竞技场自动选牌前请先在「天梯」页停止当前任务。"
        />
      )}

      {/* Top Telemetry + Action Dock */}
      <div className="hs-cockpit-overview">
        <div className="hs-telemetry-strip">
          <div className="hs-telemetry-grid">
            {/* Cell 1: Current Arena Stage & Hero */}
            <div className="hs-telemetry-cell">
              <div
                className="hs-telemetry-badge"
                style={{
                  background: isAdvising
                    ? 'var(--hs-emerald-soft)'
                    : isActiveAuto
                      ? 'var(--hs-accent-soft)'
                      : 'var(--hs-card-elevated)',
                  color: isAdvising
                    ? 'var(--hs-emerald)'
                    : isActiveAuto
                      ? 'var(--hs-accent)'
                      : 'var(--hs-text-muted)',
                  border: '1px solid var(--hs-shell-ring)',
                }}
              >
                {isAdvising ? <Eye size={20} weight="duotone" /> : <Crown size={20} weight="duotone" />}
              </div>
              <div style={{ minWidth: 0, flex: 1 }}>
                <div className="hs-eyebrow">竞技场阶段与职业</div>
                <div className="hs-metric-value" style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                  <span>{stageLabel}</span>
                  <Tag
                    bordered={false}
                    color={effectiveArenaMode === 'underground' ? 'purple' : 'processing'}
                    style={{ margin: 0, fontSize: 11.5 }}
                  >
                    {effectiveArenaMode === 'underground' ? '地下竞技场' : '普通竞技场'}
                  </Tag>
                  {runner?.hero_class_zh && (
                    <Tag
                      bordered={false}
                      style={{
                        margin: 0,
                        fontSize: 11.5,
                        fontWeight: 700,
                        backgroundColor: `${classColor(runner.hero_class)}22`,
                        color: classColor(runner.hero_class),
                      }}
                    >
                      {runner.hero_class_zh}
                    </Tag>
                  )}
                </div>
                <div style={{ marginTop: 3, fontSize: 12, color: 'var(--hs-text-secondary)' }}>
                  {runner?.stage_note ||
                    (effectiveAutoBattle
                      ? '全流程：选英雄 → 选牌 → 点开始对战'
                      : '仅自动选牌：选英雄 → 选满 30 张牌后停在备战页')}
                </div>
              </div>
            </div>

            {/* Cell 2: Draft Progress & Run Record */}
            <div className="hs-telemetry-cell">
              <div
                className="hs-telemetry-badge"
                style={{
                  background: 'rgba(245, 158, 11, 0.1)',
                  color: '#d97706',
                  border: '1px solid rgba(245, 158, 11, 0.2)',
                }}
              >
                <Trophy size={20} weight="duotone" />
              </div>
              <div style={{ minWidth: 0, flex: 1 }}>
                <div className="hs-eyebrow">{autoBattleEnabled ? '构筑进度与本轮战绩' : '选牌构筑进度'}</div>
                <div className="hs-metric-value">
                  {draftedCount} / 30 张
                  {autoBattleEnabled && (
                    <span
                      style={{
                        fontSize: 14,
                        fontWeight: 600,
                        marginLeft: 10,
                        color: 'var(--hs-text-secondary)',
                      }}
                    >
                      {(runner?.arena_wins || runner?.arena_losses)
                        ? `${runner.arena_wins} 胜 - ${runner.arena_losses} 负`
                        : `${runner?.matches_won ?? 0} 胜 / ${runner?.matches_played ?? 0} 场`}
                    </span>
                  )}
                </div>
                <div style={{ marginTop: 3, fontSize: 12, color: 'var(--hs-text-secondary)' }}>
                  {autoBattleEnabled
                    ? `已自动选牌 ${runner?.picks_made ?? 0} 次 · 对战完成 ${runner?.matches_played ?? 0} 场`
                    : `已自动选牌 ${runner?.picks_made ?? 0} 次 · 选满 30 张后停在备战页`}
                </div>
              </div>
            </div>

            {/* Cell 3: Draft Data Source Status */}
            <div className="hs-telemetry-cell">
              <div
                className="hs-telemetry-badge"
                style={{
                  background:
                    effectiveDraftSource === 'hsbox' || pubStats?.loaded
                      ? 'var(--hs-emerald-soft)'
                      : 'var(--hs-accent-soft)',
                  color:
                    effectiveDraftSource === 'hsbox' || pubStats?.loaded
                      ? 'var(--hs-emerald)'
                      : 'var(--hs-accent)',
                  border: '1px solid var(--hs-shell-ring)',
                }}
              >
                <Database size={20} weight="duotone" />
              </div>
              <div style={{ minWidth: 0, flex: 1 }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
                  <div className="hs-eyebrow">
                    {effectiveDraftSource === 'hsbox' ? '选牌数据源 (网易炉石盒子)' : '选牌数据源 (HSReplay 公开数据)'}
                  </div>
                  {effectiveDraftSource === 'hsreplay' && (
                    <Tooltip title="立即从公开接口重新拉取最新竞技场单卡胜率与传说组合包映射">
                      <Button
                        type="text"
                        size="small"
                        loading={busyAction === 'refresh_stats'}
                        icon={<ArrowsClockwise size={13} />}
                        onClick={() => void handleRefreshPublicStats()}
                        style={{ height: 20, padding: '0 4px', fontSize: 11.5 }}
                      >
                        刷新
                      </Button>
                    </Tooltip>
                  )}
                </div>
                <div className="hs-metric-value" style={{ fontSize: 17 }}>
                  {effectiveDraftSource === 'hsbox'
                    ? '网易炉石盒子 DOM'
                    : pubStats?.loaded
                      ? `${pubStats.card_count} 卡 · ${pubStats.package_count} 传说包`
                      : pubStats?.warming
                        ? '正在拉取公开胜率…'
                        : '本地启发式就绪'}
                </div>
                <div style={{ marginTop: 3, fontSize: 12, color: 'var(--hs-text-secondary)' }}>
                  {effectiveDraftSource === 'hsbox'
                    ? 'Windows 端通过炉石盒子 DOM / 公开接口协同选牌'
                    : pubStats?.loaded
                      ? `来源：${pubStats.source === 'network' ? '实时公开接口' : '本地 24h 缓存'}${
                          pubStats.data_source_label ? ` · ${pubStats.data_source_label}` : ''
                        }${
                          pubStats.data_arena_mode && pubStats.data_arena_mode !== effectiveArenaMode ? '（参考）' : ''
                        }${
                          pubStats.meta_period_id ? ` · 赛季 #${pubStats.meta_period_id}` : ''
                        }`
                      : '无网时自动降级本地 cards.json 评分'}
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Right Action Dock */}
        <div className="hs-action-dock">
          <div>
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                marginBottom: 10,
              }}
            >
              <span className="hs-eyebrow">
                {isAdvising ? (
                  <>
                    <Eye size={14} weight="fill" style={{ color: 'var(--hs-emerald)' }} />
                    <span style={{ color: 'var(--hs-emerald)' }}>竞技场只读选牌助手运行中</span>
                  </>
                ) : isActiveAuto ? (
                  <>
                    <Robot size={14} weight="fill" style={{ color: 'var(--hs-accent)' }} />
                    <span style={{ color: 'var(--hs-accent)' }}>
                      {effectiveAutoBattle ? '竞技场全自动挂机运行中' : '竞技场自动选牌运行中'}
                    </span>
                  </>
                ) : (
                  <span>
                    {autoBattleEnabled
                      ? '竞技场运行模式（全自动 / 只读选牌）'
                      : '竞技场选牌模式（自动选牌 / 只读选牌）'}
                  </span>
                )}
              </span>
            </div>

            {!isActiveAuto ? (
              <div className="hs-mode-btn-row">
                <button
                  type="button"
                  className="hs-mode-cta is-auto"
                  disabled={
                    Boolean(startNameHint) ||
                    isAdvising ||
                    ladderBusy ||
                    Boolean(busyAction) ||
                    !connected
                  }
                  onClick={() => void handleStartArena(false)}
                >
                  <span className="hs-mode-icon">
                    <Play size={18} weight="fill" />
                  </span>
                  <span>
                    <span className="hs-mode-title">
                      {busyAction === 'start'
                        ? '启动中…'
                        : effectiveAutoBattle
                          ? '开始竞技场挂机'
                          : '开始自动选牌'}
                    </span>
                    <span className="hs-mode-sub">
                      {effectiveAutoBattle ? '自动选牌 + 点开始对战' : '自动选英雄与 30 张牌，选完停在备战页'}
                    </span>
                  </span>
                </button>

                <button
                  type="button"
                  className={`hs-mode-cta is-hint ${isAdvising ? 'is-active' : ''}`}
                  disabled={ladderBusy || busyAction === 'start' || !connected}
                  onClick={() =>
                    isAdvising ? void handleStopArena('now') : void handleStartArena(true)
                  }
                >
                  <span className="hs-mode-icon">
                    {isAdvising ? <Stop size={18} weight="fill" /> : <Sparkle size={18} weight="fill" />}
                  </span>
                  <span>
                    <span className="hs-mode-title">
                      {busyAction === 'advisor' || busyAction === 'stop_now'
                        ? '切换中…'
                        : isAdvising
                          ? '关闭选牌助手'
                          : '只读选牌助手'}
                    </span>
                    <span className="hs-mode-sub">
                      {isAdvising ? '实时识别评分中 · 点击关闭' : '实时三选一评分 · 不点鼠标'}
                    </span>
                  </span>
                </button>
              </div>
            ) : (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
                <Button
                  danger
                  type="primary"
                  size="large"
                  loading={busyAction === 'stop_now'}
                  icon={<Stop size={17} weight="fill" />}
                  onClick={() => void handleStopArena('now')}
                  style={{ flex: 1, height: 48, fontWeight: 700, borderRadius: 11 }}
                >
                  {effectiveAutoBattle ? '立即停止竞技场' : '停止自动选牌'}
                </Button>
                {effectiveAutoBattle && (
                  <Button
                    size="large"
                    type={runner?.stop_after_game ? 'primary' : 'default'}
                    ghost={Boolean(runner?.stop_after_game)}
                    loading={
                      busyAction === 'stop_after_game' || busyAction === 'stop_cancel_after_game'
                    }
                    icon={<Timer size={17} weight="duotone" />}
                    onClick={() =>
                      void handleStopArena(
                        runner?.stop_after_game ? 'cancel_after_game' : 'after_game'
                      )
                    }
                    style={{ height: 48, borderRadius: 11, fontWeight: 600 }}
                  >
                    {runner?.stop_after_game ? '取消本局停止' : '本局后停止'}
                  </Button>
                )}
              </div>
            )}

            {!isActiveAuto && startNameHint && (
              <Button
                className="hs-start-name-hint"
                type="link"
                size="small"
                onClick={() => document.getElementById(battleTagInputId)?.focus()}
              >
                {startNameHint}
              </Button>
            )}
          </div>
        </div>
      </div>

      {/* Middle Settings Row: Left Arena Config | Right Account & Logs */}
      <div className="hs-cockpit-settings">
        <div className="hs-bezel">
          <div className="hs-bezel-inner" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
              <div className="hs-eyebrow" style={{ marginBottom: 0 }}>
                <Sword size={14} weight="bold" style={{ color: 'var(--hs-accent)' }} />
                <span>{autoBattleEnabled ? '竞技场选牌与对战参数' : '竞技场选牌配置'}</span>
              </div>
              <Tag bordered={false} color="processing" style={{ margin: 0, fontSize: 11.5 }}>
                {isWin ? 'Windows · HSReplay / 盒子 DOM' : 'macOS · 仅支持普通竞技场选牌'}
              </Tag>
            </div>

            <div
              className={hydrated ? undefined : 'hs-segmented-no-motion'}
              style={{ display: 'flex', flexDirection: 'column', gap: 10 }}
            >
              <div
                style={{
                  padding: '10px 12px',
                  borderRadius: 10,
                  background: 'var(--hs-card-elevated)',
                  border: '1px solid var(--hs-shell-ring)',
                  minWidth: 0,
                }}
              >
                <div style={{ fontSize: 12, color: 'var(--hs-text-secondary)', marginBottom: 6 }}>
                  目标竞技场模式
                </div>
                <Segmented
                  block
                  disabled={isRunning}
                  value={effectiveArenaMode}
                  onChange={(val) => {
                    if (val === 'underground' && !undergroundEnabled) return;
                    void handleUpdateConfig({ arena_mode: val as ArenaMode });
                  }}
                  options={arenaModeOptions}
                />
                {!undergroundEnabled && (
                  <div style={{ marginTop: 6, fontSize: 11.5, color: 'var(--hs-text-muted)' }}>
                    地下竞技场暂不开放，当前仅支持普通竞技场
                  </div>
                )}
              </div>

              <div
                style={{
                  padding: '10px 12px',
                  borderRadius: 10,
                  background: 'var(--hs-card-elevated)',
                  border: '1px solid var(--hs-shell-ring)',
                  minWidth: 0,
                }}
              >
                <div style={{ fontSize: 12, color: 'var(--hs-text-secondary)', marginBottom: 6 }}>
                  选牌数据源
                </div>
                <Segmented
                  block
                  disabled={isRunning}
                  value={effectiveDraftSource}
                  onChange={(val) => {
                    if (val === 'hsbox' && !hsboxDraftEnabled) return;
                    void handleUpdateConfig({ draft_source: val as ArenaDraftSource });
                  }}
                  options={draftSourceOptions}
                />
                <div style={{ marginTop: 6, fontSize: 11.5, color: 'var(--hs-text-muted)' }}>
                  {hsboxDraftEnabled
                    ? '支持 HSReplay 公开胜率接口或网易炉石盒子 DOM 辅助选牌'
                    : 'macOS 端仅支持 HSReplay 公开数据'}
                </div>
              </div>

              <div
                style={{
                  padding: '10px 12px',
                  borderRadius: 10,
                  background: 'var(--hs-card-elevated)',
                  border: '1px solid var(--hs-shell-ring)',
                  minWidth: 0,
                }}
              >
                <div style={{ fontSize: 12, color: 'var(--hs-text-secondary)', marginBottom: 6 }}>
                  自动化执行范围
                </div>
                <Segmented
                  block
                  disabled={isRunning}
                  value={effectiveAutoBattle ? 'full' : 'draft_only'}
                  onChange={(val) => {
                    if (val === 'full' && !autoBattleEnabled) return;
                    void handleUpdateConfig({ auto_battle: val === 'full' });
                  }}
                  options={scopeOptions}
                />
                {!autoBattleEnabled && (
                  <div style={{ marginTop: 6, fontSize: 11.5, color: 'var(--hs-text-muted)' }}>
                    macOS 端推理模型面向天梯训练套牌，竞技场暂不开放自动对战，选满 30 张后停在备战页
                  </div>
                )}
              </div>
            </div>

            {autoBattleEnabled && (
              <div
                style={{
                  padding: '11px 13px',
                  borderRadius: 10,
                  background: 'var(--hs-card-elevated)',
                  border: '1px solid var(--hs-shell-ring)',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 8,
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap' }}>
                  <Text strong style={{ fontSize: 12.5 }}>
                    竞技场局内出牌策略
                  </Text>
                  <Text type="secondary" style={{ fontSize: 11.5 }}>
                    运行时临时接管，不会覆盖天梯保存的训练套牌配置
                  </Text>
                </div>
                <Select
                  disabled={isRunning || !effectiveAutoBattle}
                  value={cfg.combat_strategy}
                  style={{ width: '100%' }}
                  options={
                    (arenaData?.combat_strategy_options || [
                      { key: 'hsbox', label: '网易炉石盒子（DOM / OCR 实时推荐）' },
                      { key: 'rule:midrange', label: '内置通用 · 中速控场（推荐竞技场随机构筑）' },
                      { key: 'rule:tempo', label: '内置通用 · 节奏抢先（高场攻与站场优先）' },
                      { key: 'rule:aggro', label: '内置通用 · 激进快攻（直伤与抢血优先）' },
                      { key: 'rule:control', label: '内置通用 · 稳健解场（优势交换与保血优先）' },
                    ]).map((opt) => ({ value: opt.key, label: opt.label }))
                  }
                  onChange={(val) => void handleUpdateConfig({ combat_strategy: val })}
                />
              </div>
            )}

            <div
              style={{
                padding: '10px 13px',
                borderRadius: 10,
                background: 'var(--hs-card-elevated)',
                border: '1px solid var(--hs-shell-ring)',
                display: 'flex',
                flexDirection: 'column',
                gap: 10,
              }}
            >
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 12,
                }}
              >
                <Space size={8}>
                  <Ticket size={16} weight="duotone" style={{ color: '#f59e0b' }} />
                  <div>
                    <div style={{ fontSize: 12.5, fontWeight: 600 }}>自动使用旅店通票入场</div>
                    <div style={{ fontSize: 11.5, color: 'var(--hs-text-muted)' }}>
                      {cfg.auto_new_ticket
                        ? '已开启：账号有旅店通票时自动消耗入场；0 张通票时默认安全暂停'
                        : '默认关闭以防误扣通票；遇到入场页时暂停等你手动点入场'}
                    </div>
                  </div>
                </Space>
                <Switch
                  disabled={isRunning}
                  checked={cfg.auto_new_ticket}
                  onChange={(checked) =>
                    void handleUpdateConfig({
                      auto_new_ticket: checked,
                      ...(checked ? {} : { auto_buy_ticket_gold: false }),
                    })
                  }
                />
              </div>

              <div
                style={{
                  borderTop: '1px solid var(--hs-shell-ring)',
                  paddingTop: 10,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 12,
                }}
              >
                <Space size={8}>
                  <Ticket size={16} weight="duotone" style={{ color: '#eab308' }} />
                  <div>
                    <div style={{ fontSize: 12.5, fontWeight: 600 }}>自动使用金币购买旅店通票</div>
                    <div style={{ fontSize: 11.5, color: 'var(--hs-text-muted)' }}>
                      {cfg.auto_buy_ticket_gold
                        ? `已开启：0 张通票时自动点「获取更多」并用 ${
                            effectiveArenaMode === 'underground' ? '300 / 150' : '150'
                          } 金币购票入场（绝不触碰符文石，金币不足立即停）`
                        : `默认关闭；开启后 0 张通票时自动用 ${
                            effectiveArenaMode === 'underground' ? '300 / 150' : '150'
                          } 金币买票（严禁符文石/现金）`}
                    </div>
                  </div>
                </Space>
                <Switch
                  disabled={isRunning}
                  checked={Boolean(cfg.auto_new_ticket && cfg.auto_buy_ticket_gold)}
                  onChange={(checked) =>
                    void handleUpdateConfig(
                      checked
                        ? { auto_new_ticket: true, auto_buy_ticket_gold: true }
                        : { auto_buy_ticket_gold: false }
                    )
                  }
                />
              </div>
            </div>
          </div>
        </div>

        <AccountLogSettings
          config={status.config}
          playerName={playerName}
          onPlayerNameChange={setPlayerNameDraft}
          onRefreshStatus={onRefreshStatus}
        />
      </div>

      {arenaData?.last_error && (
        <Alert
          type="error"
          showIcon
          closable
          style={{ marginBottom: 14, borderRadius: 12 }}
          message="竞技场最近一次运行提示"
          description={arenaData.last_error}
        />
      )}

      {unstartedServices.length > 0 && (
        <div className="hs-service-alert">
          <Space size={8} wrap>
            <Warning size={16} weight="fill" style={{ color: '#f59e0b' }} />
            <Text strong style={{ fontSize: 12.5 }}>
              实时检测 · {unstartedServices.length} 项服务未启动：
            </Text>
            {unstartedServices.map((svc) => (
              <Tag
                key={svc.key}
                bordered={false}
                color="warning"
                style={{ margin: 0, borderRadius: 7, fontWeight: 600, fontSize: 12 }}
              >
                {svc.label}
              </Tag>
            ))}
          </Space>
          {unstartedServices.some((s) => s.key.startsWith('perm_')) && onOpenInitPage && (
            <Button size="small" type="primary" ghost onClick={onOpenInitPage} style={{ borderRadius: 8 }}>
              检查系统授权
            </Button>
          )}
        </div>
      )}

      {/* Split Workspace: Left Draft Evaluation & Mana Curve | Right Live Terminal */}
      <div className="hs-cockpit-split">
        {/* Left: Live 3-Slot Draft Evaluation + Mana Curve + Class Tiers */}
        <div className="hs-bezel">
          <div className="hs-bezel-inner" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
              <div className="hs-eyebrow" style={{ marginBottom: 0 }}>
                <Sparkle
                  size={15}
                  weight="fill"
                  style={{ color: isAdvising ? 'var(--hs-emerald)' : 'var(--hs-accent)' }}
                />
                <span>
                  {lastDecision
                    ? PHASE_LABELS[lastDecision.phase] || '实时三选一统计协同评分'
                    : '当期竞技场公开胜率与选牌看板'}
                </span>
              </div>
              {lastDecision && (
                <Tag
                  bordered={false}
                  color={lastDecision.degraded ? 'warning' : 'success'}
                  style={{ margin: 0, fontSize: 11 }}
                >
                  {lastDecision.degraded ? '启发式兜底' : '公开胜率 + 曲线协同'}
                </Tag>
              )}
            </div>

            {/* 3-Candidate Evaluation Cards */}
            {lastDecision && lastDecision.evaluations.length > 0 ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {lastDecision.evaluations.map((ev) => {
                  const isPick = ev.chosen;
                  const isCut = lastDecision.phase === 'REDRAFT_CUT';
                  return (
                    <div
                      key={`${ev.slot}-${ev.card_id}`}
                      style={{
                        padding: '10px 13px',
                        borderRadius: 11,
                        border: isPick
                          ? `1.5px solid ${isCut ? '#f59e0b' : 'var(--hs-accent)'}`
                          : '1px solid var(--hs-shell-ring)',
                        background: isPick ? 'var(--hs-accent-soft)' : 'var(--hs-card-elevated)',
                        display: 'flex',
                        flexDirection: 'column',
                        gap: 6,
                      }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                        <Space size={8} wrap>
                          <Tag
                            bordered={false}
                            color={isPick ? (isCut ? 'warning' : 'processing') : 'default'}
                            style={{ margin: 0, fontWeight: 700 }}
                          >
                            {ev.slot + 1} 号位
                          </Tag>
                          {ev.cost != null && ev.card_type !== 'HERO' && (
                            <Tag bordered={false} color="blue" style={{ margin: 0, fontWeight: 700 }}>
                              {ev.cost} 费
                            </Tag>
                          )}
                          <Text strong style={{ fontSize: 14 }}>
                            {ev.name_zh}
                          </Text>
                          {isPick && (
                            <Tag
                              bordered={false}
                              color={isCut ? 'error' : 'success'}
                              style={{ margin: 0, fontWeight: 700, fontSize: 11 }}
                            >
                              {isCut ? '建议剔除' : '★ 最优选择'}
                            </Tag>
                          )}
                        </Space>
                        <div style={{ textAlign: 'right' }}>
                          <span
                            style={{
                              fontSize: 17,
                              fontWeight: 800,
                              fontVariantNumeric: 'tabular-nums',
                              color: isPick ? 'var(--hs-accent)' : 'var(--hs-text-primary)',
                            }}
                          >
                            {ev.final_score.toFixed(1)}
                          </span>
                          <span style={{ fontSize: 11, color: 'var(--hs-text-muted)', marginLeft: 3 }}>
                            分
                          </span>
                        </div>
                      </div>

                      <div
                        style={{
                          display: 'flex',
                          flexWrap: 'wrap',
                          gap: 10,
                          fontSize: 11.5,
                          color: 'var(--hs-text-secondary)',
                        }}
                      >
                        <span>
                          {ev.win_rate_metric === 'class'
                            ? '校正胜率：'
                            : ev.win_rate_metric === 'deck'
                              ? '套牌胜率：'
                              : '抽到胜率：'}
                          <strong>
                            {ev.base_winrate != null ? `${ev.base_winrate.toFixed(1)}%` : '启发式'}
                          </strong>
                          {ev.sample_games > 0
                            ? ` (${ev.sample_games.toLocaleString()} ${ev.win_rate_metric === 'class' ? '单卡样本' : '局'})`
                            : ''}
                          {ev.data_source_note ? ` · ${ev.data_source_note}` : ''}
                        </span>
                        {ev.base_score != null && ev.package_score != null && (
                          <span>
                            主卡基准：<strong>{ev.base_score.toFixed(1)}</strong>
                          </span>
                        )}
                        {ev.package_score != null && (
                          <span>
                            组合包均分：<strong>{ev.package_score.toFixed(1)}</strong>
                          </span>
                        )}
                        {ev.curve_delta !== 0 && (
                          <span>
                            曲线修正：
                            <strong style={{ color: ev.curve_delta > 0 ? 'var(--hs-emerald)' : '#f59e0b' }}>
                              {ev.curve_delta > 0 ? `+${ev.curve_delta.toFixed(1)}` : ev.curve_delta.toFixed(1)}
                            </strong>
                          </span>
                        )}
                        {ev.synergy_delta !== 0 && (
                          <span>
                            {ev.package_score != null ? '组合修正：' : '协同修正：'}
                            <strong style={{ color: ev.synergy_delta > 0 ? 'var(--hs-emerald)' : '#f59e0b' }}>
                              {ev.synergy_delta > 0 ? `+${ev.synergy_delta.toFixed(1)}` : ev.synergy_delta.toFixed(1)}
                            </strong>
                          </span>
                        )}
                      </div>

                      {ev.package_cards && ev.package_cards.length > 0 && (
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap', marginTop: 2 }}>
                          <Stack size={13} style={{ color: 'var(--hs-text-muted)' }} />
                          <Text type="secondary" style={{ fontSize: 11.5 }}>
                            传说包捆绑：
                          </Text>
                          {ev.package_cards.map((pkg, pIdx) => (
                            <Tag
                              key={`${pkg.card_id}-${pIdx}`}
                              bordered={false}
                              style={{ margin: 0, fontSize: 11, borderRadius: 6 }}
                            >
                              {pkg.cost != null ? `${pkg.cost}费 ` : ''}
                              {pkg.name_zh}
                            </Tag>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            ) : (
              /* Idle View: Live 11-Class Public Arena Winrate Tier Chart */
              <div
                style={{
                  padding: '12px 14px',
                  borderRadius: 11,
                  background: 'var(--hs-card-elevated)',
                  border: '1px solid var(--hs-shell-ring)',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
                  <Text strong style={{ fontSize: 12.5 }}>
                    当期 11 职业公开竞技场校正胜率梯队
                    {pubStats?.data_source_label ? `（${pubStats.data_source_label}）` : '（选英雄依据）'}
                  </Text>
                  <Text type="secondary" style={{ fontSize: 11.5 }}>
                    {pubStats?.updated_at ? `更新于 ${pubStats.updated_at.slice(5, 16).replace('T', ' ')}` : '等待同步'}
                  </Text>
                </div>
                {pubStats?.class_tiers && pubStats.class_tiers.length > 0 ? (
                  <div
                    style={{
                      display: 'grid',
                      gridTemplateColumns: 'repeat(auto-fill, minmax(145px, 1fr))',
                      gap: 7,
                    }}
                  >
                    {pubStats.class_tiers.map((tier) => (
                      <div
                        key={tier.hero_class}
                        style={{
                          padding: '6px 9px',
                          borderRadius: 8,
                          border: '1px solid var(--hs-shell-ring)',
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                          fontSize: 12,
                        }}
                      >
                        <Space size={6}>
                          <span
                            style={{
                              width: 8,
                              height: 8,
                              borderRadius: '50%',
                              display: 'inline-block',
                              backgroundColor: classColor(tier.hero_class),
                            }}
                          />
                          <span style={{ fontWeight: 600 }}>
                            #{tier.rank} {tier.name_zh}
                          </span>
                        </Space>
                        <span
                          style={{
                            fontVariantNumeric: 'tabular-nums',
                            fontWeight: 700,
                            color: tier.win_rate >= 50 ? 'var(--hs-emerald)' : 'var(--hs-text-secondary)',
                          }}
                        >
                          {tier.win_rate.toFixed(1)}%
                        </span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    进入炉石竞技场「选择英雄」或「三选一选牌」界面后，此处将实时展示三张候选卡的公开胜率、传说组合包与法力曲线评分对比。
                  </Text>
                )}
              </div>
            )}

            {/* Drafted Deck Mana Curve & Card List */}
            <div
              style={{
                padding: '12px 14px',
                borderRadius: 11,
                background: 'var(--hs-card-elevated)',
                border: '1px solid var(--hs-shell-ring)',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
                <Space size={6}>
                  <ChartBar size={14} weight="bold" style={{ color: 'var(--hs-accent)' }} />
                  <Text strong style={{ fontSize: 12.5 }}>
                    已选套牌法力曲线 ({draftedCount} / 30)
                  </Text>
                </Space>
                {runner?.draft_mode_log && (
                  <Tag bordered={false} style={{ margin: 0, fontSize: 11 }}>
                    {runner.draft_mode_log}
                  </Tag>
                )}
              </div>

              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(8, 1fr)',
                  gap: 6,
                  alignItems: 'end',
                  height: 78,
                  paddingTop: 10,
                }}
              >
                {MANA_BINS.map((bin) => {
                  const cnt = Number(manaCurve[bin] || 0);
                  const pct = cnt > 0 ? Math.max(14, Math.round((cnt / maxCurveCount) * 46)) : 4;
                  return (
                    <div
                      key={bin}
                      style={{
                        display: 'flex',
                        flexDirection: 'column',
                        alignItems: 'center',
                        gap: 4,
                      }}
                    >
                      <span style={{ fontSize: 11, fontWeight: 700, color: cnt > 0 ? 'var(--hs-text-primary)' : 'var(--hs-text-muted)' }}>
                        {cnt}
                      </span>
                      <div
                        style={{
                          width: '72%',
                          height: pct,
                          borderRadius: 5,
                          background: cnt > 0 ? 'var(--hs-accent)' : 'var(--hs-shell-ring)',
                          transition: 'height 0.2s ease',
                        }}
                      />
                      <span style={{ fontSize: 11, color: 'var(--hs-text-muted)' }}>{bin}费</span>
                    </div>
                  );
                })}
              </div>

              {runner?.deck_rows && runner.deck_rows.length > 0 && (
                <div
                  style={{
                    marginTop: 10,
                    maxHeight: 132,
                    overflowY: 'auto',
                    display: 'flex',
                    flexWrap: 'wrap',
                    gap: 5,
                  }}
                >
                  {runner.deck_rows.map((row) => (
                    <Tag
                      key={row.card_id}
                      bordered={false}
                      color={row.rarity === 'LEGENDARY' ? 'gold' : 'default'}
                      style={{ margin: 0, fontSize: 11.5, borderRadius: 6 }}
                    >
                      <span style={{ fontWeight: 700, marginRight: 4 }}>{row.cost}费</span>
                      <span>{row.name_zh}</span>
                      {row.count > 1 && <span style={{ marginLeft: 4, fontWeight: 700 }}>×{row.count}</span>}
                    </Tag>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Right: Live Execution Terminal */}
        <div className="hs-bezel">
          <div className="hs-bezel-inner">
            <div
              style={{
                display: 'flex',
                flexWrap: 'wrap',
                justifyContent: 'space-between',
                alignItems: 'center',
                gap: 8,
                marginBottom: 12,
              }}
            >
              <div className="hs-eyebrow" style={{ marginBottom: 0 }}>
                <TerminalWindow size={15} weight="bold" />
                <span>竞技场执行日志 ({filteredLogs.length})</span>
              </div>

              <Space size={6} wrap>
                <Segmented
                  size="small"
                  value={logCategory}
                  onChange={(v) => setLogCategory(v as typeof logCategory)}
                  options={[
                    { label: '竞技场', value: 'ARENA' },
                    { label: '全部', value: 'ALL' },
                    { label: '告警', value: 'WARN' },
                  ]}
                />
                <Input
                  size="small"
                  allowClear
                  prefix={<MagnifyingGlass size={13} />}
                  placeholder="搜索…"
                  value={logSearch}
                  onChange={(e) => setLogSearch(e.target.value)}
                  style={{ width: 120, borderRadius: 7 }}
                />
                <Tooltip title="自动滚动到底部">
                  <Switch
                    size="small"
                    checked={autoScroll}
                    onChange={setAutoScroll}
                    checkedChildren="跟随"
                    unCheckedChildren="暂停"
                  />
                </Tooltip>
                <Tooltip title="复制最近日志">
                  <Button size="small" icon={<Copy size={13} />} onClick={() => void handleCopyLogs()} />
                </Tooltip>
                <Button size="small" type="text" onClick={onClearLocalLogs}>
                  清屏
                </Button>
              </Space>
            </div>

            <div className="hs-terminal" ref={terminalRef}>
              {filteredLogs.length === 0 ? (
                <div
                  style={{
                    height: '100%',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    color: 'var(--hs-text-muted)',
                  }}
                >
                  暂无竞技场执行日志
                </div>
              ) : (
                filteredLogs.slice(-450).map((entry, idx) => {
                  const text = entry.clean || entry.msg || entry.text || '';
                  const ts = entry.t || entry.time || entry.ts || '--:--:--';
                  const lvl = (entry.eff_level || entry.level || 'INFO').toUpperCase();
                  const isStrategy =
                    text.includes('[策略推荐]') || text.includes('[竞技场建议]');
                  const isExec = !isStrategy && text.includes('[执行]');
                  const rowCls = isStrategy
                    ? 'is-strategy'
                    : lvl === 'ERROR'
                      ? 'is-error'
                      : lvl === 'WARN'
                        ? 'is-warn'
                        : isExec
                          ? 'is-exec'
                          : '';

                  return (
                    <div key={entry.seq ?? `${idx}-${ts}`} className={`hs-log-row ${rowCls}`}>
                      <span style={{ color: 'var(--hs-text-muted)', flexShrink: 0 }}>{ts}</span>
                      <span
                        style={{
                          flexShrink: 0,
                          minWidth: 38,
                          fontWeight: 600,
                          color:
                            lvl === 'ERROR'
                              ? '#ef4444'
                              : lvl === 'WARN'
                                ? '#f59e0b'
                                : isStrategy
                                  ? 'var(--hs-accent)'
                                  : 'var(--hs-text-secondary)',
                        }}
                      >
                        {isStrategy ? 'PICK' : lvl === 'INFO' ? 'EXEC' : lvl}
                      </span>
                      <span style={{ flex: 1 }}>{text}</span>
                    </div>
                  );
                })
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Footer Hint */}
      <div
        style={{
          marginTop: 12,
          display: 'flex',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: 8,
          fontSize: 11.5,
          color: 'var(--hs-text-muted)',
          paddingInline: 4,
        }}
      >
        <Space size={6}>
          <CheckCircle size={13.5} weight="fill" style={{ color: 'var(--hs-emerald)' }} />
          <span>
            {effectiveDraftSource === 'hsbox'
              ? '网易炉石盒子 DOM + HSReplay 公开数据 · 视觉日志双通道感知 (Arena.log + OCR)'
              : '普通竞技场选牌 · HSReplay 公开数据 + 本地 24h 缓存 · 视觉日志双通道感知 (Arena.log + OCR)'}
          </span>
        </Space>
        <Space size={6}>
          <ShieldWarning size={13.5} />
          <span>随时按 {stopHotkeySpaced} 全局急停接管鼠标</span>
        </Space>
      </div>
    </div>
  );
};
