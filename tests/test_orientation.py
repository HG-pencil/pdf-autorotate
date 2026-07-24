"""PDF AutoRotate - 結合テスト (Tesseract OSD版)"""

import os
import sys
import unittest
import tempfile
from PIL import Image
import pymupdf

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.pdf_handler import PDFDocument
from src.core.orientation_detector import OrientationDetector
from src.core.processor import PDFProcessor


def create_test_pdf(input_pdf_path):
    """テスト用の回転が混在したPDFファイルを生成"""
    doc = pymupdf.open()
    
    rotations = [0, 90, 180]
    for i, rot in enumerate(rotations):
        page = doc.new_page(width=595, height=842)
        rect = pymupdf.Rect(50, 100, 550, 400)
        page.insert_textbox(
            rect,
            f"Page {i+1} - Orientation Test Document\n"
            "This is a standard document paragraph for testing.\n"
            "The quick brown fox jumps over the lazy dog.\n"
            "ABCDEFGHIJKLMNOPQRSTUVWXYZ 0123456789\n"
            "Testing orientation detection accuracy.",
            fontsize=16, fontname="helv"
        )
        page.set_rotation(rot)

    doc.save(input_pdf_path)
    doc.close()
    print(f"Test PDF created: {input_pdf_path}")


class TestPDFAutoRotate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir_obj = tempfile.TemporaryDirectory()
        cls.test_data_dir = cls.temp_dir_obj.name
        cls.input_test_pdf = os.path.join(cls.test_data_dir, "test_input.pdf")
        cls.output_test_pdf = os.path.join(cls.test_data_dir, "test_output.pdf")
        create_test_pdf(cls.input_test_pdf)

    @classmethod
    def tearDownClass(cls):
        try:
            cls.temp_dir_obj.cleanup()
        except Exception:
            pass

    def test_detector_available(self):
        detector = OrientationDetector()
        self.assertTrue(detector.is_available)

    def test_pdf_handler(self):
        doc = PDFDocument()
        doc.open(self.input_test_pdf)
        self.assertEqual(doc.page_count, 3)
        img = doc.render_page_to_image(0)
        self.assertIsInstance(img, Image.Image)
        self.assertEqual(doc.get_current_rotation(0), 0)
        self.assertEqual(doc.get_current_rotation(1), 90)
        self.assertEqual(doc.get_current_rotation(2), 180)
        doc.close()

    def test_processor(self):
        import logging
        logging.basicConfig(level=logging.DEBUG, stream=sys.stdout)
        logging.getLogger().setLevel(logging.DEBUG)
        for name in list(logging.root.manager.loggerDict.keys()):
            logging.getLogger(name).setLevel(logging.DEBUG)
        processor = PDFProcessor()
        res = processor.process_file(self.input_test_pdf, self.output_test_pdf)
        self.assertTrue(res.success)
        self.assertEqual(res.total_pages, 3)
        self.assertTrue(os.path.exists(self.output_test_pdf))
        
        out_doc = PDFDocument()
        out_doc.open(self.output_test_pdf)
        # 補正が成功していれば、全てのページの回転が 0 になっているはず
        for i in range(out_doc.page_count):
            print(f"Page {i+1} post-correction rotation: {out_doc.get_current_rotation(i)}")
            self.assertEqual(out_doc.get_current_rotation(i), 0)
        out_doc.close()


if __name__ == "__main__":
    unittest.main()
