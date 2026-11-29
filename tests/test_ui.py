import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from hrontech import firma, opatrenia


class InterfaceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.database = patch.object(opatrenia, "DB_PATH", Path(self.directory.name) / "ui.db")
        self.database.start()
        self.app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "hrontech/ui/app.py")).run(timeout=60)

    def tearDown(self):
        self.database.stop()
        self.directory.cleanup()

    def assert_page_ok(self):
        self.assertFalse(self.app.exception, [str(error) for error in self.app.exception])

    def button(self, label):
        return next(button for button in self.app.button if button.label == label)

    def test_navigation_and_subviews(self):
        for section in ["Firma", "Incidenty", "Hodnotenia", "Prehľad", "Ochrana", "Nastavenia"]:
            self.app.radio(key="main_nav").set_value(section).run(timeout=60)
            self.assert_page_ok()
        self.app.radio(key="main_nav").set_value("Incidenty").run(timeout=60)
        self.app.segmented_control(key="view_Incidenty").set_value("Živé sledovanie").run(timeout=60)
        self.assert_page_ok()
        self.app.radio(key="main_nav").set_value("Hodnotenia").run(timeout=60)
        self.app.segmented_control(key="view_Hodnotenia").set_value("Nové hodnotenie").run(timeout=60)
        self.assert_page_ok()

    def test_company_views_use_three_queries_and_do_not_load_prediction_model(self):
        with patch.object(opatrenia, "context", side_effect=AssertionError("Model is unnecessary here")), \
             patch.object(firma, "asset", side_effect=AssertionError("Use loaded inventory")), \
             patch.object(firma, "finding", side_effect=AssertionError("Use loaded findings")), \
             patch.object(opatrenia, "connect", wraps=opatrenia.connect) as connection:
            self.app.run(timeout=60)
            self.assert_page_ok()
            self.assertEqual(connection.call_count, 3)
            connection.reset_mock()
            self.app.segmented_control(key="company_view").set_value("Zraniteľnosti").run(timeout=60)
            self.assert_page_ok()
            self.assertEqual(connection.call_count, 3)

    def test_scenario_opens_assessment_and_saves_result(self):
        self.app.radio(key="main_nav").set_value("Incidenty").run(timeout=60)
        self.assertFalse(self.app.info)
        self.button("Vytvoriť incident").click().run(timeout=60)
        self.assert_page_ok()
        self.assertEqual(self.app.session_state["workspace_page"], "Nové hodnotenie")
        self.assertEqual(self.app.radio(key="main_nav").value, "Hodnotenia")
        self.button("Pokračovať k vyhodnoteniu").click().run(timeout=60)
        self.button("Vyhodnotiť a uložiť").click().run(timeout=60)
        self.assert_page_ok()
        self.assertEqual(len(firma.assessments()), 1)
        self.assertTrue(any("Hodnotenie uložené" in item.value for item in self.app.success))

    def test_live_simulation_button_generates_and_stops(self):
        self.app.radio(key="main_nav").set_value("Incidenty").run(timeout=60)
        self.app.segmented_control(key="view_Incidenty").set_value("Živé sledovanie").run(timeout=60)
        self.app.number_input(key="sim_count").set_value(2).run(timeout=60)
        self.button("Spustiť simuláciu").click().run(timeout=60)
        self.assert_page_ok()
        self.assertTrue(self.app.session_state["sim_running"])
        self.assertEqual(len(firma.assessments()), 1)
        self.app.session_state["sim_next_at"] = 0.0
        self.app.run(timeout=60)
        self.assert_page_ok()
        self.assertFalse(self.app.session_state["sim_running"])
        saved = firma.assessments()
        self.assertEqual(len(saved), 2)
        self.assertTrue((saved.zdroj == "simulácia").all())
        self.assertTrue(any("Simulácia skončila" in item.value for item in self.app.success))

    def test_live_simulation_can_be_stopped(self):
        self.app.radio(key="main_nav").set_value("Incidenty").run(timeout=60)
        self.app.segmented_control(key="view_Incidenty").set_value("Živé sledovanie").run(timeout=60)
        self.button("Spustiť simuláciu").click().run(timeout=60)
        self.button("Zastaviť simuláciu").click().run(timeout=60)
        self.assert_page_ok()
        self.assertFalse(self.app.session_state["sim_running"])
        self.assertEqual(len(firma.assessments()), 1)

    def test_clear_simulation_requires_confirmation(self):
        self.app.radio(key="main_nav").set_value("Incidenty").run(timeout=60)
        self.app.segmented_control(key="view_Incidenty").set_value("Živé sledovanie").run(timeout=60)
        self.app.number_input(key="sim_count").set_value(1).run(timeout=60)
        self.button("Spustiť simuláciu").click().run(timeout=60)
        self.assertEqual(len(firma.assessments()), 1)
        self.button("Vymazať výsledky simulácie").click().run(timeout=60)
        self.assertEqual(len(firma.assessments()), 1)
        self.button("Áno, vymazať").click().run(timeout=60)
        self.assert_page_ok()
        self.assertTrue(firma.assessments().empty)
        self.assertTrue(any("Vymazané výsledky simulácie" in item.value for item in self.app.success))

    def test_creation_form_opens_in_dialog(self):
        self.button("Pridať aktívum").click().run(timeout=60)
        self.assert_page_ok()
        self.assertTrue(any(item.label == "Názov aktíva" for item in self.app.text_input))


if __name__ == "__main__":
    unittest.main()
