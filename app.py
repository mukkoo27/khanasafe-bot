import base64
import io
import json
import re
from datetime import date

import requests
import streamlit as st
from gtts import gTTS
from PIL import Image

st.set_page_config(page_title="KhanaSafe Bot", page_icon="🥗", layout="centered")
st.title("🥗 KhanaSafe Bot")

# API Key: pehle Secrets se, nahi to input box se
try:
    api_key = st.secrets.get("GEMINI_API_KEY", "")
except Exception:
    api_key = ""
if not api_key:
    api_key = st.text_input("Apni Gemini API Key daalo", type="password")

# Shared Profile (dono windows me kaam aayega)
st.header("Tumhari Health Profile")
c1, c2 = st.columns(2)
with c1:
    diet = st.selectbox("Khana type", ["Veg", "Non-Veg", "Jain", "Vegan"])
    age_group = st.selectbox(
        "Age group",
        ["Bachha (5-12)", "Teen (13-19)", "Adult (20-50)", "Buzurg (50+)"],
    )
with c2:
    allergies = st.multiselect(
        "Allergy kis se hai?",
        [
            "Doodh/Milk",
            "Moongphali/Peanut",
            "Gluten/Atta",
            "Soya",
            "Anda/Egg",
            "Machli/Fish",
            "Til/Sesame",
            "Sarso/Mustard",
            "Koi nahi",
        ],
    )
    conditions = st.multiselect(
        "Bimari / condition?",
        [
            "Fever / Viral",
            "Cold / Sore Throat",
            "Gas / Acidity / Reflux",
            "Stomach Ache",
            "Headache",
            "Choking / Swallowing Trouble",
            "Diabetes/Sugar",
            "BP High",
            "Thyroid",
            "Kidney Problem",
            "Pregnant",
            "Koi nahi",
        ],
    )

if "Choking / Swallowing Trouble" in conditions:
    st.error(
        "🚨 EMERGENCY ALERT: Choking ya nigalne me dikkat ke waqt food app par bharosa na karein. "
        "Turant emergency help ya nearest hospital jayein."
    )

# 2 Windows Switcher
window = st.radio(
    "Kaunsi window kholni hai?",
    ["Window 1: Packet / Food Check", "Window 2: Kya Khayein Aaj?"],
    horizontal=True,
)


def compress_image_part(uploaded_file, max_side=1280):
    img = Image.open(uploaded_file).convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return {
        "inline_data": {
            "mime_type": "image/jpeg",
            "data": base64.b64encode(buf.getvalue()).decode(),
        }
    }


def extract_json(raw_text: str) -> dict:
    cleaned = re.sub(r"```json|```", "", raw_text).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))


def call_gemini(parts, schema):
    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"
    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": schema,
            "temperature": 0.25,
        },
    }
    r = requests.post(url, params={"key": api_key}, json=payload, timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"API error ({r.status_code}): {r.text[:300]}")
    raw_text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    return extract_json(raw_text)


def speak_hinglish(text: str):
    if not text:
        return
    st.info(text)
    try:
        buf = io.BytesIO()
        gTTS(text, lang="hi").write_to_fp(buf)
        st.audio(buf.getvalue(), format="audio/mp3")
    except Exception:
        st.caption("Audio playback abhi unavailable hai.")


st.divider()

# ==========================================
# WINDOW 1: PACKET / FOOD SAFETY CHECK
# ==========================================
if window == "Window 1: Packet / Food Check":
    st.subheader("🔍 Window 1: Packet / Food Safe Hai Ya Nahi?")
    category = st.selectbox(
        "Item type",
        ["Packaged Food", "Fruits & Vegetables", "Drinks / Tea / Kadha", "Homemade Dish"],
    )
    img1 = st.file_uploader("Ingredients / Item photo", type=["jpg", "jpeg", "png"])
    img2 = st.file_uploader("Expiry date wali side (optional)", type=["jpg", "jpeg", "png"])
    note = st.text_input("Extra note (optional)", placeholder="Jaise: subah ki chai, kachha ya ubala")

    if st.button("Check Karo", type="primary"):
        if not api_key:
            st.error("Pehle Gemini API key daalo.")
        elif not img1:
            st.error("Kam se kam ek photo upload karo.")
        else:
            schema = {
                "type": "OBJECT",
                "properties": {
                    "product_name": {"type": "STRING"},
                    "verdict": {"type": "STRING"},
                    "diet_match": {"type": "STRING"},
                    "expiry_date": {"type": "STRING"},
                    "expired": {"type": "STRING"},
                    "reasons": {"type": "ARRAY", "items": {"type": "STRING"}},
                    "safer_swap": {"type": "STRING"},
                    "voice_text": {"type": "STRING"},
                },
                "required": ["product_name", "verdict", "reasons", "voice_text"],
            }
            prompt = f"""
Tum ek food-safety assistant ho. Aaj ki date {date.today()} hai.
Category: {category}
Profile: Diet={diet}, Age={age_group}, Allergies={allergies}, Conditions={conditions}, Note={note or "None"}.
Rules:
- Allergy, expired/spoiled item, ya unclear label/expiry ho to verdict kabhi GREEN mat do.
- JSON only.
"""
            parts = [{"text": prompt}, compress_image_part(img1)]
            if img2:
                parts.append(compress_image_part(img2))

            with st.spinner("Check ho raha hai..."):
                try:
                    data = call_gemini(parts, schema)
                except Exception as e:
                    st.error(str(e))
                    st.stop()

            verdict = (data.get("verdict") or "YELLOW").upper()
            if verdict == "GREEN":
                st.success("🟢 KHA SAKTI HO")
            elif verdict == "RED":
                st.error("🔴 MAT KHAO")
            else:
                st.warning("🟡 DHYAAN SE / DOUBT HAI")

            st.write("**Item:**", data.get("product_name") or "Item")
            st.write("**Diet Match:**", data.get("diet_match") or "Unclear")
            st.write("**Expiry Date:**", data.get("expiry_date") or "Photo me dikhi nahi")
            st.write("**Expired:**", data.get("expired") or "Unknown")

            st.write("**Wajah:**")
            for r_item in data.get("reasons", []):
                st.write("-", r_item)
            if data.get("safer_swap"):
                st.write("**Behtar option:**", data["safer_swap"])
            speak_hinglish(data.get("voice_text", ""))

# ==========================================
# WINDOW 2: KYA KHAYEIN AAJ? (SUGGESTIONS)
# ==========================================
else:
    st.subheader("🍽️ Window 2: Kya Khayein Aaj? (Confusion / Bimari Guide)")
    needs = st.multiselect(
        "Aaj kaunsa nutrition / hydration chahiye?",
        [
            "Protein",
            "Fiber",
            "Complex Carbs",
            "Healthy Fats",
            "Vitamins",
            "Minerals (Iron/Calcium/Zinc)",
            "Hydrating Drinks",
        ],
        default=["Protein", "Hydrating Drinks"],
    )
    craving_note = st.text_input(
        "Mood ya situation (optional)",
        placeholder="Jaise: bukhar me kuch halka chahiye, gala dard, ya weight loss",
    )

    if st.button("Mere Liye List Banao", type="primary"):
        if not api_key:
            st.error("Pehle Gemini API key daalo.")
        else:
            schema = {
                "type": "OBJECT",
                "properties": {
                    "summary_for_today": {"type": "STRING"},
                    "sections": {
                        "type": "ARRAY",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "need_name": {"type": "STRING"},
                                "dishes_with_tips": {
                                    "type": "ARRAY",
                                    "items": {
                                        "type": "OBJECT",
                                        "properties": {
                                            "name": {"type": "STRING"},
                                            "prep_tip": {"type": "STRING"},
                                        },
                                        "required": ["name", "prep_tip"],
                                    },
                                },
                                "drinks": {"type": "ARRAY", "items": {"type": "STRING"}},
                            },
                            "required": ["need_name", "dishes_with_tips", "drinks"],
                        },
                    },
                    "avoid_today": {"type": "ARRAY", "items": {"type": "STRING"}},
                    "voice_text": {"type": "STRING"},
                },
                "required": ["summary_for_today", "sections", "avoid_today", "voice_text"],
            }
            selected_needs = needs or ["Protein", "Fiber", "Hydrating Drinks"]
            prompt = f"""
Tum ek clinical nutrition & meal-planning assistant ho. Aaj ki date {date.today()} hai.
Profile: Diet={diet}, Age={age_group}, Allergies={allergies}, Conditions={conditions}.
Needs: {selected_needs}.
Situation note: {craving_note or "None"}.
Rules:
- Har need ke liye age-appropriate Indian dishes do aur har dish ke saath 1-line preparation tip do (jaise: kam tel, ubla hua, bhaap me paka, soft/mashed).
- Hydrating drinks bhi do.
- Allergies aur bimari ke hisaab se avoid list bhi do.
- JSON only.
"""
            with st.spinner("Aaj ke options aur preparation tips taiyar ho rahe hain..."):
                try:
                    data = call_gemini([{"text": prompt}], schema)
                except Exception as e:
                    st.error(str(e))
                    st.stop()

            st.info(data.get("summary_for_today", ""))
            for sec in data.get("sections", []):
                st.markdown(f"### {sec.get('need_name', 'Nutrition')}")
                for dish in sec.get("dishes_with_tips", []):
                    name = dish.get("name", "Dish")
                    tip = dish.get("prep_tip", "")
                    st.write(f"- **{name}** — {tip}" if tip else f"- **{name}**")
                if sec.get("drinks"):
                    st.write("**Hydrating / Drinks:**", ", ".join(sec["drinks"]))

            if data.get("avoid_today"):
                st.markdown("### Aaj Kya Avoid Karein")
                for item in data["avoid_today"]:
                    st.write("-", item)

            speak_hinglish(data.get("voice_text", ""))

st.caption("Disclaimer: Ye educational tool hai; severe allergy, choking, ya serious bimari me doctor se sampark karein.")