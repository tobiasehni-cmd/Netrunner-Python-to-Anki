#!/usr/bin/env python3
"""
NetrunnerDB to Anki Converter - Final Fixed Version
"""

import json
import os
import sys
import requests
import genanki
from pathlib import Path

# ??? Configuration ???????????????????????????????????????????????

CACHE_DIR = Path("netrunner_cache")
CARDS_CACHE = CACHE_DIR / "cards.json"
PACKS_CACHE = CACHE_DIR / "packs.json"
IMAGES_DIR = CACHE_DIR / "images"
OUTPUT_DIR = Path("output")

API_BASE = "https://netrunnerdb.com/api/2.0/public"

# Packs to download
TARGET_PACK_CODES = ["sg"]

# ??? Helper Functions ???????????????????????????????????????????

def ensure_dirs():
    CACHE_DIR.mkdir(exist_ok=True)
    IMAGES_DIR.mkdir(exist_ok=True)
    OUTPUT_DIR.mkdir(exist_ok=True)

def extract_pack_list(raw_data):
    """
    Extracts the list of pack dictionaries from the API response.
    Handles the nested {'data': [...]} structure.
    """
    if isinstance(raw_data, list):
        return raw_data
    
    if isinstance(raw_data, dict):
        # Check for 'data' key
        if 'data' in raw_data:
            data_content = raw_data['data']
            if isinstance(data_content, list):
                return data_content
            elif isinstance(data_content, dict):
                # Single item
                return [data_content]
        
        # Fallback: check if the dict itself has 'code'
        if 'code' in raw_data:
            return [raw_data]
    
    return []

def fetch_pack_details(pack_code):
    """Fetch details for a single pack."""
    url = f"{API_BASE}/pack/{pack_code}"
    try:
        resp = requests.get(url)
        resp.raise_for_status()
        raw_data = resp.json()
        
        packs = extract_pack_list(raw_data)
        if not packs:
            print(f"  Warning: No pack data found for {pack_code}")
            return None
        
        # Should be a list of 1 item
        return packs[0]

    except Exception as e:
        print(f"  Error fetching pack {pack_code}: {e}")
        return None

def fetch_all_packs():
    """Fetch all pack codes, then fetch details for each."""
    cache_path = PACKS_CACHE
    
    # Try loading cache
    if cache_path.exists():
        print(f"Loading cached packs from {cache_path}")
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                # If it's a list of dicts, return it
                if isinstance(data, list) and len(data) > 0 and isinstance(data[0], dict):
                    return data
                # If it's the old broken format (wrapper), try to fix it
                elif isinstance(data, dict) and 'data' in data:
                    fixed_list = extract_pack_list(data)
                    if fixed_list:
                        print("  Detected old cache format. Fixing...")
                        # Save the fixed version
                        with open(cache_path, "w", encoding="utf-8") as f:
                            json.dump(fixed_list, f, indent=2, ensure_ascii=False)
                        return fixed_list
        except Exception as e:
            print(f"  Cache load failed: {e}")

    # Fetch pack codes list
    print("Fetching pack codes from NetrunnerDB...")
    try:
        codes_resp = requests.get(f"{API_BASE}/packs")
        codes_resp.raise_for_status()
        pack_codes_raw = codes_resp.json()
        
        # Normalize codes list
        pack_codes = extract_pack_list(pack_codes_raw)
        
        # If still strings, assume it's a flat list
        if isinstance(pack_codes, list) and len(pack_codes) > 0 and isinstance(pack_codes[0], str):
            pass # Keep as is
        elif isinstance(pack_codes, list) and len(pack_codes) > 0 and isinstance(pack_codes[0], dict):
            # Already objects? Return them
            return pack_codes
        else:
            # Fallback: try to get codes from keys if it's a dict
            if isinstance(pack_codes_raw, dict):
                pack_codes = list(pack_codes_raw.keys())
            else:
                pack_codes = []

    except Exception as e:
        print(f"  Error fetching pack codes: {e}")
        pack_codes = TARGET_PACK_CODES # Fallback to targets

    # Fetch details for target packs only
    print(f"Fetching details for target packs: {TARGET_PACK_CODES}")
    packs = []
    for code in TARGET_PACK_CODES:
        # Check if code is in the list (either as string or dict key)
        is_valid = False
        if isinstance(code, str):
            if code in pack_codes:
                is_valid = True
            elif isinstance(pack_codes[0], dict) and any(p.get('code') == code for p in pack_codes):
                is_valid = True
        
        if is_valid:
            details = fetch_pack_details(code)
            if details:
                packs.append(details)
        else:
            print(f"  Skipping {code} (not in list)")

    # Save to cache (ONLY the list of dicts, not the wrapper)
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(packs, f, indent=2, ensure_ascii=False)
    print(f"Cached {len(packs)} packs to {cache_path}")
    
    return packs

def fetch_all_cards():
    """Fetch all cards from API."""
    cache_path = CARDS_CACHE
    
    if cache_path.exists():
        print(f"Loading cached cards from {cache_path}")
        with open(cache_path, "r", encoding="utf-8") as f:
            return json.load(f)

    print("Fetching all cards from NetrunnerDB...")
    try:
        response = requests.get(f"{API_BASE}/cards")
        response.raise_for_status()
        cards_raw = response.json()
        cards = extract_pack_list(cards_raw) # Reuse logic
        
        if not cards:
            raise ValueError("No cards found in response")
            
    except Exception as e:
        print(f"  Error fetching cards: {e}")
        return []

    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(cards, f, indent=2, ensure_ascii=False)
    print(f"Cached {len(cards)} cards to {cache_path}")
    
    return cards

def download_image(card_code, image_url, force=False):
    filename = f"{card_code}.png"
    filepath = IMAGES_DIR / filename

    if filepath.exists() and not force:
        return filename

    if not image_url:
        return None

    try:
        resp = requests.get(image_url, timeout=30)
        resp.raise_for_status()
        with open(filepath, "wb") as f:
            f.write(resp.content)
        return filename
    except requests.RequestException as e:
        print(f"  Warning: Failed to download image for {card_code}: {e}")
        return None

# ??? Anki Generation ????????????????????????????????????????????

NETRUNNER_MODEL_ID = 1709402984
NETRUNNER_DECK_ID = 1842830175

def create_netrunner_model():
    return genanki.Model(
        NETRUNNER_MODEL_ID,
        "Netrunner Card",
        fields=[
            {"name": "Title"},
            {"name": "CardType"},
            {"name": "Faction"},
            {"name": "Side"},
            {"name": "Cost"},
            {"name": "RulesText"},
            {"name": "FlavorText"},
            {"name": "Image"},
            {"name": "Keywords"},
        ],
        templates=[
            {
                "name": "Card Front ? Back",
                "qfmt": '<div style="text-align:center;"><h2>{{Title}}</h2>{{Image}}</div>',
                "afmt": (
                    '<div style="text-align:center;"><h2>{{Title}}</h2>{{Image}}<hr id="answer">'
                    "<p><b>Side:</b> {{Side}} ? <b>Type:</b> {{CardType}}</p>"
                    "{{#Keywords}}<p><b>Keywords:</b> {{Keywords}}</p>{{/Keywords}}"
                    "<p><b>Faction:</b> {{Faction}}</p>"
                    "{{#Cost}}<p><b>Cost:</b> {{Cost}}</p>{{/Cost}}"
                    "<p><b>Text:</b> {{RulesText}}</p>"
                    "{{#FlavorText}}<p><i>{{FlavorText}}</i></p>{{/FlavorText}}</div>"
                ),
            },
            {
                "name": "Text ? Card (reverse)",
                "qfmt": (
                    "<div><p><b>Side:</b> {{Side}}</p><p><b>Type:</b> {{CardType}}</p>"
                    "<p><b>Faction:</b> {{Faction}}</p><p><b>Text:</b> {{RulesText}}</p>"
                    "<p>What card is this?</p></div>"
                ),
                "afmt": (
                    "<div><p><b>Side:</b> {{Side}}</p><p><b>Type:</b> {{CardType}}</p>"
                    "<p><b>Faction:</b> {{Faction}}</p><p><b>Text:</b> {{RulesText}}</p>"
                    '<hr id="answer"><h2>{{Title}}</h2>{{Image}}'
                    "{{#Cost}}<p><b>Cost:</b> {{Cost}}</p>{{/Cost}}"
                    "{{#FlavorText}}<p><i>{{FlavorText}}</i></p>{{/FlavorText}}</div>"
                ),
            },
        ],
        css=".card { font-family: Arial, sans-serif; padding: 20px; max-width: 500px; margin: auto; } h2 { color: #333; margin-bottom: 10px; } img { max-width: 300px; border-radius: 8px; } hr { margin: 15px 0; }",
    )

def build_deck_for_pack(pack_code, pack_name, cards, model):
    deck_id = NETRUNNER_DECK_ID + hash(pack_code) % 100000
    deck = genanki.Deck(deck_id, f"Netrunner::{pack_name}")

    pack_cards = [c for c in cards if c.get("pack_code") == pack_code]
    media_files = []

    print(f"  Processing {len(pack_cards)} cards from {pack_name}...")

    for i, card in enumerate(pack_cards, 1):
        if i % 50 == 0:
            print(f"    {i}/{len(pack_cards)}...")
        
        image_url = card.get("image_url", "")
        image_file = download_image(card.get("code", ""), image_url)
        if image_file:
            media_files.append(str(IMAGES_DIR / image_file))
            image_html = f'<img src="{image_file}">'
        else:
            image_html = ""

        subtype = card.get("subtype_code", [])
        keywords = ", ".join(subtype) if isinstance(subtype, list) else str(subtype)

        note = genanki.Note(
            model=model,
            fields=[
                card.get("title", ""),
                card.get("type_code", ""),
                card.get("faction_code", ""),
                card.get("side_code", ""),
                str(card.get("cost", "")) if card.get("cost") is not None else "",
                card.get("text", ""),
                card.get("flavor", ""),
                image_html,
                keywords,
            ],
            tags=[
                f"netrunner::{pack_code}",
                f"netrunner::faction::{card.get('faction_code', '')}",
                f"netrunner::type::{card.get('type_code', '')}",
                f"netrunner::side::{card.get('side_code', '')}",
            ],
        )
        deck.add_note(note)

    return deck, media_files

# ??? Main Flow ??????????????????????????????????????????????????

def main():
    ensure_dirs()

    print("Fetching data from NetrunnerDB...")
    all_packs = fetch_all_packs()
    all_cards = fetch_all_cards()

    if not all_packs:
        print("Error: No packs loaded. Check API response.")
        return

    # Debug: Print first pack structure
    print(f"\nDebug: Loaded {len(all_packs)} packs.")
    if all_packs:
        print(f"  First pack keys: {list(all_packs[0].keys()) if isinstance(all_packs[0], dict) else 'Not a dict'}")

    # Create pack lookup
    pack_lookup = {}
    for p in all_packs:
        if isinstance(p, dict) and "code" in p:
            pack_lookup[p["code"]] = p
        else:
            print(f"  Warning: Skipping malformed pack entry: {p}")

    # Validate target packs
    valid_packs = []
    for pack_code in TARGET_PACK_CODES:
        if pack_code in pack_lookup:
            valid_packs.append(pack_code)
        else:
            print(f"Warning: Pack '{pack_code}' not found in lookup. Available: {list(pack_lookup.keys())}")

    if not valid_packs:
        print("Error: No valid packs found.")
        return

    print(f"\nDownloading cards from: {', '.join(valid_packs)}")

    model = create_netrunner_model()
    all_decks = []
    all_media = []

    for pack_code in valid_packs:
        pack_info = pack_lookup[pack_code]
        pack_name = pack_info.get("name", pack_code)
        
        print(f"\nBuilding deck for: {pack_name}...")
        deck, media = build_deck_for_pack(pack_code, pack_name, all_cards, model)
        all_decks.append(deck)
        all_media.extend(media)

    all_media = list(set(all_media))

    output_file = OUTPUT_DIR / "netrunner_flashcards.apkg"
    print(f"\nWriting {output_file}...")
    package = genanki.Package(all_decks)
    if all_media:
        package.media_files = all_media
    package.write_to_file(str(output_file))

    total_notes = sum(len(d.notes) for d in all_decks)
    print(f"\n? Done! Created {output_file}")
    print(f"  {total_notes} cards across {len(all_decks)} deck(s)")
    print(f"  {len(all_media)} images included")
    print(f"\nImport this file in Anki via File ? Import")

if __name__ == "__main__":
    main()
