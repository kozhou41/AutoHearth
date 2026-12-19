import React, { useEffect, useState } from 'react';
import { App, Button, Space, Typography } from 'antd';
import { ArrowSquareOut, CheckCircle, CursorClick, MonitorPlay, ShieldCheck } from '@phosphor-icons/react';
import type { MacPermissionsState } from '../types';

const permissions = [
  { key: 'accessibility', title: '辅助功能', description: '允许炉石星舵在游戏窗口中点击和使用快捷键。', Icon: CursorClick },
  { key: 'screen', title: '屏幕录制', description: '读取游戏画面，识别按钮、卡牌和对局状态。', Icon: MonitorPlay },
] as const;

export function InitializationPage({ onComplete }: { onComplete: (trainingOnly: boolean) => void }) {
  const { message } = App.useApp();
  const [state, setState] = useState<MacPermissionsState | null>(null);
  const [pending, setPending] = useState('');
  const ready = state?.accessibility && state.screen;

  useEffect(() => {
    let active = true;
    const refresh = async () => {
      const next = await window.hsDesktop?.checkMacPermissions?.().catch(() => null);
      if (active && next) setState(next);
    };
    void refresh();
    window.addEventListener('focus', refresh);
    const timer = window.setInterval(refresh, 2000);
    return () => {
      active = false;
      window.removeEventListener('focus', refresh);
      window.clearInterval(timer);
    };
  }, []);

  async function request(key: 'accessibility' | 'screen') {
    setPending(key);
    try {
      const result = await window.hsDesktop?.requestMacPermission?.(key);
      if (result?.ok) setState(result);
      else message.warning('请在系统设置的「隐私与安全性」中手动开启权限。');
    } catch {
      message.error('无法打开系统设置，请手动开启权限。');
    } finally {
      setPending('');
    }
  }

  return (
    <section className="hs-permissions" aria-labelledby="permission-title">
      <ShieldCheck size={42} weight="duotone" color="var(--hs-accent)" />
      <Typography.Title level={2} id="permission-title">
        {ready ? '系统授权已完成' : '允许炉石星舵操作游戏'}
      </Typography.Title>
      <Typography.Text type="secondary">
        {ready ? '可以进入作战中枢了。' : '在 macOS「隐私与安全性」中为 HearthStoneHelm 开启以下两项权限。'}
      </Typography.Text>
      <div className="hs-permission-list">
        {permissions.map(({ key, title, description, Icon }) => (
          <div key={key} className="hs-permission-row">
            <Icon size={26} weight="duotone" color="var(--hs-accent)" />
            <div>
              <Typography.Text strong>{title}</Typography.Text>
              <div style={{ color: 'var(--hs-text-secondary)', marginTop: 4 }}>{description}</div>
            </div>
            {state?.[key] ? (
              <Space size={6} style={{ color: 'var(--hs-emerald)' }}>
                <CheckCircle weight="fill" size={18} />已授权
              </Space>
            ) : (
              <Button loading={pending === key} onClick={() => void request(key)} icon={<ArrowSquareOut />}>
                打开设置
              </Button>
            )}
          </div>
        ))}
      </div>
      {!ready && (
        <Typography.Paragraph type="secondary">
          如果授权后状态没有变化，请按系统提示退出并重新打开应用。
        </Typography.Paragraph>
      )}
      <Space wrap size={12}>
        <Button onClick={() => onComplete(true)}>仅使用模型训练</Button>
        {ready ? (
          <Button type="primary" onClick={() => onComplete(false)}>进入作战中枢</Button>
        ) : (
          <Button type="primary" onClick={() => void window.hsDesktop?.relaunchApp?.()}>重新启动应用</Button>
        )}
      </Space>
    </section>
  );
}
