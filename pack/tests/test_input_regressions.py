import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

SOURCE = Path(__file__).resolve().parents[2] / "TvLauncher-1.5"
sys.path.insert(0, str(SOURCE))

from modules.controller_layout import PadLayout, button_labels
from modules.joystick_manager import JoystickManager, adjusted_stick
from modules.keyboard_prediction import EnglishPrediction, suggestions
from modules.weather_widget import WeatherFetcher


class InputRegressions(unittest.TestCase):
    def test_deadzone_has_no_speed_jump_and_preserves_direction(self):
        self.assertEqual(adjusted_stick(0.19, 0, 20), (0, 0))
        self.assertLess(adjusted_stick(0.21, 0, 20)[0], 0.02)
        self.assertEqual(adjusted_stick(0, -1, 20), (0, -1))
        self.assertAlmostEqual(sum(axis ** 2 for axis in adjusted_stick(1, 1, 20)), 1)

    def test_small_allowed_cursor_moves_accumulate_and_reverse_cleanly(self):
        manager = JoystickManager.__new__(JoystickManager)
        self.assertEqual(sum(manager.pointer_delta(.1, 0, 16).x() for _ in range(10)), 1)
        self.assertEqual(manager.pointer_delta(-.1, 0, 16).x(), 0)
        self.assertEqual(sum(manager.pointer_delta(-.1, 0, 16).x() for _ in range(10)), -1)

    def test_old_pad_profiles_and_controller_labels(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "controller.json"
            path.write_text('{"cursor_percent": 115, "8": "mute"}', encoding="utf-8")
            layout = PadLayout(path)
            self.assertEqual((layout.left_deadzone, layout.right_deadzone), (23, 20))
            layout.save(115, layout.bindings, (27, 34))
            layout = PadLayout(path)
            self.assertEqual((layout.left_deadzone, layout.right_deadzone, layout.bindings[8]), (27, 34, "mute"))
        for name, select, menu in (("Xbox", "A", "Start"), ("DualSense", "×", "Options"),
                                   ("Nintendo Switch Pro Controller", "B", "+")):
            labels = button_labels(Mock(**{"get_name.return_value": name}))
            self.assertEqual((labels[0], labels[6]), (select, menu))

    def test_broad_predictions_with_titles_and_a_following_word(self):
        model = EnglishPrediction(SOURCE / "assets" / "prediction")
        self.assertGreater(len(model.words), 80_000)
        self.assertIn(("elephant", "ant"), suggestions("eleph", ["Elemental"], model))
        self.assertEqual(suggestions("Fangs of F", ["Fangs of Fortune"], model)[0],
                         ("Fangs of Fortune", "ortune"))
        self.assertIn(("you", "you"), suggestions("thank ", [], model))
        self.assertEqual(suggestions("private@", [], model), [])
        self.assertEqual(suggestions(None, [], model), [])

    def test_weather_reads_the_current_temperature(self):
        fetcher = WeatherFetcher("Test City", "US", "imperial")
        result = fetcher._parse_open_meteo({"current": {"temperature_2m": 12.2, "weather_code": 2,
                                                       "time": "2026-12-06T15:30"}})
        self.assertEqual(round(32 + result["temp_celsius"] * 9 / 5), 54)
        self.assertEqual(result["observed_at"], "2026-12-06T15:30")
