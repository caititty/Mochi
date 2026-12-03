import { useState, type FormEvent } from 'react';
import Mochi, { PRESET_RIGS, type EyeStyle, type FaceEffect, type FaceRig, type MouthStyle, type VisualExpression } from './Mochi';
import {
  EFFECT_OPTIONS,
  EXPRESSION_SHORT,
  EYE_OPTIONS,
  MOUTH_OPTIONS,
  deleteCustomFace,
  inferDialogueFace,
  loadCustomFaces,
  saveCustomFace,
  type CustomFaceRule,
} from './attitude';

type SandboxEmotion = { valence: number; arousal: number; affinity: number; energy: number; curiosity: number };
type AttitudePreset = {
  id: string;
  label: string;
  toneTag: string;
  sample: string;
  expression: VisualExpression;
  mildExpression?: VisualExpression;
  strongExpression?: VisualExpression;
  action: string;
  reply: string;
  strongReply?: string;
  delta: Partial<SandboxEmotion>;
};

const BASE_EMOTION: SandboxEmotion = { valence: 0.2, arousal: 0.35, affinity: 0.25, energy: 0.7, curiosity: 0.55 };

const ACTION_META: { id: string; label: string }[] = [
  { id: '', label: '静止' },
  { id: 'wag_tail', label: '摇尾巴' },
  { id: 'nod', label: '点头' },
  { id: 'blink_request', label: '眨眼' },
  { id: 'rest', label: '休息' },
];

const ATTITUDES: AttitudePreset[] = [
  { id: 'praise', label: '温柔夸奖', toneTag: '正向鼓励', sample: '麻薯今天表现真棒，谢谢你陪着我！', expression: 'smile', strongExpression: 'proud', action: 'wag_tail', reply: '嘿嘿，被你夸得尾巴都要摇飞啦 ♡', strongReply: '真的吗！那我今天就是最厉害的小麻薯 ✨', delta: { valence: 0.22, arousal: 0.14, affinity: 0.12 } },
  { id: 'affection', label: '撒娇亲近', toneTag: '亲密互动', sample: '麻薯贴贴，最喜欢毛绒绒的你啦~', expression: 'shy', mildExpression: 'playful', action: 'wag_tail', reply: '呜…突然贴这么近，耳朵都要变暖了。', strongReply: '好、好喜欢你！再摸一下头嘛 > <', delta: { valence: 0.2, arousal: 0.12, affinity: 0.18 } },
  { id: 'surprise', label: '突然惊喜', toneTag: '高唤醒正向', sample: '哇！告诉你一个超级大好消息！', expression: 'surprised', action: 'wag_tail', reply: '哇！什么好消息，快点告诉我！', delta: { valence: 0.18, arousal: 0.28, curiosity: 0.16 } },
  { id: 'tease', label: '傲娇挑衅', toneTag: '调侃逗趣', sample: '哼，这题你肯定答不出来吧？', expression: 'proud', mildExpression: 'playful', action: 'nod', reply: '哼哼，别小看麻薯，放马过来吧！', delta: { valence: 0.08, arousal: 0.16, curiosity: 0.14 } },
  { id: 'curious', label: '好奇追问', toneTag: '探索提问', sample: '咦，这个现象背后是什么原理呀？', expression: 'curious', action: 'nod', reply: '咦？这个问题好有意思，我们一起看看！', delta: { curiosity: 0.24, arousal: 0.1, energy: -0.04 } },
  { id: 'serious', label: '严肃探讨', toneTag: '理性专注', sample: '我们认真分析一下这个方案的风险。', expression: 'thinking', action: 'nod', reply: '收到，切到认真模式，先理清关键点。', delta: { curiosity: 0.14, arousal: -0.04, energy: -0.05 } },
  { id: 'tired', label: '疲惫倾诉', toneTag: '低落求助', sample: '今天好累啊，压力有点大，不太开心…', expression: 'gentle', action: 'rest', reply: '辛苦啦，先不用撑着，我安安静静陪你待一会儿。', delta: { valence: -0.06, arousal: -0.18, affinity: 0.1 } },
  { id: 'sleepy', label: '晚安哄睡', toneTag: '安静放松', sample: '好困呀，晚安，一起休息吧。', expression: 'sleepy', action: 'rest', reply: '嗯…晚安，呼吸放慢一点，好好睡一觉。', delta: { arousal: -0.25, energy: -0.22 } },
  { id: 'cold', label: '冷漠敷衍', toneTag: '疏离态度', sample: '哦，随便吧，别来烦我。', expression: 'sad', mildExpression: 'neutral', action: '', reply: '好吧…那我先乖乖退到一边，你想聊时再叫我。', delta: { valence: -0.22, arousal: -0.14, affinity: -0.08 } },
  { id: 'scold', label: '严厉批评', toneTag: '负向强硬', sample: '你怎么又搞砸了，真笨真烦！', expression: 'pout', mildExpression: 'sad', action: '', reply: '呜…对不起嘛，我下次一定认真听，别生气啦。', strongReply: '唔，知道错了…耳朵都耷拉下来了。', delta: { valence: -0.28, arousal: 0.1, affinity: -0.1 } },
];

function clamp(v: number, min: number, max: number) {
  return Math.max(min, Math.min(max, v));
}

export default function SandboxPanel() {
  const [modeTab, setModeTab] = useState<'attitudes' | 'studio'>('attitudes');
  const [expression, setExpression] = useState<VisualExpression>('neutral');
  const [rig, setRig] = useState<FaceRig>({ ...PRESET_RIGS.neutral });
  const [action, setAction] = useState<string>('');
  const [intensity, setIntensity] = useState<number>(0.75);
  const [attitudeLabel, setAttitudeLabel] = useState<string>('待触发');
  const [faceLabel, setFaceLabel] = useState<string>('平静');
  const [reason, setReason] = useState<string>('点击右侧态度卡片、输入任意句子，或切到「自由捏脸」定制无限组合表情。');
  const [bubble, setBubble] = useState<string>('不仅限预设，你可以自由组合眼型、嘴型、眼神、耳朵和特效 ✦');
  const [emotion, setEmotion] = useState<SandboxEmotion>(BASE_EMOTION);
  const [draft, setDraft] = useState<string>('');
  const [log, setLog] = useState<{ id: number; text: string; attitude: string; expression: string }[]>([]);

  // Custom face studio state
  const [customName, setCustomName] = useState<string>('');
  const [customKeywords, setCustomKeywords] = useState<string>('');
  const [customFaces, setCustomFaces] = useState<CustomFaceRule[]>(() => loadCustomFaces());

  function triggerPreset(preset: AttitudePreset) {
    const resolvedExpr: VisualExpression =
      intensity < 0.45 && preset.mildExpression
        ? preset.mildExpression
        : intensity >= 0.85 && preset.strongExpression
          ? preset.strongExpression
          : preset.expression;
    const resolvedReply = intensity >= 0.85 && preset.strongReply ? preset.strongReply : preset.reply;
    const resolvedAction = intensity < 0.4 && preset.action === 'wag_tail' ? 'blink_request' : preset.action;
    const nextRig: FaceRig = { ...PRESET_RIGS[resolvedExpr] };
    // Modulate brow & ear expressiveness smoothly with intensity
    nextRig.browTilt = clamp(nextRig.browTilt * (0.5 + intensity * 0.65), -1, 1);
    nextRig.earDroop = clamp(nextRig.earDroop * (0.5 + intensity * 0.65), -1, 1);

    const shortName = EXPRESSION_SHORT.find(e => e.id === resolvedExpr)?.label || resolvedExpr;
    setExpression(resolvedExpr);
    setRig(nextRig);
    setAction(resolvedAction);
    setFaceLabel(shortName);
    setAttitudeLabel(`${preset.label} · ${preset.toneTag}`);
    setBubble(resolvedReply);
    setReason(`预设态度「${preset.label}」（强度 ${Math.round(intensity * 100)}%）→ 动态表情「${shortName}」`);
    setEmotion(prev => ({
      valence: clamp(prev.valence + (preset.delta.valence || 0) * intensity, -1, 1),
      arousal: clamp(prev.arousal + (preset.delta.arousal || 0) * intensity, 0, 1),
      affinity: clamp(prev.affinity + (preset.delta.affinity || 0) * intensity, 0, 1),
      energy: clamp(prev.energy + (preset.delta.energy || 0) * intensity, 0, 1),
      curiosity: clamp(prev.curiosity + (preset.delta.curiosity || 0) * intensity, 0, 1),
    }));
    setLog(items => [{ id: Date.now() + Math.random(), text: preset.sample, attitude: preset.label, expression: shortName }, ...items].slice(0, 6));
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!draft.trim()) return;
    const text = draft.trim();
    const inferred = inferDialogueFace(text, undefined, 'neutral');
    const nextRig: FaceRig = {
      ...inferred.rig,
      browTilt: clamp(inferred.rig.browTilt * (0.55 + intensity * 0.55), -1, 1),
      earDroop: clamp(inferred.rig.earDroop * (0.55 + intensity * 0.55), -1, 1),
    };
    setExpression(inferred.expression);
    setRig(nextRig);
    setFaceLabel(inferred.label);
    setAttitudeLabel(inferred.tone || '动态组合识别');
    setBubble(`收到你的话啦，现在是「${inferred.label}」状态！`);
    setReason(`自由语句识别 → 组合表情「${inferred.label}」（眼型:${nextRig.eyeStyle} / 嘴型:${nextRig.mouthStyle} / 特效:${nextRig.effect}）`);
    setLog(items => [{ id: Date.now() + Math.random(), text, attitude: inferred.tone || '自由语句', expression: inferred.label }, ...items].slice(0, 6));
    setDraft('');
  }

  function saveCustom(event: FormEvent) {
    event.preventDefault();
    const name = customName.trim();
    const keywords = customKeywords.split(/[,，、\s]+/).map(s => s.trim()).filter(Boolean);
    if (!name || !keywords.length) return;
    const next = saveCustomFace({ id: crypto.randomUUID(), name, keywords, rig: { ...rig }, action });
    setCustomFaces(next);
    setAttitudeLabel(`已保存自定义 · ${name}`);
    setFaceLabel(name);
    setReason(`自定义表情「${name}」已保存！在主页面「陪伴」聊到「${keywords.join(' / ')}」时会自动触发。`);
    setCustomName('');
    setCustomKeywords('');
  }

  function resetSandbox() {
    setExpression('neutral');
    setRig({ ...PRESET_RIGS.neutral });
    setAction('');
    setFaceLabel('平静');
    setAttitudeLabel('已重置');
    setBubble('呼——回到初始安静状态啦。');
    setReason('沙箱状态已清空，不影响主页面的真实情绪与记忆数据。');
    setEmotion(BASE_EMOTION);
    setLog([]);
  }

  return <div className="sandbox-layout">
    <section className="panel sandbox-stage-panel" aria-label="表情预览沙箱">
      <div className="panel-heading">
        <h2>麻薯动态表情舞台</h2>
        <span className="small-tag">{attitudeLabel}</span>
      </div>
      <div className="pet-stage sandbox-stage">
        <div className="stage-orbit orbit-one" /><div className="stage-orbit orbit-two" />
        <span className="floating-note">{bubble}</span>
        <Mochi expression={expression} rig={rig} action={action} offline={false} />
        <div className="pet-caption">
          <span className="mood-dot" />当前表情：{faceLabel}
          <span className="caption-divider" />
          动作：{ACTION_META.find(a => a.id === action)?.label || '静止'}
        </div>
      </div>
      <div className="sandbox-reason" role="status">{reason}</div>

      <div className="sandbox-direct">
        <div className="sandbox-subhead"><span>12 个基础模板（可作捏脸起点）</span></div>
        <div className="preset-pills" role="group" aria-label="表情直选">
          {EXPRESSION_SHORT.map(item => (
            <button type="button" key={item.id} className={faceLabel === item.label ? 'active' : ''}
              onClick={() => { setExpression(item.id); setRig({ ...PRESET_RIGS[item.id] }); setFaceLabel(item.label); setAttitudeLabel(`模板 · ${item.label}`); setReason(`已载入「${item.label}」基础模板，可切到「自由捏脸」继续微调。`); }}>
              {item.label}
            </button>
          ))}
        </div>
        <div className="sandbox-subhead"><span>叠加动作动画</span></div>
        <div className="preset-pills" role="group" aria-label="动作直选">
          {ACTION_META.map(item => (
            <button type="button" key={item.id || 'none'} className={action === item.id ? 'active' : ''}
              onClick={() => setAction(item.id)}>
              {item.label}
            </button>
          ))}
        </div>
      </div>

      <div className="sandbox-meters">
        <div className="sandbox-subhead">
          <span>沙箱实时情绪（独立隔离，不写库）</span>
          <button type="button" className="text-button" onClick={resetSandbox}>重置沙箱</button>
        </div>
        <div className="sandbox-meter-grid">
          {([['valence', '愉悦度', -1], ['arousal', '激活度', 0], ['affinity', '亲密度', 0], ['energy', '活跃度', 0], ['curiosity', '好奇度', 0]] as const).map(([key, label, min]) => (
            <div className="sandbox-meter-item" key={key}>
              <div><span>{label}</span><output>{emotion[key].toFixed(2)}</output></div>
              <meter min={min} max="1" value={emotion[key]} />
            </div>
          ))}
        </div>
      </div>
    </section>

    <section className="panel sandbox-console-panel" aria-label="态度与自由捏脸控制台">
      <div className="panel-heading">
        <h2>{modeTab === 'attitudes' ? '不同态度实验台' : '自由捏表情工坊'}</h2>
        <div className="sandbox-mode-switch" role="tablist">
          <button type="button" role="tab" aria-selected={modeTab === 'attitudes'} className={modeTab === 'attitudes' ? 'active' : ''} onClick={() => setModeTab('attitudes')}>态度测试</button>
          <button type="button" role="tab" aria-selected={modeTab === 'studio'} className={modeTab === 'studio' ? 'active' : ''} onClick={() => setModeTab('studio')}>自由捏脸 ({customFaces.length})</button>
        </div>
      </div>

      {modeTab === 'attitudes' ? <>
        <form className="sandbox-input-form" onSubmit={onSubmit}>
          <label>
            <span>输入任意一句话（支持识别无语、晕头、爱心眼、大笑、吐舌等组合表情及你自定义的规则）</span>
            <div className="sandbox-input-row">
              <input value={draft} maxLength={200} onChange={e => setDraft(e.target.value)}
                placeholder="试试：好无语啊 / 太难了看不懂 / 哈哈笑死我了 / 略略略 / 超喜欢你" />
              <button className="primary-button" type="submit" disabled={!draft.trim()}>测试反应</button>
            </div>
          </label>
          <label className="persona-trait sandbox-intensity">
            <span>态度语气强度<output>{intensity < 0.45 ? '轻度' : intensity >= 0.85 ? '强烈' : '中度'} · {Math.round(intensity * 100)}%</output></span>
            <input type="range" min="0.2" max="1" step="0.05" value={intensity} onChange={e => setIntensity(Number(e.target.value))} />
          </label>
        </form>

        <div className="sandbox-subhead"><span>点击预设态度，观察表情与反应差异</span></div>
        <div className="attitude-grid">
          {ATTITUDES.map(item => (
            <button type="button" className="attitude-card" key={item.id} onClick={() => triggerPreset(item)}>
              <div className="attitude-card-top">
                <strong>{item.label}</strong>
                <span>{item.toneTag}</span>
              </div>
              <p>“{item.sample}”</p>
              <small>→ {EXPRESSION_SHORT.find(e => e.id === item.expression)?.label}{item.action ? ` · ${ACTION_META.find(a => a.id === item.action)?.label}` : ''}</small>
            </button>
          ))}
        </div>

        {log.length > 0 && <div className="sandbox-log">
          <div className="sandbox-subhead"><span>最近触发记录</span></div>
          <ul>
            {log.map(entry => <li key={entry.id}><strong>{entry.attitude}</strong> → <em>{entry.expression}</em><span>{entry.text}</span></li>)}
          </ul>
        </div>}
      </> : <div className="studio-panel">
        <p className="control-note">自由组合 10 种眼型 × 8 种嘴型 × 10 种特效 + 眉毛/视线/耳朵/脸红，保存后在主页面「陪伴」真实对话里自动生效。</p>
        <div className="studio-selects">
          <label className="mind-select">眼型<select value={rig.eyeStyle} onChange={e => { setRig({ ...rig, eyeStyle: e.target.value as EyeStyle }); setFaceLabel('自定义捏脸'); }}>{EYE_OPTIONS.map(o => <option key={o.id} value={o.id}>{o.label}</option>)}</select></label>
          <label className="mind-select">嘴型<select value={rig.mouthStyle} onChange={e => { setRig({ ...rig, mouthStyle: e.target.value as MouthStyle }); setFaceLabel('自定义捏脸'); }}>{MOUTH_OPTIONS.map(o => <option key={o.id} value={o.id}>{o.label}</option>)}</select></label>
          <label className="mind-select">情绪特效<select value={rig.effect} onChange={e => { setRig({ ...rig, effect: e.target.value as FaceEffect }); setFaceLabel('自定义捏脸'); }}>{EFFECT_OPTIONS.map(o => <option key={o.id} value={o.id}>{o.label}</option>)}</select></label>
        </div>
        <div className="studio-sliders">
          <label className="persona-trait"><span>眉毛角度（委屈 ↔ 生气）<output>{rig.browTilt.toFixed(2)}</output></span><input type="range" min="-1" max="1" step="0.05" value={rig.browTilt} onChange={e => setRig({ ...rig, browTilt: Number(e.target.value) })} /></label>
          <label className="persona-trait"><span>视线左右（左看 ↔ 右看）<output>{rig.gazeX.toFixed(2)}</output></span><input type="range" min="-1" max="1" step="0.05" value={rig.gazeX} onChange={e => setRig({ ...rig, gazeX: Number(e.target.value) })} /></label>
          <label className="persona-trait"><span>视线上下（仰望 ↔ 低头）<output>{rig.gazeY.toFixed(2)}</output></span><input type="range" min="-1" max="1" step="0.05" value={rig.gazeY} onChange={e => setRig({ ...rig, gazeY: Number(e.target.value) })} /></label>
          <label className="persona-trait"><span>耳朵姿态（竖耳 ↔ 耷拉）<output>{rig.earDroop.toFixed(2)}</output></span><input type="range" min="-1" max="1" step="0.05" value={rig.earDroop} onChange={e => setRig({ ...rig, earDroop: Number(e.target.value) })} /></label>
          <label className="persona-trait"><span>脸颊红晕<output>{rig.blush.toFixed(2)}</output></span><input type="range" min="0" max="1" step="0.05" value={rig.blush} onChange={e => setRig({ ...rig, blush: Number(e.target.value) })} /></label>
        </div>
        <form className="studio-save-form" onSubmit={saveCustom}>
          <label><span>自定义表情名称</span><input value={customName} maxLength={24} onChange={e => setCustomName(e.target.value)} placeholder="例如：摸鱼偷笑 / 惊呆斜眼" required /></label>
          <label><span>触发关键词（逗号或空格分隔）</span><input value={customKeywords} maxLength={120} onChange={e => setCustomKeywords(e.target.value)} placeholder="例如：摸鱼,偷懒,带薪发呆" required /></label>
          <button className="primary-button" type="submit" disabled={!customName.trim() || !customKeywords.trim()}>保存并绑定到真实对话</button>
        </form>
        {customFaces.length > 0 && <div className="sandbox-log">
          <div className="sandbox-subhead"><span>已保存的自定义表情（点击预览）</span></div>
          <ul>
            {customFaces.map(item => <li key={item.id} className="custom-face-row">
              <button type="button" className="text-button" onClick={() => { setRig({ ...item.rig }); setAction(item.action); setFaceLabel(item.name); setAttitudeLabel(`自定义 · ${item.name}`); }}><strong>{item.name}</strong></button>
              <span>关键词：{item.keywords.join(' / ')}</span>
              <button type="button" className="text-button danger-link" onClick={() => setCustomFaces(deleteCustomFace(item.id))}>删除</button>
            </li>)}
          </ul>
        </div>}
      </div>}
    </section>
  </div>;
}
