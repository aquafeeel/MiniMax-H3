import { describe, expect, it } from 'vitest';
import type { OptimizeRequest } from './contracts';
import { validateRequest } from './modes';

function request(overrides: Partial<OptimizeRequest> = {}): OptimizeRequest {
  return {
    target: 'MiniMax H3', mode: 'T2VA', description: '雨夜便利店', constraints: '', duration: 6,
    aspectRatio: '16:9', rewriteMode: 'balanced', shotCount: 0, outputLanguage: '中文', complexity: 'AUTO',
    subtitlePolicy: 'AUTO', stability: 'AUTO', provider: 'seedance', apiKey: 'key', baseUrl: '', model: '', assets: [],
    ...overrides,
  };
}

describe('validateRequest', () => {
  it('accepts H3 text-to-video without assets', () => expect(validateRequest(request())).toEqual([]));
  it('requires two videos for Seedance track fill', () => expect(validateRequest(request({ target: 'Seedance 2.0', mode: 'TrackFill' }))).toContain('轨道补齐至少需要 2 个源视频。'));
  it('rejects an empty description', () => expect(validateRequest(request({ description: '' }))).toContain('请填写创作描述。'));
});
