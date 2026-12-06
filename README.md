# Walkability & Bikability

Collect walking and biking routes in San Luis Obispo and San Diego, sample street-level
imagery, and visualize the saved routes.

## Project structure

| File or folder | Purpose |
|---|---|
| `data_collection.py` | Route collection, image sampling, and shared data loader |
| `Data_Collection.ipynb` | Collect and save San Luis Obispo routes |
| `San Diego /San_Diego_Data_Collection.ipynb` | Collect and save San Diego routes |
| `Test_Route_Maps.ipynb` | Display saved routes on Folium maps |
| `Test Routes/` | Original route CSVs and newly collected JSON and photos |
| `San Diego /Test Routes/` | San Diego route CSVs, saved JSON, and photos |
| `sponsor_dashboard/` | Streamlit dashboard |
| `sponsor_dashboard/requirements.txt` | Python dependencies for collection and the dashboard |

## Data collection

1. Install the dependencies using `.venv/bin/python -m pip install -r sponsor_dashboard/requirements.txt`.
2. Set `GOOGLE_MAPS_API_KEY` in the local `.env` file.
3. Open `Data_Collection.ipynb`, run setup, then run the walking and biking route cells.
   Run the separate image cells only when ready to collect photos. Run All includes images.
   Live API requests can incur charges.
4. Open `Test_Route_Maps.ipynb` to view saved data without collection API calls.
5. For San Diego, open its dedicated notebook instead. Route collection and image
   collection save separately from SLO; image calls are commented out by default.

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

Open http://localhost:8501. Select the city and travel mode. The dashboard displays
new-format saved routes and their photos, without making collection API calls.

## Verification

```sh
python -c "from data_collection import load_saved_routes; print(len(load_saved_routes('walking', include_legacy=False)), len(load_saved_routes('biking', include_legacy=False)))"
```

The check reads only the saved route data and does not make API requests.
