"""Benachrichtigungscenter."""
import customtkinter as ctk

from . import theme
from .notificationlist import NotificationList
from .widgets import BaseWindow, ConfirmDialog


class NotificationsWindow(BaseWindow):
    def __init__(self, app, on_close=None):
        super().__init__(app, "Benachrichtigungen", 700, 660, on_close=on_close)
        self.header("Benachrichtigungen", "")

        self.buttons = ctk.CTkFrame(self, fg_color=theme.SURFACE, corner_radius=0)
        self.buttons.pack(fill='x', side='bottom')
        self.read_btn = ctk.CTkButton(self.buttons, text="✓  Alle als gelesen markieren",
                                      command=self._mark_all_read, **theme.button_style('primary'))
        self.read_btn.pack(side='right', padx=(6, 20), pady=12)
        self.clear_btn = ctk.CTkButton(self.buttons, text="🗑  Alle löschen", command=self._confirm_clear,
                                       **theme.button_style('ghost'))
        self.clear_btn.pack(side='left', padx=20, pady=12)

        self.list = NotificationList(self)
        self.list.pack(fill='both', expand=True, padx=14, pady=10)
        self.render()

    def render(self):
        notifications = list(self.app.store.notifications)
        unread = self.app.store.unread_count()
        self.subtitle_label.configure(text=f"{unread} ungelesen · {len(notifications)} gesamt")
        self.read_btn.configure(state='normal' if unread else 'disabled')
        self.clear_btn.configure(state='normal' if notifications else 'disabled')

        self.list.set_notifications(notifications)

    def _mark_all_read(self):
        self.app.store.mark_all_read()
        self.close()   # öffnet die Spieleliste wieder, falls das Fenster aus ihr heraus geöffnet wurde

    def _confirm_clear(self):
        ConfirmDialog(self.app, "Alle Benachrichtigungen löschen?", "Das kann nicht rückgängig gemacht werden.",
                      on_confirm=self.app.store.clear_notifications)
