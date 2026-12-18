from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from app.models import db, MenuItem, PricingSuggestion, RecommendationLog, Category
from app.ml.recommendation_engine import (
    get_popular_recommendations, get_category_recommendations,
    get_frequently_ordered_pairings, get_preference_recommendations,
    get_customer_personalized_recommendations, log_recommendation
)
from app.ml.pricing_engine import (
    get_menu_demand_breakdown, generate_all_pricing_suggestions,
    approve_pricing_suggestion, reject_pricing_suggestion
)

pricing_bp = Blueprint('pricing', __name__)

@pricing_bp.route('/pricing')
@pricing_bp.route('/recommendations')
def recommendations_dashboard():
    """Manager Recommendation & Smart Menu Pricing Dashboard."""
    # Ensure fresh suggestions are available for review
    generate_all_pricing_suggestions()

    # 1. Food Demand Analysis
    demand_data = get_menu_demand_breakdown()

    # 2. Popular & Combo Recommendations
    popular_items = get_popular_recommendations(limit=6)
    pairings = get_frequently_ordered_pairings(limit=5)
    pref_items = get_preference_recommendations(preference='Chef Special', limit=4)

    # 3. Pricing Suggestions & Decision Logs
    pending_suggestions = PricingSuggestion.query.filter_by(status='Pending').order_by(PricingSuggestion.created_at.desc()).all()
    history_suggestions = PricingSuggestion.query.filter(PricingSuggestion.status != 'Pending').order_by(PricingSuggestion.decided_at.desc()).limit(20).all()

    # 4. Recommendation Audit Logs
    rec_logs = RecommendationLog.query.order_by(RecommendationLog.created_at.desc()).limit(10).all()

    # Aggregates
    pending_count = len(pending_suggestions)
    approved_count = PricingSuggestion.query.filter_by(status='Approved').count()
    rejected_count = PricingSuggestion.query.filter_by(status='Rejected').count()
    high_demand_count = len(demand_data['high_demand'])
    low_demand_count = len(demand_data['low_demand'])

    categories = Category.query.all()

    return render_template(
        'pricing_recommendations.html',
        page_title='AI Menu Recommendations & Smart Pricing',
        active_page='pricing',
        demand=demand_data,
        popular_items=popular_items,
        pairings=pairings,
        pref_items=pref_items,
        pending_suggestions=pending_suggestions,
        history_suggestions=history_suggestions,
        rec_logs=rec_logs,
        pending_count=pending_count,
        approved_count=approved_count,
        rejected_count=rejected_count,
        high_demand_count=high_demand_count,
        low_demand_count=low_demand_count,
        categories=categories
    )


@pricing_bp.route('/pricing/<int:suggestion_id>/approve', methods=['POST'])
def approve_suggestion(suggestion_id):
    """Manager approves proposed menu pricing change."""
    notes = request.form.get('notes', '').strip()
    success, msg = approve_pricing_suggestion(suggestion_id, manager_notes=notes if notes else None)
    if success:
        flash(msg, 'success')
    else:
        flash(msg, 'danger')
    return redirect(url_for('pricing.recommendations_dashboard'))


@pricing_bp.route('/pricing/<int:suggestion_id>/reject', methods=['POST'])
def reject_suggestion(suggestion_id):
    """Manager rejects proposed menu pricing change."""
    notes = request.form.get('notes', '').strip()
    success, msg = reject_pricing_suggestion(suggestion_id, manager_notes=notes if notes else None)
    if success:
        flash(msg, 'info')
    else:
        flash(msg, 'danger')
    return redirect(url_for('pricing.recommendations_dashboard'))


@pricing_bp.route('/pricing/generate', methods=['POST'])
def trigger_generate_suggestions():
    """Manually trigger smart pricing recalculation."""
    sugs = generate_all_pricing_suggestions()
    flash(f"Refreshed smart pricing analysis: {len(sugs)} pending suggestion(s) available for manager review.", 'success')
    return redirect(url_for('pricing.recommendations_dashboard'))


# ============================================================================
# API ENDPOINTS FOR CLIENT-SIDE WORKFLOW INTEGRATION
# ============================================================================

@pricing_bp.route('/api/recommendations', methods=['GET'])
def api_recommendations():
    """
    JSON API providing live recommendations:
    - Query by preference: /api/recommendations?preference=Vegetarian
    - Query by customer: /api/recommendations?customer_name=Marcus
    - Query by item pairings: /api/recommendations?item_id=4
    - Query by category: /api/recommendations?category_id=1
    """
    preference = request.args.get('preference')
    customer_name = request.args.get('customer_name')
    item_id = request.args.get('item_id', type=int)
    category_id = request.args.get('category_id', type=int)

    if item_id:
        pairings = get_frequently_ordered_pairings(target_item_id=item_id, limit=4)
        return jsonify({'type': 'item_pairings', 'target_item_id': item_id, 'recommendations': pairings})

    if preference:
        items = get_preference_recommendations(preference=preference, limit=6)
        return jsonify({'type': 'preference', 'preference': preference, 'recommendations': items})

    if customer_name:
        items = get_customer_personalized_recommendations(customer_name=customer_name, limit=4)
        return jsonify({'type': 'customer_personalized', 'customer_name': customer_name, 'recommendations': items})

    if category_id:
        items = get_category_recommendations(category_id=category_id, limit=4)
        return jsonify({'type': 'category', 'category_id': category_id, 'recommendations': items})

    popular = get_popular_recommendations(limit=6)
    return jsonify({'type': 'popular', 'recommendations': popular})

