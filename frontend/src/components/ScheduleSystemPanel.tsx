import React, { useEffect, useRef, useState } from 'react';
import {
  Alert,
  App as AntdApp,
  Button,
  Checkbox,
  Col,
  DatePicker,
  Divider,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Row,
  Select,
  Space,
  Tag,
  Tooltip,
  Typography,
} from 'antd';
import dayjs, { type Dayjs } from 'dayjs';
import {
  ArrowCounterClockwise,
  CalendarCheck,
  CheckCircle,
  Cpu,
  FloppyDisk,
  FolderOpen,
  GitBranch,
  Hammer,
  PlugsConnected,
  Trash,
  UploadSimple,
} from '@phosphor-icons/react';
import { api, detectHostPlatform } from '../api';
import { ExternalStrategyModal } from './ExternalStrategyModal';
import {
  inferDeckClass,
  type CustomPilotEngineItem,
  type HearthPilotEndpointInfo,
  type StatusSnapshot,
} from '../types';

const { Text, Title } = Typography;

interface ScheduleSystemPanelProps {
  status: StatusSnapshot | null;
  pilotInfo: HearthPilotEndpointInfo | null;
  onRefreshStatus: () => Promise<void>;
  onRefreshPilot: () => Promise<void>;
}

export const ScheduleSystemPanel: React.FC<ScheduleSystemPanelProps> = ({
  status,
  pilotInfo,
  onRefreshStatus,
  onRefreshPilot,
}) => {
  const { message } = AntdApp.useApp();
  const isWin = detectHostPlatform() === 'win32';

  // 1. Scheduled Task
  const [schedStart, setSchedStart] = useState<Dayjs | null>(() => dayjs().add(15, 'minute'));
  const [schedEnd, setSchedEnd] = useState<Dayjs | null>(() => dayjs().add(3, 'hour'));
  const [schedDeck, setSchedDeck] = useState<string>(status?.strategy?.key || '');
  const [savingSched, setSavingSched] = useState(false);

  // 2. Account & Hearthstone Log Dir Config
  const [playerName, setPlayerName] = useState(status?.config?.name || '');
  const [logRoot, setLogRoot] = useState(status?.config?.log_root || '');
  const [savingCfg, setSavingCfg] = useState(false);
  const [checkingLog, setCheckingLog] = useState(false);

  // 3. HearthPilot Engine Config
  const [hpPilotRoot, setHpPilotRoot] = useState<string>(pilotInfo?.config?.pilot_root || '');
  const [hpDevice, setHpDevice] = useState<string>(pilotInfo?.config?.device || 'auto');
  const [hpCheckpoint, setHpCheckpoint] = useState<string>(pilotInfo?.config?.checkpoint || '');
  const [hpEvTop, setHpEvTop] = useState<number>(pilotInfo?.config?.ev_rerank_top ?? 4);
  const [savingHp, setSavingHp] = useState(false);

  // 4. Custom HearthPilot Engine Manager (ZIP upload / Git clone)
  const [zipModalOpen, setZipModalOpen] = useState(false);
  const [zipFile, setZipFile] = useState<File | null>(null);
  const [zipCustomName, setZipCustomName] = useState('');
  const [zipAutoBuild, setZipAutoBuild] = useState(true);
  const [zipActivate, setZipActivate] = useState(true);
  const [zipBusy, setZipBusy] = useState(false);
  const zipInputRef = useRef<HTMLInputElement | null>(null);

  const [gitModalOpen, setGitModalOpen] = useState(false);
  const [gitUrl, setGitUrl] = useState('');
  const [gitBranch, setGitBranch] = useState('');
  const [gitCustomName, setGitCustomName] = useState('');
  const [gitAutoBuild, setGitAutoBuild] = useState(true);
  const [gitActivate, setGitActivate] = useState(true);
  const [gitBusy, setGitBusy] = useState(false);

  const [engineBusyId, setEngineBusyId] = useState('');
  const [extModalOpen, setExtModalOpen] = useState(false);
  const customEngines: CustomPilotEngineItem[] = pilotInfo?.custom_engines || [];
  const externalPluginCount = (status?.strategy_options || []).filter(
    (o) => o.key.startsWith('ext:') || o.key.startsWith('http:')
  ).length;
  const activeStrategyKey = status?.strategy?.key || '';
  const isAutomationBusy = Boolean(status?.running || status?.starting || status?.advising);

  const cfgInitRef = useRef(Boolean(status));
  useEffect(() => {
    if (!status) return;
    if (!schedDeck && status.strategy?.key) {
      setSchedDeck(status.strategy.key);
    }
    const serverName = status.config?.name || '';
    const serverLogRoot = status.config?.log_root || '';
    if (!cfgInitRef.current) {
      cfgInitRef.current = true;
      setPlayerName(serverName);
      setLogRoot(serverLogRoot);
    } else {
      setPlayerName((prev) => (prev ? prev : serverName));
      setLogRoot((prev) => (prev ? prev : serverLogRoot));
    }
  }, [status, schedDeck]);

  useEffect(() => {
    void onRefreshPilot();
  }, [onRefreshPilot]);

  const lastPilotSyncKeyRef = useRef<string>('');
  useEffect(() => {
    if (!pilotInfo) return;
    const key = [
      pilotInfo.config?.pilot_root || '',
      pilotInfo.config?.checkpoint || '',
      pilotInfo.config?.device || 'auto',
      String(pilotInfo.config?.ev_rerank_top ?? 4),
    ].join('|');
    if (key === lastPilotSyncKeyRef.current) return;
    lastPilotSyncKeyRef.current = key;
    setHpPilotRoot(pilotInfo.config?.pilot_root || '');
    setHpDevice(pilotInfo.config?.device || 'auto');
    setHpCheckpoint(pilotInfo.config?.checkpoint || '');
    setHpEvTop(pilotInfo.config?.ev_rerank_top ?? 4);
  }, [pilotInfo]);

  const strategyOptions = status?.strategy_options || [];

  const applySchedulePreset = (mode: 'in30m' | 'tonight' | '2hours') => {
    const now = dayjs();
    if (mode === 'in30m') {
      setSchedStart(now.add(30, 'minute').second(0));
      setSchedEnd(now.add(3, 'hour').add(30, 'minute').second(0));
    } else if (mode === '2hours') {
      setSchedStart(now.add(2, 'minute').second(0));
      setSchedEnd(now.add(2, 'hour').add(2, 'minute').second(0));
    } else {
      const midnight =
        now.hour() < 5
          ? now.add(5, 'minute').second(0)
          : now.add(1, 'day').hour(0).minute(5).second(0);
      const morning = midnight.hour(6).minute(30).second(0);
      setSchedStart(midnight);
      setSchedEnd(morning);
    }
  };

  const handleSaveSchedule = async () => {
    if (!schedStart) {
      message.warning('请选择计划开始时间');
      return;
    }
    if (!schedDeck) {
      message.warning('请选择定时任务的推荐来源或训练套牌');
      return;
    }
    setSavingSched(true);
    try {
      const startIso = schedStart.format('YYYY-MM-DDTHH:mm:ss');
      const endIso = schedEnd ? schedEnd.format('YYYY-MM-DDTHH:mm:ss') : null;
      const res = await api.setSchedule(startIso, endIso, schedDeck);
      if (!res.ok) {
        message.error(res.error || '设置定时任务失败');
      } else {
        message.success(res.message || '定时挂机计划已启用');
        await onRefreshStatus();
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : '定时请求异常');
    } finally {
      setSavingSched(false);
    }
  };

  const handleCancelSchedule = async () => {
    setSavingSched(true);
    try {
      const res = await api.cancelSchedule();
      if (!res.ok) {
        message.error(res.error || '取消定时任务失败');
      } else {
        message.info(res.message || '已取消当前定时任务');
        await onRefreshStatus();
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : '取消失败');
    } finally {
      setSavingSched(false);
    }
  };

  const handleCheckLogDir = async () => {
    setCheckingLog(true);
    try {
      const res = await api.checkLog(logRoot);
      const passed =
        res.ok !== undefined
          ? Boolean(res.ok)
          : Boolean(res.exists && (res.power_log_found || res.power_log || res.session));
      if (!passed) {
        message.warning(res.error || res.message || '日志目录校验未通过');
      } else {
        message.success(res.message || '炉石日志目录有效，Power.log 可正常读取');
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : '校验异常');
    } finally {
      setCheckingLog(false);
    }
  };

  const handleSaveConfig = async () => {
    setSavingCfg(true);
    try {
      const res = await api.saveConfig(playerName, logRoot);
      if (!res.ok) {
        message.error(res.error || '保存账号与日志配置失败');
      } else {
        message.success(res.message || '基础配置已保存');
        await onRefreshStatus();
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : '保存异常');
    } finally {
      setSavingCfg(false);
    }
  };

  const handlePickPilotRoot = async () => {
    if (!window.hsDesktop?.pickDirectory) return;
    try {
      const defaultPath = hpPilotRoot.trim() || pilotInfo?.environment?.pilot_root || '';
      const picked = await window.hsDesktop.pickDirectory(
        '选择自定义 HearthPilot / 魔改引擎目录',
        defaultPath
      );
      if (picked) {
        setHpPilotRoot(picked);
      }
    } catch {
      // user canceled
    }
  };

  const handleOpenPath = async (dirPath: string) => {
    const target = String(dirPath || '').trim();
    if (!target || !window.hsDesktop?.openPath) return;
    const res = await window.hsDesktop.openPath(target);
    if (!res.ok) {
      message.error(res.error || '打开目录失败');
    }
  };

  const handleSelectExternalStrategy = async (strategyKey: string) => {
    try {
      const res = await api.saveStrategy(strategyKey);
      if (!res.ok) {
        message.error(res.error || '启用外部策略失败');
        return;
      }
      message.success('已启用所选外部策略，可在作战中枢直接使用');
      await onRefreshStatus();
    } catch (err) {
      message.error(err instanceof Error ? err.message : '启用外部策略异常');
    }
  };

  const handleSaveHearthPilot = async (overridePilotRoot?: string) => {
    setSavingHp(true);
    try {
      const nextPilotRoot =
        overridePilotRoot !== undefined ? overridePilotRoot.trim() : hpPilotRoot.trim();
      const res = (await api.saveHearthPilot({
        pilot_root: nextPilotRoot,
        device: hpDevice,
        checkpoint: hpCheckpoint,
        ev_rerank_top: hpEvTop,
        reload: true,
      })) as {
        ok: boolean;
        message?: string;
        error?: string;
        config?: { pilot_root?: string; checkpoint?: string; device?: string; ev_rerank_top?: number };
      };
      if (!res.ok) {
        message.error(res.error || '更新推理引擎配置失败');
      } else {
        if (res.config) {
          setHpPilotRoot(res.config.pilot_root || '');
          setHpCheckpoint(res.config.checkpoint || '');
          setHpDevice(res.config.device || 'auto');
          setHpEvTop(res.config.ev_rerank_top ?? 4);
        }
        message.success(res.message || 'HearthPilot 推理配置已保存并热重载');
        await Promise.all([onRefreshPilot(), onRefreshStatus()]);
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : '更新失败');
    } finally {
      setSavingHp(false);
    }
  };

  const handleConfirmZipImport = async () => {
    if (!zipFile) {
      message.warning('请先选择魔改 HearthPilot 源码或完整包的 .zip 压缩包');
      return;
    }
    setZipBusy(true);
    try {
      const res = await api.importCustomPilotZip(zipFile, {
        name: zipCustomName.trim(),
        auto_build: zipAutoBuild,
        activate: zipActivate,
      });
      if (!res.ok) {
        message.error(res.error || '导入魔改引擎失败');
        return;
      }
      if (res.build_warning) {
        message.warning(res.message || res.build_warning, 8);
      } else {
        message.success(res.message || '魔改 HearthPilot 引擎导入成功');
      }
      setZipModalOpen(false);
      setZipFile(null);
      setZipCustomName('');
      await Promise.all([onRefreshPilot(), onRefreshStatus()]);
    } catch (err) {
      message.error(err instanceof Error ? err.message : '导入魔改引擎异常');
    } finally {
      setZipBusy(false);
    }
  };

  const handleConfirmGitClone = async () => {
    if (!gitUrl.trim()) {
      message.warning('请先填入魔改 HearthPilot 的 Git 仓库链接');
      return;
    }
    setGitBusy(true);
    try {
      const res = await api.cloneCustomPilotGit({
        url: gitUrl.trim(),
        branch: gitBranch.trim(),
        name: gitCustomName.trim(),
        auto_build: gitAutoBuild,
        activate: gitActivate,
      });
      if (!res.ok) {
        message.error(res.error || '从 Git 拉取魔改引擎失败');
        return;
      }
      if (res.build_warning) {
        message.warning(res.message || res.build_warning, 8);
      } else {
        message.success(res.message || '已拉取并启用魔改 HearthPilot 引擎');
      }
      setGitModalOpen(false);
      setGitUrl('');
      setGitBranch('');
      setGitCustomName('');
      await Promise.all([onRefreshPilot(), onRefreshStatus()]);
    } catch (err) {
      message.error(err instanceof Error ? err.message : '拉取魔改引擎异常');
    } finally {
      setGitBusy(false);
    }
  };

  const handleActivateCustomEngine = async (engineId: string) => {
    setEngineBusyId(engineId || '__builtin__');
    try {
      const res = await api.activateCustomPilotEngine(engineId);
      if (!res.ok) {
        message.error(res.error || '切换引擎失败');
        return;
      }
      message.success(res.message || (engineId ? '已切换至所选魔改引擎' : '已恢复内置官方 HearthPilot 引擎'));
      await Promise.all([onRefreshPilot(), onRefreshStatus()]);
    } catch (err) {
      message.error(err instanceof Error ? err.message : '切换引擎异常');
    } finally {
      setEngineBusyId('');
    }
  };

  const handleBuildCustomEngine = async (eng: CustomPilotEngineItem) => {
    setEngineBusyId(eng.id);
    try {
      const res = await api.buildCustomPilotEngine(eng.id);
      if (!res.ok) {
        message.error(res.error || '编译 Experiment.dll 失败', 8);
        return;
      }
      message.success(res.message || `「${eng.name}」Experiment.dll 编译完成`);
      await Promise.all([onRefreshPilot(), onRefreshStatus()]);
    } catch (err) {
      message.error(err instanceof Error ? err.message : '编译请求异常');
    } finally {
      setEngineBusyId('');
    }
  };

  const handleDeleteCustomEngine = async (eng: CustomPilotEngineItem) => {
    setEngineBusyId(eng.id);
    try {
      const res = await api.deleteCustomPilotEngine(eng.id);
      if (!res.ok) {
        message.error(res.error || '移除魔改引擎失败');
        return;
      }
      message.success(res.message || `已移除自定义引擎「${eng.name}」`);
      await Promise.all([onRefreshPilot(), onRefreshStatus()]);
    } catch (err) {
      message.error(err instanceof Error ? err.message : '移除请求异常');
    } finally {
      setEngineBusyId('');
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <Row gutter={[18, 18]}>
        {/* Left: Scheduled Automation + caffeinate Guard */}
        <Col xs={24} lg={12}>
          <div className="hs-bezel" style={{ height: '100%' }}>
            <div className="hs-bezel-inner">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div>
                  <div className="hs-eyebrow">
                    <CalendarCheck size={14} weight="bold" />
                    <span>
                      {isWin
                        ? '无人值守定时挂机（支持预约窗口自动启停）'
                        : '无人值守定时挂机（自动挂载 macOS caffeinate 防休眠）'}
                    </span>
                  </div>
                  <Title level={5} style={{ margin: '4px 0 0' }}>
                    预约自动开挂与本局打完优雅停机窗口
                  </Title>
                </div>
                <Space size={6}>
                  <Button size="small" onClick={() => applySchedulePreset('2hours')}>
                    2分钟后挂2小时
                  </Button>
                  <Button size="small" onClick={() => applySchedulePreset('in30m')}>
                    +30分钟
                  </Button>
                  <Button size="small" onClick={() => applySchedulePreset('tonight')}>
                    今晚通宵
                  </Button>
                </Space>
              </div>

              {status?.schedule_start && (
                <Alert
                  type="info"
                  showIcon
                  style={{ marginTop: 14, borderRadius: 10 }}
                  message={
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span>
                        已激活计划：<strong>{status.schedule_start.replace('T', ' ')}</strong>
                        {status.schedule_end
                          ? ` 至 ${status.schedule_end.replace('T', ' ')}（到点打完当局停）`
                          : '（不设结束时间）'}
                      </span>
                      <Button
                        size="small"
                        danger
                        icon={<Trash size={13} />}
                        loading={savingSched}
                        onClick={handleCancelSchedule}
                      >
                        取消计划
                      </Button>
                    </div>
                  }
                />
              )}

              <Row gutter={[12, 12]} style={{ marginTop: 16 }}>
                <Col xs={24} sm={12}>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    计划启动时间
                  </Text>
                  <DatePicker
                    showTime
                    style={{ width: '100%', marginTop: 4 }}
                    value={schedStart}
                    onChange={setSchedStart}
                    format="YYYY-MM-DD HH:mm:ss"
                  />
                </Col>
                <Col xs={24} sm={12}>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    计划停止时间（留空则一直挂机）
                  </Text>
                  <DatePicker
                    showTime
                    allowClear
                    style={{ width: '100%', marginTop: 4 }}
                    value={schedEnd}
                    onChange={setSchedEnd}
                    format="YYYY-MM-DD HH:mm:ss"
                  />
                </Col>
                <Col span={24}>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    定时推荐来源或训练套牌
                  </Text>
                  <Select
                    showSearch
                    style={{ width: '100%', marginTop: 4 }}
                    value={schedDeck || undefined}
                    onChange={setSchedDeck}
                    placeholder="选择盒子或 HearthPilot 训练套牌"
                    options={strategyOptions.map((opt) => {
                      if (opt.key === 'hsbox') {
                      const boxLabel =
                        status?.box_dom?.enabled === false ? '盒子 OCR' : '盒子 DOM';
                      return { value: opt.key, label: `炉石盒子（当前：${boxLabel}）` };
                    }
                      const cls = inferDeckClass(opt.key);
                      const clean = opt.label.replace(/^HearthPilot\s*·\s*/, '').trim();
                      return {
                        value: opt.key,
                        label: `[${cls.name}] ${clean}`,
                      };
                    })}
                  />
                </Col>
              </Row>

              <div style={{ marginTop: 18, display: 'flex', justifyContent: 'flex-end' }}>
                <Button
                  type="primary"
                  loading={savingSched}
                  icon={<CalendarCheck size={16} />}
                  onClick={handleSaveSchedule}
                >
                  保存并启用定时计划
                </Button>
              </div>
            </div>
          </div>
        </Col>

        {/* Right: Battle.net Player Name, Log Root & HearthPilot Engine */}
        <Col xs={24} lg={12}>
          <div className="hs-bezel" style={{ height: '100%' }}>
            <div className="hs-bezel-inner">
              <div className="hs-eyebrow">
                <Cpu size={14} weight="bold" />
                <span>策略层与账号日志路径（解耦热插拔升级架构）</span>
              </div>
              <Title level={5} style={{ margin: '4px 0 12px' }}>
                战网识别信息 & HearthPilot 神经网络引擎
              </Title>

              <Row gutter={[12, 10]}>
                <Col xs={24} sm={9}>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    战网昵称（含 #编号，可自动识别）
                  </Text>
                  <Input
                    style={{ marginTop: 4 }}
                    placeholder="例如：Player#51234"
                    value={playerName}
                    onChange={(e) => setPlayerName(e.target.value)}
                  />
                </Col>
                <Col xs={24} sm={15}>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    {isWin ? '炉石传说 Logs 目录' : 'macOS 炉石传说 Logs 目录'}
                  </Text>
                  <Space.Compact style={{ width: '100%', marginTop: 4 }}>
                    <Input
                      placeholder={
                        isWin
                          ? 'C:\\Program Files (x86)\\Hearthstone\\Logs'
                          : '/Applications/Hearthstone/Logs'
                      }
                      value={logRoot}
                      onChange={(e) => setLogRoot(e.target.value)}
                    />
                    <Button
                      loading={checkingLog}
                      icon={<FolderOpen size={14} />}
                      onClick={handleCheckLogDir}
                    >
                      校验
                    </Button>
                  </Space.Compact>
                </Col>
              </Row>

              <div style={{ marginTop: 10, display: 'flex', justifyContent: 'flex-end' }}>
                <Button
                  size="small"
                  type="primary"
                  ghost
                  loading={savingCfg}
                  icon={<FloppyDisk size={14} />}
                  onClick={handleSaveConfig}
                >
                  保存日志路径配置
                </Button>
              </div>

              <Divider style={{ margin: '14px 0' }} />

              <div style={{ marginBottom: 12 }}>
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    flexWrap: 'wrap',
                    gap: 8,
                  }}
                >
                  <Space size={6} wrap>
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      HearthPilot 引擎源码（默认保留内置官方版）
                    </Text>
                    <Tag
                      color={pilotInfo?.environment?.is_custom_pilot_root ? 'purple' : 'blue'}
                      style={{ margin: 0, fontSize: 11 }}
                    >
                      {pilotInfo?.environment?.is_custom_pilot_root ? '自定义魔改引擎' : '内置官方引擎'}
                    </Tag>
                  </Space>
                  <Space size={6} wrap>
                    <Button
                      size="small"
                      icon={<UploadSimple size={13} />}
                      onClick={() => {
                        setZipFile(null);
                        setZipCustomName('');
                        setZipAutoBuild(true);
                        setZipActivate(true);
                        setZipModalOpen(true);
                      }}
                    >
                      上传魔改引擎 (.zip)
                    </Button>
                    <Button
                      size="small"
                      icon={<GitBranch size={13} />}
                      onClick={() => {
                        setGitUrl('');
                        setGitBranch('');
                        setGitCustomName('');
                        setGitAutoBuild(true);
                        setGitActivate(true);
                        setGitModalOpen(true);
                      }}
                    >
                      Git 拉取魔改
                    </Button>
                  </Space>
                </div>
                <Space.Compact style={{ width: '100%', marginTop: 6 }}>
                  <Input
                    placeholder="留空 = 使用内置官方 HearthPilot（或手选本地魔改目录）"
                    value={hpPilotRoot}
                    onChange={(e) => setHpPilotRoot(e.target.value)}
                  />
                  {window.hsDesktop?.pickDirectory && (
                    <Tooltip title="选择本地魔改引擎文件夹">
                      <Button icon={<FolderOpen size={14} />} onClick={handlePickPilotRoot}>
                        浏览
                      </Button>
                    </Tooltip>
                  )}
                  {window.hsDesktop?.openPath && (hpPilotRoot || pilotInfo?.environment?.pilot_root) && (
                    <Tooltip
                      title={`在访达 / 资源管理器中打开：${hpPilotRoot || pilotInfo?.environment?.pilot_root}`}
                    >
                      <Button
                        onClick={() =>
                          void handleOpenPath(hpPilotRoot || pilotInfo?.environment?.pilot_root || '')
                        }
                      >
                        打开目录
                      </Button>
                    </Tooltip>
                  )}
                  {(hpPilotRoot || pilotInfo?.environment?.is_custom_pilot_root) && (
                    <Button
                      icon={<ArrowCounterClockwise size={13} />}
                      onClick={() => {
                        setHpPilotRoot('');
                        void handleSaveHearthPilot('');
                      }}
                    >
                      恢复内置
                    </Button>
                  )}
                </Space.Compact>

                {customEngines.length > 0 && (
                  <div
                    style={{
                      marginTop: 8,
                      display: 'flex',
                      flexDirection: 'column',
                      gap: 6,
                    }}
                  >
                    {customEngines.map((eng) => {
                      const busy = engineBusyId === eng.id;
                      return (
                        <div
                          key={eng.id}
                          style={{
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'space-between',
                            flexWrap: 'wrap',
                            gap: 8,
                            padding: '7px 10px',
                            borderRadius: 9,
                            background: eng.is_active ? 'rgba(114, 46, 209, 0.06)' : 'var(--hs-card-elevated)',
                            border: eng.is_active
                              ? '1px solid rgba(114, 46, 209, 0.35)'
                              : '1px solid var(--hs-shell-ring)',
                          }}
                        >
                          <div style={{ minWidth: 0, flex: '1 1 200px' }}>
                            <Space size={5} wrap align="center">
                              <Text strong style={{ fontSize: 12.5 }}>
                                {eng.name}
                              </Text>
                              {eng.is_active && (
                                <Tag color="green" style={{ margin: 0, fontSize: 11 }}>
                                  当前启用
                                </Tag>
                              )}
                              <Tag bordered={false} style={{ margin: 0, fontSize: 11 }}>
                                {eng.source_label}
                                {eng.branch ? ` · ${eng.branch}` : ''}
                              </Tag>
                              {eng.csharp_feature_diff && (
                                <Tooltip title="该魔改引擎改动了 C# AutoStoneWorker.cs 特征编码，启用此完整引擎即可 100% 发挥其权重实力">
                                  <Tag bordered={false} color="purple" style={{ margin: 0, fontSize: 11 }}>
                                    C# 特征魔改
                                  </Tag>
                                </Tooltip>
                              )}
                              <Tag
                                bordered={false}
                                color={eng.dll_ready ? 'cyan' : 'warning'}
                                style={{ margin: 0, fontSize: 11 }}
                              >
                                {eng.dll_ready ? 'DLL 已就绪' : '待编译 DLL'}
                              </Tag>
                            </Space>
                            <div style={{ fontSize: 11.5, color: 'var(--hs-text-secondary)', marginTop: 2 }}>
                              内置权重 {eng.checkpoint_count} 个 · 体积 {eng.size_mb} MB
                            </div>
                          </div>
                          <Space size={4}>
                            {eng.is_active ? (
                              <Button
                                size="small"
                                loading={engineBusyId === '__builtin__'}
                                icon={<ArrowCounterClockwise size={13} />}
                                onClick={() => void handleActivateCustomEngine('')}
                              >
                                切回内置
                              </Button>
                            ) : (
                              <Button
                                size="small"
                                type="primary"
                                ghost
                                loading={busy}
                                icon={<CheckCircle size={13} />}
                                onClick={() => void handleActivateCustomEngine(eng.id)}
                              >
                                启用
                              </Button>
                            )}
                            {window.hsDesktop?.openPath && eng.root_path && (
                              <Tooltip title={`打开目录：${eng.root_path}`}>
                                <Button
                                  size="small"
                                  icon={<FolderOpen size={13} />}
                                  onClick={() => void handleOpenPath(eng.root_path)}
                                />
                              </Tooltip>
                            )}
                            {eng.has_csproj && (
                              <Tooltip title="使用本机 .NET 10 重新编译该引擎的 Experiment.dll">
                                <Button
                                  size="small"
                                  loading={busy}
                                  icon={<Hammer size={13} />}
                                  onClick={() => void handleBuildCustomEngine(eng)}
                                >
                                  {eng.dll_ready ? '重编' : '编译'}
                                </Button>
                              </Tooltip>
                            )}
                            <Popconfirm
                              title={`确认移除「${eng.name}」？`}
                              description={
                                eng.is_active
                                  ? '当前正在使用此引擎，移除后将自动切回内置官方 HearthPilot。'
                                  : '仅删除该独立目录，不影响内置官方引擎与已保存战绩。'
                              }
                              okText="确认移除"
                              cancelText="取消"
                              okButtonProps={{ danger: true }}
                              onConfirm={() => void handleDeleteCustomEngine(eng)}
                            >
                              <Button size="small" danger loading={busy} icon={<Trash size={13} />} />
                            </Popconfirm>
                          </Space>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              <Row gutter={[12, 12]}>
                <Col xs={24} sm={11}>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    策略模型权重 (HearthPilot/checkpoints)
                  </Text>
                  <Select
                    style={{ width: '100%', marginTop: 4 }}
                    value={hpCheckpoint}
                    onChange={setHpCheckpoint}
                    options={[
                      { value: '', label: '自动选用最新权重（推荐）' },
                      ...(pilotInfo?.environment?.checkpoints || []).map((cp) => ({
                        value: cp,
                        label: cp,
                      })),
                    ]}
                  />
                </Col>
                <Col xs={12} sm={7}>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    推理加速设备
                  </Text>
                  <Select
                    style={{ width: '100%', marginTop: 4 }}
                    value={hpDevice}
                    onChange={setHpDevice}
                    options={
                      isWin
                        ? [
                            { value: 'auto', label: '自动 (CUDA / CPU)' },
                            { value: 'cuda', label: '强制 NVIDIA CUDA' },
                            { value: 'cpu', label: '仅 CPU' },
                          ]
                        : [
                            { value: 'auto', label: '自动 (Apple MPS)' },
                            { value: 'mps', label: '强制 Metal MPS' },
                            { value: 'cpu', label: '仅 CPU' },
                          ]
                    }
                  />
                </Col>
                <Col xs={12} sm={6}>
                  <Text type="secondary" style={{ fontSize: 12 }}>
                    EV 重排候选数
                  </Text>
                  <InputNumber
                    style={{ width: '100%', marginTop: 4 }}
                    min={1}
                    max={12}
                    value={hpEvTop}
                    onChange={(v) => setHpEvTop(Number(v ?? 4))}
                  />
                </Col>
              </Row>

              <div
                style={{
                  marginTop: 12,
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                }}
              >
                <Text type="secondary" style={{ fontSize: 12 }}>
                  {pilotInfo?.environment?.summary || '内置 HearthPilot 策略层就绪'}
                </Text>
                <Button
                  size="small"
                  type="primary"
                  ghost
                  loading={savingHp}
                  onClick={() => void handleSaveHearthPilot()}
                >
                  应用并热重载权重
                </Button>
              </div>

              <Divider style={{ margin: '14px 0 12px' }} />

              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 10,
                  flexWrap: 'wrap',
                }}
              >
                <div>
                  <Space size={6} align="center">
                    <PlugsConnected size={14} weight="bold" style={{ color: 'var(--hs-accent)' }} />
                    <Text strong style={{ fontSize: 12.5 }}>
                      开放 SDK · 外部策略插件（开发者扩展）
                    </Text>
                    {externalPluginCount > 0 && (
                      <Tag bordered={false} color="blue" style={{ margin: 0, fontSize: 11 }}>
                        已挂载 {externalPluginCount} 个
                      </Tag>
                    )}
                  </Space>
                  <div>
                    <Text type="secondary" style={{ fontSize: 11.5 }}>
                      用于挂载非 HearthPilot 的第三方自定义算法（本地目录 / .zip / 远程 HTTP），挂载后可在主页决策模式切换。
                    </Text>
                  </div>
                </div>
                <Button
                  size="small"
                  icon={<PlugsConnected size={13} weight="bold" />}
                  onClick={() => setExtModalOpen(true)}
                >
                  管理外部策略
                </Button>
              </div>
            </div>
          </div>
        </Col>
      </Row>

      <ExternalStrategyModal
        open={extModalOpen}
        activeStrategyKey={activeStrategyKey}
        disabled={isAutomationBusy}
        onClose={() => setExtModalOpen(false)}
        onSelectStrategy={handleSelectExternalStrategy}
        onRefreshStatus={onRefreshStatus}
      />

      {/* Modal 1: Upload Custom HearthPilot Engine ZIP */}
      <Modal
        open={zipModalOpen}
        title="上传魔改 HearthPilot 引擎压缩包 (.zip)"
        onCancel={() => !zipBusy && setZipModalOpen(false)}
        onOk={() => void handleConfirmZipImport()}
        confirmLoading={zipBusy}
        okText={zipBusy ? '正在解压与编译…' : '开始导入'}
        cancelText="取消"
        width={520}
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: 14, marginTop: 8 }}>
          <Alert
            type="info"
            showIcon
            style={{ borderRadius: 10, fontSize: 12.5 }}
            message="魔改引擎将解压到独立目录 data/custom_pilots/，不会覆盖内置官方 HearthPilot，随时可一键切回。"
          />
          <input
            ref={zipInputRef}
            type="file"
            accept=".zip"
            style={{ display: 'none' }}
            onChange={(e) => {
              const f = e.target.files?.[0] || null;
              setZipFile(f);
              if (f && !zipCustomName) {
                setZipCustomName(f.name.replace(/\.zip$/i, '').slice(0, 64));
              }
              e.target.value = '';
            }}
          />
          <div
            onClick={() => !zipBusy && zipInputRef.current?.click()}
            style={{
              padding: '20px 16px',
              borderRadius: 12,
              border: '1.5px dashed var(--hs-shell-ring)',
              background: 'var(--hs-card-elevated)',
              textAlign: 'center',
              cursor: zipBusy ? 'not-allowed' : 'pointer',
            }}
          >
            <UploadSimple size={26} style={{ color: 'var(--hs-accent)', marginBottom: 6 }} />
            <div style={{ fontWeight: 600, fontSize: 13.5 }}>
              {zipFile ? zipFile.name : '点击选择本地魔改 HearthPilot .zip 压缩包'}
            </div>
            <div style={{ fontSize: 12, color: 'var(--hs-text-secondary)', marginTop: 4 }}>
              需包含 exp/autostone_advisor_bridge.py（支持带顶层文件夹，如 HSTF 主厨德 训练版.zip）
            </div>
          </div>
          <div>
            <Text type="secondary" style={{ fontSize: 12 }}>
              显示名称（可选）
            </Text>
            <Input
              maxLength={64}
              style={{ marginTop: 4 }}
              placeholder="留空默认使用压缩包文件名"
              value={zipCustomName}
              onChange={(e) => setZipCustomName(e.target.value)}
            />
          </div>
          <Space direction="vertical" size={6}>
            <Checkbox checked={zipAutoBuild} onChange={(e) => setZipAutoBuild(e.target.checked)}>
              缺少 Experiment.dll 时自动使用 .NET 10 编译（并离线补齐 SabberStone XML）
            </Checkbox>
            <Checkbox checked={zipActivate} onChange={(e) => setZipActivate(e.target.checked)}>
              导入完成后立即切换启用该魔改引擎
            </Checkbox>
          </Space>
        </div>
      </Modal>

      {/* Modal 2: Clone Custom HearthPilot Engine from Git URL */}
      <Modal
        open={gitModalOpen}
        title="从 Git 仓库拉取魔改 HearthPilot 引擎"
        onCancel={() => !gitBusy && setGitModalOpen(false)}
        onOk={() => void handleConfirmGitClone()}
        confirmLoading={gitBusy}
        okText={gitBusy ? '正在拉取与编译…' : '开始拉取'}
        cancelText="取消"
        width={540}
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: 14, marginTop: 8 }}>
          <Alert
            type="info"
            showIcon
            style={{ borderRadius: 10, fontSize: 12.5 }}
            message="支持直接粘贴 GitHub / Gitee 仓库或分支页面链接（例如含 /tree/native-sampling），将克隆至独立目录并自动补齐 XML 与编译 Experiment.dll，不影响内置官方版。"
          />
          <div>
            <Text type="secondary" style={{ fontSize: 12 }}>
              Git 仓库或分支链接
            </Text>
            <Input
              style={{ marginTop: 4 }}
              placeholder="例如：https://github.com/Jassy930/HearthPilot/tree/native-sampling"
              value={gitUrl}
              onChange={(e) => setGitUrl(e.target.value)}
            />
          </div>
          <Row gutter={12}>
            <Col span={12}>
              <Text type="secondary" style={{ fontSize: 12 }}>
                指定分支（可选，/tree/ 链接会自动识别）
              </Text>
              <Input
                style={{ marginTop: 4 }}
                placeholder="留空则使用默认或链接中的分支"
                value={gitBranch}
                onChange={(e) => setGitBranch(e.target.value)}
              />
            </Col>
            <Col span={12}>
              <Text type="secondary" style={{ fontSize: 12 }}>
                显示名称（可选）
              </Text>
              <Input
                maxLength={64}
                style={{ marginTop: 4 }}
                placeholder="留空默认使用仓库/分支名"
                value={gitCustomName}
                onChange={(e) => setGitCustomName(e.target.value)}
              />
            </Col>
          </Row>
          <Space direction="vertical" size={6}>
            <Checkbox checked={gitAutoBuild} onChange={(e) => setGitAutoBuild(e.target.checked)}>
              拉取后自动补齐 XML 并编译 Experiment.dll（首次编译约需 10–30 秒）
            </Checkbox>
            <Checkbox checked={gitActivate} onChange={(e) => setGitActivate(e.target.checked)}>
              拉取完成后立即切换启用该魔改引擎
            </Checkbox>
          </Space>
        </div>
      </Modal>
    </div>
  );
};
