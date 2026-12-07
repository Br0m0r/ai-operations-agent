import unittest
from contextlib import closing

from app.agent import handle_message
from app.database import get_connection, initialize_database


class SimulatedAgentTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path

        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "test.db"
        initialize_database(self.database_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_order_question_uses_status_tool(self):
        result = handle_message("Where is order #1001?", self.database_path)
        self.assertIn("processing", result["response"])
        self.assertEqual(result["tool_calls"][0]["tool"], "get_order_status")

    def test_ticket_request_requires_confirmation(self):
        result = handle_message("Open a support ticket for order #1001", self.database_path)
        self.assertTrue(result["confirmation_required"])
        self.assertEqual(result["tool_calls"], [])

    def test_confirmed_ticket_request_creates_ticket(self):
        request = "Open a support ticket for order #1001 about a damaged package"
        proposal = handle_message(request, self.database_path)
        result = handle_message(
            "Yes, please",
            self.database_path,
            confirmed=True,
            pending_ticket=proposal["pending_ticket"],
        )

        self.assertTrue(proposal["confirmation_required"])
        self.assertEqual(proposal["tool_calls"], [])
        self.assertEqual(result["tool_calls"][0]["tool"], "create_support_ticket")

    def test_confirmation_flag_without_presented_proposal_does_not_create_ticket(self):
        result = handle_message(
            "Yes, create a ticket for order #1001 about a damaged package",
            self.database_path,
            confirmed=True,
        )
        with closing(get_connection(self.database_path)) as connection, connection:
            ticket_count = connection.execute("SELECT COUNT(*) FROM support_tickets").fetchone()[0]

        self.assertTrue(result["confirmation_required"])
        self.assertEqual(result["tool_calls"], [])
        self.assertEqual(ticket_count, 0)


if __name__ == "__main__":
    unittest.main()
