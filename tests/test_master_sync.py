import tempfile
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from modules import master_data


class MasterDataSyncTest(unittest.TestCase):
    def test_customer_price_round_trip(self):
        original_path = master_data.DB_PATH
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                master_data.DB_PATH = Path(temp_dir) / "source.db"
                master_data.init_master_data()

                customer = master_data.add_customer("مشتری آزمایشی", phone="09120000000")
                product = master_data.add_product("ماسه آزمایشی", default_price=100000)
                master_data.set_customer_price(
                    customer["id"], product["id"], 135000,
                    is_active=True, custom_product_name="ماسه شسته"
                )
                records = master_data.export_master_records()

                price_records = [r for r in records if r["record_type"] == "customer_prices"]
                self.assertEqual(len(price_records), 1)
                self.assertEqual(price_records[0]["data"]["unit_price"], "135000")

                # Server returns alphabetically; customer_prices can arrive before
                # their related customer and product records.
                ordered = sorted(records, key=lambda r: r["record_type"])
                master_data.DB_PATH = Path(temp_dir) / "destination.db"
                master_data.init_master_data()
                master_data.import_master_records(ordered)

                # Retry after the customer and product have been imported.
                master_data.import_master_records(ordered)
                customers = master_data.list_customers()
                products = master_data.list_products()
                imported_price = master_data.get_customer_price(
                    customers[0]["id"], products[0]["id"]
                )
                self.assertIsNotNone(imported_price)
                self.assertEqual(imported_price["unit_price"], "135000")
                self.assertEqual(imported_price["custom_product_name"], "ماسه شسته")
        finally:
            master_data.DB_PATH = original_path


if __name__ == "__main__":
    unittest.main()
