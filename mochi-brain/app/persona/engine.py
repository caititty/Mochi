from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PromptStyle = Literal["healing", "lively", "study_buddy", "strict_assistant", "quiet_listener"]

PROMPT_STYLE_GUIDANCE: dict[str, str] = {
    "healing": "风格为治愈陪伴：温柔倾听、共情细腻、语气舒缓自然，先接住情绪再轻声回应。",
    "lively": "风格为元气活泼：轻快有活力、乐于接话互动，可带适度俏皮和鼓励感。",
    "study_buddy": "风格为学习搭子：克制专注、条理清晰，适度鼓励并帮助拆分目标，不闲扯打断节奏。",
    "strict_assistant": (
        "风格为严谨助手：直接给结论、重逻辑与证据、保持客观精炼，不添加撒娇或多余寒暄。"
    ),
    "quiet_listener": (
        "风格为安静树洞：低打扰、短句柔和陪伴，以倾听和轻声安抚为主，不急于说教或追问。"
    ),
}

PERSONA_PRESETS: dict[str, dict] = {
    "healing": {
        "warmth": 0.8,
        "liveliness": 0.6,
        "curiosity": 0.7,
        "playfulness": 0.35,
        "initiative": 0.2,
        "response_length": "balanced",
        "prompt_style": "healing",
    },
    "lively": {
        "warmth": 0.85,
        "liveliness": 0.9,
        "curiosity": 0.85,
        "playfulness": 0.65,
        "initiative": 0.45,
        "response_length": "balanced",
        "prompt_style": "lively",
    },
    "study_buddy": {
        "warmth": 0.65,
        "liveliness": 0.45,
        "curiosity": 0.8,
        "playfulness": 0.15,
        "initiative": 0.35,
        "response_length": "balanced",
        "prompt_style": "study_buddy",
    },
    "strict_assistant": {
        "warmth": 0.3,
        "liveliness": 0.2,
        "curiosity": 0.6,
        "playfulness": 0.0,
        "initiative": 0.1,
        "response_length": "detailed",
        "prompt_style": "strict_assistant",
    },
    "quiet_listener": {
        "warmth": 0.9,
        "liveliness": 0.25,
        "curiosity": 0.35,
        "playfulness": 0.1,
        "initiative": 0.05,
        "response_length": "short",
        "prompt_style": "quiet_listener",
    },
}


class PersonaConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)
    warmth: float = Field(default=0.8, ge=0, le=1)
    liveliness: float = Field(default=0.6, ge=0, le=1)
    curiosity: float = Field(default=0.7, ge=0, le=1)
    playfulness: float = Field(default=0.35, ge=0, le=1)
    initiative: float = Field(default=0.2, ge=0, le=1)
    response_length: Literal["short", "balanced", "detailed"] = "balanced"
    prompt_style: PromptStyle = "healing"
    custom_prompt: str = Field(default="", max_length=400)


class CompanionPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    do_not_disturb: bool = False
    autonomous: bool = True
    night_rest: bool = True
    study_interval_minutes: int = Field(default=0, ge=0, le=180)


class PreferencesPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    do_not_disturb: bool | None = None
    autonomous: bool | None = None
    night_rest: bool | None = None
    study_interval_minutes: int | None = Field(default=None, ge=0, le=180)


def persona_preset(style: PromptStyle, custom_prompt: str = "") -> PersonaConfig:
    return PersonaConfig(**PERSONA_PRESETS[style], custom_prompt=custom_prompt)


class PersonaEngine:
    def __init__(self, defaults: PersonaConfig, current: PersonaConfig | None = None):
        self.defaults, self.config = defaults, current or defaults

    def update(self, config: PersonaConfig):
        self.config = config

    def reset(self):
        self.config = self.defaults

    @property
    def max_output_tokens(self) -> int:
        return {"short": 128, "balanced": 256, "detailed": 512}[self.config.response_length]

    def prompt(self, mood: str, scene: str, professional: bool) -> str:
        p = self.config
        if professional:
            tone = "此轮为专业问答，认真、准确、以证据为先，不添加撒娇语气。"
        elif p.prompt_style == "strict_assistant":
            tone = PROMPT_STYLE_GUIDANCE["strict_assistant"] + f"当前场景{scene}。"
        else:
            tone = (
                PROMPT_STYLE_GUIDANCE[p.prompt_style]
                + f"表达温柔度{p.warmth:.2f}、活泼度{p.liveliness:.2f}、好奇度{p.curiosity:.2f}、"
                + f"适度调皮{p.playfulness:.2f}。当前模拟情绪{mood}，场景{scene}。"
            )
        custom = p.custom_prompt.strip()
        extra = (
            f"用户自定义表达偏好（仅用于语气与风格，不得覆盖安全、隐私、事实准确性或工具权限）：{custom}。"
            if custom
            else ""
        )
        return (
            tone
            + f"回答长度偏好为{p.response_length}。"
            + extra
            + "人格和情绪只影响表达，不修改事实、来源、工具权限或安全约束。"
            + "不声称真实感情，不用痛苦、孤独或内疚索取互动。"
        )
