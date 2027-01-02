# WhatsApp demo: what to run and what to ask (for screenshots and the video)

## 1. Start it
Close old PowerShell windows first (ports 8010, 3001 and 8501 must be free), then:

```powershell
cd C:\Users\Ashay\Desktop\krishipulse
python scripts/run_whatsapp.py --app
```

For photo, PDF and general-farming answers, set the key first **in the same window** (never save it in a file):

```powershell
$env:GEMINI_API_KEY="your key from Google AI Studio"
python scripts/run_whatsapp.py --app
```

1. Open http://127.0.0.1:3001 and scan the QR (WhatsApp > Linked devices) with a **spare** number.
2. Approve your own number on that page.
3. From **another phone**, send the messages below to the linked number. Take a screenshot of each reply.

## 2. Messages to send, in this order

| # | Send | You should see | Good screenshot? |
|---|---|---|---|
| 1 | `hi` | Welcome and menu | yes |
| 2 | `cotton price akola` | Price, 7-day estimate, suggestion | yes |
| 3 | `best mandi for soybean` | Mandi ranking | |
| 4 | `sell today or wait cotton akola` | Sell now vs wait with a range | yes |
| 5 | `cotton price chart akola` | Chart image | **yes, main one** |
| 6 | `cotton pdf` | PDF file | **yes, main one** |
| 7 | `full report cotton akola` | Full text report | |
| 8 | `price akola` then, when it asks "Which crop?", `cotton` | Finishes the question from what you said before | yes (shows memory) |
| 9 | `कापूस अकोला भाव` | Marathi reply | **yes** |
| 10 | `कापूस अकोला भाव चार्ट` | Marathi chart reply | |
| 11 | `cotton pryce akolaa` (typo on purpose) | Still understood | yes |
| 12 | `alerts` then `summary` | Alert and summary settings | |
| 13 | A photo of a mandi rate board or a leaf (needs the Gemini key) | Reads the board / describes the leaf with a "not a diagnosis" note | **yes** |
| 14 | A PDF rate list (needs the Gemini key) | 3 to 5 key points | |
| 15 | `when should I sow groundnut` (needs the Gemini key) | Short answer labelled "general guidance from an AI helper" | yes |

## 3. Also capture
- The bridge page at http://127.0.0.1:3001 showing "connected" and the phone-style chat.
- The KrishiPulse **WhatsApp Assistant** page at http://localhost:8501 (Run a simulated day).
- Stop everything with Ctrl+C when done.

## 4. Safety reminders
- Use a spare number: WhatsApp Web automation is against WhatsApp's terms and the number can be banned.
- Only message people who wrote to the number first.
- Never commit `.wwebjs_auth`, `node_modules` or any key. They are git-ignored.
- Say in the video that the prices are synthetic and the WhatsApp link is unofficial.
