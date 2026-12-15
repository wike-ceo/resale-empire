import unittest

from security import (
    authorized,
    clean_text,
    listing_url,
    notification_text,
    redact_config,
)


class SecurityTests(unittest.TestCase):
    def test_allowed_url(self):
        self.assertEqual(
            listing_url("https://es.wallapop.com/item/pc-123"),
            "https://es.wallapop.com/item/pc-123",
        )

    def test_untrusted_urls(self):
        for url in (
            "http://es.wallapop.com/item/a",
            "https://es.wallapop.com.evil.example/item/a",
            "https://evil.example/item/a",
            "https://user@es.wallapop.com/item/a",
            "https://es.wallapop.com:8080/item/a",
            "javascript:alert(1)",
            "https://es.wallapop.com\\@evil.example/item/a",
            "https://es.wallapop.com/item/a\n",
            "https://es.wallapop.com/other",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                listing_url(url)

    def test_auth_fail_closed(self):
        token = "a" * 40
        self.assertTrue(authorized("Bearer " + token, token))
        for value in (None, "", "Bearer wrong", "Bearer ñ", token):
            self.assertFalse(authorized(value, token))
        self.assertFalse(authorized("Bearer short", "short"))

    def test_redact_nested(self):
        data = {
            "telegram": {"bot_token": "private", "chat_id": "123"},
            "rows": [{"api-key": "secret"}],
            "keywords": ["switch"],
        }
        result = redact_config(data)
        self.assertEqual(result["telegram"]["bot_token"], "[REDACTED]")
        self.assertEqual(result["rows"][0]["api-key"], "[REDACTED]")
        self.assertEqual(result["keywords"], ["switch"])
        self.assertEqual(data["telegram"]["bot_token"], "private")

    def test_notification_plain_text(self):
        title = "<script>alert(1)</script>'; $x = 1"
        self.assertEqual(notification_text(title, "ok"), (title, "ok"))
        self.assertEqual(clean_text("a\x00b"), "ab")
        self.assertEqual(len(clean_text("x" * 600)), 500)
        with self.assertRaises(ValueError):
            clean_text(5)


if __name__ == "__main__":
    unittest.main()
