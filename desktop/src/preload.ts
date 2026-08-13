import { contextBridge, ipcRenderer } from 'electron';
import type { AppSettings, DesktopApi, OptimizeRequest, Provider } from './shared/contracts';

const api: DesktopApi & { copy(value: string): Promise<void> } = {
  selectMedia: () => ipcRenderer.invoke('media:select'),
  optimize: (request: OptimizeRequest) => ipcRenderer.invoke('prompt:optimize', request),
  loadSettings: () => ipcRenderer.invoke('settings:load'),
  saveSettings: (settings: AppSettings, apiKey: string) => ipcRenderer.invoke('settings:save', settings, apiKey),
  loadApiKey: (provider: Provider) => ipcRenderer.invoke('credential:load', provider),
  history: () => ipcRenderer.invoke('history:list'),
  openMedia: (file: string) => ipcRenderer.invoke('media:open', file),
  savePrompt: (prompt: string) => ipcRenderer.invoke('prompt:save', prompt),
  copy: (value: string) => ipcRenderer.invoke('clipboard:write', value),
};
contextBridge.exposeInMainWorld('desktopApi', api);
