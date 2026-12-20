import os
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
import pandas as pd
from groq import APIStatusError, RateLimitError
from PIL import Image, ImageDraw
from reportlab.pdfgen.canvas import Canvas
from streamlit.proto.Common_pb2 import FileURLs
from streamlit.runtime.uploaded_file_manager import UploadedFile, UploadedFileRec
from streamlit.testing.v1 import AppTest

from src.ai_client import AIClient, AIUnavailable, RateBudget
from src.ai_reasoning import assess_batch
from src.assistant import answer, batch_references
from src.csv_analyzer import analyze_batch, load_batches
from src.evidence import EvidenceStore
from src.image_analyzer import VisionAnalyzer
from src.pdf_analyzer import extract_text, incident_summary
from src.pipeline import Session
from src.rag_engine import SOPRetriever

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def upload(name, contents):
    return UploadedFile(UploadedFileRec(name, name, "", contents), FileURLs())


def demo_csv():
    return upload("batches.csv", (DATA / "batches.csv").read_bytes())


def demo_pdf():
    return upload("manufacturing_logs.pdf", (DATA / "manufacturing_logs.pdf").read_bytes())


def image_file(name="tablet.png", color="white"):
    img = Image.new("RGB", (128, 128), "gray")
    draw = ImageDraw.Draw(img)
    draw.polygon([(25, 52), (52, 43), (65, 58), (54, 68), (63, 75), (46, 86), (28, 70)], fill=color)
    draw.polygon([(69, 59), (94, 44), (106, 61), (101, 77), (86, 86), (65, 77)], fill=color)
    data = BytesIO()
    img.save(data, "PNG")
    return upload(name, data.getvalue())


def alternate(size):
    source = pd.DataFrame([{
        "Batch No": f"LOT-A-{n + 1:04}", "Temperature (C)": 82 if n % 4 == 0 else 74,
        "Humidity (%)": 28, "Pressure (bar)": 3.2, "Mixing Time (min)": 92,
        "Result": "Fail" if n % 4 == 0 else "Pass",
    } for n in range(size)])
    data = BytesIO()
    pdf = Canvas(data)
    pdf.drawString(50, 740, "Batch ID: LOT-A-0001 - Fail")
    pdf.drawString(50, 720, "The cooling system failed after the temperature increased.")
    pdf.drawString(50, 690, "Batch LOT-UNKNOWN: Pass")
    pdf.drawString(50, 670, "This is a record for another production run.")
    pdf.save()
    return upload("alternative.csv", source.to_csv(index=False).encode()), upload("alternative.pdf", data.getvalue())


VISION_RESULT = {
    "product_type": "Tablet", "observed_color": "White", "observed_shape": "Broken round",
    "defect_type": "Broken Tablet", "severity": "High", "color_mismatch": "No", "shape_mismatch": "Yes",
    "observation": "Two irregular fragments with a central fracture.", "impact": "Fragmentation may affect integrity.",
    "recommendation": "Refer the sample for inspection.",
}


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        csv = load_batches(DATA / "batches.csv")
        cls.store = EvidenceStore(csv, extract_text(DATA / "manufacturing_logs.pdf"), [], "CSV", "PDF")

    def test_original_counts_and_pdf_matches(self):
        s = self.store.stats
        self.assertEqual([s["total_batches"], s["passed"], s["failed"], s["pass_pct"], s["fail_pct"]],
                         [50, 31, 19, 62.0, 38.0])
        self.assertEqual(sum(b.log is not None for b in self.store.batches.values()), 50)
        self.assertFalse(self.store.unmatched_logs)
        self.assertEqual(s["frequencies"]["Temperature (C)"], 7)

    def test_alternate_sizes_and_independent_evidence(self):
        for count in (10, 100, 500):
            with self.subTest(count=count):
                csv, pdf = alternate(count)
                state = Session()
                state.validate(csv, pdf, [image_file()], "Upload files")
                store = state.build(lambda _: None)
                self.assertEqual(store.stats["failed"], (count + 3) // 4)
                self.assertEqual(len(store.batches), count)
                first, second = store.batches["LOT-A-0001"], store.batches["LOT-A-0002"]
                self.assertEqual(first.category, "Cooling System Failure")
                self.assertIsNone(second.log)
                self.assertEqual(list(store.unmatched_logs), ["LOT-UNKNOWN"])
                self.assertIsNone(store.images[0].batch)
                self.assertEqual(first.process["issues"][0]["magnitude"], 2)
                self.assertEqual(first.process["issues"][0]["direction"], "above")

    def test_csv_validation(self):
        original = pd.read_csv(DATA / "batches.csv").head(2)
        cases = [
            (original.drop(columns="Result"), "Missing CSV columns"),
            (original.assign(**{"Batch No": ["lot-1", "LOT-1"]}), "Duplicate batch"),
            (original.assign(**{"Temperature (C)": ["inf", "75"]}), "invalid values"),
            (original.assign(**{"Humidity (%)": ["", "60"]}), "invalid values"),
            (original.assign(**{"Result": ["Released", "Pass"]}), "invalid values"),
            (original.iloc[:0], "no manufacturing records"),
        ]
        for frame, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                load_batches(BytesIO(frame.to_csv(index=False).encode()))

    def test_discrepancy_and_inclusive_limits(self):
        status, issues = analyze_batch({"Temperature (C)": 70, "Humidity (%)": 35,
                                        "Pressure (bar)": 2.5, "Mixing Time (min)": 105})
        self.assertEqual((status, issues), ("PASS", []))
        record = self.store.df.head(1).assign(Result="Fail")
        store = EvidenceStore(record, "", [], "CSV", "PDF")
        self.assertTrue(next(iter(store.batches.values())).needs_review)
        self.assertEqual(store.stats["discrepancies"], 1)

    def test_negated_pattern_does_not_become_cause(self):
        entry = {"text": "No power outage occurred. A mixer failure interrupted production."}
        self.assertEqual(incident_summary(entry)["category"], "Mixer Malfunction")

    def test_batch_chat_resolution_follow_up_comparison_and_absence(self):
        client = Mock()
        reply = answer("Tell me about Batch 43.", self.store, [], client, Mock())
        self.assertEqual(reply.batches, ["B043"])
        self.assertIn("Temperature (C): 75", reply.text)
        self.assertIn("completed successfully", reply.text)
        self.assertIn("visual evidence is unavailable", reply.text)
        follow = answer("Why did it fail?", self.store, ["B006"], client, Mock())
        self.assertIn("miscalibration", follow.text)
        self.assertEqual(batch_references("Compare Batch 12 and Batch 43.", self.store.batches),
                         (["B012", "B043"], []))
        self.assertIn("Batch record unavailable", answer("Batch 5432?", self.store, reply.batches, client, Mock()).text)
        self.assertIn("19 failed (38%)", answer("How many batches failed?", self.store, [], client, Mock()).text)
        self.assertIn("above configured limits) — 3 batches", answer(
            "Which batches exceeded the temperature limit?", self.store, [], client, Mock()).text)
        client.complete.assert_not_called()

    def test_selective_chat_context_and_safe_external_topic(self):
        client = Mock()
        client.complete.return_value = "Use the provided project SOP for investigation."
        hits = [{"source": "SOP_004.md", "chunk_id": 2, "text": "Document the relevant deviations."}]
        research = Mock(return_value=[{"title": "External title", "url": "https://example.com/public", "content": "Guidance"}])
        reply = answer("What regulatory corrective action applies to Batch B043?", self.store, [], client,
                       lambda _: (hits, ""), research)
        research.assert_called_once_with("Corrective and preventive actions")
        sent = client.complete.call_args.args[1]
        self.assertEqual([batch["Batch"] for batch in sent["batches"]], ["B043"])
        self.assertNotIn("B042", str(sent))
        self.assertIn("SOP_004.md · passage 3", reply.sources)
        self.assertEqual(len(reply.web), 1)

    def test_only_actual_associations_become_evidence_and_caches_survive(self):
        state = Session()
        files = [image_file(), image_file("second.png", "cyan")]
        csv, pdf = demo_csv(), demo_pdf()
        state.validate(csv, pdf, files, "Upload files")
        store = state.build(lambda _: None)
        vision = Mock()
        vision.analyze_image.return_value = VISION_RESULT
        first, second = store.images
        state.update_image(first, "B043", {"Product Type": "Tablet", "Expected Color": "White"})
        state.inspect(first, vision)
        state.update_image(second, "B043", {"Product Type": "Tablet"})
        state.inspect(second, vision)
        state.inspect(first, vision)
        self.assertEqual(vision.analyze_image.call_count, 2)
        self.assertEqual(len(store.batches["B043"].images), 2)
        self.assertFalse(store.batches["B042"].images)
        result = answer("What visual findings were associated with Batch 43?", store, [], Mock(), Mock())
        self.assertIn("Broken Tablet", result.text)
        result = answer("Which images contained broken tablets?", store, [], Mock(), Mock())
        self.assertIn("Two irregular fragments", result.text)
        state.chat.append(("hello", result))
        csv2, pdf2 = alternate(10)
        state.validate(csv2, pdf2, files, "Upload files")
        self.assertIsNone(state.store)
        self.assertFalse(state.chat)
        self.assertTrue(all(i.batch is None for i in state.images.values()))
        self.assertTrue(all(i.result for i in state.images.values()))

    def test_invalid_images_or_pdf_gate_the_store(self):
        state = Session()
        state.validate(demo_csv(), upload("bad.pdf", b"text"), [image_file()], "Upload files")
        self.assertFalse(state.ready)
        state.validate(demo_csv(), demo_pdf(), [upload("bad.png", b"text")], "Upload files")
        self.assertFalse(state.ready)
        self.assertTrue(state.image_errors)

    def test_manual_review_when_visual_evidence_is_unavailable(self):
        client = Mock()
        client.structured.return_value = {
            "final_disposition": "Pass", "reasoning": "Parameters passed.",
            "limitations": "No image.", "corrective_action": "Review.", "preventive_action": "Record evidence.",
        }
        result = assess_batch(client, self.store.batches["B043"], [])
        self.assertEqual(result["final_disposition"], "Manual Review")


class RetrievalAndServiceTests(unittest.TestCase):
    def test_real_faiss_index_matches_corpus_and_returns_provenance(self):
        engine = SOPRetriever(ROOT / "rag_docs", ROOT / "faiss_index")
        self.assertIsNotNone(engine.engine, engine.notice)
        self.assertFalse(engine.notice)
        hits = engine.retrieve("temperature humidity control outside configured ranges", top_k=2)
        self.assertEqual(len(hits), 2)
        self.assertTrue(all(hit["source"].startswith("SOP_") for hit in hits))
        self.assertIn("Temperature", hits[0]["source"])

    def test_embedding_unavailable_and_sop_missing(self):
        with patch("src.rag_engine.PharmaRAGEngine", side_effect=OSError):
            fallback = SOPRetriever(ROOT / "rag_docs", ROOT / "faiss_index")
        self.assertIn("Keyword-ranked", fallback.notice)
        self.assertTrue(fallback.retrieve("temperature humidity"))
        with TemporaryDirectory() as folder, self.assertRaisesRegex(ValueError, "No readable SOP"):
            SOPRetriever(folder, folder)

    def test_corrupt_faiss_index_is_rebuilt_in_memory(self):
        with TemporaryDirectory() as path:
            index = Path(path) / "sop_index.faiss"
            index.write_bytes(b"invalid index")
            engine = SOPRetriever(ROOT / "rag_docs", path)
            self.assertIsNotNone(engine.engine, engine.notice)
            self.assertIn("in-memory", engine.notice)
            self.assertEqual(index.read_bytes(), b"invalid index")
            self.assertTrue(engine.retrieve("batch disposition"))

    def test_vision_payload_and_specification(self):
        client = Mock()
        client.structured.return_value = VISION_RESULT.copy()
        result = VisionAnalyzer(client=client).analyze_image(
            image_file().getvalue(), expected_spec={"Expected Color": "N/A", "Expected Shape": "Round"}
        )
        self.assertEqual(result["color_mismatch"], "Not assessed")
        self.assertEqual(result["shape_mismatch"], "Yes")
        self.assertTrue(client.structured.call_args.kwargs["image_url"].startswith("data:image/jpeg;base64,"))
        self.assertIn("Fracture".casefold(), result["observation"])

    def test_request_and_rolling_limits(self):
        budget = RateBudget()
        budget.reserve("sample", 5000)
        with self.assertRaisesRegex(AIUnavailable, "local request budget"):
            budget.reserve("sample", 3500)
        budget.reserve("another-model", 3500)
        with patch("src.ai_client.Groq") as remote:
            with self.assertRaisesRegex(AIUnavailable, "exceeds the request budget"):
                AIClient("fake").complete("respond", {"payload": "字" * 4000})
        remote.assert_not_called()

    def test_429_and_413_return_sanitized_messages(self):
        request = httpx.Request("POST", "https://api.example.invalid")
        for code, exception, expected in [(429, RateLimitError, "rate limit"), (413, APIStatusError, "request size")]:
            response = httpx.Response(code, request=request, headers={"retry-after": "9"})
            with patch("src.ai_client.Groq") as groq, patch("src.ai_client.BUDGET", RateBudget()):
                handle = groq.return_value.__enter__.return_value
                handle.chat.completions.create.side_effect = exception("PRIVATE", response=response, body={})
                with self.assertRaisesRegex(AIUnavailable, expected) as err:
                    AIClient("fake").complete("respond", {}, model="test-model")
                self.assertNotIn("PRIVATE", str(err.exception))

    def test_invalid_ai_json_is_not_cached_as_inspection(self):
        client = AIClient("fake")
        bad = ['["list"]', '{"field":""}', '{"field":"unexpected"}', '{}', '(text)']
        for raw in bad:
            with self.subTest(raw=raw), patch.object(client, "complete", return_value=raw):
                with self.assertRaisesRegex(AIUnavailable, "invalid or incomplete"):
                    client.structured("test", {}, ("field",), choices={"field": ["OK"]})


class StreamlitTests(unittest.TestCase):
    def test_first_run_only_shows_upload_interface(self):
        app = AppTest.from_file(str(ROOT / "app.py")).run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.get("file_uploader")), 3)
        self.assertEqual(len(app.metric), 0)
        self.assertEqual(len(app.chat_input), 0)
        self.assertEqual(len(app.get("plotly_chart")), 0)

    def test_upload_auto_dashboard_pages_chat_replace_remove_and_reset(self):
        uploads = {"csv_0": demo_csv(), "pdf_0": demo_pdf(), "images_0": []}
        mock_vision = Mock(return_value=VISION_RESULT)
        with patch("streamlit.file_uploader", side_effect=lambda label, **kw: uploads.get(kw["key"], [] if kw["accept_multiple_files"] else None)
                   if "accept_multiple_files" in kw else uploads.get(kw["key"])):
            with patch.dict(os.environ, {"GROQ_API_KEY": "mock"}), patch.object(VisionAnalyzer, "analyze_image", mock_vision):
                app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()
                self.assertFalse(app.metric)
                uploads["images_0"] = [upload("bad.png", b"invalid")]
                app.run()
                self.assertFalse(app.metric)
                uploads["images_0"] = [image_file()]
                app.run()
                self.assertFalse(app.exception)
                self.assertEqual(app.title[0].value, "Manufacturing Overview")
                self.assertEqual(app.metric[0].value, "50")
                self.assertTrue(app.get("plotly_chart"))
                mock_vision.assert_called_once()
                for page in ("Batch Investigation", "Manufacturing Logs", "Visual Quality Inspection", "AI Quality Assistant"):
                    next(widget for widget in app.radio if widget.label == "Workspace navigation").set_value(page).run()
                    self.assertFalse(app.exception, page)
                    self.assertEqual(app.title[0].value, page)
                    if page == "Visual Quality Inspection":
                        next(w for w in app.selectbox if w.label == "Associated batch").set_value("B043").run()
                        self.assertEqual(len(app.session_state.quality_session.store.batches["B043"].images), 1)
                app.chat_input[0].set_value("Tell me about Batch 43.").run()
                self.assertEqual(app.session_state.quality_session.focus, ["B043"])
                self.assertIn("Broken Tablet", app.session_state.quality_session.chat[0][1].text)
                uploads["csv_0"], uploads["pdf_0"] = alternate(10)
                app.run()
                self.assertFalse(app.exception)
                self.assertEqual(app.metric[0].value, "10")
                self.assertFalse(app.session_state.quality_session.chat)
                self.assertIsNone(app.session_state.quality_session.store.images[0].batch)
                mock_vision.assert_called_once()
                invalid_pdf = uploads.pop("pdf_0")
                app.run()
                self.assertFalse(app.metric)
                self.assertFalse(app.chat_input)
                uploads["pdf_0"] = invalid_pdf
                app.run()
                next(w for w in app.radio if w.label == "Workspace navigation").set_value(
                    "Data Management and Configuration").run()
                next(w for w in app.button if w.label == "Start a new analysis").click().run()
                self.assertFalse(app.exception)
                self.assertFalse(app.metric)
                self.assertIsNone(app.session_state.quality_session.store)


if __name__ == "__main__":
    unittest.main()
