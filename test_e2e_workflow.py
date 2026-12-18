"""
Comprehensive End-to-End Integration Test for AI-Based Smart Restaurant Management System.
Validates the complete 16-step operational lifecycle requested in Phase 7.
"""
import unittest
import os
import json
from datetime import datetime, timedelta
from app import create_app
from app.config import Config, instance_dir
from app.models import (
    db, Table, MenuItem, Order, OrderItem, Reservation,
    StaffMember, StaffActivity, QueueEntry, PricingSuggestion, RecommendationLog
)
from app.cv.monitor import vision_monitor
from app.ml.queue_estimator import estimate_waiting_time, get_best_available_table
from app.ml.forecaster import get_day_forecast, get_weekly_forecast
from app.ml.recommendation_engine import get_popular_recommendations, get_frequently_ordered_pairings
from app.ml.pricing_engine import generate_all_pricing_suggestions

class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = f"sqlite:///{os.path.join(instance_dir, 'e2e_test_restaurant.db')}"
    SQLALCHEMY_ENGINE_OPTIONS = {}
    WTF_CSRF_ENABLED = False

class RestaurantE2EWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()
        self.app_context = self.app.app_context()
        self.app_context.push()

    def tearDown(self):
        vision_monitor.stop()
        db.session.remove()
        db.drop_all()
        self.app_context.pop()

    def test_full_16_step_restaurant_workflow(self):
        print("\n=======================================================")
        print(" EXECUTING 16-STEP COMPLETE WORKFLOW INTEGRATION TEST")
        print("=======================================================")

        # -----------------------------------------------------
        # STEP 1: Start the restaurant application
        # -----------------------------------------------------
        print("STEP 1: Starting restaurant application and verifying health...")
        res = self.client.get('/')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"AURA LUXE", res.data)
        print("  [PASSED] Application initialized, database seeded, index 200 OK.")

        # -----------------------------------------------------
        # STEP 2: Detect available and occupied tables
        # -----------------------------------------------------
        print("STEP 2: Querying table statuses and floor map...")
        res_tables = self.client.get('/tables')
        self.assertEqual(res_tables.status_code, 200)
        tables = Table.query.all()
        self.assertGreater(len(tables), 0)
        avail = sum(1 for t in tables if t.status == 'Available')
        occ = sum(1 for t in tables if t.status == 'Occupied')
        print(f"  [PASSED] Detected {len(tables)} tables ({avail} Available, {occ} Occupied).")

        # -----------------------------------------------------
        # STEP 3: Register a customer service request
        # -----------------------------------------------------
        target_table = Table.query.filter_by(status='Occupied').first()
        if not target_table:
            target_table = tables[0]
            target_table.status = 'Occupied'
            target_table.seated_at = datetime.utcnow()
            db.session.commit()

        print(f"STEP 3: Registering service request at Table {target_table.table_number}...")
        res_req = self.client.post(f"/vision/service_request/{target_table.id}", headers={'Accept': 'application/json'})
        self.assertEqual(res_req.status_code, 200)
        db.session.refresh(target_table)
        self.assertEqual(target_table.service_status, 'Requested')
        self.assertIsNotNone(target_table.service_requested_at)
        print(f"  [PASSED] Service request recorded for Table {target_table.table_number}.")

        # -----------------------------------------------------
        # STEP 4: Verify the 5-minute waiter alert
        # -----------------------------------------------------
        print("STEP 4: Verifying 5-minute waiter response alert threshold...")
        # Artificially set request timestamp back by 320 seconds (> 300s threshold)
        target_table.service_requested_at = datetime.utcnow() - timedelta(seconds=320)
        db.session.commit()

        res_vision = self.client.get('/vision')
        self.assertEqual(res_vision.status_code, 200)
        # Check that table number appears under active alerts
        self.assertIn(target_table.table_number.encode(), res_vision.data)
        self.assertIn(b"WAITER RESPONSE DELAY ALERT", res_vision.data)
        print("  [PASSED] 5-minute waiter response alert triggered and rendered on dashboard.")

        # -----------------------------------------------------
        # STEP 5: Record staff arrival and service completion
        # -----------------------------------------------------
        server = StaffMember.query.first()
        print(f"STEP 5: Staff {server.name} attending service request at Table {target_table.table_number}...")
        res_attend = self.client.post(
            f"/vision/attend_service/{target_table.id}",
            data={'staff_id': server.id},
            headers={'Accept': 'application/json'}
        )
        self.assertEqual(res_attend.status_code, 200)
        db.session.refresh(target_table)
        self.assertEqual(target_table.service_status, 'None')
        self.assertIsNone(target_table.service_requested_at)
        # Check staff activity log
        activity = StaffActivity.query.filter_by(table_id=target_table.id, action_type='Service Attended').first()
        self.assertIsNotNone(activity)
        print(f"  [PASSED] Service request resolved and logged to StaffActivity (ID: {activity.id}).")

        # -----------------------------------------------------
        # STEP 6: Mark customers as departed
        # -----------------------------------------------------
        print(f"STEP 6: Marking customers departed from Table {target_table.table_number}...")
        res_leave = self.client.post(f"/vision/customer_left/{target_table.id}", headers={'Accept': 'application/json'})
        self.assertEqual(res_leave.status_code, 200)
        db.session.refresh(target_table)
        self.assertEqual(target_table.status, 'Needs Cleaning')
        self.assertIsNotNone(target_table.vacated_at)
        print(f"  [PASSED] Table {target_table.table_number} transitioned to 'Needs Cleaning'.")

        # -----------------------------------------------------
        # STEP 7: Generate cleaning alerts
        # -----------------------------------------------------
        print("STEP 7: Verifying sanitation cleaning alert tracking...")
        # Artificially set vacated_at back by 620 seconds (> 600s threshold)
        target_table.vacated_at = datetime.utcnow() - timedelta(seconds=620)
        db.session.commit()

        res_vis_clean = self.client.get('/vision')
        self.assertEqual(res_vis_clean.status_code, 200)
        self.assertIn(b"Needs Cleaning", res_vis_clean.data)
        print("  [PASSED] Table sanitation alert active and monitored.")

        # -----------------------------------------------------
        # STEP 8: Confirm table cleaning
        # -----------------------------------------------------
        print(f"STEP 8: Sanitizing Table {target_table.table_number} and returning to Available...")
        res_cleaned = self.client.post(
            f"/vision/mark_cleaned/{target_table.id}",
            data={'staff_id': server.id},
            headers={'Accept': 'application/json'}
        )
        self.assertEqual(res_cleaned.status_code, 200)
        db.session.refresh(target_table)
        self.assertEqual(target_table.status, 'Available')
        self.assertIsNone(target_table.vacated_at)
        print(f"  [PASSED] Table {target_table.table_number} cleaned and back in Available pool.")

        # -----------------------------------------------------
        # STEP 9: Add new customers to the waiting queue
        # -----------------------------------------------------
        print("STEP 9: Adding walk-in party 'Wellington Group' (party of 4) to queue...")
        res_q_add = self.client.post(
            '/queue/add',
            data={'customer_name': 'Wellington Group', 'phone': '555-0199', 'party_size': 4, 'notes': 'VIP terrace preference'},
            follow_redirects=True
        )
        self.assertEqual(res_q_add.status_code, 200)
        new_q = QueueEntry.query.filter_by(customer_name='Wellington Group').first()
        self.assertIsNotNone(new_q)
        self.assertTrue(new_q.queue_number.startswith('Q-'))
        print(f"  [PASSED] Customer queued with unique ticket {new_q.queue_number}.")

        # -----------------------------------------------------
        # STEP 10: Recommend suitable available tables
        # -----------------------------------------------------
        print("STEP 10: Running smart table matching algorithm for party of 4...")
        rec_table = get_best_available_table(party_size=4)
        self.assertIsNotNone(rec_table)
        self.assertEqual(rec_table.status, 'Available')
        self.assertGreaterEqual(rec_table.capacity, 4)
        print(f"  [PASSED] Algorithm recommended Table {rec_table.table_number} (Capacity: {rec_table.capacity}).")

        # -----------------------------------------------------
        # STEP 11: Assign customers to tables
        # -----------------------------------------------------
        print(f"STEP 11: Seating {new_q.customer_name} at Table {rec_table.table_number}...")
        res_seat = self.client.post(
            f"/queue/{new_q.id}/seat",
            data={'table_id': rec_table.id},
            follow_redirects=True
        )
        self.assertEqual(res_seat.status_code, 200)
        db.session.refresh(new_q)
        db.session.refresh(rec_table)
        self.assertEqual(new_q.status, 'Seated')
        self.assertEqual(rec_table.status, 'Occupied')
        self.assertIsNotNone(rec_table.seated_at)
        print(f"  [PASSED] Party seated. QueueEntry status='Seated', Table {rec_table.table_number} status='Occupied'.")

        # -----------------------------------------------------
        # STEP 12: Generate restaurant analytics
        # -----------------------------------------------------
        print("STEP 12: Querying Analytics Dashboard and testing CSV export...")
        res_analytics = self.client.get('/analytics')
        self.assertEqual(res_analytics.status_code, 200)
        self.assertIn(b"Executive Operational KPIs", res_analytics.data)

        res_csv = self.client.get('/analytics/export/csv')
        self.assertEqual(res_csv.status_code, 200)
        self.assertIn(b"EXECUTIVE RESTAURANT KPIS", res_csv.data)
        print("  [PASSED] Analytics calculated successfully; downloadable CSV validated.")

        # -----------------------------------------------------
        # STEP 13: Display ML demand forecasts
        # -----------------------------------------------------
        print("STEP 13: Running Scikit-Learn daily and weekly demand forecasts...")
        today_fc = get_day_forecast()
        self.assertIn('total_revenue', today_fc)
        self.assertIn('total_orders', today_fc)
        self.assertIn('peak_shift', today_fc)
        self.assertGreater(today_fc['total_revenue'], 0)

        week_fc = get_weekly_forecast()
        self.assertEqual(len(week_fc), 7)
        print(f"  [PASSED] ML models generated 7-day outlook. Peak shift today: {today_fc['peak_shift']}.")

        # -----------------------------------------------------
        # STEP 14: Generate food recommendations
        # -----------------------------------------------------
        print("STEP 14: Generating popularity and market basket recommendations...")
        popular = get_popular_recommendations(limit=5)
        self.assertGreater(len(popular), 0)
        pairings = get_frequently_ordered_pairings(limit=4)
        print(f"  [PASSED] Top recommendation: '{popular[0]['name']}'. Market-basket combinations generated: {len(pairings)}.")

        # -----------------------------------------------------
        # STEP 15: Generate smart pricing suggestions
        # -----------------------------------------------------
        print("STEP 15: Generating smart pricing proposals with cost-margin checks...")
        suggestions = generate_all_pricing_suggestions()
        self.assertGreater(len(suggestions), 0)
        pending_sugg = [s for s in suggestions if s.status == 'Pending']
        self.assertGreater(len(pending_sugg), 0)
        first_sugg = pending_sugg[0]
        print(f"  [PASSED] Proposal generated for '{first_sugg.menu_item.name}': {first_sugg.current_price:.2f} -> {first_sugg.suggested_price:.2f} ({first_sugg.suggestion_type}).")

        # -----------------------------------------------------
        # STEP 16: Verify manager approval and rejection
        # -----------------------------------------------------
        print("STEP 16: Verifying manager approval updates price and rejection preserves price...")
        first_sugg_id = first_sugg.id
        item_id = first_sugg.menu_item_id
        item_to_approve = db.session.get(MenuItem, item_id)
        original_price = item_to_approve.price
        target_price = first_sugg.suggested_price

        # Approve proposal
        res_approve = self.client.post(
            f"/pricing/{first_sugg_id}/approve",
            data={'manager_notes': 'End-to-End Test Approval'},
            follow_redirects=True
        )
        self.assertEqual(res_approve.status_code, 200)
        db.session.expire_all()
        first_sugg = db.session.get(PricingSuggestion, first_sugg_id)
        item_to_approve = db.session.get(MenuItem, item_id)
        self.assertEqual(first_sugg.status, 'Approved')
        self.assertAlmostEqual(item_to_approve.price, target_price, places=2)
        print(f"  [PASSED] Approval: MenuItem price updated from {original_price:.2f} to {item_to_approve.price:.2f}.")

        # Create another suggestion to test rejection
        second_sugg = PricingSuggestion(
            menu_item_id=item_id,
            current_price=item_to_approve.price,
            suggested_price=item_to_approve.price + 5.0,
            price_change=5.0,
            change_pct=15.0,
            suggestion_type='High Demand Adjustment',
            reason='Test rejection flow',
            demand_trend='High Surge',
            status='Pending'
        )
        db.session.add(second_sugg)
        db.session.commit()
        second_sugg_id = second_sugg.id

        price_before_reject = item_to_approve.price
        res_reject = self.client.post(
            f"/pricing/{second_sugg_id}/reject",
            data={'manager_notes': 'Too steep for loyalty guests'},
            follow_redirects=True
        )
        self.assertEqual(res_reject.status_code, 200)
        db.session.expire_all()
        second_sugg = db.session.get(PricingSuggestion, second_sugg_id)
        item_to_approve = db.session.get(MenuItem, item_id)
        self.assertEqual(second_sugg.status, 'Rejected')
        self.assertEqual(item_to_approve.price, price_before_reject)
        print(f"  [PASSED] Rejection: Suggestion marked 'Rejected'; MenuItem price preserved at {item_to_approve.price:.2f}.")

        print("=======================================================")
        print(" ALL 16 STEPS OF WORKFLOW VERIFIED SUCCESSFULLY!")
        print("=======================================================\n")

if __name__ == '__main__':
    unittest.main()
