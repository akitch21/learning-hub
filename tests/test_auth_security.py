import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from db import auth, connection, schema, todo_repo
from db.auth_limits import RateLimiter


class AuthSecurityTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        directory = Path(self.tmp.name)
        for obj, name, value in (
            (connection, 'DB_DIR', directory),
            (connection, 'DB_PATH', directory / 'test.db'),
            (schema, '_initialized', False),
            (auth, 'login_limits', RateLimiter(5, 60, 60)),
            (auth, 'registration_limits', RateLimiter(10, 10, 60)),
        ):
            p = patch.object(obj, name, value)
            p.start()
            self.addCleanup(p.stop)
        schema.init_db()

    def stored_hash(self, username):
        conn = connection.get_connection()
        try:
            return conn.execute('SELECT password_hash FROM users WHERE username = ?', (username,)).fetchone()[0]
        finally:
            conn.close()

    def test_register_login_and_change(self):
        self.assertTrue(auth.register_user('alice', 'example-pw-1')[0])
        stored = self.stored_hash('alice')
        self.assertTrue(stored.startswith('pbkdf2_sha256$600000$'))
        self.assertNotIn('example-pw-1', stored)
        self.assertFalse(auth.authenticate_user('alice', 'wrong')[0])
        self.assertTrue(auth.authenticate_user('alice', 'example-pw-1')[0])
        self.assertTrue(auth.change_user_password('alice', 'example-pw-1', 'example-pw-2', 'example-pw-2')[0])
        self.assertFalse(auth.authenticate_user('alice', 'example-pw-1')[0])
        self.assertTrue(auth.authenticate_user('alice', 'example-pw-2')[0])

    def test_legacy_migration(self):
        salt = 'ab' * 16
        digest = hashlib.pbkdf2_hmac('sha256', b'old-password', salt.encode(), 100_000).hex()
        legacy = f'{salt}${digest}'
        conn = connection.get_connection()
        try:
            with conn:
                conn.execute('INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)',
                             ('legacy', legacy, '2026-01-01'))
        finally:
            conn.close()
        self.assertFalse(auth.authenticate_user('legacy', 'wrong')[0])
        self.assertEqual(self.stored_hash('legacy'), legacy)
        self.assertTrue(auth.authenticate_user('legacy', 'old-password')[0])
        self.assertTrue(self.stored_hash('legacy').startswith('pbkdf2_sha256$600000$'))
        self.assertTrue(auth.authenticate_user('legacy', 'old-password')[0])

    def test_invalid_hash_and_throttling(self):
        self.assertFalse(auth._verify_password('example', 'invalid'))
        self.assertFalse(auth._verify_password('example', 'pbkdf2_sha256$999999999$x$y'))
        self.assertTrue(auth.register_user('alice', 'example-pw-1')[0])
        for _ in range(5):
            self.assertFalse(auth.authenticate_user('alice', 'wrong')[0])
        self.assertEqual(auth.authenticate_user('alice', 'example-pw-1')[1], auth._THROTTLED)
        self.assertTrue(auth.register_user('bob', 'example-pw-2')[0])
        self.assertTrue(auth.authenticate_user('bob', 'example-pw-2')[0])

    def test_other_user_cannot_change_todo(self):
        for username in ('alice', 'bob'):
            self.assertTrue(auth.register_user(username, 'example-pw-1')[0])
        alice = auth.get_active_user_id('alice')
        bob = auth.get_active_user_id('bob')
        ok, _, item = todo_repo.add_todo_item(alice, 'private task')
        self.assertTrue(ok)
        self.assertEqual(todo_repo.list_todo_items(bob), [])
        self.assertFalse(todo_repo.update_todo_item(bob, item['id'], 'changed', 'general', None)[0])
        self.assertFalse(todo_repo.delete_todo_items(bob, [item['id']])[0])
        self.assertEqual(todo_repo.list_todo_items(alice)[0]['task'], 'private task')

    def test_deleted_account(self):
        self.assertTrue(auth.register_user('alice', 'example-pw-1')[0])
        self.assertTrue(auth.delete_user_account('alice')[0])
        self.assertFalse(auth.authenticate_user('alice', 'example-pw-1')[0])
        self.assertIsNone(auth.get_active_user_id('alice'))


class RateLimitTest(unittest.TestCase):
    def test_window_and_global_limit(self):
        now = [0.0]
        limit = RateLimiter(2, 3, 60, clock=lambda: now[0])
        self.assertTrue(limit.allow('a'))
        self.assertTrue(limit.allow('a'))
        self.assertFalse(limit.allow('a'))
        self.assertTrue(limit.allow('b'))
        self.assertFalse(limit.allow('c'))
        now[0] = 60.0
        self.assertTrue(limit.allow('a'))
        limit.reset_key('a')
        self.assertTrue(limit.allow('a'))
        self.assertTrue(limit.allow('a'))
        self.assertFalse(limit.allow('b'))


if __name__ == '__main__':
    unittest.main()
