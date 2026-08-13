import type { MediaAsset, OptimizeRequest } from './contracts';

export const H3_MODES = ['T2VA', 'I2VA', 'FL2VA', 'L2VA', 'Ref2VA'] as const;
export const SEEDANCE_MODES = ['AUTO', 'T2V', 'I2V', 'FL-I2V', 'MultiRef', 'VideoEdit', 'VideoExtend', 'TrackFill', 'Combined'] as const;
export const MODE_LABELS: Record<string, string> = {
  T2VA: '文生视频', I2VA: '图生视频', FL2VA: '首尾帧生视频', L2VA: '尾帧生视频', Ref2VA: '全参考生视频',
  AUTO: '自动判断', T2V: '文生视频', I2V: '图生视频', 'FL-I2V': '首尾帧生视频', MultiRef: '多模态参考生成',
  VideoEdit: '视频编辑（增删改）', VideoExtend: '视频延长（向前/向后）', TrackFill: '轨道补齐（多视频衔接）', Combined: '组合任务（参考+编辑）',
};

export const PURPOSE_OPTIONS = ['作为起始画面','作为结束画面','锁定人物外貌','参考服装造型','参考产品或道具','参考场景构图','参考画面风格','参考动作表演','参考镜头运动','参考光线色彩','作为待编辑视频','作为待延长视频','作为轨道片段'] as const;

function counts(assets: MediaAsset[]) {
  const value = { image: 0, video: 0 };
  for (const asset of assets) value[asset.kind] += 1;
  return value;
}

export function validateRequest(request: OptimizeRequest): string[] {
  const errors: string[] = [];
  const total = counts(request.assets);
  if (!request.description.trim()) errors.push('请填写创作描述。');
  if (request.duration !== 0 && (request.duration < 4 || request.duration > 15)) errors.push(`${request.target} 时长必须为 AUTO 或 4–15 秒。`);
  for (const asset of request.assets) {
    if (asset.kind === 'image' && asset.size > (request.target === 'MiniMax H3' ? 10 : 30) * 1024 * 1024) errors.push(`图片 ${asset.name} 超过大小限制。`);
    if (asset.kind === 'video' && asset.size >= 50 * 1024 * 1024) errors.push(`视频 ${asset.name} 必须小于 50 MB。`);
  }
  if (request.assets.reduce((sum, asset) => sum + asset.size, 0) > 60 * 1024 * 1024) errors.push('素材总大小超过 60 MB 安全上限（官方请求体上限为 64 MB）。');
  if (request.assets.length > 12) errors.push('所有素材合计最多 12 个。');

  if (request.target === 'MiniMax H3') {
    const requirements: Record<string, [number, number, string]> = {
      T2VA: [0, 0, 'MiniMax H3 文生视频不接受图片或视频素材。'],
      I2VA: [1, 0, 'MiniMax H3 图生视频只能使用 1 张起始图片；如有首尾两张图片，请选择“首尾帧生视频”，多图参考请选择“全参考生视频”。'],
      FL2VA: [2, 0, 'MiniMax H3 首尾帧生视频必须使用 2 张图片。'],
      L2VA: [1, 0, 'MiniMax H3 尾帧生视频必须使用 1 张结束图片。'],
    };
    const rule = requirements[request.mode];
    if (rule && (total.image !== rule[0] || total.video !== rule[1])) errors.push(rule[2]);
    if (request.mode === 'Ref2VA') {
      if (!request.assets.length) errors.push('全参考模式至少需要一个参考素材。');
      if (total.image > 9) errors.push('全参考模式最多支持 9 张图片。');
      if (total.video > 3) errors.push('全参考模式最多支持 3 个视频。');
    }
  } else {
    if (total.image > 9) errors.push('Seedance 2.0 最多支持 9 张图片。');
    if (total.video > 3) errors.push('Seedance 2.0 最多支持 3 个视频。');
    const requirements: Record<string, [number, number, string]> = {
      T2V: [0, 0, 'Seedance 2.0 文生视频不能添加素材。'],
      I2V: [1, 0, 'Seedance 2.0 图生视频需要且只能使用 1 张起始图片；多图参考请选择“多模态参考生成”。'],
      'FL-I2V': [2, 0, 'Seedance 2.0 首尾帧生视频需要且只能使用首帧、尾帧共 2 张图片。'],
    };
    const rule = requirements[request.mode];
    if (rule && (total.image !== rule[0] || total.video !== rule[1])) errors.push(rule[2]);
    if (['VideoEdit', 'VideoExtend', 'Combined'].includes(request.mode) && total.video < 1) errors.push(`${MODE_LABELS[request.mode]}至少需要 1 个源视频。`);
    if (request.mode === 'TrackFill' && total.video < 2) errors.push('轨道补齐至少需要 2 个源视频。');
    if (request.mode === 'MultiRef' && !request.assets.length) errors.push('多模态参考生成至少需要 1 个参考素材。');
  }
  return errors;
}
