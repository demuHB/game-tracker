"""Benachrichtigungen auf einer Zeichenfläche statt vieler einzelner Widgets.

Wie die Spieleliste: ein Canvas, geglättete Kartenhintergründe und weiches
Scrollen. Ein kompletter Zeichendurchlauf läuft ohne Event-Loop-Unterbrechung.
"""
from datetime import datetime
import tkinter
import tkinter.font as tkfont

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk

from . import theme
from .widgets import SmoothWheel

ICONS = {
    'date_change': '📅', 'upcoming_release': '⏰', 'name_change': '✏️',
    'waitlist_match': '🔔', 'trophy_added': '🏆', 'update': '⬆️',
}


class NotificationList(SmoothWheel, tkinter.Frame):
    def __init__(self, master):
        super().__init__(master, bg=theme.BG, bd=0, highlightthickness=0)
        self.canvas = tkinter.Canvas(self, bg=theme.BG, bd=0, highlightthickness=0)
        self.scrollbar = ctk.CTkScrollbar(
            self, command=self.canvas.yview, button_color=theme.BORDER,
            button_hover_color=theme.SUBTLE, fg_color='transparent', width=12)
        self.scrollbar.pack(side='right', fill='y', padx=(0, 2))
        self.canvas.pack(fill='both', expand=True)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self._register_wheel(self.canvas)
        self._notifications = []
        self._fonts = {}
        self._shapes = {}
        self._previous_shapes = {}
        self._layout = None
        self._generation = 0
        self.canvas.bind('<Configure>', self._on_resize)

    @property
    def scale(self):
        return ctk.ScalingTracker.get_widget_scaling(self)

    def px(self, value):
        return int(round(value * self.scale))

    def font(self, size, weight='normal', family=theme.FONT_FAMILY):
        key = (size, weight, family, self.scale)
        if key not in self._fonts:
            self._fonts[key] = tkfont.Font(
                root=self.canvas, family=family, size=-self.px(size), weight=weight)
        return self._fonts[key]

    def set_notifications(self, notifications):
        # Kopien: Store.mark_all_read() verändert die ursprünglichen Dictionaries.
        snapshot = [dict(n) for n in notifications]
        if snapshot == self._notifications and self._layout is not None:
            return
        self._notifications = snapshot
        self._pending = 0.0
        self._redraw()
        self.canvas.yview_moveto(0)

    def _on_resize(self, event):
        layout = (event.width, event.height, self.scale)
        if layout != self._layout:
            self._redraw()

    def _shape(self, width, height, unread):
        key = (width, height, unread, self.scale)
        if key not in self._shapes and key in self._previous_shapes:
            self._shapes[key] = self._previous_shapes[key]
        if key not in self._shapes:
            k = 3
            image = Image.new('RGBA', (width * k, height * k))
            draw = ImageDraw.Draw(image)
            draw.rounded_rectangle(
                (0, 0, width * k - 1, height * k - 1), radius=self.px(theme.RADIUS) * k,
                fill=theme.UNREAD_BG if unread else theme.CARD,
                outline='#2f6f7a' if unread else None,
                width=max(1, self.px(1)) * k)
            self._shapes[key] = ImageTk.PhotoImage(
                image.resize((width, height), Image.Resampling.LANCZOS), master=self.canvas)
        return self._shapes[key]

    def _redraw(self):
        c = self.canvas
        width, height = c.winfo_width(), c.winfo_height()
        if width < self.px(100):
            return  # Der erste Configure-Durchlauf liefert die tatsächliche Breite.
        position = c.yview()[0]
        self._layout = (width, height, self.scale)
        old_tag = f'batch:{self._generation}'
        self._generation += 1
        tag = f'batch:{self._generation}'
        # Nur Bilder der aktuellen Geometrie behalten; bei Größenwechseln kein
        # unbegrenzt wachsender Bildcache. Alte Bilder leben bis zum Austausch.
        self._previous_shapes = self._shapes
        self._shapes = {}
        if self._notifications:
            y = self.px(4)
            for notification in self._notifications:
                y = self._draw_card(notification, width, y, tag) + self.px(8)
            bottom = y
        else:
            mid = width // 2
            c.create_text(mid, self.px(80), text='🔔', fill=theme.MUTED,
                          font=self.font(40, family=theme.EMOJI_FAMILY), tags=tag)
            c.create_text(mid, self.px(128), text='Keine Benachrichtigungen',
                          fill=theme.MUTED, font=self.font(14, 'bold'),
                          width=max(1, width - self.px(24)), tags=tag)
            item = c.create_text(
                mid, self.px(152), anchor='n', justify='center',
                text='Hier erscheinen neue Release-Daten, Erinnerungen,\nWartelisten-Treffer und Trophäen-News.',
                fill=theme.SUBTLE, font=self.font(12),
                width=max(1, width - self.px(24)), tags=tag)
            bottom = c.bbox(item)[3] + self.px(20)
        # Kein update()/after() zwischen den Elementen: Tk erhält die fertige
        # Liste auf einmal. Auch Aktualisierungen ersetzen einen ganzen Batch.
        c.delete(old_tag)
        c.configure(scrollregion=(0, 0, width, max(height, bottom)))
        c.yview_moveto(position)
        self._previous_shapes = {}

    def _draw_card(self, notification, width, y, tag):
        c = self.canvas
        unread = not notification.get('read')
        left, right = self.px(6), width - self.px(6)
        text_x, text_right = left + self.px(54), right - self.px(12)
        top = y + self.px(10)
        background = c.create_image(left, y, anchor='nw', tags=tag)
        c.create_text(left + self.px(30), top, anchor='n',
                      text=ICONS.get(notification.get('type'), '📢'),
                      font=self.font(20, family=theme.EMOJI_FAMILY),
                      fill=theme.TEXT, tags=tag)
        title = notification.get('title', '')
        if title[:1] and not title[:1].isalnum():
            title = title[1:].strip()
        title_right = text_right
        if unread:
            badge_font = self.font(9, 'bold')
            badge_width = badge_font.measure('NEU') + self.px(12)
            badge_left = text_right - badge_width
            c.create_rectangle(badge_left, top, text_right, top + self.px(18),
                               fill=theme.SUCCESS_DARK, outline='', tags=tag)
            c.create_text((badge_left + text_right) / 2, top + self.px(9),
                          text='NEU', font=badge_font, fill='white', tags=tag)
            title_right = badge_left - self.px(8)
        title_item = c.create_text(
            text_x, top, text=title, font=self.font(12, 'bold'),
            fill=theme.TEXT, anchor='nw', width=max(1, title_right - text_x), tags=tag)
        message_y = max(top + self.px(18), c.bbox(title_item)[3]) + self.px(2)
        message = c.create_text(
            text_x, message_y, text=notification.get('message', ''),
            font=self.font(11), fill=theme.MUTED, anchor='nw',
            width=max(1, text_right - text_x), tags=tag)
        timestamp_y = c.bbox(message)[3] + self.px(4)
        try:
            timestamp = datetime.fromisoformat(notification['timestamp']).strftime('%d.%m.%Y %H:%M')
        except (KeyError, ValueError, TypeError):
            timestamp = ''
        stamp = c.create_text(text_x, timestamp_y, text=timestamp, font=self.font(10),
                              fill=theme.SUBTLE, anchor='nw', tags=tag)
        bottom = max(c.bbox(stamp)[3] + self.px(10), y + self.px(64))
        c.itemconfigure(background, image=self._shape(right - left, bottom - y, unread))
        return bottom
