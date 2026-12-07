"""Canvas-/Fenster-Regressionen. Headless: xvfb-run -a python -m unittest discover -s tests."""
import os
import sys
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import customtkinter as ctk

from tracker.ui import theme
from tracker.ui.notificationlist import NotificationList
from tracker.ui.notifications import NotificationsWindow


def notification(**fields):
    return dict(title='🏆 Neue Trophäen', message='Ein neues DLC ist verfügbar.\nViel Spaß!',
                type='trophy_added', timestamp='2026-12-07T09:00:00', read=False, **fields)


@unittest.skipUnless(sys.platform == 'win32' or os.environ.get('DISPLAY'), 'Grafikdisplay benötigt')
class NotificationTests(unittest.TestCase):
    def setUp(self):
        theme.setup()
        self.root = ctk.CTk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        if sys.platform != 'win32':
            icon = patch('tracker.ui.widgets.paths.resource', return_value=None)
            icon.start()
            self.addCleanup(icon.stop)
        self.errors = []
        self.root.report_callback_exception = lambda *args: self.errors.append(args)
        self.store = SimpleNamespace(notifications=[notification()], unread_count=lambda: sum(
            not n.get('read') for n in self.store.notifications),
            mark_all_read=Mock(), clear_notifications=Mock())
        self.closed = Mock()
        self.win = NotificationsWindow(SimpleNamespace(root=self.root, store=self.store), on_close=self.closed)
        self.addCleanup(self.tear_down_root)
        self.pump()

    def tear_down_root(self):
        for job in self.root.tk.call('after', 'info'):
            self.root.tk.call('after', 'cancel', job)
        self.assertEqual(self.errors, [])

    def pump(self):
        # Auch verzögerte CTk-Konfigurationsereignisse abarbeiten.
        until = time.monotonic() + .08
        while time.monotonic() < until:
            self.root.update()
            time.sleep(.005)

    def texts(self):
        c = self.win.list.canvas
        return [c.itemcget(i, 'text') for i in c.find_all() if c.type(i) == 'text']

    def test_single_canvas_and_complete_content(self):
        self.assertIsInstance(self.win.list, NotificationList)
        self.assertEqual(len(self.win.list.winfo_children()), 2)
        self.assertIn('Neue Trophäen', self.texts())
        self.assertIn('NEU', self.texts())
        self.assertIn('07.12.2026 09:00', self.texts())
        self.assertEqual(self.win.state(), 'normal')
        self.assertEqual(self.win.subtitle_label.cget('text'), '1 ungelesen · 1 gesamt')

    def test_empty_and_button_states(self):
        self.store.notifications.clear()
        self.win.render()
        self.assertIn('Keine Benachrichtigungen', self.texts())
        self.assertNotIn('NEU', self.texts())
        self.assertEqual(self.win.read_btn.cget('state'), 'disabled')
        self.assertEqual(self.win.clear_btn.cget('state'), 'disabled')

    def test_in_place_read_change_redraws(self):
        self.store.notifications[0]['read'] = True
        self.win.render()
        self.assertNotIn('NEU', self.texts())
        self.assertEqual(self.win.clear_btn.cget('state'), 'normal')
        self.assertEqual(self.win.read_btn.cget('state'), 'disabled')

    def test_unchanged_refresh_preserves_items_and_scroll(self):
        self.store.notifications = [notification() for _ in range(100)]
        self.win.render()
        c = self.win.list.canvas
        c.yview_moveto(.5)
        items, position = c.find_all(), c.yview()
        self.win.render()
        self.assertEqual(items, c.find_all())
        self.assertEqual(position, c.yview())
        self.assertEqual(len(self.win.list.winfo_children()), 2)

    def test_many_messages_scroll_and_replace_complete_batch(self):
        self.store.notifications = [notification() for _ in range(200)]
        self.win.render()
        c = self.win.list.canvas
        self.assertLess(c.yview()[1], 1)
        self.win.list._on_wheel(SimpleNamespace(delta=-120))
        self.pump()
        self.assertGreater(c.yview()[0], 0)
        old = set(c.find_all())
        self.store.notifications = [notification()]
        self.win.render()
        self.assertFalse(old.intersection(c.find_all()))
        self.assertEqual(c.yview(), (0.0, 1.0))

    def test_long_text_resize_and_scale(self):
        self.store.notifications = [dict(notification(), title='Sehr langer Titel ' * 15,
                                         message='Mehrzeiliger Inhalt ' * 60)]
        self.win.render()
        self.win.geometry('460x500')
        self.pump()
        c = self.win.list.canvas
        self.assertLessEqual(c.bbox('all')[2], c.winfo_width())
        self.assertGreater(float(c.cget('scrollregion').split()[3]), c.winfo_height())
        with patch.object(NotificationList, 'scale', new_callable=lambda: property(lambda self: 1.5)):
            self.win.list._redraw()
            self.assertEqual(self.win.list._layout[2], 1.5)
            self.assertLessEqual(c.bbox('all')[2], c.winfo_width())

    def test_invalid_timestamp_and_unknown_type(self):
        for value in [None, '', 'kaputt']:
            self.store.notifications = [dict(notification(), timestamp=value, type='unknown')]
            self.win.render()
            self.assertIn('📢', self.texts())

    def test_mark_read_keeps_existing_close_callback(self):
        self.win.read_btn.invoke()
        self.store.mark_all_read.assert_called_once_with()
        self.closed.assert_called_once_with()
        self.assertFalse(self.win.winfo_exists())

    def test_delete_requires_confirmation(self):
        with patch('tracker.ui.notifications.ConfirmDialog') as dialog:
            self.win.clear_btn.invoke()
            self.store.clear_notifications.assert_not_called()
            dialog.call_args.kwargs['on_confirm']()
            self.store.clear_notifications.assert_called_once_with()

    def test_real_confirmation_cancel_and_delete(self):
        self.win.clear_btn.invoke()
        self.pump()
        dialogs = [w for w in self.root.winfo_children() if w is not self.win]
        self.assertEqual(len(dialogs), 1)
        dialogs[0].close()
        self.store.clear_notifications.assert_not_called()
        self.win.clear_btn.invoke()
        self.pump()
        dialog = [w for w in self.root.winfo_children() if w is not self.win][0]
        dialog._confirm()
        self.store.clear_notifications.assert_called_once_with()
