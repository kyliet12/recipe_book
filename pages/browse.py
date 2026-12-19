import streamlit as st

from data_helpers import refresh_folders, save_data
from formatting_helpers import format_ingredients_for_display, format_instructions_for_display
from ui_helpers import (
    recipe_anchor_id,
    render_recipe_detail_image,
    render_recipe_inline_thumbnail,
    render_recipe_thumbnail_grid,
)


def show_browse(data: dict) -> None:
    """Browse recipes in the currently selected folder."""
    folder = st.session_state.get("selected_folder", "")
    st.title(f"{folder}")

    nav_cols = st.columns(2)
    with nav_cols[0]:
        if st.button("← Back to Home", key="back_to_home"):
            st.session_state.page = "home"
            st.session_state.pop("selected_folder", None)
            st.query_params.clear()
            st.rerun()

    folder_recipes = [r for r in data["recipes"] if r.get("folder") == folder]

    if not folder_recipes:
        st.info(f"No recipes in '{folder}' yet. Add one using the sidebar!")
        return

    render_recipe_thumbnail_grid(folder_recipes, folder)
    st.subheader("Recipe Details")

    for i, recipe in enumerate(folder_recipes):
        anchor_id = recipe_anchor_id(recipe, i)
        st.markdown(f"<div id='{anchor_id}'></div>", unsafe_allow_html=True)
        with st.container(border=True):
            top_cols = st.columns([1, 4])

            with top_cols[0]:
                render_recipe_inline_thumbnail(recipe.get("image"))

            with top_cols[1]:
                st.markdown(f"### {recipe['name']}")
                if recipe.get("tags"):
                    tags_display = ", ".join([f"🏷️ {tag}" for tag in recipe.get("tags", [])])
                    st.caption(tags_display)

            with st.expander("View recipe details", expanded=False):

                has_image = bool(recipe.get("image"))

                # ── Top section: image + meta side by side ──────────────────
                if has_image:
                    img_col, meta_col = st.columns([2, 3], gap="large")
                else:
                    meta_col = st.container()

                if has_image:
                    with img_col:
                        render_recipe_detail_image(recipe.get("image"))

                with meta_col:
                    if recipe.get("description"):
                        st.markdown(f"*{recipe['description']}*")

                    # Servings / times
                    meta_items = [
                        ("Servings",   recipe.get("servings")),
                        ("Prep Time",  recipe.get("prep_time")),
                        ("Cook Time",  recipe.get("cook_time")),
                    ]
                    filled = [(label, val) for label, val in meta_items if val]
                    if filled:
                        m_cols = st.columns(len(filled))
                        for col, (label, val) in zip(m_cols, filled):
                            col.metric(label, val)

                    if recipe.get("source_url"):
                        st.markdown(f"[🔗 Original recipe]({recipe['source_url']})")

                # ── Bottom section: ingredients + instructions full width ────
                st.divider()

                bottom_cols = st.columns(2, gap="large")

                with bottom_cols[0]:
                    if recipe.get("ingredients"):
                        st.subheader("Ingredients")
                        st.text(format_ingredients_for_display(recipe["ingredients"]))

                with bottom_cols[1]:
                    if recipe.get("instructions"):
                        st.subheader("Instructions")
                        st.markdown(format_instructions_for_display(recipe["instructions"]))

                if recipe.get("notes"):
                    st.subheader("Notes")
                    st.markdown(recipe["notes"])

                st.divider()
                action_cols = st.columns(2)
                with action_cols[0]:
                    if st.button("✏️ Edit recipe", key=f"edit_{folder}_{i}", width="stretch"):
                        global_idx = data.get("recipe_id_map", {}).get(id(recipe), -1)
                        if global_idx >= 0:
                            st.session_state.edit_recipe_index = global_idx
                            st.session_state.page = "edit_recipe"
                            st.rerun()
                with action_cols[1]:
                    if st.button("🗑️ Delete recipe", key=f"delete_{folder}_{i}", width="stretch"):
                        global_idx = data.get("recipe_id_map", {}).get(id(recipe), -1)
                        if global_idx >= 0:
                            data["recipes"].pop(global_idx)
                            refresh_folders(data)
                            save_data(data)
                            st.success(f"Deleted '{recipe['name']}'.")
                            st.rerun()