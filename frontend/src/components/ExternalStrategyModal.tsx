import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Alert,
  App as AntdApp,
  Button,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Select,
  Space,
  Switch,
  Tabs,
  Tag,
  Typography,
} from 'antd';
import {
  ArrowsClockwise,
  CheckCircle,
  CloudArrowUp,
  Copy,
  FolderOpen,
  Globe,
  PlugsConnected,
  Robot,
  Trash,
} from '@phosphor-icons/react';
import { api } from '../api';
import type {
  BuiltinRuleStrategyItem,
  ExternalPluginItem,
  McpHostingState,
  PluginsOverviewResponse,
} from '../types';

const { Text } = Typography;

interface ExternalStrategyModalProps {
  open: boolean;
  activeStrategyKey: string;
  disabled?: boolean;
  onClose: () => void;
  onSelectStrategy: (strategyKey: string) => Promise<void>;
  onRefreshStatus: () => Promise<void>;
}

export const ExternalStrategyModal: React.FC<ExternalStrategyModalProps> = ({
  open,
  activeStrategyKey,
  disabled = false,
  onClose,
  onSelectStrategy,
  onRefreshStatus,
}) => {
  const { message } = AntdApp.useApp();
  const [activeTab, setActiveTab] = useState<string>('mounted');
  const [loading, setLoading] = useState<boolean>(false);
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [overview, setOverview] = useState<PluginsOverviewResponse | null>(null);

  const [localDirPath, setLocalDirPath] = useState<string>('');
  const zipInputRef = useRef<HTMLInputElement | null>(null);

  const [httpId, setHttpId] = useState<string>('remote-agent');
  const [httpName, setHttpName] = useState<string>('远程推理策略');
  const [httpUrl, setHttpUrl] = useState<string>('');
  const [httpTimeoutMs, setHttpTimeoutMs] = useState<number>(4000);
  const [httpDeckName, setHttpDeckName] = useState<string>('');

  const [fallbackStrategy, setFallbackStrategy] = useState<string>('rule:tempo');
  const [softRopeSec, setSoftRopeSec] = useState<number>(20);
  const [hardRopeSec, setHardRopeSec] = useState<number>(10);
  const [recordMatches, setRecordMatches] = useState<boolean>(false);
  const [copiedMcpJson, setCopiedMcpJson] = useState<boolean>(false);

  const syncFromOverview = (data: PluginsOverviewResponse) => {
    setOverview(data);
    if (data.mcp_hosting) {
      setFallbackStrategy(data.mcp_hosting.fallback_strategy || 'rule:tempo');
      setSoftRopeSec(Number(data.mcp_hosting.soft_rope_sec ?? 20));
      setHardRopeSec(Number(data.mcp_hosting.hard_rope_sec ?? 10));
      setRecordMatches(Boolean(data.mcp_hosting.record_matches));
    }
  };

  const fetchOverview = async () => {
    setLoading(true);
    try {
      const res = await api.getPlugins();
      if (res.ok) {
        syncFromOverview(res);
      } else if (res.error) {
        message.error(res.error);
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : '加载外部策略中心失败');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (open) {
      void fetchOverview();
    }
  }, [open]);

  const plugins: ExternalPluginItem[] = overview?.plugins || [];
  const builtinRules: BuiltinRuleStrategyItem[] = overview?.builtin_rules || [];
  const mcpState: McpHostingState | undefined = overview?.mcp_hosting;

  const mcpConfigString = useMemo(() => {
    if (mcpState?.mcp_config_json) {
      return JSON.stringify(mcpState.mcp_config_json, null, 2);
    }
    const origin =
      typeof window !== 'undefined' && window.location.protocol.startsWith('http')
        ? window.location.origin
        : '';
    return JSON.stringify(
      {
        mcpServers: {
          'hshelm-mcp': {
            command: 'python3',
            args: ['-m', 'hshelm_operator.mcp.gateway'],
            env: { HSHELM_WEB_URL: mcpState?.server_url || origin, PYTHONUTF8: '1' },
          },
        },
      },
      null,
      2
    );
  }, [mcpState]);

  const handleMountLocalDir = async () => {
    const trimmed = localDirPath.trim();
    if (!trimmed) {
      message.warning('请输入包含 hshelm.toml 的本地策略目录绝对路径');
      return;
    }
    setBusyKey('mount_dir');
    try {
      const res = await api.mountLocalPluginDir(trimmed, true);
      if (!res.ok) {
        message.error(res.error || '挂载本地目录失败');
        return;
      }
      syncFromOverview(res);
      message.success(res.message || '本地策略已挂载（独立子进程隔离运行）');
      await onRefreshStatus();
      setActiveTab('mounted');
    } catch (err) {
      message.error(err instanceof Error ? err.message : '挂载本地目录异常');
    } finally {
      setBusyKey(null);
    }
  };

  const handleZipPicked = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    setBusyKey('import_zip');
    try {
      const res = await api.importPluginZip(file, true);
      if (!res.ok) {
        message.error(res.error || '导入压缩包失败');
        return;
      }
      syncFromOverview(res);
      message.success(res.message || `已安全导入并挂载 ${file.name}`);
      await onRefreshStatus();
      setActiveTab('mounted');
    } catch (err) {
      message.error(err instanceof Error ? err.message : '导入策略包异常');
    } finally {
      setBusyKey(null);
    }
  };

  const handleMountHttp = async () => {
    if (!httpId.trim() || !httpUrl.trim()) {
      message.warning('请填写策略 ID 与远程 HTTP 地址');
      return;
    }
    setBusyKey('mount_http');
    try {
      const res = await api.mountRemoteHttpPlugin({
        id: httpId.trim(),
        name: httpName.trim() || httpId.trim(),
        url: httpUrl.trim(),
        timeout_ms: httpTimeoutMs,
        deck_name: httpDeckName.trim(),
        activate: true,
      });
      if (!res.ok) {
        message.error(res.error || '挂载远程策略失败');
        return;
      }
      syncFromOverview(res);
      message.success(res.message || '远程 HTTP 策略已挂载');
      await onRefreshStatus();
      setActiveTab('mounted');
    } catch (err) {
      message.error(err instanceof Error ? err.message : '挂载远程策略异常');
    } finally {
      setBusyKey(null);
    }
  };

  const handleReload = async (key: string) => {
    setBusyKey(`reload:${key}`);
    try {
      const res = await api.reloadPlugin(key);
      if (!res.ok) {
        message.error(res.error || '热重载失败');
        return;
      }
      message.success(res.message || '已热重载外部策略子进程');
      await fetchOverview();
      await onRefreshStatus();
    } finally {
      setBusyKey(null);
    }
  };

  const handleRemove = async (key: string) => {
    setBusyKey(`remove:${key}`);
    try {
      const res = await api.removePlugin(key, true);
      if (!res.ok) {
        message.error(res.error || '卸载失败');
        return;
      }
      syncFromOverview(res);
      message.success(res.message || '已卸载外部策略');
      await onRefreshStatus();
    } finally {
      setBusyKey(null);
    }
  };

  const handleSaveMcp = async (activate = false) => {
    setBusyKey(activate ? 'activate_mcp' : 'save_mcp');
    try {
      const res = await api.saveMcpConfig({
        fallback_strategy: fallbackStrategy,
        soft_rope_sec: softRopeSec,
        hard_rope_sec: Math.min(hardRopeSec, softRopeSec),
        record_matches: recordMatches,
      });
      if (!res.ok) {
        message.error(res.error || '保存 MCP 配置失败');
        return;
      }
      if (activate) {
        await onSelectStrategy('mcp:agent');
        message.success('已切换为「MCP 智能体托管（五层防烧绳）」');
      } else {
        message.success(res.message || '已更新 MCP 防烧绳配置');
      }
      await fetchOverview();
      await onRefreshStatus();
    } finally {
      setBusyKey(null);
    }
  };

  const fallbackOptions = useMemo(() => {
    const opts = builtinRules.map((r) => ({ value: r.key, label: `内置规则 · ${r.label}` }));
    for (const p of plugins) {
      if (p.key.startsWith('ext:')) {
        opts.push({ value: p.key, label: `外部策略 · ${p.name}` });
      }
    }
    return opts;
  }, [builtinRules, plugins]);

  return (
    <Modal
      open={open}
      onCancel={onClose}
      footer={null}
      width={720}
      title={
        <Space size={8}>
          <PlugsConnected size={18} weight="bold" style={{ color: 'var(--hs-accent)' }} />
          <span>开放策略中心（本地插件 / 远程 HTTP / MCP 智能体）</span>
        </Space>
      }
    >
      <input
        ref={zipInputRef}
        type="file"
        accept=".zip"
        style={{ display: 'none' }}
        onChange={(e) => void handleZipPicked(e)}
      />

      <Tabs
        activeKey={activeTab}
        onChange={setActiveTab}
        items={[
          {
            key: 'mounted',
            label: `已挂载与内置规则 (${plugins.length + builtinRules.length})`,
            children: (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <Text type="secondary" style={{ fontSize: 12.5 }}>
                  所有外部插件以独立子进程（UTF-8 JSON-Lines + 独立 stderr 回收）隔离运行，共享超窄浮窗、拟人点击与崩溃守护。
                </Text>

                <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  {plugins.map((p) => {
                    const isActive = activeStrategyKey === p.key;
                    return (
                      <div
                        key={p.key}
                        style={{
                          padding: '10px 12px',
                          borderRadius: 10,
                          border: `1px solid ${isActive ? 'var(--hs-accent)' : 'var(--hs-shell-ring)'}`,
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                          gap: 10,
                        }}
                      >
                        <div style={{ minWidth: 0 }}>
                          <Space size={6} wrap>
                            <Text strong>{p.name}</Text>
                            <Tag bordered={false} color={p.source_type === 'http' ? 'purple' : 'blue'}>
                              {p.source_type === 'http' ? 'HTTP' : `v${p.version}`}
                            </Tag>
                            {isActive && (
                              <Tag bordered={false} color="success" icon={<CheckCircle size={12} />}>
                                当前生效
                              </Tag>
                            )}
                          </Space>
                          <div>
                            <Text type="secondary" style={{ fontSize: 11.5 }} ellipsis>
                              {p.location}
                            </Text>
                          </div>
                        </div>
                        <Space size={6}>
                          <Button
                            size="small"
                            type={isActive ? 'default' : 'primary'}
                            disabled={disabled || isActive}
                            onClick={() => void onSelectStrategy(p.key)}
                          >
                            {isActive ? '已选用' : '启用'}
                          </Button>
                          {p.source_type !== 'http' && (
                            <Button
                              size="small"
                              icon={<ArrowsClockwise size={13} />}
                              loading={busyKey === `reload:${p.key}`}
                              onClick={() => void handleReload(p.key)}
                            >
                              热重载
                            </Button>
                          )}
                          <Popconfirm
                            title={`确认卸载 ${p.name}？`}
                            onConfirm={() => void handleRemove(p.key)}
                          >
                            <Button
                              size="small"
                              danger
                              icon={<Trash size={13} />}
                              loading={busyKey === `remove:${p.key}`}
                            />
                          </Popconfirm>
                        </Space>
                      </div>
                    );
                  })}

                  {builtinRules.map((rule) => {
                    const isActive = activeStrategyKey === rule.key;
                    return (
                      <div
                        key={rule.key}
                        style={{
                          padding: '8px 12px',
                          borderRadius: 10,
                          border: `1px solid ${isActive ? 'var(--hs-accent)' : 'var(--hs-shell-ring)'}`,
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                        }}
                      >
                        <Space size={8}>
                          <Text strong>{rule.label}</Text>
                          <Tag bordered={false}>零显卡纯规则</Tag>
                        </Space>
                        <Button
                          size="small"
                          type={isActive ? 'default' : 'primary'}
                          disabled={disabled || isActive}
                          onClick={() => void onSelectStrategy(rule.key)}
                        >
                          {isActive ? '已选用' : '启用'}
                        </Button>
                      </div>
                    );
                  })}
                </div>
              </div>
            ),
          },
          {
            key: 'local',
            label: '本地目录 / .zip',
            children: (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                <div>
                  <Text strong>挂载包含 hshelm.toml 的本地策略目录</Text>
                  <div style={{ display: 'flex', gap: 8, marginTop: 8 }}>
                    <Input
                      value={localDirPath}
                      onChange={(e) => setLocalDirPath(e.target.value)}
                      placeholder="/path/to/my-hearthstone-bot"
                    />
                    <Button
                      type="primary"
                      icon={<FolderOpen size={14} />}
                      loading={busyKey === 'mount_dir'}
                      onClick={() => void handleMountLocalDir()}
                    >
                      挂载并启用
                    </Button>
                  </div>
                  {overview?.template_dir && (
                    <Button
                      type="link"
                      size="small"
                      style={{ paddingLeft: 0, marginTop: 4 }}
                      onClick={() => setLocalDirPath(overview.template_dir || '')}
                    >
                      填入内置模板目录：{overview.template_dir}
                    </Button>
                  )}
                </div>

                <div>
                  <Text strong>或导入第三方策略压缩包（.zip，自动 Zip Slip 安全校验）</Text>
                  <div style={{ marginTop: 8 }}>
                    <Button
                      icon={<CloudArrowUp size={15} />}
                      loading={busyKey === 'import_zip'}
                      onClick={() => zipInputRef.current?.click()}
                    >
                      选择 .zip 策略包导入
                    </Button>
                  </div>
                </div>
              </div>
            ),
          },
          {
            key: 'http',
            label: '远程 HTTP',
            children: (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                <Input
                  addonBefore="策略 ID"
                  value={httpId}
                  onChange={(e) => setHttpId(e.target.value)}
                  placeholder="remote-agent"
                />
                <Input
                  addonBefore="显示名称"
                  value={httpName}
                  onChange={(e) => setHttpName(e.target.value)}
                />
                <Input
                  addonBefore="决策接口"
                  value={httpUrl}
                  onChange={(e) => setHttpUrl(e.target.value)}
                  placeholder="http://192.168.1.100:9009/v1/decide"
                />
                <Space>
                  <Text type="secondary">超时 (ms)</Text>
                  <InputNumber
                    min={300}
                    max={30000}
                    step={500}
                    value={httpTimeoutMs}
                    onChange={(v) => setHttpTimeoutMs(Number(v || 4000))}
                  />
                  <Input
                    value={httpDeckName}
                    onChange={(e) => setHttpDeckName(e.target.value)}
                    placeholder="可选卡组名"
                    style={{ width: 200 }}
                  />
                </Space>
                <div>
                  <Button
                    type="primary"
                    icon={<Globe size={15} />}
                    loading={busyKey === 'mount_http'}
                    onClick={() => void handleMountHttp()}
                  >
                    挂载远程策略并启用
                  </Button>
                </div>
              </div>
            ),
          },
          {
            key: 'mcp',
            label: 'MCP 智能体托管',
            children: (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <Alert
                  type="info"
                  showIcon
                  message="五层防烧绳双脑协同（对手回合预热 + 整回合队列 + 琐碎秒结 + AUTO_FINISH + 双水位熔断）"
                />
                <Space wrap size={12}>
                  <div>
                    <Text type="secondary" style={{ display: 'block', fontSize: 12 }}>
                      防烧绳本地快策略兜底
                    </Text>
                    <Select
                      style={{ width: 220 }}
                      value={fallbackStrategy}
                      onChange={setFallbackStrategy}
                      options={fallbackOptions}
                    />
                  </div>
                  <div>
                    <Text type="secondary" style={{ display: 'block', fontSize: 12 }}>
                      软预警水位 (秒)
                    </Text>
                    <InputNumber
                      min={10}
                      max={50}
                      value={softRopeSec}
                      onChange={(v) => setSoftRopeSec(Number(v || 20))}
                    />
                  </div>
                  <div>
                    <Text type="secondary" style={{ display: 'block', fontSize: 12 }}>
                      硬接管水位 (秒)
                    </Text>
                    <InputNumber
                      min={5}
                      max={35}
                      value={hardRopeSec}
                      onChange={(v) => setHardRopeSec(Number(v || 10))}
                    />
                  </div>
                  <div>
                    <Text type="secondary" style={{ display: 'block', fontSize: 12 }}>
                      录制 .jsonl.zst 轨迹
                    </Text>
                    <Switch checked={recordMatches} onChange={setRecordMatches} />
                  </div>
                </Space>

                <Space>
                  <Button
                    loading={busyKey === 'save_mcp'}
                    onClick={() => void handleSaveMcp(false)}
                  >
                    保存配置
                  </Button>
                  <Button
                    type="primary"
                    icon={<Robot size={15} />}
                    disabled={disabled}
                    loading={busyKey === 'activate_mcp'}
                    onClick={() => void handleSaveMcp(true)}
                  >
                    启用 MCP 智能体托管
                  </Button>
                  <Button
                    icon={<Copy size={14} />}
                    onClick={async () => {
                      await navigator.clipboard.writeText(mcpConfigString);
                      setCopiedMcpJson(true);
                      message.success('已复制 hshelm-mcp JSON 配置');
                      window.setTimeout(() => setCopiedMcpJson(false), 1800);
                    }}
                  >
                    {copiedMcpJson ? '已复制' : '复制 MCP 配置 JSON'}
                  </Button>
                </Space>

                <Input.TextArea
                  readOnly
                  value={mcpConfigString}
                  autoSize={{ minRows: 6, maxRows: 10 }}
                  style={{ fontFamily: 'monospace', fontSize: 12 }}
                />
              </div>
            ),
          },
        ]}
      />
      {loading && (
        <Text type="secondary" style={{ fontSize: 12 }}>
          正在同步插件状态...
        </Text>
      )}
    </Modal>
  );
};
