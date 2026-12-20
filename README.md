# Bulk WhatsApp Messenger

Upload a list of phone numbers, write one message, and send it to everyone. No saving numbers one by one.

## The problem i faced

My senior gave me a big list of mobile numbers and said "send this message to all of them on WhatsApp".
The normal way is to save every number in the phone first, then send the message one by one. For hundreds of students this takes hours and its very boring.

## My solution

I built a small web app that runs on my own computer.

1. Upload a file with the numbers (CSV, Excel, PDF, or even a photo / screenshot of the list).
2. Check the numbers. The app cleans them, removes duplicates and shows the wrong ones.
3. Write the message. You can use `{name}` to personalise it and attach an image or PDF.
4. Send. Messages go out slowly, one by one, and you can watch it live.

## Features

- Reads CSV, Excel, PDF and photos (OCR), with a table to fix any mistake before sending
- Or just type the numbers yourself
- Removes duplicates and invalid numbers
- Personal messages with `{name}`
- Sends slowly, with a daily limit and a warm-up, so the number is less likely to get restricted
- Pause, resume and retry failed messages
- Anyone who replies STOP is never messaged again
- Live progress and Excel / CSV reports
- Privacy page: blur names and numbers, auto-lock, delete all data
- Everything stays on your computer. No tracking, no cloud

## Safety (please read)

This tool uses the unofficial WhatsApp Web method (you scan a QR code). WhatsApp does not allow automation, so your number **can get restricted**.

- Use a spare number, not your main one
- Message only people who agreed to hear from you
- Keep the daily limit low (default is 30)

For a big public service use the official WhatsApp Business Cloud API instead. This app supports that too (`PROVIDER=cloud`).

## How to download and run

You need [Node.js](https://nodejs.org) (version 22.5 or newer) and Google Chrome.

```bash
git clone https://github.com/ashaydeshpande31/bulk-whatsapp-messenger.git
cd bulk-whatsapp-messenger
npm install
copy .env.example .env
npm start
```

Then:

1. Open `.env` and set a long `API_KEY` (any password, 16+ letters). Set `PUPPETEER_EXECUTABLE_PATH` to your Chrome if needed.
2. Open http://localhost:4000 and enter the API key.
3. Go to **Connection** and scan the QR code with WhatsApp (Linked devices).
4. Click **New campaign** and send.

To try it without sending anything, set `PROVIDER=mock` in `.env` (demo mode).

## Tech

Node.js, Express, SQLite, whatsapp-web.js, Tesseract OCR, plain JavaScript dashboard (no build step).

Run the tests with `npm test`.
