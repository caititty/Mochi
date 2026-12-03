import { useEffect, useRef, useState, type FormEvent } from 'react';
import Mochi, { PRESET_RIGS, type FaceRig, type VisualExpression } from './Mochi';
import CompanionPanel from './CompanionPanel';
import LibraryPanel from './LibraryPanel';
import SandboxPanel from './SandboxPanel';
import { EXPRESSION_LABELS, inferDialogueFace } from './attitude';
import { useDevice } from './useDevice';

function Icon({ name, size = 22 }: { name: string; size?: number }) {
  const paths: Record<string, React.ReactNode> = {
    heart: <path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8L12 21l8.8-8.6a5.5 5.5 0 0 0 0-7.8Z" />,
    sliders: <><path d="M4 5h16M4 12h16M4 19h16" /><circle cx="9" cy="5" r="2" /><circle cx="16" cy="12" r="2" /><circle cx="8" cy="19" r="2" /></>,
    code: <><path d="m8 7-5 5 5 5m8-10 5 5-5 5m-3-13-2 18" /></>,
    touch: <><path d="M8 13V6a2 2 0 0 1 4 0v6-2a2 2 0 0 1 4 0v2a2 2 0 0 1 4 0v5c0 4-3 6-6 6-4 0-6-3-8-6l-2-3a2 2 0 0 1 3-2l1 1Z" /><path d="M4 5 2 3m4-1v-2m10 5 2-2" /></>,
    tail: <path d="M4 17c8 5 17-1 15-8-2-6-9-4-8 0 1 3 5 1 3-1M4 17l1-4m-1 4 4 1" />,
    chat: <path d="M21 11.5a9 9 0 0 1-9 9 10 10 0 0 1-4-.8L3 21l1.3-5A9 9 0 1 1 21 11.5Z" />,
    send: <><path d="m5 5 15 7-15 7 3-7-3-7Zm3 7h12" /></>,
    power: <><path d="M12 2v10m-6-7a9 9 0 1 0 12 0" /></>,
    battery: <><rect x="2" y="6" width="18" height="12" rx="3" /><path d="M23 10v4M6 10v4m4-4v4m4-4v4" /></>,
    thermometer: <><path d="M9 14.5V5a3 3 0 0 1 6 0v9.5a5 5 0 1 1-6 0Z" /><path d="M12 9v9" /></>,
    shield: <><path d="m12 2 8 4v6c0 6-8 10-8 10S4 18 4 12V6l8-4Z" /><path d="m8 12 3 3 5-6" /></>,
    clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
    chip: <><rect x="5" y="5" width="14" height="14" rx="3" /><path d="M9 1v4m6-4v4M9 19v4m6-4v4M1 9h4m-4 6h4m14-6h4m-4 6h4" /><rect x="9" y="9" width="6" height="6" rx="1" /></>,
    sparkle: <path d="m12 2 3 7 7 3-7 3-3 7-3-7-7-3 7-3Z" />,
  };
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name] || paths.sparkle}</svg>;
}

const stateNames: Record<string, string> = { SLEEPING: '休息中', IDLE: '待机中', LISTENING: '聆听中', SPEAKING: '播放中', THINKING: '思考中', TOUCH_REACTION: '触摸回应', OFFLINE: '离线', LOW_BATTERY: '低电量', CHARGING: '充电中', SAFETY_STOP: '安全停止' };
const stageNames: Record<string, string> = { received: '收到事件', dispatched: '事件分发', rule_reaction: '规则反馈 · 无模型调用', provider_started: '模型请求开始', response_sent: '回复已发送', cancelled: '轮次已取消', action_requested: '请求模拟动作', action_completed: '动作完成回执', action_cancelled: '动作取消回执', provider_failed: 'Provider 异常' };

export default function App() {
  const device = useDevice();
  const [view, setView] = useState<'companion' | 'sandbox' | 'mind' | 'library' | 'device' | 'trace'>('companion');
  const [draft, setDraft] = useState('');
  const [battery, setBattery] = useState(80);
  const [temperature, setTemperature] = useState(28);
  const bottom = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const connected = device.connection === 'connected';
  const snap = device.snapshot;
  const blocked = !connected || !!snap?.safety_stop;
  const thinking = device.chat.some(item => item.pending);
  const asrAvailable = device.providerMode === 'mock' || device.providerServices.asr === 'http' || (device.providerMode === 'http' && !device.providerServices.asr);
  const ttsAvailable = device.providerMode === 'mock' || device.providerServices.tts === 'http' || (device.providerMode === 'http' && !device.providerServices.tts);
  const baseExpression = snap?.expression || 'neutral';
  const lastUser = [...device.chat].reverse().find(item => item.role === 'user');
  const lastMochi = [...device.chat].reverse().find(item => item.role === 'mochi' && !item.pending);
  const dialogueMood = !snap?.safety_stop && !thinking && snap?.state !== 'TOUCH_REACTION' && lastUser
    ? inferDialogueFace(lastUser.text, lastMochi?.text, baseExpression)
    : { expression: baseExpression as VisualExpression, rig: PRESET_RIGS[baseExpression], label: EXPRESSION_LABELS[baseExpression], tone: undefined };
  const expression: VisualExpression = snap?.safety_stop ? 'neutral' : thinking ? 'thinking' : dialogueMood.expression;
  const activeRig: FaceRig = snap?.safety_stop ? PRESET_RIGS.neutral : thinking ? PRESET_RIGS.thinking : dialogueMood.rig;
  const expressionCaption = snap?.safety_stop ? EXPRESSION_LABELS.neutral : thinking ? EXPRESSION_LABELS.thinking : dialogueMood.label;
  useEffect(() => { const log = bottom.current?.parentElement; log?.scrollTo({ top: log.scrollHeight, behavior: 'smooth' }); }, [device.chat]);
  useEffect(() => { if (snap) { setBattery(snap.battery_percent); setTemperature(snap.temperature_c); } }, [snap?.battery_percent, snap?.temperature_c]);
  function submit(event: FormEvent) {
    event.preventDefault();
    if (device.say(draft)) { setDraft(''); input.current?.focus(); }
  }
  const connectionLabel = { connected: '设备已连接', connecting: '正在连接', reconnecting: '正在重连', offline: '设备已断开' }[device.connection];

  return <div className="app-shell">
    <aside className="rail" aria-label="主导航">
      <div className="brand" title="Mochi"><svg viewBox="0 0 40 40" aria-hidden="true"><ellipse cx="20" cy="26" rx="11" ry="8" /><ellipse cx="9" cy="12" rx="4" ry="5" transform="rotate(-25 9 12)" /><ellipse cx="20" cy="8" rx="4" ry="5" /><ellipse cx="31" cy="12" rx="4" ry="5" transform="rotate(25 31 12)" /></svg></div>
      <div className="rail-links">
        <button className={view === 'companion' ? 'selected' : ''} onClick={() => setView('companion')} aria-label="陪伴空间" aria-pressed={view === 'companion'}><Icon name="heart" /><span>陪伴</span></button>
        <button className={view === 'sandbox' ? 'selected' : ''} onClick={() => setView('sandbox')} aria-label="表情沙箱" aria-pressed={view === 'sandbox'}><Icon name="touch" /><span>沙箱</span></button>
        <button className={view === 'mind' ? 'selected' : ''} onClick={() => setView('mind')} aria-label="情绪与人格" aria-pressed={view === 'mind'}><Icon name="sparkle" /><span>情绪</span></button>
        <button className={view === 'library' ? 'selected' : ''} onClick={() => setView('library')} aria-label="记忆与知识" aria-pressed={view === 'library'}><Icon name="chip" /><span>记忆</span></button>
        <button className={view === 'device' ? 'selected' : ''} onClick={() => setView('device')} aria-label="设备调试" aria-pressed={view === 'device'}><Icon name="sliders" /><span>设备</span></button>
        <button className={view === 'trace' ? 'selected' : ''} onClick={() => setView('trace')} aria-label="协议记录" aria-pressed={view === 'trace'}><Icon name="code" /><span>记录</span></button>
      </div>
      <div className="rail-footer"><span className="local-mark">M</span><span>LOCAL</span></div>
    </aside>

    <div className="workspace">
      <header className="topbar"><div className="wordmark">mochi<span>陪伴实验室</span></div>
        <div className="topbar-right"><span className="mode-tag">{device.providerMode === 'mock' ? 'MOCK MODE' : device.providerMode === 'llm' ? 'LLM API' : 'HTTP MODE'}</span><span className={`connection ${connected ? 'is-connected' : ''}`}><i />{connectionLabel}</span></div>
      </header>

      <main>
        <div className="page-heading"><div><div className="eyebrow">A LITTLE COMPANY, A LITTLE JOY</div><h1>{view === 'companion' ? '和麻薯，待一会儿。' : view === 'sandbox' ? '换种态度，看看麻薯的小表情。' : view === 'library' ? '把值得记住的，轻轻收好。' : view === 'mind' ? '一点点变化，慢慢熟悉。' : view === 'device' ? '看看麻薯的状态。' : '每一次互动，都有迹可循。'}</h1><p>{view === 'companion' ? '不必急着做什么，先和毛绒绒的小伙伴打个招呼吧。' : view === 'sandbox' ? '在独立沙箱里用不同语气测试麻薯的 12 种表情与动作反应，不影响正式记忆。' : view === 'library' ? '从一点偏好，到一页笔记，都有清楚的来处。' : view === 'mind' ? '看看模拟情绪，调整人格，让陪伴按你的节奏发生。' : view === 'device' ? '用虚拟遥测验证设备事件，所有控制都通过 Brain 回执更新。' : '查看当前页面会话中的真实上下行消息与执行记录。'}</p></div><div className="phase-badge"><Icon name="sparkle" size={16} />LOCAL BRAIN<span>陪伴空间</span></div></div>

        {device.notice && <div className="notice" role="status"><Icon name="chip" size={18} /><span>{device.notice}</span></div>}
        {!connected && <div className="offline-banner"><span>{device.connection === 'offline' ? '设备已断开。重连会新建会话，已保存的记忆仍在本机。' : '正在连接本地 Brain，连接恢复后就可以互动。'}</span>{device.connection === 'offline' && <button onClick={device.connect}>重新连接</button>}</div>}

        {view === 'companion' && <>
          <div className="companion-grid">
            <section className="pet-card" aria-label="虚拟麻薯">
              <div className="pet-card-top"><div className="pet-name"><span className="tiny-paw">✦</span><div><h2>麻薯 <span>Mochi</span></h2><p>你的虚拟陪伴小狗</p></div></div><span className={`state-badge ${snap?.safety_stop ? 'danger' : ''}`}><i />{snap ? stateNames[snap.state] : '等待连接'}</span></div>
              <div className={`pet-stage ${snap?.safety_stop ? 'stage-stopped' : ''}`}>
                <div className="stage-orbit orbit-one" /><div className="stage-orbit orbit-two" />
                <span className="floating-note">{snap?.safety_stop ? '先暂停一下，等设备恢复。' : expression === 'thinking' ? '让我想一想…' : expression === 'smile' ? '收到你的互动啦 ♡' : snap?.companion?.last_notice || '有需要时，叫我就好。'}</span>
                <Mochi expression={expression} rig={activeRig} action={device.action} offline={!connected} />
                <div className="pet-caption"><span className="mood-dot" />{connected ? expressionCaption : '等待麻薯上线'}<span className="caption-divider" />{device.action === 'wag_tail' ? '正在模拟摇尾巴' : dialogueMood.tone ? dialogueMood.tone : '模拟情绪 · ' + (snap?.companion?.mood || 'calm')}</div>
              </div>
              <div className="interaction-bar"><div className="interaction-heading"><span>轻轻互动</span><small>触摸不会调用模型</small></div><div className="interaction-buttons">
                <button disabled={blocked} onClick={() => device.touch('head')}><Icon name="touch" /><span>摸摸头</span><small>一点点亲近</small></button>
                <button disabled={blocked} onClick={() => device.touch('back')}><Icon name="heart" /><span>摸摸背</span><small>安静地陪着</small></button>
                <button disabled={blocked || (snap?.companion?.queued_actions || 0) >= 8} onClick={device.wag}><Icon name="tail" /><span>摇摇尾巴</span><small>打个小招呼</small></button>
              </div></div>
            </section>

            <section className="chat-card" aria-label="文本聊天">
              <div className="chat-heading"><h2><Icon name="chat" size={21} />聊聊天</h2><span className="small-tag">{device.providerMode === 'mock' ? 'Mock / 本地路由' : 'API / 本地路由'}</span></div>
              <div className="chat-messages" role="log" aria-live="polite">
                <div className="welcome-message"><span className="welcome-icon"><Icon name="sparkle" size={23} /></span><h3>留一小会儿，给彼此。</h3><p>和麻薯说说话，或轻轻摸摸它。<br />{device.providerMode === 'mock' ? '模型回复为 Mock，时间与动作走本地工具。' : device.providerMode === 'llm' ? '文字对话已连接模型服务。' : '模型能力使用你配置的 HTTP 服务。'}</p></div>
                {device.chat.map(item => <div className={`message message-${item.role}`} key={item.id}>
                  {item.role === 'mochi' && <span className="chat-avatar">m</span>}
                  <div><div className={`message-bubble ${item.pending ? 'pending' : ''}`}>{item.pending && <span className="thinking-dots"><i /><i /><i /></span>}{item.text}</div><span className="message-time">{item.role === 'mochi' ? '麻薯' + (item.source ? ' · ' + ({ mock: 'Mock', local: '本地', api: 'API' }[item.source] || item.source) : '') : item.origin === 'voice' ? '你 · ' + (item.source === 'mock' ? 'Mock 转写' : '音频输入') : '你'} · {item.time}</span></div>
                </div>)}<div ref={bottom} />
              </div>
              <div className="chat-compose"><div className="quick-prompts">{['你好，麻薯', '今天好累呀', '麻薯贴贴', '你怎么这么笨'].map(text => <button disabled={blocked} key={text} onClick={() => device.say(text)}>{text}</button>)}</div>
                <div className="voice-controls">
                  <label className="speech-switch"><input type="checkbox" checked={ttsAvailable && device.speechEnabled} disabled={blocked || !ttsAvailable} onChange={e => void device.toggleSpeech(e.target.checked)} />语音输出</label>
                  <button type="button" disabled={blocked || !asrAvailable} className={device.recording ? 'recording-button' : ''} onClick={() => device.micPending ? device.interrupt() : device.recording ? void device.stopRecording() : void device.startMic()}>{device.micPending ? '取消录音请求' : device.recording ? '结束输入' : '麦克风录音'}</button>
                  <button type="button" disabled={blocked || device.recording || device.micPending || device.providerMode !== 'mock'} onClick={() => void device.testVoice()}>测试语音夹具</button>
                </div><div className="audio-status" aria-live="polite">{!asrAvailable && !ttsAvailable ? '文字对话 · 语音服务未配置' : device.micPending ? '等待浏览器麦克风权限' : device.recording ? '正在采集音频 · 最长 15 秒' : device.playbackState === 'playing' ? 'PCM 播放中 · 可随时打断' : device.speechEnabled ? '音频输出已启用' : '文字模式 · 音频输出未启用'}</div>
                <form onSubmit={submit}><label className="sr-only" htmlFor="message">给麻薯的消息</label><textarea ref={input} id="message" value={draft} onChange={event => setDraft(event.target.value)} placeholder={snap?.safety_stop ? '安全停止中，请先恢复设备…' : !connected ? '等待设备恢复连接…' : '想对麻薯说点什么？'} maxLength={4000} disabled={blocked} rows={2} onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); if (!blocked && device.say(draft)) setDraft(''); } }} />
                  <div className="compose-bottom"><span>Enter 发送 · Shift + Enter 换行</span>{thinking ? <button className="stop-button" type="button" onClick={device.interrupt}>停止回复<span>■</span></button> : <button className="send-button" type="submit" disabled={blocked || !draft.trim()} aria-label="发送消息"><Icon name="send" size={20} /></button>}</div>
                </form><p className="voice-note">{device.providerMode === 'mock' ? 'Mock ASR 固定转写，Mock TTS 输出静音。录音只在点击后采集。' : `识别：${asrAvailable ? '已接入' : '未配置'}；合成：${ttsAvailable ? '已接入' : '未配置'}。启用录音后才会发送音频，不长期保存。`}</p>
              </div>
            </section>
          </div>
          <div className="telemetry-strip">
            <div><span className="metric-icon"><Icon name="power" /></span><div><small>连接状态</small><strong>{connected ? '连接正常' : '等待连接'}</strong><span>WebSocket · 本机</span></div></div>
            <div><span className="metric-icon"><Icon name="clock" /></span><div><small>最近回复耗时</small><strong>{snap?.last_response_ms != null ? `${Math.round(snap.last_response_ms)} ms` : '—'}</strong><span>后端链路 · 含播放确认</span></div></div>
            <div><span className="metric-icon"><Icon name="chip" /></span><div><small>Provider 调用</small><strong>{snap?.provider_calls ?? '—'}<em> 次</em></strong><span>当前连接会话</span></div></div>
            <div><span className="metric-icon"><Icon name="battery" /></span><div><small>模拟设备遥测</small><strong>{snap ? `${snap.battery_percent}%` : '—'}<em>{snap ? ` / ${snap.temperature_c}°C` : ''}</em></strong><button className="text-button" onClick={() => setView('device')}>打开设备调试</button></div></div>
          </div><div className="voice-metrics"><span>当前路由：{snap?.last_intent || '—'}</span><span>首段文本：{snap?.first_token_ms != null ? Math.round(snap.first_token_ms) + ' ms' : '—'}</span><span>首 PCM：{snap?.first_audio_ms != null ? Math.round(snap.first_audio_ms) + ' ms' : '—'}</span><span>ASR：{snap?.asr_ms != null ? snap.asr_ms + ' ms' : '—'}</span></div>
        </>}

        {device.reminders.map(item=><div className="reminder-banner" role="status" key={item.id}><span>到时间啦 · {item.title}</span><button onClick={()=>device.dismissReminder(item.id)}>收起提醒</button></div>)}
        {view === 'sandbox' && <SandboxPanel />}
        {view === 'library' && <LibraryPanel connected={connected} sessionId={device.sessionId} request={device.library} importFile={device.importFile} />}
        {view === 'mind' && <CompanionPanel profile={snap?.companion || null} connected={connected} busy={!!snap?.active_turn || !!snap?.companion?.active_action} save={device.savePersona} reset={device.resetPersona} preferences={device.preferences} scene={device.scene} feedback={device.feedback} advance={device.idleAdvance} />}

        {view === 'device' && <div className="device-layout"><section className="panel control-panel"><div className="panel-heading"><h2>虚拟设备控制</h2><span className="small-tag">模拟遥测</span></div>
          <div className="control-row"><div><h3><Icon name="power" size={19} />设备连接</h3><p>断开会取消旧轮次；重连分配新 Session ID。</p></div><button className={connected ? 'outline-button' : 'primary-button'} onClick={connected ? device.disconnect : device.connect}>{connected ? '断开设备' : '连接设备'}</button></div>
          <div className="slider-control"><div><h3><Icon name="battery" size={19} />模拟电池</h3><strong>{battery}<small>%</small></strong></div><input aria-label="模拟电量" type="range" min="0" max="100" value={battery} disabled={!connected} onChange={event => setBattery(Number(event.target.value))} onPointerUp={() => device.battery(battery, snap?.charging || false)} onKeyUp={() => device.battery(battery, snap?.charging || false)} /><div className="range-labels"><span>0%</span><span>电量 ≤10% 时拒绝动作请求</span><span>100%</span></div></div>
          <label className="toggle-row"><span>模拟充电状态</span><input type="checkbox" role="switch" checked={snap?.charging || false} disabled={!connected} onChange={event => device.battery(battery, event.target.checked)} /><span className="toggle" /></label>
          <div className="slider-control"><div><h3><Icon name="thermometer" size={19} />模拟温度</h3><strong>{temperature}<small>°C</small></strong></div><input aria-label="模拟温度" type="range" min="15" max="60" value={temperature} disabled={!connected} onChange={event => setTemperature(Number(event.target.value))} onPointerUp={() => device.temperature(temperature)} onKeyUp={() => device.temperature(temperature)} /><div className="range-labels"><span>15°C</span><span>≥45°C 触发模拟安全停止</span><span>60°C</span></div></div>
          <label className="toggle-row safety-toggle"><span><Icon name="shield" size={20} />模拟安全停止</span><input type="checkbox" role="switch" checked={snap?.safety_stop || false} disabled={!connected} onChange={event => device.safety(event.target.checked)} /><span className="toggle" /></label>
          <p className="control-note">45°C 只是本模拟器的演示阈值。降温后需手动关闭安全停止；实体设备的安全限制由 Mochi Body 独立决定。</p>
        </section><section className="panel session-panel"><div className="panel-heading"><h2>会话概况</h2><Icon name="chip" size={20} /></div><div className="mini-pet"><Mochi expression={expression} action={device.action} offline={!connected} /></div><dl><div><dt>设备状态</dt><dd>{snap ? stateNames[snap.state] : '未连接'}</dd></div><div><dt>Session ID</dt><dd className="mono session-id">{device.sessionId || '—'}</dd></div><div><dt>协议版本</dt><dd className="mono">0.1-draft</dd></div><div><dt>{device.providerMode === 'mock' ? '估算输入 / 输出 Token' : '供应商输入 / 输出 Token'}</dt><dd>{snap ? `${snap.estimated_input_tokens} / ${snap.estimated_output_tokens}` : '—'}</dd></div></dl><p className="control-note">Token 在 Mock 模式按字符数估算；HTTP 模式采用供应商返回值。重连后统计从新会话开始；实际调用与计费以配置的服务为准。</p></section></div>}

        {view === 'trace' && <section className="panel trace-panel"><div className="panel-heading"><h2>设备协议记录 <span className="record-count">{device.trace.length}</span></h2><span className="small-tag">最近 120 条 · 仅当前页面</span></div><div className="trace-legend"><span>UP · 虚拟设备 → Brain</span><span>DOWN · Brain → 虚拟设备</span><span>不记录聊天正文或密钥</span></div><div className="table-scroll"><table><thead><tr><th>时间</th><th>方向</th><th>消息类型</th><th>执行记录</th><th>Turn ID</th></tr></thead><tbody>{device.trace.map(item => <tr key={item.id}><td className="mono">{item.time}</td><td><span className={`direction direction-${item.direction}`}>{item.direction.toUpperCase()}</span></td><td className="mono">{item.type}</td><td>{stageNames[item.detail] || item.detail}</td><td className="mono">{item.turn?.slice(0, 8) || '—'}</td></tr>)}</tbody></table>{!device.trace.length && <div className="empty-trace"><Icon name="code" size={34} /><h3>第一条记录，等你来创造。</h3><p>回到陪伴空间，摸摸麻薯的头试试。</p><button className="outline-button" onClick={() => setView('companion')}>去和麻薯互动</button></div>}</div></section>}

        <footer className="page-footer"><span><span className="footer-paw">✦</span>小小的陪伴，慢慢来。</span><span>Mochi Brain · 模拟情感状态 · 无真实意识</span></footer>
      </main>
    </div>
  </div>;
}
