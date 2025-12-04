Streamlit F1 Predictor - deployable folder

This folder contains the Streamlit app and a small headless runner for predicting
race finishing deviations using the project artifacts.

Contents
- `app.py` - Streamlit application
- `headless_predict.py` - headless runner (batch scoring)
- `requirements.txt` - Python dependencies
- `.gitignore` - ignore venv and artifacts

Quick start (local)
1. Create & activate a virtual environment (recommended):

   python3 -m venv .venv
   source .venv/bin/activate

2. Install dependencies:

   pip install -r requirements.txt

3. Install Playwright browsers (required for scraping):

   python -m playwright install chromium

4. Copy or symlink the `artifacts/` folder from the project root into the parent folder
   (the app expects `../artifacts/...` to exist), or point the app to your artifacts.

5. Run the app:

   streamlit run app.py --server.port 8501

Notes
- The scraper uses Playwright; the app lazily imports Playwright so the UI can load
  even if Playwright isn't installed. To actually scrape you must install Playwright
  and the browser binaries.
- Artifacts (models, preprocessing pipeline, calibration) are not included in this
  folder. For full predictions the `artifacts/` directory from the project root is required.

Deploying to GitHub
- Commit this `streamlit_app` folder to a repository. Include the `requirements.txt`.
- For Streamlit Cloud, ensure model artifacts are available (either in the repo or
  fetched at runtime). Large model files may be better hosted externally and downloaded
  during app start-up.
