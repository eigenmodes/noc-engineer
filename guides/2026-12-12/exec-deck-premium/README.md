# Rafiki: מצגת הנהלה (גרסת פרימיום)

13 שקפים בעברית, ימין לשמאל, בעיצוב כהה עם הדגשות בכתום (בהשראת הלוגו). התוכן הוא של `../../2026-12-09/exec-deck`, בעיצוב חדש.

**המצגת עצמה:** https://claude.ai/artifact/HZWMJCmZLfDFeqEjbTApN7
משם אפשר להציג (Present), לערוך ולהוריד כ-PDF או PPTX.

## השקפים
1. פתיחה
2. השורה התחתונה: 24/7 · ארבעה תפקידים · אפס שינויים בפרודקשן
3. סוכן שלומד אותנו עם הזמן
4. איך זה עובד: פניות ← Rafiki ← מקורות מידע
5. סוכן אחד, ארבעה כובעים
6. לפני ואחרי (איור)
7. מה זה נותן: בלי Rafiki מול עם Rafiki
8. כמעט שנה בדרך
9. מ-CrewAI ל-Rafiki
10. אבטחה ובקרה
11. איך פונים
12. מה הלאה
13. שאלות

## קבצים
`project/` הוא המקור של המצגת: `deck.json` (סדר השקפים והגופנים), `deck.css` (העיצוב המשותף) ו-`slides/` (שקף לכל קובץ).
התמונות (הלוגו והאיור) נלקחו מ-`../../2026-12-09/customer-deck/source/assets/` והועלו למצגת.
הגופנים: Frank Ruhl Libre לכותרות, Heebo לטקסט.

## מעבר עיצוב לפי Impeccable
העיצוב עבר בדיקה לפי כללי ה-craft floor של [Impeccable](https://github.com/pbakaus/impeccable) (Apache 2.0):
- הוסרו התוויות הקטנות מעל הכותרות. שם החלק עבר לשורה התחתונה של השקף.
- שקף "השורה התחתונה": משפט אחד ושלוש שורות, במקום אריחי מספרים גדולים.
- ארבעת הכובעים ושמונה בקרות האבטחה: רשימות עם קווים דקים, במקום גריד של כרטיסים עם אייקונים.
- הוסר המספור 01/02/03 בשקפים שאין בהם רצף.
- הוסרה ההילה הכתומה סביב הלוגו. במקומה צל רגיל.
- תנועה רק במקום אחד בכל שקף, במקום אנימציית כניסה על כל אלמנט.
- חיצים מצוירים במקום תווי ←.

## עדכון 15/12: Claude Code
נוספה אפשרות הפנייה דרך Claude Code (לצוות בלבד) בשקפים 4, 11 ו-13.

## Canva version

The `canva/` folder holds the Canva version of the deck (13 slides, with the Rafiki logo and branding):

- `canva/exec-deck.pdf` – PDF exported from Canva.
- `canva/exec-deck.pptx` – PowerPoint exported from Canva (editable text).
- `canva/exec-deck.html` – offline HTML viewer for the same slides. Use the arrow keys or click to move between slides, press `f` for full screen, and use the browser's print dialog to print.
- `canva/slides/` – the slide images the HTML viewer loads (1920x1080 PNG).

**15/12:** the Canva design itself was updated with the Claude Code entry point (slides 4, 11 and 13). The PDF, PPTX, HTML and PNG files in this folder are from before that change. To refresh them, export the design again from Canva.
