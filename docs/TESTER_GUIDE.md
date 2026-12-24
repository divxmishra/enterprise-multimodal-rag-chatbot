# Tester guide

Live app: https://enterprise-rag-chatbot-uvol.onrender.com (the first visit after 15 idle minutes takes about a minute).

**Use sample data only.** Answers come from Google Gemini's free tier, which may use inputs to improve Google's products.

## Option A: just look around (no account)
Click **Explore the demo**. It is read-only and already holds five fictional policies. Try:
- "How many days of paid annual leave do employees get?"
- "What is the hotel limit in metro cities?"
- "Which office has no cafeteria?"
- "What is the CEO's salary?" (the documents don't say, so the assistant should say so)

## Option B: your own organization (upload test)
1. Click **Sign in or create account**, then **Create account**. This creates a new, empty organization in which you are the admin.
2. Open **Documents** and use **Download a sample PDF** (or `/static/samples/Nimbus_Employee_Handbook.pdf`).
3. Upload it. The status goes from *queued* to *ready* in a few seconds to a minute.
4. Open **AI Chat** and ask:

| Question | Expected answer | Source |
|---|---|---|
| When is salary credited? | On the 28th of every month (previous working day if the 28th is a holiday) | page 2 |
| How much is the annual bonus and when is it paid? | Up to 15% of base salary, paid in June | page 2 |
| What is the learning budget? | 40000 rupees per employee per year | page 2 |
| What is the notice period after confirmation? | 60 days (15 days during the 6-month probation) | page 1 |
| Which days can I work from home? | Mondays and Fridays | page 1 |
| How many annual leave days can be carried over? | Up to 5 | page 3 |
| Where is the office? | 4th floor, Orbit Tower, Hyderabad | page 3 |
| What is the dress code? | Not in the handbook, so the assistant should say it cannot find it | none |

Click a citation chip ([S1]) or a source to open the document preview.

Other things to try: upload a photo of a printed page or a whiteboard (OCR), a short voice note as MP3/M4A/WAV (transcription), a DOCX or a CSV. Each file can be up to 25 MB; images and audio up to 18 MB.
