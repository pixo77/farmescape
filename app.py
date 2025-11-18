import streamlit as st
import requests
from PIL import Image
import base64
import json
import time

# ======================
# Configuration
# ======================
API_KEY = "v2R03cHaSEnyG13BKDqZvT2IKLpHY8uV57yVAvqqaaTP9ARmxy"  # 🔒 Replace with your valid Plant.id API key

# Plant.id (Kindwise) API URLs
IDENTIFICATION_URL = "https://api.plant.id/v3/identification"
HEALTH_ASSESSMENT_URL = "https://api.plant.id/v3/health_assessment"

MAX_RETRIES = 3
RETRY_DELAY = 2  # seconds

# ======================
# Function to detect plant
# ======================
def detect_plant(image_file, check_health=True):
    """
    Detects plant species and optionally checks for diseases.
    """
    try:
        image_file.seek(0)
        image_bytes = image_file.read()

        if len(image_bytes) > 10 * 1024 * 1024:
            return {"error": "Image file too large. Please upload an image smaller than 10MB."}

        encoded_image = base64.b64encode(image_bytes).decode("utf-8")

        headers = {
            "Api-Key": API_KEY,
            "Content-Type": "application/json"
        }

        payload = {"images": [encoded_image]}
        params = {"details": "common_names,url,taxonomy,wiki_description"}

        results = {}

        # ----- Identification -----
        for attempt in range(MAX_RETRIES):
            try:
                response = requests.post(
                    IDENTIFICATION_URL,
                    headers=headers,
                    json=payload,
                    params=params,
                    timeout=30
                )

                # ✅ Accept both 200 and 201 as success
                if response.status_code in [200, 201]:
                    data = response.json()
                    if data.get("status") in ["COMPLETED", "FINISHED", None]:
                        results['identification'] = data
                        break

                elif response.status_code == 401:
                    return {"error": "❌ Authentication Failed", "details": "Invalid or expired API key.", "code": 401}

                elif response.status_code == 429:
                    return {"error": "⏱ Rate Limit Exceeded", "details": "Too many requests. Please wait and retry.", "code": 429}

                elif response.status_code == 400:
                    try:
                        error_data = response.json()
                        error_msg = error_data.get("message", error_data.get("detail", "Bad request"))
                    except json.JSONDecodeError:
                        error_msg = "Invalid request format"
                    return {"error": "❌ Invalid Request", "details": error_msg, "code": 400}

                elif response.status_code == 500:
                    if attempt < MAX_RETRIES - 1:
                        time.sleep(RETRY_DELAY)
                        continue
                    return {"error": "🔧 Server Error", "details": "API server error. Try again later.", "code": 500}

                else:
                    try:
                        error_data = response.json()
                        error_message = error_data.get("detail", error_data.get("message", response.text))
                    except json.JSONDecodeError:
                        error_message = response.text[:200]
                    return {"error": f"❌ Identification API Error (Status {response.status_code})", "details": error_message, "code": response.status_code}

            except requests.exceptions.Timeout:
                if attempt < MAX_RETRIES - 1:
                    time.sleep(RETRY_DELAY)
                    continue
                return {"error": "⏱ Request Timeout", "details": "The API took too long to respond."}

            except requests.exceptions.ConnectionError as e:
                if attempt < MAX_RETRIES - 1:
                    time.sleep(RETRY_DELAY)
                    continue
                return {"error": "🌐 Network Error", "details": f"Could not connect to API.\n\nError: {str(e)}"}

        # ----- Health Assessment -----
        if check_health:
            health_params = {"details": "description,treatment,cause"}
            for attempt in range(MAX_RETRIES):
                try:
                    health_response = requests.post(
                        HEALTH_ASSESSMENT_URL,
                        headers=headers,
                        json=payload,
                        params=health_params,
                        timeout=30
                    )

                    if health_response.status_code in [200, 201]:
                        results['health'] = health_response.json()
                        break
                    elif health_response.status_code in [401, 429, 400, 500]:
                        results['health_error'] = f"Health assessment failed (status {health_response.status_code})"
                        break
                    else:
                        if attempt < MAX_RETRIES - 1:
                            time.sleep(RETRY_DELAY)
                            continue
                        results['health_error'] = f"Health assessment failed (status {health_response.status_code})"
                        break

                except requests.exceptions.Timeout:
                    if attempt < MAX_RETRIES - 1:
                        time.sleep(RETRY_DELAY)
                        continue
                    results['health_error'] = "Health assessment timed out"
                    break

                except requests.exceptions.ConnectionError:
                    if attempt < MAX_RETRIES - 1:
                        time.sleep(RETRY_DELAY)
                        continue
                    results['health_error'] = "Could not connect for health assessment"
                    break

        return results if results else {"error": "❌ Request Failed", "details": f"Failed after {MAX_RETRIES} attempts."}

    except Exception as e:
        return {"error": "⚠ Unexpected Error", "details": str(e)}

# ======================
# Streamlit App
# ======================
def main():
    st.set_page_config(page_title="🌿 Crop Health Detector", page_icon="🌱")
    st.title("🌿 Crop Identification & Disease Detection")
    st.markdown("Upload an image of a plant leaf to identify the species and detect any diseases.")

    uploaded_file = st.file_uploader("Upload a leaf image", type=["jpg", "jpeg", "png"])

    if uploaded_file is not None:
        try:
            image = Image.open(uploaded_file)
            st.image(image, caption="Uploaded Image", use_container_width=True)
        except Exception as e:
            st.error(f"❌ Could not open image: {str(e)}")
            return

        if st.button("Analyze Crop", type="primary"):
            if not API_KEY or API_KEY == "YOUR_API_KEY_HERE":
                st.error("❌ API Key not configured. Please set your key at the top of the script.")
                return

            with st.spinner("🔍 Analyzing image..."):
                result = detect_plant(uploaded_file)

            if "error" in result:
                st.error(f"{result['error']}")
                if "details" in result:
                    st.warning(result["details"])
            else:
                st.success("✅ Analysis Complete!")

                identification = result.get('identification', {})
                classification = identification.get("result", {}).get("classification", {}).get("suggestions", [])

                health_data = result.get('health', {})
                health_result = health_data.get("result", {})
                diseases = health_result.get("disease", {}).get("suggestions", [])

                # --- Plant Identification ---
                if classification:
                    st.header("🔬 Plant Identification")
                    for idx, plant in enumerate(classification[:3], 1):
                        name = plant.get("name", "Unknown")
                        probability = plant.get("probability", 0)
                        st.markdown(f"{idx}. {name}** — *{probability*100:.2f}% confidence*")

                        details = plant.get("details", {})
                        if details:
                            common_names = details.get("common_names", [])
                            if common_names:
                                st.markdown(f"> *Common names:* {', '.join(common_names)}")
                            taxonomy = details.get("taxonomy", {})
                            if taxonomy:
                                st.markdown(f"> *Family:* {taxonomy.get('family', '')}")

                            wiki = details.get("wiki_description", {})
                            if wiki:
                                st.markdown(f"Description: {wiki.get('value', '')}")

                        st.markdown("---")

                # --- Disease Detection ---
                if diseases:
                    st.header("🦠 Health Assessment")
                    st.subheader("Detected Issues:")
                    for disease in diseases[:3]:
                        disease_name = disease.get("name", "Unknown Issue")
                        disease_prob = disease.get("probability", 0)
                        with st.expander(f"⚠ {disease_name} ({disease_prob*100:.2f}% probability)"):
                            details = disease.get("details", {})
                            desc = details.get("description") or details.get("wiki_description", {}).get("value", "No description")
                            st.info(desc)
                            if "treatment" in details:
                                st.warning(f"*Treatment:* {details['treatment']}")
                else:
                    st.success("✅ The plant appears healthy!")

if __name__ == "__main__":
    main()