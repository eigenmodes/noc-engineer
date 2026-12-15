# Rafiki: מצגת לקוחות (גרסת פרימיום)

גרסה משופרת של `../../2026-12-09/customer-deck`, באותו עיצוב כמו `../exec-deck-premium`: רקע כהה עם הדגשות בכתום, Frank Ruhl Libre לכותרות ו-Heebo לטקסט, ובדיקה לפי כללי [Impeccable](https://github.com/pbakaus/impeccable). המצגת המקורית נשארה כמו שהיא.

**המצגת עצמה:** https://claude.ai/artifact/MtbdapirCTKQnGKPAetj9N
משם אפשר להציג (Present), לערוך ולהוריד כ-PDF או PPTX.

## השקפים
1. פתיחה
2. מה זה נותן לכם: שאלה אחת, תשובה עם ראיות, בכל שעה
3. סוכן שלומד אותנו עם הזמן
4. מפת הארכיטקטורה המלאה
5. סוכן אחד, ארבעה כובעים
6. לפני ואחרי (איור)
7. מה זה נותן לכם: בלי Rafiki מול עם Rafiki
8. כמעט שנה בדרך
9. מ-CrewAI ל-Rafiki
10. אפשר לסמוך עליו: שישה עקרונות
11. איך פונים
12. מה הלאה
13. שאלות

## מה שונה ממצגת ההנהלה
- הניסוח פונה ללקוחות ("לכם", "שואלים בעצמכם").
- מפת הארכיטקטורה המלאה במקום התרשים המפושט.
- שקף העקרונות במקום שקף האבטחה.
- שקף צילומי המסך מהשטח לא נכלל, כי עדיין אין צילומים. כשיהיו, אפשר להוסיף אותו.

## קבצים
`project/` הוא המקור: `deck.json`, `deck.css`, ו-`slides/` (קובץ לכל שקף).
התמונות (לוגו, איור ומפה) נלקחו מ-`../../2026-12-09/customer-deck/source/assets/` והועלו למצגת.

## עדכון 15/12: Claude Code
נוספה אפשרות הפנייה דרך Claude Code (לצוות בלבד) בשקף 11, ובמפת הארכיטקטורה בשקף 4.

## Canva version

The `canva/` folder holds the Canva version of the deck (13 slides, with the Rafiki logo and branding):

- `canva/customer-deck.pdf` – PDF exported from Canva.
- `canva/customer-deck.pptx` – PowerPoint exported from Canva (editable text).
- `canva/customer-deck.html` – offline HTML viewer for the same slides. Use the arrow keys or click to move between slides, press `f` for full screen, and use the browser's print dialog to print.
- `canva/slides/` – the slide images the HTML viewer loads (1920x1080 PNG).

**15/12:** the Canva design itself was updated with the Claude Code entry point (slide 11). The map image on Canva slide 4 still shows the old map; replace it in Canva with `../../2026-12-09/customer-deck/source/assets/arch-map-he.png`. The PDF, PPTX, HTML and PNG files in this folder are from before that change. To refresh them, export the design again from Canva.
