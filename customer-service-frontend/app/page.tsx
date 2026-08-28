'use client';

import { FormEvent, KeyboardEvent, useCallback, useEffect, useRef, useState } from 'react';

const API_BASE = process.env.NEXT_PUBLIC_CUSTOMER_SERVICE_API_BASE_URL ?? '/customer-service-api';

type Role = 'user' | 'assistant';
type MessageType = 'text' | 'object';
type BusinessObject = {
  object_type: 'order' | 'cohort' | 'series' | 'ticket' | 'unknown';
  object_id: string;
  label?: string;
  data: Record<string, unknown>;
};
type ChatMessage = {
  id: string;
  role: Role;
  message_type: MessageType;
  content?: string | null;
  object?: BusinessObject | null;
  created_at: string;
  streaming?: boolean;
};
type TraceStep = {
  name: string;
  status: 'ok' | 'error';
  duration_ms: number;
  detail: Record<string, unknown>;
};
type TaskFrame = { flow_id: string; step_id: string; slots: Record<string, unknown> };
type ConversationStateView = {
  conversationId: string;
  activeTask: TaskFrame | null;
  pausedTasks: TaskFrame[];
  focusedObjects: Record<string, BusinessObject>;
  version: number;
};
type BusinessObjectOption = {
  title: string;
  description: string;
  tags: string[];
  selectable: boolean;
  object: BusinessObject;
};
type SessionSummary = { id: string; title: string; updatedAt: string };
type Envelope<T> = { code: number | string; message: string; data: T };

const flowNames: Record<string, string> = {
  order_status_query: '订单状态查询',
  learning_progress_query: '学习进度查询',
  refund_application: '退款申请',
  service_ticket_submission: '服务工单提交',
};
const stepNames: Record<string, string> = {
  start: '准备开始', collect_order_no: '收集订单号', collect_cohort: '收集班次信息',
  collect_refund_reason: '收集退款原因', collect_refund_type: '确认退款类型',
  collect_ticket_type: '确认工单类型', collect_problem: '收集问题描述',
  lookup_order_status: '查询订单状态', lookup_progress: '汇总学习进度',
  create_refund: '创建退款申请', create_ticket: '创建服务工单', show_result: '返回处理结果',
};
const starterQuestions = ['Python 有哪些课程？', '帮我查一下订单状态', '我的学习进度怎么样？', '我要申请退款'];

async function request<T>(path: string, userId?: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: { 'Content-Type': 'application/json', ...(userId ? { 'X-User-Id': userId } : {}), ...options?.headers },
  });
  const payload = (await response.json()) as Envelope<T>;
  if (!response.ok || payload.code !== 0) throw new Error(payload.message || `请求失败（${response.status}）`);
  return payload.data;
}

function localTime(value?: string): string {
  const date = value ? new Date(value) : new Date();
  return date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' });
}

function objectSummary(object?: BusinessObject | null): string {
  if (!object) return '业务对象';
  if (object.object_type === 'order') return `订单 ${object.data.orderNo ?? object.object_id}`;
  if (object.object_type === 'cohort') return `班次 ${object.data.cohortName ?? object.object_id}`;
  return object.label ?? object.object_id;
}

export default function Home() {
  const [userId, setUserId] = useState('1001');
  const [draftUserId, setDraftUserId] = useState('1001');
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [conversationState, setConversationState] = useState<ConversationStateView | null>(null);
  const [trace, setTrace] = useState<TraceStep[]>([]);
  const [input, setInput] = useState('');
  const [streamMode, setStreamMode] = useState(true);
  const [connection, setConnection] = useState<'checking' | 'online' | 'offline'>('checking');
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [objectPicker, setObjectPicker] = useState<'order' | 'cohort' | null>(null);
  const [objectOptions, setObjectOptions] = useState<BusinessObjectOption[]>([]);
  const [optionsLoading, setOptionsLoading] = useState(false);
  const [debugOpen, setDebugOpen] = useState(false);
  const messageEndRef = useRef<HTMLDivElement>(null);
  const bootedRef = useRef(false);
  const autoPickerKeyRef = useRef('');
  const storageKey = useCallback((id: string) => `edu-cs-sessions-${id}`, []);

  const persistSessions = useCallback((id: string, next: SessionSummary[]) => {
    localStorage.setItem(storageKey(id), JSON.stringify(next));
  }, [storageKey]);

  const checkHealth = useCallback(async () => {
    setConnection('checking');
    try { await request<{ status: string }>('/health'); setConnection('online'); setError(null); }
    catch { setConnection('offline'); }
  }, []);

  const loadConversation = useCallback(async (id: string, activeUserId: string) => {
    const [history, state] = await Promise.all([
      request<{ list: ChatMessage[] }>(`/api/v1/conversations/${id}/messages`, activeUserId),
      request<ConversationStateView>(`/api/v1/conversations/${id}/state`, activeUserId),
    ]);
    setConversationId(id); setMessages(history.list); setConversationState(state); setTrace([]);
    setObjectPicker(null); setObjectOptions([]); autoPickerKeyRef.current = '';
  }, []);

  const createConversation = useCallback(async (activeUserId: string, title = '新会话') => {
    setError(null);
    try {
      const created = await request<{ conversationId: string }>('/api/v1/conversations', activeUserId, { method: 'POST', body: '{}' });
      const nextSession = { id: created.conversationId, title, updatedAt: new Date().toISOString() };
      setSessions((current) => {
        const next = [nextSession, ...current.filter((item) => item.id !== nextSession.id)].slice(0, 12);
        persistSessions(activeUserId, next); return next;
      });
      setConversationId(created.conversationId); setMessages([]); setTrace([]);
      setObjectPicker(null); setObjectOptions([]); autoPickerKeyRef.current = '';
      setConversationState({ conversationId: created.conversationId, activeTask: null, pausedTasks: [], focusedObjects: {}, version: 0 });
      setConnection('online'); return created.conversationId;
    } catch (cause) {
      setConnection('offline'); setError(cause instanceof Error ? cause.message : '无法创建会话'); return null;
    }
  }, [persistSessions]);

  useEffect(() => {
    if (bootedRef.current) return;
    bootedRef.current = true;
    const savedUserId = localStorage.getItem('edu-cs-user-id') ?? '1001';
    setUserId(savedUserId); setDraftUserId(savedUserId); void checkHealth();
    let saved: SessionSummary[] = [];
    try { saved = JSON.parse(localStorage.getItem(storageKey(savedUserId)) ?? '[]') as SessionSummary[]; }
    catch { localStorage.removeItem(storageKey(savedUserId)); }
    setSessions(saved);
    queueMicrotask(() => {
      if (saved[0]) void loadConversation(saved[0].id, savedUserId).catch(() => createConversation(savedUserId));
      else void createConversation(savedUserId);
    });
  }, [checkHealth, createConversation, loadConversation, storageKey]);

  useEffect(() => { messageEndRef.current?.scrollIntoView({ behavior: 'smooth' }); }, [messages]);

  const refreshState = useCallback(async (id: string, activeUserId: string) => {
    setConversationState(await request<ConversationStateView>(`/api/v1/conversations/${id}/state`, activeUserId));
  }, []);

  const openObjectPicker = useCallback(async (type: 'order' | 'cohort', activeUserId = userId) => {
    setObjectPicker(type); setObjectOptions([]); setOptionsLoading(true); setError(null);
    try {
      const result = await request<{ list: BusinessObjectOption[] }>(
        `/api/v1/business-objects?objectType=${type}`, activeUserId,
      );
      setObjectOptions(result.list);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '无法读取业务信息');
    } finally { setOptionsLoading(false); }
  }, [userId]);

  useEffect(() => {
    const step = conversationState?.activeTask?.step_id;
    const type = step === 'collect_order_no' ? 'order' : step === 'collect_cohort' ? 'cohort' : null;
    if (!type || !conversationId) return;
    const key = `${conversationId}:${conversationState?.version}:${step}`;
    if (autoPickerKeyRef.current === key) return;
    autoPickerKeyRef.current = key;
    queueMicrotask(() => void openObjectPicker(type));
  }, [conversationId, conversationState, openObjectPicker]);

  function updateSessionTitle(content: string, id: string) {
    setSessions((current) => {
      const next = current.map((item) => item.id === id && item.title === '新会话'
        ? { ...item, title: content.slice(0, 18), updatedAt: new Date().toISOString() } : item);
      persistSessions(userId, next); return next;
    });
  }

  async function sendPayload(payload: { messageType: MessageType; text?: string; object?: BusinessObject }, displayText: string) {
    if (isSending) return;
    setError(null); setIsSending(true);
    let activeConversationId = conversationId;
    if (!activeConversationId) activeConversationId = await createConversation(userId);
    if (!activeConversationId) { setIsSending(false); return; }
    updateSessionTitle(displayText, activeConversationId);
    setMessages((current) => [...current, {
      id: crypto.randomUUID(), role: 'user', message_type: payload.messageType,
      content: payload.messageType === 'text' ? displayText : null, object: payload.object,
      created_at: new Date().toISOString(),
    }]);
    try {
      if (streamMode) await sendStream(activeConversationId, payload);
      else {
        const result = await request<{ message: ChatMessage; trace: TraceStep[] }>(
          `/api/v1/conversations/${activeConversationId}/messages`, userId,
          { method: 'POST', body: JSON.stringify(payload) },
        );
        setMessages((current) => [...current, result.message]); setTrace(result.trace);
      }
      await refreshState(activeConversationId, userId); setConnection('online');
    } catch (cause) {
      setConnection('offline'); setError(cause instanceof Error ? cause.message : '消息发送失败');
      setMessages((current) => current.filter((item) => !item.streaming));
    } finally { setIsSending(false); }
  }

  async function sendStream(activeConversationId: string, payload: { messageType: MessageType; text?: string; object?: BusinessObject }) {
    const response = await fetch(`${API_BASE}/api/v1/conversations/${activeConversationId}/messages/stream`, {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'X-User-Id': userId }, body: JSON.stringify(payload),
    });
    if (!response.ok || !response.body) {
      let message = `流式请求失败（${response.status}）`;
      try { const body = await response.json(); message = body.message ?? body.detail ?? message; } catch { /* retain status */ }
      throw new Error(message);
    }
    const assistantId = crypto.randomUUID();
    setMessages((current) => [...current, {
      id: assistantId, role: 'assistant', message_type: 'text', content: '',
      created_at: new Date().toISOString(), streaming: true,
    }]);
    const reader = response.body.getReader(); const decoder = new TextDecoder(); let buffer = '';
    while (true) {
      const { value, done } = await reader.read(); buffer += decoder.decode(value, { stream: !done });
      const blocks = buffer.split('\n\n'); buffer = blocks.pop() ?? '';
      for (const block of blocks) {
        const event = block.split('\n').find((line) => line.startsWith('event:'))?.slice(6).trim();
        const raw = block.split('\n').find((line) => line.startsWith('data:'))?.slice(5).trim();
        if (!raw) continue;
        const data = JSON.parse(raw) as { text?: string; trace?: TraceStep[] };
        if (event === 'delta' && data.text) setMessages((current) => current.map((item) =>
          item.id === assistantId ? { ...item, content: `${item.content ?? ''}${data.text}` } : item));
        if (event === 'done') {
          setTrace(data.trace ?? []);
          setMessages((current) => current.map((item) => item.id === assistantId ? { ...item, streaming: false } : item));
        }
      }
      if (done) break;
    }
  }

  async function submitText(event?: FormEvent) {
    event?.preventDefault(); const value = input.trim(); if (!value) return;
    setInput(''); await sendPayload({ messageType: 'text', text: value }, value);
  }
  function handleInputKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); void submitText(); }
  }
  async function selectBusinessObject(option: BusinessObjectOption) {
    setObjectPicker(null); setObjectOptions([]);
    await sendPayload({ messageType: 'object', object: option.object }, option.title);
  }
  async function switchUser() {
    const nextUserId = draftUserId.trim(); if (!/^\d+$/.test(nextUserId) || nextUserId === userId) return;
    localStorage.setItem('edu-cs-user-id', nextUserId); setUserId(nextUserId);
    let saved: SessionSummary[] = [];
    try { saved = JSON.parse(localStorage.getItem(storageKey(nextUserId)) ?? '[]') as SessionSummary[]; }
    catch { localStorage.removeItem(storageKey(nextUserId)); }
    setSessions(saved); setMessages([]); setConversationState(null); setObjectPicker(null); setObjectOptions([]);
    if (saved[0]) { try { await loadConversation(saved[0].id, nextUserId); } catch { await createConversation(nextUserId); } }
    else await createConversation(nextUserId);
  }

  const activeStep = conversationState?.activeTask?.step_id;
  const slotQuickReplies = activeStep === 'collect_refund_type'
    ? ['个人原因', '课程不满意', '时间冲突', '重复购买']
    : activeStep === 'collect_ticket_type' ? ['售后', '投诉', '退款'] : [];

  return (
    <main className="app-shell">
      <header className="topbar">
        <div className="brand-mark">知</div><div className="brand-copy"><strong>知学助手</strong><span>教育智能客服工作台</span></div><div className="topbar-spacer" />
        <button className={`connection-badge ${connection}`} onClick={() => void checkHealth()} type="button"><i />{connection === 'online' ? '服务已连接' : connection === 'offline' ? '服务未连接' : '正在检测'}</button>
        <label className="user-chip"><span>学员</span><input value={draftUserId} onChange={(event) => setDraftUserId(event.target.value)} onBlur={() => void switchUser()} onKeyDown={(event) => event.key === 'Enter' && void switchUser()} aria-label="学员ID" /></label>
      </header>

      <section className="workspace">
        <aside className="session-panel">
          <button className="new-session" onClick={() => void createConversation(userId)} type="button">＋ 新建会话</button><div className="panel-label">最近会话</div>
          <div className="session-list">{sessions.length === 0 && <p className="sidebar-empty">还没有本地会话记录</p>}{sessions.map((session) => <button className={`session-item ${conversationId === session.id ? 'active' : ''}`} key={session.id} onClick={() => void loadConversation(session.id, userId).catch((cause) => setError(String(cause)))} type="button"><span className="session-icon">{session.title.slice(0, 1)}</span><span><strong>{session.title}</strong><small>{localTime(session.updatedAt)}</small></span></button>)}</div>
          <div className="starter-card"><span className="eyebrow">快速开始</span><strong>试试这些问题</strong>{starterQuestions.map((question) => <button type="button" key={question} onClick={() => void sendPayload({ messageType: 'text', text: question }, question)}>{question}</button>)}</div>
        </aside>

        <section className="chat-panel">
          <div className="chat-heading"><div><span className="eyebrow">当前会话</span><h1>{sessions.find((item) => item.id === conversationId)?.title ?? '智能客服对话'}</h1></div><div className="chat-actions"><label className="stream-toggle"><input type="checkbox" checked={streamMode} onChange={(event) => setStreamMode(event.target.checked)} /><span />流式</label><button className="ghost-button mobile-inspector-toggle" onClick={() => setDebugOpen(true)} type="button">运行状态</button><button className="ghost-button" onClick={() => void createConversation(userId)} type="button">新会话</button></div></div>
          {error && <div className="error-banner"><span>{error}</span><button type="button" onClick={() => setError(null)}>关闭</button></div>}
          <div className="message-list">
            {messages.length === 0 && <div className="welcome-block"><div className="assistant-avatar">知</div><h2>你好，我是知学助手</h2><p>我可以帮你咨询课程、查询订单和学习进度，也可以办理退款或提交服务工单。</p><div className="capability-grid"><span>课程咨询</span><span>订单查询</span><span>学习进度</span><span>售后服务</span></div></div>}
            {messages.map((message) => <div className={`message-row ${message.role}`} key={message.id}>{message.role === 'assistant' && <div className="mini-avatar">知</div>}<div className="message-content"><div className={`message-bubble ${message.message_type === 'object' ? 'object-message' : ''}`}>{message.message_type === 'object' ? <><span className="object-tag">{message.object?.object_type === 'order' ? '订单对象' : '班次对象'}</span><strong>{objectSummary(message.object)}</strong><small>{message.object?.label}</small></> : message.content}{message.streaming && <i className="typing-caret" />}</div><span className="message-time">{localTime(message.created_at)}{message.role === 'assistant' && message.streaming ? ' · 正在回复' : ''}</span></div></div>)}
            {isSending && !messages.some((message) => message.streaming) && <div className="message-row assistant"><div className="mini-avatar">知</div><div className="thinking"><i /><i /><i /></div></div>}<div ref={messageEndRef} />
          </div>
          <div className="composer-wrap">
            {objectPicker && <section className="object-picker"><div className="picker-heading"><div><span className="eyebrow">从我的数据中选择</span><strong>{objectPicker === 'order' ? '选择课程订单' : '选择学习班次'}</strong></div><button type="button" onClick={() => setObjectPicker(null)}>关闭</button></div><div className="picker-options">{optionsLoading && <div className="picker-empty">正在读取你的{objectPicker === 'order' ? '订单' : '班次'}…</div>}{!optionsLoading && objectOptions.length === 0 && <div className="picker-empty">当前账号下没有可选择的{objectPicker === 'order' ? '订单' : '班次'}</div>}{objectOptions.map((option) => { const itemStatus = String(option.object.data.orderItemStatusCode ?? ''); const unavailableForRefund = conversationState?.activeTask?.flow_id === 'refund_application' && !['paid', 'completed'].includes(itemStatus); const missingOrderItem = option.object.object_type === 'order' && !option.object.data.orderItemId && ['refund_application', 'service_ticket_submission'].includes(conversationState?.activeTask?.flow_id ?? ''); const disabled = !option.selectable || unavailableForRefund || missingOrderItem; return <button className="picker-card" disabled={disabled} key={`${option.object.object_type}-${option.object.object_id}-${String(option.object.data.orderItemId ?? '')}`} onClick={() => void selectBusinessObject(option)} type="button"><span className="picker-icon">{objectPicker === 'order' ? '订' : '班'}</span><span className="picker-copy"><strong>{option.title}</strong><small>{option.description}</small><span className="picker-tags">{option.tags.map((tag) => <i key={tag}>{tag}</i>)}{disabled && <i className="unavailable">当前不可办理</i>}</span></span><b>选择</b></button>; })}</div></section>}
            {slotQuickReplies.length > 0 && <div className="slot-suggestions"><span>请选择一项</span>{slotQuickReplies.map((value) => <button type="button" key={value} onClick={() => void sendPayload({ messageType: 'text', text: value }, value)}>{value}</button>)}</div>}
            <div className="object-strip"><button type="button" onClick={() => void openObjectPicker('order')}><span>订单</span>选择我的订单</button><button type="button" onClick={() => void openObjectPicker('cohort')}><span>班次</span>选择我的班次</button></div>
            <form className="composer" onSubmit={(event) => void submitText(event)}><textarea aria-label="输入消息" placeholder={connection === 'offline' ? '请先启动客服后端…' : '输入你的问题，按 Enter 发送…'} rows={1} value={input} onChange={(event) => setInput(event.target.value)} onKeyDown={handleInputKeyDown} /><button className="send-button" type="submit" disabled={isSending || !input.trim()}>{isSending ? '处理中' : '发送'}</button></form><p>AI 回复可能存在偏差，业务结果以教育数据服务为准</p>
          </div>
        </section>

        <aside className={`inspector-panel ${debugOpen ? 'open' : ''}`}>
          <div className="inspector-heading"><div><span className="pulse-dot" />运行观察</div><button type="button" onClick={() => { if (conversationId) void refreshState(conversationId, userId); }}>刷新</button><button className="close-inspector" type="button" onClick={() => setDebugOpen(false)}>关闭</button></div>
          <div className="inspect-section"><span className="eyebrow">任务状态</span><div className="status-card"><div><span>活跃流程</span><strong>{conversationState?.activeTask ? flowNames[conversationState.activeTask.flow_id] ?? conversationState.activeTask.flow_id : '无'}</strong></div><div><span>当前步骤</span><strong>{conversationState?.activeTask ? stepNames[conversationState.activeTask.step_id] ?? conversationState.activeTask.step_id : '等待消息'}</strong></div><div><span>状态版本</span><strong>v{conversationState?.version ?? 0}</strong></div></div></div>
          <div className="inspect-section"><span className="eyebrow">已收集槽位</span>{conversationState?.activeTask && Object.keys(conversationState.activeTask.slots).length > 0 ? <div className="slot-list">{Object.entries(conversationState.activeTask.slots).map(([key, value]) => <div key={key}><code>{key}</code><span>{typeof value === 'object' ? JSON.stringify(value) : String(value)}</span></div>)}</div> : <div className="empty-state">当前没有已收集槽位</div>}</div>
          <div className="inspect-section"><span className="eyebrow">暂停任务</span>{conversationState?.pausedTasks.length ? conversationState.pausedTasks.map((task) => <div className="paused-task" key={`${task.flow_id}-${task.step_id}`}>{flowNames[task.flow_id] ?? task.flow_id}<small>{stepNames[task.step_id] ?? task.step_id}</small></div>) : <div className="empty-state">没有暂停中的任务</div>}</div>
          <div className="inspect-section"><span className="eyebrow">本轮轨迹</span>{trace.length ? trace.map((item, index) => <div className="trace-item" key={`${item.name}-${index}`}><i className={item.status === 'error' ? 'error' : index === trace.length - 1 ? 'active' : 'done'} /><span><strong>{item.name === 'plan' ? '意图规划' : item.name === 'task' ? '任务轨道' : item.name === 'knowledge' ? '知识轨道' : item.name === 'chitchat' ? '闲聊兜底' : item.name}</strong><small>{item.detail.intent ? `${String(item.detail.intent)} · ` : ''}{item.duration_ms.toFixed(1)} ms</small></span></div>) : <div className="empty-state">发送消息后显示执行轨迹</div>}</div>
          <div className="inspect-section endpoint-box"><span className="eyebrow">服务地址</span><code>127.0.0.1:18081</code><p>前端通过本地代理访问客服后端</p></div>
        </aside>
        {debugOpen && <button className="inspector-backdrop" aria-label="关闭运行观察" type="button" onClick={() => setDebugOpen(false)} />}
      </section>
    </main>
  );
}
