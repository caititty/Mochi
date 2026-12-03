import { useCallback, useEffect, useRef, useState } from 'react';
import { fixturePCM, MicCapture, packPCM, PCMPlayer } from './audio';

export type Expression = 'neutral' | 'smile' | 'curious' | 'sleepy' | 'thinking' | 'surprised' | 'gentle' | 'playful';
export type PromptStyle = 'healing' | 'lively' | 'study_buddy' | 'strict_assistant' | 'quiet_listener';
export type Persona = { warmth: number; liveliness: number; curiosity: number; playfulness: number;
  initiative: number; response_length: 'short' | 'balanced' | 'detailed';
  prompt_style: PromptStyle; custom_prompt: string };
export type Preferences = { do_not_disturb: boolean; autonomous: boolean; night_rest: boolean;
  study_interval_minutes: number };
export type Companion = { emotion: { valence: number; arousal: number; affinity: number; energy: number;
  curiosity: number; interactions: number }; mood: string; persona: Persona; persona_defaults: Persona;
  preferences: Preferences; scene: string; queued_actions: number; active_action: string | null;
  last_action_result: string | null; last_notice: string | null; simulated: true };
export type Snapshot = {
  state: string; connected: boolean; expression: Expression; battery_percent: number;
  charging: boolean; temperature_c: number; safety_stop: boolean; active_turn: string | null;
  provider_calls: number; estimated_input_tokens: number; estimated_output_tokens: number;
  last_response_ms: number | null;
  last_intent: string | null; first_token_ms: number | null; first_audio_ms: number | null;
  asr_ms: number | null; audio_enabled: boolean; provider_mode: string; provider_services?: Record<string,string>;
  companion: Companion | null;
};
type Envelope = {
  type: string; protocol_version: string; device_id: string; session_id: string;
  turn_id: string | null; message_id: string; timestamp: string; payload: Record<string, unknown>;
};
type Ticket = { token: string; device_id: string; session_id: string; protocol_version: string };
export type Chat = { id: string; role: 'user' | 'mochi'; text: string; time: string; pending?: boolean;
  source?: string; origin?: string };
export type Trace = { id: string; direction: 'up' | 'down'; type: string; time: string; detail: string; turn: string | null };
export type Connection = 'connecting' | 'connected' | 'reconnecting' | 'offline';

const timeLabel = () => new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' });
function stableDeviceId() {
  try {
    const current = sessionStorage.getItem('mochi-device-id');
    if (current) return current;
    const id = `virtual-mochi-${crypto.randomUUID().slice(0, 8)}`;
    sessionStorage.setItem('mochi-device-id', id); return id;
  } catch { return `virtual-mochi-${crypto.randomUUID().slice(0, 8)}`; }
}

export function useDevice() {
  const [connection, setConnection] = useState<Connection>('connecting');
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [chat, setChat] = useState<Chat[]>([]);
  const [trace, setTrace] = useState<Trace[]>([]);
  const [notice, setNotice] = useState('');
  const [sessionId, setSessionId] = useState('');
  const [action, setAction] = useState('');
  const [speechEnabled, setSpeechEnabled] = useState(false);
  const [recording, setRecording] = useState(false);
  const [micPending, setMicPending] = useState(false);
  const [playbackState, setPlaybackState] = useState('idle');
  const [providerMode, setProviderMode] = useState('mock');
  const [providerServices, setProviderServices] = useState<Record<string,string>>({});
  const speakEnabled = useRef(false);
  const player = useRef<PCMPlayer | null>(null);
  const mic = useRef<MicCapture | null>(null);
  const captureTurn = useRef<string | null>(null);
  const captureEpoch = useRef(0);
  const captureSequence = useRef(0);
  const recordingTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const streamed = useRef(new Map<string, string>());
  const voiceRows = useRef(new Map<string, string>());
  const ws = useRef<WebSocket | null>(null);
  const ticket = useRef<Ticket | null>(null);
  const alive = useRef(true);
  const wanted = useRef(true);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const reconnect = useRef<() => void>(() => {});
  const actionTimers = useRef(new Map<string, ReturnType<typeof setTimeout>>());
  const cancelled = useRef(new Set<string>());
  const activeTurn = useRef<string | null>(null);
  const pendingChat = useRef(new Map<string, string>());
  const deviceId = useRef(stableDeviceId());
  const libraryToken = useRef('');
  const libraryPending = useRef(new Map<string, {resolve: (data: Record<string, unknown>) => void; reject: (error: Error) => void; timer: ReturnType<typeof setTimeout> }>());
  const libraryCache = useRef(new Map<string, Record<string, unknown>>());
  const libraryErrors = useRef(new Map<string,string>());
  const [reminders, setReminders] = useState<{id:string; title:string; due_at:string}[]>([]);

  const waitLibrary = useCallback((id:string) => new Promise<Record<string, unknown>>((resolve,reject) => {
    const error=libraryErrors.current.get(id);
    if(error) { libraryErrors.current.delete(id); reject(new Error(error)); return; }
    const cached=libraryCache.current.get(id);
    if(cached) { libraryCache.current.delete(id); resolve(cached); return; }
    const handle=setTimeout(() => { libraryPending.current.delete(id); reject(new Error('操作等待超时，请刷新列表核对结果。')); },25000);
    libraryPending.current.set(id,{resolve,reject,timer:handle});
  }),[]);

  const addTrace = useCallback((direction: 'up' | 'down', message: Envelope) => {
    if (['ping', 'pong', 'audio_ack'].includes(message.type)) return;
    const detail = message.type === 'trace' ? String(message.payload.stage)
      : message.type === 'event_receipt' ? String(message.payload.status)
      : message.type === 'error' ? String(message.payload.code) : message.message_id.slice(0, 8);
    setTrace(items => [{ id: crypto.randomUUID(), direction, type: message.type,
      time: new Date().toLocaleTimeString('zh-CN', { hour12: false }), detail,
      turn: message.turn_id }, ...items].slice(0, 120));
  }, []);

  const send = useCallback((type: string, payload: Record<string, unknown>, turn: string | null = null) => {
    const current = ticket.current;
    if (!current || ws.current?.readyState !== WebSocket.OPEN) {
      setNotice('设备尚未连接，消息未发送。'); return null;
    }
    const message: Envelope = {
      protocol_version: current.protocol_version, device_id: current.device_id,
      session_id: current.session_id, turn_id: turn, message_id: crypto.randomUUID(),
      timestamp: new Date().toISOString(), type, payload,
    };
    ws.current.send(JSON.stringify(message));
    addTrace('up', message);
    return message;
  }, [addTrace]);

  const libraryRequest=useCallback((payload:Record<string,unknown>) => {
    const event=send('library_request',payload);
    if(!event) return Promise.reject(new Error('设备尚未连接。'));
    return waitLibrary(event.message_id);
  },[send,waitLibrary]);

  const importFile=useCallback(async (file:File,name:string,allowExternal:boolean,version?:number,category='general') => {
    if(file.size>5*1024*1024) throw new Error('文件不能超过 5 MiB。');
    const current=ticket.current;
    if(!current || !libraryToken.current) throw new Error('设备尚未连接。');
    const response=await fetch('/api/library/import',{method:'POST',body:file,signal:AbortSignal.timeout(20000),headers:{
      Authorization:`Bearer ${libraryToken.current}`,'X-Session-ID':current.session_id,
      'X-Document-Name':encodeURIComponent(name),'X-Allow-External':String(allowExternal),
      'X-Document-Category':category,
      ...(version ? {'X-Document-Version':String(version)} : {}),
    }});
    if(!response.ok) throw new Error(`文件未入队（${response.status}），请检查格式、大小或连接状态。`);
    const result=await response.json();
    if(ticket.current?.session_id!==current.session_id) throw new Error('连接已变化，请重新核对文档列表。');
    return waitLibrary(String(result.request_id));
  },[waitLibrary]);

  const settle = useCallback((turn: string, text: string, source?: string) => {
    const id = pendingChat.current.get(turn);
    if (id) {
      setChat(items => items.map(item => item.id === id ? { ...item, text,
        source: source || item.source, pending: false } : item));
      pendingChat.current.delete(turn);
      streamed.current.delete(turn);
    }
  }, []);

  const enablePlayer = useCallback(async () => {
    if (!player.current) player.current = new PCMPlayer(
      (turn, sequence) => send('audio_ack', { sequence }, turn),
      (turn, state) => { setPlaybackState(state === 'started' ? 'playing' : 'idle');
        send('playback_status', { state }, turn); },
    );
    await player.current.enable();
  }, [send]);

  const stopRecording = useCallback(async (notify = true) => {
    const turn = captureTurn.current;
    clearTimeout(recordingTimer.current);
    if (!notify) { captureTurn.current = null; captureEpoch.current++; }
    const current = mic.current; mic.current = null;
    await current?.stop();
    if (notify && turn && captureTurn.current === turn) {
      captureTurn.current = null; captureEpoch.current++;
      send('voice_input', { state: 'stop', codec: 'pcm_s16le', sample_rate: 16000 }, turn);
    }
    if (alive.current) { setRecording(false); setMicPending(false); }
  }, [send]);

  const beginVoice = useCallback((source: 'fixture' | 'microphone') => {
    const turn = crypto.randomUUID();
    if (activeTurn.current) { cancelled.current.add(activeTurn.current); settle(activeTurn.current, '本轮已打断。'); }
    player.current?.cancel();
    const event = send('voice_input', { state: 'start', codec: 'pcm_s16le', sample_rate: 16000,
      source, frame_duration_ms: 60 }, turn);
    if (!event) throw new Error('Not connected');
    captureTurn.current = activeTurn.current = turn; captureSequence.current = 0;
    const user = crypto.randomUUID(), assistant = crypto.randomUUID();
    voiceRows.current.set(turn, user); pendingChat.current.set(turn, assistant);
    setChat(items => [...items, { id: user, role: 'user' as const,
      text: source === 'fixture' ? '合成 PCM 测试夹具（不是语音识别结果）' : '录音中，等待转写…',
      time: timeLabel(), origin: 'voice' }, { id: assistant, role: 'mochi' as const,
      text: '正在处理音频…', time: timeLabel(), pending: true }].slice(-80));
    setRecording(true); setNotice('');
    return turn;
  }, [send, settle]);

  const sendPCM = useCallback((data: ArrayBuffer) => {
    if (captureTurn.current && ws.current?.readyState === WebSocket.OPEN) {
      ws.current.send(packPCM(captureTurn.current, captureSequence.current++, data));
    }
  }, []);

  const clearActions = useCallback(() => {
    actionTimers.current.forEach(t => clearTimeout(t));
    actionTimers.current.clear();
    setAction('');
  }, []);

  useEffect(() => {
    alive.current = true;
    let attempt = 0;
    let connecting = false;
    let generation = 0;
    let heartbeat: ReturnType<typeof setInterval> | undefined;
    const schedule = () => {
      if (!alive.current || !wanted.current) return;
      setConnection('reconnecting');
      clearTimeout(timer.current);
      timer.current = setTimeout(connect, Math.min(8000, 500 * 2 ** attempt++) + Math.random() * 200);
    };
    async function connect() {
      if (!alive.current || !wanted.current || connecting || ws.current?.readyState === WebSocket.OPEN) return;
      connecting = true;
      const epoch = ++generation;
      setConnection(attempt ? 'reconnecting' : 'connecting');
      try {
        const response = await fetch('/api/device-session', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ device_id: deviceId.current }),
          signal: AbortSignal.timeout(5000),
        });
        if (!response.ok) throw new Error('session unavailable');
        const registration: Ticket = await response.json();
        if (!alive.current || !wanted.current || epoch !== generation) { connecting = false; return; }
        const socket = new WebSocket(`${location.protocol === 'https:' ? 'wss:' : 'ws:'}//${location.host}/ws/device`);
        socket.binaryType = 'arraybuffer';
        ws.current = socket;
        socket.onopen = () => {
          if (!wanted.current || epoch !== generation) { socket.close(); return; }
          socket.send(JSON.stringify({ type: 'hello', ...registration, audio_envelope: 'mochi-pcm-v1' }));
        };
        socket.onmessage = event => {
          if (!alive.current || epoch !== generation) return;
          if (event.data instanceof ArrayBuffer) {
            try { player.current?.receive(event.data); }
            catch { setNotice('音频播放缓冲异常，本轮已停止。');
              if (activeTurn.current) send('interrupt', { reason: 'user' }, activeTurn.current);
              player.current?.cancel(); }
            return;
          }
          const message = JSON.parse(event.data);
          if (message.type === 'hello') {
            ticket.current = registration;
            attempt = 0; connecting = false;
            setConnection('connected'); setSessionId(registration.session_id); setNotice('');
            setProviderMode(String(message.provider_mode || 'mock'));
            setProviderServices(message.provider_services || {});
            libraryToken.current=String(message.library_token || '');
            clearInterval(heartbeat);
            heartbeat = setInterval(() => send('ping', {}), 20000);
            return;
          }
          if (message.session_id !== registration.session_id) return;
          addTrace('down', message);
          const turn: string | null = message.turn_id;
          if (message.type === 'library_result') {
            setNotice('');
            const id=String(message.payload.request_id), pending=libraryPending.current.get(id);
            if(pending) { clearTimeout(pending.timer); libraryPending.current.delete(id); pending.resolve(message.payload.data); }
            else { libraryCache.current.set(id,message.payload.data); if(libraryCache.current.size>16) libraryCache.current.delete(libraryCache.current.keys().next().value!); }
          } else if (message.type === 'reminder_due') {
            setReminders(items => items.some(item=>item.id===message.payload.id) ? items : [...items,message.payload].slice(-20));
            send('library_request',{op:'reminder_ack',id:message.payload.id});
          } else if (message.type === 'device_snapshot') {
            const state = message.payload as Snapshot;
            setSnapshot(state);
            if (state.provider_services) setProviderServices(state.provider_services);
            if (state.safety_stop) { clearActions(); player.current?.cancel(false); void stopRecording(false); }
          } else if (message.type === 'text_delta' && turn === activeTurn.current && !cancelled.current.has(turn!)) {
            const text = (streamed.current.get(turn!) || '') + String(message.payload.text);
            streamed.current.set(turn!, text);
            const id = pendingChat.current.get(turn!);
            setChat(items => items.map(item => item.id === id ? { ...item, text, source: message.payload.source } : item));
          } else if (message.type === 'transcript' && turn && !cancelled.current.has(turn)) {
            const id = voiceRows.current.get(turn); voiceRows.current.delete(turn);
            setChat(items => items.map(item => item.id === id ? { ...item,
              text: String(message.payload.text), source: message.payload.source } : item));
          } else if (message.type === 'audio_input_status' && turn === captureTurn.current
            && message.payload.state === 'ended') {
            void stopRecording(false);
          } else if (message.type === 'speech_audio' && turn === activeTurn.current && !cancelled.current.has(turn!)) {
            try {
              if (message.payload.state === 'start') player.current?.begin(turn!, Number(message.payload.sample_rate));
              else if (message.payload.state === 'stop') player.current?.end(turn!);
              else { player.current?.cancel(); setPlaybackState('idle'); }
            } catch { setNotice('请先启用浏览器音频输出。'); send('interrupt', { reason: 'user' }, turn); }
          } else if (message.type === 'behavior_plan' && turn && !cancelled.current.has(turn)) {
            settle(turn, String(message.payload.text), message.payload.source);
            if (activeTurn.current === turn) activeTurn.current = null;
          } else if (message.type === 'cancel' && turn) {
            if (message.payload.scope === 'action') {
              const id = String(message.payload.command_id);
              const timer = actionTimers.current.get(id);
              if (timer) { clearTimeout(timer); actionTimers.current.delete(id); setAction(''); }
              return;
            }
            cancelled.current.add(turn);
            if (cancelled.current.size > 256) cancelled.current.delete(cancelled.current.values().next().value!);
            settle(turn, '本轮已打断。');
            if (activeTurn.current === turn) { activeTurn.current = null; player.current?.cancel(false); void stopRecording(false); }
            clearActions();
          } else if (message.type === 'error') {
            setNotice(String(message.payload.message));
            const pending=libraryPending.current.get(String(message.payload.event_id));
            if(pending) { clearTimeout(pending.timer); libraryPending.current.delete(String(message.payload.event_id)); pending.reject(new Error(String(message.payload.message))); }
            else if(String(message.payload.code).startsWith('library_')) { libraryErrors.current.set(String(message.payload.event_id),String(message.payload.message)); if(libraryErrors.current.size>16) libraryErrors.current.delete(libraryErrors.current.keys().next().value!); }
            if (turn && message.payload.code !== 'tts_unavailable') {
              settle(turn, String(message.payload.message));
              const id = voiceRows.current.get(turn); voiceRows.current.delete(turn);
              if (id) setChat(items => items.map(item => item.id === id ? { ...item, text: '未得到有效转写。' } : item));
              if (activeTurn.current === turn) activeTurn.current = null;
            }
          } else if (message.type === 'action' && turn && !cancelled.current.has(turn)) {
            setAction(String(message.payload.name));
            const id = String(message.message_id);
            const handle = setTimeout(() => {
              actionTimers.current.delete(id);
              setAction('');
              if (alive.current && ticket.current?.session_id === registration.session_id) {
                send('action_result', { command_id: id, status: 'completed' }, turn);
              }
            }, Number(message.payload.duration_ms));
            actionTimers.current.set(id, handle);
          }
        };
        socket.onerror = () => { if (alive.current && epoch === generation) setNotice('连接暂时不可用，正在尝试恢复。'); };
        socket.onclose = () => {
          if (epoch !== generation) return;
          connecting = false; ticket.current = null; activeTurn.current = null;
          libraryToken.current=''; libraryCache.current.clear(); libraryErrors.current.clear();
          for(const pending of libraryPending.current.values()) { clearTimeout(pending.timer); pending.reject(new Error('连接已断开，请重连后核对结果。')); }
          libraryPending.current.clear();
          player.current?.cancel(false); setPlaybackState('idle'); void stopRecording(false);
          clearInterval(heartbeat); clearActions();
          if (!alive.current) return;
          setSnapshot(null);
          pendingChat.current.forEach((_id, turn) => settle(turn, '连接已断开，本轮已结束。'));
          if (wanted.current) schedule(); else setConnection('offline');
        };
      } catch {
        connecting = false;
        if (alive.current && wanted.current) { setNotice('无法连接 Brain，正在重试。'); schedule(); }
      }
    }
    reconnect.current = () => {
      wanted.current = true; attempt = 0;
      clearTimeout(timer.current); connect();
    };
    connect();
    return () => {
      alive.current = false; ++generation;
      for(const pending of libraryPending.current.values()) { clearTimeout(pending.timer); pending.reject(new Error('页面已关闭。')); }
      libraryPending.current.clear(); libraryCache.current.clear(); libraryErrors.current.clear(); libraryToken.current='';
      player.current?.close(); void stopRecording(false);
      clearTimeout(timer.current); clearInterval(heartbeat); clearActions(); ws.current?.close();
    };
  }, [addTrace, clearActions, send, settle, stopRecording]);

  const disconnect = () => {
    wanted.current = false; clearTimeout(timer.current); ws.current?.close();
    ticket.current = null; activeTurn.current = null;
    setConnection('offline'); setSnapshot(null); clearActions();
    player.current?.cancel(false); setPlaybackState('idle'); void stopRecording(false);
    pendingChat.current.forEach((_id, turn) => settle(turn, '连接已断开，本轮已结束。'));
  };
  const say = (text: string) => {
    if (!text.trim()) return false;
    const turn = crypto.randomUUID();
    if (activeTurn.current) { cancelled.current.add(activeTurn.current); settle(activeTurn.current, '本轮已打断。'); }
    player.current?.cancel(); void stopRecording(false);
    const sent = send('text_input', { text: text.trim(), speak: speakEnabled.current }, turn);
    if (!sent) return false;
    const pendingId = crypto.randomUUID();
    pendingChat.current.set(turn, pendingId);
    activeTurn.current = turn;
    setNotice('');
    setChat(items => [...items, { id: sent.message_id, role: 'user' as const,
      text: text.trim(), time: timeLabel() }, { id: pendingId, role: 'mochi' as const,
      text: '麻薯正在想一想…', time: timeLabel(), pending: true }].slice(-80));
    return true;
  };
  const interrupt = () => {
    if (activeTurn.current) send('interrupt', { reason: 'user' }, activeTurn.current);
    player.current?.cancel(); setPlaybackState('idle'); void stopRecording(false);
  };

  const toggleSpeech = async (enabled: boolean) => {
    try {
      if (enabled) await enablePlayer(); else interrupt();
      speakEnabled.current = enabled; setSpeechEnabled(enabled);
    } catch { setNotice('浏览器音频未启用，请再次点击启用或使用文字输入。'); }
  };
  const testVoice = async () => {
    try {
      await enablePlayer();
      const turn = beginVoice('fixture');
      for (let i = 0; i < 10 && captureTurn.current === turn; i++) {
        sendPCM(fixturePCM(i)); await new Promise(resolve => setTimeout(resolve, 60));
      }
      if (captureTurn.current === turn) await stopRecording();
    } catch { setNotice('测试音频链路不可用，请检查连接。'); interrupt(); }
  };
  const startMic = async () => {
    const epoch = ++captureEpoch.current;
    setMicPending(true);
    try {
      await enablePlayer();
      const opened = await MicCapture.open(() => {
        if (captureEpoch.current !== epoch || !alive.current) throw new Error('Cancelled capture');
        beginVoice('microphone');
      }, sendPCM);
      if (captureEpoch.current !== epoch) await opened.stop();
      else { mic.current = opened; recordingTimer.current = setTimeout(() => void stopRecording(), 15000); }
    } catch { if (captureEpoch.current === epoch) setNotice('麦克风未能启动，请检查浏览器权限，或使用测试语音夹具。'); }
    finally { if (alive.current) setMicPending(false); }
  };
  return { connection, snapshot, chat, trace, notice, sessionId, action, say, interrupt,
    library:libraryRequest, importFile, reminders, dismissReminder:(id:string)=>setReminders(items=>items.filter(item=>item.id!==id)),
    savePersona: (config: Persona) => send('persona_update', config),
    resetPersona: () => send('persona_reset', {}),
    preferences: (patch: Partial<Preferences>) => send('companion_settings', patch),
    scene: (name: string) => send('scene_update', { name }),
    feedback: (signal: string) => send('interaction_feedback', { signal }),
    idleAdvance: (seconds: number) => send('idle_advance', { seconds }),
    speechEnabled, recording, micPending, playbackState, providerMode, providerServices, toggleSpeech, testVoice,
    startMic, stopRecording: () => stopRecording(),
    disconnect, connect: () => reconnect.current(),
    touch: (area: 'head' | 'back') => send('touch', { area, strength: 0.7 }, crypto.randomUUID()),
    wag: () => send('action_request', { name: 'wag_tail', duration_ms: 1600 }, crypto.randomUUID()),
    battery: (percent: number, charging: boolean) => send('battery_status', { percent, charging }),
    temperature: (celsius: number) => send('temperature_status', { celsius, safety_stop: false }),
    safety: (stop: boolean) => send('device_status', { connected: true, safety_stop: stop }),
  };
}
