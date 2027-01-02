# WhatsApp: price charts, PDF report and full summary

A farmer can ask KrishiPulse for more than a text answer.

| The farmer writes | KrishiPulse sends |
|---|---|
| `cotton price chart akola` (also: graph, diagram, picture, photo, image, or ग्राफ / चार्ट / चित्र) | A PNG picture of the last 30 days of modal price for that mandi, with the 7-day estimate and its range when there is enough history. With no mandi named: one line per mandi. A short caption says the latest price and the data source. |
| `cotton pdf akola` (also: पीडीएफ) | A one-page PDF: key numbers, a 60-day chart of every mandi, a table of today's prices and a short "About KrishiPulse" note. |
| `full report cotton akola` (also: all information, everything, सर्व माहिती, अहवाल) | One text message: today's price, min-max, 7-day estimate, best mandi, every mandi, and the data warning. |

## Honesty rules (same as every other reply)
- Every number comes from the KrishiPulse data bundle. No model draws or writes prices.
- Synthetic demo data is stamped **on the picture and on the PDF** ("SYNTHETIC DEMO DATA - not real mandi prices"), so a forwarded file cannot pass as real prices.
- The 7-day figure is labelled an estimate. If there is not enough history it is left out, not guessed.
- The picture and PDF are drawn in English (font support). The caption is in the farmer's language, and says the PDF is in English.
- Files are drawn in memory for one reply and are **never stored**. Only the caption text is saved.

## How it travels
`IntelligenceService` returns a `Reply` (a normal string that also carries files) -> `Processor._send` -> `BridgeClient.send_file` -> `POST /send` on the bridge with `media: {mime, data (base64), filename}` -> WhatsApp Web sends it as a photo, or as a document for a PDF.
- A short reply goes out as the file with the text as its caption. A long one goes out as text first, then the file.
- If the file cannot be sent, the plain text is sent anyway. If the drawing itself fails, the farmer gets the numbers and a note.
- The bridge only accepts PNG, JPEG or PDF, base64, up to 3 MB, and cleans the file name.

## Limits
- Bridge (QR) mode only. In official Cloud API mode and in the Databricks demo the text is sent without the file.
- Needs `matplotlib` in the API's Python (`pip install -r requirements-api.txt`). The Databricks app does not need it.
- Tried with the bridge mocked and with real drawings in tests. Not yet tried on a real WhatsApp number.
