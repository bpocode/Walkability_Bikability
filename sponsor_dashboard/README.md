# Walkability & Bikability sponsor dashboard draft

From the `Walkability_Bikability` project folder, run:

```sh
.venv/bin/python -m streamlit run sponsor_dashboard/app.py
```

If dependencies are missing, install them with
`.venv/bin/python -m pip install -r sponsor_dashboard/requirements.txt` from the project root.

Open the local URL printed by Streamlit. Select San Luis Obispo or San Diego,
then switch between walking and biking to
see the route count and full coverage for that mode. Choose a named route
to see its photo points, then click a green point to open the photo.

The app shares the saved-data loader in `data_collection.py` with the mapping notebook.
It reads route_data.json and photos under `Test Routes/walking` and `Test Routes/biking`.
San Diego's 24 walking and 24 biking pairs are sourced from the CSVs in
`San Diego /Test Routes`. Until their geometry is collected, the dashboard
shows the planned routes, spreadsheet distances, and a Google Maps directions
link. To collect San Diego data separately, open `San Diego /San_Diego_Data_Collection.ipynb`
and run the setup and route collection cells. The dashboard will then display the
saved San Diego geometry and photos without changing the SLO dataset.
The dashboard only displays new-format saved routes; it does not read legacy photo folders.
It does not run the collection pipeline or need a Google
API key. The map needs internet access for its basemap and map libraries.

This draft is for local review. Verify the sharing terms for the saved Street
View photos and route geometry before hosting the dashboard for sponsors.

## Deploy to Streamlit Community Cloud

Commit the `sponsor_dashboard` folder, `data_collection.py`, and saved data to the deployment branch of the GitHub
repository. The app uses the requirements file beside `app.py`, and reads the
route and photo files already tracked in the repository. No API secrets are
needed. Keep the local-only `.streamlit/config.toml` off the deployment branch.

In [Streamlit Community Cloud](https://share.streamlit.io/), choose **Create
app**, then select the GitHub repository, deployment branch, and
`sponsor_dashboard/app.py` as the main file path. Select Python 3.12 in
**Advanced settings**, which matches the tested local environment.

This repository is public, so Community Cloud defaults to a public app. For
sponsor-only access, deploy from a private repository so access is restricted
from the start. Use the app's **Share** controls to invite viewers by email.
