export type TargetModel = 'MiniMax H3' | 'Seedance 2.0';
export type Provider = 'seedance' | 'workshop' | 'openai';

export interface MediaAsset {
  id: string;
  path: string;
  name: string;
  kind: 'image' | 'video';
  size: number;
  previewUrl?: string;
  note: string;
}

export interface OptimizeRequest {
  target: TargetModel;
  mode: string;
  description: string;
  constraints: string;
  duration: number;
  aspectRatio: string;
  rewriteMode: 'strict' | 'balanced' | 'creative';
  shotCount: number;
  outputLanguage: '中文' | 'English';
  complexity: 'AUTO' | '简单' | '复杂';
  subtitlePolicy: 'AUTO' | '不要字幕' | '需要字幕' | '保留原要求';
  stability: 'AUTO' | '精简' | '强约束';
  provider: Provider;
  apiKey: string;
  baseUrl: string;
  model: string;
  assets: MediaAsset[];
}

export interface OptimizeResult { prompt: string; warnings: string[] }
export interface AppSettings {
  provider: Provider;
  baseUrl: string;
  model: string;
  rememberApiKey: boolean;
}

export interface HistoryRecord {
  recordId: string;
  createdAt: string;
  target: TargetModel;
  mode: string;
  description: string;
  prompt: string;
  duration: string;
  aspectRatio: string;
}

export interface DesktopApi {
  selectMedia(): Promise<MediaAsset[]>;
  optimize(request: OptimizeRequest): Promise<OptimizeResult>;
  loadSettings(): Promise<AppSettings>;
  saveSettings(settings: AppSettings, apiKey: string): Promise<void>;
  loadApiKey(provider: Provider): Promise<string>;
  history(): Promise<HistoryRecord[]>;
  openMedia(path: string): Promise<void>;
  savePrompt(prompt: string): Promise<boolean>;
}
