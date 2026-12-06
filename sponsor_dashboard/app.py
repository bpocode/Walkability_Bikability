import base64
import csv
import sys
from html import escape
from pathlib import Path
from urllib.parse import urlencode

import altair as alt
import folium
import streamlit as st
from folium.elements import EventHandler
from folium.plugins import PolyLineTextPath
from folium.utilities import JsCode
from streamlit.components.v1 import html

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
from data_collection import (MODE_SETTINGS, IMAGE_SETTINGS, TURN_THRESHOLD_DEGREES,
                             NEIGHBORHOOD_COLORS, load_saved_routes)

MAP_HEIGHT = 700
METERS_PER_MILE = 1609.344
METERS_PER_FOOT = 0.3048
SAN_DIEGO = PROJECT / "San Diego "
CITY_COLORS = dict(NEIGHBORHOOD_COLORS, **{
    "College Area": "blue", "Mid-City: Eastern Area": "purple",
    "Mid-City: City Heights": "orange", "North Park": "green",
    "Pacific Beach": "cadetblue", "Downtown": "darkred",
    "La Jolla": "darkgreen", "Encanto": "brown",
})

route_map_component = st.components.v2.component(
    "route_point_map",
    html=f'<iframe title="Route map" style="display:block;width:100%;height:{MAP_HEIGHT}px;border:0"></iframe>',
    js=Path(__file__).with_name("route_map.js").read_text(encoding="utf-8"),
)


def route_distance_miles(route):
    """Use the saved route distance."""
    distance = route.get("distance_meters")
    return distance / METERS_PER_MILE if distance is not None else route.get("distance_miles")


def load_city_routes(city, mode):
    if city == "San Luis Obispo":
        return load_saved_routes(mode, PROJECT, include_legacy=False)
    saved = load_saved_routes(mode, SAN_DIEGO, include_legacy=False)
    source = SAN_DIEGO / "Test Routes" / f"origins_and_destinations_{mode.lower()}.csv"
    with source.open(newline="", encoding="utf-8") as file:
        return {
            row["route_id"]: saved.get(row["route_id"], {
                **row, "origin_address": row["origin"],
                "destination_address": row["destination"],
                "distance_miles": float(row["distance_miles"]),
                "route_points": [], "image_points": [],
            }) for row in csv.DictReader(file)
        }


def route_label(name, miles):
    if miles is None:
        return name
    return f"{name} · {miles:.2f} mi"


def show_map(routes, labels, neighborhoods, selected_route, mode):
    """Draw the coverage for this mode or show photos on a single route."""
    route_map = folium.Map()
    visible_routes = {selected_route: routes[selected_route]} if selected_route else routes
    bounds = []
    for route_id, route in visible_routes.items():
        geometry = route["route_points"]
        if not geometry:
            continue
        bounds.extend(geometry)
        neighborhood = neighborhoods[route_id]
        color = CITY_COLORS.get(neighborhood, "gray")
        route_line = folium.PolyLine(
            geometry, color=color, weight=6, opacity=0.9, tooltip=escape(labels[route_id])
        ).add_to(route_map)
        PolyLineTextPath(
            route_line, "➜", repeat=True, offset=8,
            attributes={"fill": color, "font-size": "20", "pointer-events": "none"},
        ).add_to(route_map)

    if not bounds:
        st.info("Route geometry has not been collected yet. Select a route to see its addresses and open directions in Google Maps.")
        return None
    route_map.fit_bounds(bounds)
    if selected_route is None:
        html(route_map.get_root().render(), height=MAP_HEIGHT)
        return None

    add_photo_points(route_map, routes[selected_route])
    result = route_map_component(
        key=f"map_{mode}_{selected_route}",
        data={"route": f"{mode}/{selected_route}", "mapHtml": route_map.get_root().render()},
        height=MAP_HEIGHT,
        on_point_change=lambda: None,
    )
    if result.point is not None:
        st.session_state.selected_point = result.point
    return st.session_state.selected_point


def add_photo_points(route_map, route):
    """Add numbered points with a popup for each saved photo."""
    route_map.add_child(EventHandler("popupopen", JsCode("""
        function (event) {
            const popup = event.popup;
            const element = popup.getElement();
            if (!element) return;
            element.querySelectorAll("img").forEach(function (image) {
                function fitPopup() {
                    image.style.maxHeight = Math.max(80, event.target.getSize().y - 180) + "px";
                    image.style.maxWidth = Math.max(100, Math.min(560, event.target.getSize().x - 100)) + "px";
                    popup.update();
                }
                image.addEventListener("load", fitPopup, {once: true});
                fitPopup();
            });
        }
    """)))
    previous_distance = None
    for point in route["image_points"]:
        location = (point["latitude"], point["longitude"])
        label = f"Point {point['location_index'] + 1}"
        endpoint = point.get("selection_reason")
        if endpoint in ("origin", "destination"):
            label += " · Start" if endpoint == "origin" else " · Finish"
        content = f"<strong>{label}</strong>"
        elevation = point.get("elevation_meters")
        if elevation is not None:
            content += f"<br>Elevation: {elevation / METERS_PER_FOOT:,.0f} ft"

        distance = point.get("distance_along_route_meters")
        if distance is not None and previous_distance is not None:
            content += f"<br>From previous point: {(distance - previous_distance) / METERS_PER_FOOT:,.0f} ft"
        previous_distance = distance

        photo = point["photo"]
        if photo:
            encoded = base64.b64encode(photo.read_bytes()).decode("ascii")
            content += (
                f'<br><img src="data:image/jpeg;base64,{encoded}" '
                f'alt="Street-level photo at {label.lower()}" '
                'style="display:block;width:auto;max-width:min(560px,65vw);'
                'height:auto;max-height:45vh;object-fit:contain">'
            )
        else:
            content += "<br>No saved photo"

        popup = folium.Popup(
            content, max_width=600, max_height="60vh", lazy=True,
            keep_in_view=True, auto_pan_padding_top_left=[20, 20],
            auto_pan_padding_bottom_right=[20, 20],
        )
        if endpoint in ("origin", "destination"):
            start = endpoint == "origin"
            marker = folium.Marker(
                location, tooltip=label, popup=popup,
                icon=folium.Icon(
                    color="red" if start else "black",
                    icon="home" if start else "flag",
                    prefix="fa",
                ),
            )
        else:
            marker = folium.CircleMarker(
                location, radius=6, color="#23754a" if photo else "#666666",
                fill=True, fill_opacity=0.75, tooltip=label, popup=popup,
            )
        marker.add_to(route_map)
        marker.add_child(EventHandler("click", JsCode(
            "function () { window.parent.postMessage("
            f"{{type: 'route-point', index: {int(point['location_index'])}}}, window.origin); }}"
        )))


def show_elevation_chart(route, selected_point):
    """Plot saved elevations against cumulative distance along the route."""
    samples = []
    for point in route["image_points"]:
        distance = point.get("distance_along_route_meters")
        elevation = point.get("elevation_meters")
        if distance is not None and elevation is not None:
            samples.append({
                "Point": point["location_index"],
                "Distance (mi)": distance / METERS_PER_MILE,
                "Elevation (ft)": elevation / METERS_PER_FOOT,
            })

    st.subheader("Elevation profile")
    if len(samples) < 2:
        st.caption("There are too few saved elevation points to plot this route.")
        return

    chart = alt.Chart(alt.Data(values=samples)).encode(
        x=alt.X("Distance (mi):Q"),
        y=alt.Y("Elevation (ft):Q", scale=alt.Scale(zero=False)),
        tooltip=["Distance (mi):Q", "Elevation (ft):Q"],
    )
    profile = chart.mark_line()
    if any(sample["Point"] == selected_point for sample in samples):
        highlight = chart.transform_filter(alt.datum.Point == selected_point).mark_circle(
            size=110, color="#c2410c", opacity=1
        )
        profile = profile + highlight
    st.altair_chart(profile.properties(height=250))


def select_route(route_id=None):
    st.session_state.selected_route = route_id
    st.session_state.selected_point = None


def show_route_table(names, distances, selected_route, height):
    """Show route buttons and distances in a vertically scrolling list."""
    st.button(
        "Show all routes",
        type="primary" if selected_route is None else "secondary",
        on_click=select_route,
    )
    st.caption(f"Scroll inside the box to browse all {len(names)} routes.")
    st.html("""
        <style>
        .st-key-route_list { scrollbar-color: #777 transparent; scrollbar-width: auto; }
        .st-key-route_list::-webkit-scrollbar { width: 10px; }
        .st-key-route_list::-webkit-scrollbar-thumb {
            background: #777;
            border-radius: 5px;
        }
        </style>
    """)
    with st.container(height=height, border=True, key="route_list"):
        route_column, miles_column = st.columns([3, 1])
        route_column.markdown("**Route**")
        miles_column.markdown("**Miles**")

        for route_id, name in names.items():
            miles = distances[route_id]
            route_column, miles_column = st.columns([3, 1], vertical_alignment="center")
            route_column.button(
                name,
                key=f"route_{route_id}",
                type="primary" if route_id == selected_route else "secondary",
                use_container_width=True,
                on_click=select_route,
                args=(route_id,),
            )
            miles_column.write(f"{miles:.2f}" if miles is not None else "—")


st.set_page_config(page_title="Walkability & Bikability", layout="wide")
st.title("Walkability & Bikability")

last_update, current_status, next_milestone = st.columns(3)
with last_update:
    st.subheader("Last update")
    st.markdown(
        "**Completed:**\n\n"
        "- Added the San Diego routes provided by SDSU to the project dashboard.\n"
        "- Reviewed several aerial imagery sources that could help estimate sidewalk "
        "and bike-path widths in San Luis Obispo and San Diego.\n"
        "- Began reviewing the SDSU place-type dataset to understand how it could "
        "support comparisons across different geographic areas."
    )
with current_status:
    st.subheader("Current status")
    st.markdown(
        "**Aerial imagery options being considered:**\n\n"
        "- [California statewide imagery](https://lab.data.ca.gov/dataset/hexagon-hxgn-imagery-extents-california)\n"
        "- [SANDAG imagery](https://www.sandag.org/data-and-research/geographic-information-systems)\n"
        "- [SLO County imagery](https://www.slocounty.ca.gov/departments/information-technology/services/gis-services/gis-aerial-imagery)\n"
        "- [USDA NAIP imagery](https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPImagery/ImageServer)"
    )
with next_milestone:
    st.subheader("Next milestone")
    st.markdown(
        "**Next steps:**\n\n"
        "- Continue evaluating the available aerial imagery sources.\n"
        "- Test vision-language models on our images.\n"
        "- Begin annotating the image dataset.\n"
        "- Continue exploring how the SDSU datasets can support the project's analysis."
    )

with st.expander("Route & image collection parameters", expanded=True):
    walking, biking = MODE_SETTINGS["walking"], MODE_SETTINGS["biking"]
    st.markdown(f"""
| Parameter | Walking | Biking |
|---|---:|---:|
| Distance between points | {walking['spacing']} ft | {biking['spacing']} ft |
| Camera heading offset | {walking['heading']}° right | {biking['heading']}° right |
| Additional points at turns | ≥ {TURN_THRESHOLD_DEGREES}° | ≥ {TURN_THRESHOLD_DEGREES}° |

**Image settings (both modes):** {IMAGE_SETTINGS['size'].replace('x', ' × ')} px ·
{IMAGE_SETTINGS['fov']}° field of view · {IMAGE_SETTINGS['pitch']}° pitch (downward) ·
{IMAGE_SETTINGS['radius']} m Street View search radius · Outdoor imagery

Endpoints and elevations at each sampled point are included. No wider fallback search.
""")

if "selected_route" not in st.session_state:
    select_route()

city_column, mode_column = st.columns(2)
with city_column:
    city = st.radio("City", ["San Luis Obispo", "San Diego"], horizontal=True, on_change=select_route)
with mode_column:
    mode = st.radio("Travel mode", ["Walking", "Biking"], horizontal=True, on_change=select_route)
routes = load_city_routes(city, mode)
mapped_count = sum(bool(route.get("route_points")) for route in routes.values())
st.metric("Routes mapped", mapped_count)
if city == "San Diego":
    st.caption(f"{len(routes)} planned routes · {mapped_count} collected. Distances for uncollected routes are from the supplied spreadsheet.")
if not routes:
    st.info(f"No new {mode.lower()} routes have been collected yet. Run the {mode.lower()} collection cell in Data_Collection.ipynb to populate this dashboard.")
    st.stop()

neighborhoods = {
    route_id: route.get("neighborhood") or "Unknown neighborhood"
    for route_id, route in routes.items()
}
names = {
    route_id: (f'{route_id} · {neighborhoods[route_id]} to {route["destination_name"]}'
               if city == "San Diego" else f'{neighborhoods[route_id]} to {route["destination_name"]}')
    for route_id, route in routes.items()
}
distances = {route_id: route_distance_miles(route) for route_id, route in routes.items()}
labels = {
    route_id: route_label(names[route_id], distances[route_id])
    for route_id in routes
}
selected_route = st.session_state.selected_route
if selected_route not in routes:
    selected_route = None
st.subheader("Route map")
st.caption(
    "Choose a route from the list beside the map to see its photo points, or select "
    "**Show all routes** for the overview. Scroll over the map or use **+** "
    "and **−** to zoom. Drag to pan. Click a point to see its photo and highlight "
    "its elevation. The red home icon marks the start and the black flag marks the finish. "
    "Gray points have no saved photo."
)
map_column, details_column = st.columns([2, 1])
with map_column:
    selected_point = show_map(routes, labels, neighborhoods, selected_route, mode)
with details_column:
    with st.container(height=MAP_HEIGHT, border=False):
        st.subheader(f"{mode} routes")
        list_height = 205 if selected_route is not None else 520
        show_route_table(names, distances, selected_route, list_height)
        if selected_route is not None:
            route = routes[selected_route]
            if city == "San Diego":
                st.write(f'**Origin:** {route["origin_address"]}')
                st.write(f'**Destination:** {route["destination_address"]}')
                params = urlencode({"api": 1, "origin": route["origin_address"],
                                    "destination": route["destination_address"],
                                    "travelmode": "walking" if mode == "Walking" else "bicycling"})
                st.link_button("Open directions in Google Maps", f"https://www.google.com/maps/dir/?{params}")
            if not route.get("route_points"):
                st.caption("Route geometry, photos, and elevation data are not yet collected.")
                st.stop()
            settings = route.get("settings", {})
            spacing = settings.get("spacing_feet")
            offset = settings.get("heading_offset_degrees")
            if spacing is not None and offset is not None:
                st.caption(f"Saved sampling interval: {spacing} ft · Camera offset: {offset:+g}° from route heading")
            show_elevation_chart(route, selected_point)
