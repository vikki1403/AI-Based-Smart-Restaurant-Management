import os
import json
from datetime import datetime
import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.metrics import r2_score, mean_absolute_error, root_mean_squared_error
from app.ml.data_engine import generate_historical_dining_dataset

MODELS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', 'instance', 'ml_models'))
os.makedirs(MODELS_DIR, exist_ok=True)

def train_demand_forecasting_models():
    """
    Train Scikit-Learn Regression models on dining operational data.
    Computes audited R2, MAE, and RMSE metrics, and saves model artifacts.
    """
    # 1. Generate or load training data
    df = generate_historical_dining_dataset(num_days=730)

    # 2. Preprocess Features
    # Feature columns: day_of_week, is_weekend, month, is_holiday, special_event, marketing_promotion, reservations_count
    # One-hot encoded: service_shift, weather_condition
    df_encoded = pd.get_dummies(df, columns=['service_shift', 'weather_condition'], drop_first=False)

    feature_cols = [
        'day_of_week', 'is_weekend', 'month', 'is_holiday', 'special_event',
        'marketing_promotion', 'reservations_count'
    ] + [c for c in df_encoded.columns if c.startswith('service_shift_') or c.startswith('weather_condition_')]

    X = df_encoded[feature_cols]
    y_revenue = df_encoded['revenue']
    y_orders = df_encoded['order_count']
    y_rush = df_encoded['rush_intensity']

    # 3. Train/Test Split (80% train, 20% test)
    X_train, X_test, y_rev_train, y_rev_test = train_test_split(X, y_revenue, test_size=0.20, random_state=42)
    _, _, y_ord_train, y_ord_test = train_test_split(X, y_orders, test_size=0.20, random_state=42)
    _, _, y_rush_train, y_rush_test = train_test_split(X, y_rush, test_size=0.20, random_state=42)

    # 4. Train Revenue Model (Random Forest Regressor)
    revenue_model = RandomForestRegressor(n_estimators=100, max_depth=12, random_state=42)
    revenue_model.fit(X_train, y_rev_train)
    y_rev_pred = revenue_model.predict(X_test)

    r2_rev = r2_score(y_rev_test, y_rev_pred)
    mae_rev = mean_absolute_error(y_rev_test, y_rev_pred)
    rmse_rev = root_mean_squared_error(y_rev_test, y_rev_pred)

    # 5. Train Order Volume Model (Gradient Boosting Regressor)
    orders_model = GradientBoostingRegressor(n_estimators=100, max_depth=5, random_state=42)
    orders_model.fit(X_train, y_ord_train)
    y_ord_pred = orders_model.predict(X_test)

    r2_ord = r2_score(y_ord_test, y_ord_pred)
    mae_ord = mean_absolute_error(y_ord_test, y_ord_pred)
    rmse_ord = root_mean_squared_error(y_ord_test, y_ord_pred)

    # 6. Train Rush Hour Intensity Model (Random Forest)
    rush_model = RandomForestRegressor(n_estimators=80, max_depth=8, random_state=42)
    rush_model.fit(X_train, y_rush_train)
    y_rush_pred = rush_model.predict(X_test)

    r2_rush = r2_score(y_rush_test, y_rush_pred)

    # 7. Extract Feature Importances
    importances = revenue_model.feature_importances_
    feat_importance_list = []
    for col, imp in zip(feature_cols, importances):
        # Human readable naming
        clean_name = col.replace('service_shift_', 'Shift: ').replace('weather_condition_', 'Weather: ').replace('_', ' ').title()
        feat_importance_list.append({
            'feature': clean_name,
            'raw_col': col,
            'importance_pct': round(float(imp) * 100, 2)
        })
    feat_importance_list = sorted(feat_importance_list, key=lambda x: x['importance_pct'], reverse=True)[:8]

    # 8. Save Model Artifacts
    joblib.dump(revenue_model, os.path.join(MODELS_DIR, 'revenue_model.pkl'))
    joblib.dump(orders_model, os.path.join(MODELS_DIR, 'orders_model.pkl'))
    joblib.dump(rush_model, os.path.join(MODELS_DIR, 'rush_model.pkl'))

    metrics = {
        'trained_at': datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC'),
        'sample_size': len(df),
        'train_samples': len(X_train),
        'test_samples': len(X_test),
        'revenue_model': {
            'algorithm': 'RandomForestRegressor(n_estimators=100)',
            'r2_score': round(float(r2_rev), 4),
            'mae': round(float(mae_rev), 2),
            'rmse': round(float(rmse_rev), 2)
        },
        'orders_model': {
            'algorithm': 'GradientBoostingRegressor(n_estimators=100)',
            'r2_score': round(float(r2_ord), 4),
            'mae': round(float(mae_ord), 2),
            'rmse': round(float(rmse_ord), 2)
        },
        'rush_model': {
            'algorithm': 'RandomForestRegressor(n_estimators=80)',
            'r2_score': round(float(r2_rush), 4)
        },
        'feature_columns': feature_cols,
        'feature_importances': feat_importance_list
    }

    with open(os.path.join(MODELS_DIR, 'model_metrics.json'), 'w') as f:
        json.dump(metrics, f, indent=4)

    return metrics

if __name__ == '__main__':
    metrics = train_demand_forecasting_models()
    print("==================================================")
    print("  Scikit-Learn Models Trained Successfully!       ")
    print(f"  Revenue R2 Score: {metrics['revenue_model']['r2_score']}")
    print(f"  Revenue MAE:      ${metrics['revenue_model']['mae']}")
    print(f"  Orders R2 Score:  {metrics['orders_model']['r2_score']}")
    print("==================================================")

