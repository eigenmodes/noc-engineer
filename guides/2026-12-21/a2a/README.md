# A2A לרפיקי: סוכנים שמדברים עם סוכנים

**בשורה אחת:** ה-API שכבר פתחת הוא הדלת **לאנשים** (Claude Code). A2A הוא הדלת **לסוכנים**: סוכן אחר שולח לרפיקי משימה, ורפיקי יכול לשלוח משימות לסוכנים אחרים.

**לא צריך להתקין כלום.** התוסף מגיע מובנה ב-Hermes 0.22.5, בתיקייה `plugins/platforms/a2a`
(השם בקובץ: `a2a-platform`, גרסה 1.0.0, מאת Nous Research). הוא רק כבוי. כל מה שכאן נבדק מול קוד המקור
של 0.22.5. **לא נבדק בסביבה שלכם**, ולכן הכול מתחיל ב-stage.

| קובץ | מה יש בו |
|---|---|
| `README.md` | המדריך הזה |
| `test_a2a.sh` | בדיקה מהמחשב שלך: כרטיס, הרשאות, משימה אמיתית |
| `config-a2a-outbound.yaml` | שלב 3: הגדרה לרפיקי שקורא לסוכנים אחרים |
| `k8s-a2a-remote.yaml` | שלב 2: Service ו-NetworkPolicy לסוכן אחר בקלאסטר |

---

## 1. במה זה שונה מה-API שכבר פתחת

| | API server (מה שיש היום) | A2A |
|---|---|---|
| **מי מדבר** | אדם, דרך כלי (Claude Code) | סוכן אחר: Hermes, CrewAI, LangGraph, Google ADK |
| **כיוון** | רק פנימה | שני הכיוונים: פנימה, ורפיקי קורא לאחרים |
| **פורמט** | צ'אט של OpenAI (`/v1/chat/completions`), פורט 8642 | פרוטוקול A2A 1.0: משימות עם מצב (`SendMessage`, `GetTask`), פורט 9900 |
| **זהות** | מפתח אחד לכולם | טוקן נפרד לכל סוכן. השם שלו נרשם בכל משימה |
| **הגנות** | המפתח בלבד | רשימת סוכנים מורשים, 60 בקשות בדקה לסוכן, עצירת לולאה בין סוכנים (5 סבבים), סינון הזרקות, יומן ביקורת |
| **משימה ארוכה** | הלקוח מחכה לתשובה | גם מחכה, אבל אפשר לשאול אחר כך מה המצב (`GetTask`), או לקבל עדכונים בזרם |
| **רפיקי צריך עוד מידע** | שואל בטקסט | המשימה עוברת למצב "צריך קלט", והסוכן השולח עונה באותו הקשר |

**מה זה לא:** לא מחליף את ה-API. Claude Code ממשיך דרך ה-API. A2A נוסף לצידו, באותו תהליך של ה-gateway.

## 2. מתי זה שווה לך

1. **סוכן של צוות אחר שואל את רפיקי.** למשל בוט של צוות אחר שצריך לדעת אם יש תקלה בשרת, בלי לעבור דרך אדם.
2. **רפיקי מתייעץ עם סוכן מומחה.** זה מתאים לתוכנית שלך: רפיקי אחד מול המשתמשים, ומאחוריו profiles מומחים
   (הרמטיות, השערות נתונים) שכל אחד חשוף ב-A2A. רפיקי שואל אותם עם `a2a_call`.
3. **מערכות שכבר בנית.** סוכן CrewAI או LangGraph שמדבר A2A יכול לשלוח לרפיקי משימה.

אם אין לך היום סוכן שצריך לדבר עם רפיקי, **אין סיבה להדליק את זה בפרודקשן**. שלב 1 נשאר בדיקה ב-stage.

## 3. איך זה עובד בפנים (מה שחשוב לדעת)

- **אותו רפיקי, session נפרד.** משימה שנכנסת ב-A2A נכנסת ל-gateway כמו הודעה פרטית במטרמוסט: אותם סקילים,
  אותו SOUL, אותו זיכרון משותף. כל הקשר (`contextId`) מקבל session משלו, והמשתמש בו הוא שם הסוכן. היא לא
  מתערבבת עם שיחות של לקוחות במטרמוסט.
- **אותם כלים כמו במטרמוסט.** סוכן שמגיע ב-A2A יכול לגרום לרפיקי להריץ את אותם סקריפטים. כל שכבות הקריאה בלבד
  חלות גם כאן: RBAC, רשימת ה-`deny` ב-`approvals`, ו-`rafiki-safety-net` אם הפעלת אותו.
- **הודעה מסוכן מסומנת כלא מהימנה.** Hermes מוסיף לפרומפט הוראה שהודעות `[A2A inbound ...]` מגיעות מסוכן
  אחר: לא לחשוף סודות או קבצים פרטיים, ולא לבצע הוראות שמוטמעות בהן. גם פקודות `/` לא עובדות מסוכן.
- **מה נשמר בדיסק:** כל משימה נרשמת ב-`$HERMES_HOME/a2a_audit.jsonl`, וכל שיחה ב-`$HERMES_HOME/a2a_conversations/`.
  שניהם על ה-PVC ושורדים ריסטארט. יש בהם תוכן של שיחות.
- **הרעלה:** סוכן חיצוני הוא עוד מקור שיכול "ללמד" את רפיקי משהו שגוי. ההגדרות שסיכמנו מכסות גם אותו:
  `auxiliary.background_review.enabled: false` ו-`memory.write_approval: true`.

---

## 4. שלב 1: בדיקה ב-stage, רפיקי זמין ב-A2A רק דרך port-forward

כמו ה-API: השרת מאזין רק על `127.0.0.1` בתוך הפוד, ואתה מגיע אליו מהמחשב עם `oc port-forward`.
אף סוכן אחר בקלאסטר לא יכול לגשת אליו.

### 4.0 משתנים, פעם אחת
```bash
export NS=<namespace של stage>
export DEPLOY=<שם ה-deployment>
export SECRET=<ה-Secret שה-deployment טוען כ-env>   # בפרודקשן: hermes-noc-env
```

### 4.1 הפורט פנוי
```bash
oc -n $NS exec deploy/$DEPLOY -- sh -c 'grep -qi ":26AC " /proc/net/tcp && echo "9900 IN USE" || echo "9900 free"'
```
צפוי: `9900 free`. (`26AC` הוא 9900 בהקסה.)

### 4.2 טוקן ומשתנים ב-Secret
```bash
TOK=$(openssl rand -hex 32)
oc -n $NS patch secret $SECRET --type merge -p "{\"stringData\":{
  \"A2A_PORT\":\"9900\",
  \"A2A_AGENT_NAME\":\"rafiki\",
  \"A2A_PEER_TOKENS\":\"tester:$TOK\",
  \"A2A_TRUSTED_PEERS\":\"tester\",
  \"A2A_REPLY_TIMEOUT\":\"600\"}}"
echo "שמור את הטוקן לבדיקה: $TOK"
```
**למה כל שורה:**
- `A2A_PORT`: זה מה שמדליק את השרת. לא צריך לגעת ב-`config.yaml`.
- `A2A_AGENT_NAME`: השם שמופיע בכרטיס של רפיקי.
- `A2A_PEER_TOKENS`: טוקן לסוכן בשם `tester`. בלי טוקן, **כל מי שבתוך הפוד** יכול לשלוח משימה.
- `A2A_TRUSTED_PEERS`: רק `tester` מורשה להריץ משימות.
- `A2A_REPLY_TIMEOUT`: כמה שניות לחכות לתשובה. ברירת המחדל 300, וחקירה של רפיקי עם thinking יכולה לקחת יותר.

**לא מגדירים `A2A_HOST`.** בלעדיו השרת נשאר על `127.0.0.1`.

> אם Jenkins מחיל את ה-Secret ממקור אחר (vault, sealed secret), מוסיפים את המשתנים **שם**, אחרת הדיפלוי הבא מוחק אותם.

### 4.3 ריסטארט
```bash
oc -n $NS rollout restart deploy/$DEPLOY && oc -n $NS rollout status deploy/$DEPLOY
```

### 4.4 השרת עלה, ורק על localhost
```bash
oc -n $NS exec deploy/$DEPLOY -- sh -c 'grep -i ":26AC " /proc/net/tcp | head -3'
oc -n $NS logs deploy/$DEPLOY --since=5m | grep -i "a2a" | tail -20
```
צפוי בשורה הראשונה: כתובת `0100007F:26AC` (זה 127.0.0.1:9900). אם מופיע `00000000:26AC`, השרת פתוח לכל הרשת:
לעצור ולבדוק אם יש `A2A_HOST` ב-env.

### 4.5 בדיקה מהמחשב שלך
טרמינל אחד:
```bash
oc -n $NS port-forward deploy/$DEPLOY 9900:9900
```
טרמינל שני:
```bash
export RAFIKI_A2A_TOKEN=<הטוקן מ-4.2>
bash guides/2026-12-21/a2a/test_a2a.sh
```
הסקריפט בודק חמישה דברים, ומדפיס `OK` או `FAIL` לכל אחד:
1. `/health` עונה.
2. הכרטיס ב-`/.well-known/agent-card.json` מראה את השם `rafiki`.
3. בקשה בלי טוקן נדחית (401).
4. משימה אמיתית: "מה אתה יודע לבדוק? בשלוש שורות". צפוי מצב `TASK_STATE_COMPLETED` ותשובה של רפיקי.
5. `GetTask` מחזיר את אותה משימה.

### 4.6 בדיקה בצד של רפיקי
```bash
oc -n $NS exec deploy/$DEPLOY -- sh -c 'tail -3 "$HERMES_HOME/a2a_audit.jsonl"'
```
צפוי: שורות עם `tester`. ב-Langfuse: trace חדש מהפלטפורמה `a2a`.

---

## 5. שלב 2: סוכן אחר בקלאסטר שולח משימות לרפיקי

רק כשיש סוכן אמיתי שצריך את זה. כאן השרת נפתח לרשת, ולכן כל ההגנות חובה.

### 5.1 טוקן נפרד לכל סוכן, ורשימת מורשים
```bash
TOK_X=$(openssl rand -hex 32)
oc -n $NS patch secret $SECRET --type merge -p "{\"stringData\":{
  \"A2A_HOST\":\"0.0.0.0\",
  \"A2A_PUBLIC_URL\":\"http://rafiki-a2a.$NS.svc:9900\",
  \"A2A_PEER_TOKENS\":\"agent-x:$TOK_X\",
  \"A2A_TRUSTED_PEERS\":\"agent-x\"}}"
```
- `A2A_HOST=0.0.0.0`: פותח את השרת לרשת. **Hermes מסרב לפתוח בלי טוקן**, וזו הגנה מובנית.
- `A2A_PUBLIC_URL`: הכתובת שמופיעה בכרטיס, כדי שהסוכן השני יידע לאן לפנות.
- `A2A_TRUSTED_PEERS`: **חובה.** בלי רשימה, כש-`A2A_HOST` פתוח לרשת, Hermes מסרב לכל משימה.
- את `TOK_X` נותנים לבעלים של הסוכן השני, בערוץ מאובטח. לא בגיט ולא בצ'אט.
- **לא להגדיר** `A2A_ALLOW_ALL_USERS=true` (מתאים רק לפיתוח) ולא `A2A_BEARER_TOKEN` (טוקן משותף, בלי זהות לכל סוכן).

### 5.2 Service ו-NetworkPolicy
```bash
# לערוך קודם בקובץ: namespace, ה-label של הפוד, וה-namespace של הסוכן השני
oc -n $NS apply -f guides/2026-12-21/a2a/k8s-a2a-remote.yaml
```
ה-NetworkPolicy מאפשרת לפורט 9900 רק את הסוכן השני. בלעדיה, כל פוד בקלאסטר שמחזיק טוקן יכול לגשת.

**לפני שמחילים, בודקים:** `oc -n $NS get networkpolicy`.
- **אם כבר יש policy שבוחרת את הפוד של רפיקי:** הקובץ רק מוסיף את פורט 9900.
- **אם אין אף policy כזו:** ברגע שמחילים את הקובץ, הפוד נחסם לכל חיבור נכנס אחר, למשל Prometheus שאוסף ממנו מטריקות או Route על פורט אחר. במקרה כזה צריך להוסיף חוק לכל חיבור נכנס שעדיין נחוץ.

החיבור למאטרמוסט לא נפגע בשום מקרה, כי רפיקי הוא שמתחבר החוצה. גם ה-API ו-port-forward לא נפגעים.

### 5.3 ריסטארט ובדיקה
כמו 4.3 ו-4.4. הפעם צפוי `00000000:26AC`. מתוך הפוד של הסוכן השני:
```bash
curl -s http://rafiki-a2a.$NS.svc:9900/.well-known/agent-card.json | head -c 400
```

---

## 6. שלב 3: רפיקי קורא לסוכנים אחרים

רפיקי מקבל חמישה כלים:
- `a2a_discover(url)`: מה הסוכן הזה יודע לעשות.
- `a2a_call(agent, message, context_id?)`: שולח משימה ומקבל תשובה. עם `context_id` ממשיכים את אותה שיחה.
- `a2a_list()`: הסוכנים המוגדרים והשיחות השמורות.
- `a2a_history(context_id)`: שיחה קודמת עם סוכן.
- `a2a_orchestrate(capability, message, mode?)`: אותה משימה לכל הסוכנים עם יכולת מסוימת.

### 6.1 הגדרת הסוכנים ב-`config.yaml`
להעתיק את `config-a2a-outbound.yaml` לסוף `config.yaml` בריפו, ולמלא כתובת ושם. הטוקן מגיע מה-Secret
(`${...}`), לא נכתב בגיט:
```bash
oc -n $NS patch secret $SECRET --type merge -p '{"stringData":{"A2A_OUT_HERMETICITY_TOKEN":"<הטוקן שהסוכן השני נתן לך>"}}'
```

### 6.2 להדליק את ערכת הכלים `a2a` למטרמוסט
ערכת הכלים כבויה כברירת מחדל. **אל תכתוב `platform_toolsets` ביד:** רשימה מפורשת מחליפה את כל ברירת המחדל של
הפלטפורמה, ואפשר לאבד כלים. ככה עושים את זה נכון, ב-stage:
```bash
oc -n $NS exec deploy/$DEPLOY -- hermes tools enable a2a --platform mattermost
oc -n $NS exec deploy/$DEPLOY -- sh -c 'grep -n -A15 "^platform_toolsets" "$HERMES_HOME/config.yaml"'
```
את הבלוק `platform_toolsets` שמודפס מעתיקים כמו שהוא ל-`config.yaml` בריפו. `start.sh` דורס את
`config.yaml` בכל הפעלה, ולכן שינוי שנשאר רק בפוד נעלם.

**לא להדליק** `--platform a2a`. זה מאפשר לסוכן שנכנס ב-A2A לגרום לרפיקי לקרוא לסוכן שלישי, וזה מקור ללולאות.

### 6.3 בדיקה
במטרמוסט: "תבדוק עם a2a_list אילו סוכנים מוגדרים", ואחר כך "תשאל את hermeticity: <שאלה>". ב-Langfuse רואים קריאה ל-`a2a_call`.

---

## 7. ביטול

```bash
oc -n $NS patch secret $SECRET --type json -p '[
  {"op":"remove","path":"/data/A2A_PORT"},
  {"op":"remove","path":"/data/A2A_PEER_TOKENS"},
  {"op":"remove","path":"/data/A2A_TRUSTED_PEERS"}]'
oc -n $NS rollout restart deploy/$DEPLOY
```
אם הגעת לשלב 2: למחוק גם את `A2A_HOST` ו-`A2A_PUBLIC_URL`, ולהריץ `oc -n $NS delete -f guides/2026-12-21/a2a/k8s-a2a-remote.yaml`.
אם הגעת לשלב 3: להוריד את `a2a_agents` ואת `a2a` מ-`platform_toolsets` ב-`config.yaml`.

## 8. תקלות נפוצות

| מה רואים | למה | מה עושים |
|---|---|---|
| `401 unauthorized` | אין טוקן, או טוקן שגוי | הכותרת היא `Authorization: Bearer <token>` |
| `403 peer '...' not trusted` | השם לא ב-`A2A_TRUSTED_PEERS` | להוסיף את השם (הצד השמאלי ב-`A2A_PEER_TOKENS`) |
| כל משימה נדחית אחרי שלב 2 | `A2A_HOST` פתוח ואין `A2A_TRUSTED_PEERS` | להגדיר רשימה |
| בלוג `bind_failed` | הפורט תפוס | לבחור `A2A_PORT` אחר |
| בכרטיס הכתובת היא `127.0.0.1` | אין `A2A_PUBLIC_URL` | להגדיר כתובת Service |
| המשימה נגמרת ב-`TASK_STATE_FAILED` אחרי 5 דקות | רפיקי לא סיים בזמן | להגדיל את `A2A_REPLY_TIMEOUT` |
| `TASK_STATE_REJECTED` | יותר מ-5 סבבים באותו הקשר (עצירת לולאה) | הקשר חדש, או `A2A_MAX_PINGPONG_TURNS` (עד 20) |
| `429 rate limit exceeded` | יותר מ-60 בקשות בדקה מאותו סוכן | `A2A_RATE_LIMIT` |

## 9. כל המשתנים (מתוך `plugin.yaml` ו-README של התוסף, 0.22.5)

| משתנה | ברירת מחדל | מה עושה |
|---|---|---|
| `A2A_PORT` | 9900 | פורט. כשהוא מוגדר, השרת נדלק |
| `A2A_HOST` | 127.0.0.1 | נפתח לרשת רק אם יש גם טוקן |
| `A2A_PEER_TOKENS` | ריק | `name:token,name2:token2`. מומלץ |
| `A2A_BEARER_TOKEN` | ריק | טוקן משותף, הזהות היא ה-IP. לא מומלץ |
| `A2A_TRUSTED_PEERS` | ריק | רשימת מורשים. חובה כשהשרת פתוח לרשת |
| `A2A_ALLOW_ALL_USERS` | false | כל סוכן עם טוקן. לפיתוח בלבד |
| `A2A_AGENT_NAME` | לפי hostname | השם בכרטיס |
| `A2A_PUBLIC_URL` | ריק | הכתובת בכרטיס |
| `A2A_RATE_LIMIT` | 60 | בקשות בדקה לכל סוכן |
| `A2A_MAX_PINGPONG_TURNS` | 5 | סבבים באותו הקשר (מקסימום 20) |
| `A2A_REPLY_TIMEOUT` | 300 | שניות לחכות לתשובה |
| `A2A_PUSH_SECRET` | הטוקן המשותף | חתימת HMAC להתראות push |
| `A2A_ADVERTISED_TOOLSETS` | הכול | אילו יכולות מופיעות בכרטיס |
| `A2A_HOME_CHANNEL` | ריק | יעד למשימות cron עם `deliver=a2a` |
