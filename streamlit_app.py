import streamlit as st
import requests
import zipfile
import io
import xml.etree.ElementTree as ET
import math
import pandas as pd
import unicodedata

# -------------------------
# Fonctions utilitaires
# -------------------------

def haversine(lat1, lon1, lat2, lon2):
    """Calcule distance en km entre deux points GPS (formule de Haversine)."""
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat / 2) ** 2 +
         math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) *
         math.sin(dlon / 2) ** 2)
    return 2 * R * math.asin(math.sqrt(a))

def normalize(text):
    """Met en majuscules et retire les accents."""
    if not text:
        return ""
    text = text.upper()
    text = ''.join(c for c in unicodedata.normalize('NFD', text)
                   if unicodedata.category(c) != 'Mn')
    return text

def load_data():
    """Télécharge le fichier ZIP open data carburants et retourne l'arbre XML."""
    url = "https://donnees.roulez-eco.fr/opendata/instantane"
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    z = zipfile.ZipFile(io.BytesIO(r.content))
    xml_name = z.namelist()[0]
    with z.open(xml_name) as f:
        tree = ET.parse(f)
    return tree

def parse_data(tree, fuel_type):
    """Extrait les prix d’un type de carburant donné depuis le XML."""
    root = tree.getroot()
    stations = []
    for pdv in root.findall("pdv"):
        try:
            lat = float(pdv.attrib.get("latitude", 0)) / 100000
            lon = float(pdv.attrib.get("longitude", 0)) / 100000
        except ValueError:
            lat = float(pdv.attrib.get("latitude", 0))
            lon = float(pdv.attrib.get("longitude", 0))
        cp = pdv.attrib.get("cp", "")
        ville_element = pdv.find("ville")
        ville = ville_element.text if ville_element is not None else ""
        id_station = pdv.attrib.get("id", "")
        for prix in pdv.findall("prix"):
            carburant = prix.attrib.get("nom")
            valeur = prix.attrib.get("valeur")
            if carburant == fuel_type and valeur is not None:
                stations.append({
                    "id": id_station,
                    "cp": cp,
                    "ville": ville,
                    "latitude": lat,
                    "longitude": lon,
                    "carburant": carburant,
                    "prix": float(valeur.replace(",", "."))
                })
    df = pd.DataFrame(stations)
    df["ville_norm"] = df["ville"].apply(normalize)
    return df

# -------------------------
# Interface Streamlit
# -------------------------

st.title("⛽ Comparateur de prix carburants")

# Choix utilisateur
fuel_type = st.selectbox("Carburant", ["Gazole", "SP95", "SP98", "E10", "E85", "GPLc"])
# Changement ici: champ pour plusieurs codes postaux
search_cp_input = st.text_input("Vos codes postaux (séparés par des virgules)", "59380, 59190")
margin = st.number_input("Marge ajoutée (€/L)", value=0.03, format="%.2f")

if st.button("📊 Calculer"):
    st.write("Téléchargement des données officielles…")
    try:
        tree = load_data()
        df = parse_data(tree, fuel_type)

        if df.empty:
            st.warning("Aucune station trouvée dans les données.")
        else:
            # Traitement des codes postaux saisis
            # on supprime les espaces et on divise la chaîne en une liste
            search_cp_list = [cp.strip() for cp in search_cp_input.split(',')]
            
            # Changement ici: filtre sur plusieurs codes postaux
            df_cp = df[df["cp"].isin(search_cp_list)]

            if df_cp.empty:
                st.warning(f"Aucune station trouvée pour les codes postaux '{search_cp_input}'.")
            else:
                avg_price = df_cp["prix"].mean()
                my_price = round(avg_price + margin, 3)

                st.metric("Prix moyen", f"{avg_price:.3f} €/L")
                st.metric("Mon prix proposé", f"{my_price:.3f} €/L")

                st.map(df_cp[["latitude", "longitude"]])
                st.dataframe(df_cp.sort_values("prix"))
    except requests.exceptions.RequestException as e:
        st.error(f"Erreur de connexion lors du téléchargement des données: {e}. Vérifiez votre connexion internet.")
    except (zipfile.BadZipFile, ET.ParseError) as e:
        st.error(f"Erreur lors de la lecture du fichier de données. Le fichier est peut-être corrompu: {e}")