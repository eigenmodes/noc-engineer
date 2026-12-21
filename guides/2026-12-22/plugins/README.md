# פלאגינים לרפיקי: איך מוסיפים ואיך כותבים (22/12)

נבדק מול הקוד של Hermes v0.22.5 (`hermes_cli/subcommands/plugins.py`, `hermes_cli/plugins.py`, `hermes_cli/plugins_manifest.py`).

| תיקייה | מה יש בה |
|---|---|
| `rafiki/` | חמשת הפלאגינים שלנו וה-README שלהם (מה כל אחד עושה, משתנים, סדר הפעלה) |
| `external/` | ריקה בגיט. ה-build מעתיק לכאן פלאגינים מהריפו הפנימי בעבודה |

## איך פלאגין מגיע לפוד

1. **build:** `rafiki/` ו-`external/` נכנסים לאימג' ל-`/opt/noc-engineer/plugins` (`deploy/Dockerfile`).
2. **הפעלה:** `start.sh` מעתיק ל-`$HERMES_HOME/plugins` ומפעיל **רק** את השמות שב-`RAFIKI_PLUGINS` (`deploy/k8s.yaml`).
3. **כיבוי:** מוחקים את השם מהרשימה ומאתחלים. `start.sh` מכבה ומוחק רק מה שהוא עצמו העתיק (רשימה ב-`plugins/.from-image`). Langfuse ופלאגינים שהותקנו ידנית לא נוגעים בהם.

---

## 1. פלאגין מהריפו הפנימי בעבודה

**חוק:** קוד מהריפו הפנימי לא נכנס לגיט הזה, כי הריפו הזה ציבורי. `external/.gitignore` מתעלם מכל מה שמועתק לשם.

### הדרך המומלצת: בבילד

שלב ב-CI, לפני `docker build`:

```bash
PLUGINS_REPO=https://git.internal/<group>/hermes-plugins.git
PLUGINS_SHA=<commit מלא, 40 תווים>        # גרסה נעולה. משנים רק בכוונה
git clone --filter=blob:none --no-checkout "$PLUGINS_REPO" /tmp/hp
git -C /tmp/hp checkout "$PLUGINS_SHA"
cp -r /tmp/hp/<plugin-a> guides/2026-12-22/plugins/external/
docker build -f deploy/Dockerfile --build-arg HERMES_IMAGE=... -t ... .
```

ואז ב-`deploy/k8s.yaml`:

```yaml
- {name: RAFIKI_PLUGINS, value: "rafiki-quality <plugin-a>"}
```

**למה בבילד:**
- הפוד לא צריך גישה לגיט ולא טוקן.
- כל גרסה נעולה לתג של אימג'.
- רולבק הוא תג קודם.

**שלושה דברים לבדוק:**
- **שם:** שם התיקייה זהה ל-`name` ב-`plugin.yaml`, ולא מתנגש עם `rafiki-*` או `langfuse`.
- **תלויות:** אם ב-`plugin.yaml` יש `python_dependencies`, Hermes לא מתקין אותן לבד. מוסיפים אותן לשורת ה-pip ב-`deploy/Dockerfile`, כמו Langfuse.
- **קוד:** קוראים את הקוד לפני שמפעילים. פלאגין רץ בתוך הסוכן עם כל ההרשאות שלו.

### חלופה: התקנה ישירה, לניסיון ב-stage

```bash
hermes plugins install "https://git.internal/<group>/hermes-plugins.git#<plugin-a>" \
  --ref <commit מלא> --yes-deps --enable
```

- `#<plugin-a>` מציין תת-תיקייה בתוך הריפו. אפשר גם בפורמט `git@...` או `ssh://`.
- **טוקן:** לא כותבים טוקן בתוך ה-URL. משתמשים במפתח SSH או ב-credential helper מ-Secret.
- **ניהול:** `start.sh` לא מנהל פלאגין שהותקן כך. הוא נשאר עד `hermes plugins remove <name>`. עדכון: `hermes plugins update <name>`.

### פלאגין רשמי מהקטלוג (כמו Langfuse)

`hermes plugins install <name>` צריך אינטרנט. ברשת סגורה מתקינים ממראה פנימית של `hermes-official-plugins`: `<mirror>.git#<name>`. ככה עובד `LANGFUSE_PLUGIN_SOURCE` ב-`start.sh`.

---

## 2. איך כותבים פלאגין

תיקייה אחת עם שני קבצים:

```
<name>/
├── plugin.yaml
└── __init__.py
```

**`plugin.yaml`**

```yaml
name: team-example            # זהה לשם התיקייה
version: "1.0.0"
description: משפט אחד: מה הוא עושה ולמה
provides_hooks:
  - post_tool_call
# requires_env: [SOME_KEY]    # רק אם חייב
```

**`__init__.py`**

```python
import logging
import os

log = logging.getLogger("team-example")
LIMIT = int(os.environ.get("TEAM_EXAMPLE_LIMIT", "10"))   # הגדרות מ-env, עם ברירת מחדל


def register(ctx):
    def after_tool(tool_name=None, result=None, **kw):   # Hermes קורא עם keyword args
        try:
            ...                                           # העבודה עצמה
        except Exception:
            log.exception("team-example failed")         # לעולם לא שוברים תור
        return None

    ctx.register_hook("post_tool_call", after_tool)
```

**מה פלאגין יכול לרשום:**
- **hook:** `ctx.register_hook`.
- **כלי:** `ctx.register_tool`.
- **פקודת `/`:** `ctx.register_command`.
- **סקיל:** `ctx.register_skill`.

**ה-hooks שאנחנו משתמשים בהם** (כולם קיימים ב-v0.22.5; הרשימה המלאה ב-`VALID_HOOKS`):

| hook | מתי | לְמה |
|---|---|---|
| `pre_tool_call` | לפני כלי | חסימה, רק מסיבת בטיחות: מחזירים `{"action": "block", "message": ...}` |
| `post_tool_call` | אחרי כלי | מדידה ולוג |
| `transform_tool_result` | לפני שהמודל רואה את הפלט | להוסיף או לקצר משהו בפלט |
| `pre_llm_call` | לפני קריאה למודל | שורת הקשר: מחזירים `{"context": "..."}` |
| `on_session_end` | סוף שיחה | סיכום |

**הכללים שלנו:**
1. **מכוונים, לא כובלים.** חוסמים רק כשיש סיבת בטיחות.
2. **לא שוברים תור.** הכול בתוך `try`/`except`, ומחזירים `None`.
3. **הגדרות מ-env עם ברירת מחדל.** סודות רק מ-Secret.
4. **נתונים נכתבים ל-`$HERMES_HOME/<name>/`.** אף פעם לא נתוני לקוח בגיט.
5. **מהיר.** hook רץ בכל קריאה, אז בלי קריאות רשת בלי timeout.
6. **פלאגין אחד, מטרה אחת.**
7. **בדיקה.** מוסיפים בדיקה עם `ctx` מזויף, כמו ב-`tests/test_plugins.py`.

**איפה שמים פלאגין חדש:**
- **כללי, בלי שמות שרתים או סודות:** `rafiki/<name>/` כאן.
- **ספציפי לעבודה:** בריפו הפנימי. הוא נכנס דרך `external/`.

---

## 3. לפני שמפעילים בפרודקשן

1. `python3 -m pytest tests/test_plugins.py`.
2. `hermes plugins validate <path>` באימג' של Hermes, לא בפוד של פרודקשן.
3. stage קודם. אחר כך פרודקשן, פלאגין אחד בכל פעם.
4. ב-`agent.log` אין אזהרות על הפלאגין.
5. **רולבק:** מוחקים את השם מ-`RAFIKI_PLUGINS` ומאתחלים.
