import { PRESET_RIGS, type EyeStyle, type FaceEffect, type FaceRig, type MouthStyle, type VisualExpression } from './Mochi';
import type { Expression } from './useDevice';

export const EXPRESSION_LABELS: Record<VisualExpression, string> = {
  neutral: '安静陪伴',
  smile: '笑眼回应',
  gentle: '温柔安抚',
  shy: '害羞脸红',
  playful: '亲近撒娇',
  proud: '得意星星眼',
  curious: '好奇看看',
  surprised: '惊喜回应',
  thinking: '正在思考',
  sleepy: '困倦休息',
  pout: '委屈撇嘴',
  sad: '失落垂眼',
};

export const EXPRESSION_SHORT: { id: VisualExpression; label: string }[] = [
  { id: 'neutral', label: '平静' },
  { id: 'smile', label: '笑眼' },
  { id: 'gentle', label: '温柔' },
  { id: 'shy', label: '害羞' },
  { id: 'playful', label: '俏皮' },
  { id: 'proud', label: '得意' },
  { id: 'curious', label: '好奇' },
  { id: 'surprised', label: '惊喜' },
  { id: 'thinking', label: '思考' },
  { id: 'sleepy', label: '困倦' },
  { id: 'pout', label: '委屈' },
  { id: 'sad', label: '失落' },
];

export const EYE_OPTIONS: { id: EyeStyle; label: string }[] = [
  { id: 'round', label: '圆大眼' },
  { id: 'arc', label: '弯弯笑眼' },
  { id: 'soft_arc', label: '柔和弯眼' },
  { id: 'squint', label: '困倦眯眼' },
  { id: 'star', label: '星星眼' },
  { id: 'heart', label: '爱心眼' },
  { id: 'wink', label: '单眨眼' },
  { id: 'tight', label: '害羞 ><' },
  { id: 'dizzy', label: '晕眩漩涡' },
  { id: 'flat', label: '半眯/无语眼' },
];

export const MOUTH_OPTIONS: { id: MouthStyle; label: string }[] = [
  { id: 'smile', label: '微笑' },
  { id: 'open_smile', label: '开心张嘴' },
  { id: 'cat', label: '猫猫嘴 w' },
  { id: 'frown', label: '委屈撇嘴' },
  { id: 'o', label: '惊讶 o 嘴' },
  { id: 'wave', label: '害羞波浪嘴' },
  { id: 'flat', label: '淡定一字嘴' },
  { id: 'tongue', label: '吐舌调皮' },
];

export const EFFECT_OPTIONS: { id: FaceEffect; label: string }[] = [
  { id: 'none', label: '无特效' },
  { id: 'heart', label: '小爱心' },
  { id: 'sparkle', label: '闪亮星星' },
  { id: 'music', label: '开心音符' },
  { id: 'sweat', label: '尴尬汗滴' },
  { id: 'tear', label: '小泪滴' },
  { id: 'question', label: '疑惑问号' },
  { id: 'exclaim', label: '惊讶感叹' },
  { id: 'zzz', label: '困倦 zZ' },
  { id: 'anger', label: '生气井字' },
];

export type CustomFaceRule = {
  id: string;
  name: string;
  keywords: string[];
  rig: FaceRig;
  action: string;
};

const STORAGE_KEY = 'mochi-custom-faces-v1';

export function loadCustomFaces(): CustomFaceRule[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function saveCustomFace(rule: CustomFaceRule): CustomFaceRule[] {
  const existing = loadCustomFaces().filter(item => item.id !== rule.id);
  const next = [rule, ...existing].slice(0, 24);
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(next)); } catch { /* ignore */ }
  return next;
}

export function deleteCustomFace(id: string): CustomFaceRule[] {
  const next = loadCustomFaces().filter(item => item.id !== id);
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(next)); } catch { /* ignore */ }
  return next;
}

type Rule = {
  id: string;
  label: string;
  expression: VisualExpression;
  pattern: RegExp;
  reason: string;
};

const USER_RULES: Rule[] = [
  { id: 'scold', label: '严厉批评', expression: 'pout', pattern: /(笨|蠢|烦死了|搞砸|讨厌|滚|闭嘴|生气|骂|差劲|垃圾|真烦|傻瓜|不好)/, reason: '命中批评/责备语气' },
  { id: 'cold', label: '冷漠敷衍', expression: 'sad', pattern: /(随便|无所谓|算了|别烦我|不想聊|懒得|走开|哦[。.]?$)/, reason: '命中冷漠/疏离语气' },
  { id: 'tired', label: '疲惫倾诉', expression: 'gentle', pattern: /(难过|焦虑|累了|好累|压力|伤心|委屈|哭|不开心|崩溃|孤单|烦心|辛苦)/, reason: '命中疲惫/低落倾诉' },
  { id: 'sleepy', label: '晚安哄睡', expression: 'sleepy', pattern: /(晚安|困了|好困|睡觉|休息一下|熬夜|想睡)/, reason: '命中睡意/休息语气' },
  { id: 'affection', label: '撒娇亲近', expression: 'shy', pattern: /(贴贴|抱抱|最喜欢|爱你|好可爱|摸摸|乖乖|么么|亲亲|想你)/, reason: '命中亲近/撒娇语气' },
  { id: 'surprise', label: '突然惊喜', expression: 'surprised', pattern: /(哇|天哪|卧槽|太棒|惊喜|中奖|好消息|居然|竟然|不可思议)/, reason: '命中惊喜/感叹语气' },
  { id: 'tease', label: '傲娇挑衅', expression: 'proud', pattern: /(哼|肯定不会|答不出|小看|敢不敢|切|厉害吧|夸夸我)/, reason: '命中傲娇/得意语气' },
  { id: 'praise', label: '温柔夸奖', expression: 'smile', pattern: /(真棒|厉害|谢谢|感谢|做得好|优秀|开心|点赞|太好了|你好|早上好|嗨)/, reason: '命中夸奖/友好问候' },
  { id: 'serious', label: '严肃探讨', expression: 'thinking', pattern: /(分析|方案|风险|认真|总结|评估|架构|结论|步骤|对比)/, reason: '命中严肃/理性探讨' },
  { id: 'curious', label: '好奇追问', expression: 'curious', pattern: /(为什么|什么|怎么|如何|原理|咦|\?|？)/, reason: '命中好奇/追问语气' },
];

export function matchUserAttitude(text: string): Rule | null {
  const s = text.trim();
  if (!s) return null;
  for (const rule of USER_RULES) {
    if (rule.pattern.test(s)) return rule;
  }
  return null;
}

/**
 * Dynamically compose a nuanced FaceRig from arbitrary conversation text
 * (checks user-defined custom faces first, then layers micro-expression modifiers
 * instead of being restricted to fixed presets).
 */
export function inferDialogueFace(
  userText: string | undefined,
  replyText: string | undefined,
  baseExpression: Expression,
): { expression: VisualExpression; rig: FaceRig; label: string; tone?: string } {
  const combined = `${userText || ''} ${replyText || ''}`.trim();
  // 1. User-created custom expression rules take top priority.
  if (userText) {
    for (const custom of loadCustomFaces()) {
      if (custom.keywords.some(kw => kw && userText.includes(kw))) {
        return {
          expression: 'neutral',
          rig: custom.rig,
          label: custom.name,
          tone: `自定义 · ${custom.name}`,
        };
      }
    }
  }

  // 2. Compositional micro-expressions beyond fixed presets.
  if (userText) {
    if (/(无语|尴尬|服了|呵呵|离谱|汗|emm|\.\.\.|……)/.test(userText)) {
      return {
        expression: 'neutral',
        rig: { eyeStyle: 'flat', mouthStyle: 'flat', browTilt: 0.25, gazeX: 0.7, gazeY: 0, blush: 0.25, earDroop: 0.3, effect: 'sweat' },
        label: '无语斜眼',
        tone: '组合感知 · 尴尬无语',
      };
    }
    if (/(头大|晕了|好晕|看不懂|太难了|绕晕|迷糊|懵)/.test(userText)) {
      return {
        expression: 'curious',
        rig: { eyeStyle: 'dizzy', mouthStyle: 'wave', browTilt: -0.35, gazeX: 0, gazeY: 0, blush: 0.45, earDroop: 0.45, effect: 'sweat' },
        label: '晕头转向',
        tone: '组合感知 · 困惑迷糊',
      };
    }
    if (/(爱你|心动|超喜欢|太可爱了|爱死你)/.test(userText)) {
      return {
        expression: 'shy',
        rig: { eyeStyle: 'heart', mouthStyle: 'cat', browTilt: -0.1, gazeX: 0, gazeY: 0, blush: 0.95, earDroop: -0.5, effect: 'heart' },
        label: '心动爱心眼',
        tone: '组合感知 · 强烈喜爱',
      };
    }
    if (/(哈哈|笑死|好好笑|嘻嘻|嘿嘿|搞笑)/.test(userText)) {
      return {
        expression: 'smile',
        rig: { eyeStyle: 'arc', mouthStyle: 'open_smile', browTilt: 0, gazeX: 0, gazeY: -0.1, blush: 0.85, earDroop: -0.7, effect: 'music' },
        label: '开怀大笑',
        tone: '组合感知 · 欢乐大笑',
      };
    }
    if (/(略略略|调皮|逗你|鬼脸|捣蛋|坏蛋)/.test(userText)) {
      return {
        expression: 'playful',
        rig: { eyeStyle: 'wink', mouthStyle: 'tongue', browTilt: 0.2, gazeX: 0.35, gazeY: 0, blush: 0.72, earDroop: -0.55, effect: 'music' },
        label: '吐舌调皮',
        tone: '组合感知 · 俏皮逗趣',
      };
    }
  }

  // 3. Base attitude rule + dynamic micro-modifiers from punctuation and reply text.
  const hit = userText ? matchUserAttitude(userText) : null;
  const expr: VisualExpression = hit ? hit.expression : baseExpression;
  const rig: FaceRig = { ...PRESET_RIGS[expr] };

  if (/[!！]{2,}/.test(combined)) {
    rig.earDroop = Math.max(-1, rig.earDroop - 0.35);
    if (rig.effect === 'none') rig.effect = 'exclaim';
  }
  if (/[?？]/.test(userText || '') && !hit) {
    rig.gazeX = 0.45;
    rig.gazeY = -0.35;
    rig.effect = 'question';
  }
  if (replyText && /(♡|🐾|开心|不客气)/.test(replyText) && !hit) {
    rig.eyeStyle = 'arc';
    rig.mouthStyle = 'smile';
    rig.effect = 'sparkle';
  }

  return {
    expression: expr,
    rig,
    label: EXPRESSION_LABELS[expr],
    tone: hit ? `对话感知 · ${hit.label}` : undefined,
  };
}
