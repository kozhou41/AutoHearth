import type { LogEntry, StatusSnapshot } from './types';

export interface Operation {
  time: string;
  action: string;
  result: '执行中' | '待确认' | '成功' | '未确认' | '失败' | '已跳过';
}

function textOf(entry: LogEntry) {
  return (entry.clean || entry.msg || entry.text || '').trim();
}

function timeOf(entry: LogEntry) {
  return entry.t || entry.time || entry.ts || '';
}

export function parseLatestStrategy(
  logs: LogEntry[],
  options?: { allowBoxFallback?: boolean },
) {
  const allowBoxFallback = Boolean(options?.allowBoxFallback);
  const plan = {
    turn: null as number | null,
    winProb: null as number | null,
    lethal: false,
    steps: [] as string[],
    mulliganSummary: '',
    timestamp: '',
  };
  for (let i = logs.length - 1; i >= 0; i--) {
    const line = textOf(logs[i]);
    if (/The last game last for|自动化结束|正在匹配对手|等待对手操作|对手回合开始/.test(line)) break;
    if (/\[(策略换牌|换牌推荐)\]/.test(line)) {
      plan.mulliganSummary = line.replace(/^.*\[(策略换牌|换牌推荐)\]\s*/, '');
      break;
    }
    const isPilotStrategy = line.includes('[策略推荐]');
    const isBoxRecommendation = allowBoxFallback && line.includes('[推荐]') && !isPilotStrategy;
    if (!isPilotStrategy && !isBoxRecommendation) continue;
    if (isPilotStrategy && /动作实体已失效|等待下一帧重算/.test(line)) continue;
    if (isBoxRecommendation) {
      const prob = line.match(/(?:AI)?(?:预估)?胜率\s*[:：]?\s*([\d.]+)%/);
      const boxBody = line.replace(/^.*?\[推荐\]\s*/, '').replace(/^原文[：:]\s*/, '').trim();
      if (!boxBody) continue;
      plan.winProb = prob ? Number(prob[1]) : null;
      plan.timestamp = timeOf(logs[i]);
      plan.steps = [boxBody];
      break;
    }
    const turn = line.match(/(?:\]\s*T|回合\s*)(\d+)/);
    const prob = line.match(/胜率\s*([\d.]+)%/);
    plan.turn = turn ? Number(turn[1]) : null;
    plan.winProb = prob ? Number(prob[1]) : null;
    plan.timestamp = timeOf(logs[i]);
    plan.lethal = line.includes('斩杀');
    const content = line.replace(/^.*?\[策略推荐\]\s*(?:T\d+\s*)?/, '');
    const body = content.replace(/^[^：:]+[：:]\s*/, '').trim();
    if (content.startsWith('换牌决策')) {
      plan.mulliganSummary = body;
      break;
    }
    const route = body.split(/\s*[|｜]\s*(?:当前执行|当前推荐|备选)/)[0];
    // A target arrow belongs to its action. Only a numbered arrow starts another step.
    plan.steps = route.split(/\s*(?:→|->)\s*(?=\d+\.\s)/)
      .map(step => step.replace(/^\d+\.\s*/, '').trim()).filter(Boolean);
    break;
  }
  return plan;
}

function operationRows(logs: LogEntry[], options?: { isBoxMode?: boolean }) {
  const isBoxMode = Boolean(options?.isBoxMode);
  const rows: Operation[] = [];
  for (const entry of logs) {
    const line = textOf(entry);
    const start = line.match(/\[执行\]\s*(.+)/);
    const last = rows.at(-1);
    const pending = last && (last.result === '执行中' || last.result === '待确认');
    if (start) {
      if (pending) last.result = '未确认';
      const retry = last?.result === '未确认' && last.action.replace(/^重试 · /, '') === start[1];
      rows.push({ time: timeOf(entry), action: (retry ? '重试 · ' : '') + start[1], result: '执行中' });
    } else if (pending) {
      if (line.includes('[操作确认]')) last.result = '成功';
      else if (line.includes('[操作失败]')) last.result = '失败';
      else if (line.includes('拉黑跳过')) last.result = '已跳过';
      else if (line.includes('未确认')) last.result = '未确认';
      else if (line.includes('执行结果：')) {
        if (isBoxMode && /执行结果：已(?:执行|选择|请求|使用|攻击|结束|点击|提交|交易|预备)/.test(line)) {
          last.result = '成功';
        } else {
          last.result = '待确认';
        }
      }
    }
  }
  return rows.slice(-5);
}

function standbyPresentation(
  status: StatusSnapshot,
  fsmState: string,
  automatic: boolean,
): { phase: string; hint: string } {
  if (!automatic) {
    return {
      phase: '备战待命',
      hint: '进入对局后将自动展示实时打法推荐',
    };
  }
  if (status.starting && !status.running) {
    return {
      phase: '准备中',
      hint: '正在初始化引擎与对局状态…',
    };
  }
  switch (fsmState) {
    case 'Main Menu':
    case 'Wait Main Menu':
      return { phase: '主界面', hint: '正在主界面进入传统对战…' };
    case 'Choosing Hero':
      return { phase: '备战选牌', hint: '正在确认套牌并准备开始匹配…' };
    case 'Match Opponent':
      return { phase: '匹配对手', hint: '正在搜寻对手，请稍候…' };
    case 'Quitting Battle':
      return { phase: '对局结算', hint: '正在结算本局并准备下一场…' };
    case 'Leave HS':
      return { phase: '等待炉石', hint: '等待炉石传说窗口就绪…' };
    case 'Error':
      return { phase: '状态恢复', hint: '正在检测画面并尝试自动恢复…' };
    default:
      return {
        phase: status.match?.state_label || status.state_label || '备战中',
        hint: '正在等待进入对局…',
      };
  }
}

export function matchView(status: StatusSnapshot | null, logs: LogEntry[]) {
  const match = status?.match;
  const isStandby = Boolean(match?.standby);
  const active = Boolean(status?.running || status?.starting || status?.advising);
  if (!match || !active || (!status?.in_game && !isStandby)) return null;
  const automatic = Boolean((status.running || status.starting) && !status.advising);
  const isBoxMode = status.strategy.key === 'hsbox';
  const isSdkStrategy = /^(?:rule|ext|http):/.test(status.strategy.key);
  const deckLabel = isBoxMode
    ? status.box_dom?.enabled === false
      ? '盒子 OCR'
      : '盒子 DOM'
    : isSdkStrategy && status.strategy.label
      ? status.strategy.label
          .replace(/^(?:外部策略|内置规则|远程策略)\s*·\s*/, '')
          .replace(/\s+v\d[\w.-]*$/, '')
          .trim() || status.strategy.key
      : status.strategy.key.replace(/^hearthpilot:/, '');

  if (isStandby) {
    const fsmState = match.fsm_state || status.state || '';
    const { phase, hint } = standbyPresentation(status, fsmState, automatic);
    const recentEvents: { time: string; text: string }[] = [];
    for (const entry of logs.slice(-24)) {
      const line = textOf(entry);
      if (!line) continue;
      let text = '';
      if (/开始匹配|已点「开始匹配」/.test(line)) text = '已点击开始匹配';
      else if (/选择套牌界面|进入匹配/.test(line)) text = '已进入选套牌界面';
      else if (/正在进入传统对战|进入传统对战/.test(line)) text = '正在进入传统对战';
      else if (/你赢得了这场对战/.test(line)) text = '上局胜利，准备下一局';
      else if (/你输掉了这场对战/.test(line)) text = '上局结束，准备下一局';
      else if (['WARN', 'ERROR'].includes(entry.eff_level || entry.level)) text = line;
      if (text && recentEvents.at(-1)?.text !== text) recentEvents.push({ time: timeOf(entry), text });
    }
    return {
      id: match.id,
      standby: true,
      statusHint: hint,
      automatic,
      deck: deckLabel,
      dockRight: isBoxMode,
      turn: null as number | null,
      phase,
      plan: parseLatestStrategy([]),
      operations: [] as Operation[],
      events: recentEvents.slice(-2),
      window: match.window,
    };
  }

  const current = logs.filter(entry => entry.match_id === match.id);
  const opponent = !match.mulligan && match.our_turn === false;
  let plan = parseLatestStrategy(current, { allowBoxFallback: isBoxMode });
  if (!automatic && plan.timestamp && !match.recommendation) plan = parseLatestStrategy([]);
  if (!automatic && match.recommendation) {
    plan = parseLatestStrategy(
      [{ level: 'INFO', t: plan.timestamp, msg: match.recommendation }],
      { allowBoxFallback: isBoxMode },
    );
  }
  const lastPlanWinProb = plan.winProb;
  if (opponent || (match.turn && plan.turn && plan.turn !== match.turn)) plan = parseLatestStrategy([]);
  if (!match.mulligan && plan.winProb == null) {
    const domWinRate =
      isBoxMode && status.box_context?.connected !== false ? status.box_context?.win_rate : null;
    const concedeWinRate = status.concede_detect?.rate;
    const fallbackWinRate =
      typeof domWinRate === 'number' && Number.isFinite(domWinRate) && domWinRate >= 0 && domWinRate <= 100
        ? domWinRate
        : typeof concedeWinRate === 'number' && Number.isFinite(concedeWinRate) && concedeWinRate >= 0 && concedeWinRate <= 100
          ? concedeWinRate
          : typeof lastPlanWinProb === 'number' && Number.isFinite(lastPlanWinProb) && lastPlanWinProb >= 0 && lastPlanWinProb <= 100
            ? lastPlanWinProb
            : null;
    if (fallbackWinRate !== null) {
      plan = { ...plan, winProb: fallbackWinRate };
    }
  }
  const events: { time: string; text: string }[] = [];
  for (const entry of current) {
    const line = textOf(entry);
    if (/\[执行\]|\[操作确认\]|\[操作失败\]|执行结果：|未确认/.test(line)) continue;
    let text = '';
    if (/发现\/技能选择/.test(line)) text = '触发发现或技能选择';
    else if (/等待对手操作|对手回合开始/.test(line)) text = '对手回合开始';
    else if (/轮到己方操作|我方回合开始|我方出牌阶段/.test(line)) text = '我方回合开始';
    else if (/换牌决策|起手换牌|策略换牌/.test(line)) text = '起手换牌';
    else if (/抽到 \d+ 张牌/.test(line)) text = line.split('，')[0];
    else if (['WARN', 'ERROR'].includes(entry.eff_level || entry.level)) text = line;
    if (text && events.at(-1)?.text !== text) events.push({ time: timeOf(entry), text });
  }
  return {
    id: match.id,
    standby: false,
    statusHint: '',
    automatic,
    deck: deckLabel,
    dockRight: isBoxMode,
    turn: match.turn || plan.turn,
    phase: match.mulligan ? '起手换牌' : opponent ? '对手回合' : '我方回合',
    plan,
    operations: automatic ? operationRows(current, { isBoxMode }) : [],
    events: events.slice(automatic ? -2 : -3),
    window: match.window,
  };
}

export type OverlayData = NonNullable<ReturnType<typeof matchView>> & { dark: boolean; compact?: boolean };
