from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from config import settings


def extract_activity_name(message: str) -> tuple[str, str]:
    """Parse 'ActivityType : DisplayName: ...' from UiPath error messages."""
    match = re.match(r'^([^:]+?)\s*:\s*([^:]+?)\s*:', message)
    if match:
        return match.group(1).strip(), match.group(2).strip()
    return "", ""


def find_xaml_snippet(process_name: str, activity_type: str, display_name: str) -> str:
    project_dir = Path(settings.uipath_projects_dir) / process_name
    if not project_dir.exists():
        return ""

    snippets: list[str] = []

    for xaml_file in project_dir.rglob("*.xaml"):
        try:
            tree = ET.parse(xaml_file)
        except ET.ParseError:
            continue

        root = tree.getroot()
        for elem in root.iter():
            dn = elem.get("DisplayName", "")
            tag_local = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag

            # Remove spaces for tag comparison: "Excel Application Scope" → "ExcelApplicationScope"
            type_key = activity_type.replace(" ", "").lower() if activity_type else ""
            type_match = type_key and type_key in tag_local.lower()

            # Exact DisplayName match only — avoid catching parent sequences via substring
            exact_display = display_name and dn.lower() == display_name.lower()

            if type_match or exact_display:
                xml_text = ET.tostring(elem, encoding="unicode")
                snippets.append(f"File: {xaml_file.name}\n{xml_text[:2000]}")

        if len(snippets) >= 3:
            break

    return "\n\n---\n\n".join(snippets[:3])
