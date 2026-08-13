import type { MediaAsset, OptimizeRequest } from './contracts';

export const H3_MODES = ['T2VA', 'I2VA', 'FL2VA', 'L2VA', 'Ref2VA'] as const;
export const SEEDANCE_MODES = ['AUTO', 'T2V', 'I2V', 'FL-I2V', 'MultiRef', 'VideoEdit', 'VideoExtend', 'TrackFill', 'Combined'] as const;

export const MODE_LABELS: Record<string, string> = {
  T2VA: '文生视频', I2VA: '图生视频', FL2VA: '首尾帧生视频', L2VA: '尾帧生视频', Ref2VA: '全参考生视频',
  AUTO: '自动判断', T2V: '文生视频', I2V: '图生视频', 'FL-I2V': '首尾帧生视频', MultiRef: '多模态参考生成',
  VideoEdit: '视频编辑', VideoExtend: '视频延长', TrackFill: '轨道补齐', Combined: '组合任务',
};

function counts(assets: MediaAsset[]) {
  return assets.reduce((value, asset) => ({ ...value, [asset.kind]: value[asset.kind] + 1 }), { image: 0, video: 0 });
}

export function validateRequest(request: OptimizeRequest): string[] {
  const errors: string[] = [];
  const total = counts(request.assets);
  if (!request.description.trim()) errors.push('请填写创作描述。');
  if (request.duration !== 0 && (request.duration < 4 || request.duration > 15)) errors.push('视频时长必须为 AUTO 或 4–15 秒。');
  if (request.assets.reduce((sum, asset) => sum + asset.size, 0) > 60 * 1024 * 1024) errors.push('素材总大小超过 60 MB 安全上限。');
  if (request.assets.length > 12) errors.push('素材总数最多 12 个。');
  if (request.target === 'MiniMax H3') {
    const expected: Record<string, [number, number]> = { T2VA: [0, 0], I2VA: [1, 0], FL2VA: [2, 0], L2VA: [1, 0] };
    const rule = expected[request.mode];
    if (rule && (total.image !== rule[0] || total.video !== rule[1])) errors.push(`${MODE_LABELS[request.mode]}需要 ${rule[0]} 张图片且不接受视频。`);
    if (request.mode === 'Ref2VA' && request.assets.length === 0) errors.push('全参考模式至少需要一个参考素材。');
    if (request.mode === 'Ref2VA' && (total.image > 9 || total.video > 3)) errors.push('全参考模式最多 9 张图片和 3 个视频。');
  } else {
    if (total.image > 9 || total.video > 3) errors.push('Seedance 2.0 最多支持 9 张图片和 3 个视频。');
    if (request.mode === 'T2V' && request.assets.length) errors.push('文生视频不能添加素材。');
    if (request.mode === 'I2V' && (total.image !== 1 || total.video)) errors.push('图生视频需要且只能使用 1 张起始图片。');
    if (request.mode === 'FL-I2V' && (total.image !== 2 || total.video)) errors.push('首尾帧生视频需要且只能使用 2 张图片。');
    if (['VideoEdit', 'VideoExtend', 'Combined'].includes(request.mode) && total.video < 1) errors.push('该能力至少需要 1 个源视频。');
    if (request.mode === 'TrackFill' && total.video < 2) errors.push('轨道补齐至少需要 2 个源视频。');
    if (request.mode === 'MultiRef' && !request.assets.length) errors.push('多模态参考生成至少需要一个素材。');
  }
  return errors;
}
