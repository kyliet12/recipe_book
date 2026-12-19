import base64
import io

import streamlit as st
import streamlit.components.v1 as components

from data_helpers import refresh_folders, save_data, save_uploaded_image
from formatting_helpers import normalize_ingredient_input
from scraping_helpers import scrape_recipes_from_images, scrape_recipe_from_url


# ---------------------------------------------------------------------------
# Cropper.js image editor — uploads directly to Cloudinary from the browser
# ---------------------------------------------------------------------------

def _image_to_data_url(image_bytes: bytes) -> str:
    """Convert raw image bytes to a base64 data URL for embedding in HTML."""
    b64 = base64.b64encode(image_bytes).decode()
    # Detect format from magic bytes
    if image_bytes[:4] == b'\x89PNG':
        mime = "image/png"
    elif image_bytes[:3] == b'GIF':
        mime = "image/gif"
    elif image_bytes[:4] in (b'RIFF', b'WEBP'):
        mime = "image/webp"
    else:
        mime = "image/jpeg"
    return f"data:{mime};base64,{b64}"


def _render_image_editor(form_key_prefix: str) -> str | None:
    """
    Render a Cropper.js-based image editor.
    - Crop tab: shown when pending_image_bytes is in session_state (image import flow)
                or always (edit flow where existing image URL is available)
    - Replace tab: file uploader, always shown
    Confirmed Cloudinary URL is stored in session_state[f"{form_key_prefix}_image_override"].
    Returns that URL, or None if no change made yet.
    """
    pending_bytes: bytes | None = st.session_state.get("pending_image_bytes")
    existing_override: str = st.session_state.get(f"{form_key_prefix}_image_override", "")

    # Read cloud_name from secrets at render time
    try:
        cloud_name = st.secrets["cloudinary"]["cloud_name"]
    except Exception:
        cloud_name = ""

    upload_preset = "recipe_book_unsigned"

    st.markdown("#### 🖼️ Header Photo")

    crop_tab, replace_tab = st.tabs(["✂️ Crop photo", "🔄 Use a different photo"])

    # ------------------------------------------------------------------ crop
    with crop_tab:
        # Determine image source: pending bytes > existing override URL
        if pending_bytes:
            img_src = _image_to_data_url(pending_bytes)
            has_image = True
        elif existing_override:
            img_src = existing_override
            has_image = True
        else:
            img_src = ""
            has_image = False

        if not has_image:
            st.info("No photo to crop yet. Upload one in the 'Use a different photo' tab, or paste a URL in the Image URL field below.")
        else:
            if existing_override:
                st.success("✅ Photo confirmed — it will be saved with the recipe.")

            # Height of the cropper iframe — tall enough to show controls comfortably
            IFRAME_HEIGHT = 620

            cropper_html = f"""
<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/cropperjs/1.6.2/cropper.min.css">
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{ background: #1a1a1a; color: #eee; font-family: sans-serif; padding: 10px; }}
    .toolbar {{
      display: flex; gap: 8px; flex-wrap: wrap;
      margin-bottom: 10px; align-items: center;
    }}
    button {{
      background: #333; color: #eee; border: 1px solid #555;
      padding: 6px 12px; border-radius: 6px; cursor: pointer; font-size: 13px;
    }}
    button:hover {{ background: #444; }}
    button.primary {{
      background: #e05; color: white; border-color: #e05; font-weight: 600;
    }}
    button.primary:hover {{ background: #c04; }}
    button.success {{
      background: #1a7a1a; color: white; border-color: #1a7a1a; font-weight: 600;
    }}
    button.success:hover {{ background: #155a15; }}
    .img-wrap {{
      max-height: 420px; background: #111; border-radius: 8px; overflow: hidden;
    }}
    img {{ max-width: 100%; display: block; }}
    #status {{ margin-top: 8px; font-size: 13px; min-height: 20px; color: #aaa; }}
    #status.ok {{ color: #4c4; }}
    #status.err {{ color: #f44; }}
    .zoom-row {{
      display: flex; align-items: center; gap: 8px; width: 100%;
    }}
    .zoom-row input {{ flex: 1; accent-color: #e05; }}
    .zoom-row label {{ font-size: 12px; color: #aaa; white-space: nowrap; }}
  </style>
</head>
<body>
  <div class="toolbar">
    <button onclick="cropper.rotate(-90)" title="Rotate left">↺ 90°</button>
    <button onclick="cropper.rotate(90)"  title="Rotate right">↻ 90°</button>
    <button onclick="cropper.scaleX(cropper.getData().scaleX * -1 || -1)" title="Flip horizontal">⇄ Flip H</button>
    <button onclick="cropper.scaleY(cropper.getData().scaleY * -1 || -1)" title="Flip vertical">⇅ Flip V</button>
    <button onclick="cropper.reset()" title="Reset">↩ Reset</button>
    <button class="primary" onclick="uploadCrop()">✅ Use cropped photo</button>
  </div>
  <div class="zoom-row" style="margin-bottom:8px;">
    <label>Zoom out</label>
    <input type="range" id="zoomSlider" min="-1" max="1" step="0.01" value="0"
      oninput="cropper.zoomTo(Math.pow(2, parseFloat(this.value)))">
    <label>Zoom in</label>
  </div>
  <div class="img-wrap">
    <img id="image" src="{img_src}">
  </div>
  <div id="status"></div>

  <script src="https://cdnjs.cloudflare.com/ajax/libs/cropperjs/1.6.2/cropper.min.js"></script>
  <script>
    const CLOUD_NAME   = "{cloud_name}";
    const UPLOAD_PRESET = "{upload_preset}";

    const img = document.getElementById('image');
    const status = document.getElementById('status');
    const slider = document.getElementById('zoomSlider');

    const cropper = new Cropper(img, {{
      aspectRatio: 4 / 3,
      viewMode: 1,          // restrict crop box to image
      autoCropArea: 1.0,    // default box = full image
      responsive: true,
      guides: true,
      center: true,
      highlight: true,
      background: true,
      movable: true,
      zoomable: true,
      rotatable: true,
      scalable: true,
      ready() {{
        // Sync slider to initial zoom level
        slider.value = Math.log2(cropper.getCanvasData().naturalWidth /
                                 cropper.getCanvasData().width) || 0;
      }},
      zoom(e) {{
        // Keep slider in sync when user scrolls
        slider.value = Math.log2(e.detail.ratio);
      }}
    }});

    function uploadCrop() {{
      status.textContent = 'Cropping…';
      status.className = '';

      const canvas = cropper.getCroppedCanvas({{
        width: 1200,
        height: 900,
        imageSmoothingEnabled: true,
        imageSmoothingQuality: 'high',
      }});

      canvas.toBlob(async (blob) => {{
        status.textContent = 'Uploading to Cloudinary…';
        const fd = new FormData();
        fd.append('file', blob, 'recipe.jpg');
        fd.append('upload_preset', UPLOAD_PRESET);

        try {{
          const res = await fetch(
            `https://api.cloudinary.com/v1_1/${{CLOUD_NAME}}/image/upload`,
            {{ method: 'POST', body: fd }}
          );
          if (!res.ok) throw new Error(`HTTP ${{res.status}}`);
          const data = await res.json();
          status.textContent = '✅ Uploaded! Click "Save Recipe" below to finish.';
          status.className = 'ok';
          // Send URL back to Streamlit parent
          window.parent.postMessage({{
            type: 'cloudinary_upload',
            key: '{form_key_prefix}_image_override',
            url: data.secure_url,
          }}, '*');
        }} catch(e) {{
          status.textContent = '❌ Upload failed: ' + e.message;
          status.className = 'err';
        }}
      }}, 'image/jpeg', 0.92);
    }}
  </script>
</body>
</html>
"""
            components.html(cropper_html, height=IFRAME_HEIGHT, scrolling=False)

            # Listener: pick up the URL posted by the iframe via postMessage.
            # We use a tiny JS snippet that relays the message to Streamlit
            # via the streamlit-js-eval pattern (setting a hidden input).
            listener_html = f"""
<script>
window.addEventListener('message', function(e) {{
  if (e.data && e.data.type === 'cloudinary_upload') {{
    // Store in sessionStorage so we can read it on rerun via a query param trick
    sessionStorage.setItem('img_override_key', e.data.key);
    sessionStorage.setItem('img_override_url', e.data.url);
    // Trigger a Streamlit rerun by updating a hidden text input
    const inputs = window.parent.document.querySelectorAll('input[type=text]');
    // Find our sentinel input and update it
    const sentinel = window.parent.document.getElementById('img_url_sentinel_{form_key_prefix}');
    if (sentinel) {{
      const nativeInputValueSetter = Object.getOwnPropertyDescriptor(
        window.HTMLInputElement.prototype, 'value').set;
      nativeInputValueSetter.call(sentinel, e.data.url);
      sentinel.dispatchEvent(new Event('input', {{ bubbles: true }}));
    }}
  }}
}});
</script>
"""
            # The cleaner pattern: use st.query_params as a bridge.
            # After upload the JS posts the URL; we provide a Streamlit button
            # the user clicks to confirm (reads the URL from a text_input).
            st.markdown("---")
            st.caption("After cropping, click **✅ Use cropped photo** in the editor above, wait for the ✅ Uploaded confirmation, then click the button below.")
            upload_url = st.text_input(
                "Paste the uploaded photo URL here (auto-filled after upload on supported browsers)",
                key=f"{form_key_prefix}_crop_url_input",
                placeholder="https://res.cloudinary.com/…",
            )
            if st.button("✅ Confirm cropped photo", key=f"{form_key_prefix}_confirm_crop"):
                url = upload_url.strip()
                if url.startswith("https://res.cloudinary.com"):
                    st.session_state[f"{form_key_prefix}_image_override"] = url
                    st.session_state.pop("pending_image_bytes", None)
                    st.rerun()
                else:
                    st.error("Please paste the Cloudinary URL from the editor above.")

    # --------------------------------------------------------------- replace
    with replace_tab:
        replacement = st.file_uploader(
            "Upload a replacement photo",
            type=["png", "jpg", "jpeg", "gif", "webp"],
            key=f"{form_key_prefix}_replace_uploader",
        )
        if replacement:
            st.image(replacement, caption="New photo preview", use_container_width=True)
            if st.button("✅ Use this photo", key=f"{form_key_prefix}_use_replace", use_container_width=True):
                with st.spinner("Uploading photo…"):
                    try:
                        url = save_uploaded_image(replacement)
                        st.session_state[f"{form_key_prefix}_image_override"] = url
                        st.session_state.pop("pending_image_bytes", None)
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Upload failed: {exc}")

    override = st.session_state.get(f"{form_key_prefix}_image_override")
    if override:
        st.success("✅ Photo confirmed — it will be saved with the recipe.")

    return override


# ---------------------------------------------------------------------------
# Shared form fields
# ---------------------------------------------------------------------------

def _render_recipe_fields(
    *,
    prefill: dict,
    data: dict,
    form_key: str,
    submit_label: str,
    uploader_label: str,
    include_cancel: bool,
) -> tuple[bool, bool, dict]:
    """Render shared recipe form fields and return submission state + raw values."""

    ###
    # Image editor (outside the st.form so buttons work)
    ###
    image_override = _render_image_editor(form_key)
    effective_image = (
        image_override
        or st.session_state.get(f"{form_key}_image_override")
        or prefill.get("image", "")
    )

    st.divider()

    ###
    # Folder
    ###
    folder_options = data["folders"].copy() if data.get("folders") else []
    folder_options.append("Create new folder...")

    default_folder = prefill.get("folder", "")
    if default_folder in folder_options:
        default_idx = folder_options.index(default_folder)
    else:
        default_idx = None

    selected_dropdown_folder = st.selectbox(
        "Folder *",
        folder_options,
        index=default_idx,
        placeholder="Choose a folder...",
        key="folder_selectbox",
    )
    final_folder_name = ""

    if selected_dropdown_folder == "Create new folder...":
        new_folder_name = st.text_input(
            "Enter New Folder Name *",
            placeholder="e.g., Breakfast, Italian, etc.",
            key="new_folder_input"
        )
        final_folder_name = new_folder_name.strip() if isinstance(new_folder_name, str) else ""
    else:
        final_folder_name = selected_dropdown_folder if selected_dropdown_folder else ""

    with st.form(form_key):
        name = st.text_input("Recipe Name *", value=prefill.get("name", ""))
        description = st.text_area("Description", value=prefill.get("description", ""), height=80)
        image = st.text_input(
            "Image URL",
            value=effective_image,
            placeholder="https://example.com/recipe-image.jpg",
            help="Paste a URL here, or use the crop/replace tool above.",
        )

        col1, col2, col3 = st.columns(3)
        servings = col1.text_input("Servings", value=prefill.get("servings", ""))
        prep_time = col2.text_input("Prep Time", value=prefill.get("prep_time", ""), placeholder="e.g. 15 minutes")
        cook_time = col3.text_input("Cook Time", value=prefill.get("cook_time", ""), placeholder="e.g. 30 minutes")

        ingredients = st.text_area(
            "Ingredients (one per line) *",
            value=prefill.get("ingredients", ""),
            height=150,
            help="Fractions are supported (for example 1/2 cup or 1 1/2 tsp).",
        )
        instructions = st.text_area(
            "Instructions *",
            value=prefill.get("instructions", ""),
            height=200,
        )
        notes = st.text_area("Notes / Tips", value=prefill.get("notes", ""), height=100, placeholder="Storage info, substitutions, etc.")
        source_url = st.text_input("Source URL (optional)", value=prefill.get("source_url", ""))
        tags_input = st.text_input(
            "Tags (comma-separated) - e.g. soup, crock pot, sheet pan, bowl",
            value=", ".join(prefill.get("tags", [])),
            placeholder="e.g. soup, quick, vegetarian",
        )

        cancelled = False
        if include_cancel:
            col_save, col_cancel = st.columns(2)
            with col_save:
                submitted = st.form_submit_button(submit_label, width="stretch")
            with col_cancel:
                cancelled = st.form_submit_button("❌ Cancel", width="stretch")
        else:
            submitted = st.form_submit_button(submit_label, width="stretch")

    values = {
        "name": name,
        "description": description,
        "image": image,
        "folder": final_folder_name,
        "servings": servings,
        "prep_time": prep_time,
        "cook_time": cook_time,
        "ingredients": ingredients,
        "instructions": instructions,
        "notes": notes,
        "source_url": source_url,
        "tags_input": tags_input,
    }
    return submitted, cancelled, values


def _prepare_recipe_payload(values: dict, *, folder_error_message: str) -> tuple[dict | None, list[str]]:
    """Normalize and validate form values, returning payload + list of validation errors."""
    name_clean = values["name"].strip() if isinstance(values["name"], str) else ""
    description_clean = values["description"].strip() if isinstance(values["description"], str) else ""
    image_clean = values["image"].strip() if isinstance(values["image"], str) else ""
    servings_clean = values["servings"].strip() if isinstance(values["servings"], str) else ""
    prep_time_clean = values["prep_time"].strip() if isinstance(values["prep_time"], str) else ""
    cook_time_clean = values["cook_time"].strip() if isinstance(values["cook_time"], str) else ""
    ingredients_clean = normalize_ingredient_input(values["ingredients"].strip()) if isinstance(values["ingredients"], str) else ""
    instructions_clean = values["instructions"].strip() if isinstance(values["instructions"], str) else ""
    notes_clean = values["notes"].strip() if isinstance(values.get("notes"), str) else ""
    source_url_clean = values["source_url"].strip() if isinstance(values["source_url"], str) else ""
    tags_clean = [tag.strip().lower() for tag in values["tags_input"].split(",") if tag.strip()] if isinstance(values["tags_input"], str) else []

    errors = []
    if not name_clean:
        errors.append("Recipe Name is required.")
    if not ingredients_clean:
        errors.append("Ingredients are required.")
    if not instructions_clean:
        errors.append("Instructions are required.")
    if not values["folder"]:
        errors.append(folder_error_message)

    payload = {
        "name": name_clean,
        "description": description_clean,
        "image": image_clean,
        "folder": values["folder"],
        "servings": servings_clean,
        "prep_time": prep_time_clean,
        "cook_time": cook_time_clean,
        "ingredients": ingredients_clean,
        "notes": notes_clean,
        "instructions": instructions_clean,
        "source_url": source_url_clean,
        "tags": tags_clean,
    }
    return payload, errors


# ---------------------------------------------------------------------------
# Add recipe page
# ---------------------------------------------------------------------------

def show_add_recipe(data: dict) -> None:
    """Form to add a new recipe (manual or via URL)."""
    st.title("Add New Recipe")

    in_queue = bool(st.session_state.get("image_import_active", False))

    if not in_queue:
        method = st.radio(
            "How would you like to add the recipe?",
            ["Enter details manually", "Import from a website URL", "Import from images"],
            horizontal=True,
        )
    else:
        method = "Import from images"
        extracted_total = st.session_state.get("extracted_total", [])
        remaining_queue = st.session_state.get("recipe_queue", [])
        if extracted_total:
            current_idx = len(extracted_total) - len(remaining_queue)
            st.info(f"Reviewing recipe {current_idx} of {len(extracted_total)}")

    prefill: dict = st.session_state.get("prefill", {})

    if method == "Import from a website URL" and not in_queue:
        url_input = st.text_input("Recipe URL", placeholder="https://www.example.com/recipe/...")
        if st.button("Fetch Recipe"):
            if not url_input.strip():
                st.error("Please enter a URL.")
            else:
                with st.spinner("Fetching recipe from the website…"):
                    try:
                        prefill = scrape_recipe_from_url(url_input.strip())
                        st.success("Recipe details fetched! Review and save below.")
                        st.session_state.prefill = prefill
                        st.session_state.pop("pending_image_bytes", None)
                    except ValueError as exc:
                        st.error(f"⚠️ {exc}")
                        st.session_state.prefill = {}
        prefill = st.session_state.get("prefill", {})

    elif method == "Import from images" and not in_queue:
        recipe_images = st.file_uploader(
            "Upload all recipe photos (this can be for one or multiple recipes).\nSupported formats: PNG, JPG, JPEG, GIF, WEBP.",
            type=["png", "jpg", "jpeg", "gif", "webp"],
            accept_multiple_files=True,
            key="recipe_multi_uploader",
            help="Upload one or multiple images. You can group them below.",
        )

        if recipe_images:
            st.divider()
            st.subheader("Group Your Images")
            st.write("Assign each image to a recipe. By default, each image is processed as a separate recipe.")

            group_options = [f"Recipe {i+1}" for i in range(len(recipe_images))] + ["Ignore/Discard"]
            image_groups = {option: [] for option in group_options}

            cols = st.columns(3)
            for idx, img_file in enumerate(recipe_images):
                with cols[idx % 3]:
                    st.image(img_file, width="stretch")
                    assigned_group = st.selectbox(
                        f"Assign {img_file.name}",
                        options=group_options,
                        index=idx,
                        key=f"assign_{idx}_{img_file.name}"
                    )
                    image_groups[assigned_group].append(img_file)

            if st.button("Extract Assigned Recipes"):
                valid_groups = {
                    name: files for name, files in image_groups.items()
                    if name != "Ignore/Discard" and len(files) > 0
                }

                if not valid_groups:
                    st.warning("No images assigned to recipes!")
                else:
                    with st.spinner(f"Extracting {len(valid_groups)} recipe(s) from your images..."):
                        all_extracted_recipes = []
                        all_pending_bytes: list[bytes | None] = []

                        for group_name, files_in_group in valid_groups.items():
                            try:
                                image_bytes_list = [bytes(f.getbuffer()) for f in files_in_group]
                                extracted_data = scrape_recipes_from_images(image_bytes_list, combine=True)

                                if extracted_data:
                                    first_image_bytes = bytes(files_in_group[0].getbuffer())
                                    extracted_data[0]["image"] = ""
                                    all_extracted_recipes.extend(extracted_data)
                                    all_pending_bytes.append(first_image_bytes)
                            except ValueError as exc:
                                st.error(f"Failed to process {group_name}: {exc}")

                        if all_extracted_recipes:
                            st.session_state.image_import_active = True
                            st.session_state.recipe_queue = all_extracted_recipes
                            st.session_state.extracted_total = all_extracted_recipes.copy()
                            st.session_state.pending_bytes_queue = all_pending_bytes
                            st.session_state.prefill = st.session_state.recipe_queue.pop(0)
                            first_bytes = st.session_state.pending_bytes_queue.pop(0) if st.session_state.pending_bytes_queue else None
                            st.session_state.pending_image_bytes = first_bytes
                            st.session_state.pop("recipe_form_image_override", None)
                            st.success(f"Successfully extracted {len(all_extracted_recipes)} recipe(s)!")
                            st.rerun()

    st.divider()
    st.subheader("Recipe Details")

    submitted, _, values = _render_recipe_fields(
        prefill=prefill,
        data=data,
        form_key="recipe_form",
        submit_label="💾 Save Recipe",
        uploader_label="",
        include_cancel=False,
    )

    if submitted:
        # If pending bytes remain (user skipped the crop editor), upload now
        if st.session_state.get("pending_image_bytes") and not values["image"]:
            try:
                class _Fakefile:
                    def __init__(self, d): self._d = d
                    def getvalue(self): return self._d
                values["image"] = save_uploaded_image(_Fakefile(st.session_state["pending_image_bytes"]))
            except Exception:
                pass

        recipe, errors = _prepare_recipe_payload(
            values,
            folder_error_message="Please create a folder before adding a recipe.",
        )

        if errors:
            for err in errors:
                st.error(err)
        else:
            assert recipe is not None
            data["recipes"].append(recipe)
            refresh_folders(data)
            save_data(data)
            st.success(f"✅ '{recipe['name']}' saved to '{recipe['folder']}'!")

            if "recipe_queue" in st.session_state and len(st.session_state.recipe_queue) > 0:
                st.session_state.prefill = st.session_state.recipe_queue.pop(0)
                pending_q = st.session_state.get("pending_bytes_queue", [])
                next_bytes = pending_q.pop(0) if pending_q else None
                st.session_state.pending_bytes_queue = pending_q
                st.session_state.pending_image_bytes = next_bytes
                st.session_state.pop("recipe_form_image_override", None)
                st.rerun()
            else:
                st.session_state.prefill = {}
                st.session_state.pop("recipe_queue", None)
                st.session_state.pop("extracted_total", None)
                st.session_state.pop("image_import_active", None)
                st.session_state.pop("pending_image_bytes", None)
                st.session_state.pop("pending_bytes_queue", None)
                st.session_state.pop("recipe_form_image_override", None)
                st.session_state.page = "browse"
                st.session_state.selected_folder = recipe["folder"]
                st.rerun()


# ---------------------------------------------------------------------------
# Edit recipe page
# ---------------------------------------------------------------------------

def show_edit_recipe(data: dict) -> None:
    """Form to edit an existing recipe."""
    st.title("✏️ Edit Recipe")

    recipe_idx = st.session_state.get("edit_recipe_index", -1)
    if recipe_idx < 0 or recipe_idx >= len(data["recipes"]):
        st.error("Recipe not found.")
        return

    recipe = data["recipes"][recipe_idx]
    prefill = recipe.copy()

    st.divider()
    st.subheader("Recipe Details")

    submitted, cancelled, values = _render_recipe_fields(
        prefill=prefill,
        data=data,
        form_key="edit_recipe_form",
        submit_label="💾 Save Changes",
        uploader_label="Or upload a new image file (will be securely hosted and saved to the recipe)",
        include_cancel=True,
    )

    if cancelled:
        st.session_state.pop("edit_recipe_form_image_override", None)
        st.session_state.pop("pending_image_bytes", None)
        st.session_state.page = "recipe"
        st.rerun()

    if submitted:
        updated_recipe, errors = _prepare_recipe_payload(
            values,
            folder_error_message="Please create a folder before saving a recipe.",
        )

        if errors:
            for err in errors:
                st.error(err)
        else:
            assert updated_recipe is not None
            data["recipes"][recipe_idx] = updated_recipe
            refresh_folders(data)
            save_data(data)
            st.success(f"✅ '{updated_recipe['name']}' updated!")
            st.session_state.pop("edit_recipe_form_image_override", None)
            st.session_state.pop("pending_image_bytes", None)
            st.session_state.page = "browse"
            st.session_state.selected_folder = updated_recipe["folder"]
            st.session_state.pop("edit_recipe_index", None)
            st.query_params.clear()
            st.query_params["page"] = "browse"
            st.query_params["folder"] = updated_recipe["folder"]
            st.rerun()