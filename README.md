# Walkability & Bikability

Collect walking and biking routes in San Luis Obispo, sample street-level
imagery, and visualize the saved routes.

## Project structure

| File or folder | Purpose |
|---|---|
| `data_collection.py` | Route collection, image sampling, and shared data loader |
| `Data_Collection.ipynb` | Collect and save selected routes |
| `Test_Route_Maps.ipynb` | Display saved routes on Folium maps |
| `Test Routes/` | Original route CSVs and newly collected JSON and photos |
| `sponsor_dashboard/` | Streamlit dashboard |
| `sponsor_dashboard/requirements.txt` | Python dependencies for collection and the dashboard |

## Data collection

1. Install the dependencies using `.venv/bin/python -m pip install -r sponsor_dashboard/requirements.txt`.
2. Set `GOOGLE_MAPS_API_KEY` in the local `.env` file.
3. Open `Data_Collection.ipynb`, run setup, then run the walking and biking route cells.
   Run the separate image cells only when ready to collect photos. Run All includes images.
   Live API requests can incur charges.
4. Open `Test_Route_Maps.ipynb` to view saved data without collection API calls.

| Setting | Walking | Biking |
|---|---|---|
| Sampling interval | 100 ft | 150 ft |
| Camera offset | 40° right | 15° right |
| Additional points at turns | ≥30° | ≥30° |

## Dashboard

From the project directory:

```sh
.venv/bin/python -m streamlit run sponsor_dashboard/app.py
```

Open http://localhost:8501. The dashboard displays only new-format saved routes.

## Verification

```sh
python -c "from data_collection import load_saved_routes; print(len(load_saved_routes('walking', include_legacy=False)), len(load_saved_routes('biking', include_legacy=False)))"
```

The check reads only the saved route data and does not make API requests.
