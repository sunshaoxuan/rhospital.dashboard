import json
import os
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta
from unittest.mock import patch

os.environ["OPS_DASHBOARD_DISABLE_SAMPLER"] = "1"
os.environ["OPS_DASHBOARD_AUTH_MODE"] = "none"

import app.app as dashboard


class ToiletMarketContractTest(unittest.TestCase):
    def test_new_summary_is_returned_by_local_api(self):
        payload = {"summary": {"active_barter_listing_count": 3}, "barterSummary": [{"exchange_item_id": 200}]}
        with patch.object(dashboard, "use_stats_api", return_value=False), patch.object(
            dashboard, "load_toilet_market_stats_from_prod", return_value=payload
        ):
            response = dashboard.app.test_client().get("/api/toilet-market-stats")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), payload)

    def test_remote_api_preserves_barter_payload(self):
        payload = {"barterSummary": [{"exchange_quantity": 5}]}
        with patch.object(dashboard, "use_stats_api", return_value=True), patch.object(
            dashboard, "fetch_stats_api", return_value=payload
        ) as fetch:
            response = dashboard.app.test_client().get("/api/toilet-market-stats")
        fetch.assert_called_once_with("/api/toilet-market-stats")
        self.assertEqual(response.get_json(), payload)

    def test_query_failure_exposes_error_and_empty_barter_collection(self):
        with patch.object(dashboard, "use_stats_api", return_value=False), patch.object(
            dashboard, "load_toilet_market_stats_from_prod", side_effect=RuntimeError("offline")
        ):
            payload = dashboard.app.test_client().get("/api/toilet-market-stats").get_json()
        self.assertEqual(payload["sourceError"], "offline")
        self.assertEqual(payload["barterSummary"], [])
        self.assertEqual(payload["summary"], {})

    def test_page_exposes_barter_summary_and_payment_fields(self):
        html = dashboard.app.test_client().get("/").get_data(as_text=True)
        for element in ("toiletBarterListings", "toiletBarterPurchases", "toiletBarterRows"):
            self.assertIn('id="' + element + '"', html)
        self.assertIn("barterSummary: data.barterSummary", html)
        self.assertIn("function toiletPaymentLabel(row)", html)
        self.assertIn("function formatToiletPrice(value, row)", html)


# Opt-in SQL tests shadow every source table with parameterized CTE fixtures.
# The configured connection remains read-only; no schema or business rows change.
SCHEMAS = {
    "t_toilet_market_listing": "id bigint,item_id bigint,item_name text,content_type text,quantity integer,price bigint,currency_type text,exchange_item_id bigint,exchange_quantity integer,seller_hospital_id bigint,buyer_hospital_id bigint,listing_source text,status text,create_time timestamp",
    "t_toilet_market_transaction": "id bigint,listing_id bigint,street_item_id bigint,transaction_type text,item_id bigint,content_type text,quantity integer,price bigint,currency_type text,exchange_item_id bigint,exchange_quantity integer,actor_hospital_id bigint,create_time timestamp",
    "t_toilet_market_offer_exposure": "listing_id bigint,display_count integer,zero_rated_at timestamp",
    "t_toilet_street_item": "id bigint,item_id bigint,item_name text,content_type text,quantity integer,status text,source_hospital_id bigint,picked_hospital_id bigint,create_time timestamp,picked_at timestamp",
    "t_hospitals": "id bigint,hospital_name text,director_name text",
    "t_item_definition": "item_id bigint,item_name text",
}
ANCHOR = datetime(2026, 10, 17)


def at(hours):
    return (ANCHOR - timedelta(hours=hours)).isoformat()


def fixture_rows():
    listings = []
    for id, status, quantity, payment, exchange, seller, source, hours in (
        (1, "ACTIVE", 2, 3, 200, 1, "PLAYER", 49),
        (2, "ACTIVE", 3, 4, 200, 1, "PLAYER", 48),
        (3, "ACTIVE", 1, 2, 201, 2, "PLAYER", 1),
        (4, "SUSPENDED", 9, 9, 200, 1, "PLAYER", 60),
        (5, "THROWN_TO_STREET", 9, 9, 200, 1, "PLAYER", 60),
        (6, "SOLD", 2, 3, 200, 1, "PLAYER", 50),
        (7, "SOLD", 3, 4, 200, 1, "PLAYER", 50),
        (8, "SOLD", 4, 5, 200, 9, "OPERATOR_REPLICA", 50),
        (9, "SOLD", 8, 8, 200, 1, "PLAYER", 400),
        (10, "SOLD", 1, None, None, 1, "PLAYER", 50),
        (11, "SOLD", 1, None, None, 1, "PLAYER", 50),
        (12, "ACTIVE", 1, None, None, 9, "ADMIN", 1),
        (13, "SOLD", 1, 1, 201, 2, "PLAYER", 400),
    ):
        listings.append(dict(id=id, item_id=100, item_name="Offered item", content_type="ITEM",
            quantity=quantity, price=150 if id == 10 else 7 if id == 11 else 999 if id == 13 else 0,
            currency_type="MONEY" if id in (10, 12) else "INGOT", exchange_item_id=exchange,
            exchange_quantity=payment, seller_hospital_id=seller, buyer_hospital_id=2 if status == "SOLD" else None,
            listing_source=source, status=status, create_time=at(hours)))
    transactions = []
    for id, listing_id, actor, hours, kind in (
        (1, 6, 2, 1, "PURCHASE"), (2, 7, 2, 1, "PURCHASE"),
        (3, 8, 3, 1, "PURCHASE"), (4, 9, 2, 336 + 1 / 3600, "PURCHASE"),
        (5, 10, 2, 1, "PURCHASE"), (6, 11, 2, 1, "PURCHASE"),
        (7, 13, 4, 336, "PURCHASE"), (8, 4, 2, 1, "LISTING_CREATE"),
    ):
        listing = listings[listing_id - 1]
        transactions.append(dict(id=id, listing_id=listing_id, street_item_id=None, transaction_type=kind,
            item_id=100, content_type="ITEM", quantity=listing["quantity"], price=listing["price"],
            currency_type=None if listing["exchange_item_id"] is not None and id != 7 else listing["currency_type"],
            exchange_item_id=listing["exchange_item_id"], exchange_quantity=listing["exchange_quantity"],
            actor_hospital_id=actor, create_time=at(hours)))
    for id, street in ((9, 1), (10, None)):
        transactions.append(dict(id=id, street_item_id=street, transaction_type="STREET_PICKUP", item_id=100,
            content_type="ITEM", quantity=2, actor_hospital_id=3, create_time=at(1)))
    return {
        "t_toilet_market_listing": listings,
        "t_toilet_market_transaction": transactions,
        "t_toilet_market_offer_exposure": [
            {"listing_id": 1, "display_count": 1}, {"listing_id": 1, "display_count": 3},
            {"listing_id": 2, "display_count": 1}, {"listing_id": 4, "display_count": 3}],
        "t_toilet_street_item": [{"id": 1, "item_id": 100, "item_name": "Offered item", "content_type": "ITEM",
            "quantity": 2, "status": "PICKED", "source_hospital_id": 1, "picked_hospital_id": 3,
            "create_time": at(2), "picked_at": at(1)}],
        "t_hospitals": [{"id": id, "hospital_name": "Hospital " + str(id), "director_name": "Fixture"} for id in (1, 2, 3, 4, 9)],
        "t_item_definition": [{"item_id": 200, "item_name": "Payment item"}],
    }


class FixtureCursor:
    def __init__(self, cursor, rows):
        self.cursor = cursor
        self.rows = rows

    def __enter__(self):
        self.cursor.__enter__()
        return self

    def __exit__(self, *args):
        return self.cursor.__exit__(*args)

    def execute(self, statement, params=()):
        statement = statement.strip()
        if statement.lower().startswith("with "):
            statement = statement[5:]
        elif not statement.lower().startswith("select "):
            raise AssertionError("SQL fixtures only allow SELECT queries")
        statement = statement.replace("now()", "timestamptz '2026-10-17 00:00:00+00'")
        ctes = [name + " as (select * from jsonb_to_recordset(%s::jsonb) as f(" + schema + "))"
                for name, schema in SCHEMAS.items()]
        values = tuple(json.dumps(self.rows.get(name, [])) for name in SCHEMAS)
        self.cursor.execute("with " + ",".join(ctes) + "," + statement if not statement.lower().startswith("select ")
                            else "with " + ",".join(ctes) + " " + statement, values + tuple(params))

    def __getattr__(self, name):
        return getattr(self.cursor, name)


class FixtureConnection:
    def __init__(self, connection, rows):
        self.connection = connection
        self.rows = rows

    def cursor(self):
        return FixtureCursor(self.connection.cursor(), self.rows)


@unittest.skipUnless(os.getenv("TOILET_MARKET_SQL_TESTS") == "1", "requires explicit read-only PostgreSQL verification")
class ToiletMarketSqlTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.connection = dashboard.create_prod_connection()
        try:
            with cls.connection.cursor() as cursor:
                cursor.execute("show transaction_read_only")
                if cursor.fetchone()[0] != "on":
                    raise AssertionError("SQL verification requires a read-only connection")
            cls.data = cls.load(fixture_rows())
            cls.empty = cls.load({})
        except Exception:
            cls.connection.close()
            raise

    @classmethod
    def tearDownClass(cls):
        cls.connection.rollback()
        cls.connection.close()

    @classmethod
    def load(cls, rows):
        @contextmanager
        def connection():
            yield FixtureConnection(cls.connection, rows)
        with patch.object(dashboard, "prod_connection", connection), patch.object(dashboard, "column_exists", return_value=True):
            return dashboard.load_toilet_market_stats_from_prod()

    def test_active_status_quantities_and_exact_stale_boundary(self):
        summary = self.data["summary"]
        self.assertEqual(summary["active_listing_count"], 4)
        self.assertEqual(summary["active_barter_listing_count"], 3)
        self.assertEqual(summary["active_barter_quantity"], 6)
        self.assertEqual(summary["active_exchange_quantity"], 9)
        self.assertEqual(summary["active_seller_count"], 2)
        first = self.data["barterSummary"][0]
        self.assertEqual(first["active_listing_count"], 2)
        self.assertEqual(first["active_quantity"], 5)
        self.assertEqual(first["active_exchange_quantity"], 7)
        self.assertEqual(first["stale_listing_count"], 1)

    def test_purchase_window_includes_boundary_and_excludes_old_and_other_events(self):
        summary = self.data["summary"]
        self.assertEqual(summary["purchase_count"], 6)
        self.assertEqual(summary["barter_purchase_count"], 4)
        self.assertEqual(summary["bartered_quantity"], 10)
        self.assertEqual(summary["paid_exchange_quantity"], 13)
        self.assertEqual(summary["barter_buyer_count"], 3)
        self.assertEqual(summary["street_pickup_count"], 1)

    def test_exchange_pairs_buyers_and_player_sellers_are_distinct(self):
        first, second = self.data["barterSummary"]
        self.assertEqual((first["exchange_item_id"], second["exchange_item_id"]), (200, 201))
        self.assertEqual(first["purchase_count"], 3)
        self.assertEqual(first["purchased_quantity"], 9)
        self.assertEqual(first["paid_exchange_quantity"], 12)
        self.assertEqual(first["buyer_count"], 2)
        self.assertEqual(first["seller_count"], 1)
        self.assertEqual(second["exchange_item_name"], "道具 201")

    def test_payment_is_separate_from_currency_even_for_malformed_currency_metadata(self):
        self.assertEqual(self.data["itemSummary"][0]["money_amount"], 150)
        self.assertEqual(self.data["itemSummary"][0]["ingot_amount"], 7)
        for key in ("sellerLeaderboard", "buyerLeaderboard"):
            self.assertEqual(sum(row["money_amount"] for row in self.data[key]), 150)
            self.assertEqual(sum(row["ingot_amount"] for row in self.data[key]), 7)

    def test_downranked_barter_retains_actual_payment_and_no_currency_unit_price(self):
        rows = self.data["downrankedListings"]
        self.assertEqual(len(rows), 2)
        first = next(row for row in rows if row["listing_id"] == 1)
        self.assertEqual(first["exchange_item_name"], "Payment item")
        self.assertEqual(first["exchange_quantity"], 3)
        self.assertIsNone(first["unit_price"])
        self.assertEqual(first["lowest_status"], "ZERO")

    def test_fastest_consumed_retains_barter_and_cash_and_street_types(self):
        rows = self.data["fastestConsumed"]
        barter = next(row for row in rows if row["source_id"] == 6 and row["consume_type"] == "成交")
        self.assertEqual(barter["exchange_item_id"], 200)
        self.assertEqual(barter["exchange_quantity"], 3)
        self.assertEqual(barter["exchange_item_name"], "Payment item")
        self.assertTrue(any(row["currency_type"] == "MONEY" and row["exchange_item_id"] is None for row in rows))
        street = next(row for row in rows if row["consume_type"] == "大街捡取")
        self.assertIsNone(street["exchange_item_id"])

    def test_empty_source_has_real_zero_totals_and_no_exchange_rows(self):
        self.assertEqual(self.empty["summary"]["active_barter_listing_count"], 0)
        self.assertEqual(self.empty["summary"]["barter_purchase_count"], 0)
        self.assertEqual(self.empty["barterSummary"], [])
        self.assertEqual(len(self.empty["dailyTrend"]), 14)


if __name__ == "__main__":
    unittest.main()
