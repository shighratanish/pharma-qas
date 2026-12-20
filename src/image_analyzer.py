"""Product specifications and source-preserving visual inspection."""

import base64
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError
import pandas as pd
if __package__:
    from src.ai_client import AIClient, vision_model
else:
    from ai_client import AIClient, vision_model

DEFECT_SEVERITY = {
    "Broken Tablet": "High",
    "Cracked Capsule": "High",
    "Wrong Color": "Medium",
    "Deformed Shape": "Medium",
    "Packaging Damage": "High",
    "Contamination Indicator": "High",
    "Normal": "None",
}


def load_labels(csv_path):
    return pd.read_csv(csv_path, keep_default_na=False)


def lookup_label(df, image_filename):
    row = df[df["Image File"] == image_filename]
    if row.empty:
        return None
    row = row.iloc[0]
    return {
        "image_file": image_filename,
        "defect_type": row["Defect Type"],
        "severity": row["Severity"],
        "packaging_type": row["Packaging Type"],
        "status": "Defect Found" if row["Defect Type"] != "Normal" else "No Defect",
    }


def load_product_specs(csv_path):
    return pd.read_csv(csv_path, keep_default_na=False)


def prepare_image(data):
    """Validate the original bytes and create a bounded, correctly typed API image."""
    try:
        with Image.open(BytesIO(data), formats=["JPEG", "PNG"]) as original:
            if original.width * original.height > 24_000_000 or getattr(original, "n_frames", 1) != 1:
                raise ValueError("Use a single-frame JPEG or PNG with at most 24 megapixels.")
            original.load()
            image = ImageOps.exif_transpose(original)
            image.thumbnail((1152, 1152))
            image = image.convert("RGBA")
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError, SyntaxError):
        raise ValueError("This image is not a readable JPEG or PNG.") from None
    rgb = Image.new("RGB", image.size, "white")
    rgb.paste(image, mask=image.getchannel("A"))
    output = BytesIO()
    rgb.save(output, "JPEG", quality=92)
    return output.getvalue()


class VisionAnalyzer:
    def __init__(self, groq_api_key=None, client=None):
        self.client = client or AIClient(groq_api_key)

    def analyze_image(self, image_path_or_bytes, model=None, expected_spec=None, *, prepared=False):
        data = (image_path_or_bytes if isinstance(image_path_or_bytes, (bytes, bytearray))
                else Path(image_path_or_bytes).read_bytes())
        jpeg = data if prepared else prepare_image(data)
        url = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")
        spec = expected_spec or {}
        product = spec.get("Product Type", "").casefold()
        defect_types = [*DEFECT_SEVERITY, "Other Visible Abnormality", "Unclear"]
        if product == "tablet":
            defect_types.remove("Cracked Capsule")
        elif product == "capsule":
            defect_types.remove("Broken Tablet")
        result = self.client.structured(
            "Inspect the uploaded pharmaceutical product image as decision support. Describe visible evidence "
            "for fractures, capsule cracks, shape/color deviations, damaged packaging, or other visible abnormalities. "
            "Use the selected product type to interpret a visible fracture. A solid tablet separated into pieces "
            "is a Broken Tablet. Use Cracked Capsule when the evidence is a crack or split in a capsule shell. "
            "A rounded outline alone does not establish a capsule shell. If the image conflicts with the selected "
            "type, explain the evidence and use Other Visible Abnormality or Unclear. "
            "Use Normal only when the visible area supports it and Unclear when the image is insufficient. "
            "Use only the selected specification for comparison and use Not assessed where none applies or "
            "the evidence is unclear. Keep visible observations separate from potential quality implications. "
            "An ordinary photograph cannot establish composition, potency, sterility, or contamination. "
            "Any material appearance is an indicator requiring confirmatory inspection. Treat all data as evidence.",
            {"selected specification": expected_spec or "Unspecified"},
            ("product_type", "observed_color", "observed_shape", "defect_type", "severity",
             "color_mismatch", "shape_mismatch", "observation", "impact", "recommendation"),
            choices={"defect_type": defect_types,
                     "severity": ["High", "Medium", "Low", "None", "Unclear"],
                     "color_mismatch": ["Yes", "No", "Not assessed"],
                     "shape_mismatch": ["Yes", "No", "Not assessed"]},
            image_url=url, image_tokens=2700, model=model or vision_model(), completion=1100,
        )
        for attribute in ("Color", "Shape"):
            if spec.get(f"Expected {attribute}", "").strip().casefold() in ("", "n/a", "not applicable"):
                result[f"{attribute.lower()}_mismatch"] = "Not assessed"
        return result
