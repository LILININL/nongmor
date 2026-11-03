from types import SimpleNamespace
import ctypes
import unittest
from unittest.mock import Mock

from auto_trading import enable_at_startup, WindowsShortcut


class AutoTradingTests(unittest.TestCase):
    def test_windows_shortcut_uses_correct_input_layout_and_key_releases(self):
        ui = WindowsShortcut.__new__(WindowsShortcut)
        ui.user = Mock()
        ui.user.GetAsyncKeyState.return_value = 0
        ui.foreground = lambda: 10
        ui.title = lambda window: "123 - Test-Demo: chart"
        captured = []
        def send(count, pointer, size):
            captured.append((count, size, ctypes.string_at(pointer, count * size)))
            return count
        ui.user.SendInput.side_effect = send
        ui.send_ctrl_e(10, "123 - Test-Demo:")
        count, size, raw = captured[0]
        self.assertEqual(count, 4)
        self.assertEqual(size, 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)
        offset = 8 if size == 40 else 4
        keys = [int.from_bytes(raw[i * size + offset:i * size + offset + 2], "little") for i in range(4)]
        flags = [int.from_bytes(raw[i * size + offset + 4:i * size + offset + 8], "little") for i in range(4)]
        self.assertEqual(keys, [0x11, 0x45, 0x45, 0x11])
        self.assertEqual(flags, [0, 0, 2, 2])

    def setup_case(self, enabled=False):
        self.terminal = SimpleNamespace(trade_allowed=enabled, tradeapi_disabled=False)
        self.mt5 = SimpleNamespace(terminal_info=lambda: self.terminal)
        self.guard = Mock(return_value=SimpleNamespace(login=123, server="Test-Demo"))
        self.ui = Mock()
        self.ui.find.return_value = 10
        self.ui.foreground.return_value = 10
        self.ui.activate.return_value = True
        self.factory = Mock(return_value=self.ui)

    def run_helper(self):
        return enable_at_startup(self.mt5, "verified-terminal.exe", self.guard,
                                 ui_factory=self.factory, pause=lambda _: None)

    def test_already_enabled_does_not_send_a_toggle(self):
        self.setup_case(enabled=True)
        self.assertEqual(self.run_helper()["status"], "already_enabled")
        self.factory.assert_not_called()

    def test_turns_on_once_and_checks_actual_terminal_state(self):
        self.setup_case()
        self.ui.send_ctrl_e.side_effect = lambda *args: setattr(self.terminal, "trade_allowed", True)
        self.assertEqual(self.run_helper()["status"], "enabled")
        self.ui.find.assert_called_once_with("verified-terminal.exe", "123 - Test-Demo:")
        self.ui.send_ctrl_e.assert_called_once_with(10, "123 - Test-Demo:")
        self.assertGreaterEqual(self.guard.call_count, 3)

    def test_refuses_to_touch_ui_when_identity_check_fails(self):
        self.setup_case()
        self.guard.side_effect = RuntimeError("not the bound Demo")
        with self.assertRaisesRegex(RuntimeError, "bound Demo"):
            self.run_helper()
        self.factory.assert_not_called()

    def test_focus_failure_never_sends_keys(self):
        self.setup_case()
        self.ui.activate.return_value = False
        self.assertEqual(self.run_helper()["status"], "failed")
        self.ui.send_ctrl_e.assert_not_called()

    def test_disabled_python_api_is_not_changed(self):
        self.setup_case()
        self.terminal.tradeapi_disabled = True
        self.assertEqual(self.run_helper()["status"], "blocked")
        self.factory.assert_not_called()

    def test_cannot_confirm_result_never_toggles_again(self):
        self.setup_case()
        self.assertEqual(self.run_helper()["status"], "failed")
        self.ui.send_ctrl_e.assert_called_once()

    def test_switch_turned_on_during_startup_is_not_toggled_off(self):
        self.setup_case()
        self.ui.activate.side_effect = lambda _: setattr(self.terminal, "trade_allowed", True) or True
        self.assertEqual(self.run_helper()["status"], "already_enabled")
        self.ui.send_ctrl_e.assert_not_called()
