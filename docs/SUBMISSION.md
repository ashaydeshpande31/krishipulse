# Submission kit

Deadline: **3 Jan 2027, 11:59 PM IST**. Aim to submit on **2 Jan evening**.

## 1. Before you submit (tick each)
- [ ] Run `git log --oneline` and confirm the commit ids quoted in `docs/BOB_USAGE.md` (`de4257f`, `86a1fab`) are the right ones; fix them if not.
- [ ] `git push` done; repo is **public**; `LICENSE` (MIT) shows on GitHub.
- [ ] Databricks: Pull in the Git folder, **Deploy from `app`**, open the live link and click through all 11 pages in English and Marathi, on a phone too.
- [ ] Bob screenshots saved in `docs/screenshots/` (names in `docs/BOB_USAGE.md`); table filled with your real prompts; "Honest notes" written.
- [ ] Demo video (about 3 minutes, follow `docs/DEMO.md`) uploaded as **Unlisted** on YouTube, or a Drive link set to "anyone with the link".
- [ ] Try `python scripts/run_whatsapp.py --app` once on your laptop and send "cotton price" and "chart" from a second phone, so the video shows it working.

## 2. Form answers (edit to match what is true)

**Project name:** KrishiPulse

**Description (short):**
KrishiPulse helps Amravati-region farmers decide where and when to sell cotton, gram, soybean and tur. It shows mandi prices, a 7 or 14 day forecast with an uncertainty band, and a net-money comparison where unknown costs stay "unknown" instead of zero. It works in English and Marathi, and a WhatsApp assistant sends prices, charts and a PDF report. The bundled prices are synthetic and labelled on every page; forecasts are estimates, not guarantees.

**How did you use IBM Bob?**
IBM Bob built the WhatsApp foundation (webhook, message store, free-allowance guardian, sender, plan document and 95 mocked tests) and the first UI polish pass (design system, dashboard, guided tour, mobile and accessibility fixes). Other parts of the project were built with another AI assistant, and `docs/BOB_USAGE.md` lists exactly which is which, with screenshots.

**Which Databricks technology?**
Unity Catalog Delta tables, MLflow (one parent run and nested runs per crop and mandi), Foundation Model API for English and Marathi summaries (with a template fallback), SQL warehouse, and a Databricks App that serves the UI.

**Technologies:** Python, Streamlit, Databricks, MLflow, Delta Lake, pandas, FastAPI, Node.js (whatsapp-web.js), matplotlib.

**Demo URL:** your Databricks App link. **GitHub URL:** https://github.com/ashaydeshpande31/krishipulse

**Checkboxes:** tick "MIT licence" and "individual participation and originality" only if they are true for you. You must be able to explain every part of the code yourself.

## 3. Questions a judge may ask (short answers)
- **Is the data real?** No. It is synthetic and labelled on every page. The pipeline accepts an Agmarknet CSV export.
- **Does WhatsApp work on the hosted link?** No, a hosted app cannot hold a WhatsApp link, so it shows a simulation. The real assistant runs locally in 2 commands.
- **Is it official WhatsApp?** No. It uses an unofficial QR link on a spare number, tested with a mocked Meta API.
- **Does the forecast beat a simple guess?** Sometimes. At 7 days the chosen model beat the naive baseline in 11 of 24 cases and at 14 days in 1 of 24, so the app warns that longer forecasts are less certain.
- **What did Bob do?** See `docs/BOB_USAGE.md`. Do not claim more than it says.
