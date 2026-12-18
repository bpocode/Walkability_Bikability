"""Read-only overview of the San Luis Obispo model test."""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

DATA = Path(__file__).with_name("model_examples")


def show_examples(project, examples):
    st.subheader("Examples")
    sid = st.radio(
        "Choose a street scene", list(examples), horizontal=True, label_visibility="collapsed",
        format_func=lambda key: {"A024": "Crosswalk", "A200": "Bike lane"}[key],
    )
    scene = examples[sid]
    left, right = st.columns(2)
    left.image(str(project / scene["source_image"]), caption="Original", width="stretch")
    right.image(str(DATA / f"{sid}_boxes.jpg"), width="stretch",
                caption="Grounding DINO Tiny")
    left, right = st.columns(2)
    left.image(str(DATA / f"{sid}_segformer_b2.jpg"), caption="SegFormer B2", width="stretch")
    right.image(str(DATA / f"{sid}_mask2former.jpg"), caption="Mask2Former", width="stretch")


def show_model_testing(project):
    snapshot = json.loads((DATA / "summary.json").read_text())
    coverage = pd.read_csv(DATA / "coverage_percent.csv", index_col="Class")
    detections = pd.read_csv(DATA / "detections.csv", index_col="class_label")
    sidewalk = coverage.loc["sidewalk"]

    st.header("Model testing")
    st.write("We tested three models on 200 San Luis Obispo street photos to see which "
             "walking and biking features we can spot along a route.")
    st.markdown(f"""
- **SegFormer B2** marked roads and sidewalks. On average, it labeled **{sidewalk['SegFormer B2']:.1f}%** of each photo as sidewalk.
- **Mask2Former** labeled **{sidewalk['Mask2Former']:.1f}%** as sidewalk. It also picked out bike lanes and curbs.
- **Grounding DINO Tiny** drew boxes around possible objects, including **{detections.loc['curb ramp', 'Boxes']} curb ramps** and **{detections.loc['crosswalk', 'Boxes']} crosswalks**.
""")
    st.info("We still need to check these predictions by hand before we can say how accurate they are.")

    show_examples(project, snapshot["examples"])

    st.subheader("Manual annotation")
    st.markdown("""
- Trace sidewalks and bike lanes by hand.
- Draw boxes around crosswalks and traffic lights.
- Compare the labels with model predictions to check accuracy.
""")
