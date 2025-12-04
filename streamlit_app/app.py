import streamlit as st
import pandas as pd
import numpy as np
import os
import sys
from pathlib import Path
from datetime import datetime
import re

# --------------------------------------------------
# STREAMLIT CONFIG
# --------------------------------------------------
st.set_page_config(
    page_title="F1 Race Predictor",
    page_icon="🏎️",
    layout="wide"
)

# --------------------------------------------------
# DRIVER NAME CLEANUP
# --------------------------------------------------
def clean_driver_name(name: str) -> str:
    if not isinstance(name, str):
        return name

    raw = name.strip()

    # Remove trailing 3-letter driver code (e.g., VER, LEC)
    raw = re.sub(r'[A-Z]{3}$', '', raw)

    # Insert space between camelCase boundaries (MaxVerstappen -> Max Verstappen)
    raw = re.sub(r'([a-z])([A-Z])', r'\1 \2', raw)

    return raw.strip()

# --------------------------------------------------
# THEME COLORS
# --------------------------------------------------
PRIMARY_ACCENT = "#e10600"
TEXT_LIGHT = "#f5f5f5"
TEXT_MUTED = "#c7c7c7"
BG_DARK = "#0d0d0f"
BG_PANEL = "#1a1a1d"
BORDER_COLOR = "#303036"

# --------------------------------------------------
# GLOBAL CUSTOM CSS
# --------------------------------------------------
st.markdown(f"""
<style>
    .stApp {{
        background-color: {BG_DARK};
        color: {TEXT_LIGHT};
        font-family: 'Inter', sans-serif;
    }}

    .stSidebar {{
        background-color: {BG_PANEL};
        border-right: 1px solid {BORDER_COLOR};
    }}

    .stButton button {{
        background-color: {PRIMARY_ACCENT};
        color: white;
        border-radius: 6px;
        padding: 0.6rem 1.1rem;
        border: none;
        font-weight: 600;
        transition: 0.2s ease;
    }}

    .stButton button:hover {{
        background-color: {PRIMARY_ACCENT}cc;
        transform: translateY(-2px);
    }}

    .podium-container {{
        display: flex;
        justify-content: center;
        align-items: flex-end;
        gap: 2rem;
        margin-top: 2rem;
        margin-bottom: 2rem;
    }}

    .podium-card {{
        background: {BG_PANEL};
        border: 2px solid {BORDER_COLOR};
        border-radius: 12px;
        padding: 1.2rem;
        width: 220px;
        text-align: center;
        box-shadow: 0px 4px 12px #00000044;
    }}

    .podium-gold {{ border-color: #FFD700; color: #FFD700; }}
    .podium-silver {{ border-color: #C0C0C0; color: #C0C0C0; }}
    .podium-bronze {{ border-color: #CD7F32; color: #CD7F32; }}

    .podium-pos {{
        font-size: 2rem;
        font-weight: 700;
    }}

    .podium-driver {{
        font-size: 1.3rem;
        margin-top: 0.4rem;
    }}

    .podium-dev {{
        font-size: 0.9rem;
        margin-top: 0.4rem;
        color: {TEXT_MUTED};
    }}
</style>
""", unsafe_allow_html=True)

# --------------------------------------------------
# CONFETTI
# --------------------------------------------------
st.markdown("""
<script>
function launchConfetti() {
    const duration = 2000;
    const end = Date.now() + duration;
    (function frame() {
        confetti({ particleCount: 5, angle: 60, spread: 75, origin: { y: 0.6 } });
        confetti({ particleCount: 5, angle: 120, spread: 75, origin: { y: 0.6 } });
        if (Date.now() < end) requestAnimationFrame(frame);
    }());
}
</script>

<canvas id="confetti-canvas"></canvas>
<script src="https://cdn.jsdelivr.net/npm/canvas-confetti@1.4.0/dist/confetti.browser.min.js"></script>
""", unsafe_allow_html=True)

# --------------------------------------------------
# PATHS
# --------------------------------------------------
ROOT = Path(__file__).resolve().parents[0]
PROJECT_ROOT = ROOT.parent
ARTIFACTS = PROJECT_ROOT / "artifacts"

# *** THE ONE TRUE GRID FILE — USA ONLY ***
GRID_FILE = PROJECT_ROOT / "qualifying_results_Vegas.csv"
TEMP_INPUT = PROJECT_ROOT / "streamlit_input.csv"


def _show_latest_debug_panel():
    """Sidebar panel showing the latest scrape_debug meta and CSV sample (if present)."""
    dbg_dir = ROOT / 'scrape_debug'
    try:
        if dbg_dir.exists():
            metas = sorted(dbg_dir.glob('meta_*.txt'))
            if metas:
                latest = metas[-1]
                with st.sidebar.expander('Latest Scrape Debug', expanded=False):
                    try:
                        text = latest.read_text()
                        st.code(text)
                    except Exception as e:
                        st.write(f'Failed to read debug meta: {e}')

                    # attempt to show a small sample of the debug CSV if it exists
                    df_name = latest.name.replace('meta_', 'df_').replace('.txt', '.csv')
                    df_path = dbg_dir / df_name
                    if df_path.exists():
                        try:
                            df_sample = pd.read_csv(df_path)
                            st.write('Sample of debug CSV (first 5 rows):')
                            st.dataframe(df_sample.head(5))
                        except Exception as e:
                            st.write(f'Failed to read debug CSV: {e}')
    except Exception:
        pass


# --------------------------------------------------
# SCRAPER
# --------------------------------------------------
def _get_scrape_fn():
    try:
        from .playwright_qual import scrape_grid as _sg
        return _sg
    except:
        try:
            from playwright_qual import scrape_grid as _sg
            return _sg
        except:
            return None

# --------------------------------------------------
# SIDEBAR NAV
# --------------------------------------------------
st.sidebar.title("🏁 F1 Predictor")
st.sidebar.markdown("## Race Weekend: 🇺🇸")

# Show latest debug info in sidebar (helps on deployed hosts)
_show_latest_debug_panel()

PAGES = {
    "Load Grid": "grid",
    "Race-Day Settings": "settings",
    "Run Prediction": "predict",
}

choice = st.sidebar.radio("Navigation", list(PAGES.keys()))

# --------------------------------------------------
# PAGE 1 — LOAD GRID
# --------------------------------------------------
if PAGES[choice] == "grid":
    st.markdown("# Load Qualifying Grid")

    headless = st.checkbox("Run scraper headless", value=True)

    col1, col2 = st.columns(2)

    with col1:
        if st.button("Scrape Latest Grid"):
            try:
                with st.spinner("Scraping grid..."):
                    scraper = _get_scrape_fn()
                    df = scraper(headless=headless) if scraper else None

                if df is not None:
                    # apply name cleanup
                    df["Driver"] = df["Driver"].apply(clean_driver_name)

                    # show scrape debug meta if available
                    dbg_dir = ROOT / 'scrape_debug'
                    try:
                        latest_meta = sorted(dbg_dir.glob('meta_*.txt'))[-1]
                        with open(latest_meta, 'r') as f:
                            meta_text = f.read()
                        st.info('Scrape debug (latest):')
                        st.code(meta_text)
                    except Exception:
                        pass

                    def _is_synthetic_df(d):
                        try:
                            names = d['Driver'].astype(str).head(5).tolist()
                            return all(re.match(r"^Driver\s+\d+$", n.strip()) for n in names)
                        except Exception:
                            return False

                    synthetic = _is_synthetic_df(df)

                    if synthetic:
                        if GRID_FILE.exists():
                            try:
                                existing = pd.read_csv(GRID_FILE)
                                if not _is_synthetic_df(existing):
                                    st.warning('Scraper returned a synthetic placeholder grid. Keeping existing local grid file.')
                                    st.info(f'Existing grid loaded from: {GRID_FILE}')
                                    st.dataframe(existing)
                                else:
                                    st.warning('Scraper returned a synthetic grid and no valid local grid exists. Showing synthetic result.')
                                    st.dataframe(df)
                            except Exception:
                                st.warning('Scraper returned a synthetic grid and existing grid could not be read.')
                                st.dataframe(df)
                        else:
                            st.warning('Scraper returned a synthetic placeholder grid and no local grid exists.')
                            st.dataframe(df)
                    else:
                        try:
                            df.to_csv(GRID_FILE, index=False)
                            st.success(f'Qualifying scraped successfully and saved to {GRID_FILE}.')
                        except Exception as e:
                            st.error(f'Qualifying scraped but failed to save CSV: {e}')
                        st.dataframe(df)

            except Exception as e:
                st.error(f"Scraper failed: {e}")

    with col2:
        if st.button("Clear Grid"):
            if GRID_FILE.exists():
                GRID_FILE.unlink()
                st.success("Grid deleted.")
            else:
                st.info("No grid found.")

    # Show existing grid
    if GRID_FILE.exists():
        grid_df = pd.read_csv(GRID_FILE)
        grid_df["Driver"] = grid_df["Driver"].apply(clean_driver_name)
        st.markdown("### Current Grid")
        st.dataframe(grid_df)

# --------------------------------------------------
# PAGE 2 — SETTINGS
# --------------------------------------------------
if PAGES[choice] == "settings":
    st.markdown("# Race-Day Settings")

    colA, colB, colC = st.columns(3)

    with colA:
        st.number_input("Air Temp (°C)", 10.0, 50.0, key="air_temp")
        st.number_input("Track Temp (°C)", 0.0, 60.0, key="track_temp")
        st.slider("Humidity (%)", 0, 100, key="humidity")
        st.number_input("Races Completed", 0, 25, key="races_prior")

    with colB:
        st.number_input("Air Pressure (hPa)", 950, 1100, key="pressure")
        st.number_input("Wind Speed (m/s)", 0.0, 15.0, key="wind_speed")
        st.slider("Wind Direction (°)", 0, 360, key="wind_direction")

    with colC:
        st.selectbox("Starting Tire", ["SOFT","MEDIUM","HARD","INTERMEDIATE","WET"], key="selected_tire")
        st.checkbox("Raining?", key="is_raining")

# --------------------------------------------------
# PAGE 3 — RUN PREDICTION
# --------------------------------------------------
if PAGES[choice] == "predict":
    st.markdown("# Run Prediction")

    if st.button("Run Prediction Engine"):
        try:
            scorer_path = ARTIFACTS / "score_model.py"
            out_csv = ARTIFACTS / "streamlit_scored_preds.csv"

            import importlib.util
            spec = importlib.util.spec_from_file_location("score_model", scorer_path)
            scorer = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(scorer)

            scorer.score(TEMP_INPUT, out_csv)

            scored = pd.read_csv(out_csv)
            preds = (
                scored["prediction"]
                if "prediction" in scored
                else scored.select_dtypes(include=[np.number]).iloc[:, -1]
            )

            # Load the grid
            grid_df = pd.read_csv(GRID_FILE)
            grid_df["Driver"] = grid_df["Driver"].apply(clean_driver_name)

            final = pd.DataFrame({
                "Driver": grid_df["Driver"],
                "PredictedDeviation": preds
            }).sort_values("PredictedDeviation").reset_index(drop=True)

            final["PredictedPosition"] = final.index + 1

            st.success("Prediction complete.")
            st.dataframe(final)

            # CONFETTI
            st.markdown("<script>launchConfetti()</script>", unsafe_allow_html=True)

        except Exception as e:
            st.error(f"Prediction failed: {e}")
