import { describe, expect, it } from 'vitest';
import type { OptimizeRequest } from './contracts';
import { buildPrompts, reorderFields, validateOutput } from './prompt-engine';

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
  it('detects missing H3 fields and keyframe alignment', () => expect(validateOutput(base, '[Shot 1]')).toHaveLength(2));
  it('keeps Seedance free of H3 protocol', () => {
    const prompts = buildPrompts({ ...base, target: 'Seedance 2.0', mode: 'I2V' }, '');
    expect(prompts.system).toContain('not MiniMax-H3');
  });
  it('reorders H3 fields without changing the prefix', () => {
    const source = '[Shot 1]\nnon_diegetic_music: music\nintegrated_multimodal_description: scene\noverall_soundscape: rain';
    expect(reorderFields('T2VA', source)).toBe('[Shot 1]\n\nintegrated_multimodal_description: scene\n\noverall_soundscape: rain\n\nnon_diegetic_music: music');
  });
  it('reports invalid timestamps and unclosed dialogue', () => {
    const text = 'integrated_multimodal_description: [Shot 1] At 00:08.000 <d>hello\noverall_soundscape: rain\nnon_diegetic_music: N/A';
    const warnings = validateOutput({ ...base, mode: 'T2VA' }, text);
    expect(warnings.some((item) => item.includes('不在 8.00 秒'))).toBe(true);
    expect(warnings).toContain('对白 <d> 标签未闭合。');
  });
});
