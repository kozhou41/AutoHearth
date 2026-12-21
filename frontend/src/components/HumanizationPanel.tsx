import React, { useState } from 'react';
import {
  App as AntdApp,
  Button,
  Col,
  Divider,
  InputNumber,
  Row,
  Segmented,
  Slider,
  Space,
  Switch,
  Tag,
  Typography,
} from 'antd';
import {
  ClockCounterClockwise,
  CursorClick,
  FloppyDisk,
  HandPointing,
  Sliders,
  Sparkle,
} from '@phosphor-icons/react';
import { api, detectHostPlatform } from '../api';
import type { DelaysConfig, HumanLikeConfig, StatusSnapshot } from '../types';

const { Text, Title } = Typography;

interface HumanizationPanelProps {
  status: StatusSnapshot;
  onRefreshStatus: () => Promise<void>;
}

const PRESET_PROFILES: Record<
  HumanLikeConfig['preset'],
  Partial<HumanLikeConfig> & { desc: string }
> = {
  fast: {
    desc: '轻快敏捷：短间隔贝塞尔曲线与微思考停顿，兼顾效率与拟人轨迹',
    post_delay_min: 0.25,
    post_delay_max: 0.65,
    hover_min: 0.3,
    hover_max: 0.8,
    minion_hover_min: 0.25,
    minion_hover_max: 0.65,
    drag_ratio: 1.0,
  },
  balanced: {
    desc: '均衡自然（推荐）：模拟真实玩家思考、扫视手牌与目标端详节奏（默认关闭出牌假动作）',
    post_delay_min: 0.45,
    post_delay_max: 1.25,
    hover_min: 0.5,
    hover_max: 1.4,
    minion_hover_min: 0.4,
    minion_hover_max: 1.1,
    drag_ratio: 1.0,
  },
  casual: {
    desc: '悠闲长考：更充裕的回合前浏览手牌与出牌停顿，适合长时间后台慢挂',
    post_delay_min: 0.9,
    post_delay_max: 2.2,
    hover_min: 0.9,
    hover_max: 2.3,
    minion_hover_min: 0.7,
    minion_hover_max: 1.8,
    drag_ratio: 1.0,
  },
};

export const HumanizationPanel: React.FC<HumanizationPanelProps> = ({
  status,
  onRefreshStatus,
}) => {
  const { message } = AntdApp.useApp();

  const [human, setHuman] = useState<HumanLikeConfig>(status.human_like ?? {
    enabled: false,
    preset: 'balanced',
    start_emote_enabled: true,
    lethal_emote_enabled: false,
    hand_hover_enabled: true,
    minion_hover_enabled: true,
    board_click_enabled: false,
    think_hand_hover_enabled: true,
    fakeout_enabled: false,
    reset_mouse_to_corner: false,
    post_delay_min: 0.45,
    post_delay_max: 1.25,
    hover_min: 0.5,
    hover_max: 1.4,
    minion_hover_min: 0.4,
    minion_hover_max: 1.1,
    drag_ratio: 1.0,
  });
  const [savingHuman, setSavingHuman] = useState(false);

  const [delays, setDelays] = useState<DelaysConfig>(status.delays ?? {
    mulligan_ready_delay_seconds: 18.0,
    mulligan_post_ocr_delay_seconds: 1.0,
    mulligan_retry_delay_seconds: 5.0,
    post_action_delay_seconds: 0.25,
    draw_extra_delay_per_card_seconds: 0.2,
    discover_target_delay_seconds: 0.3,
  });
  const [savingDelays, setSavingDelays] = useState(false);

  const applyPreset = (preset: HumanLikeConfig['preset']) => {
    const p = PRESET_PROFILES[preset];
    setHuman((old) => ({
      ...old,
      preset,
      post_delay_min: p.post_delay_min ?? old.post_delay_min,
      post_delay_max: p.post_delay_max ?? old.post_delay_max,
      hover_min: p.hover_min ?? old.hover_min,
      hover_max: p.hover_max ?? old.hover_max,
      minion_hover_min: p.minion_hover_min ?? old.minion_hover_min,
      minion_hover_max: p.minion_hover_max ?? old.minion_hover_max,
      drag_ratio: p.drag_ratio ?? old.drag_ratio,
    }));
  };

  const handleSaveHuman = async () => {
    setSavingHuman(true);
    try {
      const res = await api.saveHumanLike(human);
      if (!res.ok) {
        message.error(res.error || '保存真人化配置失败');
      } else {
        message.success(res.message || '真人化拟人配置已保存并热生效');
        await onRefreshStatus();
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : '保存异常');
    } finally {
      setSavingHuman(false);
    }
  };

  const handleSaveDelays = async () => {
    setSavingDelays(true);
    try {
      const res = await api.saveDelays(delays);
      if (!res.ok) {
        message.error(res.error || '保存等待时间失败');
      } else {
        message.success(res.message || '动画与动作等待时间已更新');
        await onRefreshStatus();
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : '保存异常');
    } finally {
      setSavingDelays(false);
    }
  };

  const handleResetRecommendedDelays = () => {
    setDelays({
      mulligan_ready_delay_seconds: 18.0,
      mulligan_post_ocr_delay_seconds: 1.0,
      mulligan_retry_delay_seconds: 5.0,
      post_action_delay_seconds: 0.25,
      draw_extra_delay_per_card_seconds: 0.2,
      discover_target_delay_seconds: 0.3,
    });
    message.info('已填入推荐动画等待时间，点击「保存等待时间」生效');
  };

  return (
    <Row gutter={[18, 18]}>
      {/* Left: Humanization & Bezier Trajectory */}
      <Col xs={24} lg={14}>
        <div className="hs-bezel" style={{ height: '100%' }}>
          <div className="hs-bezel-inner">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div>
                <div className="hs-eyebrow">
                  <HandPointing size={14} weight="bold" />
                  <span>
                    {detectHostPlatform() === 'win32'
                      ? '真人化行为引擎（Win32 贝塞尔平滑轨迹）'
                      : '真人化行为引擎（macOS Quartz 贝塞尔平滑轨迹）'}
                  </span>
                </div>
                <Title level={5} style={{ margin: '4px 0 0' }}>
                  模拟真实玩家鼠标加速减速、思考扫牌与随从端详
                </Title>
              </div>
              <Switch
                checked={human.enabled}
                onChange={(v) => setHuman((p) => ({ ...p, enabled: v }))}
                checkedChildren="真人化已开"
                unCheckedChildren="极速直驱"
              />
            </div>

            <div style={{ marginTop: 18 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <Text strong>节奏风格预设</Text>
                <Segmented
                  value={human.preset}
                  onChange={(v) => applyPreset(v as HumanLikeConfig['preset'])}
                  options={[
                    { label: '轻快 (Fast)', value: 'fast' },
                    { label: '均衡推荐 (Balanced)', value: 'balanced' },
                    { label: '悠闲长考 (Casual)', value: 'casual' },
                  ]}
                />
              </div>
              <div
                style={{
                  marginTop: 8,
                  fontSize: 12.5,
                  color: 'var(--hs-text-secondary)',
                  padding: '8px 12px',
                  borderRadius: 10,
                  background: 'var(--hs-card-elevated)',
                }}
              >
                <Sparkle size={13} weight="fill" style={{ color: 'var(--hs-accent)', marginRight: 6 }} />
                {PRESET_PROFILES[human.preset]?.desc}
              </div>
            </div>

            <Divider style={{ margin: '18px 0' }} />

            <Row gutter={[16, 16]}>
              <Col xs={24} sm={12}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <Text strong>思考时扫视手牌</Text>
                    <div style={{ fontSize: 12, color: 'var(--hs-text-muted)' }}>
                      回合初模拟滑过手牌阅读效果
                    </div>
                  </div>
                  <Switch
                    size="small"
                    checked={human.think_hand_hover_enabled}
                    onChange={(v) =>
                      setHuman((p) => ({ ...p, think_hand_hover_enabled: v, hand_hover_enabled: v }))
                    }
                  />
                </div>
              </Col>

              <Col xs={24} sm={12}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <Text strong>端详敌方关键随从</Text>
                    <div style={{ fontSize: 12, color: 'var(--hs-text-muted)' }}>
                      偶发悬停查看对手新上场随从
                    </div>
                  </div>
                  <Switch
                    size="small"
                    checked={human.minion_hover_enabled}
                    onChange={(v) => setHuman((p) => ({ ...p, minion_hover_enabled: v }))}
                  />
                </div>
              </Col>

              <Col xs={24} sm={12}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <Text strong>棋盘装饰物偶发互动</Text>
                    <div style={{ fontSize: 12, color: 'var(--hs-text-muted)' }}>
                      对手回合空闲时偶发轻点棋盘角
                    </div>
                  </div>
                  <Switch
                    size="small"
                    checked={human.board_click_enabled}
                    onChange={(v) => setHuman((p) => ({ ...p, board_click_enabled: v }))}
                  />
                </div>
              </Col>

              <Col xs={24} sm={12}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <Text strong>开局自动发送「你好」表情</Text>
                    <div style={{ fontSize: 12, color: 'var(--hs-text-muted)' }}>
                      每局我方首回合向对手发送问候表情
                    </div>
                  </div>
                  <Switch
                    size="small"
                    checked={human.start_emote_enabled ?? true}
                    onChange={(v) => setHuman((p) => ({ ...p, start_emote_enabled: v }))}
                  />
                </div>
              </Col>

              <Col xs={24} sm={12}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <Text strong>斩杀时发送「打得不错」表情</Text>
                    <div style={{ fontSize: 12, color: 'var(--hs-text-muted)' }}>
                      默认关闭；开启后检测到斩杀或击杀对手时发一次「打得不错」
                    </div>
                  </div>
                  <Switch
                    size="small"
                    checked={Boolean(human.lethal_emote_enabled)}
                    onChange={(v) => setHuman((p) => ({ ...p, lethal_emote_enabled: v }))}
                  />
                </div>
              </Col>

              <Col xs={24} sm={12}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <Text strong>出牌假动作 / 犹豫试探</Text>
                    <div style={{ fontSize: 12, color: 'var(--hs-text-muted)' }}>
                      默认关闭；开启后法术偶发拖出收回或假目标试探
                    </div>
                  </div>
                  <Switch
                    size="small"
                    checked={Boolean(human.fakeout_enabled)}
                    onChange={(v) => setHuman((p) => ({ ...p, fakeout_enabled: v }))}
                  />
                </div>
              </Col>

              <Col xs={24} sm={12}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <Text strong>动作后自然驻留（不回角落）</Text>
                    <div style={{ fontSize: 12, color: 'var(--hs-text-muted)' }}>
                      开启后鼠标停留在安全空白区而非死角
                    </div>
                  </div>
                  <Switch
                    size="small"
                    checked={!human.reset_mouse_to_corner}
                    onChange={(natural) =>
                      setHuman((p) => ({ ...p, reset_mouse_to_corner: !natural }))
                    }
                  />
                </div>
              </Col>
            </Row>

            <Divider style={{ margin: '18px 0' }} />

            <Row gutter={[18, 14]}>
              <Col xs={24} sm={12}>
                <Text style={{ fontSize: 13 }} strong>
                  动作间微停顿区间（秒）
                </Text>
                <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginTop: 6 }}>
                  <InputNumber
                    step={0.05}
                    min={0}
                    max={5}
                    value={human.post_delay_min}
                    onChange={(v) => setHuman((p) => ({ ...p, post_delay_min: Number(v ?? 0.3) }))}
                    style={{ flex: 1 }}
                  />
                  <span>~</span>
                  <InputNumber
                    step={0.05}
                    min={0.1}
                    max={8}
                    value={human.post_delay_max}
                    onChange={(v) => setHuman((p) => ({ ...p, post_delay_max: Number(v ?? 1.2) }))}
                    style={{ flex: 1 }}
                  />
                </div>
              </Col>

              <Col xs={24} sm={12}>
                <Text style={{ fontSize: 13 }} strong>
                  手牌悬停阅读时长（秒）
                </Text>
                <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginTop: 6 }}>
                  <InputNumber
                    step={0.05}
                    min={0.1}
                    max={5}
                    value={human.hover_min}
                    onChange={(v) => setHuman((p) => ({ ...p, hover_min: Number(v ?? 0.4) }))}
                    style={{ flex: 1 }}
                  />
                  <span>~</span>
                  <InputNumber
                    step={0.05}
                    min={0.2}
                    max={8}
                    value={human.hover_max}
                    onChange={(v) => setHuman((p) => ({ ...p, hover_max: Number(v ?? 1.4) }))}
                    style={{ flex: 1 }}
                  />
                </div>
              </Col>

              <Col span={24}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <Space size={6}>
                    <CursorClick size={15} />
                    <Text style={{ fontSize: 13 }} strong>
                      平滑拖拽出牌比例（macOS 推荐保持 100% 以防手牌放大预览遮挡棋盘）
                    </Text>
                  </Space>
                  <Tag color="blue" bordered={false}>
                    {Math.round((human.drag_ratio ?? 1) * 100)}%
                  </Tag>
                </div>
                <Slider
                  min={0.5}
                  max={1}
                  step={0.05}
                  value={human.drag_ratio ?? 1}
                  onChange={(v) => setHuman((p) => ({ ...p, drag_ratio: v }))}
                />
              </Col>
            </Row>

            <div style={{ marginTop: 14, display: 'flex', justifyContent: 'flex-end' }}>
              <Button
                type="primary"
                loading={savingHuman}
                icon={<FloppyDisk size={16} />}
                onClick={handleSaveHuman}
              >
                保存真人化设置
              </Button>
            </div>
          </div>
        </div>
      </Col>

      {/* Right: Fine-Grained Animation & Action Delays */}
      <Col xs={24} lg={10}>
        <div className="hs-bezel" style={{ height: '100%' }}>
          <div className="hs-bezel-inner" style={{ display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
            <div>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div>
                  <div className="hs-eyebrow">
                    <Sliders size={14} weight="bold" />
                    <span>精细动画等待时间（秒）</span>
                  </div>
                  <Title level={5} style={{ margin: '4px 0 0' }}>
                    炉石客户端动画缓冲与换牌延时
                  </Title>
                </div>
                <Button
                  size="small"
                  icon={<ClockCounterClockwise size={14} />}
                  onClick={handleResetRecommendedDelays}
                >
                  恢复推荐值
                </Button>
              </div>

              <Text type="secondary" style={{ display: 'block', marginTop: 8, fontSize: 12.5 }}>
                针对炉石抽牌浮空动画、多选特殊机制弹窗（发现、古神、拼装、回溯、抉择、星舰）展开及起手换牌结算设定的保护延时，支持运行中热更新。
              </Text>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 16, marginTop: 20 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <Text strong>单步动作后基础缓冲</Text>
                    <div style={{ fontSize: 12, color: 'var(--hs-text-muted)' }}>
                      每次出牌/攻击后等待结算动画的时间
                    </div>
                  </div>
                  <InputNumber
                    step={0.05}
                    min={0.1}
                    max={4}
                    value={delays.post_action_delay_seconds}
                    onChange={(v) =>
                      setDelays((p) => ({ ...p, post_action_delay_seconds: Number(v ?? 0.35) }))
                    }
                    addonAfter="秒"
                    style={{ width: 115 }}
                  />
                </div>

                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <Text strong>抽牌入库附加等待（每张）</Text>
                    <div style={{ fontSize: 12, color: 'var(--hs-text-muted)' }}>
                      防止新抽到手牌尚在右侧浮空预览时点击落空
                    </div>
                  </div>
                  <InputNumber
                    step={0.05}
                    min={0.15}
                    max={3}
                    value={delays.draw_extra_delay_per_card_seconds}
                    onChange={(v) =>
                      setDelays((p) => ({
                        ...p,
                        draw_extra_delay_per_card_seconds: Number(v ?? 0.45),
                      }))
                    }
                    addonAfter="秒"
                    style={{ width: 115 }}
                  />
                </div>

                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <Text strong>发现 / 古神 / 拼装 / 回溯 / 抉择弹窗展开等待</Text>
                    <div style={{ fontSize: 12, color: 'var(--hs-text-muted)' }}>
                      覆盖发现、古神技能、拼装、回溯时间线、抉择及星舰面板展开缓冲
                    </div>
                  </div>
                  <InputNumber
                    step={0.05}
                    min={0.2}
                    max={3}
                    value={delays.discover_target_delay_seconds}
                    onChange={(v) =>
                      setDelays((p) => ({
                        ...p,
                        discover_target_delay_seconds: Number(v ?? 0.55),
                      }))
                    }
                    addonAfter="秒"
                    style={{ width: 115 }}
                  />
                </div>

                <Divider style={{ margin: '4px 0' }} />

                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <Text strong>起手换牌面板就绪延时</Text>
                    <div style={{ fontSize: 12, color: 'var(--hs-text-muted)' }}>
                      进入换牌阶段等待起始手牌飞入屏幕中央
                    </div>
                  </div>
                  <InputNumber
                    step={0.5}
                    min={0.5}
                    max={60}
                    value={delays.mulligan_ready_delay_seconds}
                    onChange={(v) =>
                      setDelays((p) => ({
                        ...p,
                        mulligan_ready_delay_seconds: Number(v ?? 18.0),
                      }))
                    }
                    addonAfter="秒"
                    style={{ width: 115 }}
                  />
                </div>

                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <Text strong>换牌勾选后确认延迟</Text>
                    <div style={{ fontSize: 12, color: 'var(--hs-text-muted)' }}>
                      点击替换卡牌与按下「确认」按钮之间的间隔
                    </div>
                  </div>
                  <InputNumber
                    step={0.05}
                    min={0.1}
                    max={3}
                    value={delays.mulligan_post_ocr_delay_seconds}
                    onChange={(v) =>
                      setDelays((p) => ({
                        ...p,
                        mulligan_post_ocr_delay_seconds: Number(v ?? 0.4),
                      }))
                    }
                    addonAfter="秒"
                    style={{ width: 115 }}
                  />
                </div>
              </div>
            </div>

            <div style={{ marginTop: 24, display: 'flex', justifyContent: 'flex-end' }}>
              <Button
                type="primary"
                loading={savingDelays}
                icon={<FloppyDisk size={16} />}
                onClick={handleSaveDelays}
              >
                保存等待时间
              </Button>
            </div>
          </div>
        </div>
      </Col>
    </Row>
  );
};
