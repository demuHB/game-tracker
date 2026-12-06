"""Regressionstests ohne Netzwerk oder persönliche Spieldaten."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

from tracker import paths
from tracker.models import make_game, normalize_game, trophy_updates_enabled
from tracker.storage import Store
from tracker.trophies import ENGLISH, ExophaseMonitor, IGNORE


class TrackingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        for key, value in {
            'DATA_DIR': str(root), 'GAMES_FILE': str(root / 'games.json'),
            'CONFIG_FILE': str(root / 'config.json'), 'WAITLIST_FILE': str(root / 'waitlist.json'),
            'NOTIFICATIONS_FILE': str(root / 'notifications.json'),
        }.items():
            patcher = patch.object(paths, key, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.store = Store()

    def add_game(self, **fields):
        game = normalize_game(dict(name='Testspiel', platforms='PlayStation 5',
                                   exophase_id='123', exophase_platform='psn',
                                   exophase_quality=ENGLISH, psn_trophy_count=40,
                                   exophase_url='https://www.exophase.com/game/test/trophies/',
                                   **fields))
        self.store.add_game(game)
        return game

    def monitor(self):
        monitor = ExophaseMonitor(self.store)
        monitor.find = Mock(return_value=(dict(master_id=123, title='Testspiel', total_awards=45,
                                             endpoint_awards='https://www.exophase.com/game/test/trophies/'),
                                          'psn', ENGLISH, 'Englisch'))
        return monitor

    def test_defaults_for_existing_and_new_games(self):
        for fields, expected in [({}, True), ({'release_date': '01.01.2027'}, True),
                                 ({'manual_tba': True}, True), ({'archived': True}, False),
                                 ({'archived': True, 'trophy_updates_enabled': None}, False),
                                 ({'archived': True, 'trophy_updates_enabled': True}, True),
                                 ({'trophy_updates_enabled': False}, False)]:
            with self.subTest(fields=fields):
                self.assertEqual(trophy_updates_enabled(fields), expected)
                self.assertEqual(normalize_game(dict(fields))['trophy_updates_enabled'], expected)
        self.assertTrue(make_game({'name': 'Neu'})['trophy_updates_enabled'])

    def test_legacy_file_migration(self):
        Path(paths.GAMES_FILE).write_text(json.dumps([{'name': 'Aktiv'}, {'name': 'Archiv', 'archived': True}]))
        store = Store()
        self.assertEqual([g['trophy_updates_enabled'] for g in store.snapshot()], [True, False])
        store.save_games()
        self.assertEqual([g['trophy_updates_enabled'] for g in Store().snapshot()], [True, False])

    def test_archive_restore_and_persist_individual_choice(self):
        game = self.add_game()
        self.store.set_archived(game['uid'], True)
        self.assertFalse(game['trophy_updates_enabled'])
        self.assertTrue(game['archived_at'])
        self.assertEqual(game['psn_trophy_count'], 40)
        self.assertTrue(game['exophase_url'])
        self.store.update_game(game['uid'], trophy_updates_enabled=True)
        self.store.set_archived(game['uid'], True)  # gleicher Status überschreibt die Auswahl nicht
        self.assertTrue(Store().find(game['uid'])['trophy_updates_enabled'])
        self.store.set_archived(game['uid'], False)
        self.assertTrue(game['trophy_updates_enabled'])
        self.assertEqual(game['archived_at'], '')
        self.store.update_game(game['uid'], trophy_updates_enabled=False)
        self.assertFalse(Store().find(game['uid'])['trophy_updates_enabled'])

    def test_disabled_games_do_not_trigger_requests_or_notifications(self):
        for fields in [{'archived': True}, {'trophy_updates_enabled': False}]:
            self.add_game(**fields)
        monitor = self.monitor()
        self.assertEqual(monitor.check_all(), [])
        monitor.find.assert_not_called()
        self.assertEqual(self.store.notifications, [])
        self.assertTrue(all(g['psn_trophy_count'] == 40 for g in self.store.snapshot()))

    def test_active_and_opted_in_archive_receive_dlc_updates(self):
        for fields in [{}, {'archived': True, 'trophy_updates_enabled': True}]:
            game = self.add_game(**fields)
            monitor = self.monitor()
            self.assertEqual(len(monitor.check_all()), 1)
            self.assertEqual(game['psn_trophy_count'], 45)
            self.assertIn('+5', self.store.notifications[0]['message'])
            self.store.delete_game(game['uid'])

    def test_archive_during_request_discards_result(self):
        game = self.add_game()
        monitor = self.monitor()
        result = monitor.find.return_value
        def archive_during_request(snapshot):
            self.store.set_archived(snapshot['uid'], True)
            return result
        monitor.find.side_effect = archive_during_request
        self.assertEqual(monitor.check_all(), [])
        self.assertEqual(game['psn_trophy_count'], 40)
        self.assertEqual(self.store.notifications, [])

    def test_disabled_manual_lookup_remains_available(self):
        game = self.add_game(archived=True)
        monitor = ExophaseMonitor(self.store)
        monitor._find_on = Mock(return_value=dict(master_id=123, title='Testspiel', total_awards=40))
        self.assertIsNotNone(monitor.find(game)[0])
        monitor._find_on.assert_called_once()

    def test_ignored_match_stays_ignored(self):
        game = self.add_game()
        self.store.update_game(game['uid'], exophase_id=IGNORE)
        monitor = self.monitor()
        self.assertEqual(monitor.check_all(), [])
        monitor.find.assert_not_called()


if __name__ == '__main__':
    unittest.main()
