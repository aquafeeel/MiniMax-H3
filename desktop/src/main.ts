import { app, BrowserWindow, clipboard, dialog, ipcMain, safeStorage, shell } from 'electron';
import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';
import started from 'electron-squirrel-startup';
import type { AppSettings, HistoryRecord, MediaAsset, OptimizeRequest, Provider } from './shared/contracts';
import { buildPrompts, reorderFields, validateOutput } from './shared/prompt-engine';
import { validateRequest } from './shared/modes';

if (started) app.quit();

const IMAGE_EXTENSIONS = new Set(['.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp', '.tif', '.tiff']);
const VIDEO_EXTENSIONS = new Set(['.mp4', '.avi', '.mov', '.mkv']);
const defaults: AppSettings = { provider: 'seedance', baseUrl: '', model: '', rememberApiKey: false };

interface StoredSettings { provider?: string; base_url?: string; baseUrl?: string; model?: string; remember_api_key?: boolean; rememberApiKey?: boolean }
interface StoredHistory { record_id?: string; recordId?: string; created_at?: string; createdAt?: string; target?: string; mode?: string; description?: string; prompt?: string; duration?: string; aspect_ratio?: string; aspectRatio?: string }

function dataPath(file: string) { return path.join(app.getPath('appData'), 'MiniMaxH3PromptStudio', file); }
async function readJson<T>(file: string, fallback: T): Promise<T> {
  try { return JSON.parse(await fs.readFile(dataPath(file), 'utf8')) as T; } catch { return fallback; }
}
async function writeJson(file: string, value: unknown) {
  const target = dataPath(file); await fs.mkdir(path.dirname(target), { recursive: true });
  await fs.writeFile(`${target}.tmp`, JSON.stringify(value, null, 2), 'utf8'); await fs.rename(`${target}.tmp`, target);
}
async function loadSettings(): Promise<AppSettings> {
  const raw = await readJson<StoredSettings>('config.json', {});
  const provider = raw.provider === 'workshop' || raw.provider === 'openai' ? raw.provider : raw.provider === 'seedance' ? 'seedance' : defaults.provider;
  return { provider, baseUrl: raw.baseUrl ?? raw.base_url ?? '', model: raw.model ?? '', rememberApiKey: Boolean(raw.rememberApiKey ?? raw.remember_api_key) };
}
function normalizeHistory(raw: StoredHistory[]): HistoryRecord[] {
  return raw.flatMap((item) => {
    const target = item.target === 'MiniMax H3' || item.target === 'Seedance 2.0' ? item.target : null;
    const recordId = item.recordId ?? item.record_id; const createdAt = item.createdAt ?? item.created_at;
    if (!recordId || !createdAt || !target || !item.mode || !item.description || !item.prompt) return [];
    return [{ recordId, createdAt, target, mode: item.mode, description: item.description, prompt: item.prompt, duration: item.duration ?? '', aspectRatio: item.aspectRatio ?? item.aspect_ratio ?? '' }];
  });
}
async function loadHistory(): Promise<HistoryRecord[]> { return normalizeHistory(await readJson<StoredHistory[]>('history.json', [])); }
function serializeHistory(records: HistoryRecord[]): StoredHistory[] {
  return records.map((record) => ({ record_id: record.recordId, created_at: record.createdAt, target: record.target, mode: record.mode, description: record.description, prompt: record.prompt, duration: record.duration, aspect_ratio: record.aspectRatio }));
}
function credentialFile(provider: Provider) { return dataPath(`credential-${provider}.bin`); }
async function loadApiKey(provider: Provider): Promise<string> {
  try { if (!safeStorage.isEncryptionAvailable()) return ''; return safeStorage.decryptString(await fs.readFile(credentialFile(provider))); } catch { return ''; }
}
async function saveApiKey(provider: Provider, key: string) {
  const target = credentialFile(provider);
  if (!key) { await fs.rm(target, { force: true }); return; }
  if (!safeStorage.isEncryptionAvailable()) throw new Error('当前系统无法安全保存 API Key。');
  await fs.mkdir(path.dirname(target), { recursive: true }); await fs.writeFile(target, safeStorage.encryptString(key));
}

function mediaKind(file: string): 'image' | 'video' {
  const extension = path.extname(file).toLowerCase();
  if (IMAGE_EXTENSIONS.has(extension)) return 'image';
  if (VIDEO_EXTENSIONS.has(extension)) return 'video';
  throw new Error(`不支持的素材格式：${path.basename(file)}`);
}
async function toAsset(file: string): Promise<MediaAsset> {
  const stat = await fs.stat(file); const kind = mediaKind(file);
  return { id: crypto.randomUUID(), path: file, name: path.basename(file), kind, size: stat.size, previewUrl: kind === 'image' ? `file://${file.replace(/\\/g, '/')}` : undefined, note: '' };
}
function mime(file: string) {
  const map: Record<string, string> = { '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.gif': 'image/gif', '.webp': 'image/webp', '.mp4': 'video/mp4', '.mov': 'video/quicktime', '.avi': 'video/x-msvideo', '.mkv': 'video/x-matroska' };
  return map[path.extname(file).toLowerCase()] || 'application/octet-stream';
}
async function dataUrl(file: string) { return `data:${mime(file)};base64,${(await fs.readFile(file)).toString('base64')}`; }
function providerConfig(request: OptimizeRequest) {
  if (request.provider === 'seedance') return { endpoint: 'https://api.seedance.nz/v1/chat/completions', model: 'bytedance/doubao-seed-evolving' };
  if (request.provider === 'workshop') return { endpoint: 'https://ai.t8star.org/v1/chat/completions', model: request.model.trim() || 'gemini-3.5-flash' };
  const base = request.baseUrl.trim().replace(/\/$/, '');
  if (!/^https?:\/\//.test(base)) throw new Error('OpenAI 兼容 Base URL 必须以 http:// 或 https:// 开头。');
  if (!request.model.trim()) throw new Error('OpenAI 兼容接口需要填写视觉模型 ID。');
  const endpoint = base.endsWith('/chat/completions') ? base : `${base.endsWith('/v1') ? base : `${base}/v1`}/chat/completions`;
  return { endpoint, model: request.model.trim() };
}
function cleanKey(value: string) {
  const key = value.trim();
  if (!key) throw new Error('当前提示词模型供应商缺少 API Key。');
  if (/^bearer\s+/i.test(key) || /[\r\n]/.test(key)) throw new Error('API Key 格式错误，请只粘贴 Key 本身。');
  return key;
}
async function uploadSeedance(key: string, asset: MediaAsset): Promise<string> {
  const form = new FormData(); form.append('file', new Blob([await fs.readFile(asset.path)], { type: mime(asset.path) }), asset.name);
  const response = await fetch('https://api.seedance.nz/v1/files/upload', { method: 'POST', headers: { Authorization: `Bearer ${key}` }, body: form });
  if (!response.ok) throw new Error(`素材上传返回 HTTP ${response.status}：${(await response.text()).slice(0, 500)}`);
  const body = await response.json() as { url?: string }; if (!body.url) throw new Error('素材上传未返回有效 URL。'); return body.url;
}
async function optimize(request: OptimizeRequest) {
  const errors = validateRequest(request); if (errors.length) throw new Error(errors.join('\n'));
  const key = cleanKey(request.apiKey || await loadApiKey(request.provider));
  const guideName = request.mode === 'Ref2VA' ? 'ref-en.txt' : 'base-en.txt';
  const guideCandidates = [path.join(process.resourcesPath, 'resources', guideName), path.resolve(__dirname, '../../../h3_prompt_optimizer/resources', guideName)];
  let guide = ''; for (const candidate of guideCandidates) { try { guide = await fs.readFile(candidate, 'utf8'); break; } catch { /* next */ } }
  if (!guide && request.target === 'MiniMax H3') throw new Error('无法加载 MiniMax H3 官方提示词规范。');
  const prompts = buildPrompts(request, guide); const parts: Record<string, unknown>[] = [{ type: 'text', text: prompts.user }];
  const sequence = { image: 0, video: 0 };
  for (const asset of request.assets) {
    sequence[asset.kind] += 1; const label = prompts.labelStyle === 'seedance' ? `@${asset.kind === 'image' ? '图片' : '视频'}${sequence[asset.kind]}` : `<${asset.kind === 'image' ? 'Picture' : 'Video'} ${sequence[asset.kind]}>`;
    parts.push({ type: 'text', text: `The next attached ${asset.kind} is ${label}. Analyze its complete content.` });
    if (request.provider === 'seedance') { const url = await uploadSeedance(key, asset); parts.push({ type: `${asset.kind}_url`, [`${asset.kind}_url`]: { url } }); }
    else { const type = request.provider === 'workshop' || asset.kind === 'image' ? 'image_url' : 'video_url'; parts.push({ type, [type]: { url: await dataUrl(asset.path) } }); }
  }
  const config = providerConfig(request);
  const response = await fetch(config.endpoint, { method: 'POST', headers: { Authorization: `Bearer ${key}`, 'Content-Type': 'application/json' }, body: JSON.stringify({ model: config.model, messages: [{ role: 'system', content: prompts.system }, { role: 'user', content: parts.length > 1 ? parts : prompts.user }], temperature: 0.3, stream: false }), signal: AbortSignal.timeout(300_000) });
  if (!response.ok) throw new Error(`提示词模型返回 HTTP ${response.status}：${(await response.text()).slice(0, 1000)}`);
  const body = await response.json() as { choices?: Array<{ message?: { content?: string | Array<{ text?: string }> } }> };
  const raw = body.choices?.[0]?.message?.content; const prompt = typeof raw === 'string' ? raw : raw?.map((item) => item.text || '').join('');
  if (!prompt?.trim()) throw new Error('提示词模型未返回可用文本。');
  const stripped = prompt.replace(/^```[^\n]*\n|\n```$/g, '').trim();
  const cleaned = request.target === 'MiniMax H3' ? reorderFields(request.mode, stripped) : stripped;
  const history = await loadHistory();
  history.push({ recordId: crypto.randomUUID().replace(/-/g, ''), createdAt: new Date().toISOString(), target: request.target, mode: request.mode, description: request.description.trim(), prompt: cleaned, duration: request.duration ? String(request.duration) : 'AUTO', aspectRatio: request.aspectRatio });
  await writeJson('history.json', serializeHistory(history.slice(-1000))); return { prompt: cleaned, warnings: validateOutput(request, cleaned) };
}

function registerIpc() {
  ipcMain.handle('media:select', async () => { const result = await dialog.showOpenDialog({ properties: ['openFile', 'multiSelections'], filters: [{ name: '图片和视频', extensions: [...IMAGE_EXTENSIONS, ...VIDEO_EXTENSIONS].map((x) => x.slice(1)) }] }); return result.canceled ? [] : Promise.all(result.filePaths.map(toAsset)); });
  ipcMain.handle('prompt:optimize', (_event, request: OptimizeRequest) => optimize(request));
  ipcMain.handle('settings:load', () => loadSettings());
  ipcMain.handle('settings:save', async (_event, settings: AppSettings, apiKey: string) => { await writeJson('config.json', { provider: settings.provider, base_url: settings.baseUrl, model: settings.model, remember_api_key: settings.rememberApiKey }); await saveApiKey(settings.provider, settings.rememberApiKey ? apiKey : ''); });
  ipcMain.handle('credential:load', (_event, provider: Provider) => loadApiKey(provider));
  ipcMain.handle('history:list', async () => (await loadHistory()).reverse());
  ipcMain.handle('media:open', (_event, file: string) => shell.openPath(file));
  ipcMain.handle('prompt:save', async (_event, prompt: string) => { const result = await dialog.showSaveDialog({ defaultPath: 'video-prompt.txt', filters: [{ name: 'Text', extensions: ['txt'] }] }); if (result.canceled || !result.filePath) return false; await fs.writeFile(result.filePath, prompt, 'utf8'); return true; });
  ipcMain.handle('clipboard:write', (_event, value: string) => clipboard.writeText(value));
}

function createWindow() {
  const window = new BrowserWindow({ width: 1440, height: 920, minWidth: 1120, minHeight: 720, backgroundColor: '#0b1020', webPreferences: { preload: path.join(__dirname, 'preload.js'), contextIsolation: true, nodeIntegration: false, sandbox: true } });
  if (MAIN_WINDOW_VITE_DEV_SERVER_URL) void window.loadURL(MAIN_WINDOW_VITE_DEV_SERVER_URL); else void window.loadFile(path.join(__dirname, `../renderer/${MAIN_WINDOW_VITE_NAME}/index.html`));
}
app.whenReady().then(() => { registerIpc(); createWindow(); app.on('activate', () => { if (!BrowserWindow.getAllWindows().length) createWindow(); }); });
app.on('window-all-closed', () => { if (process.platform !== 'darwin') app.quit(); });
