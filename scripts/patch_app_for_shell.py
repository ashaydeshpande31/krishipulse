"""One-line patch so app.py (the Price Forecast page) follows the shell's language selector.

Safe and idempotent: keeps standalone behaviour (own radio) when run directly with `streamlit run app.py`.
Prints a clear message and exits 1 if the expected line is not found (nothing is changed then).
"""
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app" / "app.py"
OLD = 'lang = st.sidebar.radio("Language / भाषा", list(TEXT))'
NEW = ('lang = (st.session_state["kp_lang"] if st.session_state.get("kp_lang") in TEXT\n'
       '        else st.sidebar.radio("Language / भाषा", list(TEXT)))')

src = APP.read_text(encoding="utf-8")
if NEW in src:
    print("app.py already patched.")
elif OLD in src:
    APP.write_text(src.replace(OLD, NEW), encoding="utf-8")
    print("app.py patched: language now follows the shell selector.")
else:
    print("Could not find the language radio line in app/app.py. Nothing changed.\n"
          "Replace the line that creates `lang` with:\n" + NEW)
    sys.exit(1)
