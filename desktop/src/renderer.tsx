import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './index.css';
import type { AppSettings, HistoryRecord, MediaAsset, OptimizeRequest, Provider, TargetModel } from './shared/contracts';
import { H3_MODES, MODE_LABELS, SEEDANCE_MODES } from './shared/modes';

const initialSettings: AppSettings = { provider: 'seedance', baseUrl: '', model: '', rememberApiKey: false };

function App() {
  const [target, setTarget] = useState<TargetModel>('MiniMax H3');
  const [mode, setMode] = useState('T2VA');
  const [description, setDescription] = useState('');
  const [constraints, setConstraints] = useState('');
  const [duration, setDuration] = useState(6);
  const [aspectRatio, setAspectRatio] = useState('16:9');
  const [rewriteMode, setRewriteMode] = useState<'strict' | 'balanced' | 'creative'>('balanced');
  const [shotCount, setShotCount] = useState(0);
  const [outputLanguage, setOutputLanguage] = useState<'中文' | 'English'>('中文');
  const [complexity, setComplexity] = useState<'AUTO' | '简单' | '复杂'>('AUTO');
  const [subtitlePolicy, setSubtitlePolicy] = useState<'AUTO' | '不要字幕' | '需要字幕' | '保留原要求'>('AUTO');
  const [stability, setStability] = useState<'AUTO' | '精简' | '强约束'>('AUTO');
  const [assets, setAssets] = useState<MediaAsset[]>([]);
  const [settings, setSettings] = useState(initialSettings);
  const [apiKey, setApiKey] = useState('');
  const [output, setOutput] = useState('');
  const [status, setStatus] = useState('就绪');
  const [busy, setBusy] = useState(false);
  const [history, setHistory] = useState<HistoryRecord[]>([]);
  const [historyKeyword, setHistoryKeyword] = useState('');
  const [historyTarget, setHistoryTarget] = useState<'全部模型' | TargetModel>('全部模型');
  const [historyNewestFirst, setHistoryNewestFirst] = useState(true);
  const [view, setView] = useState<'create' | 'history' | 'settings'>('create');
  const modes = target === 'MiniMax H3' ? H3_MODES : SEEDANCE_MODES;

  useEffect(() => { void window.desktopApi.loadSettings().then(async (value) => { setSettings(value); if (value.rememberApiKey) setApiKey(await window.desktopApi.loadApiKey(value.provider)); }); void refreshHistory(); }, []);
  useEffect(() => { setMode(target === 'MiniMax H3' ? 'T2VA' : 'AUTO'); setAssets([]); }, [target]);
  const totalSize = useMemo(() => (assets.reduce((sum, asset) => sum + asset.size, 0) / 1024 / 1024).toFixed(1), [assets]);
  const visibleHistory = useMemo(() => {
    const keyword = historyKeyword.trim().toLocaleLowerCase();
    return history.filter((record) => historyTarget === '全部模型' || record.target === historyTarget).filter((record) => !keyword || `${record.target}\n${record.mode}\n${record.description}\n${record.prompt}`.toLocaleLowerCase().includes(keyword)).sort((a, b) => (historyNewestFirst ? -1 : 1) * a.createdAt.localeCompare(b.createdAt));
  }, [history, historyKeyword, historyTarget, historyNewestFirst]);

  async function refreshHistory() { setHistory(await window.desktopApi.history()); }
  async function addAssets() { const selected = await window.desktopApi.selectMedia(); setAssets((current) => [...current, ...selected]); }
  async function generate() {
    const request: OptimizeRequest = { target, mode, description, constraints, duration, aspectRatio, rewriteMode, shotCount, outputLanguage, complexity, subtitlePolicy, stability, provider: settings.provider, apiKey, baseUrl: settings.baseUrl, model: settings.model, assets };
    setBusy(true); setStatus('正在理解描述和参考素材……');
    try { const result = await window.desktopApi.optimize(request); setOutput(result.prompt); setStatus(result.warnings.length ? `生成成功，有 ${result.warnings.length} 项格式提醒：${result.warnings.join('；')}` : '生成成功并通过本地格式校验'); await refreshHistory(); }
    catch (error) { setStatus(error instanceof Error ? error.message : String(error)); }
    finally { setBusy(false); }
  }
  async function saveSettings() { await window.desktopApi.saveSettings(settings, apiKey); setStatus('设置已保存'); }
  async function changeProvider(provider: Provider) { setSettings((value) => ({ ...value, provider })); setApiKey(await window.desktopApi.loadApiKey(provider)); }
  function moveAsset(index: number, direction: -1 | 1) { setAssets((list) => { const next = [...list]; const targetIndex = index + direction; if (targetIndex < 0 || targetIndex >= next.length) return list; [next[index], next[targetIndex]] = [next[targetIndex], next[index]]; return next; }); }

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><span className="brand-mark">邪</span><div><strong>AI 邪修</strong><small>Prompt Studio</small></div></div>
      <nav>
        <button className={view === 'create' ? 'active' : ''} onClick={() => setView('create')}>创作工作台</button>
        <button className={view === 'history' ? 'active' : ''} onClick={() => setView('history')}>历史记录 <em>{history.length}</em></button>
        <button className={view === 'settings' ? 'active' : ''} onClick={() => setView('settings')}>模型设置</button>
      </nav>
      <div className="sidebar-foot"><span className="pulse" />Electron 架构预览版<small>本地数据 · 安全存储</small></div>
    </aside>
    <main>
      <header><div><p className="eyebrow">VIDEO PROMPT ENGINE</p><h1>{view === 'create' ? '创作工作台' : view === 'history' ? '提示词历史' : '提示词模型设置'}</h1></div><div className="status">{busy && <span className="spinner" />}{status}</div></header>

      {view === 'create' && <div className="workspace">
        <section className="panel controls">
          <div className="segmented"><button className={target === 'MiniMax H3' ? 'selected' : ''} onClick={() => setTarget('MiniMax H3')}>MiniMax H3</button><button className={target === 'Seedance 2.0' ? 'selected' : ''} onClick={() => setTarget('Seedance 2.0')}>Seedance 2.0</button></div>
          <label>生成能力<select value={mode} onChange={(event) => setMode(event.target.value)}>{modes.map((item) => <option value={item} key={item}>{MODE_LABELS[item]} · {item}</option>)}</select></label>
          <div className="row"><label>时长<select value={duration} onChange={(event) => setDuration(Number(event.target.value))}>{target === 'Seedance 2.0' && <option value={0}>AUTO</option>}{Array.from({ length: 12 }, (_, i) => i + 4).map((x) => <option key={x}>{x}</option>)}</select></label><label>画幅<select value={aspectRatio} onChange={(event) => setAspectRatio(event.target.value)}>{['21:9','16:9','4:3','1:1','3:4','9:16'].map((x) => <option key={x}>{x}</option>)}</select></label></div>
          <label>改写强度<select value={rewriteMode} onChange={(event) => setRewriteMode(event.target.value as typeof rewriteMode)}><option value="strict">严格改写</option><option value="balanced">平衡优化</option><option value="creative">创意增强</option></select></label>
          <label>镜头数量<select value={shotCount} onChange={(event) => setShotCount(Number(event.target.value))}><option value={0}>AUTO</option>{Array.from({ length: 20 }, (_, i) => i + 1).map((x) => <option key={x}>{x}</option>)}</select></label>
          {target === 'Seedance 2.0' && <div className="advanced"><p>Seedance 专属控制</p><label>输出语言<select value={outputLanguage} onChange={(event) => setOutputLanguage(event.target.value as typeof outputLanguage)}><option>中文</option><option>English</option></select></label><label>分镜复杂度<select value={complexity} onChange={(event) => setComplexity(event.target.value as typeof complexity)}><option>AUTO</option><option>简单</option><option>复杂</option></select></label><label>字幕策略<select value={subtitlePolicy} onChange={(event) => setSubtitlePolicy(event.target.value as typeof subtitlePolicy)}><option>AUTO</option><option>不要字幕</option><option>需要字幕</option><option>保留原要求</option></select></label><label>稳定性策略<select value={stability} onChange={(event) => setStability(event.target.value as typeof stability)}><option>AUTO</option><option>精简</option><option>强约束</option></select></label></div>}
        </section>
        <section className="panel editor">
          <div className="panel-title"><div><span>01</span><h2>描述你的创意</h2></div><small>{description.length} 字</small></div>
          <textarea className="description" value={description} onChange={(event) => setDescription(event.target.value)} placeholder="用自然语言描述主体、动作、场景、镜头、对白、声音和禁止事项……" />
          <label>硬性约束<textarea value={constraints} onChange={(event) => setConstraints(event.target.value)} placeholder="例如：保持人物服装不变，不出现字幕，不改变产品颜色" /></label>
          <div className="panel-title asset-heading"><div><span>02</span><h2>参考素材</h2></div><button className="ghost" onClick={addAssets}>＋ 添加素材</button></div>
          <div className="asset-grid">{assets.length === 0 && <button className="dropzone" onClick={addAssets}><b>选择图片 / 视频</b><small>最多 12 个，总计不超过 60 MB</small></button>}{assets.map((asset, index) => <article className="asset" key={asset.id}>{asset.previewUrl ? <img src={asset.previewUrl} onDoubleClick={() => void window.desktopApi.openMedia(asset.path)} /> : <button className="video-icon" onClick={() => void window.desktopApi.openMedia(asset.path)}>▶</button>}<div><strong title={asset.name}>{asset.kind === 'image' ? `图片 ${assets.slice(0, index + 1).filter((x) => x.kind === 'image').length}` : `视频 ${assets.slice(0, index + 1).filter((x) => x.kind === 'video').length}`} · {asset.name}</strong><small>{(asset.size / 1024 / 1024).toFixed(1)} MB</small></div><input placeholder="素材用途" value={asset.note} onChange={(event) => setAssets((list) => list.map((x) => x.id === asset.id ? { ...x, note: event.target.value } : x))} /><div className="asset-actions"><button disabled={index === 0} onClick={() => moveAsset(index, -1)}>↑</button><button disabled={index === assets.length - 1} onClick={() => moveAsset(index, 1)}>↓</button><button onClick={() => setAssets((list) => list.filter((x) => x.id !== asset.id))}>×</button></div></article>)}</div>
          {assets.length > 0 && <small className="asset-summary">{assets.length} 个素材 · {totalSize} MB</small>}
        </section>
        <section className="panel result">
          <div className="panel-title"><div><span>03</span><h2>优化结果</h2></div><div className="actions"><button onClick={() => void window.desktopApi.copy(output)}>复制</button><button onClick={() => void window.desktopApi.savePrompt(output)}>保存</button></div></div>
          <textarea value={output} onChange={(event) => setOutput(event.target.value)} placeholder="优化后的规范提示词会显示在这里……" />
          <button className="generate" disabled={busy} onClick={generate}>{busy ? '正在生成…' : '生成规范提示词'}<span>⌘ ↵</span></button>
        </section>
      </div>}

      {view === 'settings' && <section className="panel settings-page"><h2>提示词理解供应商</h2><p>API Key 只在主进程中使用；勾选记住后通过操作系统加密能力保存。</p><label>供应商<select value={settings.provider} onChange={(event) => void changeProvider(event.target.value as Provider)}><option value="seedance">贞贞平价小屋（推荐）</option><option value="workshop">贞贞的 AI 工坊</option><option value="openai">OpenAI 兼容接口</option></select></label><label>API Key<input type="password" value={apiKey} onChange={(event) => setApiKey(event.target.value)} /></label>{settings.provider === 'openai' && <><label>Base URL<input value={settings.baseUrl} onChange={(event) => setSettings({ ...settings, baseUrl: event.target.value })} placeholder="https://example.com/v1" /></label><label>视觉模型 ID<input value={settings.model} onChange={(event) => setSettings({ ...settings, model: event.target.value })} /></label></>}<label className="checkbox"><input type="checkbox" checked={settings.rememberApiKey} onChange={(event) => setSettings({ ...settings, rememberApiKey: event.target.checked })} />记住 API Key</label><button className="generate" onClick={saveSettings}>保存设置</button></section>}

      {view === 'history' && <section className="panel history-page"><div className="history-head"><p>显示 {visibleHistory.length} / {history.length} 条，本机保存</p><button onClick={refreshHistory}>刷新</button></div><div className="history-filters"><input placeholder="搜索描述或提示词" value={historyKeyword} onChange={(event) => setHistoryKeyword(event.target.value)} /><select value={historyTarget} onChange={(event) => setHistoryTarget(event.target.value as typeof historyTarget)}><option>全部模型</option><option>MiniMax H3</option><option>Seedance 2.0</option></select><select value={historyNewestFirst ? '最新优先' : '最早优先'} onChange={(event) => setHistoryNewestFirst(event.target.value === '最新优先')}><option>最新优先</option><option>最早优先</option></select></div>{visibleHistory.map((record) => <article key={record.recordId}><div><strong>{record.target} · {MODE_LABELS[record.mode] || record.mode}</strong><time>{new Date(record.createdAt).toLocaleString()}</time></div><p>{record.description}</p><pre>{record.prompt}</pre><button onClick={() => void window.desktopApi.copy(record.prompt)}>复制提示词</button></article>)}</section>}
    </main>
  </div>;
}

const root = document.getElementById('root');
if (!root) throw new Error('应用根节点不存在。');
createRoot(root).render(<React.StrictMode><App /></React.StrictMode>);
