import os
import json
from datetime import datetime, timedelta
import joblib
import numpy as np
import pandas as pd
from app.ml.train_models import train_demand_forecasting_models, MODELS_DIR

# Feature columns required by Scikit-Learn models
FEATURE_COLUMNS = [
    'day_of_week', 'is_weekend', 'month', 'is_holiday', 'special_event',
    'marketing_promotion', 'reservations_count',
    'service_shift_Dinner', 'service_shift_Late Night', 'service_shift_Lunch',
    'weather_condition_Clear', 'weather_condition_Cold', 'weather_condition_Pleasant', 'weather_condition_Rainy'
]

_models_cache = {}

def get_model_artifacts():
    """Load or train Scikit-Learn models and return dictionary of models."""
    global _models_cache
    rev_path = os.path.join(MODELS_DIR, 'revenue_model.pkl')
    ord_path = os.path.join(MODELS_DIR, 'orders_model.pkl')
    rush_path = os.path.join(MODELS_DIR, 'rush_model.pkl')
    metrics_path = os.path.join(MODELS_DIR, 'model_metrics.json')

    if not (os.path.exists(rev_path) and os.path.exists(ord_path) and os.path.exists(rush_path) and os.path.exists(metrics_path)):
        # Train models if artifacts are missing
        train_demand_forecasting_models()

    if not _models_cache:
        try:
            _models_cache['revenue'] = joblib.load(rev_path)
            _models_cache['orders'] = joblib.load(ord_path)
            _models_cache['rush'] = joblib.load(rush_path)
        except Exception:
            # Re-train and reload if corrupted
            train_demand_forecasting_models()
            _models_cache['revenue'] = joblib.load(rev_path)
            _models_cache['orders'] = joblib.load(ord_path)
            _models_cache['rush'] = joblib.load(rush_path)

    return _models_cache

def get_model_metrics():
    """Retrieve audited model evaluation metrics."""
    metrics_path = os.path.join(MODELS_DIR, 'model_metrics.json')
    if not os.path.exists(metrics_path):
        return train_demand_forecasting_models()

    try:
        with open(metrics_path, 'r') as f:
            return json.load(f)
    except Exception:
        return train_demand_forecasting_models()

def predict_single_shift(date_obj, shift_name='Dinner', weather='Clear', marketing=0, special_event=0, reservations_count=15):
    """
    Generate ML prediction for a specific shift using trained Scikit-Learn models.
    Returns: dict with predicted_revenue, predicted_orders, rush_intensity.
    """
    models = get_model_artifacts()
    day_of_week = date_obj.weekday()
    month = date_obj.month
    is_weekend = 1 if day_of_week in [4, 5, 6] else 0
    is_holiday = 1 if ((month == 12 and date_obj.day in [24, 25, 31]) or (month == 1 and date_obj.day == 1) or (month == 2 and date_obj.day == 14)) else 0

    # Build exact 14-column feature row
    row_dict = {col: 0 for col in FEATURE_COLUMNS}
    row_dict['day_of_week'] = day_of_week
    row_dict['is_weekend'] = is_weekend
    row_dict['month'] = month
    row_dict['is_holiday'] = is_holiday
    row_dict['special_event'] = special_event
    row_dict['marketing_promotion'] = marketing
    row_dict['reservations_count'] = reservations_count

    shift_col = f"service_shift_{shift_name}"
    if shift_col in row_dict:
        row_dict[shift_col] = 1

    weather_col = f"weather_condition_{weather}"
    if weather_col in row_dict:
        row_dict[weather_col] = 1
    else:
        row_dict['weather_condition_Clear'] = 1

    df_row = pd.DataFrame([[row_dict[c] for c in FEATURE_COLUMNS]], columns=FEATURE_COLUMNS)

    pred_rev = float(models['revenue'].predict(df_row)[0])
    pred_orders = float(models['orders'].predict(df_row)[0])
    pred_rush = float(models['rush'].predict(df_row)[0])

    return {
        'shift': shift_name,
        'predicted_revenue': round(max(200.0, pred_rev), 2),
        'predicted_orders': max(5, int(round(pred_orders))),
        'predicted_footfall': max(10, int(round(pred_orders * 2.2))),  # ~2.2 guests per dining party
        'rush_intensity': round(min(100.0, max(10.0, pred_rush)), 1)
    }

def get_day_forecast(target_date=None, weather='Clear', marketing=0, special_event=0):
    """
    Generate comprehensive operational forecast for an entire 24-hour service day.
    Predicts Lunch, Dinner, and Late Night shifts.
    """
    if target_date is None:
        target_date = datetime.utcnow()
    elif isinstance(target_date, str):
        target_date = datetime.strptime(target_date, '%Y-%m-%d')

    shifts = ['Lunch', 'Dinner', 'Late Night']
    shift_results = []
    total_rev = 0.0
    total_orders = 0
    total_footfall = 0
    max_rush = 0.0
    peak_shift = 'Dinner'

    for s in shifts:
        res_count = 24 if s == 'Dinner' else (12 if s == 'Lunch' else 4)
        res = predict_single_shift(target_date, shift_name=s, weather=weather, marketing=marketing, special_event=special_event, reservations_count=res_count)
        shift_results.append(res)
        total_rev += res['predicted_revenue']
        total_orders += res['predicted_orders']
        total_footfall += res['predicted_footfall']
        if res['rush_intensity'] > max_rush:
            max_rush = res['rush_intensity']
            peak_shift = s

    return {
        'date': target_date.strftime('%Y-%m-%d'),
        'day_name': target_date.strftime('%A'),
        'shifts': shift_results,
        'total_revenue': round(total_rev, 2),
        'total_orders': total_orders,
        'total_footfall': total_footfall,
        'peak_shift': peak_shift,
        'peak_rush_score': max_rush,
        'is_peak_heavy': max_rush >= 75.0
    }

def get_weekly_forecast(start_date=None):
    """
    Generate a 7-day forward ML demand projection.
    Returns: list of 7 daily forecast dictionaries.
    """
    if start_date is None:
        start_date = datetime.utcnow()
    elif isinstance(start_date, str):
        start_date = datetime.strptime(start_date, '%Y-%m-%d')

    weekly = []
    for day_offset in range(7):
        current = start_date + timedelta(days=day_offset)
        # Weather simulation heuristic: pleasant on weekends
        weather = 'Pleasant' if current.weekday() in [4, 5] else 'Clear'
        forecast = get_day_forecast(current, weather=weather)
        weekly.append(forecast)

    return weekly

def get_menu_demand_forecast(predicted_total_orders, menu_items=None):
    """
    Project dish-level preparation demand based on ML forecasted order volumes.
    """
    if not menu_items:
        from app.models import MenuItem
        menu_items = MenuItem.query.filter_by(is_available=True).limit(8).all()

    dish_projections = []
    # Baseline popularity weightings
    weights = [0.22, 0.18, 0.15, 0.14, 0.11, 0.08, 0.07, 0.05]
    for idx, item in enumerate(menu_items):
        w = weights[idx % len(weights)]
        predicted_units = max(2, int(round(predicted_total_orders * w)))
        dish_projections.append({
            'name': item.name,
            'category': item.category.name if item.category else 'Special',
            'price': item.price,
            'forecasted_units': predicted_units,
            'forecasted_revenue': round(predicted_units * item.price, 2)
        })

    return sorted(dish_projections, key=lambda x: x['forecasted_units'], reverse=True)

