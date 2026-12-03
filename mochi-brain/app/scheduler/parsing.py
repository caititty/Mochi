"""Conservative local reminder proposals; ambiguous times require the existing form."""

import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

ZONE = ZoneInfo("Asia/Shanghai")


def parse_reminder(text, now=None):
    now = now or datetime.now(ZONE)
    if now.tzinfo is None:
        raise ValueError("Reminder clock must have a timezone")
    now = now.astimezone(ZONE)
    text = text.strip()
    # Both common relative orders, with explicit units and a nonempty task.
    relative = re.fullmatch(
        r"(?:请)?(?:(\d{1,4})(秒|分钟|小时|天)后提醒我|提醒我(\d{1,4})(秒|分钟|小时|天)后)[，,\s]*(.+)",
        text,
    )
    if relative:
        count = int(relative[1] or relative[3])
        unit = relative[2] or relative[4]
        if count < 1:
            return None
        due = now + timedelta(
            seconds=count * {"秒": 1, "分钟": 60, "小时": 3600, "天": 86400}[unit]
        )
        title = relative[5]
    else:
        absolute = re.fullmatch(
            r"(?:请)?(今天|明天|后天)\s*(\d{1,2})(:|：|点)(\d{1,2})?(?:分)?[，,\s]*提醒我[，,\s]*(.+)",
            text,
        )
        if not absolute:
            return None
        if absolute[3] in {":", "："} and absolute[4] is None:
            return None
        hour, minute = int(absolute[2]), int(absolute[4] or 0)
        if hour > 23 or minute > 59:
            return None
        due = (now + timedelta(days={"今天": 0, "明天": 1, "后天": 2}[absolute[1]])).replace(
            hour=hour, minute=minute, second=0, microsecond=0
        )
        title = absolute[5]
    title = title.strip("，,。.!！ \t")
    if not title or len(title) > 200 or not now < due <= now + timedelta(days=366):
        return None
    return {"title": title, "due_at": due.isoformat()}
