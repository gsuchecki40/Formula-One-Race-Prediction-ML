"""
Headless prediction runner packaged with the app for CI or local batch runs.

Usage (from `streamlit_app` folder):
  python headless_predict.py

It builds the minimal FEATURES matrix from `qualifying_results_Vegas.csv` in the
same folder, loads the ensemble folds from `../artifacts/ensemble_fold_models_remove_lapped`,
averages fold predictions, applies calibration, and writes `../artifacts/streamlit_scored_preds.csv`.
"""
from pathlib import Path
import importlib.util
import pandas as pd
import numpy as np
import sys

ROOT = Path(__file__).resolve().parents[0]
PROJECT_ROOT = ROOT.parent
ARTIFACTS = PROJECT_ROOT / 'artifacts'
GRID_FILE = ROOT / 'qualifying_results_Vegas.csv'
TRAIN_FEAT = ARTIFACTS / 'train_ensemble_remove_lapped.py'
OUT_RAW = ROOT / 'streamlit_raw_input.csv'
OUT_SCORED = ARTIFACTS / 'streamlit_scored_preds.csv'

if not GRID_FILE.exists():
    print(f"ERROR: grid file not found at {GRID_FILE}. Please place qualifying CSV there.")
    sys.exit(2)

grid_df = pd.read_csv(GRID_FILE)

try:
    if TRAIN_FEAT.exists():
        spec = importlib.util.spec_from_file_location('train_feat', TRAIN_FEAT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        FEATURES = list(mod.FEATURES)
    else:
        raise FileNotFoundError
except Exception:
    FEATURES = ['GridPosition','AvgQualiTime','weather_tire_cluster','SOFT','MEDIUM','HARD','INTERMEDIATE','WET','races_prior_this_season','Rain','PointsProp']

def run():
    """Build minimal input from `qualifying_results_Vegas.csv`, score ensemble, and write outputs."""
    # defaults (kept local to function so imports are safe)
    air_temp = 25.0
    track_temp = 30.0
    humidity = 60
    selected_tire = 'SOFT'
    is_raining = False
    races_prior = 12

    # parse qual times
    def parse_time(t):
        try:
            if pd.isna(t):
                return None
            s = str(t).strip()
            if ':' in s:
                mins, sec = s.split(':')
                return float(mins) * 60.0 + float(sec)
            return float(s)
        except Exception:
            return None

    raw_rows = []
    qcols = [c for c in grid_df.columns if c.upper().strip() in ('Q1','Q2','Q3')]
    for i in range(len(grid_df)):
        row = {}
        row['GridPosition'] = int(grid_df.iloc[i].get('Pos.', grid_df.iloc[i].get('GridPosition', i+1)))
        vals = []
        for qc in qcols:
            v = parse_time(grid_df.iloc[i].get(qc, None))
            if v is not None:
                vals.append(v)
        row['AvgQualiTime'] = float(np.mean(vals)) if len(vals) else 0

        rain_flag = bool(is_raining)
        if rain_flag or humidity >= 75:
            cluster = 2
        elif track_temp >= 40 or air_temp >= 35:
            cluster = 1
        else:
            cluster = 0
        row['weather_tire_cluster'] = int(cluster)

        row['SOFT'] = 1 if selected_tire == 'SOFT' else 0
        row['MEDIUM'] = 1 if selected_tire == 'MEDIUM' else 0
        row['HARD'] = 1 if selected_tire == 'HARD' else 0
        row['INTERMEDIATE'] = 1 if selected_tire == 'INTERMEDIATE' else 0
        row['WET'] = 1 if selected_tire == 'WET' else 0
        row['races_prior_this_season'] = races_prior
        row['Rain'] = 1 if is_raining else 0

        if 'PointsProp' in grid_df.columns:
            try:
                row['PointsProp'] = float(grid_df.iloc[i].get('PointsProp', 0))
            except Exception:
                row['PointsProp'] = 0.0
        else:
            row['PointsProp'] = 0.0

        raw_rows.append(row)

    raw_df = pd.DataFrame(raw_rows, columns=FEATURES)
    # Attempt to build a FULL input schema matching artifacts/X_train.csv so the canonical
    # preprocessing pipeline can be used end-to-end. If X_train isn't available, fall back
    # to the minimal FEATURES behavior.
    xtrain_path = ARTIFACTS / 'X_train.csv'
    if xtrain_path.exists():
        ref = pd.read_csv(xtrain_path)
        full_cols = list(ref.columns)

        # Start from a copy of the provided minimal raw rows (as DataFrame)
        provided = raw_df.copy()

        # For any column in the full schema not present in provided, fill with sensible
        # defaults derived from X_train: medians for numeric, mode for categoricals, or 0.
        for c in full_cols:
            if c in provided.columns:
                continue
            if c in ref.columns:
                if pd.api.types.is_numeric_dtype(ref[c]):
                    try:
                        val = ref[c].median()
                    except Exception:
                        val = 0
                else:
                    try:
                        val = ref[c].mode().iloc[0]
                    except Exception:
                        val = 'Unknown'
                provided[c] = val
            else:
                # fallback default
                provided[c] = 0

        # Ensure column order matches training schema
        full_df = provided[full_cols].copy()
        # Coerce numeric-like columns
        for c in full_df.columns:
            if c in ref.columns and pd.api.types.is_numeric_dtype(ref[c]):
                full_df[c] = pd.to_numeric(full_df[c], errors='coerce').fillna(ref[c].median())

        full_df.to_csv(OUT_RAW, index=False)
        print(f"Wrote full raw input to {OUT_RAW} (shape={full_df.shape})")

        # Invoke canonical scorer which will load the preprocessing pipeline and models
        scorer_path = ARTIFACTS / 'score_model.py'
        if scorer_path.exists():
            spec = importlib.util.spec_from_file_location('scorer', scorer_path)
            scorer = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(scorer)
            try:
                scorer.score(OUT_RAW, OUT_SCORED)
                print(f"Wrote calibrated predictions to {OUT_SCORED} via canonical scorer")
                return
            except Exception as e:
                print(f"Canonical scorer failed on full input ({e}); falling back to minimal booster path")
        else:
            print('Canonical scorer not found; falling back to minimal booster path')

    # FALLBACK: previous minimal-features prediction path (keeps working behavior)
    raw_df.to_csv(OUT_RAW, index=False)
    print(f"Wrote raw input to {OUT_RAW} (shape={raw_df.shape})")

    # Load scorer module to access model loaders and calibration
    scorer_path = ARTIFACTS / 'score_model.py'
    if not scorer_path.exists():
        print(f"ERROR: scorer not found at {scorer_path}")
        raise FileNotFoundError(scorer_path)

    spec = importlib.util.spec_from_file_location('scorer', scorer_path)
    scorer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scorer)

    models = scorer.load_ensemble_models()
    print(f"Loaded {len(models)} model folds")

    # prepare minimal matrix
    provided = raw_df.copy()
    for c in ('PointsProp','weather_tire_cluster','GridPosition','AvgQualiTime','races_prior_this_season'):
        if c in provided.columns:
            provided[c] = pd.to_numeric(provided[c], errors='coerce').fillna(0)
    for c in ('SOFT','MEDIUM','HARD','INTERMEDIATE','WET'):
        if c in provided.columns:
            provided[c] = pd.to_numeric(provided[c], errors='coerce').fillna(0)

    minimal_features = FEATURES
    minimal_X = provided[minimal_features].astype(float).values

    import xgboost as xgb
    preds_list = []
    for m in models:
        if isinstance(m, xgb.core.Booster):
            expected = None
            try:
                expected = m.num_features()
            except Exception:
                try:
                    expected = m.num_features
                except Exception:
                    expected = None
            use_X = minimal_X
            if expected is not None and expected != minimal_X.shape[1]:
                use_X = provided.select_dtypes(include=[np.number]).values
            dmat = xgb.DMatrix(use_X)
            preds = m.predict(dmat)
        else:
            use_X = provided.select_dtypes(include=[np.number]).values
            preds = m.predict(use_X)
        preds_list.append(preds)

    import numpy as _np
    preds_arr = _np.vstack(preds_list)
    avg = preds_arr.mean(axis=0)

    calibrated = scorer.apply_calibration(avg)

    OUT_SCORED.parent.mkdir(parents=True, exist_ok=True)
    OUT_SCORED.write_text('') if not OUT_SCORED.exists() else None
    import pandas as _pd
    _pd.DataFrame({"prediction": calibrated}).to_csv(OUT_SCORED, index=False)
    print(f"Wrote calibrated predictions to {OUT_SCORED}")


if __name__ == '__main__':
    run()
