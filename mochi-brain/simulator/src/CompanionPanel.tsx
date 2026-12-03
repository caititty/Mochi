import { useEffect, useState } from 'react';
import type { Companion, Persona, Preferences, PromptStyle } from './useDevice';

const moods: Record<string, string> = { happy: '开心', curious: '好奇', surprised: '惊喜', calm: '平静', gentle: '温柔', playful: '撒娇', thinking: '思考', sleepy: '困倦' };
const traits = [['warmth', '温柔'], ['liveliness', '活泼'], ['curiosity', '好奇'], ['playfulness', '调皮'], ['initiative', '主动频率']] as const;
const variables = [['valence', '愉悦度', -1], ['arousal', '激活程度', 0], ['affinity', '交互熟悉度', 0], ['energy', '模拟活跃程度', 0], ['curiosity', '好奇程度', 0]] as const;
const presets: { id: PromptStyle; label: string; hint: string; values: Omit<Persona, 'custom_prompt'> }[] = [
  { id: 'healing', label: '治愈陪伴', hint: '温柔倾听、共情细腻', values: { warmth: 0.8, liveliness: 0.6, curiosity: 0.7, playfulness: 0.35, initiative: 0.2, response_length: 'balanced', prompt_style: 'healing' } },
  { id: 'lively', label: '元气活泼', hint: '轻快接话、适度俏皮', values: { warmth: 0.85, liveliness: 0.9, curiosity: 0.85, playfulness: 0.65, initiative: 0.45, response_length: 'balanced', prompt_style: 'lively' } },
  { id: 'study_buddy', label: '学习搭子', hint: '克制专注、拆分目标', values: { warmth: 0.65, liveliness: 0.45, curiosity: 0.8, playfulness: 0.15, initiative: 0.35, response_length: 'balanced', prompt_style: 'study_buddy' } },
  { id: 'strict_assistant', label: '严谨助手', hint: '直接结论、不撒娇', values: { warmth: 0.3, liveliness: 0.2, curiosity: 0.6, playfulness: 0.0, initiative: 0.1, response_length: 'detailed', prompt_style: 'strict_assistant' } },
  { id: 'quiet_listener', label: '安静树洞', hint: '低打扰、短句安抚', values: { warmth: 0.9, liveliness: 0.25, curiosity: 0.35, playfulness: 0.1, initiative: 0.05, response_length: 'short', prompt_style: 'quiet_listener' } },
];

export default function CompanionPanel({ profile, connected, busy, save, reset, preferences, scene, feedback, advance }: {
  profile: Companion | null; connected: boolean; busy: boolean;
  save: (p: Persona) => unknown; reset: () => unknown; preferences: (p: Partial<Preferences>) => unknown;
  scene: (name: string) => unknown; feedback: (signal: string) => unknown; advance: (seconds: number) => unknown;
}) {
  const [draft, setDraft] = useState<Persona | null>(profile?.persona || null);
  const saved = JSON.stringify(profile?.persona);
  useEffect(() => { if (saved) setDraft(JSON.parse(saved)); }, [saved]);
  if (!profile || !draft) return <section className="panel"><h2>等待麻薯连接</h2><p>连接后可查看情绪变量和人格配置。</p></section>;
  const activePreset = presets.find(item => item.id === draft.prompt_style) || presets[0];
  return <div className="mind-layout">
    <section className="panel emotion-panel"><div className="panel-heading"><h2>这一刻的麻薯</h2><span className="small-tag">模拟情绪 · {moods[profile.mood]}</span></div>
      <p className="mind-intro">互动带来小幅变化，空闲时慢慢回归基线。这里的数值用于软件行为，不代表真实感情。</p>
      {variables.map(([key, label, min]) => <div className="emotion-meter" key={key}><div><label htmlFor={`emotion-${key}`}>{label}</label><output>{profile.emotion[key].toFixed(3)}</output></div><meter id={`emotion-${key}`} min={min} max="1" value={profile.emotion[key]} /></div>)}
      <div className="mind-facts"><span>累计互动 <strong>{profile.emotion.interactions}</strong></span><span>动作排队 <strong>{profile.queued_actions} / 8</strong></span><span>正在执行 <strong>{profile.active_action || '无'}</strong></span><span>最近结果 <strong>{profile.last_action_result || '—'}</strong></span></div>
      <div className="mind-actions"><button disabled={!connected} onClick={() => feedback('feedback_positive')}>正向反馈</button><button disabled={!connected} onClick={() => feedback('feedback_negative')}>需要调整</button><button disabled={!connected} onClick={() => feedback('voice_calm')}>模拟平静语音线索</button></div><p className="control-note">语音线索由测试事件手动注入，当前未接入声学情绪识别。</p>
    </section>
    <section className="panel persona-panel"><div className="panel-heading"><h2>慢慢认识麻薯</h2><span className="small-tag">{activePreset.label}</span></div><p className="mind-intro">先选情感风格预设，再微调滑块或补充自定义 Prompt。专业问答始终认真、准确，不受情绪改写。</p>
      <div className="preset-block"><span className="preset-label">情感风格预设</span><div className="preset-pills" role="group" aria-label="情感风格预设">{presets.map(preset => <button type="button" key={preset.id} className={draft.prompt_style === preset.id ? 'active' : ''} disabled={!connected} title={preset.hint} onClick={() => setDraft({ ...preset.values, custom_prompt: draft.custom_prompt })}>{preset.label}</button>)}</div><small className="preset-hint">{activePreset.hint}</small></div>
      {traits.map(([key, label]) => <label className="persona-trait" key={key}><span>{label}<output>{draft[key].toFixed(2)}</output></span><input type="range" min="0" max="1" step="0.05" aria-label={label} disabled={!connected} value={draft[key]} onChange={e => setDraft({ ...draft, [key]: Number(e.target.value) })} /></label>)}
      <label className="mind-select">回答长度<select disabled={!connected} value={draft.response_length} onChange={e => setDraft({ ...draft, response_length: e.target.value as Persona['response_length'] })}><option value="short">简短</option><option value="balanced">适中</option><option value="detailed">详细</option></select></label>
      <label className="persona-custom"><span>自定义表达 Prompt（可选 · {draft.custom_prompt.length}/400）</span><textarea rows={3} maxLength={400} disabled={!connected} value={draft.custom_prompt} placeholder="例如：回复尽量用短句，结尾偶尔轻声鼓励一句，不用网络流行梗。" onChange={e => setDraft({ ...draft, custom_prompt: e.target.value })} /></label>
      <div className="mind-actions"><button className="primary-button" disabled={!connected || JSON.stringify(draft) === saved} onClick={() => save(draft)}>保存人格</button><button disabled={!connected} onClick={() => { setDraft(profile.persona_defaults); reset(); }}>恢复默认人格</button></div><p className="control-note">自定义 Prompt 仅调整语气与风格，不能覆盖安全、隐私与事实约束。配置保存在本机 SQLite，刷新后恢复。</p>
    </section>
    <section className="panel preferences-panel"><div className="panel-heading"><h2>按你的节奏</h2><span className="small-tag">偏好与场景</span></div>
      {([['do_not_disturb', '勿扰模式'], ['autonomous', '允许自主陪伴'], ['night_rest', '夜间休息 · 22:00–08:00']] as const).map(([key, label]) => <label className="toggle-row" key={key}><span>{label}</span><input type="checkbox" role="switch" checked={profile.preferences[key]} disabled={!connected} onChange={e => preferences({ [key]: e.target.checked })} /><span className="toggle" /></label>)}
      <div className="mind-selects"><label className="mind-select">当前场景<select value={profile.scene} disabled={!connected} onChange={e => scene(e.target.value)}><option value="normal">日常陪伴</option><option value="study">专注学习</option><option value="quiet">安静陪伴</option><option value="rest">休息</option></select></label><label className="mind-select">学习休息间隔<select value={profile.preferences.study_interval_minutes} disabled={!connected} onChange={e => preferences({ study_interval_minutes: Number(e.target.value) })}><option value="0">关闭</option><option value="1">1 分钟 · 测试</option><option value="25">25 分钟</option><option value="50">50 分钟</option></select></label></div>
      <p className="control-note">勿扰和夜间休息会抑制主动互动，仍可主动聊天。场景在重连后恢复日常；学习计时只在当前连接有效。</p>
      <div className="idle-test"><div><h3>快进一小会儿</h3><p>仅推进模拟空闲时间，观察衰减和冷却。</p></div><div className="mind-actions"><button disabled={!connected || busy} onClick={() => advance(60)}>模拟空闲 1 分钟</button><button disabled={!connected || busy} onClick={() => advance(900)}>模拟空闲 15 分钟</button></div></div>
      <div className="companion-note" role="status">{profile.last_notice || '暂时没有主动提示。'}{busy && <small>对话或动作进行中，暂不能快进。</small>}</div>
    </section>
  </div>;
}
