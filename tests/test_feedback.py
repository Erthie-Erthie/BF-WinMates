import io
import unittest
import urllib.error
import urllib.parse
from unittest.mock import patch

from bfstats import feedback


class FeedbackTest(unittest.TestCase):
    def setUp(self):
        self.answer_url = "https://docs.google.com/forms/d/e/modulo/formResponse"
        self.error = None
        self.requests = []
        for target, name, value in (
                (feedback, "FORM_ID", "modulo"), (feedback, "FIELD", "entry.1"),
                (feedback.updates, "status", lambda: {"installed": {"version": "1.2.3"}}),
                (feedback.urllib.request, "urlopen", self.urlopen)):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def urlopen(self, request, timeout):
        self.requests.append(request)
        if self.error:
            raise self.error
        response = io.BytesIO()
        response.url = self.answer_url
        return response

    def test_sends_only_text_and_version(self):
        feedback.send("  Perché è così? & altro ")
        [request] = self.requests
        self.assertEqual(self.answer_url, request.full_url)
        self.assertEqual({"entry.1": ["Perché è così? & altro\n\n[1.2.3]"]}, urllib.parse.parse_qs(request.data.decode()))

    def test_empty_text_is_not_sent(self):
        with self.assertRaises(feedback.FeedbackError):
            feedback.send("  \n")
        self.assertEqual([], self.requests)

    def test_refused_or_closed_form_is_an_error(self):
        self.answer_url = "https://docs.google.com/forms/d/e/modulo/closedform"
        with self.assertRaisesRegex(feedback.FeedbackError, "non lo ha accettato"):
            feedback.send("ciao")
        self.error = urllib.error.HTTPError(self.answer_url, 400, "Bad Request", {}, io.BytesIO())
        with self.assertRaisesRegex(feedback.FeedbackError, "non lo ha accettato"):
            feedback.send("ciao")

    def test_without_network(self):
        self.error = urllib.error.URLError("nessuna rete")
        with self.assertRaisesRegex(feedback.FeedbackError, "connessione"):
            feedback.send("ciao")

    def test_not_available_without_a_form(self):
        with patch.object(feedback, "FORM_ID", ""):
            self.assertFalse(feedback.is_available())
            with self.assertRaises(feedback.FeedbackError):
                feedback.send("ciao")


if __name__ == "__main__":
    unittest.main()
