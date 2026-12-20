"""Upload validation and analysis caching for one Streamlit session."""

from dataclasses import dataclass, field
from io import BytesIO

from src.ai_client import AIUnavailable, vision_model
from src.csv_analyzer import load_batches
from src.evidence import EvidenceStore, ImageEvidence, fingerprint
from src.image_analyzer import prepare_image
from src.pdf_analyzer import extract_text

MAX_SOURCE_BYTES = 25 * 1024 * 1024
MAX_IMAGE_BYTES = 15 * 1024 * 1024


@dataclass
class ValidatedUpload:
    key: object
    name: str = ""
    value: object = None
    error: str = ""

    @property
    def valid(self):
        return self.value is not None and not self.error


def validate_file(file, old, kind):
    if file is None:
        return ValidatedUpload(None)
    name, data = file.name, file.getvalue()
    key = fingerprint(data), name
    if old and old.key == key:
        return old
    if len(data) > MAX_SOURCE_BYTES:
        return ValidatedUpload(key, name, error="Each CSV or PDF must be at most 25 MB.")
    try:
        if kind == "CSV":
            value = load_batches(BytesIO(data))
        else:
            value = extract_text(BytesIO(data))
            if not value.strip():
                raise ValueError("No extractable text was found. Upload a text-based PDF or apply OCR first.")
        return ValidatedUpload(key, name, value)
    except ValueError as exc:
        return ValidatedUpload(key, name, error=str(exc))


@dataclass
class Session:
    csv: ValidatedUpload = field(default_factory=lambda: ValidatedUpload(None))
    pdf: ValidatedUpload = field(default_factory=lambda: ValidatedUpload(None))
    images: dict = field(default_factory=dict)
    image_errors: list = field(default_factory=list)
    signature: tuple = None
    store: EvidenceStore = None
    vision_cache: dict = field(default_factory=dict)
    research_cache: dict = field(default_factory=dict)
    chat: list = field(default_factory=list)
    focus: list = field(default_factory=list)
    auto_inspected: bool = False
    workspace: int = 0

    def clear_chat(self):
        self.chat.clear()
        self.focus.clear()

    def validate(self, csv, pdf, uploaded, mode):
        old_csv, old_pdf = self.csv.key, self.pdf.key
        self.csv = validate_file(csv, self.csv, "CSV")
        self.pdf = validate_file(pdf, self.pdf, "PDF")
        previous = self.images
        self.images = {}
        self.image_errors = []
        for position, file in enumerate(uploaded):
            data = file.getvalue()
            digest = fingerprint(data)
            key = (digest, file.name, position)
            image = previous.get(key)
            if image is None:
                try:
                    if len(data) > MAX_IMAGE_BYTES:
                        raise ValueError("Each image must be at most 15 MB.")
                    image = ImageEvidence(file.name, digest, data, prepare_image(data))
                except ValueError as exc:
                    self.image_errors.append(f"{file.name} — {exc}")
                    continue
            self.images[key] = image
        if ((old_csv is not None and old_csv != self.csv.key) or
                (old_pdf is not None and old_pdf != self.pdf.key)):
            for image in self.images.values():
                image.batch = None
        sig = (mode, self.csv.key, self.pdf.key, tuple(self.images))
        if sig != self.signature or not self.ready:
            if self.store is not None or self.signature != sig:
                self.workspace += 1
            self.store = None
            self.clear_chat()
            self.auto_inspected = False
        self.signature = sig

    @property
    def ready(self):
        return self.csv.valid and self.pdf.valid and bool(self.images)

    def build(self, progress):
        self.store = EvidenceStore(
            self.csv.value, self.pdf.value, list(self.images.values()), self.csv.name, self.pdf.name, progress
        )
        self.store.sync_images()
        return self.store

    def update_image(self, image, batch, spec, spec_source=None):
        if spec_source is not None:
            image.spec_source = spec_source
        if (batch, spec) == (image.batch, image.spec):
            return
        affected = (image.batch, batch)
        spec_changed = spec != image.spec
        image.batch, image.spec = batch, spec
        if spec_changed:
            image.result = self.vision_cache.get(self.vision_key(image))
            image.error = ""
        self.invalidate_assessments(affected)
        self.clear_chat()
        if self.store:
            self.store.sync_images()

    @staticmethod
    def vision_key(image):
        return (image.digest, tuple(sorted(image.spec.items())), vision_model())

    def inspect(self, image, analyzer):
        key = self.vision_key(image)
        if key not in self.vision_cache:
            try:
                result = analyzer.analyze_image(image.prepared, expected_spec=image.spec, prepared=True)
            except AIUnavailable as exc:
                image.error = str(exc)
                return
            self.vision_cache[key] = result
        if image.result != self.vision_cache[key]:
            image.result = self.vision_cache[key]
            self.invalidate_assessments((image.batch,))
        image.error = ""

    def invalidate_assessments(self, affected):
        if self.store:
            for batch in affected:
                if batch in self.store.batches:
                    record = self.store.batches[batch]
                    record.assessment = None
                    record.external = []
