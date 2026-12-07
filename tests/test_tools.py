import tempfile
import unittest
from pathlib import Path

from app.database import initialize_database
from app.tools import create_support_ticket, get_order_status, get_shipping_status


class BusinessToolsTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "test.db"
        initialize_database(self.database_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_customer_can_read_owned_order(self):
        self.assertEqual(get_order_status(1001, self.database_path)["status"], "processing")

    def test_customer_cannot_read_another_customers_order(self):
        self.assertIsNone(get_order_status(1002, self.database_path))

    def test_shipping_status_is_returned_for_owned_order(self):
        self.assertEqual(get_shipping_status(1001, self.database_path)["status"], "label_created")

    def test_support_ticket_is_created_for_owned_order(self):
        ticket = create_support_ticket(1001, "Package arrived damaged", self.database_path)
        self.assertEqual(ticket["order_id"], 1001)
        self.assertEqual(ticket["description"], "Package arrived damaged")

    def test_support_ticket_is_not_created_for_unowned_order(self):
        self.assertIsNone(create_support_ticket(1002, "Please help", self.database_path))


if __name__ == "__main__":
    unittest.main()
