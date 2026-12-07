"""DPI-Wechsel einschließlich verspäteter Geometrieereignisse simulieren."""
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import customtkinter as ctk

from tracker.ui.popup import Popup
from tracker.ui.widgets import StableSegmentedButton


@unittest.skipUnless(sys.platform == 'win32' or os.environ.get('DISPLAY'), 'Grafikdisplay benötigt')
class ScalingTests(unittest.TestCase):
    def setUp(self):
        self.root = ctk.CTk()
        self.root.geometry('480x240')
        self.errors = []
        self.root.report_callback_exception = lambda *args: self.errors.append(args)
        self.tabs = StableSegmentedButton(self.root, values=['Mit Datum (1)', 'Ohne Datum (0)'],
                                          height=32, command=Mock())
        self.tabs.pack(fill='x')
        self.root.update()
        self.addCleanup(self.cleanup)

    def cleanup(self):
        for job in self.root.tk.call('after', 'info'):
            self.root.tk.call('after', 'cancel', job)
        self.root.destroy()
        self.assertEqual(self.errors, [])

    def scale(self, value):
        tracker = ctk.ScalingTracker
        tracker.window_dpi_scaling_dict[self.root] = value
        tracker.update_scaling_callbacks_for_window(self.root)

    def assert_height(self, scale):
        self.root.update()
        self.assertEqual(self.tabs.cget('height'), 32)
        self.assertAlmostEqual(self.tabs.winfo_height(), round(32 * scale), delta=1)
        for button in self.tabs._buttons_dict.values():
            self.assertEqual(button.cget('height'), 32)

    def test_old_monitor_event_cannot_become_new_button_height(self):
        self.scale(2)
        self.root.update()
        self.scale(1)
        # Windows liefert die alte Pixelhöhe, nachdem CTk schon auf 100 % steht.
        self.tabs._update_dimensions_event(SimpleNamespace(width=450, height=64))
        self.tabs.configure(values=['Mit Datum (2)', 'Ohne Datum (0)'])
        self.assert_height(1)

    def test_repeated_monitor_changes_and_label_refreshes(self):
        for index, factor in enumerate([2, 1, 1.5, 1, 2, 1.25, 1]):
            self.scale(factor)
            self.tabs.configure(values=[f'Mit Datum ({index})', 'Ohne Datum (0)'])
            self.assert_height(factor)

    def test_selection_command_survives_monitor_change(self):
        callback = Mock()
        self.tabs.configure(command=callback)
        self.scale(2)
        self.scale(1)
        self.tabs._buttons_dict['Ohne Datum (0)'].invoke()
        self.assertEqual(self.tabs.get(), 'Ohne Datum (0)')
        callback.assert_called_once_with('Ohne Datum (0)')
        self.assert_height(1)

    def test_popup_refresh_does_not_rebuild_unchanged_tabs(self):
        app = SimpleNamespace(
            root=self.root,
            store=SimpleNamespace(snapshot=lambda: [], config={}, waitlist=[], unread_count=lambda: 0),
            updater=SimpleNamespace(running=False, last_error=''))
        with patch('tracker.ui.widgets.paths.resource', return_value=None):
            popup = Popup(app)
        try:
            popup.show()
            self.root.update()
            buttons = list(popup.tabs._buttons_dict.values())
            popup.render()
            self.assertEqual(buttons, list(popup.tabs._buttons_dict.values()))
            self.assertIsInstance(popup.tabs, StableSegmentedButton)
            popup.close()
            popup.show()
            self.root.update()
            self.assertEqual(buttons, list(popup.tabs._buttons_dict.values()))
        finally:
            popup.destroy()
