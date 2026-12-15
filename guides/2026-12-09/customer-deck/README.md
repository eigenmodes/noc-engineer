# Rafiki: מצגת לקוחות (HTML)

`rafiki-customers.html` – קובץ אחד שעובד offline. חיצים ← → למעבר, P להדפסה ל-PDF.

## צילומי מסך מהשטח (שקף 11)
שמים את הקבצים בתיקייה `screenshots/` ליד ה-HTML, בשמות האלה, והם מופיעים בלי לבנות מחדש:

| שם קובץ | מה בצילום |
|---|---|
| `1-customer-service.png` | שאלה ב-Mattermost ותשובת Rafiki |
| `2-anomaly-monitoring.png` | התראת אנומליה בערוץ הצוות |
| `3-daily-report.png` | סיכום הבוקר של 09:00 |
| `4-incident-handling.png` | משימת Jira עם ממצאי החקירה |

כשמעבירים את המצגת למישהו, שולחים את ה-HTML יחד עם התיקייה `screenshots/`.

## בנייה מחדש
`python3 source/build.py` (שקפים 1–3 נלקחים מ-`source/arch/`, העותק של מצגת הארכיטקטורה).

## עדכון 15/12: Claude Code
נוספה אפשרות הפנייה דרך Claude Code (לצוות בלבד) בשקף 9 ובמפת הארכיטקטורה בשקף 3.
