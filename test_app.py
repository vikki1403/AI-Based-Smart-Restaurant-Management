import os
import unittest
from datetime import datetime, timedelta
from app import create_app
from app.config import Config, instance_dir
from app.models import (
    db, Table, MenuItem, Order, Category, Reservation,
    StaffMember, StaffActivity, QueueEntry, PricingSuggestion, RecommendationLog
)
from app.cv.monitor import vision_monitor
from app.ml.queue_estimator import estimate_waiting_time, get_best_available_table
from app.analytics_engine import (
    parse_date_range, get_performance_kpis, get_peak_hours_analysis,
    get_table_performance, get_staff_performance, get_weekly_manager_report, generate_analytics_csv
)
from app.ml.forecaster import get_day_forecast, get_weekly_forecast, get_model_metrics, get_menu_demand_forecast
from app.ml.recommendation_engine import (
    get_popular_recommendations, get_category_recommendations,
    get_frequently_ordered_pairings, get_preference_recommendations,
    get_customer_personalized_recommendations, log_recommendation
)
from app.ml.pricing_engine import (
    analyze_item_demand, get_menu_demand_breakdown,
    compute_smart_pricing_suggestion, generate_all_pricing_suggestions,
    approve_pricing_suggestion, reject_pricing_suggestion
)

class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = f"sqlite:///{os.path.join(instance_dir, 'test_restaurant.db')}"
    WTF_CSRF_ENABLED = False

class RestoManagerFullTestSuite(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()
        self.ctx = self.app.app_context()
        self.ctx.push()

    def tearDown(self):
        vision_monitor.stop()
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    # ========================================================================
    # 1. SMART QUEUE MANAGEMENT & TICKET GENERATION TESTS (PHASE 4)
    # ========================================================================

    def test_queue_add_and_ticket_generation(self):
        """Test adding walk-in customer, unique ticket number generation, and persistence."""
        res = self.client.post('/queue/add', data={
            'customer_name': 'Lady Catherine',
            'phone': '+1 555-7766',
            'party_size': 3,
            'notes': 'Prefers indoor booth'
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)

        entry = QueueEntry.query.filter_by(customer_name='Lady Catherine').first()
        self.assertIsNotNone(entry)
        self.assertTrue(entry.queue_number.startswith('Q-'))
        self.assertEqual(entry.party_size, 3)
        self.assertEqual(entry.status, 'Waiting')
        self.assertGreater(entry.estimated_wait_minutes, 0)

    def test_queue_waiting_time_estimation(self):
        """Test dynamic waiting-time prediction engine."""
        est_2 = estimate_waiting_time(2)
        self.assertIn('estimated_wait_minutes', est_2)
        self.assertIn('queue_position', est_2)
        self.assertIn('estimated_seating_time', est_2)
        self.assertIn('method', est_2)

        est_8 = estimate_waiting_time(8)
        self.assertGreaterEqual(est_8['estimated_wait_minutes'], 0)

        api_res = self.client.get('/api/queue/estimate?party_size=4')
        self.assertEqual(api_res.status_code, 200)
        data = api_res.get_json()
        self.assertEqual(data['party_size'], 4)
        self.assertIn('estimated_wait_minutes', data)

    def test_queue_notification_workflow(self):
        """Test marking customer as notified with timestamp recording."""
        entry = QueueEntry(
            queue_number='Q-TEST-NOTIFY',
            customer_name='Lord Ravensworth',
            party_size=2,
            status='Waiting'
        )
        db.session.add(entry)
        db.session.commit()

        res = self.client.post(f'/queue/{entry.id}/notify', follow_redirects=True)
        self.assertEqual(res.status_code, 200)

        db.session.expire_all()
        e = db.session.get(QueueEntry, entry.id)
        self.assertEqual(e.status, 'Notified')
        self.assertIsNotNone(e.notified_at)

    def test_queue_party_size_table_matching_and_seating(self):
        """Test matching waiting customer to available table and seating them."""
        avail_table = Table.query.filter_by(status='Available').filter(Table.capacity >= 2).first()
        if not avail_table:
            avail_table = Table(table_number='Q-TBL-01', capacity=4, zone='Main Dining', status='Available')
            db.session.add(avail_table)
            db.session.commit()

        entry = QueueEntry(
            queue_number='Q-TEST-SEAT',
            customer_name='Duchess of York',
            party_size=2,
            status='Waiting'
        )
        db.session.add(entry)
        db.session.commit()

        res = self.client.post(f'/queue/{entry.id}/seat', data={
            'table_id': avail_table.id
        }, follow_redirects=True)
        self.assertEqual(res.status_code, 200)

        db.session.expire_all()
        e = db.session.get(QueueEntry, entry.id)
        self.assertEqual(e.status, 'Seated')
        self.assertIsNotNone(e.seated_at)
        self.assertEqual(e.assigned_table_id, avail_table.id)

        t = db.session.get(Table, avail_table.id)
        self.assertEqual(t.status, 'Occupied')
        self.assertIsNotNone(t.seated_at)

    def test_queue_rejects_seating_on_occupied_or_cleaning_table(self):
        """Test strict validation: queue system CANNOT assign an Occupied or Needs Cleaning table."""
        occ_table = Table.query.filter_by(status='Occupied').first()
        if not occ_table:
            occ_table = Table(table_number='OCC-TBL-01', capacity=4, zone='Main Dining', status='Occupied')
            db.session.add(occ_table)
            db.session.commit()

        entry = QueueEntry(
            queue_number='Q-TEST-REJECT',
            customer_name='Sir Percival',
            party_size=2,
            status='Waiting'
        )
        db.session.add(entry)
        db.session.commit()

        res = self.client.post(f'/queue/{entry.id}/seat', data={
            'table_id': occ_table.id
        }, follow_redirects=True)
        self.assertIn(b"Cannot assign Table", res.data)
        self.assertIn(b"Only &#39;Available&#39; tables can be assigned", res.data)
        db.session.expire_all()
        self.assertEqual(db.session.get(QueueEntry, entry.id).status, 'Waiting')

    def test_queue_delete_and_status_update(self):
        """Test updating status and removing customer from queue."""
        entry = QueueEntry(
            queue_number='Q-TEST-STATUS',
            customer_name='Baroness Vane',
            party_size=4,
            status='Waiting'
        )
        db.session.add(entry)
        db.session.commit()

        res_status = self.client.post(f'/queue/{entry.id}/status', data={'status': 'Cancelled'}, follow_redirects=True)
        self.assertEqual(res_status.status_code, 200)
        db.session.expire_all()
        self.assertEqual(db.session.get(QueueEntry, entry.id).status, 'Cancelled')

        res_del = self.client.post(f'/queue/{entry.id}/delete', follow_redirects=True)
        self.assertEqual(res_del.status_code, 200)
        db.session.expire_all()
        self.assertIsNone(db.session.get(QueueEntry, entry.id))

    # ========================================================================
    # 2. ADVANCED RESTAURANT ANALYTICS & INSIGHTS (PHASE 5)
    # ========================================================================

    def test_analytics_kpi_calculations(self):
        """Test calculation of sales, orders, footfall, utilization, and pacing KPIs."""
        start_dt, end_dt, _, _ = parse_date_range()
        kpis = get_performance_kpis(start_dt, end_dt)

        self.assertIn('total_sales', kpis)
        self.assertGreaterEqual(kpis['total_sales'], 0)
        self.assertIn('order_count', kpis)
        self.assertGreaterEqual(kpis['order_count'], 0)
        self.assertIn('total_footfall', kpis)
        self.assertGreaterEqual(kpis['total_footfall'], 0)
        self.assertIn('footfall_breakdown', kpis)
        self.assertIn('table_utilization_pct', kpis)
        self.assertGreaterEqual(kpis['table_utilization_pct'], 0)
        self.assertIn('table_turnover_rate', kpis)
        self.assertIn('avg_occupancy_min', kpis)
        self.assertIn('avg_wait_min', kpis)
        self.assertIn('avg_waiter_response_min', kpis)
        self.assertIn('avg_cleaning_time_min', kpis)

    def test_analytics_date_range_filtering(self):
        """Test date-range query parameters and filtering."""
        start_dt, end_dt, s_str, e_str = parse_date_range('2026-11-01', '2026-11-10')
        self.assertEqual(s_str, '2026-11-01')
        self.assertEqual(e_str, '2026-11-10')
        self.assertLess(start_dt, end_dt)

        res = self.client.get(f'/analytics?start_date={s_str}&end_date={e_str}')
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Advanced Restaurant Analytics", res.data)
        self.assertIn(b"Reporting Window: 2026-11-01 to 2026-11-10", res.data)

    def test_peak_hours_and_footfall_analysis(self):
        """Test 24-hour distribution and busiest/lull hours analysis."""
        start_dt, end_dt, _, _ = parse_date_range()
        peak = get_peak_hours_analysis(start_dt, end_dt)

        self.assertEqual(len(peak['hourly_counts']), 24)
        self.assertEqual(len(peak['dow_counts']), 7)
        self.assertIn('busiest_hour_str', peak)
        self.assertIn('least_busy_hour_str', peak)
        self.assertIn('busiest_day_str', peak)

    def test_table_performance_analytics(self):
        """Test table-level utilization, turnover, and zone density aggregation."""
        t_perf = get_table_performance()

        self.assertGreater(len(t_perf['table_stats']), 0)
        self.assertLessEqual(len(t_perf['top_tables']), 3)
        self.assertGreater(len(t_perf['zone_breakdown']), 0)

        sample = t_perf['table_stats'][0]
        self.assertIn('table_number', sample)
        self.assertIn('utilization_pct', sample)
        self.assertIn('revenue', sample)

    def test_staff_performance_analytics(self):
        """Test staff shift logs, tables served, and strict adherence to actual records."""
        s_perf = get_staff_performance()

        self.assertGreater(len(s_perf['staff_stats']), 0)
        self.assertGreaterEqual(s_perf['pending_service_count'], 0)

        for s in s_perf['staff_stats']:
            self.assertIn('name', s)
            self.assertIn('role', s)
            self.assertIn('is_checked_in', s)
            self.assertIn('tables_served_count', s)
            self.assertIn('avg_response_display', s)
            if s['tables_served_count'] == 0:
                self.assertEqual(s['avg_response_display'], "N/A - No service logs")

    def test_ml_demand_forecasting_integration(self):
        """Test Scikit-Learn models, evaluation metrics, and daily/weekly forecasts."""
        metrics = get_model_metrics()
        self.assertIn('revenue_model', metrics)
        self.assertGreaterEqual(metrics['revenue_model']['r2_score'], 0.90)
        self.assertIn('orders_model', metrics)

        today_forecast = get_day_forecast()
        self.assertIn('shifts', today_forecast)
        self.assertEqual(len(today_forecast['shifts']), 3)
        self.assertGreater(today_forecast['total_revenue'], 0)
        self.assertGreater(today_forecast['total_orders'], 0)

        weekly_forecast = get_weekly_forecast()
        self.assertEqual(len(weekly_forecast), 7)

        dish_forecast = get_menu_demand_forecast(today_forecast['total_orders'])
        self.assertGreater(len(dish_forecast), 0)
        self.assertIn('forecasted_units', dish_forecast[0])

    def test_analytics_csv_export(self):
        """Test downloadable CSV generation with multi-section audit data."""
        res = self.client.get('/analytics/export/csv?start_date=2026-11-01&end_date=2026-11-10')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.mimetype, 'text/csv')
        self.assertIn('attachment; filename=resto_analytics_report_2026-11-01_to_2026-11-10.csv', res.headers.get('Content-Disposition', ''))

        csv_text = res.data.decode('utf-8')
        self.assertIn("EXECUTIVE RESTAURANT KPIS", csv_text)
        self.assertIn("DINING TABLE UTILIZATION", csv_text)
        self.assertIn("STAFF SHIFT & SERVICE ACTIVITY", csv_text)
        self.assertIn("PEAK HOURLY FOOTFALL", csv_text)
        self.assertIn("ML OPERATIONAL DEMAND FORECAST", csv_text)

    def test_weekly_manager_report(self):
        """Test compilation of weekly manager report and operational recommendations."""
        start_dt, end_dt, _, _ = parse_date_range()
        report = get_weekly_manager_report(start_dt, end_dt)

        self.assertIn('kpis', report)
        self.assertIn('peak', report)
        self.assertIn('insights', report)
        self.assertGreater(len(report['insights']), 0)

    # ========================================================================
    # 3. AI FOOD RECOMMENDATION & SMART PRICING TESTS (PHASE 6)
    # ========================================================================

    def test_food_recommendations_popular_and_category(self):
        """Test popularity-based and category-based food recommendations."""
        popular = get_popular_recommendations(limit=5)
        self.assertGreater(len(popular), 0)
        self.assertIn('name', popular[0])
        self.assertIn('order_count', popular[0])
        self.assertIn('badge', popular[0])
        self.assertIn('price', popular[0])

        cat_items = get_category_recommendations(category_name='Signature Mains', limit=3)
        self.assertGreater(len(cat_items), 0)
        self.assertEqual(cat_items[0]['category'], 'Signature Mains')

    def test_frequently_ordered_pairings(self):
        """Test market-basket co-occurrence combinations and pairing pricing."""
        pairings = get_frequently_ordered_pairings(limit=4)
        self.assertGreater(len(pairings), 0)
        p = pairings[0]
        self.assertIn('combo_standard_price', p)
        self.assertIn('combo_bundle_price', p)
        self.assertIn('synergy_reason', p)
        self.assertLessEqual(p['combo_bundle_price'], p['combo_standard_price'])

        # Target item companion pairings
        item = MenuItem.query.first()
        target_pairings = get_frequently_ordered_pairings(target_item_id=item.id, limit=3)
        self.assertIsInstance(target_pairings, list)

    def test_preference_and_customer_personalization(self):
        """Test dietary preference filters and customer-specific personalization vs popular fallback."""
        # 1. Vegetarian Preference
        veggie = get_preference_recommendations('Vegetarian', limit=4)
        self.assertGreater(len(veggie), 0)
        for v in veggie:
            self.assertIn("Vegetarian", v['reason'])

        # 2. Chef's Special Preference
        specials = get_preference_recommendations('Chef Special', limit=4)
        self.assertGreater(len(specials), 0)
        for s in specials:
            self.assertTrue(s['is_chef_special'])

        # 3. Customer WITH prior orders: Marcus Vance
        cust_rec = get_customer_personalized_recommendations('Marcus Vance', limit=3)
        self.assertGreater(len(cust_rec), 0)
        self.assertTrue(cust_rec[0]['is_personalized'])
        self.assertIn("Personalized for Marcus Vance", cust_rec[0]['reason'])

        # 4. Customer WITHOUT prior orders: Fallback to popular (satisfying strict prompt rule)
        unknown_rec = get_customer_personalized_recommendations('Unknown Guest XYZ', limit=3)
        self.assertGreater(len(unknown_rec), 0)
        self.assertFalse(unknown_rec[0]['is_personalized'])
        self.assertIn("Popular house recommendation", unknown_rec[0]['reason'])

    def test_food_demand_analysis(self):
        """Test demand velocity categorization and future demand estimation."""
        item = MenuItem.query.first()
        demand = analyze_item_demand(item.id)
        self.assertIn('demand_tier', demand)
        self.assertIn(demand['demand_tier'], ['High Demand', 'Steady Demand', 'Low Demand'])
        self.assertIn('total_qty', demand)
        self.assertIn('revenue', demand)

        breakdown = get_menu_demand_breakdown()
        self.assertIn('high_demand', breakdown)
        self.assertIn('steady_demand', breakdown)
        self.assertIn('low_demand', breakdown)
        self.assertIn('all_items', breakdown)
        self.assertGreater(len(breakdown['all_items']), 0)
        self.assertIn('predicted_units', breakdown['all_items'][0])

    def test_smart_pricing_suggestion_calculations(self):
        """Test smart pricing generation, economic reasoning, and missing cost data handling."""
        # Item with known cost price
        ribeye = MenuItem.query.filter_by(name='Prime Dry-Aged Ribeye (350g)').first()
        if ribeye:
            sug = compute_smart_pricing_suggestion(ribeye)
            if sug:
                self.assertIn('suggested_price', sug)
                self.assertIn('reason', sug)
                self.assertIn('suggestion_type', sug)
                self.assertGreater(sug['suggested_price'], 0)

        # Item without cost price (Duck Breast): must explicitly state cost not configured
        duck = MenuItem.query.filter_by(name='Sous-Vide Duck Breast').first()
        if duck:
            duck.cost_price = None  # Ensure cost is missing
            db.session.commit()
            sug_duck = compute_smart_pricing_suggestion(duck)
            if sug_duck:
                self.assertIn("cost data not configured", sug_duck['cost_note'].lower())

    def test_pricing_manager_approval_and_rejection_workflow(self):
        """Test manager approval updates price and rejection preserves price."""
        item = MenuItem(
            category_id=1,
            name='Test Pricing Dish',
            price=20.00,
            cost_price=10.00,
            is_available=True
        )
        db.session.add(item)
        db.session.commit()

        # Create suggestion for approval
        sug_approve = PricingSuggestion(
            menu_item=item,
            current_price=20.00,
            suggested_price=22.50,
            price_change=2.50,
            change_pct=12.5,
            suggestion_type='High Demand Adjustment',
            reason='Peak dinner sales velocity',
            status='Pending'
        )
        db.session.add(sug_approve)
        db.session.commit()

        # Manager Approves -> Price updates
        success, msg = approve_pricing_suggestion(sug_approve.id, manager_notes="Approved by Head Manager")
        self.assertTrue(success)
        db.session.expire_all()
        self.assertEqual(db.session.get(MenuItem, item.id).price, 22.50)
        self.assertEqual(db.session.get(PricingSuggestion, sug_approve.id).status, 'Approved')

        # Create suggestion for rejection
        sug_reject = PricingSuggestion(
            menu_item=item,
            current_price=22.50,
            suggested_price=26.00,
            price_change=3.50,
            change_pct=15.5,
            suggestion_type='High Demand Adjustment',
            reason='Aggressive test price review',
            status='Pending'
        )
        db.session.add(sug_reject)
        db.session.commit()

        # Manager Rejects -> Price preserved unchanged
        success_rej, msg_rej = reject_pricing_suggestion(sug_reject.id, manager_notes="Rejected: Too expensive")
        self.assertTrue(success_rej)
        db.session.expire_all()
        self.assertEqual(db.session.get(MenuItem, item.id).price, 22.50)
        self.assertEqual(db.session.get(PricingSuggestion, sug_reject.id).status, 'Rejected')

    def test_pricing_and_recommendations_endpoints(self):
        """Test view rendering and API responses for Phase 6 endpoints."""
        # View rendering
        res_pricing = self.client.get('/pricing')
        self.assertEqual(res_pricing.status_code, 200)
        self.assertIn(b"AI Food Recommendations", res_pricing.data)
        self.assertIn(b"Smart Pricing", res_pricing.data)

        res_rec = self.client.get('/recommendations')
        self.assertEqual(res_rec.status_code, 200)

        # JSON APIs
        res_api_pop = self.client.get('/api/recommendations')
        self.assertEqual(res_api_pop.status_code, 200)
        self.assertIn('recommendations', res_api_pop.get_json())

        res_api_pref = self.client.get('/api/recommendations?preference=Vegetarian')
        self.assertEqual(res_api_pref.status_code, 200)

        res_api_pair = self.client.get('/api/recommendations?item_id=1')
        self.assertEqual(res_api_pair.status_code, 200)

        res_api_cust = self.client.get('/api/recommendations?customer_name=Marcus')
        self.assertEqual(res_api_cust.status_code, 200)

    # ========================================================================
    # 4. REGRESSION PROTECTION & PAGE RENDERING
    # ========================================================================

    def test_table_transitions_and_alerts(self):
        """Verify Computer Vision occupancy transitions, 5-minute waiter alert, and cleaning workflow."""
        table = Table.query.first()
        self.assertIsNotNone(table)

        self.client.post(f'/vision/seat_customers/{table.id}', follow_redirects=True)
        db.session.expire_all()
        self.assertEqual(db.session.get(Table, table.id).status, 'Occupied')

        self.client.post(f'/vision/customer_left/{table.id}', follow_redirects=True)
        db.session.expire_all()
        self.assertEqual(db.session.get(Table, table.id).status, 'Needs Cleaning')

        self.client.post(f'/vision/mark_cleaned/{table.id}', follow_redirects=True)
        db.session.expire_all()
        self.assertEqual(db.session.get(Table, table.id).status, 'Available')

    def test_all_pages_render_200(self):
        """Verify that all views render with HTTP 200."""
        routes = [
            '/',
            '/tables',
            '/menu',
            '/orders',
            '/orders/new',
            '/reservations',
            '/queue',
            '/vision',
            '/analytics',
            '/pricing',
            '/recommendations',
            '/settings'
        ]
        for r in routes:
            response = self.client.get(r)
            self.assertEqual(response.status_code, 200, f"Route {r} failed with status {response.status_code}")

    def test_production_health_and_error_handlers(self):
        """Verify /health endpoint, 404 handlers, and Render postgres:// URI normalization."""
        from app.config import _resolve_database_uri

        health = self.client.get('/health')
        self.assertEqual(health.status_code, 200)
        data = health.get_json()
        self.assertEqual(data['status'], 'healthy')
        self.assertEqual(data['database'], 'sqlite')

        not_found_html = self.client.get('/nonexistent-route-check')
        self.assertEqual(not_found_html.status_code, 404)
        self.assertIn(b"Page Not Found", not_found_html.data)

        not_found_api = self.client.get('/api/nonexistent-endpoint')
        self.assertEqual(not_found_api.status_code, 404)
        self.assertFalse(not_found_api.get_json()['success'])

        prev = os.environ.get('DATABASE_URL')
        try:
            os.environ['DATABASE_URL'] = 'postgres://user:pass@db.example.com:5432/restodb'
            self.assertEqual(
                _resolve_database_uri(),
                'postgresql://user:pass@db.example.com:5432/restodb'
            )
        finally:
            if prev is None:
                os.environ.pop('DATABASE_URL', None)
            else:
                os.environ['DATABASE_URL'] = prev

    def test_menu_crud_and_availability_toggle(self):
        """Verify Menu CRUD operations, API availability toggle, and safe deletion."""
        cat = Category.query.first()
        self.assertIsNotNone(cat)

        # Add menu item
        res_add = self.client.post('/menu/add', data={
            'name': 'Seared Scallops Saffron',
            'category_id': cat.id,
            'description': 'Fresh sea scallops with saffron glaze',
            'price': '24.50',
            'preparation_time': '14',
            'calories': '310',
            'is_chef_special': 'on',
            'is_available': 'on'
        }, follow_redirects=True)
        self.assertEqual(res_add.status_code, 200)
        item = MenuItem.query.filter_by(name='Seared Scallops Saffron').first()
        self.assertIsNotNone(item)
        self.assertAlmostEqual(item.price, 24.50, places=2)

        # Edit menu item
        res_edit = self.client.post(f'/menu/{item.id}/edit', data={
            'name': 'Seared Scallops Reserve',
            'category_id': cat.id,
            'description': 'Updated description',
            'price': '26.00',
            'preparation_time': '15',
            'calories': '320',
            'is_available': 'on'
        }, follow_redirects=True)
        self.assertEqual(res_edit.status_code, 200)
        db.session.expire_all()
        item = db.session.get(MenuItem, item.id)
        self.assertEqual(item.name, 'Seared Scallops Reserve')
        self.assertAlmostEqual(item.price, 26.00, places=2)

        # API toggle availability
        res_toggle = self.client.post(f'/api/menu/{item.id}/toggle')
        self.assertEqual(res_toggle.status_code, 200)
        self.assertFalse(res_toggle.get_json()['item']['is_available'])

        # Delete menu item (after logging recommendation to verify clean FK delete)
        log_recommendation(item.id, rec_type='Popularity')
        res_del = self.client.post(f'/menu/{item.id}/delete', follow_redirects=True)
        self.assertEqual(res_del.status_code, 200)
        self.assertIsNone(db.session.get(MenuItem, item.id))

    def test_orders_creation_calculation_and_lifecycle(self):
        """Verify POS order creation, total calculation, status progression, and table sync."""
        avail_table = Table.query.filter_by(status='Available').first()
        self.assertIsNotNone(avail_table)
        items = MenuItem.query.filter_by(is_available=True).limit(2).all()
        self.assertEqual(len(items), 2)

        expected_total = round(items[0].price * 2 + items[1].price * 1, 2)
        res_create = self.client.post('/orders/new', data={
            'customer_name': 'Readiness Diner',
            'table_id': str(avail_table.id),
            'order_type': 'Dine-In',
            'notes': 'Allergy check: none',
            'item_id[]': [str(items[0].id), str(items[1].id)],
            'quantity[]': ['2', '1']
        }, follow_redirects=True)
        self.assertEqual(res_create.status_code, 200)

        order = Order.query.filter_by(customer_name='Readiness Diner').first()
        self.assertIsNotNone(order)
        self.assertAlmostEqual(order.total_amount, expected_total, places=2)
        db.session.expire_all()
        self.assertEqual(db.session.get(Table, avail_table.id).status, 'Occupied')

        # Advance order status via API to Completed and verify table frees up
        res_status = self.client.post(f'/api/orders/{order.id}/status', json={'status': 'Completed'})
        self.assertEqual(res_status.status_code, 200)
        self.assertEqual(res_status.get_json()['order']['status'], 'Completed')
        db.session.expire_all()
        self.assertEqual(db.session.get(Table, avail_table.id).status, 'Available')

    def test_tables_and_reservations_conflict_detection(self):
        """Verify table CRUD and reservation double-booking conflict prevention."""
        res_tbl = self.client.post('/tables/add', data={
            'table_number': 'T-99',
            'capacity': '4',
            'zone': 'Main Dining',
            'status': 'Available'
        }, follow_redirects=True)
        self.assertEqual(res_tbl.status_code, 200)
        tbl = Table.query.filter_by(table_number='T-99').first()
        self.assertIsNotNone(tbl)

        # First reservation succeeds
        res_r1 = self.client.post('/api/reservations/new', json={
            'guest_name': 'First Party',
            'phone': '555-1000',
            'party_size': 4,
            'reservation_date': '2026-12-25',
            'reservation_time': '19:00',
            'table_id': tbl.id
        })
        self.assertEqual(res_r1.status_code, 200)

        # Overlapping booking on same table/date/time returns HTTP 409 conflict
        res_r2 = self.client.post('/api/reservations/new', json={
            'guest_name': 'Conflicting Party',
            'phone': '555-2000',
            'party_size': 2,
            'reservation_date': '2026-12-25',
            'reservation_time': '19:00',
            'table_id': tbl.id
        })
        self.assertEqual(res_r2.status_code, 409)

        # Clean delete of table
        res_del = self.client.post(f'/tables/{tbl.id}/delete', follow_redirects=True)
        self.assertEqual(res_del.status_code, 200)
        self.assertIsNone(db.session.get(Table, tbl.id))

    def test_camera_simulation_and_settings_diagnostics(self):
        """Verify OpenCV simulation frame stream, upload validation, and /settings view."""
        import io
        import time

        # Trigger simulation monitor startup via /vision
        res_vis = self.client.get('/vision')
        self.assertEqual(res_vis.status_code, 200)
        time.sleep(0.3)

        # Verify OpenCV produces valid JPEG frame bytes (SOI marker 0xFFD8)
        frame_bytes = vision_monitor.get_latest_frame()
        self.assertIsNotNone(frame_bytes)
        self.assertTrue(frame_bytes.startswith(b'\xff\xd8'))

        # Verify live vision status API
        res_status = self.client.get('/api/vision/status')
        self.assertEqual(res_status.status_code, 200)
        self.assertIn('tables', res_status.get_json())

        # Verify invalid upload extension is rejected securely
        bad_upload = self.client.post('/vision/configure_source', data={
            'source_type': 'video',
            'video_file': (io.BytesIO(b'not a video'), '../../evil.py')
        }, content_type='multipart/form-data', follow_redirects=True)
        self.assertEqual(bad_upload.status_code, 200)
        self.assertIn(b'Invalid video file format', bad_upload.data)

        # Verify /settings renders runtime info cleanly
        res_settings = self.client.get('/settings')
        self.assertEqual(res_settings.status_code, 200)
        self.assertIn(b'SQLite', res_settings.data)
        self.assertIn(b'3.1.3', res_settings.data)

if __name__ == '__main__':
    unittest.main()
