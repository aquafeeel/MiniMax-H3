import { describe, expect, it } from 'vitest';
import type { OptimizeRequest } from './contracts';
import { buildPrompts, validateOutput } from './prompt-engine';

const base: OptimizeRequest = {
  target: 'MiniMax H3', mode: 'FL2VA', description: '人物从室内走向室外', constraints: '', duration: 8,
  aspectRatio: '16:9', rewriteMode: 'balanced', shotCount: 2, outputLanguage: '中文', complexity: 'AUTO',
  subtitlePolicy: 'AUTO', stability: 'AUTO', provider: 'seedance', apiKey: 'key', baseUrl: '', model: '', assets: [],
};

describe('prompt engine', () => {
  it('embeds the official guide and keyframe duration', () => {
    const prompts = buildPrompts(base, 'OFFICIAL');
    expect(prompts.system).toContain('OFFICIAL');
    expect(prompts.user).toContain('8.00 seconds');
  });
  it('detects missing H3 fields', () => expect(validateOutput(base, '[Shot 1]')).toHaveLength(3));
  it('keeps Seedance free of H3 protocol', () => {
    const prompts = buildPrompts({ ...base, target: 'Seedance 2.0', mode: 'I2V' }, '');
    expect(prompts.system).toContain('not MiniMax-H3');
  });
});
