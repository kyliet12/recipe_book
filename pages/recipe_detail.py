import streamlit as st

from data_helpers import refresh_folders, save_data
from formatting_helpers import format_ingredients_for_display, format_instructions_for_display
from ui_helpers import get_query_param_value, recipe_anchor_id, render_recipe_detail_image


def show_recipe_detail(data: dict) -> None:
    """Show a single recipe selected from query params."""
    folder = get_query_param_value("folder")
    selected_anchor = get_query_param_value("recipe")

    if not folder or not selected_anchor:
        st.warning("No recipe selected.")
        return

    folder_recipes = [r for r in data["recipes"] if r.get("folder") == folder]

    selected_recipe: dict | None = None
    selected_idx = -1
    for i, recipe in enumerate(folder_recipes):
        if recipe_anchor_id(recipe, i) == selected_anchor:
            selected_recipe = recipe
            selected_idx = i
            break

    if selected_recipe is None:
        st.warning("That recipe could not be found.")
        return

    st.title(f"{selected_recipe.get('name', 'Recipe')}")
    st.caption(f"Folder: {folder}")
    if selected_recipe.get("tags"):
        tags_display = ", ".join([f"🏷️ {tag}" for tag in selected_recipe.get("tags", [])])
        st.caption(tags_display)

    if st.button(f"← Back to {folder}", key=f"back_to_folder_{folder}"):
        st.session_state.page = "browse"
        st.session_state.selected_folder = folder
        st.query_params.clear()
        st.query_params["page"] = "browse"
        st.query_params["folder"] = folder
        st.rerun()

    # ── Top section: image + meta side by side ───────────────────────────────
    has_image = bool(selected_recipe.get("image"))

    if has_image:
        img_col, meta_col = st.columns([2, 3], gap="large")
    else:
        meta_col = st.container()

    if has_image:
        with img_col:
            render_recipe_detail_image(selected_recipe.get("image"))

    with meta_col:
        if selected_recipe.get("description"):
            st.markdown(f"*{selected_recipe['description']}*")

        meta_items = [
            ("Servings",  selected_recipe.get("servings")),
            ("Prep Time", selected_recipe.get("prep_time")),
            ("Cook Time", selected_recipe.get("cook_time")),
        ]
        filled = [(label, val) for label, val in meta_items if val]
        if filled:
            m_cols = st.columns(len(filled))
            for col, (label, val) in zip(m_cols, filled):
                col.metric(label, val)

        if selected_recipe.get("source_url"):
            st.markdown(f"[🔗 Original recipe]({selected_recipe['source_url']})")

    # ── Bottom section: ingredients + instructions side by side ──────────────
    st.divider()

    bottom_cols = st.columns(2, gap="large")

    with bottom_cols[0]:
        if selected_recipe.get("ingredients"):
            st.subheader("Ingredients")
            ingredient_lines = selected_recipe["ingredients"].split("\n")
            for j, line in enumerate(ingredient_lines):
                if line.strip():
                    st.checkbox(line.strip(), key=f"ingredient_{selected_idx}_{j}")

    with bottom_cols[1]:
        if selected_recipe.get("instructions"):
            st.subheader("Instructions")
            st.markdown(format_instructions_for_display(selected_recipe["instructions"]))

    if selected_recipe.get("notes"):
        st.subheader("Notes & Tips")
        st.info(selected_recipe["notes"])

    st.divider()
    action_cols = st.columns(2)
    with action_cols[0]:
        if st.button("✏️ Edit recipe", key=f"edit_single_{folder}_{selected_idx}", width="stretch"):
            global_idx = data.get("recipe_id_map", {}).get(id(selected_recipe), -1)
            if global_idx >= 0:
                st.session_state.edit_recipe_index = global_idx
                st.session_state.page = "edit_recipe"
                st.rerun()

    with action_cols[1]:
        if st.button("🗑️ Delete recipe", key=f"delete_single_{folder}_{selected_idx}", width="stretch"):
            global_idx = data.get("recipe_id_map", {}).get(id(selected_recipe), -1)
            if global_idx >= 0:
                data["recipes"].pop(global_idx)
                refresh_folders(data)
                save_data(data)
                st.success("Recipe deleted.")
                st.query_params.clear()
                st.query_params["page"] = "browse"
                st.query_params["folder"] = folder
                st.rerun()