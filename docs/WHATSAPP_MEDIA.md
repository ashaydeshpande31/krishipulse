# Photos, PDFs and smarter answers on WhatsApp (optional)

KrishiPulse on WhatsApp can also:

- **read a photo** a farmer sends (a leaf, a pest, a mandi rate board, a receipt)
- **read a PDF** (a rate list, a notice, a scheme document)
- **answer general farming questions** that the price rules do not cover, for example "when should I sow groundnut"

This needs one optional key: a Google Gemini API key. Without it everything else works as before and a photo or PDF gets an honest "not switched on yet" reply.

## Switch it on (QR bridge mode, local laptop)

In the window that runs the API, add two lines before `python -m uvicorn ...`:

```powershell
$env:GEMINI_API_KEY="your key from Google AI Studio"
$env:GEMINI_MODEL="gemini-flash-latest"   # optional; change it if Google renames the model
```

Check it: open `http://127.0.0.1:8010/health`. It shows `"media_reading": true`.

Never put the key in a file that goes to GitHub. The code only reads it from the environment, and the secrets scan checks for it.

## What it will and will not do

| Farmer sends | Reply |
|---|---|
| Photo of a crop or leaf | What is visible, 2 to 3 possible causes, "this is not a diagnosis", see the Krishi officer or KVK. No pesticide doses. |
| Photo of a rate board or receipt | Reads out crop, market, price and unit as written. Does not say if it is a good price and does not forecast. |
| PDF | The 3 to 5 most useful points. |
| Anything else (video, voice, Word file) | Asks for a JPG, PNG, WEBP or PDF, or a typed question. |
| Photo or file over 6 MB | Asks for a smaller one. |
| A general farming question | A short answer labelled "general guidance from an AI helper, not from mandi data". |
| A price, forecast or "sell or wait" question | Always answered from KrishiPulse data, never by the AI model. |

## Privacy and honesty

- The file is held in memory for one reply and is **never written to the database or to disk**. Only the caption is saved, like any message.
- The phone number is not sent to the model. The file, the caption and the question are.
- While this is on, photos and PDFs go to Google's Gemini API. Read Google's terms for your key type; free-tier content may be used by Google to improve its products. Tell farmers in a demo.
- Text inside a photo or PDF is treated as data. The prompt tells the model not to follow instructions written in it.
- AI answers can be wrong. The reply says it is an AI helper and keeps crop-health answers to "possible causes".
- Files sent before you approve a number are not downloaded. After approving, ask the farmer to send it again.
- A file that arrives when the free allowance or daily cap is reached is not re-read later (only the caption is queued).

## Tests

`tests/whatsapp/test_wa_media.py` (mocked model, no key, no network) and one bridge test for the download step (`npm test` in `whatsapp-bridge/`).
